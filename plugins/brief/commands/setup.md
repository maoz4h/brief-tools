---
description: Set or change your Brief's settings (config/brief.md) - where your tools run by default, which updates you get, the inbox your tools write to, and when brief-learn reads it. Run it again any time; it also upgrades an old settings file.
argument-hint: ""
---

# Brief setup

This is the Brief plugin's setup, the same shape every Brief tool's setup has (Brief interface v2, part 6). It sets `config/brief.md` in my Brief and, when I say yes, schedules brief-learn. It never changes anything else in my Brief, and asks one question at a time.

## 1. Find my Brief

Find it the way `/brief:status` does (the "read ... CONTEXT.md" line in my global CLAUDE.md, else `~/Dev/brief`). If there's no Brief, say "No Brief yet. /brief:onboard builds it and runs this setup at the end." and stop. Pull it first if it has a remote (`git pull --ff-only`).

## 2. Read what's already there

Run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/config.py upgrade <Brief>/config/brief.md`. It reads any older format (or no file at all) and prints the current one with every value it could keep; defaults fill the rest. Use that as the starting point. If it says the file is newer than this plugin, tell me to update the plugin and stop.

Also read `me.md` and `CONTEXT.md`: if they already answer something below, confirm it in one line instead of asking.

## 3. The settings, one at a time

Show each in one line with its current value. Ask only about a value that is `ask` or that I want to change; a value already set is confirmed, not asked again.

1. **Runs by default** (`mac` or `cloud`). Ask, with a recommendation: if my Brief is on GitHub, "Where should your tools run when they can run in either place? I recommend the cloud: they run on time even when this computer is off or asleep. On this computer they run only while it's awake at their times. Tools that read sites which block cloud servers, or that need your own sign-in, stay on this computer anyway. cloud or mac". If my Brief isn't on GitHub, recommend mac and say why in one line (a cloud run needs the Brief on GitHub). Every tool's setup shows this as its default and still asks, with its own recommendation.
2. **Channel** (`stable` or `main`). Confirm: "Updates: stable, dated releases that ran a few days on the maker's own setup first. Say 'main' to get every change the day it lands." Change it only if I say so.
3. **Brief inbox** (`<owner>/<repo>` or `none`): the private repo tools send what they learned to, so nothing writes my Brief directly. If I have one, confirm its name. If not and my Brief is on GitHub, ask: "Tools can send what they learn to a private inbox repo; nothing goes into your Brief without your yes. Make a private repo <owner>/brief-updates for it? yes or no". On yes: check `gh repo view <owner>/brief-updates` first and never touch an existing repo; then `gh repo create brief-updates --private` with one `inbox/.gitkeep`, and confirm it prints PRIVATE with `gh repo view <owner>/brief-updates --json visibility --jq .visibility`. On no: `none`. Keep `Inbox folder: inbox` unless my inbox repo already uses another folder.
4. **brief-learn** (`Learn:` times, or `off`): the run that reads the inbox, writes checked facts into my Brief, and puts the rest in one pull request for my yes. Only when I have an inbox or my Brief is on GitHub. Ask: "brief-learn can read what your tools sent twice a day, at 07:30 and 20:30, and keep your Brief current. Anything that isn't a checked fact waits in one pull request for your yes. Turn it on? yes, other times, or no". Yes: `07:30, 20:30`; other times: the HH:MM times I give, comma separated; no: `off`.
5. **Where brief-learn runs** (`Learn runs:`), only when it's on. Recommend the cloud when my Brief and inbox are on GitHub: "It runs on time even when this computer sleeps. cloud or mac". Otherwise mac, saying why in one line. Default: the `Runs by default` answer.
6. **Outbox folder** (`outbox` or `none`): confirm, don't ask. "A cloud chat on your Brief leaves one notes file in outbox/ instead of editing your Brief; brief-learn picks it up." Keep `outbox` unless I say none.
7. **What else brief-learn reads**, only when it's on. Confirm in one line each, change only what I ask:
   - `Learn repos` (`sources` or `all`): "It reads the repos named under Sources in your project files. Say 'all' to also read every repo checked out next to your Brief (like the repos attached to its cloud routine)."
   - `Learn signals only` and `Learn skip` (repo names, comma separated, or `none`): if a repo it would read holds private data (a viewing list, your children's groups, family details), ask: "Should brief-learn skip <repo>, or read it only for run facts (a run happened, a pull request merged), never its content? skip, signals or read".
   - `Push log` (a file in your Brief, or `none`): if your Brief has a file where your main chat logs what it built (Morning's `Push log` setting names one), confirm it: "brief-learn checks your Brief says each line in <file>." Otherwise `none`, not asked.

8. **In Morning**, only with the morning plugin, one question: "Should Morning also show brief-learn's proposals so you answer them there, and once a week the Brief lines that got old? both, proposals, review, or none". Write `Proposals in Morning: on` and `Weekly review: on` for what I pick, and no line for the rest. When I pick proposals, ask one more: "When every change in it is a plain fact Morning checked itself, should it merge without asking? Decisions, money, people's details and anything unsure still wait for you. yes or no". Yes: `Merge sure proposals: on`; no: no line.

## 4. Write it

Write the result to `<Brief>/config/brief.md` (create `config/` if missing). Then run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/config.py check <Brief>/config/brief.md`; if it lists a problem, fix it before going on. Show me the file and commit only it: `git commit -m "brief: settings" -- config/brief.md`. Push if the Brief has a remote.

## 5. Schedule brief-learn (only when `Learn:` has times)

One schedule, never two; if one exists from an earlier setup, update it, and when `Learn:` is now `off`, offer to remove it.
- **cloud:** a scheduled cloud routine (the schedule skill, or claude.ai/code Routines) at each time on the `Learn:` line in my time zone, with my Brief repo and my inbox repo attached, whose prompt is "run brief-learn". Its environment needs the brief plugin, or a checkout of brief-tools so the skill's files are there.
- **mac:** one scheduled task in the Claude desktop app at those times, in my Brief folder, that runs `/brief:learn`. Say once that it runs only while this computer is awake.
Then add one line to my Brief's `checks.md` for two days from now: "brief-learn scheduled · did both runs leave a run line, and did each item they read say where it went · Worse = a missing run, or an item that went nowhere".

If my Brief has no log file yet (the `Learn log:` line, default `log.md`), create it with one line, `# Log`, and commit it with the settings.

## 6. Test it

Run the plugin's session-start hook from my Brief folder (`bash ${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh`) and check its output holds the Brief rules. If brief-learn is on, run it once now (`/brief:learn`) and show its summary. Then say in at most three lines: the settings, that the rules load in every new session, and "Run /brief:setup again any time to change these."

## 7. tools.md

If my tools.md has no `## brief` section, add one: "brief: the base. Every chat reads this Brief first and follows its house rules. Settings: config/brief.md. Runs: wherever the chat runs." When brief-learn is on, add one line to it: "brief-learn: reads the inbox at <times>, <cloud or this computer>; proposals PR: brief-learn/proposals." Then run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/tools_md.py update <Brief>/tools.md` to refresh the generated "How they cooperate" part. Commit it with "tools: brief".

Never put a password, key or token in config/brief.md; a setting may name a secret, never hold it.
