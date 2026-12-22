#!/bin/bash
# Runs on your own computer: copies the few Brief files inbox-zero reads into your private inbox-zero data repo
# (brief-copy/), so the cloud run, which reads mail from strangers, never needs your Brief repo as a source it could
# write to.
# Usage: brief-copy.sh <Brief folder> <inbox-zero data repo folder>
# Uses its own clone in ~/.cache, never your working folder. Commits only brief-copy/, and only when it changed.
# Prints one line. If brief-copy/ was changed by anything but this script, it says PROBLEM, puts it back, and leaves
# the time and that commit in copy-problem, for the hq heartbeat.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: brief-copy.sh <Brief folder> <inbox-zero data repo folder>"; exit 2; }
BRIEF="$1"; DATA="$2"
STATE="${BRIEF_COPY_STATE:-$HOME/.local/state/brief-inbox-zero}"; CLONE="${BRIEF_COPY_CLONE:-$HOME/.cache/brief-inbox-zero/data}"
fail() { echo "PROBLEM: brief copy: $1"; exit 1; }
[ -f "$BRIEF/CONTEXT.md" ] || fail "no Brief at the first folder"
URL="$(git -C "$DATA" remote get-url origin 2>/dev/null)" || fail "the data folder has no GitHub repo"
mkdir -p "$STATE" "$(dirname "$CLONE")"
if [ -d "$CLONE/.git" ] && [ "$(git -C "$CLONE" remote get-url origin)" != "$URL" ]; then rm -rf "$CLONE"; rm -f "$STATE/copy-tree"; fi
[ -d "$CLONE/.git" ] || git clone -q "$URL" "$CLONE" || fail "couldn't clone the data repo"
cd "$CLONE"
git fetch -q origin main && git checkout -q -B main origin/main && git reset -q --hard origin/main && git clean -qfd || fail "couldn't pull the data repo"
note=""
now="$(git rev-parse -q --verify HEAD:brief-copy || true)"
if [ -f "$STATE/copy-tree" ] && [ "$now" != "$(cat "$STATE/copy-tree")" ]; then
  note="PROBLEM: brief-copy/ was changed by something other than this copy; put back. See: git log -- brief-copy"
  bad="$(git log -1 --format=%h -- brief-copy || true)"
fi
rm -rf brief-copy; mkdir brief-copy
for f in CONTEXT.md me.md tools.md actions.md; do
  if [ -f "$BRIEF/$f" ] && [ ! -L "$BRIEF/$f" ]; then cp "$BRIEF/$f" "brief-copy/$f"; fi
done
git add -A brief-copy
if git diff --cached --quiet; then
  said="brief copy: no change"
else
  git commit -q -m "brief-copy: Brief files for the run"
  git push -q origin main || fail "couldn't push; the next run tries again"
  said="brief copy: updated"
fi
git rev-parse HEAD:brief-copy > "$STATE/copy-tree"
if [ -n "$note" ]; then
  echo "$(date +%Y-%m-%dT%H:%M) ${bad:-unknown}" > "$STATE/copy-problem"  # read by heartbeat.md
else
  date +%Y-%m-%dT%H:%M > "$STATE/copy-last-ok"  # read by heartbeat.md
fi
echo "$said"
[ -z "$note" ] || { echo "$note"; exit 1; }
