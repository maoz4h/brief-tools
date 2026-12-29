#!/usr/bin/env python3
"""hq's hourly sync for the Brief plugin's open-questions strip (option "Open questions" in hq and in brief).

The list is one file every tool shares: ~/.local/state/brief/open-questions.json, or the path in
$BRIEF_OPEN_QUESTIONS. The Brief plugin owns it: its scripts/open_questions.py creates it ("on") and deletes it
("off"). Without the file (the strip is off) every command here does nothing and prints nothing.

  open_questions_sync.py sync [--owners <a,b>] [--cards <file>] [--sessions <json file>] [--dry-run]
        rebuild the items from live sources and keep the rest (questions from chats, ones added with `add`):
          pr:<url>        open pull requests in the owners' repos (no drafts, no bots, no failed or running checks).
                          Yours with checks that all passed: "Merge ...?". Yours with no checks, and in your own
                          account also other people's: "Look at ...?", which says so and offers no merge
          morning:<date>  today's Morning cards (the morning plugin's cards file), until `cards-answered`
          session:<id>    sessions waiting on the person: a JSON file [{"id", "q", "context"?}] (a file, so a
                          question's words never pass through a shell); an empty list clears them
        An item whose source closed is removed. One the person answered "Not yet" on stays hidden for 24 hours.
        So does any question they answered (the strip writes those down), unless its words changed: then it's new.
        Prints one line when something changed, nothing otherwise.
  open_questions_sync.py add --file <json>     add {"q", "answers"?, "src"?, "context"?} (a file, so no words pass a shell);
                                               one they answered in the last 24 hours isn't added again
  open_questions_sync.py remove --src <src>    remove the item with that source
  open_questions_sync.py cards-answered        today's Morning cards were answered
"""
import datetime
import json
import os
import re
import subprocess
import sys
import unicodedata

BOTS = ("dependabot", "renovate", "renovate-bot", "github-actions")
# Double-quote lookalikes, and letters that draw as nothing.
QUOTES = "\"\u00ab\u00bb\u201c\u201d\u201e\u201f\u2033\u2036\u02ba\u05f4\u275d\u275e\u301d\u301e\u301f\uff02"
BLANKS = "\u115f\u1160\u3164\uffa0\u2800"
# How long an answered question stays off the list. Long enough for what the answer started (a merge, a session's next
# step) to close the source itself; short enough that one which never closed is asked again the next day, not lost.
# The same day "Not yet" gets.
ANSWERED_FOR = datetime.timedelta(hours=24)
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


def answered_file(file):
    """The questions the person answered, written by the brief plugin's strip: [{"src"?, "q", "at"}]. Only read here."""
    return (file[:-5] if file.endswith(".json") else file) + "-answered.json"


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


def answered_lately(file, at):
    """{(source, words)} of the questions answered in the last ANSWERED_FOR. A strip too old to write them, or a file
    that can't be read, hides nothing: a question asked twice is better than one lost."""
    out = set()
    records = load(answered_file(file), [])
    for r in records if isinstance(records, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("q"), str) or not isinstance(r.get("src"), (str, type(None))):
            continue
        try:
            age = at - datetime.datetime.fromisoformat(str(r.get("at")).replace("Z", "+00:00"))
        except (ValueError, TypeError):  # no time, or one without a zone
            continue
        if abs(age) < ANSWERED_FOR:  # a clock that was ahead can't hide a question for years
            out.add(key_of(r))
    return out


def key_of(item):
    return item.get("src") or "", item["q"].strip()


def gh(args):
    out = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[:200])
    return json.loads(out.stdout or "null")


def checks_state(rollup):
    """"passed" (at least one succeeded, none failed or running), "none" (no check ran) or "open"."""
    ends = [(c.get("conclusion") or c.get("state") or "").upper() for c in rollup or []]
    if any(e not in ("SUCCESS", "NEUTRAL", "SKIPPED") for e in ends):
        return "open"
    return "passed" if "SUCCESS" in ends else "none"  # all skipped: nothing was checked


def is_bot(author):
    login = str(author.get("login") or "").lower()
    return author.get("is_bot") is True or login in BOTS or login.endswith("[bot]") or login.startswith("app/")


