#!/usr/bin/env python3
"""Helpers for the morning plugin. Standard library only; reads files, never the network.

  morning.py since [--state <file>] [--config <config/morning.md>] [--now <ISO time>] [--force]
        prints "skip" when Morning already ran today, otherwise "since <date> days <n> from <ISO time>":
        <date> is the day of the last Morning, <ISO time> the moment it ran (count what shipped from then);
        --force (the person asked for Morning again) never skips
  morning.py done [--state <file>] [--config ...] [--plugins <installed_plugins.json>] [--now <ISO time>]
        records now as the last Morning, and every installed plugin's newest CHANGELOG date (and how many
        entries it has) as shown
  morning.py updates [--state <file>] [--config ...] [--plugins <installed_plugins.json>]
        prints "update <plugin> <date> <line>" for each CHANGELOG entry not shown in an earlier Morning
  morning.py check-config <config/morning.md>
        prints OK or one PROBLEM line per problem
  morning.py sections --config <config/morning.md> [--plugins ...] [--today YYYY-MM-DD] [--pr-opened YYYY-MM-DD]
        prints today's sections in order, one per line:
          "first pr <owner/repo> <branch> days <n>"  the waiting PR is late: show it before everything
          "first local <title>"                       a local section marked to go first
          "plugin <name> <section file>"
          "filter <plugin> <title>"                   a local section that filters the plugin line above it
          "local <title>"
  morning.py due [--today YYYY-MM-DD] [--since YYYY-MM-DD] [--config ...] [<file> ...]
        prints "<date> <file>:<line> <text>" for dated reminders due by today and, with --since, dated after
        that day (the last Morning showed the rest), oldest first; and
        "unclear <file>:<line> <text>" for a reminder whose date isn't a real date. Without files: the
        config's Reminders from files (default queue.md, CONTEXT.md) in the config's Brief.
  morning.py proposed <queue.md> [--config ...]
        prints the items under the queue's "## Proposed" heading, one per line
  morning.py log <file> [--marker <text>] [--from YYYY-MM-DD] [--word <word>] [--count]
        the "- " lines after the last line holding the marker (default "Morning posted"); with no marker
        line, the dated lines from --from on. --word keeps lines holding that word; --count prints how many.

--config also applies the config's "Leave out" words to due and proposed.
"""
import datetime as dt
import json
import os
import re
import sys

