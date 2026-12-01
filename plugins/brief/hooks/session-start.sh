#!/usr/bin/env bash
# Brief plugin: load Brief's rules at the start of a session, so rule updates arrive with plugin updates.
# Prints nothing until the user has a Brief. Reads files only, except one copy for other agents (see below).
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CFG="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
# The Brief folder, from the "read <folder>/CONTEXT.md" line onboarding adds to the global CLAUDE.md.
BRIEF="${BRIEF_DIR:-}"  # BRIEF_DIR: optional override (tests)
[ -z "$BRIEF" ] && BRIEF="$(grep -o 'read [^ ]*/CONTEXT\.md' "$CFG/CLAUDE.md" 2>/dev/null | head -1 | sed 's#^read ##; s#/CONTEXT\.md$##')"
BRIEF="${BRIEF/#\~/$HOME}"
HERE="$(pwd -P)"
IN_BRIEF=0
if [ -n "$BRIEF" ] && [ -d "$BRIEF" ] && [ "$(cd "$BRIEF" && pwd -P)" = "$HERE" ]; then IN_BRIEF=1; fi
if [ -z "$BRIEF" ] && [ -f "$HERE/CONTEXT.md" ] && [ -f "$HERE/.onboarding.md" ]; then IN_BRIEF=1; BRIEF="$HERE"; fi
[ -z "$BRIEF" ] && exit 0
# Only a Brief made by this plugin gets the full rules: its CLAUDE.md starts with the plugin's heading,
# either the slim one (0.6.0 on) or the old copy (up to 0.5). Any other Brief is someone's own setup: Part A only.
HEAD1="$(head -1 "$HERE/CLAUDE.md" 2>/dev/null)"
case "$HEAD1" in "# My Brief"|"# Brief: rules for this folder") ;; *) IN_BRIEF=0 ;; esac
if [ $IN_BRIEF = 1 ]; then
  BODY="$(cat "$ROOT/rules.md")"
  # Old-style Brief: rules copied into its CLAUDE.md before plugin 0.6.0.
  if [ "$HEAD1" = "# Brief: rules for this folder" ]; then
    BODY="$BODY

Migration note for this chat: this Brief's CLAUDE.md ($HERE/CLAUDE.md) still holds an old copy of these rules, so rule updates can't reach it. Once, at a natural moment, offer: \"Brief's rules now update by themselves. Want me to slim your CLAUDE.md to just your own preferences? yes or no\". Follow section 5 of $ROOT/updates.md (the Brief plugin's folder is $ROOT; \${CLAUDE_PLUGIN_ROOT} in that file means this folder), on that exact file only. Change nothing without a yes."
  fi
  # A copy for agents that can't load plugins (Codex, Gemini CLI, Cursor); AGENTS.md points to it.
  if [ -f "$HERE/AGENTS.md" ] && ! cmp -s "$ROOT/rules.md" "$HERE/brief-rules.md"; then cp "$ROOT/rules.md" "$HERE/brief-rules.md" 2>/dev/null; fi
else
  BODY="$(sed -n '/^## Part A/,/^## Part B/p' "$ROOT/rules.md" | sed '$d')"
fi
esc() { local s="$1"; s="${s//\\/\\\\}"; s="${s//\"/\\\"}"; s="${s//$'\n'/\\n}"; s="${s//$'\r'/}"; s="${s//$'\t'/\\t}"; printf '%s' "$s"; }
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$(esc "$BODY")"
