---
description: Turn safety-net off - stops the nightly backup and removes it from your Brief's tools list. Keeps your settings, your pages, the backup on your remote and the password in your keychain.
---

# Remove safety-net

1. Run `${CLAUDE_PLUGIN_ROOT}/skills/safety-net/safety_net.py uninstall` and show what it will remove (the launchd file and the nightly script copy). Only after I say yes: `safety_net.py uninstall --yes --unload`.
2. Remove the "## safety-net" section from my Brief's `tools.md`. Commit and push the Brief.
3. Say what stays, each with the one command to delete it if I want:
   - `config/safety-net.md`, the lost-laptop page, the portability page and the drill log in my Brief
   - the backup on my remote (`rclone purge <remote>:<Remote folder>`: this deletes every snapshot for good)
   - the password in my keychain (`security delete-generic-password -s <Password item>`)
   - the status, log and settings copy on this Mac (`~/.local/state/brief-safety-net`, `~/Library/Logs/brief-safety-net.log`, `~/.local/share/brief-safety-net`)
   - Full Disk Access for restic (System Settings > Privacy & Security > Full Disk Access)
4. Morning and the heartbeat stop showing safety-net by themselves. If I set it up again, the same remote and password pick up where the backup stopped.
