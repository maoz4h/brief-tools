#!/usr/bin/env python3
"""hq's hourly sync for the Brief plugin's open-questions strip (option "Open questions" in hq and in brief).

The list is one file every tool shares: ~/.local/state/brief/open-questions.json, or the path in
$BRIEF_OPEN_QUESTIONS. The Brief plugin owns it: its scripts/open_questions.py creates it ("on") and deletes it
("off"). Without the file (the strip is off) every command here does nothing and prints nothing.

  open_questions_sync.py sync [--owners <a,b>] [--cards <file>] [--sessions <json file>] [--dry-run]
        rebuild the items from live sources and keep the rest (questions from chats, ones added with `add`):
          pr:<url>        your own open pull requests in the owners' repos, with checks that all passed (at least
                          one; no drafts, none from anyone else)
          morning:<date>  today's Morning cards (the morning plugin's cards file), until `cards-answered`
          session:<id>    sessions waiting on the person: a JSON file [{"id": "...", "q": "..."}] (a file, so a
                          question's words never pass through a shell); an empty list clears them
        An item whose source closed is removed. One the person answered "Not yet" on stays hidden for 24 hours.
        Prints one line when something changed, nothing otherwise.
  open_questions_sync.py add --file <json>     add {"q", "answers"?, "src"?} (a file, so no words pass a shell)
  open_questions_sync.py remove --src <src>    remove the item with that source
  open_questions_sync.py cards-answered        today's Morning cards were answered
"""
import datetime
import json
import os
import re
import subprocess
import sys

BOTS = ("dependabot", "renovate", "github-actions", "[bot]")
OWNER = re.compile(r"^[A-Za-z0-9-]{1,39}$")


def paths():
    """(folder, list file, dismissed file): the one shared path, as the brief plugin's strip reads it."""
    given = os.path.expanduser((os.environ.get("BRIEF_OPEN_QUESTIONS") or "").strip())
    # Only an absolute path (or ~/...) counts: a relative one would mean a different file from each folder.
    file = given if os.path.isabs(given) else os.path.expanduser(
        os.path.join("~", ".local", "state", "brief", "open-questions.json"))
    base = file[:-5] if file.endswith(".json") else file
    return os.path.dirname(file) or ".", file, base + "-dismissed.json"


def answered_mark(state, file, day):
    return os.path.join(state, os.path.basename(file[:-5] if file.endswith(".json") else file) + f"-morning-{day}")


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def gh(args):
    out = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[:200])
    return json.loads(out.stdout or "null")


def checks_green(rollup):
    if not rollup:
        return False  # no check ran: nothing says it's ready
    for c in rollup:
        if (c.get("conclusion") or c.get("state") or "").upper() not in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            return False
    return True


def pr_items(owners):
    items = []
    for owner in owners:
        prs = gh(["search", "prs", "--owner", owner, "--author", "@me", "--state", "open", "--limit", "50",
                  "--json", "url,number,title,repository,author,isDraft"])
        for p in prs or []:
            login = ((p.get("author") or {}).get("login") or "").lower()
            if p.get("isDraft") or any(b in login for b in BOTS):
                continue
            view = gh(["pr", "view", p["url"], "--json", "statusCheckRollup,mergeable"])
            if not checks_green(view.get("statusCheckRollup")) or view.get("mergeable") == "CONFLICTING":
                continue
            title = p["title"] if len(p["title"]) <= 50 else p["title"][:49] + "…"
            items.append({"q": f"Merge {p['repository']['name']}#{p['number']}: {title}?", "src": "pr:" + p["url"],
                          "answers": ["Merge", "Not yet"]})
    return items


def morning_item(cards_file, state, file):
    if not cards_file:
        return []
    cards = load(os.path.expanduser(cards_file), {})
    today = datetime.date.today().isoformat()
    if not isinstance(cards, dict) or cards.get("date") != today or \
            os.path.exists(answered_mark(state, file, today)):
        return []
    n = len(cards.get("cards") or [])
    if not n:
        return []
    return [{"q": f"Morning {today[5:]}: {n} cards not answered", "src": "morning:" + today,
             "answers": ["Answer as cards"]}]


