# job-scout health check

Run by the hq heartbeat when it is installed. Interface v2, part 5. Read only.

- **Read:** `~/.local/state/brief-job-scout/gotfriends-fails`, written by the hourly GotFriends fetch on this computer (one number: how many runs in a row failed). No such file: the fetch isn't used here, say nothing.
- Its `config.md` in the data repo (named in the person's `tools.md`) must say "GotFriends from this computer: yes". It doesn't: say nothing, the file is a leftover.
- **Healthy:** `0` or `1` (one failed run is a blip).
- **Broken:** `2` or more. Say once a day: "The GotFriends fetch on this computer failed <n> times in a row; job-scout misses those roles until it works. Run `scripts/home-gotfriends.sh <your data repo>` from the job-scout plugin to see why."
- **Also broken:** that file hasn't changed for 26 hours (its modified time), and this isn't hq's first run after the computer was off: "The GotFriends fetch hasn't run since <time>; its schedule may point at an old plugin folder. Run /job-scout:setup." Once a day.
- The daily cloud run is not checked here: its own Morning line says when it didn't run.
