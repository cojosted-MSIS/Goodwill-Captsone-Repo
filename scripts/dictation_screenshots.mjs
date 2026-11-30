// Screenshots of the dictation panel's states (add-dictation), driven by scripts/take_screenshots.py.
// Reads a plan as JSON on stdin: {browser, base, out, username, password, widths: {phone, desktop}}.
// STAGED: a headless browser has no microphone and the screenshot server has no speech model, so each state
// is drawn into the real note screen by the app's own screens.js (dictationPanel), exactly as app.js draws
// it. The offline state is real: the network is switched off. The password comes only from stdin and is
// never printed. Synthetic data only.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Browser, sleep, until } from "../tests/browser/cdp.mjs";

const plan = JSON.parse(readFileSync(0, "utf8"));
const b = await Browser.launch(plan.browser);
const SPOKEN = "Visit with Jordan Sample, client ID HMIS-C-000101, SW quadrant. Gave water and a hygiene kit. Talked about the state ID appointment.";

async function shoot(name) {
  for (const [w, label] of [[plan.widths.phone, "phone"], [plan.widths.desktop, "desktop"]]) {
    const metrics = { width: w, height: 800, deviceScaleFactor: 1, mobile: w < 700 };
    await b.page("Emulation.setDeviceMetricsOverride", metrics);
    await sleep(150);
    const height = await b.eval("Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)");
    await b.page("Emulation.setDeviceMetricsOverride", { ...metrics, height: Math.min(height, 16000) });
    await sleep(100);
    const { data } = await b.page("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
    writeFileSync(join(plan.out, `${name}_${label}.png`), Buffer.from(data, "base64"));
    process.stdout.write(`  web/${name}_${label}.png\n`);
  }
}

async function stage(state, extra = {}, text = "") {
  await b.eval(`(async () => {
    const s = await import("/app/screens.js");
    document.getElementById("dictation").outerHTML = s.dictationPanel(${JSON.stringify({ state, max: 120, ...extra })});
    document.getElementById("note-text").value = ${JSON.stringify(text)};
  })()`);
}

try {
  await b.open();
  await b.page("Emulation.setDeviceMetricsOverride", { width: plan.widths.phone, height: 800, deviceScaleFactor: 1, mobile: true });
  await b.goto(`${plan.base}/app/#/sign-in`, "#/sign-in");
  await b.signIn(plan.username, plan.password);
  await b.workerActive();
  await b.hash("#/update");
  await until(() => b.eval('Boolean(document.getElementById("dictation"))'), "the dictation panel");
  await stage("ready");
  await shoot("56_dictation_ready");
  await stage("recording", { seconds: 12 });
  await shoot("57_dictation_recording");
  await stage("transcribing");
  await shoot("58_dictation_transcribing");
  await stage("done", {}, SPOKEN);
  await shoot("59_dictation_done");
  await stage("denied");
  await shoot("60_dictation_microphone_blocked");
  await stage("failed", { message: "That recording is too long. Please keep it under 120 seconds, or type your note." });
  await shoot("61_dictation_failed");
  await b.network(true);
  await b.eval('window.dispatchEvent(new Event("offline"))');
  await until(async () => (await b.pill()) === "Offline", "the status line to say Offline");
  await b.hash("#/update");
  await until(() => b.eval('document.getElementById("dictation")?.dataset.state === "offline"'), "the offline dictation state");
  await shoot("62_dictation_offline");
} finally {
  await b.close();
  b.removeProfile();
}
