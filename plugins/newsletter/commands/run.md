---
description: Write this week's newsletter now on this computer and show it.
argument-hint: "[your newsletter data folder, default ~/Dev/newsletter-data]"
---

# Run the newsletter now

Data folder: `$ARGUMENTS` if given, else `~/Dev/newsletter-data`. If it has no `config.md`, say "No newsletter data yet: run /newsletter:setup" and stop. Otherwise `git pull` it if it's a repo, then follow `${CLAUDE_PLUGIN_ROOT}/RUN.md` exactly on that folder. For the worth-it filter, use the installed worth-it plugin's skill if there is one, else read it from https://github.com/maoz4h/worth-it-skill. Show me the issue.
