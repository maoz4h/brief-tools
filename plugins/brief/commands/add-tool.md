---
description: See every Brief tool available, pick the ones you want, and set them up one at a time.
argument-hint: "[tool name]"
---

# Add a Brief tool

Read `${CLAUDE_PLUGIN_ROOT}/tools-map.md` and follow its "In lesson 3 and /brief:add-tool" part.

1. Find my Brief the way `/brief:status` does (the "read ... CONTEXT.md" line in my global CLAUDE.md, else `~/Dev/brief`) and read its `tools.md` and `CONTEXT.md`.
2. If `$ARGUMENTS` names a tool, go straight to setting it up. Otherwise list every tool in the map, one line each: name, what it does, where it runs, setup time. Mark the ones already in my tools.md as "added", and any not in "Tools seen" of `.brief-tools.md` in my Brief folder as "new" (see `${CLAUDE_PLUGIN_ROOT}/updates.md`; with no such file, mark none). Read the latest tool list from brief-tools' public marketplace.json when you can, so a tool added since this plugin version still shows. Put first any that match my goals in CONTEXT.md, marked "matches what you told me".
3. Ask: "Which ones? Pick one, several, or none."
4. Set up each pick as the map says, one at a time. I type any install command myself; in the Claude desktop app I may ask you to run the `claude plugin install ... --marketplace maoz4h/brief-tools` form, and you run it only on that ask. A new plugin works from my next new session.
5. On "done", add the tool's section to my tools.md, run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/tools_md.py update <Brief>/tools.md` (it rewrites only the generated "How they cooperate" part, from the installed tools' manifests; a PROBLEM line means its markers are broken: show me and leave the file), and commit with "tools: add <tool>".
6. Update `.brief-tools.md` (Tools seen: every tool shown) and commit.

Never list a tool that isn't in the map. Never install anything without my explicit ask.
