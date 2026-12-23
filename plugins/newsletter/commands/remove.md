---
description: Turn newsletter off - stops the weekly run and removes it from your Brief's tools list. Keeps your data repo with every issue and your feedback.
---

# Remove newsletter

Nothing is deleted here. One step at a time:

1. Find what runs it: a cloud routine, or a scheduled task in the Claude app, whose prompt or folder is newsletter's (the newsletter section of my Brief's `tools.md` says which, and where my data is). Show me each one by its name and time, and stop only those, only after I say yes. A cloud routine you can only turn off: give me its link in claude.ai, where I can delete it. Nothing found: say so, and go on.
2. If I have a Brief: remove the newsletter section from its `tools.md`, then commit and push the Brief. Morning leaves newsletter out once the plugin is uninstalled.
3. Say what stays, each with how to delete it if I want (you never delete it yourself):
   - My data repo, on this computer and on GitHub: `gh repo delete <owner/repo>` can't be undone, so look inside first.
4. Last, give me the one command that uninstalls the plugin: `claude plugin uninstall newsletter@brief-tools`. If I install it again and run `/newsletter:setup` with the same data folder, it goes on from where it stopped.
