---
description: Leak-scan a folder now - your private words, lines from your private files, and secrets. Read only.
---

# Leak scan

Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/devloop.py scan <folder> --brief <Brief>` on the folder I name (default: this session's repo), with my Brief found the way the brief skill says. Show what it printed.

- `leak scan: clean`: say so in one line.
- Hits: list them, and for each one offer the fix (rewrite the line in general words, drop the file into my private data repo). Change nothing before I say yes.
- `PROBLEM`: say what it needs (usually `/dev-loop:setup`).

What it prints may name my private words: it stays in this chat, never in a commit, a pull request or an issue.
