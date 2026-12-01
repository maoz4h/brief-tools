# Brief

Your context layer for Claude Code. One private folder says who you are, what you work on, who matters and what's waiting on you. Every session reads it first, so you stop explaining yourself.

## Install

In Claude Code:

    /plugin marketplace add maoz4h/brief-tools
    /plugin install brief@brief-tools
    /brief:onboard

`/brief:onboard` interviews you (five short groups), then writes `CONTEXT.md`, `me.md`, `projects/`, `tools.md` and `AGENTS.md` into a folder you choose (default `~/Dev/brief`). With your yes, it makes that folder a private GitHub repo and adds one line to your `~/.claude/CLAUDE.md` so every session reads it.

## What it never does
- Write secrets: no passwords, keys, tokens or account numbers.
- Store family or money details you didn't choose to share.
- Create a repo, or change your global settings, without asking.

## Not locked in
Your Brief is plain markdown in Git, and an AGENTS.md points other agents (Codex, Gemini CLI, Cursor) at the same rules. If you ever leave Claude Code, guides/leaving-claude-code.md says what moves where, what you lose and roughly how long it takes.

## Keeping it fresh
Tell any session "update my Brief: ...". Every line carries a date; lines older than 30 days get checked before they're trusted.

## Getting updates
Watch only [maoz4h/brief-tools](https://github.com/maoz4h/brief-tools) (Watch → Custom → Releases). Every new Brief tool and every tool update is announced in its release notes ("New tool: ...", "worth-it: what changed"), even when the tool's code lives in another repo. To see every tool available, run `/brief:add-tool` (it arrives with the first add-on).

## Add-ons (coming as separate plugins)
A day-to-day guide (which tools run on your computer and which in the cloud, and why), worth-it (a buzz filter for social links) and job-scout (a daily job scout).
