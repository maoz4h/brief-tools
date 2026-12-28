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
  hq.py heartbeats [--plugins <installed_plugins.json>] [--config <config/hq.md>]
        prints "<plugin> <heartbeat file>" for each installed plugin whose brief.json names one, less the
        plugins on the config's optional "Skip heartbeats" line
  hq.py seen check|add --state <file> --id <id>
        check prints "new" or "seen"; add records the id (meetings read, prep sent, runs reported)
  hq.py alert check|sent --state <file> --key <key> [--now YYYY-MM-DDTHH:MM]
        check prints "send" or "wait" (one alert per key per 6 hours); sent records the time
  hq.py last-run --state <file> [--config <config/hq.md>] [--now YYYY-MM-DDTHH:MM]
        prints "first" or "hours <n>" since the last run, plus " away" when that is more than the config's
        optional "Back online after" (default 120 minutes): the computer was off or asleep
  hq.py gap-check due --config <config/hq.md> --state <file> [--anyway] [--now YYYY-MM-DDTHH:MM]
        prints "since <time> now <time>" when the evening gap check is due: the first run at or after its time
        (the "Evening gap check" line; default 21:00, or the last run of the day's Hours when that comes first).
        An evening the computer was off: the next run, even the next morning. "since" is the last check, at most 7
        days back; no check yet: the start of today, written to the state file so a first evening off isn't lost.
        Not due, or off: prints nothing. --anyway: the person asked for it now
  hq.py gap-check done --state <file> --now <the "now" that due printed>
        records the check, so the next one starts from there
  hq.py done --state <file> [--now YYYY-MM-DDTHH:MM]
        records this run's time
  hq.py queue <queue.md>
        prints "<section> <items>" per queue section, and a PROBLEM line for anything out of shape
  hq.py stuck-due <queue.md> [--today YYYY-MM-DD]
        prints the Stuck items to mention today, one per line: every one, except an item that names a later
        "check YYYY-MM-DD" (or "check on YYYY-MM-DD"), which waits for its newest such date
  hq.py promise-add <promises.md> --file <json>
        adds one open promise from a file holding {"due": "YYYY-MM-DD[THH:MM]", "who", "about", "link"} (a file, so
        words from an email never pass through a shell command); prints "added", "known" when that thread has an open one with the same time or words. Optional: "sent" (the mail's
        YYYY-MM-DDTHH:MM: a date-only promise for that day, sent after 17:00, is due the next day) and "puts off": "yes"
        (the mail puts off an open promise; "about" copied exactly from its line), which prints "moved"
  hq.py promises-due <promises.md> [--now YYYY-MM-DDTHH:MM]
        prints the open promises whose time has come, one line each, and a PROBLEM line for one it can't read.
        A promise with only a date is due at the end of that day's work, 17:00
  hq.py promise-set <promises.md> --link <thread link> --status asked|sent|dropped [--due <its due>] [--file <json with its "about">] [--today YYYY-MM-DD]
        records what became of it, so nobody is asked twice about one promise
  hq.py outbox-list --brief <Brief> --outbox <folder>
        one line per cloud note in the outbox folder (done/, README and files with no "## For Brief" or
        "## For HQ" part left out): "for-hq <file>" (no hq: done line yet),
        "waiting <file>" (hq done, brief-learn not yet), "ready <file>" (both lines: check, then move)
  hq.py outbox-known <file> --brief <Brief> --outbox <folder>
        for a note on a claude/* branch: "new" (copy it to main), "known" (main already has it in the outbox
        folder or in done/: leave it) or "skip" (a README or an odd name)
  hq.py outbox-check <note> --brief <Brief> --outbox <folder> [--pr-body <file>]
        one line per "For Brief" item: ok, missing (no line of the file its line names, or of --pr-body, holds
        the item's own words: subject and body, not the project's name), unaccounted (no line names
        it), bad (a destination that isn't a Brief file), skipped, or pr (not checked without --pr-body).
        Exits 1 when any item is missing, unaccounted or bad
  hq.py outbox-done <note> --brief <Brief> --outbox <folder> [--pr-body <file>]
        moves the note to done/ only when it has both lines and outbox-check finds every item; otherwise
        prints why and moves nothing (exit 1). Exit 2: the note isn't directly in the outbox folder, or is a link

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
# Lines a config may leave out: a missing one means off.
OPTIONAL = ["Skip heartbeats", "Back online after", "Promised updates", "Meetings today", "Sessions to archive",
            "Notes inbox", "Changes log", "Open questions", "Chat notes", "Evening gap check", "Phone widget",
            "Phone widget updates"]
OPTIONAL_ON_OFF = ["Promised updates", "Meetings today", "Sessions to archive", "Chat notes"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
QUEUE = ["Proposed", "Approved", "In progress", "Stuck", "Done"]
ALERT_HOURS = 6
AWAY_MINUTES = 120
GAP_CHECK_AFTER = 21 * 60
GAP_CHECK_DAYS = 7
PLUGIN_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
CHECK_DATE = re.compile(r"\bcheck\s+(?:on\s+)?(\d{4}-\d{2}-\d{2})\b", re.I)
WIDGET_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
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
    m = re.search(r"^- " + re.escape(key) + r":[ \t]*(.*?)[ \t]*$", text or "", re.M)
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
    for key in ON_OFF + OPTIONAL_ON_OFF:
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
    skip = field(text, "Skip heartbeats")
    if skip and skip.strip().lower() != "none":
        for name in [p.strip() for p in skip.split(",") if p.strip()]:
            if not PLUGIN_NAME.fullmatch(name.lower()):
                problems.append("Skip heartbeats: '%s' is not a plugin name" % name)
    for key in ("Notes inbox", "Changes log"):
        v = field(text, key)
        if v and v.lower() not in ("off", "none") and not inner_path(v):
            problems.append("%s must be a path inside the repo, with no '..'" % key)
    if (field(text, "Changes log") or "off").lower() not in ("off", "none") and \
            not field(text, "Changes log").endswith(".md"):
        problems.append("Changes log must be an .md file in the Brief")
    oq = field(text, "Open questions")
    if oq and oq.lower() not in ("off", "on"):
        for name in [p.strip() for p in oq.split(",") if p.strip()]:
            if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", name):
                problems.append("Open questions must be on, off, or GitHub owners: '%s' is not one" % name)
    if gap_check_after(text) == "bad":
        problems.append("Evening gap check must be off, on, or on HH:MM")
    widget = field(text, "Phone widget")
    if widget and widget.lower() != "off" and not WIDGET_ID.fullmatch(widget.lower()):
        problems.append("Phone widget must be off, or the widget's id (/hq:setup makes the widget and writes it)")
    updates = field(text, "Phone widget updates")
    if updates and updates.lower() not in ("hourly", "by itself"):
        problems.append("Phone widget updates must be hourly or by itself")
    if (updates or "").lower() == "by itself" and (widget or "off").lower() == "off":
        problems.append("Phone widget updates: by itself needs a Phone widget first (/hq:setup makes it)")
    if field(text, "Back online after") is not None and away_minutes(text) is None:
        problems.append("Back online after must be <minutes> minutes, from 60 to 1440")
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


def inner_path(raw):
    """Is this a plain relative path that stays inside its repo?"""
    parts = raw.strip().rstrip("/").split("/")
    return bool(re.fullmatch(r"[\w. /-]+", raw.strip())) and all(p.strip() and not p.startswith(".") for p in parts)


# Promised updates: one line per promise in the Brief's promises.md,
# "- <due> · <who> · <what about> · <open | asked, sent or dropped, with the date> · <thread link>"
PROMISE = re.compile(r"^- (\S+) · ([^·\n]+) · ([^·\n]+) · (open|(?:asked|sent|dropped) \d{4}-\d{2}-\d{2}) · (https://\S+)\s*$")
PROMISES_HEAD = """# Promises

Updates I promised people by email, found by HQ. HQ asks about each one once, when it's due and not sent.

"""
WORKDAY_END = "17:00"


def _due(raw):
    """The moment a promise is due, or None: 2027-03-04T15:30, or a date alone (the end of that work day)."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?", raw or ""):
        return None
    try:
        return dt.datetime.fromisoformat(raw if "T" in raw else raw + "T" + WORKDAY_END)
    except ValueError:
        return None


def _one_field(raw, limit=120):
    """Text from an email as one safe piece of a line: no line breaks, no separator, no markup."""
    return re.sub(r"\s+", " ", re.sub(r"[·<>`\[\]|]|[\x00-\x1f\x7f-\x9f\u2028\u2029\u200e\u200f\u202a-\u202e\u2066-\u2069]",
                                     " ", raw or "")).strip()[:limit].strip()


def promise_add(text, due, who, about, link, sent=None, puts_off=False):
    """(new text, what happened). A thread can hold several; an open one with the same time or the same words is
    "known". With puts_off (the mail says so), the open one with exactly these words gets the new time: "moved"."""
    who, about = _one_field(who, 60), _one_field(about)
    if _due(due) is None:
        return text, "PROBLEM: due must be YYYY-MM-DD or YYYY-MM-DDTHH:MM"
    if not who or not about or not re.fullmatch(r"https://[\w./:#?=&%@+~-]+", link or ""):
        return text, "PROBLEM: a promise needs who, about and an https link"
    try:  # the mail's time, in the person's own time zone, to the minute
        when = dt.datetime.fromisoformat(sent) if sent and "T" in sent else None
    except ValueError:
        when = None
    if when and when.tzinfo:
        when = when.astimezone().replace(tzinfo=None)
    when = when and when.replace(second=0, microsecond=0)
    if "T" not in due and when and due == when.date().isoformat() and _due(due) <= when:
        due = (when.date() + dt.timedelta(days=1)).isoformat()  # "later today", written after the work day
    lines = (text or "").splitlines(True)
    for i, line in enumerate(lines):
        m = PROMISE.match(line)
        if m and m.group(5) == link and m.group(4) == "open" and m.group(3).lower() == about.lower() and puts_off:
            lines[i] = "- %s · %s · %s · open · %s\n" % (due, m.group(2), m.group(3), link)
            return "".join(lines), "moved"
    if puts_off and not any((m := PROMISE.match(line)) and m.group(5) == link and m.group(4).startswith("asked")
                            and m.group(3).lower() == about.lower() for line in lines):
        return text, "PROBLEM: no open promise in that thread with exactly these words to put off"
    # Put off after HQ already asked about it: the new time is a promise of its own, added below.
    for line in lines:
        m = PROMISE.match(line)
        if m and m.group(5) == link and m.group(4) == "open" and (m.group(1) == due or m.group(3).lower() == about.lower()):
            return text, "known"
    text = text or PROMISES_HEAD
    return text + ("" if text.endswith("\n") else "\n") + "- %s · %s · %s · open · %s\n" % (due, who, about, link), "added"


def promises_due(text, now):
    out = []
    for line in (text or "").splitlines():
        if not line.startswith("- "):
            continue
        m = PROMISE.match(line)
        due = _due(m.group(1)) if m else None
        if due is None:
            out.append("PROBLEM: can't read this promise: %s" % line[2:122])
        elif m.group(4) == "open" and due <= now:
            out.append(line[2:].strip())
    return out


def promise_set(text, link, status, today, due=None, about=None):
    """(new text, changed). Marks the thread's promise with that due time (and those words, when given). A drop
    goes to the promise HQ asked about first, else the newest open or asked one."""
    lines = (text or "").splitlines(True)
    found = []
    for i, line in enumerate(lines):
        m = PROMISE.match(line)
        if m and m.group(5) == link and m.group(4).split()[0] in ("open", "asked") and due in (None, m.group(1)) \
                and (about is None or _one_field(about).lower() == m.group(3).lower()):
            found.append((i, m))
    if status == "dropped":
        found = [f for f in found if f[1].group(4) != "open"] or found
    if not found:
        return text, False
    i, m = found[-1]
    lines[i] = "- %s · %s · %s · %s %s · %s\n" % (m.group(1), m.group(2), m.group(3), status, today.isoformat(), link)
    return "".join(lines), True


def skipped(text):
    """Plugin names on the optional '- Skip heartbeats:' line (a tool installed but not switched on yet)."""
    raw = (field(text, "Skip heartbeats") or "").strip()
    if not raw or raw.lower() == "none":
        return set()
    return {p.strip().lower() for p in raw.split(",") if PLUGIN_NAME.fullmatch(p.strip().lower())}


def away_minutes(text):
    """Minutes since the last run that mean the computer was off: '- Back online after: 70 minutes'.
    Default 120; None when the line is there but unreadable or outside 60-1440."""
    raw = field(text, "Back online after")
    if raw is None:
        return AWAY_MINUTES
    m = re.fullmatch(r"(\d+)\s*(?:minutes|min|m)?", raw.strip().lower())
    if not m or not 60 <= int(m.group(1)) <= 1440:
        return None
    return int(m.group(1))


def gap_check_after(text):
    """Minutes after midnight from '- Evening gap check: on 20:30' ('on' alone: 21:00); None when off or missing,
    "bad" when unreadable."""
    raw = (field(text, "Evening gap check") or "off").lower()
    if raw in ("off", "on"):
        return GAP_CHECK_AFTER if raw == "on" else None
    m = re.fullmatch(r"on\s+(?:after\s+)?(\d{1,2}:\d{2})", raw)
    after = _hhmm(m.group(1)) if m else None
    return "bad" if after is None else after


def gap_check_last(state_text, now):
    """The last check's time; None when missing, broken or in the future (a wrong clock must not silence it)."""
    try:
        last = dt.datetime.fromisoformat((state_text or "").strip()).replace(tzinfo=None)
    except ValueError:
        return None
    return last if last <= now else None


def gap_check_due(text, state_text, now, anyway=False):
    """The moment to check from, or None when the evening gap check isn't due in this run. A check the person asked
    for earlier in the day doesn't replace the evening's."""
    last = gap_check_last(state_text, now)
    if not anyway:
        after, h = gap_check_after(text), hours(text)
        if after in (None, "bad"):
            return None
        if h:
            after = min(after, h[1] // 60 * 60)  # the last run may start any minute of that hour
        at = now.replace(hour=after // 60, minute=after % 60, second=0, microsecond=0)
        if now < at:
            if last is None:
                return None
            at -= dt.timedelta(days=1)  # was yesterday evening's missed?
        if last and last >= at:
            return None
    if last is None:
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    return max(last, now - dt.timedelta(days=GAP_CHECK_DAYS))


def stuck_due(text, today):
    """Stuck items to mention today. An item naming 'check YYYY-MM-DD' (on its own line or an indented line under
    it) waits for the newest such date; an impossible date is ignored, so the item still shows."""
    items, current = [], None
    for line in (text or "").splitlines():
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            current = h.group(1).strip().lower()
            continue
        if current != "stuck":
            continue
        if re.match(r"^- \S", line):
            items.append([line[2:].strip(), line])
        elif items and re.match(r"^\s+\S", line):
            items[-1][1] += "\n" + line
    out = []
    for first, whole in items:
        dates = []
        for d in CHECK_DATE.findall(whole):
            try:
                dates.append(_date(d))
            except ValueError:
                pass
        if not dates or max(dates) <= today:
            out.append(first)
    return out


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


# The cloud outbox. The parsing below is a copy of the brief plugin's scripts/learn.py (each plugin installs on its
# own); tests/test_outbox.py checks the two agree on the same notes.
HANDLED = "brief-learn: handled"
HQ_DONE = "hq: done"
FOR_BRIEF = re.compile(r"^##\s+For Brief\s*$", re.I)
ITEM_FIELD = re.compile(r"^-?\s*(date|due|concerns|why|statement|type|subject|source)\s*:", re.I)
NEW_ITEM = re.compile(r"^[-*+]\s+type\s*:", re.I)
ID = re.compile(r"(?<!\S)[^\s#]+#\d+")
DEST_FILE = re.compile(r"^(?:CONTEXT\.md|me\.md|tools\.md|actions\.md|projects/[a-z0-9][a-z0-9-]*\.md)$")
STOP = {"the", "and", "for", "with", "from", "that", "this", "into", "about", "was", "are", "has", "have", "not",
        "his", "her", "she", "him", "its", "they", "but", "will", "can", "now", "said", "who", "what", "when", "you"}
WORD = re.compile(r"\w+(?:-\w+)*")


def _fields(block):
    """{key: value} of the item's 'key: value' parts: a line, or one ' · ' piece of its first line."""
    out = {}
    lines = block.strip().splitlines()
    parts = [p for p in (lines[0].split(" · ") if lines else [])] + lines[1:]
    for part in parts:
        m = ITEM_FIELD.match(re.sub(r"^\s*[-*+]\s+", "", part.strip()))
        if m:
            out.setdefault(m.group(1).lower(), part.split(":", 1)[1].strip())
    return out


def subject(block):
    """The item's subject: its 'subject:' field when it has one, else the part after " · " on its first line,
    else the first line, without markup or a date."""
    first = block.strip().splitlines()[0] if block.strip() else ""
    first = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", first)
    fields = _fields(block)
    if fields.get("subject"):
        first = fields["subject"]
    elif " · " in first:
        first = first.split(" · ", 1)[1]
    first = re.sub(r"[*_`#>]", "", first)
    first = re.sub(r"\(\d{4}-\d{2}-\d{2}\)\s*$", "", first)
    first = " ".join(first.strip().split())
    return first if len(first) <= 160 else first[:159] + "\u2026"


def _item_blocks(lines):
    """Blank-line separated blocks. A top-level '- ' line that isn't a field starts its own item, and so does
    every '- type:' line (the one-line form cloud chats write: '- type: fact · subject: ... · statement: ...')."""
    out, cur = [], []
    for line in lines:
        if not line.strip():
            if cur:
                out.append(cur)
            cur = []
            continue
        if cur and re.match(r"^[-*+]\s+\S", line) and (not ITEM_FIELD.match(line) or NEW_ITEM.match(line)):
            out.append(cur)
            cur = []
        cur.append(line)
    if cur:
        out.append(cur)
    return ["\n".join(b) for b in out]


def item_words(block, also=""):
    """The item's distinctive words: its subject and body, without field names, its type, dates and numbers,
    short and common words, or the words of `also` (the file's own name, like the project in projects/kestrel.md)."""
    lines = block.strip().splitlines()
    if not lines:
        return []
    first = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", lines[0])
    pieces = first.split(" · ")
    if len(pieces) > 1 and not ITEM_FIELD.match(pieces[0].strip()):
        pieces = pieces[1:]  # 'decision made · <subject>': the type before ' · ' isn't the item's own words
    text = []
    for part in pieces + lines[1:]:
        part = re.sub(r"^\s*[-*+]\s+", "", part.strip())
        m = ITEM_FIELD.match(part)
        if m:
            if m.group(1).lower() in ("date", "due", "type", "source"):
                continue
            part = part.split(":", 1)[1]
        text.append(part)
    skip = set(_tokens(also))
    skip |= {p for w in skip for p in w.split("-")}
    words = []
    for w in _tokens(" ".join(text)):
        if len(w) < 3 or w in STOP or w in skip or re.fullmatch(r"[\d_-]+", w) or w in words:
            continue
        words.append(w)
    return words


def evidence(text, words):
    """True when one line of text holds enough of the item's distinctive words: all of one or two, else a quarter
    of them, at least 2 and at most 5. No distinctive words: nothing to find, so False. A cheap check that this
    item was written there, not a judge of whether it was written well."""
    if not words:
        return False
    need = min(len(words), max(2, -(-len(words) // 4)), 5)
    for line in (text or "").splitlines():
        have = set(_tokens(line))
        have |= {p for w in have for p in w.split("-")}
        if sum(w in have for w in words) >= need:
            return True
    return False


def _mark_line(line):
    s = line.strip()
    return s.startswith(HANDLED) or s.startswith(HQ_DONE)


def trailing_marks(text):
    """The mark lines at the very end of a note; only these count (a look-alike line inside the note doesn't)."""
    out = []
    for line in reversed((text or "").splitlines()):
        if not line.strip():
            continue
        if not _mark_line(line):
            break
        out.append(line.strip())
    return list(reversed(out))


def outbox_items(text):
    """Items in the '## For Brief' part of a cloud note, as brief-learn numbers them (1, 2, ...)."""
    lines, inside = [], False
    for line in (text or "").splitlines():
        if re.match(r"^##\s", line):
            inside = bool(FOR_BRIEF.match(line))
            continue
        if inside and not _mark_line(line):
            lines.append(line)
    return [b for b in _item_blocks(lines) if b.strip()]


def _tokens(text):
    return WORD.findall((text or "").lower())


def is_note(name, text):
    """A cloud note: a .md file other than a README, with a '## For Brief' or '## For HQ' part."""
    if not name.endswith(".md") or name.lower().startswith("readme"):
        return False
    return any(re.match(r"^##\s+For (?:Brief|HQ)\s*$", l, re.I) for l in (text or "").splitlines())


def _line_dests(line, prefix):
    out = {}
    rest = line.strip()[len(prefix):]
    for part in rest.split(" · ")[1:]:
        m = re.match(r"^\s*(\d+):\s*(.*?)\s*$", part)
        if m:
            out[int(m.group(1))] = m.group(2)
    return out


def handled(text, prefix=HANDLED):
    """{item number: destination} from the last '<prefix> <date> · 1: <dest> · ...' line."""
    lines = [l for l in trailing_marks(text) if l.startswith(prefix)]
    return _line_dests(lines[-1], prefix) if lines else {}


def _has_line(text, prefix):
    return any(l.startswith(prefix) for l in trailing_marks(text))


def _inside(root, path):
    root, real = os.path.realpath(root), os.path.realpath(path)
    return real != root and os.path.commonpath([real, root]) == root


def _brief_file(brief, rel):
    path = os.path.join(brief, rel)
    if not DEST_FILE.match(rel) or os.path.islink(path) or not _inside(brief, path) or not os.path.isfile(path):
        return None
    return path


def outbox_check(brief, note, pr_body=None):
    """[(status, item number, destination, subject)] for each 'For Brief' item. Items the hq line names
    (written by the heartbeat itself) count over brief-learn's line."""
    text = _read(note)
    dests = handled(text)
    dests.update(handled(text, HQ_DONE))
    rows = []
    for n, block in enumerate(outbox_items(text), 1):
        subj = subject(block)
        dest = dests.get(n)
        if not dest:
            rows.append(("unaccounted", n, "", subj))
        elif dest == "PR":
            if pr_body is None:
                rows.append(("pr", n, dest, subj))
            else:
                rows.append(("ok" if evidence(ID.sub(" ", pr_body), item_words(block)) else "missing", n, dest, subj))
        elif dest.lower().startswith("skipped:"):
            reason = dest.split(":", 1)[1].strip()
            rows.append(("skipped" if reason else "bad", n, dest, subj))
        else:
            status = "ok"
            for rel in [p.strip() for p in dest.split(" + ")]:
                path = _brief_file(brief, rel)
                if path is None:
                    status = "bad"
                    break
                also = os.path.splitext(os.path.basename(rel))[0] if rel.startswith("projects/") else ""
                if not evidence(_read(path), item_words(block, also)):
                    status = "missing"
            rows.append((status, n, dest, subj))
    return rows


def outbox_note_problem(brief, folder, note):
    """Why a note path can't be checked or moved at all, or None. A note sits directly in the Brief's outbox."""
    if not folder or folder.startswith("/") or ".." in folder.split("/"):
        return "--outbox must be a folder inside the Brief"
    if not brief or not note or os.path.islink(note) or not os.path.isfile(note) or not _inside(brief, note):
        return "the note must be a file inside the Brief, not a link"
    if os.path.dirname(os.path.realpath(note)) != os.path.realpath(os.path.join(brief, folder)):
        return "the note must sit directly in the outbox folder (not in done/)"
    return None


def outbox_list(brief, folder):
    base = os.path.join(brief, folder)
    if not os.path.isdir(base) or not _inside(brief, base):
        return []
    out = []
    for name in sorted(os.listdir(base)):
        path = os.path.join(base, name)
        if name.startswith(".") or not name.endswith(".md") or os.path.islink(path) or not os.path.isfile(path):
            continue
        text = _read(path)
        if not is_note(name, text):
            continue
        if not _has_line(text, HQ_DONE):
            out.append(("for-hq", name))
        elif not _has_line(text, HANDLED):
            out.append(("waiting", name))
        else:
            out.append(("ready", name))
    return out


def outbox_known(brief, folder, name):
    """For a note found on a claude/* branch: "new" when main has it neither in the outbox folder nor in done/,
    "known" when it does (already copied, or already filed), "skip" for a README, a non-.md or an odd name."""
    base = os.path.basename((name or "").strip())
    if not base or base != base.strip() or base.startswith(".") or not base.endswith(".md") \
            or base.lower() == "readme.md" or ".." in (name or "").replace("\\", "/").split("/"):
        return "skip"
    for where in (os.path.join(brief, folder, base), os.path.join(brief, folder, "done", base)):
        if os.path.lexists(where):
            return "known"
    return "new"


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
        skip = skipped(_read(_opt(argv, "--config"))) if _opt(argv, "--config") else set()
        for name, path in sorted(heartbeats(_read(plugins)).items()):
            if name in skip:
                continue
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
        limit = away_minutes(_read(_opt(argv, "--config"))) if _opt(argv, "--config") else AWAY_MINUTES
        if h is None:
            print("first")
        else:
            print("hours %.1f%s" % (h, " away" if h * 60 > (limit or AWAY_MINUTES) else ""))
        return 0
    if cmd == "gap-check" and argv[2:3] == ["due"] and state and _opt(argv, "--config"):
        text, before = _read(_opt(argv, "--config")), _read(state)
        since = gap_check_due(text, before, now, "--anyway" in argv)
        if not since and gap_check_after(text) not in (None, "bad") and gap_check_last(before, now) is None:
            _write(state, now.strftime("%Y-%m-%dT00:00") + "\n")
        if since:
            print("since %s now %s" % (since.isoformat(timespec="minutes"), now.isoformat(timespec="minutes")))
        return 0
    if cmd == "gap-check" and argv[2:3] == ["done"] and state and _opt(argv, "--now"):
        _write(state, now.isoformat(timespec="minutes") + "\n")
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
    if cmd == "stuck-due" and len(argv) > 2:
        for item in stuck_due(_read(argv[2]), today):
            print(item)
        return 0
    if cmd in ("promise-add", "promises-due", "promise-set") and len(argv) > 2 and not argv[2].startswith("--"):
        path = os.path.expanduser(argv[2])
        if os.path.basename(path) != "promises.md" or os.path.islink(path):
            print("PROBLEM: the file must be promises.md in the Brief, and not a link")
            return 2
        text = _read(path)
        if cmd == "promises-due":
            for line in promises_due(text, now):
                print(line)
            return 0
        if cmd == "promise-add":
            given = _load_json(_read(_opt(argv, "--file")))
            off = given.get("puts off", "no")
            off = "yes" if off is True else "no" if off is False else off.strip().lower() if isinstance(off, str) else None
            if off not in ("yes", "no"):
                print('PROBLEM: "puts off" is "yes" or "no"')
                return 2
            given = {k: v for k, v in given.items() if isinstance(v, str)}
            new, said = promise_add(text, *(given.get(k) for k in ("due", "who", "about", "link", "sent")),
                                    puts_off=off == "yes")
        else:
            status = _opt(argv, "--status")
            if status not in ("asked", "sent", "dropped"):
                print("PROBLEM: --status is asked, sent or dropped")
                return 2
            about = _load_json(_read(_opt(argv, "--file"))).get("about") if _opt(argv, "--file") else None
            if _opt(argv, "--file") and not (isinstance(about, str) and about.strip()):
                print('PROBLEM: --file needs a JSON file like {"about": "..."}; nothing changed')
                return 2
            new, ok = promise_set(text, _opt(argv, "--link"), status, today, _opt(argv, "--due"), about)
            said = status if ok else "PROBLEM: no open promise with that link"
        if new != text:
            _write(path, new)
        print(said)
        return 2 if said.startswith("PROBLEM") else 0
    if cmd == "outbox-known" and len(argv) > 2 and _opt(argv, "--brief") and _opt(argv, "--outbox"):
        print(outbox_known(_opt(argv, "--brief"), _opt(argv, "--outbox"), argv[2]))
        return 0
    if cmd == "outbox-list" and _opt(argv, "--brief") and _opt(argv, "--outbox"):
        folder = _opt(argv, "--outbox")
        if folder.startswith("/") or ".." in folder.split("/"):
            print("PROBLEM: --outbox must be a folder inside the Brief")
            return 2
        for status, name in outbox_list(_opt(argv, "--brief"), folder):
            print("%s %s" % (status, name))
        return 0
    if cmd in ("outbox-check", "outbox-done") and len(argv) > 2 and _opt(argv, "--brief") and _opt(argv, "--outbox"):
        brief, note = _opt(argv, "--brief"), argv[2]
        why = outbox_note_problem(brief, _opt(argv, "--outbox"), note)
        if why:
            print("PROBLEM: " + why)
            return 2
        pr_body = _read(_opt(argv, "--pr-body")) if _opt(argv, "--pr-body") else None
        rows = outbox_check(brief, note, pr_body)
        for status, n, dest, subj in rows:
            print(" ".join(p for p in (status, str(n), dest) if p) + " · " + subj)
        blocking = [r for r in rows if r[0] in ("missing", "unaccounted", "bad")]
        if cmd == "outbox-check":
            return 1 if blocking else 0
        text = _read(note)
        if not _has_line(text, HANDLED):
            print("NOT MOVED: no 'brief-learn: handled' line yet")
            return 1
        if not _has_line(text, HQ_DONE):
            print("NOT MOVED: no 'hq: done' line yet")
            return 1
        if blocking:
            print("NOT MOVED: write each missing item first, and name any item you wrote on the hq: done line")
            return 1
        done_dir = os.path.join(os.path.dirname(note), "done")
        if os.path.islink(done_dir) or (os.path.lexists(done_dir) and not os.path.isdir(done_dir)):
            print("NOT MOVED: done/ is a link or not a folder")
            return 2
        target = os.path.join(done_dir, os.path.basename(note))
        if os.path.lexists(target):
            print("NOT MOVED: done/%s already exists" % os.path.basename(note))
            return 1
        if not os.path.isdir(done_dir):
            os.mkdir(done_dir)
        expected = os.path.realpath(os.path.join(brief, _opt(argv, "--outbox"), "done"))
        if os.path.islink(done_dir) or os.path.realpath(done_dir) != expected or not _inside(brief, done_dir):
            print("NOT MOVED: done/ is not inside the Brief's outbox")
            return 2
        os.rename(note, target)
        print("moved done/%s" % os.path.basename(note))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
