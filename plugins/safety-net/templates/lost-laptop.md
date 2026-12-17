# If the laptop is lost or stolen

Updated: <date>. A template from the safety-net plugin: fill it in your own private Brief, never in a public repo. Write names only (which service, which key), never a password, key or account number. Use another device and your password manager.

Turn on full-disk encryption now, before anything happens. Even with it on, treat every sign-in and key on the lost laptop as exposed and work through the list.

## 1. First hour: lock and wipe
- [ ] **Find the device:** mark it lost in your device-finding service, then erase it remotely if it won't come back.
- [ ] **Main account:** change the password of the account the laptop signs in with, and remove the laptop from its device list.
- [ ] **Email account:** sign the laptop out (security page, your devices), and remove the backup tool's app access (the rclone remote).
- [ ] **Code host:** revoke the command-line tool's sign-in and delete the laptop's SSH key.
- [ ] **Claude:** sign out of all sessions (that also stops the laptop's Claude Code sessions and remote control).
- [ ] **Chat apps:** end the laptop's session in each app's linked-devices list, including any browser a tool uses.
- [ ] <one line per other service the laptop is signed in to>

## 2. Same day: rotate the keys the laptop holds
Keys sit in projects' .env files, the keychain and dot-folders. Rotate each one at its service, then update wherever it is deployed.
- **<project>:** <which keys and tokens, by name only>
- **Bots and webhooks:** <which bot tokens and webhook secrets, by name only>
- **Command-line tools signed in on the laptop:** <which ones>. Sign each one out from the service's own site, or rotate its token.
- **Short-lived tokens** that expire on their own: <which, so you know you can skip them>

## 3. Back to work on a new laptop: restore order
1. Password manager first (everything else needs it).
2. Code host: sign in, add a new SSH key, clone your Brief and project repos.
3. Backup: install restic and rclone, set up the same rclone remote, put the backup password back in the keychain, then restore (`/safety-net:setup` and the plugin's README, "Restore on a new Mac").
4. Claude settings: copy back from the restored settings copy (CLAUDE.md, settings, memory, scheduled-task prompts), then reinstall your plugins from its installed-plugins list.
5. Run each tool's setup again (`/<tool>:setup`); each one reads your Brief and asks only what's missing.
6. Grant the permissions that don't travel: Full Disk Access for restic, sign-ins each tool asks for.
- <one line per tool with its own restore steps>
