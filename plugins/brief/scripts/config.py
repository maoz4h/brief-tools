#!/usr/bin/env python3
"""config/brief.md: read any format, upgrade it to the current one, and check it.

Usage:
  config.py upgrade <file|-> [--today YYYY-MM-DD]   prints the file at the current format
  config.py check <file>                              exits 1 and lists problems if it isn't a valid current config

A missing file, or one with no "Format:" line, is format 0 (Brief plugin 0.7 and earlier had no config).
Format 2 (plugin 0.9.0) adds brief-learn's settings: Inbox folder, Outbox folder, Learn, Learn runs, Learn log.
Fields are read only above the first "## " heading; every section from there on (the person's own rules or
notes) is kept word for word.
Standard library only. Writes nothing: setup decides where the result goes.
"""
import datetime
import re
import sys

CURRENT = 2
_SEG = r"(?!\.+(?:/|$))[A-Za-z0-9._-]+"  # one folder name, never "." or ".."
_TIME = r"(?:[01]\d|2[0-3]):[0-5]\d"
FIELDS = {  # name: (allowed pattern, default)
    "Channel": (r"main|stable", "stable"),
    "Runs by default": (r"mac|cloud|ask", "ask"),
    # owner/repo, or a bare repo name (the folder with that name next to the Brief).
    "Brief inbox": (r"none|(?:[A-Za-z0-9-]+/)?(?!\.+$)[A-Za-z0-9._-]+", "none"),
    "Inbox folder": (_SEG + r"(?:/" + _SEG + r")*", "inbox"),
    "Outbox folder": (r"none|" + _SEG + r"(?:/" + _SEG + r")*", "outbox"),
    "Learn": (r"off|" + _TIME + r"(?:,\s*" + _TIME + r")*", "off"),
    "Learn runs": (r"mac|cloud|ask", "ask"),
    "Learn log": (r"(?:" + _SEG + r"/)*" + _SEG + r"\.md", "log.md"),
}
FREE_TEXT = ("Brief inbox", "Inbox folder", "Outbox folder", "Learn log")  # kept as written, not lowercased
HEADER = """# brief config

Format: {fmt}
Updated: {today}

Settings for the Brief plugin. This file lives only in your own private Brief, at config/brief.md. /brief:setup writes it; run it again to change an answer. Never put a password, key or token here.
"""
SECRETISH = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9-]{20,}|xox[abp]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|[A-Za-z0-9+/=_-]{40,})")


def split_sections(text):
    """(the part above the first '## ' heading, everything from that heading on)."""
    m = re.search(r"^## ", text, re.M)
    return (text, "") if not m else (text[:m.start()], text[m.start():])


def parse(text):
    """Returns (format, {field: value}, [other '- ' lines above the first section, kept as the person's notes])."""
    fmt, values, extra = 0, {}, []
    top, _ = split_sections(text)
    for raw in top.splitlines():
        line = raw.strip()
        m = re.match(r"^Format:\s*(\d+)\s*$", line)
        if m:
            fmt = int(m.group(1))
            continue
        m = re.match(r"^-\s*([^:]+?):\s*(.*?)\s*$", line)
        if m and m.group(1) in FIELDS:
            values[m.group(1)] = m.group(2)
        elif line.startswith("- "):
            extra.append(line)
    return fmt, values, extra


def upgrade(text, today):
    fmt, values, extra = parse(text)
    _, sections = split_sections(text)
    if fmt > CURRENT:
        raise ValueError(f"format {fmt} is newer than this plugin knows ({CURRENT}): update the brief plugin")
    # 0 -> 1: no format line. Keep every known field that holds an allowed value; defaults for the rest.
    # Values are lowercased where the field is a fixed word, so "Channel: Main" survives.
    out = {}
    for name, (pattern, default) in FIELDS.items():
        v = values.get(name, "").strip()
        if name not in FREE_TEXT:
            v = v.lower()
        out[name] = v if re.fullmatch(pattern, v or "") else default
    # 1 -> 2: brief-learn's fields are new; the defaults above keep it off until setup turns it on.
    # Later formats add their steps here, each from the one before, so any old file reaches CURRENT.
    body = HEADER.format(fmt=CURRENT, today=today) + "\n" + "\n".join(f"- {k}: {v}" for k, v in out.items()) + "\n"
    if extra:
        body += "\n## My notes\n\n" + "\n".join(extra) + "\n"
    if sections.strip():
        body += "\n" + sections.rstrip("\n") + "\n"
    return body


def check(text):
    problems = []
    fmt, values, _ = parse(text)
    if fmt != CURRENT:
        problems.append(f"Format is {fmt}, current is {CURRENT}")
    if not re.search(r"^Updated:\s*\d{4}-\d{2}-\d{2}\s*$", text, re.M):
        problems.append("no Updated: YYYY-MM-DD line")
    for name, (pattern, _) in FIELDS.items():
        if name not in values:
            problems.append(f"missing '- {name}:'")
        elif not re.fullmatch(pattern, values[name]):
            problems.append(f"'{name}: {values[name]}' is not allowed")
    if SECRETISH.search(text):
        problems.append("something that looks like a key or token: remove it (secrets never go in config)")
    return problems


def main(argv):
    if len(argv) < 3 or argv[1] not in ("upgrade", "check"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    path = argv[2]
    try:
        text = sys.stdin.read() if path == "-" else open(path, encoding="utf-8").read()
    except FileNotFoundError:
        text = ""
    if argv[1] == "upgrade":
        today = argv[argv.index("--today") + 1] if "--today" in argv else datetime.date.today().isoformat()
        try:
            sys.stdout.write(upgrade(text, today))
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
        return 0
    problems = check(text)
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
