#!/usr/bin/env python3
"""Helpers for the hq plugin. Standard library only; reads files, never the network.

  hq.py check-config <config/hq.md>
        prints OK or one PROBLEM line per problem
  hq.py window --config <config/hq.md> [--hour HH[:MM]]
        prints "run" inside the config's Hours, otherwise "skip"
  hq.py steps --config <config/hq.md> [--today YYYY-MM-DD] [--hour HH[:MM]] [--state <file>]
        prints the local steps due in this run, one title per line
  hq.py ran --state <file> --step <title> [--today YYYY-MM-DD]
        records that a once-a-day local step ran today
  hq.py heartbeats [--plugins <installed_plugins.json>]
        prints "<plugin> <heartbeat file>" for each installed plugin whose brief.json names one
  hq.py seen check|add --state <file> --id <id>
        check prints "new" or "seen"; add records the id (meetings read, prep sent, runs reported)
  hq.py alert check|sent --state <file> --key <key> [--now YYYY-MM-DDTHH:MM]
        check prints "send" or "wait" (one alert per key per 6 hours); sent records the time
  hq.py last-run --state <file> [--now YYYY-MM-DDTHH:MM]
        prints "first" or "hours <n>" since the last run
  hq.py done --state <file> [--now YYYY-MM-DDTHH:MM]
        records this run's time
  hq.py queue <queue.md>
        prints "<section> <items>" per queue section, and a PROBLEM line for anything out of shape

A --state that is a bare name (no "/" or "~") is a file in ~/.local/state/brief-hq/ (or $BRIEF_HQ_STATE).
"""
import datetime as dt
import json
import os
import re
import sys

