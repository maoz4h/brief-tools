#!/usr/bin/env bash
# Feature news in the SessionStart hook: the monthly question appears only when due.
set -u
HOOK="$(cd "$(dirname "$0")/.." && pwd)/hooks/session-start.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
B="$T/brief"; mkdir -p "$B"; echo "# My Brief" > "$B/CLAUDE.md"; echo "x" > "$B/CONTEXT.md"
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
run "yes, all offered"            none  "Feature news: yes
Features offered: build-loop, installed-note, remember, no-worse"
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
exit $fail
