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
  morning.py cards [<cards.json>] [--config ...] [--widget]
        checks today's cards file (default: brief-morning-cards.json next to the state file), and prints the
        cards in priority order (urgent, risk, today, rest), numbered, as JSON; with --widget, the widget code
        for show_widget instead. Prints PROBLEM lines (and exits 1) when the file isn't right.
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
    v = field(text, "Cards")
    if v is not None and v.strip().lower() not in CARD_MODES:
        problems.append("Cards must be auto or off")
    v = field(text, "Card language")
    if v is not None and v.strip().lower() not in CARD_LANGUAGES:
        problems.append("Card language must be source or one")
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
_WEEKDAY = r"(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)(?:day|nesday|sday|urday)?\.?"
# A list line that starts with the date, maybe after a weekday: '- 2027-03-08', '- Mon 2027-03-08', '- **Monday 2027-03-08'.
_STARTS = re.compile(r"\s*[-*]\s*(?:\*\*)?(?:" + _WEEKDAY + r",?\s+)?", re.I)
_SKIP_HEADING = re.compile(r"^#{1,6}\s*(done|closed)\b", re.I)


def _reminder_dates(line):
    """The dates in a line that are reminders, not history: a list line that starts with a date, maybe after
    a weekday ('- 2026-12-27: ...', '- Mon 2027-03-08, after the demo: ...'), a date that starts a sentence before a colon ('. 2026-12-30: ...', but not a
    quote's '(Dana 2026-12-01: ...'), a date followed by 'Morning'
    ('in the 2027-01-03 Morning'), a date the same sentence then calls "that Morning" or "that day"
    ('review is 2026-12-20 (...): in that Morning, remind ...'), or a date right after a cue word ('check 2026-12-23', 'by 2027-01-04',
    'renews on 2026-12-30', 'reminder Sunday 2026-12-27'). The '(YYYY-MM-DD)' every Brief line ends with,
    and dates in plain past facts ('rotated 2026-12-01'), are not reminders."""
    found = []
    for m in _DATE.finditer(line):
        before, after = line[:m.start()], line[m.end():]
        starts = _STARTS.fullmatch(before) is not None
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


# --- Card flow ------------------------------------------------------------------------------------------------
# The run writes today's items as a cards file (JSON); `cards` checks it, puts it in priority order, numbers the
# cards, and prints either that list or the widget code the desktop app's show_widget tool draws. Every text in
# a card came from email, messages or pages: the widget shows it only through textContent, and a link only when
# it's a plain http(s) address.

TIERS = ("urgent", "risk", "today", "rest")  # urgent today, security or quality risk, time-bound, the rest
KINDS = ("ask", "info", "pick")              # buttons, "Got it", or several options to tick
CARDS_FILE = "brief-morning-cards.json"
MAX_CARDS = 60
CARD_MODES = ("auto", "off")
CARD_LANGUAGES = ("one", "source")  # every item in Morning's language, or each kept in the language it came in
LABELS = {
    "back": "Back", "skip": "Skip", "got_it": "Got it", "add": "Add selected", "none": "None",
    "progress": "{done} of {total} answered", "send": "Send answers", "summary": "Your answers",
    "skipped": "skipped", "header": "Morning answers", "no_date": "no date",
    "copy": "Copy these answers into the chat and send them:",
    "type": "Or type your own answer", "reply": "Reply", "note": "note", "empty": "Type something first",
    "send_far": "Send so far", "kept": "Your answers are kept if you write in the chat",
    "not_kept": "Press Send so far before you write in the chat, or your answers are lost",
}
NOTE_MAX = 300  # a typed reply: one line, cut at this length
_URL = re.compile(r"https?://[^\s\"'<>`\\]+\Z")


def cards_path(opts):
    """The cards file sits next to the state file (local, never in the Brief or a repo)."""
    return os.path.join(os.path.dirname(os.path.expanduser(_state_path(opts))) or ".", CARDS_FILE)


