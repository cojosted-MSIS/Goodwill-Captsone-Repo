// Screenshots of the demo-only "Simulate offline" switch (fix-offline-demo-step), driven by
// scripts/take_screenshots.py on servers with the demo mode on. Reads a plan as JSON on stdin:
// {browser, base, out, username, password, widths: {phone, desktop}}. The password comes only from stdin
// and is never printed. Synthetic data only.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Browser, sleep, until } from "../tests/browser/cdp.mjs";

const plan = JSON.parse(readFileSync(0, "utf8"));
const b = await Browser.launch(plan.browser);
const pillIs = (word) => until(async () => (await b.pill()) === word, `the status line to say ${word}`);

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

try {
  await b.open();
  await b.page("Emulation.setDeviceMetricsOverride", { width: plan.widths.phone, height: 800, deviceScaleFactor: 1, mobile: true });
  await b.goto(`${plan.base}/app/#/sign-in`, "#/sign-in");
  await b.signIn(plan.username, plan.password);
  await b.workerActive();
  await b.eval('window.dispatchEvent(new Event("online"))');
  await until(() => b.eval('Boolean(document.getElementById("simulate-offline"))'), "the demo-only switch");
  await b.hash("#/");
  await shoot("51_demo_switch_off");
  await b.eval('document.getElementById("simulate-offline").click()');
  await pillIs("Offline");
  await b.hash("#/");
  await shoot("52_demo_simulated_offline");
} finally {
  await b.close();
  b.removeProfile();
}