CURRENT_FORMAT = 1
REQUIRED = ["Time", "Runs", "Weekly day", "Order", "Shipped from", "Phone push"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DEFAULT_STATE = "~/.local/state/brief-morning-date"
DEFAULT_LOG = "log.md"
DEFAULT_REMINDERS = ["queue.md", "CONTEXT.md"]
DEFAULT_PR_DAYS = 3
FOLLOW_UPS = ("all", "marked")  # inbox-zero's section: every follow-up, or only those marked nudge or answered


def _date(s):
    return dt.date.fromisoformat(s.strip()[:10])


def _local(now=None):
    return (now or dt.datetime.now()).astimezone()


def _midnight(day, like):
    return dt.datetime.combine(day, dt.time(0, 0)).replace(tzinfo=like.tzinfo)


def read_state(text):
    """(last date or None, last moment or None, {plugin: (last shown CHANGELOG date, entries on that date or None)}).
    Line 1 is the date (the first Morning versions wrote only that, and other tools may read it), an
    "at <ISO time>" line the moment it ran, and "shown <plugin> <date> [<n>]" lines the updates already shown:
    n is how many entries that date had then, so a second release on the same day still shows once. A line
    without n (written by 1.1.0 and 1.1.1) counts every entry on that date as shown."""
    lines = (text or "").splitlines()
    last, moment, shown = None, None, {}
    if lines and lines[0].strip():
        try:
            last = _date(lines[0])
        except ValueError:
            last = None
    for line in lines[1:]:
        parts = line.split()
        if len(parts) == 2 and parts[0] == "at":
            try:
                moment = dt.datetime.fromisoformat(parts[1])
            except ValueError:
                moment = None
        elif len(parts) in (3, 4) and parts[0] == "shown" and re.fullmatch(r"[\w.-]+", parts[1]):
            try:
                n = int(parts[3]) if len(parts) == 4 else None
                shown[parts[1]] = (_date(parts[2]), n)
            except ValueError:
                pass
    if moment is not None and (moment.tzinfo is None or last is None or moment.date() != last):
        moment = None  # a moment that doesn't match the date line isn't trusted: fall back to the date
    return last, moment, shown


def since(state_text, now=None, force=False):
    """(skip, since_date, days, from_moment). Missing, broken or future state (a wrong clock): since yesterday
    at midnight, one day. Ran today: skip, unless forced (then it covers today from midnight). Slept for a few
    days: everything since the last run's moment (its midnight for an old date-only file), so nothing is lost."""
    now = _local(now)
    today = now.date()
    last, moment, _ = read_state(state_text)
    if last is None or last > today:
        yesterday = today - dt.timedelta(days=1)
        return False, yesterday, 1, _midnight(yesterday, now)
    if last == today:
        if force:
            return False, today, 0, _midnight(today, now)
        return True, last, 0, moment or _midnight(last, now)
    return False, last, (today - last).days, moment or _midnight(last, now)


def looks_like_state(path):
    """True when path is missing, empty, or starts with a date: done never overwrites any other file, whatever
    the config's State line names."""
    if os.path.isdir(path):
        return False
    if not os.path.exists(path):
        return True
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(64)
    except (OSError, UnicodeDecodeError):
        return False
    return not head.strip() or re.match(r"\d{4}-\d{2}-\d{2}\s*(\n|$)", head) is not None


def write_state(now, shown):
    now = _local(now)
    out = [now.date().isoformat(), "at " + now.isoformat(timespec="seconds")]
    for k in sorted(shown):
        d, n = shown[k]
        out.append("shown %s %s" % (k, d.isoformat()) + ("" if n is None else " %d" % n))
    return "\n".join(out) + "\n"


def config_format(text):
    m = re.search(r"^Format:\s*(\d+)\s*$", text or "", re.M)
    return int(m.group(1)) if m else 0


def _top(text):
    """The settings part of the config: everything above '## Local sections', so a local section's own
    '- Read:' or '- State:' line never counts as a setting."""
    return re.split(r"^## Local sections\s*$", text or "", maxsplit=1, flags=re.M)[0]


def field(text, key):
    m = re.search(r"^- " + re.escape(key) + r":\s*(.*?)\s*$", _top(text), re.M)
    return m.group(1) if m else None


def leave_out(text):
    """Lowercased words or phrases from '- Leave out:'; every section drops an item that names one."""
    return [w.strip().lower() for w in (field(text, "Leave out") or "").split(",") if w.strip()]


def left_out(line, words):
    low = line.lower()
    return any(w in low for w in words)


def _brief_path(raw):
    """A file inside the Brief: relative, with no '..' part."""
    p = raw.strip()
    return bool(p) and not p.startswith(("/", "~", "\\")) and ".." not in re.split(r"[/\\]", p)


def waiting_pr(text):
    """(owner/repo, branch) from '- Waiting PR: owner/repo branch', or None."""
    m = re.fullmatch(r"([\w.-]+/[\w.-]+)\s+(\S+)", field(text, "Waiting PR") or "")
    return (m.group(1), m.group(2)) if m else None


def pr_days(text):
    m = re.fullmatch(r"(\d+)(?:\s+days?)?", (field(text, "Waiting PR first after") or "").strip().lower())
    return int(m.group(1)) if m else DEFAULT_PR_DAYS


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
    # Optional settings, added in format 1 without a format change: checked only when present.
    for key in ("Log", "Push log"):
        v = field(text, key)
        if v is not None and not _brief_path(v):
            problems.append("%s must be a file inside your Brief, like log.md" % key)
    v = field(text, "Reminders from")
    if v is not None and not all(_brief_path(p.strip()) for p in v.split(",") if p.strip()):
        problems.append("Reminders from must list files inside your Brief, comma separated")
    v = field(text, "Inbox follow-ups")
    if v is not None and v.strip().lower() not in FOLLOW_UPS:
        problems.append("Inbox follow-ups must be all or marked")
    v = field(text, "State")
    if v is not None and not v.startswith(("~/", "/")):
        problems.append("State must be a full path, like " + DEFAULT_STATE)
    if field(text, "Waiting PR") is not None and not waiting_pr(text):
        problems.append("Waiting PR must be '<owner/repo> <branch>'")
    v = field(text, "Waiting PR first after")
    if v is not None and not re.fullmatch(r"\d+(?:\s+days?)?", v.strip().lower()):
        problems.append("Waiting PR first after must be a number of days, like '3 days'")
    for b in local_blocks(text):
        if b["when"] is None:
            problems.append("local section '%s': When must be daily or days of the week" % b["title"])
        if b["first"] is None:
            problems.append("local section '%s': First must be yes, no or late PR" % b["title"])
        if b["first"] == "late PR" and not waiting_pr(text):
            problems.append("local section '%s': First: late PR needs a '- Waiting PR:' line" % b["title"])
        if b["first"] in ("yes", "late PR") and b["filters"]:
            problems.append("local section '%s': a section that filters another can't also go first" % b["title"])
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


def _first(raw):
    v = re.sub(r"\s+", " ", (raw or "no").strip().lower())
    return {"yes": "yes", "no": "no", "late pr": "late PR"}.get(v)


def local_blocks(text):
    """[{title, when, first, filters}] from '### <title>' headings under '## Local sections'.
    '- When: <days>' limits a section to those days (default every day; None when unreadable).
    '- First: yes' puts it before everything; '- First: late PR' only when the Waiting PR is late (None: unreadable).
    '- Filters: <plugin>' makes it a filter on that plugin's section: it runs right after it and may drop or
    mark that section's items."""
    m = re.search(r"^## Local sections\s*$(.*?)(?=^## |\Z)", text or "", re.M | re.S)
    if not m:
        return []
    out = []
    for block in re.split(r"^### ", m.group(1), flags=re.M)[1:]:
        title = block.splitlines()[0].strip()

        def get(key, block=block):
            g = re.search(r"^- " + key + r":\s*(.+?)\s*$", block, re.M | re.I)
            return g.group(1) if g else None
        w, flt = get("When"), get("Filters")
        out.append({"title": title, "when": _when(w) if w else ("daily",), "first": _first(get("First")),
                    "filters": flt.strip().lower() if flt else None})
    return out


def local_sections(text):
    """[(title, when)], as the first version returned them."""
    return [(b["title"], b["when"]) for b in local_blocks(text)]


def _plugin_roots(plugins_text):
    """[(name, install root)] of installed plugins, sorted by key so the first key wins on a name collision."""
    try:
        data = json.loads(plugins_text or "{}")
    except ValueError:
        return []
    plugins = data.get("plugins", data) if isinstance(data, dict) else {}
    if not isinstance(plugins, dict):
        return []
    out = []
    for key in sorted(plugins, key=str):
        installs = plugins[key]
        name = str(key).split("@")[0].lower()
        for inst in installs if isinstance(installs, list) else [installs]:
            root = inst.get("installPath") if isinstance(inst, dict) else None
            if isinstance(root, str) and root:
                out.append((name, root))
    return out


def _inside(root, rel):
    """The real path of rel inside root, or None when it resolves outside (symlinks too) or isn't a file."""
    real_root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root, rel))
    if os.path.commonpath([path, real_root]) == real_root and os.path.isfile(path):
        return path
    return None


