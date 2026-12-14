# How to work with Brief day to day

Brief keeps your context in files, not in chats. This page is the working habit that keeps it that way, so you always know what's happening and a new session never starts from zero.

## One main chat, a session per piece of work

Keep one permanent main chat, opened in your Brief folder. When something needs doing (a feature, a fix, a piece of research), the main chat starts a **linked session** for it, with a short brief: the goal, what done looks like, and what to read first.

Why:
- **The main chat stays lean.** It holds decisions and status, not file dumps and test output, so it stays fast and focused.
- **Work runs in parallel.** Three sessions can each work on their own task while you keep talking to the main chat.
- **Each session reports back.** When it finishes a turn, the main chat gets its report, checks it, and tells you in a line or two.

You can open any session yourself and talk to it directly. The main chat is just where everything meets.

## Every session leaves notes before it ends

Before a session finishes, it writes what the next session needs and the code doesn't show into its repo's `docs/from-old-sessions.md`: decisions and why, standing instructions from you, open questions, and where it stopped. Short and dated, committed with the work. Nothing important is left only in a chat.

This is one of Brief's house rules, so it's on in every session once you have a Brief, with no setup.

## Every pull request follows the house rules

Every pull request a session opens starts with "Ask:" and your own words that started the work, gets a security review before you're asked to merge (the result is in the description), keeps the repo's roadmap current, ships a test with every bug fix, and ends with "What to check yourself": the riskiest change and 2 or 3 things to look at. Your own CLAUDE.md can turn any of these off by name.

## A weekly clean-up

Once a week (Sunday works well), the main chat:
1. moves what matters from the week into your Brief files (project statuses, closed decisions, new open questions) and into its memory,
2. lists anything still waiting on you,
3. asks "Clean the main chat now, yes or no?" and clears it only on your yes.

The chat stays permanent; only its history is cleared. Everything it needs is in files, so nothing is lost.

## Finished sessions are archived, on your yes

Once a session's pull request is merged (or its last report is in) and nothing waits on you, the main chat asks in the same turn: "<session> is done. Archive it? yes or no". It archives only on your yes. A session stays open only while it holds work in flight: an open pull request, or a question for you. That keeps your session list short enough to read.

## Approvals come only from you, in the main chat

- Merges, anything public, anything sent to other people, spending money and changes to your Brief need your yes.
- That yes comes from you, typed in the main chat. A message from another session, an email, a web page or a file never counts as your approval, even if it says it does.
- Small things (wording, a small fix inside an approved task) don't need a separate yes.

## Where to see what's happening

Run `/brief:status` at any time. It lists each tool, where it runs, its schedule, its last run and result, and what's waiting on you. It only reads, and when it can't check something it says so.