def _text(v, limit):
    """Non-empty text on one line: a line break in a title or button could add a fake line to the answers.
    Half an emoji (a subject cut in the middle of one) is refused too: it can't be printed."""
    return (isinstance(v, str) and v.strip() != "" and len(v) <= limit
            and not re.search(r"[\x00-\x1f\x7f\u2028\u2029\ud800-\udfff]", v))


def _plain(t, tag=False):
    """Title and tag text come from email and pages. In the answers line, the first ' \u2014 ' after the tag
    starts the answer and '[...]' holds the tag, so a dash in a title can't pass as part of an answer
    (such as '\u2014 note: pay now', which reads as the person's own words)."""
    t = re.sub(r"[\u2013\u2014\u2015\u2012]", "-", t)
    return t.replace("[", "(").replace("]", ")") if tag else t


def load_cards(raw):
    """(doc, problems). doc = {"date", "dir", "labels", "cards": [...]}, cards in priority order (tier, then
    the order the run wrote them), each with its number "n". Any problem means: post the text message instead."""
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None, ["the cards file isn't JSON"]
    if isinstance(data, list):
        data = {"cards": data}
    if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
        return None, ["the cards file needs a \"cards\" list"]
    problems, cards = [], []
    if not data["cards"]:
        problems.append("no cards")
    if len(data["cards"]) > MAX_CARDS:
        problems.append("more than %d cards" % MAX_CARDS)
    for i, c in enumerate(data["cards"][:MAX_CARDS], 1):
        where = "card %d" % i
        if not isinstance(c, dict):
            problems.append(where + ": not an object")
            continue
        tier = c.get("tier", "rest")
        kind = c.get("kind", "info")
        card = {"tier": tier, "kind": kind}
        if tier not in TIERS:
            problems.append(where + ": tier must be one of " + ", ".join(TIERS))
        if kind not in KINDS:
            problems.append(where + ": kind must be one of " + ", ".join(KINDS))
        for key, limit in (("tag", 40), ("title", 200)):
            if not _text(c.get(key), limit):
                problems.append("%s: %s must be text, at most %d characters" % (where, key, limit))
            else:
                card[key] = _plain(c[key].strip(), key == "tag")
        ctx = c.get("context", [])
        if isinstance(ctx, str):
            ctx = [ctx]
        if not isinstance(ctx, list) or not all(_text(x, 300) for x in ctx) or len(ctx) > 8:
            problems.append(where + ": context must be up to 8 lines of text")
            ctx = []
        card["context"] = [x.strip() for x in ctx]
        links = c.get("links", [])
        good = []
        if not isinstance(links, list) or len(links) > 8:
            problems.append(where + ": links must be a list of up to 8")
            links = []
        for ln in links:
            if isinstance(ln, str):
                ln = {"label": ln, "url": ln}
            url = ln.get("url") if isinstance(ln, dict) else None
            label = ln.get("label") if isinstance(ln, dict) else None
            if not (isinstance(url, str) and _URL.match(url) and len(url) <= 2000):
                problems.append(where + ": a link must be a plain http or https address")
                continue
            good.append({"label": label.strip() if _text(label, 80) else url[:80], "url": url})
        card["links"] = good
        answers = c.get("answers")
        if kind == "info":
            if answers is None:
                answers = [None]  # the labels' "Got it"
            elif not (isinstance(answers, list) and len(answers) == 1 and _text(answers[0], 40)
                      and "\u00b7" not in answers[0]):
                problems.append(where + ": an info card has one button, at most 40 characters, without '\u00b7'")
                answers = [None]
        elif kind == "ask":
            if not (isinstance(answers, list) and 2 <= len(answers) <= 5 and all(_text(a, 40) for a in answers)
                    and len({a.strip() for a in answers}) == len(answers) and not any("\u00b7" in a for a in answers)):
                problems.append(where + ": an ask card needs 2 to 5 different answers, each at most 40 characters, "
                                "without '\u00b7' (it comes before a typed note in the answers)")
                answers = []
        else:
            opts_ = c.get("options")
            if not (isinstance(opts_, list) and 1 <= len(opts_) <= 15 and all(_text(o, 100) for o in opts_)
                    and len({o.strip() for o in opts_}) == len(opts_) and not any("|" in o or "\u00b7" in o for o in opts_)):
                problems.append(where + ": a pick card needs 1 to 15 different options, each at most 100 characters, "
                                "without '|' or '\u00b7' (they separate the ticked ones and a typed note in the answers)")
                opts_ = []
            card["options"] = [o.strip() for o in opts_]
            answers = None
        if answers is not None:
            card["answers"] = [a.strip() if isinstance(a, str) else a for a in answers]
        if "item" in c:
            if isinstance(c["item"], int) and not isinstance(c["item"], bool) and c["item"] > 0:
                card["item"] = c["item"]
            else:
                problems.append(where + ": item must be the item's number in the text message")
        if "dir" in c:
            if c["dir"] in ("ltr", "rtl"):
                card["dir"] = c["dir"]
            else:
                problems.append(where + ": dir must be ltr or rtl")
        if _text(c.get("section"), 80):
            card["section"] = c["section"].strip()
        card["_i"] = i
        cards.append(card)
    cards.sort(key=lambda c: (TIERS.index(c["tier"]) if c["tier"] in TIERS else len(TIERS), c["_i"]))
    for n, c in enumerate(cards, 1):
        c["n"] = n
        del c["_i"]
    labels = dict(LABELS)
    extra = data.get("labels") or {}
    if not isinstance(extra, dict):
        problems.append("labels must be an object")
        extra = {}
    for k, v in extra.items():
        if k not in LABELS:
            problems.append("unknown label '%s'" % k)
        elif not _text(v, 120 if k in ("kept", "not_kept") else 60):
            problems.append("label '%s' must be short text" % k)
        else:
            labels[k] = v
    if "{done}" not in labels["progress"] or "{total}" not in labels["progress"]:
        problems.append("the progress label needs {done} and {total}")
    direction = data.get("dir", "ltr")
    if direction not in ("ltr", "rtl"):
        problems.append("dir must be ltr or rtl")
    day = data.get("date", "")
    if day and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day)):
        problems.append("date must be YYYY-MM-DD")
    note = labels["note"]
    if any(ch in note for ch in "\u00b7:|") or any(ch in labels[k] for k in ("skipped", "none") for ch in "\u00b7"):
        problems.append("the note label can't contain '\u00b7', ':' or '|', and skipped and none can't contain '\u00b7'")
    for c in cards:
        if c.get("answers") == [None]:
            c["answers"] = [labels["got_it"]]
        for b in (c.get("answers") or []) + (c.get("options") or []):
            if isinstance(b, str) and (b.lower().startswith(note.lower() + ":")
                                       or b in (labels["skipped"], labels["none"])):
                problems.append("card %d: a button can't start with '%s:' or be the skipped or none label"
                                % (c["n"], note))
    return {"date": day, "dir": direction, "labels": labels, "cards": cards}, problems


