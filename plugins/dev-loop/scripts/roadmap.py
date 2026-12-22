#!/usr/bin/env python3
"""dev-loop roadmap: every project's own roadmap, in one page of the Brief.

Reads the roadmaps listed under `## Roadmaps` in config/dev-loop.md (`- <name> | <path>`; a path is absolute, starts
with ~/, or is relative to the Brief) and never changes them. Writes the page named on `Roadmap file:` (a path inside
the Brief), and with --json also a JSON copy for a page or a widget.

A roadmap can be:
  - Markdown: items (`- ` or `* `) under headings that say Now, Next, Later or Done; `- [x]` anywhere counts as done;
  - JSON: {"cards": [{"title", "column"}]} or a list of {"title", "status"}, with column or status now/next/later/done.

  roadmap.py --brief <Brief> [--json <out.json>] [--today YYYY-MM-DD]
"""
import argparse
import datetime
import json
import os
import re
import sys

LANES = ("now", "next", "later")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
NOW_WORDS = ("in progress", "in-progress", "doing", "active", "started", "wip", "current")
ITEM = re.compile(r"^\s{0,3}[-*]\s+(\[[ xX]\]\s+)?(.+)$")


class Problem(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def config(brief):
    path = os.path.join(brief, "config", "dev-loop.md")
    if not os.path.isfile(path):
        raise Problem("no config/dev-loop.md in the Brief; run /dev-loop:setup")
    text = read(path)
    top = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]
    m = re.search(r"^- Roadmap file:[ \t]*(.*)$", top, re.M | re.I)
    out = (m.group(1).strip() if m else "")
    if out.lower() in ("", "off", "none", "-"):
        raise Problem("no `Roadmap file:` line, so this option is off")
    if os.path.isabs(os.path.expanduser(out)) or ".." in out.replace("\\", "/").split("/"):
        raise Problem("`Roadmap file:` must be a path inside the Brief, like docs/roadmaps.md")
    items = []
    m = re.search(r"^## Roadmaps\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    for line in (m.group(1).splitlines() if m else []):
        if line.startswith("- ") and "|" in line:
            name, _, where = line[2:].partition("|")
            if name.strip() and where.strip():
                items.append((name.strip(), where.strip()))
    if not items:
        raise Problem("no roadmaps listed under `## Roadmaps` (`- <name> | <path>`)")
    return os.path.join(brief, out), items


def lane_of(word):
    """The lane a heading or status names: its first lane word wins ("Later, not now" is Later)."""
    w = (word or "").strip().lower()
    if any(w.startswith(n) for n in NOW_WORDS):
        return "now"
    first = None
    for lane in LANES + ("done", "shipped"):
        m = re.search(r"\b" + lane + r"\b", w)
        if m and (first is None or m.start() < first[0]):
            first = (m.start(), "done" if lane == "shipped" else lane)
    return first[1] if first else None


def clean(text):
    return re.sub(r"\*\*|`", "", text).strip()[:160]


def from_markdown(text):
    lanes, done, lane, level = {l: [] for l in LANES}, 0, None, 0
    for line in text.splitlines():
        h = HEADING.match(line)
        if h:
            depth, named = len(h.group(1)), lane_of(h.group(2))
            if named:
                lane, level = named, depth
            elif depth <= level:
                lane, level = None, 0   # a new section at the lane's level or above ends the lane
            continue                     # a subheading inside a lane keeps it
        m = ITEM.match(line)
        if not m:
            continue
        if m.group(1) and m.group(1).strip("[] ").lower() == "x":
            done += 1
        elif lane == "done":
            done += 1
        elif lane in LANES:
            lanes[lane].append(clean(m.group(2)))
    return lanes, done


def from_json(data):
    cards = data.get("cards") if isinstance(data, dict) else data
    if not isinstance(cards, list):
        raise ValueError("no cards")
    lanes, done = {l: [] for l in LANES}, 0
    for c in sorted((c for c in cards if isinstance(c, dict)), key=lambda c: (isinstance(c.get("order"), str), str(c.get("order", 0)).zfill(12))):
        lane = lane_of(str(c.get("column") or c.get("status") or ""))
        if lane == "done":
            done += 1
        elif lane in LANES and c.get("title"):
            lanes[lane].append(clean(str(c["title"])))
    return lanes, done


def load(brief, where):
    path = os.path.expanduser(where)
    path = path if os.path.isabs(path) else os.path.join(brief, path)
    if not os.path.isfile(path):
        return None, "missing"
    text = read(path)
    try:
        if path.endswith(".json"):
            lanes, done = from_json(json.loads(text))
        else:
            lanes, done = from_markdown(text)
    except ValueError:
        return None, "not a roadmap this can read"
    if not any(lanes.values()) and not done:
        return None, "no Now, Next, Later or Done items found"
    return {"lanes": lanes, "done": done}, None


def build(brief, today):
    out, listed = config(brief)
    projects, unread = [], []
    for name, where in listed:
        p, why = load(brief, where)
        if p:
            projects.append(dict(p, name=name, source=where))
        else:
            unread.append({"name": name, "source": where, "why": why})
    lines = ["# All roadmaps", "",
             f"Built {today} from {len(projects)} roadmap(s) by dev-loop. Each project's own file is read, never "
             "changed; change the item there.", ""]
    for lane in LANES:
        lines.append(f"## {lane.capitalize()}")
        rows = [f"- **{p['name']}**: {t}" for p in projects for t in p["lanes"][lane]]
        lines += rows or ["- nothing"]
        lines.append("")
    lines.append("## Done so far")
    lines += [f"- {p['name']}: {p['done']}" for p in projects] or ["- nothing"]
    if unread:
        lines += ["", "## Couldn't read"] + [f"- {u['name']} ({u['source']}): {u['why']}" for u in unread]
    return out, "\n".join(lines) + "\n", {"built": today, "projects": projects, "unread": unread}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", required=True)
    ap.add_argument("--json")
    ap.add_argument("--today", default=datetime.date.today().isoformat())
    a = ap.parse_args(argv)
    try:
        out, page, data = build(a.brief, a.today)
    except Problem as e:
        print(f"PROBLEM: {e}")
        return 2
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    n = sum(len(p["lanes"][l]) for p in data["projects"] for l in LANES)
    print(f"roadmap: {len(data['projects'])} read, {n} open items"
          + (f", {len(data['unread'])} couldn't be read" if data["unread"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
