## ADDED Requirements

### Requirement: Open the demo screens in a named browser
The web demo SHALL open its screens in a real browser it names (Google Chrome, or Microsoft Edge when Chrome is not installed, or the browser passed with `--browser`), never an embedded browser and never an unnamed system default.

#### Scenario: The demo says which browser
- **WHEN** the web demo starts
- **THEN** it says which browser the screens open in, and opens them there

### Requirement: Every way to go offline in Scenario F
Scenario F SHALL name the browser and give every way to open DevTools (click inside the page first, F12 or Fn+F12, Ctrl+Shift+I, and the browser menu path), how to set Network to Offline, and how to check that the status line says Offline. It SHALL keep the K key, which really stops and restarts the app server, as the reliable fallback, and SHALL say when to use it.

#### Scenario: The presenter is told every way to open DevTools
- **WHEN** Scenario F reaches the step to turn the network off
- **THEN** the script gives F12, Fn+F12, Ctrl+Shift+I, and the menu path for the named browser
- **AND** it says how to set Network to Offline and how to check that the status line says Offline

#### Scenario: DevTools will not open
- **WHEN** the presenter cannot open DevTools
- **THEN** the script tells them to press K, which really stops the app server

### Requirement: A demo-only simulated offline switch
The web app SHALL show a "Simulate offline" switch, labeled "Demo only", only when the server's demo mode is on. While it is on, every request from the page SHALL fail as it would with no connection, so the app behaves exactly as offline. The switch SHALL be absent in any configuration without the demo mode, and SHALL never be in the app shell. The documentation SHALL say that the switch simulates the connection and that DevTools and the K key are the real tests.

#### Scenario: Demo mode off
- **WHEN** the app runs without the demo mode
- **THEN** no screen has the switch, and the app shell does not contain it

#### Scenario: Demo mode on
- **WHEN** the presenter turns the switch on and writes a note
- **THEN** the status line says Offline, the note is saved on the device, and no request leaves the page
- **AND** when the switch is turned off, the note uploads by itself
