#!/usr/bin/env python3
"""The list behind the open-questions strip above the message box (option "Open questions", off by default).

One file every tool shares: ~/.local/state/brief/open-questions.json, or the path in $BRIEF_OPEN_QUESTIONS.
  [{"q": "<question>", "answers": ["Yes", "No"], "src": "<kind>:<id>", "since": "<ISO time>",
    "context": ["<up to 3 short lines of plain text>"]}, ...]   (context may be left out)
The strip (hooks/open-questions.tsx) shows it only while the file exists, so off means no strip and no writes.
Any tool may add its questions; hq's hourly sync also adds pull requests, sessions and Morning's cards.

  open_questions.py on                     create the file (an empty list): the strip starts in the next session
  open_questions.py off                    delete the file and what it kept: the strip stops
  open_questions.py status                 prints "on, <n> waiting" or "off"
  open_questions.py add --file <json>      add {"q", "answers"?, "src"?, "context"?} (a file, so no words pass a shell)
  open_questions.py remove --src <src>     remove the item with that source
Without the file, add and remove do nothing and print nothing.
"""
import datetime
import json
import os
import sys


def paths():
    """(folder, list file, dismissed file): the one shared path, as the strip and hq's sync read it."""
    given = os.path.expanduser((os.environ.get("BRIEF_OPEN_QUESTIONS") or "").strip())
    # Only an absolute path (or ~/...) counts: a relative one would mean a different file from each folder.
    file = given if os.path.isabs(given) else os.path.expanduser(
        os.path.join("~", ".local", "state", "brief", "open-questions.json"))
    base = file[:-5] if file.endswith(".json") else file
    return os.path.dirname(file) or ".", file, base + "-dismissed.json"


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
    name = os.path.basename(file[:-5] if file.endswith(".json") else file)
    if os.path.exists(file) and not os.path.isfile(file):
        print(f"PROBLEM: {file} is not a file; set BRIEF_OPEN_QUESTIONS to a file path, or unset it")
        return 2
    if cmd == "on":
        os.makedirs(state, exist_ok=True)
        if not os.path.exists(file):
            save(file, [])
        print("open questions: on")
        return 0
    if cmd == "off":
        if os.path.isdir(state):
            for f in os.listdir(state):
                if f == os.path.basename(file) or f == os.path.basename(dismissed) or \
                        f in (name + "-cards.json", name + "-empty.json", name + "-answered.json") or \
                        (f.startswith((name + "-empty.json.", name + "-answered.json.")) and f.endswith(".tmp")) or \
                        f.startswith(name + "-morning-") or (f.startswith(os.path.basename(file) + ".") and f.endswith(".tmp")):
                    os.remove(os.path.join(state, f))
        print("open questions: off")
        return 0
    if cmd == "status":
        items = load(file, None) if os.path.exists(file) else None
        print("off" if not os.path.exists(file) else f"on, {len(items) if isinstance(items, list) else '?'} waiting")
        return 0
    if cmd not in ("add", "remove"):
        print(__doc__)
        return 2
    if not os.path.exists(file):
        return 0  # the strip is off: nothing to keep
    old = load(file, None)
    if not isinstance(old, list):
        print("open questions: the list can't be read right now (half written?); left as it is", file=sys.stderr)
        return 1  # never write over items we couldn't read
    if cmd == "remove":
        src = opt(argv, "--src")
        if not src:
            print("PROBLEM: remove needs --src")
            return 2
        save(file, [x for x in old if x.get("src") != src])
        return 0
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
    same = [x for x in old if (new.get("src") and x.get("src") == new.get("src")) or x.get("q") == new["q"]]
    at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    new["since"] = same[0].get("since") if same and same[0].get("since") else at
    save(file, [x for x in old if x not in same] + [new])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
