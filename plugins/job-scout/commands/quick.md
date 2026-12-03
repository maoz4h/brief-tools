---
description: Run a quick check now - only new roles from the last 72 hours, alert only on strong ones.
argument-hint: "[your job-scout data folder, default ~/Dev/job-scout-data]"
---

# Quick check now

Data folder: `$ARGUMENTS` if given, else `~/Dev/job-scout-data`. If it has no `profile.md`, say "No job-scout data yet: run /job-scout:setup" and stop. Otherwise `git pull` it, then follow section 7 of `${CLAUDE_PLUGIN_ROOT}/RUN.md` exactly, with `${CLAUDE_PLUGIN_ROOT}` as the plugin folder.