def words(raw, limit):
    """Someone else's text as plain words on one line, with nothing that could look like a question's end or answer."""
    text = "".join(" " if not ch.isprintable() or ch in BLANKS else "-" if unicodedata.category(ch) == "Pd" or ch == "\u2212"
                   else "'" if ch in QUOTES else ch for ch in str(raw or ""))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def pr_items(owners):
    me = str((gh(["api", "user"]) or {}).get("login") or "").lower()
    if not me:
        raise RuntimeError("GitHub didn't say who you are")
    ready, others = [], []
    for owner in owners:
        # Other people's pull requests only in the person's own account: an organization's would be everyone's.
        # Their own are searched for apart, so many from others can't push them out of the first 50.
        prs = {}
        for whose in [["--author", "@me"]] + ([[]] if owner.lower() == me else []):
            for p in gh(["search", "prs", "--owner", owner, *whose, "--state", "open", "--limit", "50",
                         "--json", "url,number,title,repository,author,isDraft"]) or []:
                prs.setdefault(p["url"], p)
        for p in prs.values():
            login = (p.get("author") or {}).get("login") or ""
            if p.get("isDraft") or is_bot(p.get("author") or {}):
                continue
            view = gh(["pr", "view", p["url"], "--json", "statusCheckRollup,mergeable"])
            checks = checks_state(view.get("statusCheckRollup"))
            if checks == "open" or view.get("mergeable") == "CONFLICTING":
                continue
            name, title = f"{p['repository']['name']}#{p['number']}", words(p["title"], 50)
            src = "pr:" + p["url"]
            if login.lower() == me and checks == "passed":
                ready.append({"q": f"Merge {name}: {title}?", "src": src, "answers": ["Merge", "Not yet"],
                              "context": ["Your pull request.", "Every check passed."]})
                continue
            who = "yours" if login.lower() == me else f"by {words(login, 39) or 'someone else'}, not yours"
            ran = "no checks ran" if checks == "none" else "its checks passed"
            # Its own source: "Look at it" hides this one for a day, not the "Merge?" that comes once the checks pass.
            others.append({"q": f'Look at {name} ({who}, {ran}): "{title}"?', "src": src + "#look",
                           "answers": ["Look at it", "Not yet"],
                           "context": ["Not checked by HQ: read it before you decide to merge it."] +
                                      (["Whoever wrote it can also change its checks."]
                                       if login.lower() != me and checks == "passed" else [])})
    return ready + others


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
            item = {"q": q.strip()[:300], "src": "session:" + sid.strip(), "answers": ["Yes", "No"]}
            if context_of(x.get("context")):
                item["context"] = context_of(x["context"])
            items.append(item)
    return items


def merge(old, fresh, kinds, dismissed, answered, at):
    """Replace the items of the source kinds rebuilt now; keep everything else, and each item's first time.
    An unanswered Morning goes first. Morning has its own mark for "answered" (answered_mark)."""
    keep = [x for x in old if (x.get("src") or "").split(":")[0] not in kinds]
    known = {x.get("src"): x for x in old if x.get("src")}
    cutoff = (at - datetime.timedelta(hours=24)).isoformat()
    out = list(keep)
    for x in fresh:
        if str(dismissed.get(x["src"], "")) > cutoff or key_of(x) in answered:
            continue
        prev = known.get(x["src"])
        x["since"] = prev.get("since") if prev and prev.get("since") else at.isoformat(timespec="seconds")
        out.append(x)
    return sorted(out, key=lambda x: not str(x.get("src") or "").startswith("morning:"))


def context_of(raw):
    """Up to three short lines of plain text, shown on the question's card; [] when there are none."""
    lines = [" ".join("".join(ch if ch.isprintable() else " " for ch in c).split())[:200]
             for c in (raw if isinstance(raw, list) else []) if isinstance(c, str)]
    return [c for c in lines if c][:3]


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
        if context_of(item.get("context")):
            new["context"] = context_of(item["context"])
        if key_of(new) in answered_lately(file, at):
            print("open questions: answered in the last 24 hours, not added again")
            return 0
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
    # Asking GitHub takes a while: read the list again, so an answer given meanwhile isn't undone by the older copy.
    old = load(file, None)
    if not isinstance(old, list):
        return 0 if not os.path.exists(file) else 1  # turned off meanwhile, or half written: leave it
    d = load(dismissed, {})
    d = d if isinstance(d, dict) else {}
    cutoff = (at - datetime.timedelta(hours=24)).isoformat()
    if any(str(v) <= cutoff for v in d.values()) and "--dry-run" not in argv:
        save(dismissed, {k: v for k, v in d.items() if str(v) > cutoff})
    new = merge(old, fresh, kinds, d, answered_lately(file, at), at)
    before = {x.get("src") or x.get("q") for x in old}
    after = {x.get("src") or x.get("q") for x in new}
    added, removed = len(after - before), len(before - after)
    if "--dry-run" in argv:
        print(json.dumps(new, ensure_ascii=False, indent=1))
        return 0
    if new != old:  # also when a question's words changed: checks that ran since, or another order
        save(file, new)
    if added or removed:
        print(f"open questions: +{added} -{removed}, {len(new)} waiting")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
