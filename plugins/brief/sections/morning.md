# brief in Morning

Included by the `morning` plugin when both are installed. Interface v2, part 5a.

- **When:** every day; most days there's nothing to show.
- **Read:** what `scripts/tips.py` in this plugin's folder prints for `next --moment morning` (with `--weekly` on the person's weekly day), run as this plugin's `commands/tips.md` says. Read only, except `tips.md` in this plugin's data folder (always pass `--data "${CLAUDE_PLUGIN_DATA}"`).
- **Show:** at most one line, last in Morning: the one tip that fits them, offered as `commands/tips.md` says. `none`, a problem, or no line that really fits: say nothing.
- **Answers:** yes, no or later, handled as `commands/tips.md` says. "stop the tips" ends them.
- **After, shown or not:** `tips.py seen` with the same `--have` and `--config`, so a new option is noticed after an update. `tips.md` is in the plugin's data folder, not the Brief: nothing to commit.
