---
description: Set up safety-net - a nightly encrypted backup of the folders you choose to your own cloud drive, a daily check, your Claude settings in the backup, a lost-laptop page and a monthly portability drill. Mac only. Run it again any time to change your answers or refresh the nightly script.
---

# Set up safety-net

Work with me one short question per message, and end each with the choices in words. For anything I do by hand, one step per message, and check it worked before the next. Confirm what my Brief already answers in one line instead of asking it. Never write my answers into the plugin or any public repo. Never ask for a password in the chat: I type it in my own terminal. The skill is `${CLAUDE_PLUGIN_ROOT}/skills/safety-net/SKILL.md`; the helper is `${CLAUDE_PLUGIN_ROOT}/skills/safety-net/safety_net.py`.

## 1. Read what you already know
- Find my Brief the way the brief skill says. No Brief: safety-net needs one; offer `/brief:onboard` and stop.
- Not on a Mac: say safety-net runs only on a Mac (a cloud-only setup has nothing local to back up) and stop.
- Read `CONTEXT.md`, `config/brief.md`, `tools.md` and, if it exists, `config/safety-net.md`. If it exists, this is a re-run: show my current settings in a short list, ask which to change, change only those, then go to step 4 (the nightly script copy is refreshed there, which is how an update reaches the night run).

## 2. The tools and the remote (one step per message)
1. `restic` and `rclone`: check with `command -v`. Missing: I run `brew install restic rclone` in my own terminal.
2. **Remote:** "Which cloud drive should hold the backup?" Any rclone backend works (Google Drive, Dropbox, OneDrive, S3, a NAS). Then I run `rclone config` in my own terminal to make a remote (for Google Drive, the `drive.file` scope lets it see only files it created). Ask the remote's name; check it with `rclone lsd <remote>:` (no output or a list is fine; an error means the sign-in didn't work).
3. **Password:** "Pick a backup password and save it in your password manager first. Without it, nobody can open the backup, you included." Then I run, in my own terminal, `security add-generic-password -s safety-net-restic -a restic -w` (it asks for the password twice; nothing shows). Check with `security find-generic-password -s safety-net-restic >/dev/null && echo found` (never with `-w`).

## 3. Ask only what's missing, one at a time
1. **Folders:** which folders to back up, inside my home folder only (suggest `~/Documents` and the folder my repos are in; my Brief may say where). A whole home folder works too, but is bigger.
2. **Excludes:** offer the usual build and cache folders (`node_modules`, `.cache`, `.next`, `dist`, `build`, `.venv`, `.DS_Store`) and ask what else to leave out.
3. **Time:** when the nightly backup runs (default 02:30, my time zone from `config/brief.md`). If the Mac sleeps then, it runs when it wakes.
4. **Settings copy:** copy my Claude settings (CLAUDE.md, settings, memory, scheduled-task prompts, skills, the installed-plugins list) into the backup, with anything named like a secret left out? Default yes.
5. **Keep:** how many copies to keep (default `daily 7, weekly 4, monthly 12`).
6. **Check:** how old the last good backup may be before Morning and the heartbeat say something (default 30 hours).
7. **Pages:** where my lost-laptop page and portability page live in my Brief (default `docs/lost-laptop.md` and `docs/portability.md`). A page that doesn't exist yet: copy it from `${CLAUDE_PLUGIN_ROOT}/templates/`, put today's date on its Updated line, and say I fill it in myself (names only, never a password or key). Offer to help fill it now or later.
8. **Drill:** when the portability drill comes due (default `monthly 1`; or `monthly first <day>`, or `off`).

## 4. Write it
- Write `config/safety-net.md` in my Brief in this shape:

      # safety-net config

      Format: 1
      Updated: <today>

      - Remote: <rclone remote name>
      - Remote folder: laptop-backup
      - Password item: safety-net-restic
      - Time: 02:30
      - Max age: 30
      - Keep: daily 7, weekly 4, monthly 12
      - Settings copy: yes
      - Lost-laptop page: docs/lost-laptop.md
      - Portability page: docs/portability.md
      - Drill: monthly 1
      - Drill log: docs/safety-net/drills.md

      ## Folders
      - ~/Documents
      - ~/<the folder with my repos>

      ## Excludes
      - node_modules
      - .cache

- Run `safety_net.py check-config` on it and fix it until it prints OK. Show it to me, and fix it until I say it's right.
- First setup only: create the encrypted repository with `safety_net.py init --config <config/safety-net.md>` (restic reads the password from the keychain). "already initialized" on a re-run is fine.
- **Schedule (only after my yes):** run `safety_net.py plan --config <config/safety-net.md>` and show me its whole output: the script copy and the launchd file it will write, word for word, and the two launchctl commands. Ask "Install this nightly backup? yes or no". Only on my typed yes: `safety_net.py install --config <config/safety-net.md> --yes --load`. On no: write nothing and say I can run setup again.
- **Full Disk Access:** without it restic can't read Documents and some other folders. One step per message: open System Settings > Privacy & Security > Full Disk Access, press +, press Cmd+Shift+G and paste the path `realpath "$(command -v restic)"` prints, and switch it on. Say that a restic upgrade changes the path, so after `brew upgrade restic` it has to be added again (or `brew pin restic`).
- Commit `config/safety-net.md` and any new page in my Brief ("safety-net: setup") and push.
- Add a "## safety-net" section to my Brief's `tools.md` the way the brief skill builds it.
- Add one line to my Brief's `checks.md` for the day after the first night: "safety-net set up · the first nightly backup ran and Morning said nothing · Worse = no status line, or a Full Disk Access warning".

## 5. First run
Ask whether to run the first backup now (the first one can take an hour or more; later ones only send what changed). On yes, run `safety_net.py backup --config <config/safety-net.md>` and show the status line. Then `safety_net.py check --config <config/safety-net.md>` and show the result. If the drill is due, offer it (it can wait).
