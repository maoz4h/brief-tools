# brief in the hq heartbeat

Read by the `hq` plugin every hour when both are installed (interface v2, part 10). It checks brief-learn and the inbox it reads.

- **Read:** the `Learn:` and `Learn log:` lines of `config/brief.md` in the person's Brief, and the last line starting with `brief-learn: handled` in that log file. Read only.
- **Healthy:** `Learn: off`, or the last run line is from today, or from yesterday when today's first time on the `Learn:` line hasn't come yet (plus an hour of slack).
- **Broken:** `Learn:` names times and no run line is newer than that. Say: "brief-learn hasn't run since <date of the last run line, or 'ever'>. Check its scheduled run, or say 'run brief-learn'."
- **Also broken:** the last run line's log entry, or the open `brief-learn/proposals` pull request, says an item couldn't be accounted for. Say: "brief-learn left an item unaccounted for in its last run; see its log."
- **Also broken:** with `Learn:` on and a `Brief inbox:` repo on this computer (next to the Brief), an update file in its inbox folder that was committed more than 26 hours ago (`git fetch`, then exactly `git ls-tree -rz --name-only origin/HEAD -- <inbox folder> | while IFS= read -r -d '' f; do case "${f##*/}" in .*) continue;; esac; git log -1 --format=%cI origin/HEAD -- "$f"; done`, run in that repo; never type a file's name into a command, since tools choose those names; it skips names that start with a dot, like `.gitkeep`, and prints one date per waiting file). Say: "<n> updates from your tools have waited over a day in the Brief inbox; brief-learn isn't processing them." Once a day (`hq.py seen`, state `said`, id `brief-inbox:<today>`).
- **Fix offered:** none on its own. This file never asks the heartbeat to send, merge, delete or change anything.
