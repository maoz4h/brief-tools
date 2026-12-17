# Morning health check

Run by the hq heartbeat when it is installed. Interface v2, part 5.

- **Healthy:** the state file (the `State` line of `config/morning.md`, default `~/.local/state/brief-morning-date`) starts with today's date once the time in `config/morning.md` has passed (on a Mac: after the computer was awake past that time).
- **Broken:** the date is older than today after that time, or the file is missing a day after setup. Say "Morning didn't run today" with the last date, and offer to run it now (`run morning`).
