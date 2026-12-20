---
description: Run events-scout now on this computer and show this week's picks.
argument-hint: "[data folder] | add <link> | wish <what, conditions> | wishlist"
---

# Run events-scout now

If `$ARGUMENTS` starts with `add `, the rest is a link: follow section 3b of `${CLAUDE_PLUGIN_ROOT}/RUN.md` on the data folder (`~/Dev/events-scout-data` unless I named another) and stop; don't run the scout.

If `$ARGUMENTS` starts with `wish ` or is `wishlist`, follow section 3d of `${CLAUDE_PLUGIN_ROOT}/RUN.md` on the same data folder (`wish <text>` adds it; `wishlist` lists them) and stop.

Otherwise, data folder: `$ARGUMENTS` if given, else `~/Dev/events-scout-data`. If it has no `config.md`, say "No events-scout data yet: run /events-scout:setup" and stop. Otherwise `git pull` it if it's a repo, then follow `${CLAUDE_PLUGIN_ROOT}/RUN.md` exactly on that folder, and show me the picks file.
