---
description: Turn worth-it off - removes it from your Brief's tools list and Morning, and keeps all your data.
---

# Remove worth-it

worth-it runs only when I paste a link, so it has no schedule to stop. Do this, telling me each step in one line:

1. Find my Brief as `${CLAUDE_PLUGIN_ROOT}/skills/worth-it/SKILL.md` says ("Where things are"). With a Brief: remove the worth-it section from my `tools.md` (and its line from `config/morning.md` if one names it), add `- Removed: <today>` to `config/worth-it.md` without deleting the file, commit "worth-it: removed" and push if the Brief has a remote.
2. If my phone repo (`Phone:` in the config) has a worth-it section in its `CLAUDE.md`, ask before removing that section and `.claude/skills/worth-it/` there; never touch its `.worth-it/` data.
3. Nothing of mine is deleted. List what stays, each with the one command to delete it if I want to (never run these yourself):
   - my config: `config/worth-it.md` in my Brief;
   - my data folder (log, lessons, to-do, questions), from the config's `- Data:` line or `${CLAUDE_PLUGIN_DATA}`, and its private repo if there is one (`gh repo delete <owner/name>`);
   - the speech model and tools: `~/.cache/worth-it` (about 550 MB), and yt-dlp, ffmpeg and whisper-cpp if worth-it installed them (`brew uninstall yt-dlp ffmpeg whisper-cpp` on a Mac; other tools may use them).
4. Last: the plugin itself is removed with `/plugin uninstall worth-it`. Tell me to type it; a reinstall later finds my config and data where they are.
