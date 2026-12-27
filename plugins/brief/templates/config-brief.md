# brief config

Format: 3
Updated: YYYY-MM-DD

Settings for the Brief plugin. This file lives only in your own private Brief, at config/brief.md. /brief:setup writes it; run it again to change an answer. Never put a password, key or token here.

- Channel: stable
- Runs by default: ask
- Brief inbox: none
- Inbox folder: inbox
- Outbox folder: outbox
- Learn: off
- Learn runs: ask
- Learn log: log.md
- Learn repos: sources
- Learn signals only: none
- Learn skip: none
- Push log: none

## What each setting means
- Channel: stable (dated releases) or main (every change the day it lands).
- Runs by default: mac, cloud or ask. Where a tool runs when it can run in either place.
- Brief inbox: the private repo tools send what they learned to (owner/repo, or just the repo's name when it sits next to your Brief), or none.
- Inbox folder: the folder in that repo the update files go in.
- Outbox folder: the folder in your Brief where a cloud chat leaves its one notes file (guides/cloud-outbox.md), or none.
- Learn: when brief-learn runs, as HH:MM times in your own time zone (07:30, 20:30), or off.
- Learn runs: cloud (a routine, runs while your computer sleeps), mac (a scheduled task on this computer), or ask.
- Learn log: the file in your Brief that gets brief-learn's run lines.
- Learn repos: which project repos brief-learn reads for where each project stands: sources (the repos named under Sources in projects/*.md) or all (also every repo checked out next to your Brief, such as the repos attached to its cloud routine). It never writes to them.
- Learn signals only: repos it reads only for run and code facts (a run happened, a pull request merged or failed), never their content: for a repo that holds private data such as a viewing list or your children's groups. Comma separated, or none.
- Learn skip: repos it never reads, even when they are checked out or named under Sources. Comma separated, or none.
- Proposals in Morning (optional): on shows brief-learn's open pull request in Morning, one numbered line per change, and merges it on your answer there. No line means off.
- Merge sure proposals (optional): on lets Morning merge that pull request on its own when every change in it is a plain fact Morning checked against its source and nothing in it needs you: no decision, priority, money, contract, contact detail, guess or question. One change that isn't sure, and the whole pull request waits for your answer. Needs Proposals in Morning. No line means off.
- Weekly review (optional): on lists the CONTEXT.md lines older than a week, once a week in Morning, to keep or drop. No line means off.
- Open questions (optional): on shows a strip above the message box in the Claude desktop app (and a terminal; not on the phone) with each question a chat or a tool is waiting on, and its answer buttons. Turned on with `scripts/open_questions.py on`, off with `off`. No line means off.
- Open questions strip (optional): where that strip shows. brief: only in chats that work in your Brief folder (a folder inside it and a git worktree of it count). everywhere: in every chat. Questions from every chat are listed either way. A change takes effect in your next session. No line means brief.
- Message times (optional): on shows a small time under each message in the chat, with the date when it isn't today. Turned on with `scripts/message_times.py on`, off with `off`. No line means off.
- Push log: the file in your Brief where your main chat logs what it built (new tools, moved routines, new rules), or none. brief-learn checks that your Brief already says each line since its last run, and fixes it when it doesn't.
