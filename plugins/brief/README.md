# Brief

Your context layer for Claude Code. One private folder says who you are, what you work on, who matters and what's waiting on you. Every session reads it first, so you stop explaining yourself.

## Start here: paste this one line

You need Claude Code installed. Then paste this into your terminal:

    claude plugin install brief --marketplace maoz4h/brief-tools && mkdir -p ~/Dev/brief && cd ~/Dev/brief && claude "/brief:onboard $PWD"

It installs Brief for you in every folder, makes a folder for your Brief, and opens Claude there with the onboarding already running.

Before the onboarding starts, Claude Code may show a few screens of its own:
- **Log in:** if you've never signed in, follow its login steps.
- **Terminal setup:** if it asks about terminal setup (Option+Enter), choose "No, maybe later". Option 1 changes your Option key everywhere in Terminal.
- **Trust this folder:** say yes. It's the empty folder the line just made.

Then just answer its questions; it walks you through the rest.

## Install by hand (if the line above doesn't work)

In Claude Code:

    /plugin marketplace add maoz4h/brief-tools
    /plugin install brief@brief-tools
    /brief:onboard

When `/plugin install` shows a menu, choose the first option, "Install for you (user scope)", so Brief works in every folder. (The other options limit a plugin to one project, which suits tools a team shares in a repo, not your Brief.)

`/brief:onboard` interviews you (five short groups), writes `CONTEXT.md`, `me.md`, `projects/`, `tools.md` and `AGENTS.md` into a folder you choose (default `~/Dev/brief`). With your yes, it makes that folder a private GitHub repo and adds one line to your `~/.claude/CLAUDE.md` so every session reads it. Then it teaches you how it all works in 8 short lessons, one message at a time: say next, skip, stop, or ask. Stop anytime; run `/brief:onboard` again to continue where you left off.

## What it never does
- Write secrets: no passwords, keys, tokens or account numbers.
- Store family or money details you didn't choose to share.
- Create a repo, or change your global settings, without asking.

## Knowing what's happening
- `/brief:status` lists each tool, where it runs (your computer or the cloud), its schedule, its last run and result, and what's waiting on you. It only reads, and says so when it can't check something.
- guides/how-to-work.md is the day-to-day habit: one main chat that starts a session per piece of work, notes before a session ends, a weekly clean-up, and approvals only from you.

## Reference guides
The lessons teach everything; these are for looking things up later: guides/how-to-work.md, guides/where-things-run.md, guides/leaving-claude-code.md.

## Not locked in
Your Brief is plain markdown in Git, and an AGENTS.md points other agents (Codex, Gemini CLI, Cursor) at the same rules. If you ever leave Claude Code, guides/leaving-claude-code.md says what moves where, what you lose and roughly how long it takes.

## Keeping it fresh
Tell any session "update my Brief: ...". Every line carries a date; lines older than 30 days get checked before they're trusted.

## Getting updates
Watch only [maoz4h/brief-tools](https://github.com/maoz4h/brief-tools) (Watch → Custom → Releases). Every new Brief tool and every tool update is announced in its release notes ("New tool: ...", "worth-it: what changed"), even when the tool's code lives in another repo. To see every tool available, run `/brief:add-tool` (it arrives with the first add-on).

## Add-ons
worth-it (a buzz filter for social links) is available now; job-scout (a daily job scout) is next.
