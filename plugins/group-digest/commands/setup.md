---
description: Set up group-digest - your kids' WhatsApp groups summed up, calendar reminders on your yes, and your own children's photos found on your Mac. Walks the Python env, the WhatsApp link, Google Photos, reference photos and the night jobs one step at a time. Run it again any time to change your answers.
---

# Set up group-digest

Work with me one short question per message, and end each with the choices in words. For anything I do by hand, one step per message, and check it worked before the next. Confirm what my Brief already answers in one line instead of asking it. Never write my answers into the plugin or any public repo. Never ask for a password in the chat. Never open, view or describe a photo of my children: you only see what the scripts print.

`S=${CLAUDE_PLUGIN_ROOT}/skills/group-digest/scripts`. The skill is `${CLAUDE_PLUGIN_ROOT}/skills/group-digest/SKILL.md`.

## 1. Read what you already know
- Find my Brief the way the brief skill says. No Brief: group-digest needs one; offer `/brief:onboard` and stop.
- Not on a Mac: say group-digest runs on a Mac (the faces and the WhatsApp link stay on it) and stop.
- Read `CONTEXT.md`, `config/brief.md` (time zone, language), `tools.md` and, if it exists, `config/group-digest.md`. If it exists, this is a re-run: show my settings in a short list, ask which to change, change only those, then go to step 6. If I say "refresh the night jobs", or `$PY $S/schedule.py copy-check` prints `OLD`: show me `schedule.py install --config <file>` (it writes nothing without `--yes`), and on my yes run it with `--yes --load`, then `copy-check` again until it says `OK`. That one needs no other question.

## 2. Say the risks plainly, once
In three short lines: the night read uses WhatsApp Web as a linked device, which WhatsApp may treat as automation (it stops and pauses at the first warning, and never sends anything); it handles photos of my children, which are matched only on this Mac and never sent to any model; chats never leave the Mac. Ask "Go on? yes or no". On no, stop.

