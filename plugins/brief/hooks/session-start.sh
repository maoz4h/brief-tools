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
# Feature news (0.7.0): at most once a month, in the main chat only, ask whether the user wants to hear
# about new optional features; with a yes, offer one not-yet-offered feature per session. State lives in
# the Brief's .brief-tools.md (Claude writes it); the feature list is the plugin's features.md.
INPUT=""; [ -t 0 ] || INPUT="$(cat 2>/dev/null)"
SOURCE="startup"; case "$INPUT" in *'"source"'*) SOURCE="$(printf '%s' "$INPUT" | sed -n 's/.*"source"[[:space:]]*:[[:space:]]*"\([a-z]*\)".*/\1/p')";; esac
news_line() {
  [ $IN_BRIEF = 1 ] && [ "$SOURCE" = "startup" ] || return 0
  # Not while onboarding is still running.
  if [ -f "$HERE/.onboarding.md" ] && grep -Eq 'Setup: at step|Next lesson: [0-9]' "$HERE/.onboarding.md"; then return 0; fi
  local state="$HERE/.brief-tools.md" today news offered name
  today="${BRIEF_TODAY:-$(date +%Y-%m-%d)}"
  news="$(grep -m1 '^Feature news:' "$state" 2>/dev/null | sed 's/^Feature news:[[:space:]]*//')"
  offered="$(grep -m1 '^Features offered:' "$state" 2>/dev/null | sed 's/^Features offered:[[:space:]]*//')"
  days_since() { local a b; a="$(date -j -f %Y-%m-%d "$1" +%s 2>/dev/null || date -d "$1" +%s 2>/dev/null)"; b="$(date -j -f %Y-%m-%d "$today" +%s 2>/dev/null || date -d "$today" +%s 2>/dev/null)"; [ -n "$a" ] && [ -n "$b" ] && echo $(( (b - a) / 86400 )) || echo 0; }
  # The guide (0.12.0) and this news share one limit: one offer a day, and none after "stop the tips".
  # tips.md lives in the plugin's data folder (0.12.1); a Brief from 0.12.0 may still have it, until the next write.
  local tips="${CLAUDE_PLUGIN_DATA:-}/tips.md" data_arg=""
  if [ -n "${CLAUDE_PLUGIN_DATA:-}" ]; then data_arg=" --data \"$CLAUDE_PLUGIN_DATA\""; [ -f "$tips" ] || tips="$HERE/tips.md"; else tips="$HERE/tips.md"; fi
  grep -Eqi '^Tips:[[:space:]]*off' "$tips" 2>/dev/null && return 0
  grep -Eq "^- $today · .* · offered[[:space:]]*$" "$tips" 2>/dev/null && return 0
  case "$news" in
    yes)
      for name in $(sed -n 's/^- \([a-z0-9-]*\) ·.*/\1/p' "$ROOT/features.md"); do
        # Already offered or answered as a tip, under any of its names: not again as news.
        grep -Eqi "^- .* · (feature|brief|habit)/$name · " "$tips" 2>/dev/null && continue
        case ", $offered," in *", $name,"*) ;; *)
          printf '%s' "Feature news (Brief plugin): once in this chat, at a natural moment (not in the middle of a task), offer this one feature in one or two plain lines, from its line in $ROOT/features.md: $name. Just before offering it, run: python3 -I \"$ROOT/scripts/tips.py\" record --brief \"$HERE\"$data_arg --tip feature/$name --moment news --answer offered (it counts as today's one tip). If that prints PROBLEM, offer nothing and change nothing else. Otherwise add $name to the \"Features offered:\" line in $state (create the line if missing) and commit only that file (git add -- .brief-tools.md && git commit -m \"brief: feature news\" -- .brief-tools.md); tips.md is in the plugin's data folder, not the Brief. Offer nothing else from that list in this chat."
          return 0;;
        esac
      done;;
    stopped) ;;
    *)
      local d n
      d="$(printf '%s' "$news" | grep -Eo '[0-9]{4}-[0-9]{2}-[0-9]{2}' | head -1)"
      n="$(printf '%s' "$news" | awk '{print $NF}' | grep -E '^[0-9]+$' || true)"; n="${n:-0}"
      if [ -z "$news" ] || { [ -n "$d" ] && [ "$(days_since "$d")" -ge 30 ]; }; then
        printf '%s' "Feature news (Brief plugin): once in this chat, at a natural moment early on (not in the middle of a task), ask exactly: \"Want to hear about new Brief features when they come out? yes or no\". When you ask, set the \"Feature news:\" line in $state to \"Feature news: asked $today $n\" (create the file or line if missing) and commit only that file (git add -- .brief-tools.md && git commit -m \"brief: feature news\" -- .brief-tools.md). On yes: \"Feature news: yes\". On no: \"Feature news: no $today $((10#$n+1))\"; if that is the second no, write \"Feature news: stopped\" instead and say once: \"Say 'what's new in Brief' any time\". If they don't answer, leave the asked line. Commit only .brief-tools.md after each change."
      fi;;
  esac
}
# Settings (0.8.0): a Brief made before config/brief.md existed gets one offer of /brief:setup, in the main chat,
# never during onboarding. It replaces the feature news in that chat, so there's only one offer at a time.
setup_line() {
  [ $IN_BRIEF = 1 ] && [ "$SOURCE" = "startup" ] || return 0
  [ -f "$HERE/config/brief.md" ] && return 0
  if [ -f "$HERE/.onboarding.md" ] && grep -Eq 'Setup: at step|Next lesson: [0-9]' "$HERE/.onboarding.md"; then return 0; fi
  grep -q '^Setup offered:' "$HERE/.brief-tools.md" 2>/dev/null && return 0
  local today; today="${BRIEF_TODAY:-$(date +%Y-%m-%d)}"
  printf '%s' "Brief settings (Brief plugin 0.8.0): once in this chat, at a natural moment (not in the middle of a task), offer exactly: \"Brief now has a small settings file: where your tools run, which updates you get, and an inbox for your tools. Set it up now, about 2 minutes? yes or later\". When you ask, add the line \"Setup offered: $today\" to $HERE/.brief-tools.md (create the file if missing) and commit only that file (git add -- .brief-tools.md && git commit -m \"brief: setup offered\" -- .brief-tools.md). On yes, do what the brief:setup command does. Don't offer it again in this chat."
}
NEWS="$(setup_line)"
[ -z "$NEWS" ] && NEWS="$(news_line)"
[ -n "$NEWS" ] && BODY="$BODY

$NEWS"
esc() { local s="$1"; s="${s//\\/\\\\}"; s="${s//\"/\\\"}"; s="${s//$'\n'/\\n}"; s="${s//$'\r'/}"; s="${s//$'\t'/\\t}"; printf '%s' "$s"; }
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$(esc "$BODY")"
