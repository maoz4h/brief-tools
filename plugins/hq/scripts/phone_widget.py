#!/usr/bin/env python3
"""The open-questions strip on an Android phone (hq's option "Phone widget"): makes the widget's data.json.

  phone_widget.py start --out <new folder>   for setup: the widget's files with an empty list, ready to check and publish
  phone_widget.py data [--force]   write data.json when the phone needs a new one, and print "CHANGED <its path>".
                                   Prints SAME when the phone has this list already, and nothing when the strip is off
  phone_widget.py sent             after the upload worked: remember what the phone has

The questions go in the strip's own words, so both screens read the same (one over 140 characters is shortened); their
context lines never leave the computer.
Keys and passwords it recognizes come out as [hidden]. An unchanged list is sent again after 6 hours, because the
widget calls a list old after 12.
State: ~/.local/state/brief-hq/phone-widget/ (or $BRIEF_HQ_STATE). Standard library only; never the network.
"""
import datetime as dt
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chat_notes  # noqa: E402
import open_questions_sync as strip  # noqa: E402

LONGEST = 140       # characters of a question; a longer one doesn't fit a Home screen
MOST = 30           # as many as the widget shows
ROOM = 15000        # bytes; a widget's data file may hold 16 KB
AGAIN = dt.timedelta(hours=6)
PULL = re.compile(r"pr:(https://github\.com/[\w.-]+/[\w.-]+/pull/\d+)")


def folder():
    return os.path.join(os.path.dirname(chat_notes.state_path()), "phone-widget")


def words(value, most):
    """One line of plain text with no recognizable secret, at most `most` characters."""
    if not isinstance(value, str):
        return ""
    text = chat_notes.SECRET_FIELD.sub(r"\1[hidden]", chat_notes.SECRET.sub("[hidden]", value))
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "\u2026"


def rows(questions, most):
    out = []
    for x in questions:
        if not isinstance(x, dict) or not words(x.get("q"), most):
            continue
        pull = PULL.fullmatch(x["src"]) if isinstance(x.get("src"), str) else None
        answers = x.get("answers") if isinstance(x.get("answers"), list) else []
        out.append({"q": words(x["q"], most), "since": words(x.get("since"), 40),
                    "note": words(" / ".join(a for a in answers if isinstance(a, str)), 60),
                    "url": pull.group(1) if pull else ""})
    return out[:MOST]


def fitted(questions):
    """The rows, with the questions cut shorter only when the whole list would be too big for the phone."""
    for most in (LONGEST, 90, 60):
        items = rows(questions, most)
        if len(json.dumps(items, ensure_ascii=False).encode()) <= ROOM:
            break
    return items


def idle_line(file):
    """The line the computer's empty strip shows now, so the phone shows the same one."""
    kept = strip.load(re.sub(r"\.json$", "", file) + "-empty.json", {})
    return words(kept.get("line"), 90) if isinstance(kept, dict) and kept.get("on") is True else ""


def data(force=False):
    file = strip.paths()[1]
    if not os.path.exists(file):
        return 0  # the strip is off
    questions = strip.load(file, None)
    if not isinstance(questions, list):
        print("phone widget: the list can't be read right now; the phone keeps what it has", file=sys.stderr)
        return 1
    items = fitted(questions)
    line = "" if items else idle_line(file)
    now = dt.datetime.now(dt.timezone.utc)
    has = strip.load(os.path.join(folder(), "sent.json"), {})
    has = has if isinstance(has, dict) else {}
    try:
        age = now - dt.datetime.fromisoformat(str(has.get("at")).replace("Z", "+00:00"))
        fresh = dt.timedelta(0) <= age < AGAIN
    except (ValueError, TypeError):
        fresh = False
    if not force and fresh and (has.get("items"), has.get("line")) == (items, line):
        print("SAME")
        return 0
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    path = os.path.join(folder(), "data.json")
    strip.save(path, {"at": stamp(), "items": items, "line": line})
    print("CHANGED " + path)
    return 0


def stamp():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def start(out):
    """No real question goes into the widget's first version: the list follows with the first `data`."""
    out = os.path.abspath(os.path.expanduser(out))
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        print("PROBLEM: --out must be a new or empty folder")
        return 2
    os.makedirs(out, mode=0o700, exist_ok=True)
    source = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "widget")
    for name in ("widget.js", "widget.json"):
        shutil.copyfile(os.path.join(source, name), os.path.join(out, name))
    strip.save(os.path.join(out, "data.json"), {"at": stamp(), "items": [], "line": ""})
    print(out)
    return 0


def sent():
    made = strip.load(os.path.join(folder(), "data.json"), None)
    if not isinstance(made, dict):
        print("PROBLEM: no data.json to remember; run data first")
        return 2
    strip.save(os.path.join(folder(), "sent.json"), made)
    return 0


def main(argv):
    if argv[:1] == ["data"] and argv[1:] in ([], ["--force"]):
        return data(force=len(argv) > 1)
    if argv[:2] == ["start", "--out"] and len(argv) == 3 and argv[2]:
        return start(argv[2])
    if argv == ["sent"]:
        return sent()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