def installed_sections(plugins_text):
    """{plugin name: path of its Morning section file} for installed plugins whose brief.json names one."""
    found = {}
    for name, root in _plugin_roots(plugins_text):
        if name in found:
            continue  # the same name from two marketplaces: the first, by key, wins
        try:
            with open(os.path.join(root, ".claude-plugin", "brief.json"), encoding="utf-8") as f:
                manifest = json.load(f)
        except (OSError, ValueError):
            continue
        section = manifest.get("morning") if isinstance(manifest, dict) else None
        if not isinstance(section, str) or not section or section == "none":
            continue
        path = _inside(root, section)  # a manifest may only point inside its own plugin, symlinks resolved
        if path:
            found[name] = path
    return found


def changelog(root):
    """[(date, first line)] newest first from the plugin's CHANGELOG.md (its root, else skills/*/)."""
    candidates = ["CHANGELOG.md"]
    try:
        candidates += sorted(os.path.join("skills", d, "CHANGELOG.md") for d in os.listdir(os.path.join(root, "skills")))
    except OSError:
        pass
    for rel in candidates:
        path = _inside(root, rel)
        if not path:
            continue
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        out = []
        for m in re.finditer(r"^## (\d{4}-\d{2}-\d{2})[^\n]*\n+([^\n#][^\n]*)", text, re.M):
            try:
                out.append((_date(m.group(1)), m.group(2).strip()))
            except ValueError:
                continue
        if out:
            return sorted(out, key=lambda e: e[0], reverse=True)
    return []


def _changelogs(plugins_text):
    """{plugin: changelog entries}, the first install of a name with a CHANGELOG winning."""
    out = {}
    for name, root in _plugin_roots(plugins_text):
        if name not in out:
            entries = changelog(root)
            if entries:
                out[name] = entries
    return out


