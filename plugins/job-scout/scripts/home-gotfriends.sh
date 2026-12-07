#!/bin/zsh
# Runs on your own computer, hourly: GotFriends and jobify360 block cloud servers but not home connections.
# Usage: home-gotfriends.sh <your job-scout data repo>
# Fetches GotFriends' public executive pages (with each job's description) into <data repo>/local/gotfriends.json,
# and the jobify360 copy of each LinkedIn lead the scout marked unchecked (title, company, posted date, text) into
# <data repo>/local/jobify.json, for the morning cloud run. Commits only those two files and pushes. Read only on the web.
set -e
DATA="${1:?your job-scout data repo}"
HERE="${0:A:h}/.."
cd "$DATA"
git pull -q --ff-only
python3 -I "$HERE/collect.py" --data "$DATA" --gotfriends-only local/gotfriends.json >/dev/null
python3 -I "$HERE/collect.py" --data "$DATA" --jobify local/jobify.json >/dev/null || echo "jobify: failed this run"
git add local/gotfriends.json
[ -f local/jobify.json ] && git add local/jobify.json
git diff --cached --quiet && exit 0
git commit -q -m "gotfriends and jobify from home" -- local/gotfriends.json $( [ -f local/jobify.json ] && echo local/jobify.json )
git push -q
echo "home copies: pushed"
