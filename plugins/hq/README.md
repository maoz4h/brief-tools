# hq

The hourly heartbeat of your Brief. It keeps your work moving and says nothing when nothing changed.

- **Your tools stay healthy.** A plugin with a `heartbeat` file in its `brief.json` is checked every hour once installed, with no edit here.
- **Nothing waits on you unseen.** A session that ended on a question for you (any session, not only ones HQ started) or sat idle for 30 minutes, a scheduled run stuck on a permission prompt, a pull request ready for your yes: one line each, once.
- **Your work queue moves.** `queue.md` in your Brief: Proposed, Approved, In progress, Stuck, Done. One session per task; items move forward only on your typed yes.
- **Meetings, read in full** (optional, with a meeting-notes connector such as Granola): the full transcript, never the app's summary, into the right project file, with your own tasks in Morning. Private coaching tips are off unless you turn them on.
- **Prep before meetings** (optional, with a calendar): a short note before a work meeting in the next 2 hours.
- **Notes from the cloud** (with the brief plugin's outbox): what a cloud chat left while your computer was off gets done or queued, and each note is filed only after every item in it is checked to be in your Brief.
- **Updates you promised** (optional, with an email connector): you wrote "I'll update you after the meeting"; when it's due and not sent, one line and a draft in the thread. It never sends.
- **In Morning** (optional): today's meetings with the one thing to remember, and once a week the finished sessions in one yes-or-no question.
- **Notes and changes** (optional): a note you sent your bot that needs a decision is quoted back to you, and everything HQ changed gets a line in a file of your Brief.
- **Nothing left only in a chat** (optional): every hour, decisions, lists and drafts from the chats in your Brief folder that your Brief doesn't have yet are written into it. Read on your computer; keys and passwords are hidden first.
- **No gaps after a busy day** (optional): once each evening HQ compares the day (your queue and logs, plus your sent mail and meetings when those are connected) with your Brief and fills what is missing: a fact that sits only in the queue, a project mail you sent, a summary line older than its project file. It never guesses, asks when two sources disagree, and writes only in your own private Brief.
- **Your merges and waiting sessions in the Brief strip** (optional, with the Brief plugin's Open questions strip on): every hour HQ adds what's waiting on you there: your own pull requests ready to merge, sessions waiting on you, Morning's unanswered cards and its own questions. For your own GitHub user it also lists other people's pull requests in your repos, and yours that no checks ran on: the question says so and offers "Look at it", never a merge.
- **The strip on your phone** (optional, Android, with the Brief plugin's Open questions strip on): a Home screen widget with the same questions in the same words, updated every hour while your computer is awake, or by itself about a minute after a change (a second option, with no model involved, while a chat in your Brief folder is open). You read it there and answer in the chat. It lives in your own Claude account, private to you, and HQ stops updating it if it's ever shared.
- **Your own steps,** hourly, daily or on given days, in `config/hq.md`.
- **Your phone rings only for gates** (optional): a Telegram bot you make yourself, its token kept in your own keychain.

Nothing merges, sends, archives, gets deleted or spends money without your yes, typed in the chat.

Install: `/plugin install hq@brief-tools`, then `/hq:setup`. Needs the `brief` plugin; runs on a Mac with the Claude desktop app.
Turn off: `/hq:remove` (keeps your settings and queue).

Tests: `python3 -m unittest discover tests` (made-up persona Dana only).
