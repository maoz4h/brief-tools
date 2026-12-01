---
description: Run events-scout now on this computer and show this week's picks.
argument-hint: "[your events-scout data folder, default ~/Dev/events-scout-data]"
---

# Run events-scout now

Data folder: `$ARGUMENTS` if given, else `~/Dev/events-scout-data`. If it has no `config.md`, say "No events-scout data yet: run /events-scout:setup" and stop. Otherwise `git pull` it if it's a repo, then follow `${CLAUDE_PLUGIN_ROOT}/RUN.md` exactly on that folder, and show me the picks file.
