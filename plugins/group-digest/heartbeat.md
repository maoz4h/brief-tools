# group-digest health check

Run by the hq heartbeat when it is installed. Interface v2, part 5. Mac only: in the cloud, skip it.

- **Read:** the last lines of `~/Library/Logs/brief-group-digest.log` (counts only) and whether `private/state/wa-paused` exists in the data folder (`settings.py where`). Once a day is enough: the first heartbeat after the Night read time plus its window (by default 06:00).
- **Healthy:** the last night's lines end without `ERROR`, and there is no pause file. Say nothing.
- **Broken,** once a day, one line each, with its fix:
  - `WHATSAPP WARNING` or the pause file: "WhatsApp showed a warning and the night read is paused." The person looks at WhatsApp on their phone first; only on their word, `wa_run.py resume`. Never relink or resume on your own.
  - `whatsapp not read`, a QR, `NOT_LINKED`: the WhatsApp Web link expired. The person relinks with `/group-digest:setup` (the WhatsApp step).
  - `ERROR` in the album run, or an upload failure: the Google Photos sign-in may have expired: `/group-digest:setup` (the Photos step).
  - No line at all from last night while the jobs are installed: the Mac was asleep. Suggest the wake time step of `/group-digest:setup`.
- **Size** (once a day, at the same time): run `size_check.py` (in the skill's `scripts/`, with the venv python from `settings.py where`). It reads only the `SIZE:` line the cleanup writes to that log after every night job. `OK` or `OFF`: say nothing. Broken, one line each:
  - `PRIVATE` (over 50 MB): "group-digest keeps <n> MB of private files on your Mac." Usually photos waiting in `private/outbox`: the cleanup clears them once they are 12 hours old, so after a day with a new album it's back under by the next day. Still there a day later: with `Photos: upload-then-delete` the photos that were never uploaded stay, so the person asks group-digest to go over the waiting photos, or changes Photos in `/group-digest:setup`.
  - `PROFILE` (over 300 MB): "The WhatsApp profile grew to <n> MB." The cleanup skips it while its Chrome window is open: the person closes that window, and the next night job clears it. Still over after that: a fresh profile. Linking again doesn't shrink it, because it opens the same folder. With that Chrome closed, the person moves the `PROFILE` folder that `settings.py where` prints to the Trash, removes the old device on their phone (WhatsApp, Linked devices), and links once more with `/group-digest:setup` (the WhatsApp step). Never move or delete it from here: it holds the WhatsApp link.
  - `TEMP` (above 0 on two runs in a row): "group-digest left <n> MB of temporary files." A run stopped in the middle. The cleanup deletes them once they are 3 hours old; if it says so again the next day, group-digest needs a fix.
  - `NO_SIZE` (no line for 36 hours): "group-digest's nightly cleanup hasn't run since <time>." The Mac was asleep at those times (the wake time step of `/group-digest:setup`), or the jobs stopped (its night jobs step puts them back). If you already said there was no line from last night, say only one of the two. On hq's first run after the computer was off, check this one on the next run instead: the jobs may still be catching up.
  - `ERROR`: the reason it prints; `/group-digest:setup`.
  Never run `housekeeping.py` from here: it deletes and moves files.
- Read only. Never print a message, a group's text or a child's label from the log or the data folder; never start a run or change a setting from here.
- **Board** (only if `Board check` is a time in `config/group-digest.md`): run `board.py health` (in the skill's `scripts/`, with the venv python from `settings.py where`). It only reads. `OK` or `OFF`: say nothing. Broken, once a day, one line:
  - `LATE` or `NEVER`: "The board check did not run." Its scheduled task is missing or paused, or the Mac was asleep: `/group-digest:setup` (the board check step).
  - `FAILED`: the reason it prints. `sign-in` or `captcha`: the board now asks for a sign-in or a person, which the check never does: they open it themselves to see, and turn `Board check` off if it stays. `no-browser`: Chrome didn't start; the board check step of `/group-digest:setup`. `config`: the group-digest settings need a fix, `/group-digest:setup`. `error`: run `/group-digest:board` by hand once; if it fails again, the board changed and group-digest needs an update.
  Never open the board from here; its own scheduled task does.
