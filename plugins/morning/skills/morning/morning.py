#!/usr/bin/env python3
"""Helpers for the morning plugin. Standard library only; reads files, never the network.

  morning.py since --state <file> [--today YYYY-MM-DD]
        prints "skip" when Morning already ran today, otherwise "since <date> days <n>"
  morning.py done --state <file> [--today YYYY-MM-DD]
        records today as the last Morning
  morning.py check-config <config/morning.md>
        prints OK or one PROBLEM line per problem
  morning.py sections --config <config/morning.md> [--plugins <installed_plugins.json>] [--today YYYY-MM-DD]
        prints the sections for today, in order, one per line: "plugin <name> <section file>" or "local <title>"
"""
import datetime as dt
import json
import os
import re
import sys

CURRENT_FORMAT = 1
REQUIRED = ["Time", "Runs", "Weekly day", "Order", "Shipped from", "Phone push"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _date(s):
    return dt.date.fromisoformat(s.strip())


def since(state_text, today):
    """(skip, since_date, days). Missing or broken state: since yesterday, one day.
    Ran today: skip. Slept for a few days: everything since the last run, so nothing is lost."""
    try:
        last = _date(state_text) if state_text and state_text.strip() else None
    except ValueError:
        last = None
    if last is None:
        return False, today - dt.timedelta(days=1), 1
    if last >= today:
        return True, last, 0
    return False, last, (today - last).days


def config_format(text):
    m = re.search(r"^Format:\s*(\d+)\s*$", text or "", re.M)
    return int(m.group(1)) if m else 0


def field(text, key):
    m = re.search(r"^- " + re.escape(key) + r":\s*(.*?)\s*$", text or "", re.M)
    return m.group(1) if m else None


def check(text):
    problems = []
    fmt = config_format(text)
    if fmt != CURRENT_FORMAT:
        problems.append("Format is %d, current is %d" % (fmt, CURRENT_FORMAT))
    if not re.search(r"^Updated: \d{4}-\d{2}-\d{2}\s*$", text, re.M):
        problems.append("no 'Updated: YYYY-MM-DD' line")
    for key in REQUIRED:
        if not field(text, key):
            problems.append("no '- %s:' line" % key)
    runs = (field(text, "Runs") or "").lower()
    if runs and runs not in ("mac", "cloud"):
        problems.append("Runs must be mac or cloud")
    day = (field(text, "Weekly day") or "").lower()
    if day and day not in DAYS:
        problems.append("Weekly day must be a day of the week")
    if not re.search(r"^## Local sections\s*$", text, re.M):
        problems.append("no '## Local sections' heading (it may be empty)")
    if re.search(r"(api[_-]?key|token|password|secret)\s*[:=]\s*\S{8,}", text, re.I):
        problems.append("looks like it holds a secret; a config may name a secret, never hold it")
    return problems


def order(text):
    raw = field(text, "Order") or ""
    return [p.strip() for p in raw.split(",") if p.strip()]


def local_sections(text):
    """[(title, when)] from '### <title>' headings under '## Local sections'. A '- When: <day>' line under
    the heading limits it to that day; otherwise it runs every day."""
    m = re.search(r"^## Local sections\s*$(.*?)(?=^## |\Z)", text or "", re.M | re.S)
    if not m:
        return []
    out = []
    for block in re.split(r"^### ", m.group(1), flags=re.M)[1:]:
        title = block.splitlines()[0].strip()
        w = re.search(r"^- When:\s*(\S+)", block, re.M | re.I)
        out.append((title, w.group(1).lower() if w else "daily"))
    return out


def installed_sections(plugins_text):
    """{plugin name: path of its Morning section file} for installed plugins whose brief.json names one."""
    found = {}
    try:
        data = json.loads(plugins_text or "{}")
    except ValueError:
        return found
    plugins = data.get("plugins", data) if isinstance(data, dict) else {}
    for key, installs in plugins.items():
        name = str(key).split("@")[0]
        for inst in installs if isinstance(installs, list) else [installs]:
            root = (inst or {}).get("installPath") if isinstance(inst, dict) else None
            if not root:
                continue
            manifest = os.path.join(root, ".claude-plugin", "brief.json")
            try:
                section = json.load(open(manifest, encoding="utf-8")).get("morning")
            except (OSError, ValueError):
                continue
            if not section or section == "none":
                continue
            path = os.path.normpath(os.path.join(root, section))
            # A manifest may only point inside its own plugin.
            if os.path.commonpath([path, os.path.normpath(root)]) == os.path.normpath(root) and os.path.isfile(path):
                found[name] = path
                break
    return found


def sections(config_text, plugins_text, today):
    """Today's sections in order: the config's Order first, then installed plugins it doesn't name (new ones
    last, by name), then local sections due today. A name in Order that is neither installed nor local is skipped."""
    weekday = DAYS[today.weekday()]
    plugin_paths = installed_sections(plugins_text)
    locals_ = [(t, w) for t, w in local_sections(config_text) if w in ("daily", weekday)]
    local_titles = {t.lower(): t for t, _ in locals_}
    out, seen = [], set()
    for name in order(config_text):
        key = name.lower()
        if name in plugin_paths and name not in seen:
            out.append(("plugin", name, plugin_paths[name]))
            seen.add(name)
        elif key in local_titles and key not in seen:
            out.append(("local", local_titles[key], ""))
            seen.add(key)
    for name in sorted(plugin_paths):
        if name not in seen and name != "morning":
            out.append(("plugin", name, plugin_paths[name]))
            seen.add(name)
    for title, _ in locals_:
        if title.lower() not in seen:
            out.append(("local", title, ""))
    return out


def _opt(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default


def _read(path):
    try:
        return open(os.path.expanduser(path), encoding="utf-8").read()
    except (OSError, TypeError):
        return ""


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    today = _date(_opt(argv, "--today")) if _opt(argv, "--today") else dt.date.today()
    if cmd == "since" and _opt(argv, "--state"):
        skip, start, days = since(_read(_opt(argv, "--state")), today)
        print("skip" if skip else "since %s days %d" % (start.isoformat(), days))
        return 0
    if cmd == "done" and _opt(argv, "--state"):
        path = os.path.expanduser(_opt(argv, "--state"))
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        open(path, "w", encoding="utf-8").write(today.isoformat() + "\n")
        return 0
    if cmd == "check-config" and len(argv) == 3:
        problems = check(_read(argv[2]))
        print("OK" if not problems else "\n".join("PROBLEM: " + p for p in problems))
        return 1 if problems else 0
    if cmd == "sections" and _opt(argv, "--config"):
        plugins = _opt(argv, "--plugins", "~/.claude/plugins/installed_plugins.json")
        for kind, name, path in sections(_read(_opt(argv, "--config")), _read(plugins), today):
            print(("plugin %s %s" % (name, path)) if kind == "plugin" else ("local %s" % name))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
