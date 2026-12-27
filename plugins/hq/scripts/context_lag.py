#!/usr/bin/env python3
"""Which project lines in the Brief's CONTEXT.md are older than that project's own file? HQ's evening gap check
(option "Evening gap check", off by default) reads this.

  context_lag.py <Brief>

One line per lagging line: "LAG <line number> <project file> <date of the line> <newest date in the file>".
Nothing lags: prints nothing. A lag isn't a mistake by itself: read the file's newer lines first.

Only lines under "## Projects" count (every line, in a CONTEXT.md without that heading): the date of an open decision
or an event says when it came up, not when it was checked. A line belongs to each projects/<name>.md it names; one
that names none belongs to the file of its bold name ("- **Kestrel Site**: ..." is projects/kestrel-site.md, or the
file titled "# Kestrel Site"). A line's date is the (YYYY-MM-DD) that ends it, links after it aside; in a project file
also one it starts with ("- 2026-12-10: ...", "- Status (2026-12-10): ..."). Left out: lines with no date, dates that
aren't real, dates after today (a task's due date is no news), missing files, and files that are, or sit behind, a
link out of the Brief.
Standard library only; reads only, never the network.
"""
import datetime as dt
import os
import re
import sys

DATED = re.compile(r"\((\d{4}-\d{2}-\d{2})\)[\s.]*$")
LINKS = re.compile(r"(?:[\s.·,(]*(?:\[[^\]]*\]\([^)\s]*\)|https?://\S+))+[\s.)]*$")
STARTS = re.compile(r"^\s*[-*+]\s+(?:\*\*)?(?:[^\W\d]+\s+)?\(?(\d{4}-\d{2}-\d{2})\)?(?:\*\*)?\s*[:·,]")
NAMED = re.compile(r"(?<![\w./~-])(?:\./)?(projects/[\w-]+(?:/[\w-]+)*\.md)(?![\w-])")
BOLD = re.compile(r"^\s*[-*+]\s+\*\*(.+?)\*\*")
TITLE = re.compile(r"^#\s+(.+?)\s*$", re.M)


def read(brief, rel):
    """The file's text; "" when it's missing, unreadable or really somewhere outside the Brief."""
    root = os.path.realpath(brief)
    path = os.path.realpath(os.path.join(root, rel))
    if not path.startswith(root.rstrip(os.sep) + os.sep) or not os.path.isfile(path):
        return ""
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def date_of(line, starts=False):
    """The real date that ends the line, or None; with starts, also one it starts with. ISO dates compare as text."""
    m = DATED.search(line) or DATED.search(LINKS.sub("", line)) or (STARTS.match(line) if starts else None)
    try:
        return m and dt.date.fromisoformat(m.group(1)).isoformat()
    except ValueError:
        return None


def slug(name):
    return re.sub(r"[\W_]+", "-", name.lower()).strip("-")


def by_name(brief):
    """{name as a slug: file} for the Brief's project files: the file's own name first, then its title."""
    try:
        files = sorted(f for f in os.listdir(os.path.join(brief, "projects")) if f.endswith(".md"))
    except OSError:
        return {}
    out = {slug(f[:-3]): "projects/" + f for f in files}
    for f in files:
        title = TITLE.search(read(brief, "projects/" + f))
        if title:
            out.setdefault(slug(title.group(1)), "projects/" + f)
    return out


def lags(brief, today=None):
    """[(line number, project file, date of the line, newest date in the file)]"""
    today = (today or dt.date.today()).isoformat()
    names, newest, out, section = by_name(brief), {}, [], ""
    lines = read(brief, "CONTEXT.md").splitlines()
    everywhere = not any(line.lower().rstrip() == "## projects" for line in lines)
    for n, line in enumerate(lines, 1):
        if line.startswith("## "):
            section = line[3:].strip().lower()
        own = date_of(line)
        if not own or not (everywhere or section == "projects"):
            continue
        files = list(dict.fromkeys(NAMED.findall(line)))
        bold = BOLD.match(line)
        if not files and bold:
            files = [f for f in [names.get(slug(bold.group(1)))] if f]
        for rel in files:
            if rel not in newest:
                dates = [date_of(x, starts=True) for x in read(brief, rel).splitlines()]
                newest[rel] = max((d for d in dates if d and d <= today), default="")
            if newest[rel] > own:
                out.append((n, rel, own, newest[rel]))
    return out


def main(argv):
    if len(argv) != 2 or argv[1].startswith("-"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    brief = os.path.expanduser(argv[1])
    if not os.path.isdir(brief):
        print("PROBLEM: no such folder")
        return 2
    for lag in lags(brief):
        print("LAG %d %s %s %s" % lag)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
