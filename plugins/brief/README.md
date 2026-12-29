# Brief

Brief is how you get the most out of Claude without repeating yourself. It's a few private files about you: your work, your projects, your priorities and how you like to work. Every Claude chat reads them first, so answers fit you from the first message, not the fifth. On top of it you can add tools that work for you on a schedule, like a job scout that checks the boards every morning. They're plain files you own; if you move to another AI tool, they come with you.

Want to see where it goes first? [A day with Brief](END-PRODUCT.md) shows a full day of it with a made-up user, and the ten steps that get you there.

## Start here

Pick the one you use. Either way, Brief installs for you in every folder and the onboarding walks you through the rest.

**In the Claude desktop app:**
1. In the Code tab, start a session in any folder and send: "Please run `claude plugin install brief --marketplace maoz4h/brief-tools`, then create the folder ~/Dev/brief." Allow the command when Claude asks.
2. Start a new Code session in ~/Dev/brief and type `/brief:onboard`.

**In the terminal:** paste this one line.

    claude plugin install brief --marketplace maoz4h/brief-tools && mkdir -p ~/Dev/brief && cd ~/Dev/brief && claude "/brief:onboard $PWD"

Claude Code may show a few screens of its own before the onboarding starts:
- **Log in:** if you've never signed in, follow its login steps.
- **Terminal setup** (terminal only): if it asks about Option+Enter, choose "No, maybe later". Option 1 changes your Option key everywhere in Terminal.
- **Trust this folder:** say yes. It's the empty folder you just made.

What we checked: the desktop app runs the same Claude Code underneath and reads plugins from the same place (`~/.claude`), so both ways give the same install. We haven't tested a first install on a brand-new desktop app. A plugin only shows up in sessions started after the install, so if `/brief:onboard` isn't found, open another new session or restart the app.

## Install by hand (if neither works)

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
- `/brief:add-tool` lists every Brief tool and sets up the ones you pick.
- `/brief:remember` writes what a session learned into your Brief. It shows every change first and writes only what you approve; say "remember this" anytime, and Claude offers it when work wraps up.
- "What can I turn on?" (or `/brief:options`) lists what your tools can do that you may not have on, with what each needs. Say a name to turn it on; you see the change first.
- Open questions (optional, offered at onboarding): a strip above the message box, in the chats that work in your Brief folder, lists each question a chat or a tool is waiting on, with its answer buttons, until you answer it. A question from another chat shows the project folder it came from. "Answer as cards" opens a panel beside the chat at once, with no call to Claude: one question at a time, a progress bar, the answer buttons, a box for your own words, Back and Skip. At the end, one button puts all your answers in the message box, and you send them. Where the panel can't be drawn, Claude shows the questions as buttons in the chat. Typing exactly one of the answers in the chat that asked clears the question too, capitals aside; another chat's question stays. A question can carry up to three lines of context, shown on its card and when you tap it. A question you answered stays off for 24 hours, even when the tool that asked still lists it (with hq 1.9.1 or newer); in other words it counts as a new question. For that, the answered questions' words are kept for about a day in `open-questions-answered.json` next to the list. An unanswered Morning comes first. When nothing is waiting, the strip shows a short line, a new one each time. Another reader (a phone widget, say) can show the same: the list is `open-questions.json`, with each chat's closing question in it, and the line is in `open-questions-empty.json` next to it (`{"line", "on"}`, `on` while the list is empty). In the Claude desktop app and a terminal, not on the phone. To see the strip in every chat, put `- Open questions strip: everywhere` in `config/brief.md` (or say "turn on Open questions everywhere"); it starts in your next session. Chats that don't show it still add their questions, and an answer there still clears them. If your Brief folder can't be found, the strip shows everywhere. Say "turn on Open questions"; `python3 scripts/open_questions.py off` turns it off. Strip tests: `claude plugin test plugins/brief`.
- Message times (optional): a small time under each message in the chat, yours and Claude's, with the date when it isn't today. Say "turn on Message times"; it starts in your next session. The times come from the chat's own file on your computer, and nothing is sent anywhere.
- `/brief:status` lists each tool, where it runs (your computer or the cloud), its schedule, its last run and result, and what's waiting on you. It only reads, and says so when it can't check something.
- guides/how-to-work.md is the day-to-day habit: one main chat that starts a session per piece of work, notes before a session ends, a weekly clean-up, and approvals only from you.

## Reference guides
The lessons teach everything; these are for looking things up later: guides/how-to-work.md, guides/where-things-run.md, guides/leaving-claude-code.md.

## Not locked in
Your Brief is plain markdown in Git, and an AGENTS.md points other agents (Codex, Gemini CLI, Cursor) at the same rules. If you ever leave Claude Code, guides/leaving-claude-code.md says what moves where, what you lose and roughly how long it takes.

## Keeping it fresh
Tell any session "update my Brief: ...". Every line carries a date; lines older than 30 days get checked before they're trusted.

brief-learn keeps it current on its own (`/brief:setup` turns it on; `/brief:learn` runs it now). Twice a day it reads what your tools sent to your inbox repo and the notes a cloud chat left in your Brief's outbox folder. A project fact it checked in that project's repo goes straight in; everything else waits in one pull request for your yes. Every item it reads says where it went (a file, the pull request, or skipped with the reason), and a check refuses to finish the run if one went nowhere. guides/cloud-outbox.md says how a cloud chat leaves its notes.

## Getting updates

Brief checks for you, so you don't need a GitHub account. When you ask your main chat "what's happening?", and once a week on its own, it looks for a Brief update or a new tool and tells you in one line ("Update: brief adds X. Update now?"). Nothing installs without your yes. Brief's own rules (how sessions, notes and approvals work) live in the plugin, so they improve with each update too; your Brief's CLAUDE.md holds only your own preferences, and those win. Optional: if you have a GitHub account, watch [maoz4h/brief-tools](https://github.com/maoz4h/brief-tools) (Watch → Custom → Releases) to also get an email for each release.

## Add-ons
Add a tool any time with `/brief:add-tool`: worth-it (a buzz filter for social links), events-scout (events near home), newsletter (a weekly digest from your Brief), job-scout (a daily job scout) and inbox-zero (an inbox and calendar adviser; its setup includes a locked cloud environment and a trick-email test, which can't be skipped).
