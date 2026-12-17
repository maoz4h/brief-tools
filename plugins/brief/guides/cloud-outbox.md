# Working on your Brief from the cloud

For a chat that runs in the cloud (claude.ai/code, or the Code tab of the Claude app) on your Brief repo while your computer is off. You can tell you are one: your Brief's usual folder on the computer isn't there, and neither is the inbox repo next to it.

## Why a cloud chat doesn't edit the Brief

brief-learn, your main chat and the hq heartbeat are the writers of your Brief. A cloud chat can't see what they are doing, so two writers would leave lines that contradict each other. Instead it leaves one notes file, and the writers pick it up.

## What a cloud chat does

1. Read the Brief as any chat does: `CLAUDE.md`, then `CONTEXT.md`, then a `projects/` file only when the task needs it.
2. Never edit the Brief's own files (`CONTEXT.md`, `me.md`, `tools.md`, `projects/`, `actions.md`, the log, `queue.md`). Never merge a pull request, change a setting or a schedule, or start work in another repo.
3. Everything that should outlive the chat goes into one file: `<Outbox folder>/<YYYY-MM-DD>-<HHMM>.md` (the time the chat started; the folder is on the `Outbox folder:` line of `config/brief.md`, usually `outbox`). Commit it after each change, so nothing is lost if the chat stops. Push only that file. If a push to main is refused, leave it on the chat's branch and say so.
4. Before ending, tell the person in one line what went into each section, and that it's picked up when their computer is back.

## The file

Two sections:

**## For Brief:** facts and decisions, one item each, in the Brief update format (the brief skill's push section): a first line `<type> · <subject>`, then the statement, `date:`, and optional `due:`, `concerns:`, `why:`. Write "<name> said in a cloud chat" in the statement of anything they decided. Separate items with a blank line.

**## For HQ:** work that needs the computer or the main chat, one `- ` line each: what to do and why (their words, quoted, when they asked for it), what you already found, and whether it waits on them.

Made-up example:

    # Cloud chat 2026-12-16 10:34

    ## For Brief

    decision made · kestrel launch date
    Dana said in a cloud chat: the launch moves to January 12.
    date: 2026-12-16

    ## For HQ

    - Look at the staging site's pricing page on the computer ("check it still shows the old price"). Waits on Dana: no.

No secrets, amounts, ID, account or policy numbers, or family details, ever.

## How it is picked up

- **brief-learn** reads the `## For Brief` part of every file that has no `brief-learn: handled` line. Checked project facts go straight in; decisions, priorities and answers go to its proposals pull request for a yes. Then it adds `brief-learn: handled <date> · 1: <file> · 2: PR · 3: skipped: <reason>` at the file's end: one entry per item, so every item says where it went.
- **hq**, when installed, does the `## For HQ` items that need no decision, puts the rest in the work queue, and adds `hq: done <date>`. Before moving a file with both lines to `done/`, it checks that each item is really in the file its handled line names, and writes any missing one first.
- Without hq, the main chat does the `## For HQ` items when the person says "read the outbox", adds the `hq: done <date>` line, and files stay in the outbox folder.
