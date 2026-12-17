---
description: Set or change your Brief's settings (config/brief.md) - where your tools run by default, which updates you get, and the inbox your tools write to. Run it again any time; it also upgrades an old settings file.
argument-hint: ""
---

# Brief setup

This is the Brief plugin's setup, the same shape every Brief tool's setup has (Brief interface v2, part 6). It sets three things in `config/brief.md` in my Brief. It never changes anything else in my Brief, and asks one question at a time.

## 1. Find my Brief

Find it the way `/brief:status` does (the "read ... CONTEXT.md" line in my global CLAUDE.md, else `~/Dev/brief`). If there's no Brief, say "No Brief yet. /brief:onboard builds it and runs this setup at the end." and stop. Pull it first if it has a remote (`git pull --ff-only`).

## 2. Read what's already there

Run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/config.py upgrade <Brief>/config/brief.md`. It reads any older format (or no file at all) and prints the current one with every value it could keep; defaults fill the rest. Use that as the starting point. If it says the file is newer than this plugin, tell me to update the plugin and stop.

Also read `me.md` and `CONTEXT.md`: if they already answer something below, confirm it in one line instead of asking.

## 3. The three settings, one at a time

Show each in one line with its current value. Ask only about a value that is `ask` or that I want to change; a value already set is confirmed, not asked again.

1. **Runs by default** (`mac` or `cloud`). Ask, with a recommendation: if my Brief is on GitHub, "Where should your tools run when they can run in either place? I recommend the cloud: they run on time even when this computer is off or asleep. On this computer they run only while it's awake at their times. Tools that read sites which block cloud servers, or that need your own sign-in, stay on this computer anyway. cloud or mac". If my Brief isn't on GitHub, recommend mac and say why in one line (a cloud run needs the Brief on GitHub). Every tool's setup shows this as its default and still asks, with its own recommendation.
2. **Channel** (`stable` or `main`). Confirm: "Updates: stable, dated releases that ran a few days on the maker's own setup first. Say 'main' to get every change the day it lands." Change it only if I say so.
3. **Brief inbox** (`<owner>/<repo>` or `none`): the private repo tools send what they learned to, so nothing writes my Brief directly. If I have one, confirm its name. If not and my Brief is on GitHub, ask: "Tools can send what they learn to a private inbox repo; nothing goes into your Brief without your yes. Make a private repo <owner>/brief-updates for it? yes or no". On yes: check `gh repo view <owner>/brief-updates` first and never touch an existing repo; then `gh repo create brief-updates --private` with one `inbox/.gitkeep`, and confirm it prints PRIVATE with `gh repo view <owner>/brief-updates --json visibility --jq .visibility`. On no: `none`.

## 4. Write it

Write the result to `<Brief>/config/brief.md` (create `config/` if missing). Then run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/config.py check <Brief>/config/brief.md`; if it lists a problem, fix it before going on. Show me the file and commit only it: `git commit -m "brief: settings" -- config/brief.md`. Push if the Brief has a remote.

## 5. Test it

Run the plugin's session-start hook from my Brief folder (`bash ${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh`) and check its output holds the Brief rules. Then say in at most three lines: the three settings, that the rules load in every new session, and "Run /brief:setup again any time to change these."

## 6. tools.md

If my tools.md has no `## brief` section, add one: "brief: the base. Every chat reads this Brief first and follows its house rules. Settings: config/brief.md. Runs: wherever the chat runs." Then run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/tools_md.py update <Brief>/tools.md` to refresh the generated "How they cooperate" part. Commit it with "tools: brief".

Never put a password, key or token in config/brief.md; a setting may name a secret, never hold it.
