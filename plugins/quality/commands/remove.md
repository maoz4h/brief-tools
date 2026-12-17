---
description: Turn quality off - stops its daily run and removes it from your Brief's tools list. Keeps your settings and every result it wrote.
---

# Remove quality

1. Find quality's daily scheduled task or routine (the one `/quality:setup` made). Show what you found and stop it only after I say yes.
2. Remove the "## quality" section from my Brief's `tools.md`. Commit and push the Brief.
3. Say what stays, each with the one command to delete it if I want:
   - `config/quality.md` in my Brief
   - the results folder named on its `Results` line (default `docs/quality/`), with every check's result files and `last-runs.json`
4. Morning stops showing the Quality section by itself. If I install quality again, it picks up where it stopped: checks that came due in between run on the next day.
