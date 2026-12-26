# safety-net

If your laptop is lost, you lose a day, not your work.

- **Nightly backup.** The folders you choose, encrypted on your Mac by restic before they leave it, to your own cloud drive through an rclone remote (Google Drive, Dropbox, OneDrive, S3, a NAS). launchd runs it at the time you pick, with or without Claude; a Mac that slept runs it when it wakes. Keeps 7 daily, 4 weekly and 12 monthly copies unless you say otherwise.
- **A daily check.** One status line after every backup. Morning and the hq heartbeat stay silent when it's fine and tell you in one line when it's old, failed, or lost permission to read a folder.
- **Your Claude settings in the backup.** CLAUDE.md, settings, memory, scheduled-task prompts, your own skills and the list of installed plugins, copied into the backup before each run. Anything named like a secret (tokens, credentials, keys, .env files) is left out, and so are secret-looking keys inside JSON settings. In a Markdown note only the line that looks like a secret is hidden; the rest of the note is kept.
- **A lost-laptop page.** A template you fill in your own private Brief: what to lock first, which keys to rotate, and the order to restore in. Names only, never values.
- **A monthly portability drill.** Walks your portability page (what depends on one vendor and what would replace it), restores one file as a test, and asks you about anything out of date. Or only in the months you pick (`monthly 1 in june, december`).
- **Optional, when you need them:** fewer, slower uploads for a remote with request limits like Google Drive (`Remote options`); one line on your phone through hq's Telegram after a number of failed nights in a row (`Alert after`, needs `hq`); and old snapshots from an earlier backup in the same repository cleaned up by the same keep policy (`Also forget tags`).

Everything about you lives in `config/safety-net.md` in your Brief: the folders, the excludes, the remote's name and the keychain item's name. The backup password stays in your keychain and your password manager; restic reads it from the keychain itself. The helper refuses folders outside your home folder and never prints a secret.

Install: `/plugin install safety-net@brief-tools`, then `/safety-net:setup`. Mac only. Needs the `brief` plugin, restic and rclone (`brew install restic rclone`). Best with `morning` and `hq`.
Turn off: `/safety-net:remove` (keeps your settings, pages and the backup itself).

## Restore on a new Mac
1. `brew install restic rclone`, then `rclone config` to make the same remote.
2. Put the password back in your keychain: `security add-generic-password -s <Password item> -a restic -w`.
3. `RESTIC_REPOSITORY=rclone:<remote>:<folder> restic snapshots`, then `restic restore latest --target ~/restore` (it asks for the password).
4. Move what you need into place, copy your Claude settings back from the restored settings copy, reinstall your plugins, and run `/safety-net:setup` again.

Tests: `python3 -m unittest discover tests` (made-up persona Dana only; no test touches your home folder, keychain or launchd).
