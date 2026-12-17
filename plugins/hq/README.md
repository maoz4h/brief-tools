# hq

The hourly heartbeat of your Brief. It keeps your work moving and says nothing when nothing changed.

- **Your tools stay healthy.** A plugin with a `heartbeat` file in its `brief.json` is checked every hour once installed, with no edit here.
- **Nothing waits on you unseen.** A session idle for 30 minutes, a scheduled run stuck on a permission prompt, a pull request ready for your yes: one line each, once.
- **Your work queue moves.** `queue.md` in your Brief: Proposed, Approved, In progress, Stuck, Done. One session per task; items move forward only on your typed yes.
- **Meetings, read in full** (optional, with a meeting-notes connector such as Granola): the full transcript, never the app's summary, into the right project file, with your own tasks in Morning. Private coaching tips are off unless you turn them on.
- **Prep before meetings** (optional, with a calendar): a short note before a work meeting in the next 2 hours.
- **Notes from the cloud** (with the brief plugin's outbox): what a cloud chat left while your computer was off gets done or queued, and each note is filed only after every item in it is checked to be in your Brief.
- **Your own steps,** hourly, daily or on given days, in `config/hq.md`.
- **Your phone rings only for gates** (optional): a Telegram bot you make yourself, its token kept in your own keychain.

Nothing merges, sends, archives, gets deleted or spends money without your yes, typed in the chat.

Install: `/plugin install hq@brief-tools`, then `/hq:setup`. Needs the `brief` plugin; runs on a Mac with the Claude desktop app.
Turn off: `/hq:remove` (keeps your settings and queue).

Tests: `python3 -m unittest discover tests` (made-up persona Dana only).
