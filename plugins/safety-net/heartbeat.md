# safety-net health check

Run by the hq heartbeat when it is installed. Interface v2, part 5. Mac only: in the cloud, skip it.

- **Read:** `config/safety-net.md` in the person's Brief. Run `safety_net.py check --config <config/safety-net.md>` (the helper is `skills/safety-net/safety_net.py` in this plugin). Once a day is enough: the first heartbeat after the backup Time plus 6 hours (by default 08:30 for a 02:30 backup).
- **Healthy:** `OK`. Say nothing.
- **Broken:** each `PROBLEM:` line, once a day, in one line each, with its fix:
  - "no good backup", "hours ago", "failed", "nights in a row": the backup didn't run or failed; the log is `~/Library/Logs/brief-safety-net.log`. A failure that names the repository or the remote usually means the rclone sign-in expired: the person runs `rclone config reconnect <remote>:` in their own terminal.
  - "permission denied ... Full Disk Access": restic lost Full Disk Access (often after a restic upgrade changed its path). The person adds restic again in System Settings > Privacy & Security > Full Disk Access.
  - "isn't scheduled", "older copy", "settings need a fix": `/safety-net:setup`.
- Read only. Never print the log's content beyond the one line, never run a backup or change a setting from here.
