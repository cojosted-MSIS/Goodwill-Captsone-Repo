# Outreach notes: hosted demo

**Link:** [LINK GOES HERE]/app/

This is a demo with made-up (synthetic) people only. **Please do not enter any real client information.** The banner at the top of every screen says the same.

**The first time you open it, it can take about a minute to load.** The demo sleeps when nobody has used it for a while. After that it is quick.

**The demo resets when the service restarts.** Anything you enter is cleared then, and every visitor starts from the same sample data.

## Accounts

| Role | Username | Password |
|---|---|---|
| Outreach worker | `j.alvarez` | [PASSWORD] |
| Supervisor | `outreach.supervisor` | [PASSWORD] |
| Program staff | `outreach.staff` | [PASSWORD] |

## What to try

**As the outreach worker (`j.alvarez`)**
1. **Write a note about someone new.** Press New note, write a short note in your own words, and press Draft my note. Read the draft: each answer shows the words it came from. Press Confirm and enter in HMIS. Nothing reaches the (sample) HMIS before Confirm.
2. **Add a visit for someone already there.** For example: "Visit with Jordan Sample, client ID HMIS-C-000101, SW quadrant. Gave water and a hygiene kit."
3. **Look someone up.** Press Look up, then Look up a client, and enter `HMIS-C-000101`. Then press Open client details to see that person's enrollment, open items, and recent case notes.
4. **Ask the other questions:** who has been seen in the SW quadrant, whether an ID has come in, and who is coming up on 60 days with no contact.
5. **Write a note with no connection.** Press the **Simulate offline** switch (marked Demo only) so it says On. Write a note and save it on the device. Turn the switch Off: the note uploads by itself, and you review and confirm it.

**As the supervisor (`outreach.supervisor`):** the queue of drafts nobody confirmed within 48 hours, and flagged decisions. Supervisors see states, times, and the audit, never the note text.

**As program staff (`outreach.staff`):** every draft's audit trail and the log of every question asked. Staff never see what was returned.

## What is simulated

- **HMIS is a stand-in** filled with made-up people. Nothing here touches the real HMIS.
- **The notes are read by a rule-based stand-in** for the AI, which handles the sample notes well but not every way of writing.
- **The Simulate offline switch** only pretends the connection is gone, for showing the offline screens. On a real phone, offline is real.
- **Dictation is switched off** in this hosted demo. The button says so.
- **Sign-in uses demo accounts.** A real version would use Goodwill's own sign-in.
