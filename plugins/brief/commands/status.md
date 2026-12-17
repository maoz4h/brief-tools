---
description: What's happening right now - each Brief tool, where it runs, its schedule, its last run and result, and anything waiting on you. Read only.
argument-hint: "[tool name, to show only that tool]"
---

# Brief status

Tell me what is happening right now. **Read only:** don't run, start, stop, change, merge or send anything, and don't edit any file. If something looks broken, say so and suggest the fix; don't apply it.

**Never guess.** Every line is either something you checked on this run (say how), or "can't check: <why>". Old or missing data is reported as such.

## 1. Find my Brief

Use the folder named in the "read ... CONTEXT.md" line of my global CLAUDE.md (`$CLAUDE_CONFIG_DIR/CLAUDE.md` if that variable is set, else `~/.claude/CLAUDE.md`); otherwise `~/Dev/brief`. If neither has `CONTEXT.md`, say "No Brief found; run /brief:onboard" and stop. Pull it first if it has a remote (`git pull --ff-only`); if the pull fails, say so and use the local copy.

## 2. The tool list

Read `tools.md`. Each section there is a tool (except "How they cooperate", the generated summary), with where it runs, its schedule and its repo. If `$ARGUMENTS` names a tool, show only that one. If `tools.md` lists no tools, say so in one line and skip to step 4.

## 3. Check each tool, with whatever is available

Use only what you can actually reach on this run, and say which source each fact came from:
- **Scheduled tasks on this computer:** the scheduled-tasks tools if this session has them (list tasks, then the latest runs), or `launchctl list` for launchd jobs named in tools.md. Last run time, and whether it succeeded.
- **Cloud routines:** the routine tools if this session has them (list routines and their latest runs). Without them: "can't check cloud routines from here; open claude.ai/code → Routines".
- **The tool's repo:** `git log -1 --format='%cr · %s'` in its local folder, or `gh api repos/<owner>/<repo>/commits?per_page=1` for a remote one. A tool that commits on each run shows its last run this way.
- **GitHub Actions:** `gh run list -R <repo> -L 1` when tools.md says the tool uses a workflow.
- **Session jobs in an open chat:** these can't be seen from another session. Say "can't check from here: it lives in <chat>".

Flag as **late** any tool whose last run is older than its schedule allows (a daily tool with no run in 36 hours, a weekly one with none in 8 days). Flag as **failed** a run that ended in an error.

## 4. Waiting on me

Collect, each with where it came from:
- the "Open decisions" in `CONTEXT.md` (count, plus the oldest one),
- open pull requests on my repos that wait for my review or merge (`gh search prs --state open --review-requested @me` and `gh search prs --state open --author @me`), if `gh` is signed in,
- anything a tool's own state file marks as "needs you", if tools.md names one.

## 4b. Brief updates

Follow `${CLAUDE_PLUGIN_ROOT}/updates.md` steps 1 to 4, read only.

## 5. Report

One block per tool, at most three lines each:

> **<tool>** · <Mac or cloud> · <schedule>
> Last run: <when> · <ok / failed / late / can't check: why> (source)
> <one line only if something needs attention>

Then **Brief tools:** the update and new-tool lines from 4b, "up to date", or "can't check for updates".

Then **Waiting on you:** a short numbered list, or "nothing".

End with one line: the single most useful next step, or "All quiet."
