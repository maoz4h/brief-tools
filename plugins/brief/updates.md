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

- "Update: brief 0.4.2 → 0.5.0 adds <one line from the notes>. Update now?"
- "New: <tool> is in Brief tools: <its description>. Want it?"
- Nothing new: say nothing about updates (in `/brief:status`: "Brief tools: up to date").

On a yes to an update: `claude plugin marketplace update brief-tools`, then `claude plugin update <name>@brief-tools`, then say "Done. It works from your next new session." On a yes to a new tool: set it up as `tools-map.md` says. Once the user has answered (yes or no), update `.brief-tools.md` to the latest tag and the full tool list and commit it, so the same news isn't shown twice. `/brief:status` itself writes nothing: if the user answers in the same chat, do it then.
