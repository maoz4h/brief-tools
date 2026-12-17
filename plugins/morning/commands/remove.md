---
description: Turn Morning off - stops its schedule and removes it from your Brief's tools list. Keeps your settings and everything your tools wrote.
---

# Remove Morning

1. Find and stop Morning's schedule: the scheduled task or cloud routine `/morning:setup` made. Show what you found and stop it only after I say yes.
2. Remove the "## morning" section from my Brief's `tools.md`. Commit and push the Brief.
3. Say what stays, each with the one command to delete it if I want:
   - `config/morning.md` in my Brief
   - the state file (the `State` line of `config/morning.md`, default `~/.local/state/brief-morning-date`)
4. Other tools keep their Morning sections. If I install Morning again, they come back with no edit.
