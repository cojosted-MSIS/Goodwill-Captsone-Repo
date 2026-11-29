## 1. Find the cause
- [x] 1.1 Find how the demo opens the browser: `webbrowser.open`, the system default browser (Edge on the presenter's laptop), with the focus left in the terminal

## 2. The script
- [x] 2.1 Open the screens in a named real browser (Chrome, then Edge, or `--browser`) and say which one
- [x] 2.2 Every way to open DevTools (click in the page first, F12 or Fn+F12, Ctrl+Shift+I, the menu path), how to set Network to Offline, and how to check the status line says Offline
- [x] 2.3 Keep the K key as the reliable fallback and say when to use it

## 3. The demo-only switch
- [x] 3.1 A "Simulate offline" switch labeled "Demo only", added only when the server's demo mode is on; every request fails while it is on
- [x] 3.2 A real-browser test that it is absent without the demo mode, and works with it
- [x] 3.3 `--offline-method simulate` for `--auto`
- [x] 3.4 Draw screens one at a time, so an older screen never replaces a newer one

## 4. Docs and checks
- [x] 4.1 README, HANDOFF, and the offline screenshots; say plainly that the switch simulates and that DevTools and the K key are the real tests
- [x] 4.2 Full tests, the email demo, the web demo end to end with `--auto`, `openspec validate --all --strict`, and the secret scan
