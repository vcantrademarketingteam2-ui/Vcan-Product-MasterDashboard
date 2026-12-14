# Update dashboard button (v4.5.0), approved 2026-12-14

**Why:** Import CSV only changed one browser tab until reload. The team wants one button that gets the latest data, and only the owner's PC can read the Excel files on Y:.

**Approaches**
- **A + more frequent runs (picked):** the button loads the newest published version; the PC publishes every 2 hours, 9:00-17:00. Excel edits reach everyone within about 2 hours.
- **A alone:** nothing newer than the 9:00 run. Rejected, the user pointed out that colleagues cannot publish.
- **B, button starts the PC pipeline:** still needs the PC on, plus a PIN, a Cloudflare queue and a background poller. Rejected.

**Design**
- Newer version live: reload. Same version: "Already up to date". Cannot tell: "Couldn't check. Please try again.", never a reload.
- No PIN, nothing to install. Button size never changes; phone shows the icon only.
- Header date = when the data last changed, on every screen size.
- One scheduled task (so runs can never overlap). LINE: "no changes" once a day, then only updates, the first failure and the first good run after it (user decision, 2026-12-14).
- Import CSV and its parser are deleted.

**Limits:** the PC must be on with Y: connected. Reloading clears filters and the PIN unlock.