def session_items(specs):
    items = []
    for x in specs if isinstance(specs, list) else []:
        sid, q = (x.get("id"), x.get("q")) if isinstance(x, dict) else (None, None)
        if isinstance(sid, str) and isinstance(q, str) and sid.strip() and q.strip():
            items.append({"q": q.strip()[:300], "src": "session:" + sid.strip(), "answers": ["Yes", "No"]})
    return items


def merge(old, fresh, kinds, dismissed, at):
    """Replace the items of the source kinds rebuilt now; keep everything else, and each item's first time."""
    keep = [x for x in old if (x.get("src") or "").split(":")[0] not in kinds]
    known = {x.get("src"): x for x in old if x.get("src")}
    cutoff = (at - datetime.timedelta(hours=24)).isoformat()
    out = list(keep)
    for x in fresh:
        if str(dismissed.get(x["src"], "")) > cutoff:
            continue
        prev = known.get(x["src"])
        x["since"] = prev.get("since") if prev and prev.get("since") else at.isoformat(timespec="seconds")
        out.append(x)
    return out


def opt(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    state, file, dismissed = paths()
    if cmd not in ("sync", "add", "remove", "cards-answered"):
        print(__doc__)
        return 2
    if not os.path.exists(file):
        return 0  # the strip is off: nothing to keep
    old = load(file, None)
    if not isinstance(old, list):
        print("open questions: the list can't be read right now (half written?); left as it is", file=sys.stderr)
        return 1  # never write over items we couldn't read
    at = now()

    if cmd == "cards-answered":
        open(answered_mark(state, file, datetime.date.today().isoformat()), "w").close()
        save(file, [x for x in old if not str(x.get("src", "")).startswith("morning:")])
        return 0
    if cmd == "remove":
        src = opt(argv, "--src")
        if not src:
            print("PROBLEM: remove needs --src")
            return 2
        save(file, [x for x in old if x.get("src") != src])
        return 0
    if cmd == "add":
        item = load(opt(argv, "--file") or "", None)
        if not isinstance(item, dict) or not isinstance(item.get("q"), str) or not item["q"].strip():
            print("PROBLEM: add needs --file with a JSON object that has a \"q\"")
            return 2
        new = {"q": item["q"].strip()[:300]}
        answers = [a.strip()[:24] for a in item.get("answers") or [] if isinstance(a, str) and a.strip()][:4]
        new["answers"] = answers or ["Yes", "No"]
        if isinstance(item.get("src"), str) and item["src"].strip():
            new["src"] = item["src"].strip()
        same = [x for x in old if (new.get("src") and x.get("src") == new.get("src")) or x.get("q") == new["q"]]
        new["since"] = same[0].get("since") if same and same[0].get("since") else at.isoformat(timespec="seconds")
        save(file, [x for x in old if x not in same] + [new])
        return 0

    owners = [o.strip() for o in (opt(argv, "--owners") or "").split(",") if o.strip()]
    bad = [o for o in owners if not OWNER.match(o)]
    if bad:
        print(f"PROBLEM: not a GitHub owner name: {', '.join(bad)}")
        return 2
    fresh, kinds = [], set()
    if owners:
        try:
            fresh += pr_items(owners)
            kinds.add("pr")
        except (RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
            print(f"open questions: pull requests not checked ({e})", file=sys.stderr)  # keep the PR items as they are
    fresh += morning_item(opt(argv, "--cards"), state, file)
    kinds.add("morning")
    if opt(argv, "--sessions"):
        specs = load(opt(argv, "--sessions"), None)
        if specs is None:
            print("PROBLEM: --sessions needs a JSON file with a list")
            return 2
        fresh += session_items(specs)
        kinds.add("session")
    d = load(dismissed, {})
    d = d if isinstance(d, dict) else {}
    cutoff = (at - datetime.timedelta(hours=24)).isoformat()
    if any(str(v) <= cutoff for v in d.values()) and "--dry-run" not in argv:
        save(dismissed, {k: v for k, v in d.items() if str(v) > cutoff})
    new = merge(old, fresh, kinds, d, at)
    before = {x.get("src") or x.get("q") for x in old}
    after = {x.get("src") or x.get("q") for x in new}
    added, removed = len(after - before), len(before - after)
    if "--dry-run" in argv:
        print(json.dumps(new, ensure_ascii=False, indent=1))
        return 0
    if added or removed:
        save(file, new)
        print(f"open questions: +{added} -{removed}, {len(new)} waiting")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
