# What's new in HQ

Newest first. The first line under each date is what users see after an update, so keep it to one plain sentence.

## 2026-12-29 (1.9.1)
A question you answered on the strip stays off it for a day, instead of coming back with the next hourly run.
- hq 1.9.1, with the Brief plugin 0.18.1 (which writes your answers down; with an older one nothing changes). The same question from the same source isn't added again for 24 hours. New words make it a new question. The run also reads the list again after asking GitHub, so an answer you gave meanwhile isn't undone.

## 2026-12-28 (1.9.0)
A new option, off until you turn it on: the phone widget's list updates by itself, about a minute after it changes.
- hq 1.9.0. `Phone widget updates: by itself` (`/hq:setup`; the default stays `hourly`). A small part of the plugin sends the list from a chat open in your Brief folder, with no model involved; with none open, the list goes when HQ's hourly run opens one. It never sends when your Claude settings name another server like the app's own page server. Before each upload it checks that the page is private to you, and stops when it isn't. Only one chat sends at a time, a burst of changes goes up once, and an unchanged list is sent again after 6 hours. If it keeps failing for two hours, HQ's hourly run tells you why, once a day.

## 2026-12-27 (1.8.0)
A new option, off until you turn it on: your open questions on your Android phone's Home screen.
- hq 1.8.0. `Phone widget` (`/hq:setup`). The same questions as the Brief strip, in the same words, with how long each has waited. A tap shows the whole question or opens its pull request; you answer in the chat. HQ's hourly run updates it while your computer is awake, and the widget says so when its list is over 12 hours old. Setup makes the widget in your own Claude account, private to you. Only the questions, their short answers and pull request links are sent, never their context lines, and keys and passwords it recognizes are hidden. Questions in Hebrew or Arabic read from the right.

## 2026-12-27 (1.7.0)
A new option, off until you turn it on: once each evening HQ compares your day with your Brief and fills what is missing.
- hq 1.7.0. `Evening gap check: on`, or `on 20:30` for another time (default 21:00; `/hq:setup`). When your Hours end earlier, it runs in the last run of the day, and an evening your computer was off is checked in the next run. It reads your queue, your logs and your Brief's own history, and your sent mail and meetings when those connectors are there. A fact that sits only in the queue also goes into its project's file, a mail you sent about a project that has its own folder is saved there, and lines of CONTEXT.md older than their project's file are checked. Nothing is guessed: when two sources disagree it asks you one question. It writes only when your Brief's repo is private. Each change is a commit in your Brief.

## 2026-12-25 (1.6.0)
A new option, off until you turn it on: HQ can file what you decided in a chat and never wrote down.
- hq 1.6.0. `Chat notes: on` (`/hq:setup`). Every hour HQ reads what was written in the chats of your Brief folder since the last check and writes the decisions, lists, drafts and open questions your Brief is missing. Only what you typed counts as your decision. Scheduled runs, tool output and terminal commands are left out, and keys and passwords are hidden before anything is read. Each change is a commit in your Brief.

## 2026-12-23 (1.5.0)
The strip of open questions now also lists other people's pull requests in your own repos, and yours that no checks ran on, always as "Look at", never as "Merge".
- hq 1.5.0. Only for your own GitHub user on the `Open questions:` line; for an organization it still lists only yours. "Look at it" hides the pull request from the strip for a day, like "Not yet". Drafts, bots, conflicts, and failed or running checks stay out. HQ writes up to three short context lines with its questions, shown on the card (Brief plugin 0.15.0). An unanswered Morning goes first on the list. A pull request whose checks were all skipped counts as one with no checks. HQ's own "Merge? yes or no" question is now only for your own pull requests; for anyone else's it says whose it is and offers a look. Nothing to do.

## 2026-12-23
HQ now notices any session that stopped on a question for you, not only the ones it started itself.
- hq 1.4.1. Before, only sessions the main chat started that were still running with no activity counted, so a side chat that finished its turn with a question never showed, on the strip or in a message. Now every session from the last 3 days counts; a settled question (its pull request merged or closed) is left out. HQ reads the last few messages of those sessions, on your computer.

## 2026-12-22
If you turn on the Brief plugin's open-questions strip, HQ can now fill it every hour with your pull requests ready to merge, sessions waiting on you and Morning's unanswered cards.
- hq 1.4.0. `Open questions: on` in `config/hq.md` (or `Open questions: <GitHub owner, owner>` to also list your own pull requests whose checks passed). The strip itself, and turning it on, are in the Brief plugin (0.14.0); without it this does nothing. Sessions are passed to `scripts/open_questions_sync.py` as a JSON file, never on the command line.

## 2026-12-21
HQ can now remember updates you promised people by email: when one is due and you haven't sent it, you get one line and a draft in the thread, never sent for you.
- hq 1.3.0. All new options are off until you turn them on (say "what can I turn on?" or run `/hq:setup`): `Promised updates`, `Meetings today` and `Sessions to archive` in Morning, `Notes inbox` and `Changes log`.
- Before a session is archived on your yes, anything worth keeping from it is saved first.

## 2026-12-20
HQ can now leave out a tool that's installed but not switched on yet, lets you set when it counts the computer as back online, and stays quiet about a stuck item until the check date it names.
- hq 1.2.0. Two optional lines in `config/hq.md`: `Skip heartbeats: <plugin, plugin>` and `Back online after: <minutes> minutes` (60 to 1440, default 120). `hq.py last-run` adds ` away` when the gap is longer; `hq.py stuck-due` lists the Stuck items to mention today. No config change needed: without the new lines the 2-hour default stays. A cloud note already filed in `outbox/done/` is no longer copied back from an old `claude/*` branch (`hq.py outbox-known`), and "Archive it?" is asked once per session, never about the main chat. An empty optional line no longer reads the next line as its value.

## 2026-12-17
HQ no longer lists the outbox's README as a cloud note, and checks each note item by its own words, not just its project's name.
- hq 1.1.1. `outbox-check` reads notes written one item per line (`- type: ... · subject: ...`) as separate items, like brief-learn 0.9.1.

## 2026-12-17 (1.1.0)
HQ now picks up the notes a cloud chat leaves while your computer is off, and files each one only after checking that everything in it reached your Brief.
- hq 1.1.0. When the brief plugin's `Outbox folder` is set, each heartbeat does the "For HQ" items that need no decision, puts the rest in your queue, and moves a note to `outbox/done/` only once every "For Brief" item is really in the file brief-learn named; a missing one is written first.

## 2026-12-16
HQ is now a plugin: an hourly heartbeat that checks your tools, tells you what waits on you, moves your queue and saves your meetings, and stays silent when nothing changed.
- Run `/hq:setup` to pick the hours, the repos, meetings and prep, and steps of your own.
