---
description: Turn inbox-zero off - stops the twice-daily run and the Brief copy and removes it from your Brief's tools list. Keeps your data repo with your settings and mail memory.
---

# Remove inbox-zero

Nothing is deleted here. One step at a time:

1. Find what runs it: a cloud routine, or a scheduled task in the Claude app, whose prompt or folder is inbox-zero's (the inbox-zero section of my Brief's `tools.md` says which, and where my data is). Look for the Brief copy too: a scheduled task on this computer, or a local step in `config/hq.md` that runs `brief-copy.sh`. Show me each one by its name and time, and stop only those, only after I say yes. A cloud routine you can only turn off: give me its link in claude.ai, where I can delete it. Nothing found: say so, and go on.
2. If I have a Brief: remove the inbox-zero section from its `tools.md`, then commit and push the Brief. Morning leaves inbox-zero out once the plugin is uninstalled.
3. Say what stays, each with how to delete it if I want (you never delete it yourself):
   - My data repo, on this computer and on GitHub: `gh repo delete <owner/repo>` can't be undone, so look inside first.
   - `~/.local/share/brief-inbox-zero/`, `~/.local/state/brief-inbox-zero/` and `~/.cache/brief-inbox-zero/`, if I had the Brief copy.
   - The `inbox-zero-locked` environment in claude.ai, which nothing else should use. The Gmail and Calendar connectors stay: other tools may need them.
4. Last, give me the one command that uninstalls the plugin: `claude plugin uninstall inbox-zero@brief-tools`. If I install it again and run `/inbox-zero:setup` with the same data folder, it goes on from where it stopped.
