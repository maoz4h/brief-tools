---
description: Run the job scout now on this computer and show the new leads.
argument-hint: "[your job-scout data folder, default ~/Dev/job-scout-data]"
---

# Run the job scout now

Data folder: `$ARGUMENTS` if given, else `~/Dev/job-scout-data`. If it has no `profile.md`, say "No job-scout data yet: run /job-scout:setup" and stop. Otherwise `git pull` it, then follow `${CLAUDE_PLUGIN_ROOT}/RUN.md` exactly, with `${CLAUDE_PLUGIN_ROOT}` as the plugin folder. Show me the new leads and Check by hand.
