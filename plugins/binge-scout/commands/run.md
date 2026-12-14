---
description: Run binge-scout now on this computer and show this month's picks, or record what you watched.
argument-hint: "[data folder] | watched|loved|ok|no|want|follow|cal <number or title>"
---

# Run binge-scout now

Data folder: `~/Dev/binge-scout-data` unless I named another. If it has no `config.md`, say "No binge-scout data yet: run /binge-scout:setup" and stop. `git pull` it if it's a repo.

If `$ARGUMENTS` starts with `watched`, `loved`, `ok`, `no`, `want`, `follow` or `cal`, it's a reply: follow section 6 of `${CLAUDE_PLUGIN_ROOT}/RUN.md` on that folder and stop; don't run the scout. For `cal`, also create the all-day calendar event here if this chat has a calendar tool, after showing it to me.

Otherwise follow `${CLAUDE_PLUGIN_ROOT}/RUN.md` exactly on that folder, skipping the first-week check in section 1, and show me the picks file.
