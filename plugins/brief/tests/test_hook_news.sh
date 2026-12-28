#!/usr/bin/env bash
# Feature news in the SessionStart hook: the monthly question appears only when due.
set -u
HOOK="$(cd "$(dirname "$0")/.." && pwd)/hooks/session-start.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
B="$T/brief"; mkdir -p "$B/config"; echo "# My Brief" > "$B/CLAUDE.md"; echo "x" > "$B/CONTEXT.md"; echo "Format: 1" > "$B/config/brief.md"
fail=0
run() { # <name> <expect: ask|offer|none> <state lines> [source] [onboarding]
  printf '%s\n' "$3" > "$B/.brief-tools.md"
  rm -f "$B/.onboarding.md"; [ -n "${5:-}" ] && printf '%s\n' "$5" > "$B/.onboarding.md"
  out="$(cd "$B" && printf '{"source":"%s"}' "${4:-startup}" | BRIEF_DIR="$B" BRIEF_TODAY=2026-12-02 bash "$HOOK")"
  got=none
  case "$out" in *"Want to hear about new Brief features"*) got=ask;; *"offer this one feature"*) got=offer;; esac
  if [ "$got" = "$2" ]; then echo "ok   $1"; else echo "FAIL $1: expected $2, got $got"; fail=1; fi
}
run "never asked"                 ask   ""
run "asked last month"            ask   "Feature news: asked 2026-11-01 0"
run "asked this month"            none  "Feature news: asked 2026-11-20 0"
run "one no, a month ago"         ask   "Feature news: no 2026-10-30 1"
run "one no, last week"           none  "Feature news: no 2026-11-25 1"
run "two no's: stopped"           none  "Feature news: stopped"
run "yes, features left"          offer "Feature news: yes
Features offered: installed-note, remember"
# Every feature in features.md, read from the file: a list written here went stale with each new feature.
ALL="$(grep -oE '^- [a-z0-9-]+ · ' "$(dirname "$HOOK")/../features.md" | sed 's/^- //; s/ · $//' | paste -sd, - | sed 's/,/, /g')"
case "$ALL" in "build-loop, installed-note, "*", merge-sure"*) ;; *) echo "FAIL features.md not read: $ALL"; fail=1;; esac
run "yes, all offered"            none  "Feature news: yes
Features offered: $ALL"
run "yes, the newest one left"    offer "Feature news: yes
Features offered: ${ALL%, *}"
printf '%s\n' "Tips: off" > "$B/tips.md"
run "tips stopped: no news"       none  "Feature news: yes"
printf '%s\n' "- 2026-12-02 · hq/Meeting prep · ab12cd34 · fits · offered" > "$B/tips.md"
run "a tip was offered today"     none  "Feature news: yes"
printf '%s\n' "- 2026-12-01 · hq/Meeting prep · ab12cd34 · fits · offered" > "$B/tips.md"
run "a tip was offered yesterday" offer "Feature news: yes"
printf '%s\n' "- 2026-11-01 · brief/build-loop · ab12cd34 · fits · no" > "$B/tips.md"
run "refused as a tip: next one"  offer "Feature news: yes"
case "$out" in *"features.md: installed-note."*) echo "ok   skips the refused one";; *) echo "FAIL offered a refused feature"; fail=1;; esac
rm "$B/tips.md"
# The command the news hands over works as printed, also with a space in the Brief's path.
B2="$T/my brief"; cp -R "$B" "$B2"; printf 'Feature news: yes\n' > "$B2/.brief-tools.md"; rm -f "$B2/.onboarding.md"
cmd="$(cd "$B2" && printf '{"source":"startup"}' | BRIEF_DIR="$B2" BRIEF_TODAY=2026-12-02 bash "$HOOK" | python3 -c '
import re, sys
raw = sys.stdin.read().replace("\\\"", "\"")
m = re.search(r"python3 -I \"[^\"]+tips\.py\" .*?--answer offered", raw)
print(m.group(0) if m else "")')"
if [ -n "$cmd" ] && bash -c "$cmd" | grep -q recorded && [ -f "$B2/tips.md" ]; then echo "ok   news command with a space in the path"; else echo "FAIL news command with a space in the path: $cmd"; fail=1; fi
# The commit it hands over works the first time, and commits only .brief-tools.md (since 0.12.1 tips.md lives in
# the plugin's data folder; one left in the Brief is never committed).
commit="$(cd "$B2" && rm -f tips.md && printf '{"source":"startup"}' | BRIEF_DIR="$B2" BRIEF_TODAY=2026-12-02 bash "$HOOK" | python3 -c '
import re, sys
m = re.search(r"\(it counts.*?\((git add [^)]*)\)", sys.stdin.read().replace("\\\"", "\""))
print(m.group(1) if m else "")')"
if [ -n "$commit" ] && (cd "$B2" && touch tips.md && git init -q . && git config user.name Dana && git config user.email dana@example.com && bash -c "$commit" >/dev/null && [ "$(git ls-files)" = ".brief-tools.md" ]); then echo "ok   first news commit (tips.md stays out of the Brief)"; else echo "FAIL first news commit: $commit"; fail=1; fi
run "resume, not startup"         none  "" resume
run "during onboarding"           none  "" startup "Setup: done
Next lesson: 4"
run "after onboarding"            ask   "" startup "Setup: done
Next lesson: none"
# project folder (not the Brief): never
out="$(cd "$T" && echo '{"source":"startup"}' | BRIEF_DIR="$B" BRIEF_TODAY=2026-12-02 bash "$HOOK")"
case "$out" in *"Feature news"*) echo "FAIL project folder got news"; fail=1;; *) echo "ok   project folder";; esac
# the offered feature is the first not offered
out="$(printf '%s\n%s\n' 'Feature news: yes' 'Features offered: installed-note' > "$B/.brief-tools.md"; cd "$B" && echo '{"source":"startup"}' | BRIEF_DIR="$B" BRIEF_TODAY=2026-12-02 bash "$HOOK")"
case "$out" in *"features.md: build-loop."*) echo "ok   offers build-loop first";; *) echo "FAIL wrong feature"; fail=1;; esac
# Settings offer (0.8.0): a Brief with no config/brief.md is offered /brief:setup once, instead of the news
rm "$B/config/brief.md"
setup() { # <name> <expect: setup|ask|none> <state> [onboarding]
  printf '%s\n' "$3" > "$B/.brief-tools.md"
  rm -f "$B/.onboarding.md"; [ -n "${4:-}" ] && printf '%s\n' "$4" > "$B/.onboarding.md"
  out="$(cd "$B" && echo '{"source":"startup"}' | BRIEF_DIR="$B" BRIEF_TODAY=2026-12-02 bash "$HOOK")"
  got=none
  case "$out" in *"Brief now has a small settings file"*) got=setup;; *"Want to hear about new Brief features"*) got=ask;; esac
  case "$out" in *"Brief now has a small settings file"*"Want to hear"*) got=both;; esac
  if [ "$got" = "$2" ]; then echo "ok   $1"; else echo "FAIL $1: expected $2, got $got"; fail=1; fi
}
setup "no config: offer setup, not news" setup ""
setup "setup offered: back to news"      ask   "Setup offered: 2026-11-30"
setup "no config, during onboarding"     none  "" "Setup: at step 3"
echo "Format: 1" > "$B/config/brief.md"
setup "config present: no setup offer"  ask   ""
exit $fail
