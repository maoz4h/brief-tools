---
description: Turn HQ off - stops its hourly run and removes it from your Brief's tools list. Keeps your settings, your queue and everything it wrote.
---

# Remove HQ

1. Find HQ's hourly scheduled task (the one `/hq:setup` made). Show what you found and stop it only after I say yes.
2. Remove the "## hq" section from my Brief's `tools.md`. Commit and push the Brief.
3. Say what stays, each with the one command to delete it if I want:
   - `config/hq.md` and `queue.md` in my Brief (`coaching.md`, `promises.md` and the changes log too, if there are any)
   - `~/.local/state/brief-hq/`
   - the Telegram items in my keychain, if I made them: `security delete-generic-password -s brief-hq-telegram-token` and the same with `brief-hq-telegram-chat`
4. The Brief plugin's open-questions strip stays as it is, without HQ's hourly items; it has its own off. Other tools keep their heartbeat files. If I install HQ again, they are checked again with no edit.
5. If `config/hq.md` has a `Phone widget:` id: take out the `- Phone widget updates:` line if there is one (the hook that sends the list stops within ten minutes), commit and push. Then nothing updates the widget any more, and after 12 hours it says how old its list is. Tell me I can take it off my Home screen, and offer to delete its page in my Claude account; delete it only on my own yes.
