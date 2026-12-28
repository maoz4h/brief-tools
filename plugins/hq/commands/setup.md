---
description: Set up HQ - an hourly heartbeat for your Brief. Reads your Brief, asks only what it doesn't know, schedules the hourly run on this computer and runs it once. Run it again any time to change your answers.
---

# Set up HQ

Work with me one short question per message, and end each with the choices in words. Confirm what my Brief already answers in one line instead of asking it. Never write my answers into the plugin or any public repo. The skill's instructions are `${CLAUDE_PLUGIN_ROOT}/skills/hq/SKILL.md`; the helper is `${CLAUDE_PLUGIN_ROOT}/skills/hq/hq.py`.

## 1. Read what you already know
- Find my Brief the way the brief skill says. No Brief: HQ needs one; offer `/brief:onboard` and stop.
- HQ runs on this computer (it reads the desktop app's sessions and scheduled runs). If this session has no desktop app scheduled tasks, say so and stop.
- Read `CONTEXT.md`, `me.md`, `config/brief.md`, `tools.md` and, if it exists, `config/hq.md`. If it exists, this is a re-run: show my current settings in a short list, ask which to change, and change only those.
- Run `hq.py heartbeats` and show which installed tools HQ will check each hour.
- Check which connectors this session has: a meeting-notes one (such as Granola) and a calendar.

## 2. Ask only what's missing, one at a time
1. **Hours:** when the hourly run is on (default 08:00-23:00, my time zone from `config/brief.md`).
2. **Repos:** which of my GitHub repos to watch for pull requests ready for my yes. Offer the repos my Brief's project files name, or none.
3. **Meetings:** only if a meeting-notes connector is connected: save each new meeting into the right project file, read from its full transcript? on or off (default on). Say that a free plan may give only the summary, and then every fact is marked unchecked.
4. **Coaching:** only if Meetings is on: after a call, up to 3 private tips on how I came across, only when they'd help? on or off (default off).
5. **Meeting prep:** only if a calendar is connected: a short note before a work meeting in the next 2 hours? on or off (default on).
6. **Notify:** chat (everything stays in the chat) or telegram (a ringing alert on my phone only for something stuck or a gate, at most once per item per 6 hours). Default chat.
   If telegram: walk me through it, one step per message. I make a bot with Telegram's BotFather and send it one message. Then I run, in my own terminal (never paste the token in the chat):
   `security add-generic-password -a "$USER" -s brief-hq-telegram-token -w`
   and the same with `-s brief-hq-telegram-chat` for my chat id. Each command asks for the value, so it never lands in my shell history. Then run `${CLAUDE_PLUGIN_ROOT}/scripts/notify.sh --silent "HQ is connected"` and ask whether it arrived.
7. **Extras,** one question for all of them: "Want any of these? names, or none". Offer only the ones that can work here:
   - `Promised updates` (an email connector): when I promised someone an update by email and it's due and not sent, one line and a draft in the thread. It never sends.
   - `Meetings today` (a calendar, and the morning plugin): each of today's meetings in Morning, with the one thing to remember.
   - `Sessions to archive` (the morning plugin): once a week, the finished sessions in one yes-or-no question.
   - `Notes inbox` (a Brief inbox, and a bot or form of mine that writes notes into it): which folder. HQ quotes a note that needs a decision and asks me.
   - `Changes log`: one line for everything HQ changed, in a file of my Brief (default `log-pushes.md`).
   - `Chat notes`: every hour HQ reads what we wrote in the chats of my Brief folder on this computer, and files decisions, lists and drafts my Brief doesn't have yet. Say that it writes into my Brief without asking each time, and that every change is a commit I can undo.
   - `Evening gap check`: once each evening HQ compares the day (my queue and logs, and my sent mail and meetings when those connectors are there) with my Brief, and fills what is missing. Ask what time (default 21:00; when my Hours end earlier, it runs in the last run of the day). Say that it writes into my Brief without asking each time, that it can save mails I sent about a project that has its own folder there, and that every change is a commit I can undo. My Brief's repo must be private.
   - `Open questions` (only when the Brief plugin's Open questions strip is on: `python3 <the brief plugin folder>/scripts/open_questions.py status` says `on`; otherwise offer to turn that on first): every hour HQ adds to the strip what it finds waiting on me. Ask whether to also list pull requests, and if so for which GitHub users or organizations: mine that are ready to merge, and in my own account also other people's and mine that no checks ran on, marked so (`Open questions: <owner, owner>`; otherwise `on`).
   - `Phone widget` (only with an Android phone that has the Claude app, and the Brief plugin's Open questions strip on): the strip's questions on my Home screen, updated every hour while this computer is awake. Say plainly that the questions' words are stored in a private page of my own Claude account, that it's read only (I answer in the chat), and that the phone may take up to an hour more to show a change. Ask too how it should be updated: `hourly` (the default) or `by itself`, where a small part of this plugin sends the list within a minute or so of a change, from a chat open in my Brief folder on this computer (with none open, HQ's hourly run does it), with no model and no question to me each time. If I want it, make it in "Phone widget" below, after the config is written.
8. **Only when I'm moving an older heartbeat of my own onto HQ, or a tool is installed but not switched on yet** (don't ask otherwise): which installed tools' health checks to leave out for now (`Skip heartbeats`), and after how many minutes off HQ should treat the computer as back online (`Back online after`, 60 to 1440, default 120).
9. **Local steps:** "Anything you want checked every hour, or once a day, that no tool covers yet?" For each one, write a `### <title>` block saying what to read, what counts as wrong, when (hourly, daily, daily after HH:MM, or days of the week, optionally after HH:MM), and what to say when all is fine (usually nothing).

## 3. Write it
- Write `config/hq.md` in my Brief in this shape:

      # hq config

      Format: 1
      Updated: <today>

      - Hours: <HH:MM-HH:MM>
      - Repos: <owner/repo, owner/repo> or none
      - Meetings: on or off
      - Coaching: on or off
      - Meeting prep: on or off
      - Notify: chat or telegram
      - Promised updates: on (optional; leave the line out when off, like the next four)
      - Meetings today: on (optional)
      - Sessions to archive: on (optional)
      - Notes inbox: <folder in my Brief inbox repo> (optional)
      - Changes log: <file.md in my Brief> (optional)
      - Open questions: on, or <GitHub owner, owner> to also list pull requests (optional)
      - Chat notes: on (optional)
      - Evening gap check: on, or on <HH:MM> (optional; default 21:00)
      - Phone widget: <the widget's id> (optional; the "Phone widget" part writes it)
      - Phone widget updates: by itself (optional; default hourly)
      - Skip heartbeats: <plugin, plugin> (optional; leave the line out when none)
      - Back online after: <minutes> minutes (optional; default 120)

      ## Local steps

      ### <title>
      - When: hourly, daily, daily after HH:MM, or <days> [after HH:MM]
      - Read: ...
      - Wrong: ...
      - Fine: say nothing

- Run `hq.py check-config` on it and fix it until it prints OK. Show it to me, and fix it until I say it's right.
- If my Brief has no `queue.md`, create it with the five sections `## Proposed`, `## Approved`, `## In progress`, `## Stuck`, `## Done`, each empty, and `Updated: <today>` at the top. Run `hq.py queue` on it.
- Commit both in my Brief as one commit ("hq: setup") and push.
- **Phone widget,** only if I asked for it. If the config has a widget id already, that widget stays: never make a second one.
  1. It needs the `android-widget-builder` skill and an artifact tool that makes an artifact from a type (`create_from_type`). One of them missing: say this chat can't make widgets, leave the line out, and carry on.
  2. Run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/phone_widget.py start --out <a new folder in the scratchpad>`. It puts the widget's three files there, with an empty list.
  3. Read that skill and use only its check and publish steps on this folder: the widget is finished, so make no new design and no `look.json`. A design remark in the check is fine. If it says `Not published`, tell me and stop here: this version of the widget doesn't fit the app any more.
  4. Say what will be made (one page in my Claude account, private to me, which HQ will fill with my open questions every hour) and ask for my yes. Then publish it, named "Open Questions". Never share it, and tell me why in one line: its version history may keep earlier lists, so sharing the page later could show old questions too.
  5. Write `- Phone widget: <its id>` in `config/hq.md`, run `check-config`, commit and push. Then send the first list as section 5g of the hq skill says, with `data --force`, whatever the updates line says. If I chose updates by itself, add `- Phone widget updates: by itself` after that first list arrived; it starts in chats opened after this version of HQ was installed.
  6. Tell me how to add it, one step per message: open the widget in the newest Claude app on my phone (Android 12 or later), tap Allow, then "Add to home screen", and make it about 4 cells wide. Ask whether it shows my questions.
- **Schedule:** one durable scheduled task in the Claude desktop app, every hour at a quiet minute (say :17), that runs "run hq" in a new short session in my Brief folder. Never two of them. If one already exists from an earlier setup, update it.
- Add a "## hq" section to my Brief's `tools.md` the way the brief skill builds it.
- Add one line to my Brief's `checks.md` for tomorrow: "HQ heartbeat set up · did it stay silent on quiet hours and report what was waiting · Worse = noise every hour, or something waiting that it missed".

## 4. First run
Run HQ now, as the skill says, as if I had asked ("run hq"), and show the result. If it found nothing, say that a quiet run sends nothing, so silence is the normal case.
