// The hosted demo, production-like, in real Chrome, for tests/test_hosted_browser.py. Runs the real start
// command (scripts/serve_hosted.py) with the hosted config, and goes through what a reviewer would do:
// the banner, the installable app and its service worker, offline with DevTools and with the Demo only
// switch, review and Confirm, client details, dictation switched off, and the supervisor and staff screens.
// Synthetic data only. Passwords come only on stdin and are never printed.
import { readFileSync } from "node:fs";
import { App, Browser, sleep, until } from "./cdp.mjs";

const plan = JSON.parse(readFileSync(0, "utf8"));
const app = new App({ ...plan, entry: "hosted" });
const b = await Browser.launch(plan.browser);
const out = {};

const pillIs = (word) => until(async () => (await b.pill()) === word, `the status line to say ${word}`);
const rows = async () => (((await b.inspect()).idb["outreach-device"] || {}).queue || []).map(([, v]) => v);
const banner = () => b.eval('(document.querySelector(".demo-banner") || {}).innerText || ""');
async function write(text) {
  await b.hash("#/new");
  const before = await b.renders();
  await b.eval(`(() => { document.getElementById("note-text").value = ${JSON.stringify(text)}; document.querySelector("form[data-form=new-note]").requestSubmit(); })()`);
  await b.afterRender(before, "#/");
}
async function signInAs(username, password) {
  await b.goto(`${app.base}/app/#/sign-in`, "#/sign-in");
  await b.signIn(username, password);
}
async function signOut() {
  const before = await b.renders();
  await b.eval('document.getElementById("sign-out").click()');
  await b.afterRender(before, "#/sign-in");
}

try {
  await app.start("first-build");
  await b.open();
  await b.goto(`${app.base}/app/#/sign-in`, "#/sign-in");
  out.banner_signed_out = await banner();
  out.robots_meta = await b.eval('(document.querySelector("meta[name=robots]") || {}).content || ""');
  out.headers = await b.eval(`fetch("/app/").then((r) => Object.fromEntries(["x-robots-tag", "x-frame-options", "content-security-policy", "permissions-policy", "cross-origin-opener-policy"].map((h) => [h, r.headers.get(h)])))`);

  await b.signIn("j.alvarez", plan.passwords.j_alvarez);
  await b.workerActive();
  await until(async () => ((await b.inspect()).idb["outreach-device"].meta || []).some(([k]) => k === "setup"), "the device setup");
  out.installability = await b.page("Page.getInstallabilityErrors");
  out.manifest = await b.page("Page.getAppManifest");
  out.cookies = (await b.page("Network.getCookies", { urls: [`${app.base}/`] })).cookies.map((c) => ({ name: c.name, secure: c.secure, httpOnly: c.httpOnly, sameSite: c.sameSite }));
  await b.eval('window.dispatchEvent(new Event("online"))');
  await until(() => b.eval('Boolean(document.getElementById("simulate-offline"))'), "the Demo only switch");
  out.switch_text = await b.eval('document.getElementById("demo-switch").innerText');
  out.banner_signed_in = await banner();

  // Offline with DevTools (network emulation), then back online: the note uploads and is confirmed.
  await b.network(true);
  await pillIs("Offline");
  await write(plan.note);
  out.devtools_saved = (await b.text()).includes("Saved on device");
  out.banner_offline = await banner();
  await b.network(false);
  await b.eval('window.dispatchEvent(new Event("online"))');
  await until(async () => (await rows()).some((r) => r.status === "uploaded"), "the DevTools note to upload", 600);
  const drafts = await b.eval('fetch("/api/v1/drafts").then((r) => r.json())');
  out.draft_count_after_devtools = drafts.length;
  await b.hash(`#/drafts/${drafts[0].id}`);
  await until(() => b.eval('Boolean(document.querySelector("[data-action=confirm]")) && !document.querySelector("[data-action=confirm]").disabled'), "Confirm to be enabled");
  let before = await b.renders();
  await b.eval('document.querySelector("[data-action=confirm]").click()');
  await b.afterRender(before);
  await until(async () => (await b.text()).includes("Entered in HMIS"), "the receipt");
  out.entered = true;

  // Offline with the Demo only switch.
  await b.hash("#/");
  const uploadedBefore = (await rows()).filter((r) => r.status === "uploaded").length;  // opening a draft clears its row
  await b.eval('document.getElementById("simulate-offline").click()');
  await pillIs("Offline");
  await write(plan.note.replace("Kim", "Kit"));
  out.switch_saved = (await b.text()).includes("Saved on device");
  await b.eval('document.getElementById("simulate-offline").click()');
  await until(async () => (await rows()).filter((r) => r.status === "uploaded").length > uploadedBefore, "the switch note to upload", 600);
  out.switch_uploaded = true;

  // Client details, and dictation switched off on the host.
  await b.hash("#/clients/HMIS-C-000101");
  out.details_text = await b.text();
  await b.hash("#/update");
  await until(async () => (await b.eval('document.getElementById("dictation").dataset.state')) === "unavailable", "the dictation panel");
  out.dictation_text = await b.eval('document.getElementById("dictation").innerText');
  out.stored_worker = await b.inspect();
  await b.hash("#/");
  await signOut();

  // The supervisor and staff screens.
  await signInAs("outreach.supervisor", plan.passwords.supervisor);
  out.supervisor_text = await b.text();
  await signOut();
  await signInAs("outreach.staff", plan.passwords.staff);
  await b.hash("#/queries");
  out.staff_text = await b.text();
  out.banner_staff = await banner();
  out.violations = b.violations;
} catch (err) {
  out.error = String(err && err.stack || err);
  try { out.error_text = await b.text(); } catch { /* the page may be gone */ }
} finally {
  await b.close();
  if (app.proc && app.proc.exitCode === null) await app.stop().catch(() => {});
  b.removeProfile();
}
process.stdout.write(JSON.stringify(out));