def updates(state_text, plugins_text):
    """[(plugin, date, line)] not shown yet: entries newer than the last one shown for that plugin; for a plugin
    never shown before, only its newest entry. Several entries on one date show only the first; a date already
    shown shows again when it has more entries than it had then (a second release that day)."""
    _, _, shown = read_state(state_text)
    out = []
    for name, entries in sorted(_changelogs(plugins_text).items()):
        if name in shown:
            last, n = shown[name]
            same_day = [e for e in entries if e[0] == last]
            new = [e for e in entries if e[0] > last or (e[0] == last and n is not None and len(same_day) > n)]
        else:
            new = entries[:1]
        firsts = {}
        for d, line in new:
            firsts.setdefault(d, line)
        out += [(name, d, firsts[d]) for d in sorted(firsts)]
    return out


def newest_shown(state_text, plugins_text):
    _, _, shown = read_state(state_text)
    for name, entries in _changelogs(plugins_text).items():
        newest = entries[0][0]
        if name not in shown or newest >= shown[name][0]:
            shown[name] = (newest, sum(1 for e in entries if e[0] == newest))
    return shown


def sections(config_text, plugins_text, today, pr_opened=None):
    """Today's sections in order, as (kind, name, info):
    ("first-pr", "<repo> <branch>", days) when the Waiting PR is late; ("first-local", title, "") for local
    sections marked First (late PR ones only when it is late); then the config's Order, then installed plugins
    it doesn't name (new ones last, by name), then local sections due today. ("filter", title, plugin) follows
    its plugin's line; a filter whose plugin isn't shown today stands alone as a local. A name in Order that is
    neither installed nor local is skipped."""
    weekday = DAYS[today.weekday()]
    plugin_paths = installed_sections(plugins_text)
    due_today = [b for b in local_blocks(config_text) if b["when"] and ("daily" in b["when"] or weekday in b["when"])]
    pr = waiting_pr(config_text)
    late = None
    if pr and pr_opened is not None and (today - pr_opened).days >= pr_days(config_text):
        late = (today - pr_opened).days
    ranked = {name.lower(): i for i, name in enumerate(order(config_text))}
    out = []
    if late is not None:
        out.append(("first-pr", "%s %s" % pr, late))
    firsts = [b for b in due_today if b["first"] == "yes" or (b["first"] == "late PR" and late is not None)]
    for b in sorted(firsts, key=lambda b: ranked.get(b["title"].lower(), len(ranked))):
        out.append(("first-local", b["title"], ""))
    first_titles = {b["title"].lower() for b in firsts}
    rest = [b for b in due_today if b["title"].lower() not in first_titles]
    filters = {}
    for b in rest:
        if b["filters"] and b["filters"] in plugin_paths:
            filters.setdefault(b["filters"], []).append(b["title"])
    filter_titles = {t.lower() for ts in filters.values() for t in ts}
    local_titles = {b["title"].lower(): b["title"] for b in rest if b["title"].lower() not in filter_titles}
    seen = set()

    def add_plugin(key):
        out.append(("plugin", key, plugin_paths[key]))
        seen.add(("plugin", key))
        for t in filters.get(key, []):
            out.append(("filter", t, key))

    for name in order(config_text):
        key = name.lower()
        if ("plugin", key) not in seen and key in plugin_paths:
            add_plugin(key)
        elif ("local", key) not in seen and key in local_titles:
            out.append(("local", local_titles[key], ""))
            seen.add(("local", key))
    for name in sorted(plugin_paths):
        if ("plugin", name) not in seen and name != "morning":
            add_plugin(name)
    for b in rest:
        key = b["title"].lower()
        if key in local_titles and ("local", key) not in seen:
            out.append(("local", b["title"], ""))
            seen.add(("local", key))
    return out


# --- Dated reminders ---------------------------------------------------------------------------------------

_DATE = re.compile(r"(?<![\d-])(\d{4}-\d{1,2}-\d{1,2})(?!\d)")
_FILLER = r"(?:\s+(?:on|the|at|about|around|again|mon|tue|wed|thu|fri|sat|sun)[a-z]*)*"
_CUE = re.compile(r"\b(?:remind(?:er|ers|s)?|check(?:\s+again)?|due|by|until|follow[- ]?ups?|deadline|"
                  r"renew(?:s|al)?|expires?|ends?|ask)" + _FILLER + r"[\s:,]+$", re.I)
_THAT_DAY = re.compile(r"[^.!?]{0,100}?\b(?:in|on)\s+that\s+(?:morning|day)\b", re.I)
_SKIP_HEADING = re.compile(r"^#{1,6}\s*(done|closed)\b", re.I)


