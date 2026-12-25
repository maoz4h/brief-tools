# What's new in safety-net

Newest first. The first line under each date is what users see after an update, so keep it to one plain sentence.

## 2026-12-25 (1.1.5)
The copy of your Claude settings now keeps notes it used to leave out because one line looked like a secret.
- safety-net 1.1.5. In a Markdown file only that line is hidden, with a mark in its place. A memory note named after tokens, cookies or OAuth is kept too, with its lines checked; names with password, secret or credential, and any note with a private key, are still left out whole. The backup log names each file that lost lines, never what was in them. Nothing to do: the next nightly backup has them once the nightly script is refreshed (`/safety-net:setup`).

## 2026-12-23 (1.1.4)
On a new Mac without Homebrew, setup now says how to get it before asking you to install restic and rclone.

## 2026-12-21
The monthly portability drill now also looks for routines, connectors and scheduled tasks with no plan for moving them.
- safety-net 1.1.3. It also names repos with a `CLAUDE.md` and no `AGENTS.md`.

## 2026-12-17 (1.1.1)
safety-net 1.1.1: an older backup that still runs is no longer cleaned up with yours on the first run.
- `Also forget tags` treats the old backup as stopped only once safety-net has 2 or more snapshots and the old one skipped at least 3 nights while safety-net ran. Until then its snapshots are all kept.

## 2026-12-17 (1.1.0)
safety-net 1.1.0: options for setups that need more, each off until you set it.
- `Remote options`: bigger packs and fewer requests for remotes with limits, like Google Drive.
- `Alert after`: one line on your phone through hq's Telegram after that many failed nights in a row, then once a week while it keeps failing.
- `Drill` can name months: `monthly 1 in june, december`.
- `Also forget tags`: an older backup's snapshots in the same repository follow the same Keep policy, once that backup has stopped. While it still runs, its snapshots are kept; the daily check says so as a note for 14 days, then as a problem.
- Your config keeps working as it is (still format 1). Run `/safety-net:setup` again to add any of these and refresh the nightly script.

## 2026-12-17
safety-net is new: a nightly encrypted backup of the folders you choose to your own cloud drive, a daily check, your Claude settings in the backup, a lost-laptop page and a monthly portability drill.
- Run `/safety-net:setup` to choose the folders and the remote, and to schedule the backup.
