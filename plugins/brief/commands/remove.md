---
description: Stop the Brief plugin from shaping your sessions. Keeps every file in your Brief; lists what stays and how to delete each if you want.
argument-hint: ""
---

# Remove Brief

The undo for `/brief:setup` and `/brief:onboard` (Brief interface v2, part 6). It stops things; it never deletes my data. Ask before each change.

1. Find my Brief the way `/brief:status` does. Say in one line what this will do: "Brief stops loading its rules into your chats. Your Brief files stay where they are."
2. **The read line.** If my global CLAUDE.md (`$CLAUDE_CONFIG_DIR/CLAUDE.md` if set, else `~/.claude/CLAUDE.md`) has the line onboarding added ("At the start of a session, read <folder>/CONTEXT.md ..."), show it and ask "Remove this line, so chats stop reading your Brief? yes or no". Remove only that line, only on yes. Change nothing else in that file.
3. **tools.md.** Ask "Remove the brief section from your tools.md? yes or no"; on yes, remove only the `## brief` section and the generated "How they cooperate" part (its heading and everything from the `brief:generated start` line to the `brief:generated end` line), and commit with "tools: remove brief".
4. **brief-learn's schedule.** If a cloud routine or a scheduled task runs brief-learn (`/brief:learn`, or "run brief-learn"), show it and ask "Stop brief-learn's schedule? yes or no"; on yes, remove only that schedule and set `Learn: off` in `config/brief.md`. Its proposals pull request, if open, stays for you to close.
4b. **The open-questions strip.** If `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/open_questions.py status` says `on`, ask "Turn off the strip of open questions? yes or no"; on yes, run it with `off` and set `Open questions: off` in `config/brief.md`.
4c. **The message times.** If `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/message_times.py status` says `on`, ask "Turn off the times under messages? yes or no"; on yes, run it with `off` and set `Message times: off` in `config/brief.md`.
5. **Other tools.** If tools.md lists other Brief tools, say that they read this Brief too and each has its own `/<tool>:remove`. Don't remove them.
6. **The plugin itself.** Say: "To uninstall the plugin, type: /plugin uninstall brief@brief-tools". Don't run it myself unless I ask in so many words.
7. **What stays**, one line each, with how to delete it if I want, and never deleted by you:
   - the Brief folder and its files (`CONTEXT.md`, `me.md`, `projects/`, `tools.md`, `checks.md`, `config/brief.md`): delete the folder yourself;
   - the private GitHub repos (the Brief, and the inbox if `config/brief.md` names one): `gh repo delete <owner>/<repo>`, which can't be undone;
   - `brief-rules.md`, `AGENTS.md` and `.brief-tools.md` in the Brief folder: plain files, delete them if you like.