def _reminder_dates(line):
    """The dates in a line that are reminders, not history: a list line that starts with a date
    ('- 2026-12-27: ...'), a date that starts a sentence before a colon ('. 2026-12-30: ...', but not a
    quote's '(Dana 2026-12-01: ...'), a date followed by 'Morning'
    ('in the 2027-01-03 Morning'), a date the same sentence then calls "that Morning" or "that day"
    ('review is 2026-12-20 (...): in that Morning, remind ...'), or a date right after a cue word ('check 2026-12-23', 'by 2027-01-04',
    'renews on 2026-12-30', 'reminder Sunday 2026-12-27'). The '(YYYY-MM-DD)' every Brief line ends with,
    and dates in plain past facts ('rotated 2026-12-01'), are not reminders."""
    found = []
    for m in _DATE.finditer(line):
        before, after = line[:m.start()], line[m.end():]
        starts = re.fullmatch(r"\s*[-*]\s*(?:\*\*)?", before) is not None
        clause = starts or re.search(r"[.;!?]\s+$", before) is not None
        if starts or (clause and re.match(r"\s*:", after)) or re.match(r"\s+morning\b", after, re.I) or _THAT_DAY.match(after) \
                or _CUE.search(before[-60:]):
            found.append(m.group(1))
    return found


def _real(raw):
    try:
        y, mo, d = (int(x) for x in raw.split("-"))
        return dt.date(y, mo, d)
    except ValueError:
        return None


def due(files, today, since_day=None, words=()):
    """([(date, file, line number, text)], [(file, line number, text)]): reminders due by today (only those dated
    after since_day, when given: the Morning on since_day showed the rest), oldest first; and reminders whose date isn't a real date. Lines under a Done or Closed
    heading, ticked '[x]' lines and struck '~~' lines are finished, so they never show."""
    hits, unclear = [], []
    for label, text in files:
        skip_level = 0  # the level of the Done or Closed heading we're under; 0 = not skipping
        for n, raw in enumerate((text or "").splitlines(), 1):
            line = raw.strip()
            if line.startswith("#"):
                level = len(line) - len(line.lstrip("#"))
                if skip_level and level > skip_level:
                    continue  # a subheading under Done stays done
                skip_level = level if _SKIP_HEADING.match(line) else 0
                continue
            skipping = bool(skip_level)
            if skipping or not line or re.match(r"[-*]\s*\[[xX]\]", line) or "~~" in line:
                continue
            if words and left_out(line, words):
                continue
            real = [_real(d) for d in _reminder_dates(line)]
            if any(r is None for r in real):
                unclear.append((label, n, line))
            good = [r for r in real if r and r <= today and (since_day is None or r > since_day)]
            if good:
                hits.append((max(good), label, n, line))
    return sorted(hits, key=lambda h: (h[0], h[1], h[2])), unclear


def proposed(text, words=()):
    """The '- ' items under the queue's '## Proposed' heading ('## Proposed (waiting for ...)' too)."""
    out, inside = [], False
    for raw in (text or "").splitlines():
        if raw.startswith("## "):
            inside = re.match(r"## +proposed\b", raw, re.I) is not None
            continue
        if inside and raw.startswith("- ") and not (words and left_out(raw, words)):
            out.append(raw[2:].strip())
    return out


