---
description: Turn job-scout off - stops the daily run, the quick checks and the fetch from your computer and removes it from your Brief's tools list. Keeps your data repo with your profile, leads and marks.
---

# Remove job-scout

Nothing is deleted here. One step at a time:

1. Find what runs it: a cloud routine, or a scheduled task in the Claude app, whose prompt or folder is job-scout's (the job-scout section of my Brief's `tools.md` says which, and where my data is). There can be up to three: the daily one, the quick checks, and the hourly GotFriends fetch on this computer. Show me each one by its name and time, and stop only those, only after I say yes. A cloud routine you can only turn off: give me its link in claude.ai, where I can delete it. Nothing found: say so, and go on.
2. If I have a Brief: remove the job-scout section from its `tools.md`, then commit and push the Brief. Morning leaves job-scout out once the plugin is uninstalled.
3. Say what stays, each with how to delete it if I want (you never delete it yourself):
   - My data repo, on this computer and on GitHub: `gh repo delete <owner/repo>` can't be undone, so look inside first.
   - `~/.local/state/brief-job-scout/`, a small counter, if I had the fetch from my computer.
   - If I had Telegram alerts: `.github/workflows/telegram.yml` in the data repo, and its two secrets (`gh secret delete TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, in that repo). The bot itself goes in @BotFather.
4. Last, give me the one command that uninstalls the plugin: `claude plugin uninstall job-scout@brief-tools`. If I install it again and run `/job-scout:setup` with the same data folder, it goes on from where it stopped.