CURRENT_FORMAT = 1
REQUIRED = ["Hours", "Repos", "Meetings", "Coaching", "Meeting prep", "Notify"]
ON_OFF = ["Meetings", "Coaching", "Meeting prep"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
QUEUE = ["Proposed", "Approved", "In progress", "Stuck", "Done"]
ALERT_HOURS = 6
SELF = "hq"


def _date(s):
    return dt.date.fromisoformat(s.strip())


def _hhmm(s):
    """Minutes after midnight from 'HH:MM' or 'HH'; None when it isn't a real time."""
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*", s or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    return h * 60 + mi if h < 24 and mi < 60 else None


def config_format(text):
    m = re.search(r"^Format:\s*(\d+)\s*$", text or "", re.M)
    return int(m.group(1)) if m else 0


def field(text, key):
    m = re.search(r"^- " + re.escape(key) + r":\s*(.*?)\s*$", text or "", re.M)
    return m.group(1) if m else None


def hours(text):
    """(start, end) in minutes from '- Hours: 08:00-23:00'; None when missing or unreadable.
    The end is the start of the last run's hour, so 08:00-23:00 runs at 08 and at 23."""
    m = re.fullmatch(r"(\S+)\s*-\s*(\S+)", field(text, "Hours") or "")
    if not m:
        return None
    start, end = _hhmm(m.group(1)), _hhmm(m.group(2))
    if start is None or end is None or end < start:
        return None
    return start, end


def in_window(text, minutes):
    h = hours(text)
    if h is None:
        return False
    start, end = h
    return start <= minutes < (end // 60 + 1) * 60


def _when(raw):
    """A local step's When, as (kind, days, after):
      'hourly' / 'every hour'               -> ('hourly', (), 0)
      'daily' / 'daily after 12:00'         -> ('daily', (), 720)
      'sunday', 'mon and thu after 09:00'   -> ('days', ('monday', 'thursday'), 540)
    None when any part is unreadable, so check() can name it instead of the step silently never running."""
    text = (raw or "").strip().lower()
    after = 0
    m = re.fullmatch(r"(.*?)\s+after\s+(\S+)", text)
    if m:
        text, after = m.group(1).strip(), _hhmm(m.group(2))
        if after is None:
            return None
    if text in ("hourly", "every hour"):
        return ("hourly", (), 0) if not m else None  # "hourly after" means nothing
    if text in ("daily", "every day"):
        return ("daily", (), after)
    parts = [p for p in re.split(r"[,\s]+", text) if p and p != "and"]
    days = []
    for p in parts:
        match = [d for d in DAYS if d.startswith(p) and len(p) >= 3]
        if len(match) != 1:
            return None
        if match[0] not in days:
            days.append(match[0])
    return ("days", tuple(days), after) if days else None


def local_steps(text):
    """[(title, when)] from '### <title>' headings under '## Local steps'. No When line means hourly."""
    m = re.search(r"^## Local steps\s*$(.*?)(?=^## |\Z)", text or "", re.M | re.S)
    if not m:
        return []
    out = []
    for block in re.split(r"^### ", m.group(1), flags=re.M)[1:]:
        title = block.splitlines()[0].strip()
        w = re.search(r"^- When:\s*(.+?)\s*$", block, re.M | re.I)
        out.append((title, _when(w.group(1)) if w else ("hourly", (), 0)))
    return out


def check(text):
    problems = []
    fmt = config_format(text)
    if fmt != CURRENT_FORMAT:
        problems.append("Format is %d, current is %d" % (fmt, CURRENT_FORMAT))
    if not re.search(r"^Updated: \d{4}-\d{2}-\d{2}\s*$", text or "", re.M):
        problems.append("no 'Updated: YYYY-MM-DD' line")
    for key in REQUIRED:
        if not field(text, key):
            problems.append("no '- %s:' line" % key)
    if field(text, "Hours") and hours(text) is None:
        problems.append("Hours must be HH:MM-HH:MM, the end not before the start")
    for key in ON_OFF:
        v = (field(text, key) or "").lower()
        if v and v not in ("on", "off"):
            problems.append("%s must be on or off" % key)
    notify = (field(text, "Notify") or "").lower()
    if notify and notify not in ("telegram", "chat"):
        problems.append("Notify must be telegram or chat")
    repos = field(text, "Repos") or ""
    if repos and repos.lower() != "none":
        for r in [p.strip() for p in repos.split(",") if p.strip()]:
            if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", r):
                problems.append("Repos: '%s' is not owner/repo" % r)
    if not re.search(r"^## Local steps\s*$", text or "", re.M):
        problems.append("no '## Local steps' heading (it may be empty)")
    titles = set()
    for title, when in local_steps(text):
        if not title:
            problems.append("a local step has no title")
        if title.lower() in titles:
            problems.append("local step '%s' appears twice" % title)
        titles.add(title.lower())
        if when is None:
            problems.append("local step '%s': When must be hourly, daily, or days of the week, "
                            "optionally 'after HH:MM'" % title)
    if re.search(r"(api[_-]?key|token|password|secret|chat[_ -]?id)\s*[:=]\s*\S{6,}", text or "", re.I) \
            or re.search(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b", text or ""):
        problems.append("looks like it holds a secret; a config may name a secret, never hold it")
    return problems


def _load_json(text):
    try:
        data = json.loads(text) if text and text.strip() else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def due_steps(text, today, minutes, state_text=""):
    """Titles of local steps due in this run. Hourly steps run every run. Daily and weekday steps run once, in
    the first run on or after their time, so a computer that was asleep catches up later the same day."""
    ran = _load_json(state_text)
    weekday = DAYS[today.weekday()]
    out, titles = [], set()
    for title, when in local_steps(text):
        if when is None or not title or title.lower() in titles:
            continue
        titles.add(title.lower())
        kind, days, after = when
        if kind == "hourly":
            out.append(title)
        elif (kind == "daily" or weekday in days) and minutes >= after and ran.get(title) != today.isoformat():
            out.append(title)
    return out


def installed_files(plugins_text, key, skip=()):
    """{plugin name: path of the file its brief.json names under key} for installed plugins.
    The same rules as Morning's section discovery: a manifest may only point inside its own plugin, symlinks
    resolved; the same name from two marketplaces, the first by key wins; a broken manifest skips that plugin."""
    found = {}
    data = _load_json(plugins_text)
    plugins = data.get("plugins", data)
    if not isinstance(plugins, dict):
        return found
    for pkey in sorted(plugins, key=str):
        installs = plugins[pkey]
        name = str(pkey).split("@")[0].lower()
        if name in found or name in skip:
            continue
        for inst in installs if isinstance(installs, list) else [installs]:
            root = inst.get("installPath") if isinstance(inst, dict) else None
            if not isinstance(root, str) or not root:
                continue
            try:
                with open(os.path.join(root, ".claude-plugin", "brief.json"), encoding="utf-8") as f:
                    manifest = json.load(f)
            except (OSError, ValueError):
                continue
            target = manifest.get(key) if isinstance(manifest, dict) else None
            if not isinstance(target, str) or not target or target == "none":
                continue
            real_root = os.path.realpath(root)
            path = os.path.realpath(os.path.join(root, target))
            if os.path.commonpath([path, real_root]) == real_root and path != real_root and os.path.isfile(path):
                found[name] = path
                break
    return found


def heartbeats(plugins_text):
    return installed_files(plugins_text, "heartbeat", skip=(SELF,))


def _ids(text):
    return {line.strip() for line in (text or "").splitlines() if line.strip()}


def alert_due(state_text, key, now):
    last = _load_json(state_text).get(key)
    try:
        when = dt.datetime.fromisoformat(last) if isinstance(last, str) else None
    except ValueError:
        when = None
    # Missing, broken or in the future (a wrong clock): send, rather than stay silent for good.
    return when is None or when > now or now - when >= dt.timedelta(hours=ALERT_HOURS)


def hours_since(state_text, now):
    try:
        last = dt.datetime.fromisoformat((state_text or "").strip())
    except ValueError:
        return None
    if last > now:
        return None
    return (now - last).total_seconds() / 3600


def queue(text):
    """({section: item count}, problems) for queue.md: '## <section>' headings, items as '- ' lines."""
    counts, problems, current = {}, [], None
    for line in (text or "").splitlines():
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            name = h.group(1)
            match = [s for s in QUEUE if s.lower() == name.lower()]
            if match:
                current = match[0]
                counts.setdefault(current, 0)
            else:
                current = None
                problems.append("unknown section '%s' (the loop has %s)" % (name, ", ".join(QUEUE)))
        elif re.match(r"^- \S", line) and current:
            counts[current] += 1
    for s in QUEUE:
        if s not in counts:
            problems.append("no '## %s' section" % s)
    return counts, problems


def state_path(name):
    """A bare state name lives in the state folder, so a run never writes state anywhere else by mistake."""
    if not name or "/" in name or name.startswith("~") or name in (".", ".."):
        return name
    base = os.environ.get("BRIEF_HQ_STATE") or os.path.join("~", ".local", "state", "brief-hq")
    return os.path.join(base, name)


def _opt(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default


def _read(path):
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return f.read()
    except (OSError, TypeError):
        return ""


def _write(path, text):
    path = os.path.expanduser(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    try:
        today = _date(_opt(argv, "--today")) if _opt(argv, "--today") else dt.date.today()
        now = dt.datetime.fromisoformat(_opt(argv, "--now")) if _opt(argv, "--now") else dt.datetime.now()
    except ValueError:
        print("PROBLEM: --today must be YYYY-MM-DD and --now YYYY-MM-DDTHH:MM")
        return 2
    now = now.replace(tzinfo=None)
    minutes = now.hour * 60 + now.minute
    if _opt(argv, "--hour") is not None:
        minutes = _hhmm(_opt(argv, "--hour"))
        if minutes is None:
            print("PROBLEM: --hour must be HH or HH:MM")
            return 2
    state = state_path(_opt(argv, "--state"))

    if cmd == "check-config" and len(argv) == 3:
        problems = check(_read(argv[2]))
        print("OK" if not problems else "\n".join("PROBLEM: " + p for p in problems))
        return 1 if problems else 0
    if cmd == "window" and _opt(argv, "--config"):
        print("run" if in_window(_read(_opt(argv, "--config")), minutes) else "skip")
        return 0
    if cmd == "steps" and _opt(argv, "--config"):
        for title in due_steps(_read(_opt(argv, "--config")), today, minutes, _read(state) if state else ""):
            print(title)
        return 0
    if cmd == "ran" and state and _opt(argv, "--step"):
        data = _load_json(_read(state))
        data[_opt(argv, "--step")] = today.isoformat()
        _write(state, json.dumps(data, indent=1, sort_keys=True) + "\n")
        return 0
    if cmd == "heartbeats":
        plugins = _opt(argv, "--plugins", "~/.claude/plugins/installed_plugins.json")
        for name, path in sorted(heartbeats(_read(plugins)).items()):
            print("%s %s" % (name, path))
        return 0
    if cmd == "seen" and len(argv) > 2 and argv[2] in ("check", "add") and state and _opt(argv, "--id"):
        ident = _opt(argv, "--id").strip()
        if not ident or "\n" in ident:
            print("PROBLEM: --id must be one non-empty line")
            return 2
        ids = _ids(_read(state))
        if argv[2] == "check":
            print("seen" if ident in ids else "new")
        elif ident not in ids:
            _write(state, "".join(i + "\n" for i in sorted(ids | {ident})))
        return 0
    if cmd == "alert" and len(argv) > 2 and argv[2] in ("check", "sent") and state and _opt(argv, "--key"):
        key = _opt(argv, "--key")
        if argv[2] == "check":
            print("send" if alert_due(_read(state), key, now) else "wait")
        else:
            data = _load_json(_read(state))
            data[key] = now.isoformat(timespec="minutes")
            _write(state, json.dumps(data, indent=1, sort_keys=True) + "\n")
        return 0
    if cmd == "last-run" and state:
        h = hours_since(_read(state), now)
        print("first" if h is None else "hours %.1f" % h)
        return 0
    if cmd == "done" and state:
        _write(state, now.isoformat(timespec="minutes") + "\n")
        return 0
    if cmd == "queue" and len(argv) == 3:
        counts, problems = queue(_read(argv[2]))
        for s in QUEUE:
            if s in counts:
                print("%s %d" % (s, counts[s]))
        for p in problems:
            print("PROBLEM: " + p)
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
