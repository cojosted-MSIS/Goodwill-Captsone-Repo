// add-dictation: dictation end to end in real Chrome, for tests/test_dictation_browser.py. Chrome's fake
// microphone plays a synthetic WAV file (plan.wav), and the microphone permission is granted up front. The
// real app server turns the clip into text with the real local model. Synthetic data only.
import { readFileSync } from "node:fs";
import { App, Browser, sleep, until } from "./cdp.mjs";

const plan = JSON.parse(readFileSync(0, "utf8"));
const app = new App(plan);
const b = await Browser.launch(plan.browser, {
  args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${plan.wav}`, "--autoplay-policy=no-user-gesture-required"],
});
const out = {};
const panel = () => b.eval('document.getElementById("dictation") ? document.getElementById("dictation").dataset.state : null');

try {
  await app.start("first-build");
  await b.open();
  await b.send("Browser.grantPermissions", { origin: app.base, permissions: ["audioCapture"] });
  await b.goto(`${app.base}/app/#/sign-in`, "#/sign-in");
  await b.signIn("j.alvarez", plan.password);
  await b.workerActive();
  await b.hash("#/update");
  await until(async () => (await panel()) === "ready", "the dictation panel to be ready");
  out.ready_text = await b.eval('document.getElementById("dictation").innerText');
  const mark = b.requests.length;

  await b.eval('document.getElementById("dictate").click()');
  await until(async () => (await panel()) === "recording", "recording to start");
  out.recording_text = await b.eval('document.getElementById("dictation").innerText');
  await sleep(plan.seconds * 1000);
  out.timer_text = await b.eval('document.getElementById("dictation-status").innerText');
  await b.eval('document.getElementById("dictate").click()');
  out.saw_transcribing = await until(async () => ["transcribing", "done", "failed"].includes(await panel()), "transcribing", 200, 25).then(() => true);
  await until(async () => ["done", "failed"].includes(await panel()), "the transcript", 1200, 50);
  out.final_state = await panel();
  out.final_text = await b.eval('document.getElementById("dictation").innerText');
  out.note_box = await b.eval('document.getElementById("note-text").value');
  out.page_text = await b.text();
  out.drafts_after = await b.eval('fetch("/api/v1/drafts").then((r) => r.json())');
  out.requests = b.requests.slice(mark).filter((r) => r.url.includes("/api/")).map((r) => ({ url: r.url, method: r.method, type: (r.headers || {})["Content-Type"] || "", body: r.url.endsWith("/dictation") ? "" : r.postData }));
  await sleep(300);
  out.stored = await b.inspect();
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
