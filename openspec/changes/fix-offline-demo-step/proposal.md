# Change: Make the offline demo step robust

## Why
During Scenario F a presenter pressed F12 and nothing happened. The demo opened its screens with the system default browser (`webbrowser.open`), which on the presenter's laptop is Microsoft Edge, while the script spoke only of Chrome. The keyboard focus was also in the terminal, where the presenter presses Enter, so F12 went to the terminal (in VS Code, F12 is Go to Definition). On many laptops F12 is also a media key unless Fn is held. The step needs to work in front of an audience, every time.

## What Changes
- The demo opens its screens in a named real browser (Google Chrome, or Microsoft Edge if Chrome is missing, or one passed with `--browser`), never in an embedded or simple browser, and says which one at the start and in Scenario F.
- The script names that browser and gives every way to open DevTools: click inside the page first, F12 or Fn+F12, Ctrl+Shift+I, and the browser's menu path (More tools > Developer tools); then how to set Network to Offline, and how to check that the status line says Offline.
- The K key (stop and restart the app server) stays as the reliable fallback, and the script says plainly when to use it.
- A third way: a demo-only "Simulate offline" switch, labeled "Demo only", added to the page only when the server's demo mode is on (the same switch as the demo reset). It makes every request from the page fail as it would offline. It is absent in any non-demo configuration, and a real-browser test proves that. The docs say plainly that it simulates the connection, and that DevTools and the K key are the real tests.
- `--offline-method simulate` lets `--auto` use the switch.
- A fix found on the way: the app could draw an older screen over a newer one when the connection changed during a move. Screens now draw one at a time, in order.

## Impact
- Code: `scripts/demo.py`, `scripts/demo_web.py`, `scripts/demo_device.mjs`, `ui/web/app.js`, `ui/web/screens.js`, `ui/web/style.css`.
- Tests: `tests/test_simulate_offline_browser.py` and `tests/browser/simulate_offline.mjs` (demo mode on and off), wording tests in `tests/test_demo_web.py`, a screen test in `tests/test_web_screens.py`, and the real `--auto` run with each of the three methods.
- Docs: README, HANDOFF, and the screenshots of the offline screens.
- No change to what is stored on the device, to the server's routes, or to production behavior: the switch exists only with the demo mode on, which is never on in production.
