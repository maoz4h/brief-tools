# group-digest health check

Run by the hq heartbeat when it is installed. Interface v2, part 5. Mac only: in the cloud, skip it.

- **Read:** the last lines of `~/Library/Logs/brief-group-digest.log` (counts only) and whether `private/state/wa-paused` exists in the data folder (`settings.py where`). Once a day is enough: the first heartbeat after the Night read time plus its window (by default 06:00).
- **Healthy:** the last night's lines end without `ERROR`, and there is no pause file. Say nothing.
- **Broken,** once a day, one line each, with its fix:
  - `WHATSAPP WARNING` or the pause file: "WhatsApp showed a warning and the night read is paused." The person looks at WhatsApp on their phone first; only on their word, `wa_run.py resume`. Never relink or resume on your own.
  - `whatsapp not read`, a QR, `NOT_LINKED`: the WhatsApp Web link expired. The person relinks with `/group-digest:setup` (the WhatsApp step).
  - `ERROR` in the album run, or an upload failure: the Google Photos sign-in may have expired: `/group-digest:setup` (the Photos step).
  - No line at all from last night while the jobs are installed: the Mac was asleep. Suggest the wake time step of `/group-digest:setup`.
- Read only. Never print a message, a group's text or a child's label from the log or the data folder; never start a run or change a setting from here.
- **Board** (only if `Board check` is a time in `config/group-digest.md`): run `board.py health` (in the skill's `scripts/`, with the venv python from `settings.py where`). It only reads. `OK` or `OFF`: say nothing. Broken, once a day, one line:
  - `LATE` or `NEVER`: "The board check did not run." Its scheduled task is missing or paused, or the Mac was asleep: `/group-digest:setup` (the board check step).
  - `FAILED`: the reason it prints. `sign-in` or `captcha`: the person opens the board in the built-in browser themselves. `no-browser`: the board check step of `/group-digest:setup`. `config`: the group-digest settings need a fix, `/group-digest:setup`. `error`: run `/group-digest:board` by hand once; if it fails again, the board changed and group-digest needs an update.
  Never open the board from here; its own scheduled task does.
