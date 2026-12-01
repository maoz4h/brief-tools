#!/bin/zsh
# Runs on your own computer, hourly: GotFriends blocks cloud servers but not home connections.
# Usage: home-gotfriends.sh <your job-scout data repo>
# Fetches GotFriends' public executive pages (with each job's description) into
# <data repo>/local/gotfriends.json for the morning cloud run, commits only that file and pushes.
# Read only on the web.
set -e
DATA="${1:?your job-scout data repo}"
HERE="${0:A:h}/.."
cd "$DATA"
git pull -q --ff-only
python3 -I "$HERE/collect.py" --data "$DATA" --gotfriends-only local/gotfriends.json >/dev/null
git add local/gotfriends.json
git diff --cached --quiet && exit 0
git commit -q -m "gotfriends from home" -- local/gotfriends.json
git push -q
echo "gotfriends: pushed"
