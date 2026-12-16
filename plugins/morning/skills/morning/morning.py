#!/usr/bin/env python3
"""Helpers for the morning plugin. Standard library only; reads files, never the network.

  morning.py since --state <file> [--today YYYY-MM-DD] [--force]
        prints "skip" when Morning already ran today, otherwise "since <date> days <n>";
        --force (the person asked for Morning again) never skips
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


def since(state_text, today, force=False):
    """(skip, since_date, days). Missing, broken or future state (a wrong clock): since yesterday, one day.
    Ran today: skip, unless forced (then it covers today again). Slept for a few days: everything since the
    last run, so nothing is lost."""
    try:
        last = _date(state_text) if state_text and state_text.strip() else None
    except ValueError:
        last = None
    if last is None or last > today:
        return False, today - dt.timedelta(days=1), 1
    if last == today:
        return (False, today, 0) if force else (True, last, 0)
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
    for title, when in local_sections(text):
        if when is None:
            problems.append("local section '%s': When must be daily or days of the week" % title)
    if not re.search(r"^## Local sections\s*$", text, re.M):
        problems.append("no '## Local sections' heading (it may be empty)")
    if re.search(r"(api[_-]?key|token|password|secret)\s*[:=]\s*\S{8,}", text, re.I):
        problems.append("looks like it holds a secret; a config may name a secret, never hold it")
    return problems


def order(text):
    raw = field(text, "Order") or ""
    return [p.strip() for p in raw.split(",") if p.strip()]


def _when(raw):
    """('daily',) or a tuple of weekday names from 'Sunday', 'sunday and wednesday', 'mon, thu'.
    None when any part isn't a day, so check() can name it instead of the section silently never running."""
    parts = [p for p in re.split(r"[,\s]+(?:and\s+)?|\s+and\s+", raw.strip().lower()) if p and p != "and"]
    if parts == ["daily"] or parts == ["every", "day"]:
        return ("daily",)
    days = []
    for p in parts:
        match = [d for d in DAYS if d.startswith(p) and len(p) >= 3]
        if len(match) != 1:
            return None
        days.append(match[0])
    return tuple(days) or None


def local_sections(text):
    """[(title, when)] from '### <title>' headings under '## Local sections'. A '- When: <days>' line under
    the heading limits it to those days; otherwise it runs every day. when is None for an unreadable When."""
    m = re.search(r"^## Local sections\s*$(.*?)(?=^## |\Z)", text or "", re.M | re.S)
    if not m:
        return []
    out = []
    for block in re.split(r"^### ", m.group(1), flags=re.M)[1:]:
        title = block.splitlines()[0].strip()
        w = re.search(r"^- When:\s*(.+?)\s*$", block, re.M | re.I)
        out.append((title, _when(w.group(1)) if w else ("daily",)))
    return out


def installed_sections(plugins_text):
    """{plugin name: path of its Morning section file} for installed plugins whose brief.json names one."""
    found = {}
    try:
        data = json.loads(plugins_text or "{}")
    except ValueError:
        return found
    plugins = data.get("plugins", data) if isinstance(data, dict) else {}
    if not isinstance(plugins, dict):
        return found
    for key in sorted(plugins, key=str):
        installs = plugins[key]
        name = str(key).split("@")[0].lower()
        if name in found:
            continue  # the same name from two marketplaces: the first, by key, wins
        for inst in installs if isinstance(installs, list) else [installs]:
            root = inst.get("installPath") if isinstance(inst, dict) else None
            if not isinstance(root, str) or not root:
                continue
            try:
                with open(os.path.join(root, ".claude-plugin", "brief.json"), encoding="utf-8") as f:
                    manifest = json.load(f)
            except (OSError, ValueError):
                continue
            section = manifest.get("morning") if isinstance(manifest, dict) else None
            if not isinstance(section, str) or not section or section == "none":
                continue
            # A manifest may only point inside its own plugin, symlinks resolved.
            real_root = os.path.realpath(root)
            path = os.path.realpath(os.path.join(root, section))
            if os.path.commonpath([path, real_root]) == real_root and os.path.isfile(path):
                found[name] = path
                break
    return found


def sections(config_text, plugins_text, today):
    """Today's sections in order: the config's Order first, then installed plugins it doesn't name (new ones
    last, by name), then local sections due today. A name in Order that is neither installed nor local is skipped."""
    weekday = DAYS[today.weekday()]
    plugin_paths = installed_sections(plugins_text)
    locals_ = [(t, w) for t, w in local_sections(config_text) if w and ("daily" in w or weekday in w)]
    local_titles = {t.lower(): t for t, _ in locals_}
    out, seen = [], set()
    for name in order(config_text):
        key = name.lower()
        if ("plugin", key) not in seen and key in plugin_paths:
            out.append(("plugin", key, plugin_paths[key]))
            seen.add(("plugin", key))
        elif ("local", key) not in seen and key in local_titles:
            out.append(("local", local_titles[key], ""))
            seen.add(("local", key))
    for name in sorted(plugin_paths):
        if ("plugin", name) not in seen and name != "morning":
            out.append(("plugin", name, plugin_paths[name]))
            seen.add(("plugin", name))
    for title, _ in locals_:
        if ("local", title.lower()) not in seen:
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
    try:
        today = _date(_opt(argv, "--today")) if _opt(argv, "--today") else dt.date.today()
    except ValueError:
        print("PROBLEM: --today must be YYYY-MM-DD")
        return 2
    if cmd == "since" and _opt(argv, "--state"):
        skip, start, days = since(_read(_opt(argv, "--state")), today, "--force" in argv)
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
