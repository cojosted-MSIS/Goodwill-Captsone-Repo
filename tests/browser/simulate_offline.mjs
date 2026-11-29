// fix-offline-demo-step: the demo-only "Simulate offline" switch, in real Chrome, for
// tests/test_simulate_offline_browser.py. Run twice: with the demo mode on (the switch must be there and
// make the page behave as offline) and off (the switch must never appear). Synthetic data only.
import { readFileSync } from "node:fs";
import { App, Browser, sleep, until } from "./cdp.mjs";

const plan = JSON.parse(readFileSync(0, "utf8"));
const app = new App(plan);
const b = await Browser.launch(plan.browser);
const out = {};

const present = () => b.eval('Boolean(document.getElementById("simulate-offline"))');
const pillIs = (word) => until(async () => (await b.pill()) === word, `the status line to say ${word}`);
const rows = async () => (((await b.inspect()).idb["outreach-device"] || {}).queue || []).map(([, v]) => v);
const html = () => b.eval("document.documentElement.outerHTML");

try {
  await app.start("first-build");
  await b.open();
  await b.goto(`${app.base}/app/#/sign-in`, "#/sign-in");
  out.sign_in_html = await html();
  await b.signIn("j.alvarez", plan.password);
  await b.workerActive();
  await until(async () => ((await b.inspect()).idb["outreach-device"].meta || []).some(([k]) => k === "setup"), "the device setup");
  await b.eval('window.dispatchEvent(new Event("online"))');  // one more connection check
  await sleep(800);
  out.present = await present();
  out.home_html = await html();
  for (const hash of ["#/new", "#/queries"]) {
    await b.hash(hash);
    out[`html_${hash}`] = await html();
  }
  await b.hash("#/");

  if (plan.demo) {
    out.label = await b.eval('document.getElementById("demo-switch").innerText');
    out.target_height = await b.eval('document.getElementById("simulate-offline").getBoundingClientRect().height');
    const mark = b.requests.length;
    await b.eval('document.getElementById("simulate-offline").click()');
    await pillIs("Offline");
    out.checked_on = await b.eval('document.getElementById("simulate-offline").getAttribute("aria-checked")');
    out.text_offline = await b.text();
    await b.hash("#/new");
    out.button_offline = await b.eval('document.querySelector("form[data-form=new-note] button[type=submit]").textContent');
    const before = await b.renders();
    await b.eval(`(() => { document.getElementById("note-text").value = ${JSON.stringify(plan.note)}; document.querySelector("form[data-form=new-note]").requestSubmit(); })()`);
    await b.afterRender(before, "#/");
    out.saved_text = await b.text();
    out.rows_offline = (await rows()).map((r) => r.status);
    out.requests_while_simulated = b.requests.slice(mark).filter((r) => r.url.includes("/api/")).map((r) => r.url);
    await b.eval('document.getElementById("simulate-offline").click()');
    await until(async () => (await rows()).some((r) => r.status === "uploaded"), "the note to upload");
    out.checked_off = await b.eval('document.getElementById("simulate-offline").getAttribute("aria-checked")');
    out.rows_after = (await rows()).map((r) => r.status);
  }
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
