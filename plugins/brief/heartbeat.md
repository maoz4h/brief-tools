# brief in the hq heartbeat

Read by the `hq` plugin every hour when both are installed (interface v2, part 10). It checks brief-learn only.

- **Read:** the `Learn:` and `Learn log:` lines of `config/brief.md` in the person's Brief, and the last line starting with `brief-learn: handled` in that log file. Read only.
- **Healthy:** `Learn: off`, or the last run line is from today, or from yesterday when today's first time on the `Learn:` line hasn't come yet (plus an hour of slack).
- **Broken:** `Learn:` names times and no run line is newer than that. Say: "brief-learn hasn't run since <date of the last run line, or 'ever'>. Check its scheduled run, or say 'run brief-learn'."
- **Also broken:** the last run line's log entry, or the open `brief-learn/proposals` pull request, says an item couldn't be accounted for. Say: "brief-learn left an item unaccounted for in its last run; see its log."
- **Fix offered:** none on its own. This file never asks the heartbeat to send, merge, delete or change anything.
