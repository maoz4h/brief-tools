# Changelog

## v2026.12.01-4
- One line to start: paste it into your terminal and land inside the onboarding (no menus).
- Brief plugin 0.4.0: the interview explains each new word the first time (Brief, session, tool, routine, repo, GitHub, commit, CLAUDE.md), and asks plainly which language Claude should use with you.
- When your goal matches a Brief tool (looking for a job → job-scout, social videos → worth-it), the onboarding offers the tool instead of asking whether it's a project, and lesson 3 uses it as the example.
- READMEs list Claude Code's own first-run screens (login, terminal setup, trust this folder) and what to choose.

## v2026.12.01-3
- Brief plugin 0.3.0: `/brief:onboard` is now a guided walkthrough. After setup it teaches 8 short lessons, one message at a time (what Brief is, how to work, where things run while adding your first tool, what happens daily, safety, adding tools and updates, backup, leaving Claude Code). Stop anytime and run it again to resume; skip any lesson.
- New `/brief:status`: each tool, where it runs, its last run and result, and what's waiting on you. Read only.
- Reference guides: how-to-work, where-things-run (plus leaving-claude-code and AGENTS.md from v2026.12.01-2).

## v2026.12.01-2
- Brief plugin 0.2.0: a "Leaving Claude Code" guide (guides/leaving-claude-code.md), and `/brief:onboard` now writes AGENTS.md so other agents read the same rules.

## v2026.12.01
- Brief plugin: `/brief:onboard`, a short interview that writes your own CONTEXT.md, me.md, projects/ and tools.md.
- worth-it listed (code in maoz4h/worth-it-skill).
