---
description: Turn dev-loop off - removes its pre-push hooks and its section in your Brief's tools list. Keeps your settings, your word list and the review log.
---

# Remove dev-loop

1. For each folder on `Scan repos` in `config/dev-loop.md`: show its `.git/hooks/pre-push` if it is dev-loop's (it says "dev-loop leak scan"), and delete it only after I say yes. Leave any other hook alone.
2. Remove the "## dev-loop" section from my Brief's `tools.md`. Commit and push the Brief.
3. Say what stays, each with the one command to delete it if I want:
   - `config/dev-loop.md` and `config/dev-loop-words.txt` in my Brief
   - the page on `Roadmap file`
   - `~/.local/share/dev-loop` (the scan script copy) and `~/.local/state/dev-loop` (the review log)
4. A `model-review` check that branch protection requires stays required: pull requests there can't merge until I remove that rule on GitHub myself.
