---
description: Turn group-digest off - stops the night jobs and the board check and removes it from your Brief's tools list. Keeps your config, your data folder (reference photos, state) and your Google Photos albums.
---

# Remove group-digest

`S=${CLAUDE_PLUGIN_ROOT}/skills/group-digest/scripts`

1. Run `python3 $S/schedule.py uninstall` and show what it will remove (the launchd files and the scripts copy in the data folder). Only after I say yes: `python3 $S/schedule.py uninstall --yes --unload`.
2. Find the daily board check's scheduled task (the one that runs `/group-digest:board`), if there is one. Show it and stop it only after I say yes.
3. The same for the evening task that runs `/group-digest:wear`, if there is one. Reminders it already wrote stay in the calendar.
4. Remove the "## group-digest" section from my Brief's `tools.md`. Commit and push the Brief.
5. Say what stays, each with how to delete it if I want:
   - `config/group-digest.md` in my Brief
   - the data folder (`python3 $S/settings.py where` shows it): my children's reference photos and face numbers, state, notices, the WhatsApp Web profile. Deleting it removes the faces for good.
   - the WhatsApp linked device: on my phone, WhatsApp, Settings, Linked devices, log it out
   - the Google Photos sign-in in my keychain (Keychain Access, the items named group-digest-google-photos) and the albums in Google Photos
   - the log (`~/Library/Logs/brief-group-digest.log`) and, if I set one, the wake schedule (`sudo pmset repeat cancel`, in my own terminal)
6. Morning and the heartbeat stop showing group-digest by themselves.