## 3. The data folder and the Python env (one step per message)
1. **Data folder:** `python3 $S/settings.py where`. Default `~/.local/share/brief-group-digest`. Ask whether that's fine. A different one: `python3 $S/settings.py set-data <folder>` (it refuses a folder inside the plugin, outside my home folder, in a cloud-synced folder such as iCloud Drive or Dropbox, or one that already holds other things: pick a new or empty folder). The backup may include it (it holds my children's reference photos, so only an encrypted backup).
2. **uv:** `command -v uv`. Missing: I run `brew install uv` in my own terminal. No `brew` either (a new Mac doesn't have it): it is the Mac's standard installer; I install it first by pasting the one command from https://brew.sh into my own terminal.
3. **Env and models:** `bash ${CLAUDE_PLUGIN_ROOT}/skills/group-digest/setup.sh` (needs network, about a minute). It makes the venv and downloads the two OpenCV face models from their upstream, keeping each only if its pinned hash matches. It ends with `OK: opencv` and `DATA=`. From here, `PY` is the `VENV=` folder from `settings.py where` plus `/bin/python`.

## 4. Ask only what's missing, one at a time
1. **Groups:** which groups to read (at most 10 in WhatsApp Web). For each: a short name, whose group it is (a label per child, a nickname is enough; never a full name), the exact WhatsApp title (if it should be read at night), and the mode: `photos and notices` (a kids' group: its notices are read and its photos matched) or `notices` (a town or events group: text only, nothing downloaded). An older config that says `mode: photos` means the same as `photos and notices` and keeps working.
2. **Albums:** for each photos group, the Google Photos album title (one per class per school year; both groups of one kindergarten can share one). Skip if I don't want photos uploaded.
3. **Calendar:** which calendar gets reminders (list them with the calendar connector's `list_calendars`; a calendar shared with the other parent works). Default primary.
4. **Reminder time:** the evening reminder before a school day (default 20:00).
5. **Night jobs:** the album run time (default 19:00, or off), the night read time (default 23:00, or off) and its window (a random start within up to 7 hours, default 7), and the wake time (default two minutes before the night read, or off). Then ask once: "Also a short evening read of one group at a set time, with no window, so a change for tomorrow shows up before the evening? yes or no" (default no). On yes, ask the time and which groups, and write `- Evening read: <HH:MM>` and `| evening: yes` on those groups.
6. **Board:** does the kindergarten use a Padlet board (other boards can't be read)? If yes, its address, which group it belongs to, and whether I want it checked every day (default 19:30, after the album run; or off).
7. **Known events:** only with a calendar connector: "Leave out notices about something that's already in one of your calendars? You still see what's new about it. yes or no". Yes is `Known events: hide`; no is no line.
8. **Weekly plan:** only with a calendar connector and the `morning` plugin, and only if a class sends a weekly plan as a PDF: "Add the weekly plan's reminders to your calendar without asking each week? Every day is checked against the plan, and any doubt is asked. The first plan of each class still asks. yes or no". If that calendar is shared, say that a mistake would show for the others too. Yes is `Weekly plan: add`; no is no line.
9. **What to wear:** only with a calendar connector and in the Claude desktop app: "An evening reminder of what each child should wear tomorrow, from the weather, the day's plan and their activities? yes or no" (default no). If that calendar is shared, say that the others will see it. On yes, one question per message:
   - The town where the child spends the day. Write its coordinates yourself, two decimals, next to its name: `Springfield (39.80, -89.64)`. Never look the town up online: only the coordinates may leave the Mac, to the forecast service Open-Meteo. Not sure of them: ask me to copy them from a map.
   - For each child: "Which names or nicknames does the calendar use for <label>, and which name does the weekly plan use?" The config label is often none of them, and an activity whose title has no name I know gets no advice. Also ask which name to show in the reminder, if there are several. They are saved in step 11, on this Mac only.
   - The school days and hours, if `Sunday-Friday` (Hebrew) or `Monday-Friday` (otherwise) and `08:00-16:00` aren't right.
   The reminder comes at my `Reminder time`, which must be between 12:00 and 23:00.
10. **Photos:** "After your matched photos are found, where should they live? (a) upload to Google Photos, then delete the Mac copy after 12 hours, (b) keep them in a folder on this Mac (default ~/Pictures/group-digest), (c) both." That is `upload-then-delete`, `keep` or `both`. No answer means `keep` (nothing is ever deleted). For (b) or (c), ask whether the default folder is fine; another one goes in a `Photos folder:` line (inside my home folder).

## 5. Write it
Write `config/group-digest.md` in my Brief in this shape:

    # group-digest config

    Format: 1
    Updated: <today>

    - Time zone: <from config/brief.md>
    - Calendar: primary
    - Reminder time: 20:00
    - Album run: 19:00
    - Night read: 23:00
    - Evening read: <HH:MM, only on a yes>
    - Night window: 7
    - Wake time: 22:58
    - Auto upload: no
    - Learn deletions: no
    - Photos: <upload-then-delete, keep or both>
    - Photos folder: <a folder, only if I named one>
    - Known events: hide
    - Weekly plan: add
    - What to wear: on
    - Weather place: <town> (<latitude>, <longitude>)
    - School days: <Sunday-Friday>
    - School hours: <08:00-16:00>
    - Board: <address>
    - Board group: <group name>
    - Board check: <HH:MM or off>

    ## Groups
    - <name> | child: <label> | whatsapp: <exact title> | mode: photos and notices | album: <album title>
    - <name> | whatsapp: <exact title> | mode: notices

Leave out the three `Board` lines without a board (step 4.6), and `Photos folder`, `Known events`, `Weekly plan`, `Evening read` and the four lines from `What to wear` to `School hours` unless I chose them (`School days` and `School hours` only when they differ from the defaults). The data folder is not written here: it lives on the Mac (step 3).

Run `python3 $S/settings.py check-config <file>` and fix it until it prints OK. Show it to me and fix it until I say it's right. Then `python3 $S/settings.py sync --config <file>` (it copies the settings into the data folder; the night jobs re-read the file when it changes). Commit and push my Brief ("group-digest: setup").

## 6. Reference photos (one child per message)
For each child label: "Drop 3 to 6 recent photos of <label>, face clearly visible, alone in the frame. Only your own photos." Then `$PY -I $S/digest.py enroll --name <label> <files>` and show the per-file result (`ADDED` or `SKIP`). Don't open the photos. Fewer than 3 added: ask for more.

## 7. WhatsApp (pick one)
- **Exports only:** in the WhatsApp app or the phone, a group's Export chat, With media, then drop the zip in a chat with me. Nothing else to set up.
- **Night read in WhatsApp Web:** one step per message.
  1. `$PY -I $S/wa_run.py link` opens Chrome on this Mac with its own profile. On my phone: WhatsApp, Settings, Linked devices, Link a device, and scan the code. It prints `LINKED`.
  2. `$PY -I $S/wa_run.py check-titles` prints each configured title and whether it was found (and the nearest one if not). Fix the titles in the config until all are found, and sync again.
  3. `$PY -I $S/wa_run.py --dry` reads and counts only; show the counts.

## 8. Google Photos (optional; I do the clicks)
One step per message:
1. In Google Cloud, in a project of my own: APIs & Services, Library, "Photos Library API", Enable.
2. Credentials: Create credentials, OAuth client ID, Desktop app. Download the JSON. If sign-in later says a scope isn't allowed, add the two photoslibrary scopes (appendonly, readonly.appcreateddata) under Data access.
3. `$PY -I $S/digest.py gphotos-login --client-json <the file>` (or `--from-rclone <remote>` to reuse an rclone remote's client). The browser opens; I sign in. Google may say the app is unverified: it's my own, Advanced, continue. The client and token go only to my keychain; never print or read them. Then I can delete the downloaded JSON.
4. `status` should say `GOOGLE_PHOTOS: signed in`. Ask whether uploads may run without asking each time (`Auto upload: yes` in the config, then sync). The night jobs upload only with it on, and only with `Photos: upload-then-delete` or `both` (`keep` never uploads). The album run is installed only with a `Board group` and `Auto upload: yes`; otherwise `schedule.py plan` says it is skipped.

## 9. Night jobs and the wake time (only after my yes)
Run `python3 $S/schedule.py plan --config <config/group-digest.md>` and show me its whole output: the launchd files word for word, the commands, and the wake line. Ask "Install these night jobs? yes or no". Only on my typed yes: `python3 $S/schedule.py install --config <file> --yes --load`. On no: write nothing. If there is a wake line, I run it myself in my own terminal (it asks for my Mac password); never run sudo for me.

## 10. Board check (only with a `Board check` time)
With `Auto upload: no`, tell me the check covers notices only: Morning says when there are new albums, but nobody looks for my children in them.
Claude has to read the notices, so this is a scheduled task in the Claude desktop app and not a launchd job. If this session has no desktop app scheduled tasks, say so, set `Board check: off` and go on.
1. Make a new scratch folder and run `$PY -I $S/board.py read --out <it>`: it reads the board in a hidden Chrome that is signed in to nothing, and must print `READ:` with the number of posts. Delete the folder after. `NOT_READ=sign-in` or `captcha`: this board can't be read without an account or a person, so say so, set `Board check: off` and go on; never sign in or solve a check. `no-browser`: Chrome is missing; the check then uses the built-in browser, which can fail when many tabs are open, so suggest installing Chrome. `config`: the address isn't a Padlet board. Anything else: this board can't be read; `Board check: off`.
2. Show me the task before making it: every day at the `Board check` time, in my Brief folder, with the prompt "Run /group-digest:board as a scheduled run. Silent." Create it only on my typed yes. Never two of them: update one from an earlier setup, and if I already have another job that checks this board, show it and ask whether to stop it first.
3. Run the task once (this is the first real check, so don't run `/group-digest:board` before it: a check already done today makes the task stop early) and check `$PY -I $S/board.py health` prints `OK` after it. `FAILED: no-browser`: Chrome didn't start in the scheduled run and there was no built-in browser either. Then offer to have the task ask my main Brief chat to run `/group-digest:board`, or set it to off.

## 11. What to wear (only with `What to wear: on`)
Claude has to write the calendar, so this is a scheduled task in the Claude desktop app, like the board check. If this session has no desktop app scheduled tasks, say so, set `What to wear: off`, sync and go on.
1. `$PY -I $S/wear.py weather` prints tomorrow's forecast for the place and its time zone. Show me both and ask whether that looks like our town. `NO_FORECAST`: try once more in a minute; still nothing, go on and say it couldn't be checked.
2. Save each name from step 4 with `$PY -I $S/wear.py name --child "<label>" --as "<name>"`, one call per name: each adds one and keeps the earlier ones. Add `--title` for the name I want to see in the reminder. `--drop` takes a wrong one out.
3. `$PY -I $S/wear.py when` prints the time of the task, 45 minutes before the reminder time. Show me the task before making it: every day at that time, in my Brief folder, with the prompt "Run /group-digest:wear as a scheduled run. Silent." Say that each evening it adds or updates one reminder per child without asking, and touches no other event. Create it only on my typed yes. Never two of them: update one from an earlier setup, and move it when the reminder time changes.
4. Offer to run `/group-digest:wear` once now, in this chat, so I see tomorrow's reminder and allow the calendar tools. It also asks about a name it doesn't know, in a weekly plan or an activity. The evening run then updates the same reminder.
5. Say that the Mac must be awake with the Claude app open at that time. A run that starts late still gives the reminder, up to 23:30.

Turning it off: `What to wear: off`, sync, and stop the task on my yes.

## 12. Finish
- Add a "## group-digest" section to my Brief's `tools.md` the way the brief skill builds it (what it does, that it runs on the Mac, where its settings are). No group names or child labels there.
- Add one line to my Brief's `checks.md` for the day after the first night: "group-digest set up · the night read ran and Morning showed the groups' notices · Worse = a WhatsApp warning, or no log line from last night".
- Offer a first run now: "Drop an exported chat, or run the night read once now?"

## Moving from an older private copy
If I ran group-digest before from a private copy (a skill folder with `private/`, `models/` and `.venv`), move, don't copy, one step per message, after my yes for each:
1. Stop and remove the old launchd jobs (show their names first).
2. Move the old `private/` folder to `<data folder>/private` and `models/` to `<data folder>/models` (`mv`, same Mac, nothing leaves it). Don't move the old venv: step 3 makes a new one.
3. Move the old WhatsApp Chrome profile folder to `<data folder>/wa-profile`, only while Chrome isn't running on it (then no relink is needed).
4. Write `config/group-digest.md` from the old local config's groups, children, albums, calendar and reminder time (step 5), then sync: settings that only the Mac knows (thresholds, album ids, what was already uploaded) stay.
5. Install the night jobs (step 9). The old skill folder is then left for me to delete myself.
