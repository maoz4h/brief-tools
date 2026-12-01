# Brief: rules for this folder

This folder is my context layer. Every Claude Code session reads `CONTEXT.md` first and opens `me.md` or a `projects/*.md` file only when the task needs it.

## Files
- `CONTEXT.md`: the thin layer. Always read. Under about 80 lines.
- `me.md`: who I am, people, how to work with me.
- `projects/<name>.md`: one detailed file per project, under about 150 lines.
- `tools.md`: the Brief tools I've added, what each does and where it runs.

## What goes into CONTEXT.md
- One or two lines per project: what it is and where it stands now.
- Open decisions still waiting on me.
- Cross-project facts a session needs to judge what matters (roles, people, priorities).
- Nothing else. Details, history and closed decisions go in `projects/`.

## Rules
- **Date every item.** Each bullet ends with `(YYYY-MM-DD)`: the day it was last checked or changed. Each file has `Updated: YYYY-MM-DD` at the top.
- **Closed decisions leave CONTEXT.md.** When I decide, remove it from `CONTEXT.md` and add one dated line under "Closed decisions" in that project's file.
- **Stale items.** An item older than 30 days gets checked against its source before anyone relies on it, then re-dated or removed.
- **No secrets and no raw code.** No passwords, keys, tokens, account or ID numbers. Summarize what code does; no pasted config.
- **Don't guess.** Unclear means a question under "Open decisions". Mark any guess as a guess.
- **Sources over memory.** Each project file lists its repo and local folder; refresh from them, not from old summaries.
- **Changes only when I ask.** Sessions read this folder; they change it only when I say "update my Brief".
