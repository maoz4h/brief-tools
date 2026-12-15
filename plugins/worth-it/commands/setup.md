---
description: Set up worth-it for you - reads your Brief, asks only what it doesn't know, picks where your log and to-do live, and judges a first link. Run it again any time to change your answers.
argument-hint: "[folder for your worth-it data]"
---

# Set up worth-it

Work with me one short question per message, and end each with the choices in words. Confirm what my Brief already answers in one line instead of asking it. Never write my answers into the plugin or any public repo. The skill's instructions are `${CLAUDE_PLUGIN_ROOT}/skills/worth-it/SKILL.md`; the helper is `${CLAUDE_PLUGIN_ROOT}/skills/worth-it/worth_it_data.py` (call it with `python3`).

## 1. Read what you already know
- Find my Brief as the skill's "Where things are" says. No Brief: say worth-it works without one but its ideas can't name my projects, and offer `/brief:onboard` (install with `/plugin install brief@brief-tools`). If I say no, go on without it: my answers then go to `profile.md` in the data folder (as before), not to a config.
- Read `me.md`, `CONTEXT.md`, `tools.md`, `config/brief.md` and, if it exists, `config/worth-it.md`. If it exists, this is a re-run: show my current settings in a short list, ask which to change, and change only those.
- Look for older worth-it data: `${CLAUDE_PLUGIN_DATA}` (when it doesn't start with a dollar sign) and what `worth_it_data.py find-old` prints. Tell me what you found in one line (how many log lines, open to-do items, lessons).
- Start the tool download now, in the background, since the first link needs it: `"${CLAUDE_PLUGIN_ROOT}/skills/worth-it/ingest.sh" --setup`. Tell me it takes a few minutes once (about 700 MB, so audio is transcribed on my own computer and never sent anywhere).

## 2. Ask only what's missing, one at a time
1. **Where my data lives** (log, lessons, to-do, questions asked). Offer, in this order:
   - a private GitHub repo of my own (recommended when I have GitHub: my phone and other computers see the same log; default name `worth-it-data`, cloned to `$ARGUMENTS` or `~/Dev/worth-it-data`). Check `gh auth status`; if it fails, give me the one command to type myself (`! gh auth login --web --git-protocol https`) and wait. Then `gh repo create <name> --private --clone` into that folder. If the repo already exists, ask before reusing it. Never make it public.
   - a folder on this computer only (`$ARGUMENTS`, or the plugin's data folder `${CLAUDE_PLUGIN_DATA}` as before).
2. **About me.** Only if `me.md` doesn't already say what I do for work, what I'm building and what I care about outside work: ask for the missing part, and say I can tell my Brief chat later so every tool knows. Anything only worth-it needs goes under "About me, beyond my Brief".
3. **Never show:** kinds of posts I never want to see (optional).
4. **Answers:** language and length, if `me.md` or `config/brief.md` doesn't say (default: English, short).
5. **Brief pushes:** "When a post touches one of your projects, or an interest keeps coming back, I send one line to your Brief inbox for you to approve. On?" (default on; only with a Brief).
6. **Automatic updates** (only when worth-it is installed as a plugin): recommended. On yes, add `"autoUpdate": true` to the marketplace worth-it came from under `extraKnownMarketplaces` in `~/.claude/settings.json` (`brief-tools`, or `worth-it-skill` for older installs), change nothing else, and check the file is still valid JSON. On no, tell me the manual way (`/plugin` → Marketplaces → that marketplace → Update).
7. **Where it runs:** don't ask. Tell me in one line: it runs when I paste a link, in that chat. On a computer it works best, because Instagram, TikTok and LinkedIn often block cloud servers; on the phone it still checks the claim when it can't get the video.
8. **Weekly review:** don't ask. Tell me in one line where it will show, from `worth_it_data.py review-place`: in my Morning when the morning plugin is installed, otherwise under a verdict once a week, and that it moves to Morning by itself if I install Morning later. Only if I want something else, write it as an override.
9. **Phone** (only on a computer): "Want worth-it on your phone too? About 2 minutes." On yes, do **Phone** below after the first link.

## 3. Write it
- **Move my old data** into the chosen data folder with `worth_it_data.py move "<old>" "<data folder>"` for each old folder found, and show what it printed. It copies and never deletes. Tell me the old folder can go once I've checked, with the one command; never delete it yourself.
- Create any missing data files empty (`log.md`, `lessons.md`, `todo.md` with `## Focus`, `## Later`, `## Done`, `asked.md`), and write the top `## ` heading of the skill's `CHANGELOG.md` to `seen-version`, so I'm not told about old updates.
- **With a Brief:** write `config/worth-it.md` in it, in this shape (an old `profile.md` is first upgraded with `worth_it_data.py upgrade-config "<profile.md>" --data "<data folder>"`, then my answers are filled in):

      # worth-it config

      Format: 1
      Updated: <today>

      - Data: <data folder>
      - Data repo: <owner/name (private). After each change: commit and push.> or none
      - Phone: <repo> or none
      - Auto-updates: on, off or ask
      - Brief pushes: on or off
      - Answers: <language>, <length>
      - Never show: <kinds> or none
      - Weekly review: only if I asked for an override (in answers, Morning or off); leave the line out otherwise

      ## About me, beyond my Brief

      Only what my Brief doesn't say. Where my Brief and this differ, my Brief wins.

      <my answers, in my words, one dated bullet each>

  Run `worth_it_data.py check-config` on it and fix until it prints OK. Show it to me; fix until I say it's right. Commit it in my Brief as its own commit ("worth-it: setup") and push if the Brief has a remote. Keep `profile.md` where it was.
- **Without a Brief:** write the same answers to `profile.md` in the data folder.
- If the data folder is a repo: check it is private (`gh repo view --json visibility -q .visibility` prints `PRIVATE`; stop and tell me if not), then commit "Set up worth-it" and push; check the push succeeded.

## 4. Phone
Claude Code on the phone runs only in a cloud session on a GitHub repo. Use my data repo (create one as in step 2.1 if I chose a local folder, and move my data there first). In it:
1. Copy `plugins/worth-it/skills/worth-it/` from https://github.com/maoz4h/brief-tools (a shallow clone into a temp folder) to `.claude/skills/worth-it/`.
2. Phone sessions find data at `.worth-it/` in the repo. If my data files aren't there yet, copy them with `worth_it_data.py move "<data folder>" "<repo>/.worth-it"`, then set `- Data:` in my config to `<repo>/.worth-it`, so the computer and the phone share one log.
3. Add this section to the repo's `CLAUDE.md` (create it if missing):

       ## worth-it
       - Run the worth-it skill on every link I paste (Instagram, TikTok, YouTube, X, LinkedIn or any post), even without "worth it?".
       - My data lives in `.worth-it/`. After every change to it, commit and push straight to the default branch.
       - Updates: at the start of a session, before the first link, refresh `.claude/skills/worth-it/` from `plugins/worth-it/skills/worth-it/` in https://github.com/maoz4h/brief-tools (shallow clone, replace the folder, commit and push if anything changed). Never touch `.worth-it/` when updating.

4. Check the repo is private, as in step 3; then commit "worth-it for the phone" and push; check the push succeeded.
5. Give Claude access: open https://github.com/apps/claude/installations/select_target in my browser and tell me: pick your account → Only select repositories → the repo → Install. Only I can do this tap; wait for me to say done.
6. Note `Phone: <repo>` in my config, and tell me: in the Claude app → Code, start a session on that repo and paste a link.
If a step fails, stop and tell me exactly which one and what I can do by hand.

## 5. Test run, then tell my Brief
- Ask me for a link I've been meaning to check (or offer a public one). Judge it with the skill, for real: this is the test run. Show the verdict and confirm the log line landed in the data folder (and was pushed, when it's a repo).
- With a Brief: add or update a worth-it section in my `tools.md` (between the generated markers if they exist): what it does, on demand on this computer (and the phone repo if any), where my data lives, that it reads my Brief and sends Focus or Later items that touch a project to my Brief inbox. Commit it with the config.
- End with three lines: how to use it (paste a link), how to change answers (`/worth-it:setup` again), and that `/worth-it:remove` turns it off and keeps my data.