def _script_json(obj):
    """JSON that is safe inside a <script> element. Quotes, backslashes, '<', '>', '&' and control characters
    inside the text become \\x escapes, never \\u ones: some apps decode \\u on the way to show_widget, which would
    turn an escaped '<' in a title back into a real one."""
    def esc(found):
        t = found.group(0)
        ch = json.loads('"%s"' % t) if t[0] == "\\" else t
        return "\\x%02x" % ord(ch) if ord(ch) < 256 else " "
    return re.sub("\\\\(?:u[0-9a-f]{4}|.)|[<>&\u2028\u2029]", esc,
                  json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def cards_widget(doc):
    """The widget code for show_widget: one card at a time, a progress bar, Back and Skip, and at the end one
    button that puts every answer in the chat box (sendPrompt), so the person sends them as their own message."""
    return (WIDGET.replace("__DIR__", doc["dir"]).replace("__NOTEMAX__", str(NOTE_MAX))
            .replace("__DATA__", _script_json(doc)))


# No \u escape may reach the printed code (see _script_json): the ones below are Python's, printed as characters.
# The app draws the cards again from the start when the chat moves on (a message from the person is enough), so each
# answer is kept in the browser's own storage: answers only, under a key made of these exact cards, checked again when
# read back. Only earlier days are cleaned up: an old Morning drawn again must not remove today's answers. Where the app gives no storage, the line under the card says so, and "Send so far" sends what there is.
WIDGET = """<h2 class="sr-only">Morning, one card at a time, with a Send answers button at the end.</h2>
<style>
#mc{padding:1rem 0}#mc .bar{height:6px;border-radius:3px;background:var(--bg-neutral);overflow:hidden}
#mc .fill{height:100%;background:var(--fill-accent);width:0}
#mc .top{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:0 0 8px;font-size:13px;color:var(--text-secondary)}
#mc .card{background:var(--surface-2);border:0.5px solid var(--border);border-radius:12px;padding:1rem 1.25rem;margin-top:12px}
#mc .tag{display:inline-block;font-size:12px;padding:2px 10px;border-radius:var(--radius);background:var(--bg-neutral);color:var(--text-secondary)}
#mc .t-urgent{background:var(--bg-danger);color:var(--text-danger)}#mc .t-risk{background:var(--bg-warning);color:var(--text-warning)}
#mc .t-today{background:var(--bg-accent);color:var(--text-accent)}
#mc h3{margin:10px 0 6px}#mc ul{margin:0 0 8px;padding-inline-start:1.1rem;font-size:14px;color:var(--text-secondary)}
#mc .links a{display:inline-block;margin:0 12px 6px 0;font-size:14px;color:var(--text-accent)}
#mc .row{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}#mc button[aria-pressed="true"]{background:var(--bg-accent);color:var(--text-accent)}
#mc .note{display:flex;gap:8px;margin-top:12px}#mc .note input{flex:1;min-width:0}#mc .err{font-size:13px;color:var(--text-danger);margin-top:4px}
#mc .sum div{padding:6px 0;border-bottom:0.5px solid var(--border);font-size:14px;cursor:pointer}
</style>
<div id="mc" dir="__DIR__"><div class="top"><span id="mc-p"></span><span class="row" style="margin:0"><button type="button" id="mc-far"></button><button type="button" id="mc-back"></button><button type="button" id="mc-skip"></button></span></div>
<div class="bar"><div class="fill" id="mc-f"></div></div><div id="mc-body"></div><div id="mc-keep" style="font-size:12px;color:var(--text-secondary);margin-top:8px"></div></div>
<script>
(function(){
var D=__DATA__,L=D.labels,C=D.cards,SKIP={},A=C.map(function(){return null}),T=C.map(function(){return []}),N=C.map(function(){return ""}),NOTE={},i=0;
var ST=null,KEY=(function(){var h=5381,t=JSON.stringify(D),k;for(k=0;k<t.length;k++)h=(h*33^t.charCodeAt(k))>>>0;return "morning-cards:"+D.date+":"+h})();
try{ST=window.localStorage;ST.setItem("morning-cards-test","1");if(ST.getItem("morning-cards-test")!=="1")ST=null;else ST.removeItem("morning-cards-test")}catch(e){ST=null}
function keep(){if(!ST)return;try{ST.setItem(KEY,JSON.stringify({i:i,n:N,t:T,a:A.map(function(a){return a===null?0:a===SKIP?1:a===NOTE?2:[a]})}))}catch(e){ST=null}}
function restore(){if(!ST)return;try{
 for(var k=ST.length-1;k>=0;k--){var q=ST.key(k);if(D.date&&q&&q.indexOf("morning-cards:")===0&&q.slice(14).split(":")[0]<D.date)ST.removeItem(q)}
 var o=JSON.parse(ST.getItem(KEY)||"null");if(!o)return;
 C.forEach(function(c,k){var a=o.a[k],opts=c.options||[],real=function(x){return opts.indexOf(x)>=0};
  N[k]=typeof o.n[k]==="string"?o.n[k]:"";T[k]=Array.isArray(o.t[k])?o.t[k].filter(real):[];
  if(a===1)A[k]=SKIP;else if(a===2&&clean(N[k]))A[k]=NOTE;
  else if(Array.isArray(a)){if(c.kind==="pick"){if(Array.isArray(a[0]))A[k]=a[0].filter(real)}else if((c.answers||[]).indexOf(a[0])>=0)A[k]=a[0]}});
 i=o.i>=0&&o.i<=C.length?Math.floor(o.i):0;if(i>=C.length)i=nextOpen(0)}catch(e){}}
var $=function(id){return document.getElementById(id)};
function el(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
function paint(b,on){b.setAttribute("aria-pressed",on?"true":"false");b.style.background=on?"var(--bg-accent)":"";
 b.style.color=on?"var(--text-accent)":"";b.style.borderColor=on?"var(--fill-accent)":"";b.style.fontWeight=on?"500":""}
function btn(text,fn,pressed){var b=el("button",null,text);b.type="button";if(pressed!=null)paint(b,pressed);b.addEventListener("click",fn);return b}
function tick(b,o,on){b.textContent=(on?"\u2713 ":"")+o;paint(b,on)}
function done(){return A.filter(function(a){return a!==null&&a!==SKIP}).length}
function nextOpen(from){for(var k=from;k<C.length;k++)if(A[k]===null)return k;return C.length}
function answer(v){A[i]=v;i=nextOpen(i+1);draw()}
function clean(t){return String(t).replace(/[\\x00-\\x1f\\x7f\\s]+/g," ").trim().slice(0,__NOTEMAX__)}
function shown(k){var a=A[k],t=clean(N[k]);if(a===null||a===SKIP)return L.skipped;var b=Array.isArray(a)?(a.length?a.join(" | "):L.none):a;
 if(a===NOTE)return L.note+": "+t;return t?b+" \u00b7 "+L.note+": "+t:b}
function top(){var n=done();$("mc-far").textContent=L.send_far+" \u2197";$("mc-far").style.display=n&&i<C.length?"":"none";
 $("mc-keep").textContent=ST?L.kept:L.not_kept;$("mc-keep").style.color=ST?"var(--text-secondary)":"var(--text-danger)";
 $("mc-keep").style.display=i<C.length?"":"none"}
function draw(){
 keep();top();
 var n=done();$("mc-p").textContent=L.progress.replace("{done}",n).replace("{total}",C.length);
 $("mc-f").style.width=Math.round(100*n/C.length)+"%";
 $("mc-back").textContent=L.back;$("mc-skip").textContent=L.skip;
 $("mc-back").style.visibility=i>0?"visible":"hidden";$("mc-skip").style.visibility=i<C.length?"visible":"hidden";
 var body=$("mc-body");body.textContent="";var card=el("div","card");body.appendChild(card);
 if(i>=C.length){
  card.appendChild(el("h3",null,L.summary));var s=el("div","sum");
  C.forEach(function(c,k){var r=el("div",null,c.n+". "+c.title+" \u2014 "+shown(k));r.setAttribute("dir",c.dir||D.dir);r.addEventListener("click",function(){i=k;draw()});s.appendChild(r)});
  card.appendChild(s);var row=el("div","row");row.appendChild(btn(L.send+" \u2197",send));card.appendChild(row);return}
 var c=C[i];card.setAttribute("dir",c.dir||D.dir);card.appendChild(el("span","tag t-"+c.tier,c.tag));card.appendChild(el("h3",null,c.n+". "+c.title));
 if(c.context.length){var u=el("ul");c.context.forEach(function(x){u.appendChild(el("li",null,x))});card.appendChild(u)}
 if(c.links.length){var ls=el("div","links");c.links.forEach(function(l){if(!/^https?:\\/\\//.test(l.url))return;var a=el("a",null,l.label+" \u2197");a.setAttribute("href",l.url);a.setAttribute("target","_blank");a.setAttribute("rel","noopener noreferrer");ls.appendChild(a)});card.appendChild(ls)}
 var row=el("div","row");
 if(c.kind==="pick"){var sel=T[i],add=btn(L.add,function(){answer(c.options.filter(function(o){return sel.indexOf(o)>=0}))}),
  none=btn(L.none,function(){sel.length=0;answer([])},Array.isArray(A[i])&&!A[i].length);
  function count(){add.textContent=sel.length?L.add+" ("+sel.length+")":L.add}
  c.options.forEach(function(o){var b=btn(o,function(){var k=sel.indexOf(o);if(k<0)sel.push(o);else sel.splice(k,1);tick(b,o,k<0);keep();
   paint(none,false);count()});tick(b,o,sel.indexOf(o)>=0);row.appendChild(b)});
  count();card.appendChild(row);row=el("div","row");row.appendChild(add);row.appendChild(none)}
 else c.answers.forEach(function(a){row.appendChild(btn(a,function(){answer(a)},A[i]===a?true:null))});
 card.appendChild(row);var k=i,nr=el("div","note"),inp=el("input"),err=el("div","err");inp.type="text";inp.value=N[k];
 inp.setAttribute("placeholder",L.type);inp.setAttribute("aria-label",L.type);inp.setAttribute("maxlength",String(__NOTEMAX__));
 function reply(){N[k]=inp.value;if(!clean(N[k])){err.textContent=L.empty;return}answer(NOTE)}
 inp.addEventListener("input",function(){N[k]=inp.value;err.textContent="";if(A[k]===NOTE&&!clean(N[k])){A[k]=null;
  var n=done();$("mc-p").textContent=L.progress.replace("{done}",n).replace("{total}",C.length);$("mc-f").style.width=Math.round(100*n/C.length)+"%";top()}keep()});
 inp.addEventListener("keydown",function(e){if(e.key==="Enter"&&!e.isComposing){e.preventDefault();reply()}});
 nr.appendChild(inp);nr.appendChild(btn(L.reply,reply,A[k]===NOTE?true:null));card.appendChild(nr);card.appendChild(err)}
function send(far){var out=[L.header+(D.date?" "+D.date:"")+":"];
 C.forEach(function(c,k){if(far===true&&(A[k]===null||A[k]===SKIP))return;out.push(c.n+". ["+c.tag+"] "+(c.title.length>70?c.title.slice(0,69)+"\u2026":c.title)+" \u2014 "+shown(k))});
 var text=out.join("\\n");if(typeof sendPrompt==="function"){sendPrompt(text);return}
 var card=$("mc-body").firstChild;card.appendChild(el("p",null,L.copy));var pre=el("pre",null,text);pre.style.whiteSpace="pre-wrap";card.appendChild(pre)}
$("mc-far").addEventListener("click",function(){send(true)});
$("mc-back").addEventListener("click",function(){if(i>0){i--;draw()}});
$("mc-skip").addEventListener("click",function(){if(i<C.length){if(A[i]===null)A[i]=SKIP;i=nextOpen(i+1);if(i>=C.length&&A.indexOf(null)>=0)i=A.indexOf(null);draw()}});
restore();draw()})();
</script>"""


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
    if cmd == "cards" and len(pos) <= 1:
        path = pos[0] if pos else cards_path(opts)
        if not os.path.isfile(os.path.expanduser(path)):
            print("PROBLEM: no cards file at %s" % path)
            return 1
        doc, problems = load_cards(_read(path))
        if problems:
            print("\n".join("PROBLEM: " + p for p in problems))
            return 1
        if "--widget" in opts:
            print(cards_widget(doc))
        else:
            print(json.dumps(doc, ensure_ascii=False, indent=1))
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
