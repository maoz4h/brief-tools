# Checking for Brief updates

Used by `/brief:status`, `/brief:add-tool` and the weekly tidy-up in the user's Brief CLAUDE.md. The user needs no GitHub account for this. **Read only:** install or update nothing without the user's explicit yes.

## 1. What's installed

Run `claude plugin list --json` and keep the plugins whose id ends in `@brief-tools`, with their versions. If the command fails, say "can't check for updates: couldn't list installed plugins" and stop.

## 2. What's available

Public pages, no sign-in (use `curl -fsS`, or WebFetch):
- Latest release and its notes: `https://api.github.com/repos/maoz4h/brief-tools/releases/latest` (fields `tag_name`, `body`).
- The tool list: `https://raw.githubusercontent.com/maoz4h/brief-tools/main/.claude-plugin/marketplace.json` (`plugins[].name`, `description`).
- Each installed plugin that lives in brief-tools: `https://raw.githubusercontent.com/maoz4h/brief-tools/main/plugins/<name>/.claude-plugin/plugin.json` (`version`).
If `gh` is signed in, `gh release view -R maoz4h/brief-tools` works too. If none of these can be read, say "can't check for updates" in one line, and never guess.

## 3. Compare

Keep `.brief-tools.md` in the user's Brief folder (commit it when it changes; create it the first time):

> Last seen release: v2026.12.01-6
> Tools seen: brief, worth-it

- **Update:** an installed plugin whose version is lower than the one in its plugin.json. Tools whose code lives elsewhere (worth-it) have no comparable version here: skip them.
- **New tool:** a name in marketplace.json that isn't in "Tools seen" and isn't installed. An installed tool missing from "Tools seen" is not news: say nothing about it.
- **What changed:** the release notes since "Last seen release" (if the latest tag differs, use its notes).

## 4. Say it, one line each

Also check the migration in section 5 when the Brief folder's CLAUDE.md still starts with "# Brief: rules for this folder".


- "Update: brief 0.4.2 → 0.5.0 adds <one line from the notes>. Update now?"
- "New: <tool> is in Brief tools: <its description>. Want it?"
- Nothing new: say nothing about updates (in `/brief:status`: "Brief tools: up to date").

On a yes to an update: `claude plugin marketplace update brief-tools`, then `claude plugin update <name>@brief-tools`, then say "Done. It works from your next new session." On a yes to a new tool: set it up as `tools-map.md` says. Once the user has answered (yes or no), update `.brief-tools.md` to the latest tag and the full tool list and commit it, so the same news isn't shown twice. `/brief:status` itself writes nothing: if the user answers in the same chat, do it then.

## 5. One-time migration of an old Brief CLAUDE.md

Before plugin 0.6.0, onboarding copied Brief's rules into the user's own CLAUDE.md (it starts with "# Brief: rules for this folder"), so rule updates couldn't reach them. **Only that one file:** the CLAUDE.md in the Brief folder, and only when its first line is exactly "# Brief: rules for this folder". Never slim, rewrite or merge any other CLAUDE.md (a global one, a project's, or a Brief with a different first line), even if it looks similar. When you see that heading in the Brief folder's CLAUDE.md, offer once: "Brief's rules now update by themselves. Want me to slim your CLAUDE.md to just your own preferences? yes or no". Note the offer in `.brief-tools.md` ("Migration offered: <date>") so it isn't repeated; offer again only if they say "later".

On yes:
1. Compare their CLAUDE.md with `${CLAUDE_PLUGIN_ROOT}/templates/legacy/CLAUDE-up-to-0.5.md`. Every line that isn't in that old template is theirs.
2. Show the new file: `${CLAUDE_PLUGIN_ROOT}/templates/CLAUDE.md`, with their own lines under "My own rules" (or the "(none yet)" line if there are none). Ask "Write it? yes or no".
3. On yes: write it, copy `rules.md` to `brief-rules.md`, copy `templates/AGENTS.md` over AGENTS.md if it's the old one-line version, and commit with "brief: rules now come from the plugin". Say in one line that future rule changes arrive with Brief updates.