def log_lines(text, marker="Morning posted", from_day=None, word=None):
    """The '- ' lines after the last line holding the marker; with no marker line, the '- YYYY-MM-DD' lines
    dated from from_day on (every dated line when from_day is None). word keeps only lines holding it as a word
    of its own ('auto', not 'auto-merge')."""
    lines = (text or "").splitlines()
    idx = [i for i, line in enumerate(lines) if marker and marker.lower() in line.lower()]
    if idx:
        picked = [line for line in lines[idx[-1] + 1:] if line.startswith("- ")]
    else:
        picked = []
        for line in lines:
            m = re.match(r"- (\d{4}-\d{2}-\d{2})", line)
            if not m:
                continue
            try:
                d = _date(m.group(1))
            except ValueError:
                continue
            if from_day is None or d >= from_day:
                picked.append(line)
    if word:
        rx = re.compile(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", re.I)
        picked = [line for line in picked if rx.search(line)]
    return picked


# --- Command line ------------------------------------------------------------------------------------------

VALUED = {"--today", "--since", "--config", "--state", "--plugins", "--pr-opened", "--marker", "--word",
          "--from", "--now"}


def _parse(argv):
    opts, pos, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a in VALUED:
            if i + 1 >= len(argv):
                raise ValueError("%s needs a value" % a)
            opts[a] = argv[i + 1]
            i += 2
        elif a.startswith("--"):
            opts[a] = True
            i += 1
        else:
            pos.append(a)
            i += 1
    return opts, pos


def _read(path):
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return f.read()
    except (OSError, TypeError, UnicodeDecodeError):
        return ""


def _state_path(opts):
    if opts.get("--state"):
        return opts["--state"]
    if opts.get("--config"):
        v = field(_read(opts["--config"]), "State")
        if v and v.startswith(("~/", "/")):
            return v
    return DEFAULT_STATE


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    try:
        opts, pos = _parse(argv[2:])
    except ValueError as e:
        print("PROBLEM: %s" % e)
        return 2
    try:
        now = dt.datetime.fromisoformat(opts["--now"]) if "--now" in opts else None
        today = _date(opts["--today"]) if "--today" in opts else _local(now).date()
        if now is None and "--today" in opts:  # --today alone, as the first version took it: that day, this time
            now = dt.datetime.combine(today, _local().time())
        since_day = _date(opts["--since"]) if "--since" in opts else None
        pr_opened = _date(opts["--pr-opened"]) if "--pr-opened" in opts else None
        from_day = _date(opts["--from"]) if "--from" in opts else None
    except ValueError:
        print("PROBLEM: --today must be YYYY-MM-DD (dates YYYY-MM-DD, times YYYY-MM-DDTHH:MM)")
        return 2
    plugins = opts.get("--plugins", "~/.claude/plugins/installed_plugins.json")
    config = _read(opts["--config"]) if opts.get("--config") else ""
    words = leave_out(config)
    if cmd == "since":
        skip, start, days, moment = since(_read(_state_path(opts)), now, "--force" in opts)
        print("skip" if skip else "since %s days %d from %s" % (start.isoformat(), days, moment.isoformat(timespec="seconds")))
        return 0
    if cmd == "done":
        path = os.path.expanduser(_state_path(opts))
        if not looks_like_state(path):
            print("PROBLEM: %s isn't a Morning state file; not overwriting it. Fix the State line." % path)
            return 1
        shown = newest_shown(_read(path), _read(plugins))
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(write_state(now, shown))
        return 0
    if cmd == "updates":
        for name, day, line in updates(_read(_state_path(opts)), _read(plugins)):
            print("update %s %s %s" % (name, day.isoformat(), line))
        return 0
    if cmd == "check-config" and len(pos) == 1:
        problems = check(_read(pos[0]))
        print("OK" if not problems else "\n".join("PROBLEM: " + p for p in problems))
        return 1 if problems else 0
    if cmd == "sections" and opts.get("--config"):
        for kind, name, info in sections(config, _read(plugins), today, pr_opened):
            if kind == "first-pr":
                print("first pr %s days %d" % (name, info))
            elif kind == "first-local":
                print("first local %s" % name)
            elif kind == "plugin":
                print("plugin %s %s" % (name, info))
            elif kind == "filter":
                print("filter %s %s" % (info, name))
            else:
                print("local %s" % name)
        return 0
    if cmd == "due":
        if pos:
            files = [(p, _read(p)) for p in pos]
        elif opts.get("--config"):
            brief = os.path.dirname(os.path.dirname(os.path.abspath(os.path.expanduser(opts["--config"]))))
            names = [p.strip() for p in (field(config, "Reminders from") or "").split(",") if p.strip()]
            names = [p for p in names if _brief_path(p)] or DEFAULT_REMINDERS
            files = [(p, _read(os.path.join(brief, p))) for p in names]
        else:
            print("PROBLEM: give files, or --config")
            return 2
        hits, unclear = due(files, today, since_day, words)
        for day, label, n, line in hits:
            print("%s %s:%d %s" % (day.isoformat(), label, n, line))
        for label, n, line in unclear:
            print("unclear %s:%d %s" % (label, n, line))
        return 0
    if cmd == "proposed" and len(pos) == 1:
        for item in proposed(_read(pos[0]), words):
            print(item)
        return 0
    if cmd == "log" and len(pos) == 1:
        word = opts.get("--word") if isinstance(opts.get("--word"), str) else None
        lines = log_lines(_read(pos[0]), opts.get("--marker", "Morning posted"), from_day, word)
        if "--count" in opts:
            print(len(lines))
        else:
            for line in lines:
                print(line)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
