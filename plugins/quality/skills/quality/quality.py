#!/usr/bin/env python3
"""Helpers for the quality plugin. Standard library only; reads files, never the network.

  quality.py check-config <config/quality.md>
        prints OK or one PROBLEM line per problem
  quality.py due --config <config/quality.md> --state <last-runs.json> [--today YYYY-MM-DD]
        prints the checks due today, one per line: "<id> <slot date> late <days> <result file>"
        (the result file is relative to the Brief)
  quality.py ran --state <last-runs.json> --id <id> [--today YYYY-MM-DD]
        records that a check ran today
  quality.py path --brief <Brief folder> --config <config/quality.md> --id <id> --slot YYYY-MM-DD
        prints the result file's full path, only when it stays inside the Brief's results folder
  quality.py sample --n <N> --seed <number>
        reads one pull request per line on stdin ("owner/repo#12") and prints a reproducible random pick of N
  quality.py stale <file> [--today YYYY-MM-DD] [--days 30]
        lists '- ' items whose '(YYYY-MM-DD)' date is older than --days, and items with a broken date
  quality.py repos --config <config/quality.md>
        reads the person's repos on stdin ("owner/name" per line) and prints NEW (neither read nor skipped)
        and GONE (in the config, not in the list) lines, or "clean"
  quality.py public --config <config/quality.md>
        reads "owner/name PUBLIC|PRIVATE|INTERNAL" lines on stdin; prints OPEN for each public repo that isn't on
        the config's optional Public repos line, or "clean"
  quality.py tools [--plugins <installed_plugins.json>]
        prints "<plugin> <brief.json> <heartbeat file or none>" for each installed plugin with a manifest
  quality.py settings --config <config/quality.md> --id <check>
        prints what one check runs with: its repos, the report language, and its own options
  quality.py ask --config <config/quality.md> --brief <Brief folder> --pr owner/repo#12
        reads the pull request body on stdin; prints "body: <ask>", "file <path> line <n>: <line>" (a line
        naming the pull request in a file on the config's Ask fallback line) or "none"
"""
import datetime as dt
import json
import os
import random
import re
import sys

CURRENT_FORMAT = 1
CHECKS = [  # (id, config key)
    ("weekly-check", "Weekly check"),
    ("blind-sample", "Blind sample"),
    ("coverage", "Coverage"),
    ("alignment", "Alignment"),
    ("whats-new", "What's new"),
    ("repo-check", "Repo check"),  # optional: off when the line is missing
]
OPTIONAL_CHECKS = {"Repo check"}
REQUIRED = ["Results", "Repos", "Repo owners", "Blind sample size"] + \
    [key for _, key in CHECKS if key not in OPTIONAL_CHECKS]
# Checks that read repos, and the optional line that gives one of them its own list (else it reads Repos).
REPO_LISTS = {"blind-sample": "Blind sample repos", "coverage": "Coverage repos", "alignment": "Alignment repos",
              "repo-check": "Coverage repos"}
OPTIONAL = ["Blind sample repos", "Coverage repos", "Alignment repos", "Repo check", "Language",
            "Weekly check notify", "Ask fallback", "What's new to inbox", "Public repos", "Auto facts",
            "About me checklist"]
ALSO = [key + " language" for _, key in CHECKS]  # each check's own report language; the options check reads it
NOTIFY = ("off", "push")
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MAX_SAMPLE = 20
MAX_PICK = 50
DATE_AT_END = re.compile(r"\(([^()]*?)\b(\d{4}-\d{1,2}-\d{1,2})\)[\s.]*$")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def _date(s):
    return dt.date.fromisoformat(s.strip())


def config_format(text):
    m = re.search(r"^Format:\s*(\d+)\s*$", text or "", re.M)
    return int(m.group(1)) if m else 0


def field(text, key):
    m = re.search(r"^- " + re.escape(key) + r":\s*(.*?)\s*$", text or "", re.M)
    return m.group(1) if m else None


def _section(text, heading):
    m = re.search(r"^## " + re.escape(heading) + r"\s*$(.*?)(?=^## |\Z)", text or "", re.M | re.S)
    return m.group(1) if m else None


def _day(word):
    match = [d for d in DAYS if len(word) >= 3 and d.startswith(word)]
    return DAYS.index(match[0]) if len(match) == 1 else None


def schedule(raw):
    """A schedule as a tuple, None when unreadable:
      'off'                 -> ('off',)
      'daily'               -> ('daily',)
      'weekly sunday'       -> ('weekly', 6)
      'monthly first sun'   -> ('monthly-first', 6)
      'monthly 15'          -> ('monthly-day', 15)   (1 to 28, so every month has it)"""
    words = (raw or "").strip().lower().split()
    if words in (["off"], ["daily"]):
        return (words[0],)
    if len(words) == 2 and words[0] == "weekly":
        d = _day(words[1])
        return None if d is None else ("weekly", d)
    if len(words) == 3 and words[:2] == ["monthly", "first"]:
        d = _day(words[2])
        return None if d is None else ("monthly-first", d)
    if len(words) == 2 and words[0] == "monthly" and re.fullmatch(r"\d{1,2}", words[1]):
        n = int(words[1])
        return ("monthly-day", n) if 1 <= n <= 28 else None
    return None


def _prev_month(d):
    first = d.replace(day=1)
    return (first - dt.timedelta(days=1)).replace(day=1)


def _first_weekday(month_start, wd):
    return month_start + dt.timedelta(days=(wd - month_start.weekday()) % 7)


def slot(sched, today):
    """The latest scheduled day on or before today, or None for off / unreadable. A check is due when it
    hasn't run since its slot, so a computer that slept through the day catches up until the next slot."""
    if not sched or sched[0] == "off":
        return None
    kind = sched[0]
    if kind == "daily":
        return today
    if kind == "weekly":
        return today - dt.timedelta(days=(today.weekday() - sched[1]) % 7)
    if kind == "monthly-first":
        s = _first_weekday(today.replace(day=1), sched[1])
        return s if s <= today else _first_weekday(_prev_month(today), sched[1])
    if kind == "monthly-day":
        if today.day >= sched[1]:
            return today.replace(day=sched[1])
        return _prev_month(today).replace(day=sched[1])
    return None


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")


def local_checks(text):
    """[(id, title, schedule)] from '### <title>' blocks under '## Local checks'. No When line means weekly
    on sunday. The id is 'local-' plus the title in lower case with dashes."""
    body = _section(text, "Local checks")
    if body is None:
        return []
    out = []
    for block in re.split(r"^### ", body, flags=re.M)[1:]:
        title = block.splitlines()[0].strip()
        w = re.search(r"^- When:\s*(.+?)\s*$", block, re.M | re.I)
        s = schedule(w.group(1)) if w else ("weekly", 6)
        out.append(("local-" + slug(title) if slug(title) else "", title, s))
    return out


def all_checks(text):
    """[(id, title, schedule)] for the built-in checks, then the local ones."""
    out = [(cid, key, schedule(field(text, key))) for cid, key in CHECKS]
    return out + local_checks(text)


def results_dir(text):
    """The results folder from '- Results:', relative to the Brief and under docs/; None when it isn't."""
    raw = (field(text, "Results") or "").strip().strip("/")
    if not re.fullmatch(r"docs(/[A-Za-z0-9_-][A-Za-z0-9._-]*)*", raw):
        return None
    if any(part in (".", "..") or part.startswith("..") for part in raw.split("/")):
        return None
    return raw


def repo_list(raw):
    if not raw or raw.strip().lower() == "none":
        return []
    return [p.strip() for p in raw.split(",") if p.strip()]


def skip_repos(text):
    """{owner/repo: reason} from '- owner/repo: reason' lines under '## Skip repos'."""
    out = {}
    for line in (_section(text, "Skip repos") or "").splitlines():
        m = re.match(r"^- (\S+?):?\s+(.*\S)\s*$", line) or re.match(r"^- (\S+?):?\s*$", line)
        if m:
            out[m.group(1).rstrip(":")] = m.group(2) if m.lastindex and m.lastindex > 1 else ""
    return out


def check_repos(text, cid):
    """The repos a check reads: its own '- <Check> repos:' line when there is one, else Repos."""
    own = field(text, REPO_LISTS.get(cid, "")) if cid in REPO_LISTS else None
    return repo_list(own if own is not None else field(text, "Repos"))


def all_repos(text):
    """Every repo any check reads, once, in the order first named."""
    out = []
    for r in repo_list(field(text, "Repos")) + [r for key in sorted(set(REPO_LISTS.values()))
                                                for r in repo_list(field(text, key))]:
        if r.lower() not in [o.lower() for o in out]:
            out.append(r)
    return out


def language(text, cid=None):
    """The report language: the check's own '- <Check> language:' line, else '- Language:', else None (then
    config/brief.md's language holds)."""
    key = dict(CHECKS).get(cid)
    own = (field(text, key + " language") or "").strip() if key else ""
    return own or (field(text, "Language") or "").strip() or None


def weekly_notify(text):
    return (field(text, "Weekly check notify") or "off").strip().lower()


def whats_new_inbox(text):
    return (field(text, "What's new to inbox") or "").strip().lower() == "yes"


def _brief_rel(raw):
    """A relative path inside the Brief (no leading /, no ~, no '..'), or None."""
    raw = (raw or "").strip()
    if not raw or raw.startswith(("/", "~")) or "\\" in raw:
        return None
    if any(p in ("", ".", "..") for p in raw.split("/")):
        return None
    return raw if re.fullmatch(r"[A-Za-z0-9._/-]+", raw) else None


def ask_fallback(text):
    """The Brief files to search for a pull request with no Ask line, from '- Ask fallback:'."""
    return repo_list(field(text, "Ask fallback"))


ASK = re.compile(r"^\W*ask\W*:\**\s*(.+?)\s*$", re.I | re.M)


def ask_line(body):
    """The text of the body's 'Ask:' line (also '**Ask:**'), or None."""
    m = ASK.search(body or "")
    return m.group(1).strip() if m and m.group(1).strip() else None


def ask_from_files(files, repo, number):
    """(path, line number, line) for the first line, in the files' order, that names the pull request: its
    URL, 'owner/repo#N' or 'repo#N', or '#N' on a line that names the repo. None when no line does."""
    owner, name = repo.split("/", 1)
    n = r"%d(?!\d)" % number
    url = re.compile(r"github\.com/%s/%s/pull/%s" % (re.escape(owner), re.escape(name), n), re.I)
    full = re.compile(r"(?<![\w./-])(%s/)?%s#%s" % (re.escape(owner), re.escape(name), n), re.I)
    named = re.compile(r"(?<![\w.-])%s(?![\w-])" % re.escape(name), re.I)
    bare = re.compile(r"(?<![\w/])#%s" % n)
    for path, text in files:
        for i, line in enumerate((text or "").splitlines(), 1):
            if url.search(line) or full.search(line) or (named.search(line) and bare.search(line)):
                item = re.sub(r"^\s*[-*]\s+", "", line).strip()
                return path, i, item if len(item) <= 300 else item[:297] + "..."
    return None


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
    if field(text, "Results") and results_dir(text) is None:
        problems.append("Results must be a folder under docs/ in the Brief, like docs/quality")
    for key in ["Repos"] + sorted(set(REPO_LISTS.values())):
        for r in repo_list(field(text, key)):
            if not REPO.fullmatch(r):
                problems.append("%s: '%s' is not owner/repo" % (key, r))
    for key in ["Language"] + [k + " language" for _, k in CHECKS]:
        lang = field(text, key)
        if lang is not None and not re.fullmatch(r"[A-Za-z][A-Za-z -]{1,30}", lang):
            problems.append("%s must be a language name, like English or Hebrew" % key)
    if field(text, "Weekly check notify") is not None and weekly_notify(text) not in NOTIFY:
        problems.append("Weekly check notify must be off or push")
    for key in ("What's new to inbox", "Auto facts", "About me checklist"):
        v = field(text, key)
        if v is not None and v.strip().lower() not in ("yes", "no"):
            problems.append("%s must be yes or no" % key)
    public = (field(text, "Public repos") or "off").strip()
    for r in [] if public.lower() in ("on", "off") else repo_list(public) or [public]:
        if not REPO.fullmatch(r):
            problems.append("Public repos: '%s' is not owner/repo, on (none should be public) or off" % r)
    for f in ask_fallback(text):
        if _brief_rel(f) is None:
            problems.append("Ask fallback: '%s' must be a file inside the Brief, like queue.md" % f)
    for o in repo_list(field(text, "Repo owners")):
        if not re.fullmatch(r"[A-Za-z0-9-]+", o):
            problems.append("Repo owners: '%s' is not a GitHub account name" % o)
    size = field(text, "Blind sample size")
    if size and not (re.fullmatch(r"\d{1,2}", size) and 1 <= int(size) <= MAX_SAMPLE):
        problems.append("Blind sample size must be a number from 1 to %d" % MAX_SAMPLE)
    for _, key in CHECKS:
        if field(text, key) and schedule(field(text, key)) is None:
            problems.append("%s must be off, daily, weekly <day>, monthly first <day> or monthly <1-28>" % key)
    for name, reason in skip_repos(text).items():
        if not REPO.fullmatch(name):
            problems.append("Skip repos: '%s' is not owner/repo" % name)
        if not reason:
            problems.append("Skip repos: '%s' needs a reason" % name)
    if _section(text, "Local checks") is None:
        problems.append("no '## Local checks' heading (it may be empty)")
    ids = {cid for cid, _ in CHECKS}
    for cid, title, sched in local_checks(text):
        if not cid:
            problems.append("a local check needs a title with letters or numbers")
            continue
        if cid in ids:
            problems.append("local check '%s' appears twice" % title)
        ids.add(cid)
        if sched is None:
            problems.append("local check '%s': When must be off, daily, weekly <day>, monthly first <day> "
                            "or monthly <1-28>" % title)
    if re.search(r"(api[_-]?key|token|password|secret)\s*[:=]\s*\S{6,}", text or "", re.I) \
            or re.search(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,})",
                         text or ""):
        problems.append("looks like it holds a secret; a config may name a secret, never hold it")
    return problems


def _load_json(text):
    try:
        data = json.loads(text) if text and text.strip() else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def due(text, state_text, today):
    """[(id, slot, days late, result file)] for checks due today. A check is due when its last run is before
    its latest slot; a missing, broken or future last run (a wrong clock) counts as never run."""
    ran = _load_json(state_text)
    base = results_dir(text)
    out, seen = [], set()
    for cid, _, sched in all_checks(text):
        if not cid or cid in seen:
            continue
        seen.add(cid)
        s = slot(sched, today)
        if s is None:
            continue
        try:
            last = _date(ran[cid]) if isinstance(ran.get(cid), str) else None
        except ValueError:
            last = None
        if last is not None and s <= last <= today:
            continue
        path = "%s/%s/%s.md" % (base, cid, s.isoformat()) if base else ""
        out.append((cid, s, (today - s).days, path))
    return out


def result_path(brief, text, cid, slot_date):
    """The full path of a result file, or None when it would land outside the Brief's results folder
    (a symlinked folder, an unknown check id, a Results line outside docs/)."""
    base_rel = results_dir(text)
    if base_rel is None or cid not in {c for c, _, _ in all_checks(text) if c}:
        return None
    brief_real = os.path.realpath(brief)
    if not os.path.isdir(brief_real):
        return None
    base = os.path.realpath(os.path.join(brief_real, base_rel))
    if os.path.commonpath([base, brief_real]) != brief_real or base == brief_real:
        return None
    target = os.path.realpath(os.path.join(base, cid, slot_date.isoformat() + ".md"))
    want = os.path.join(base, cid, slot_date.isoformat() + ".md")
    if target != want:  # a symlink anywhere below the results folder: it would land somewhere else
        return None
    return target


def pick(lines, n, seed):
    """A reproducible random pick of n distinct items: the same items and seed give the same pick whatever
    order they came in. Fewer than n: all of them, in sorted order."""
    items = sorted({l.strip() for l in lines if l.strip()})
    if len(items) <= n:
        return items
    return sorted(random.Random(seed).sample(items, n))


def stale(text, today, days=30, skip=("closed decisions",)):
    """[(line number, kind, age in days or None, item text)] for '- ' items: kind 'stale' when the item's
    closing '(... YYYY-MM-DD)' is more than days old, 'bad-date' when that date isn't a real date.
    Items under a skipped '##' heading (history, like Closed decisions) and items with no date are left out;
    a date in the future is not stale."""
    out, skipping = [], False
    for n, line in enumerate((text or "").splitlines(), 1):
        h = re.match(r"^#{1,6}\s+(.*?)\s*$", line)
        if h:
            if line.startswith("## ") or line.startswith("# "):
                skipping = h.group(1).strip().lower() in skip
            continue
        if skipping or not re.match(r"^\s*[-*] \S", line):
            continue
        m = DATE_AT_END.search(line)
        if not m:
            continue
        item = line.strip()[2:].strip()
        try:
            when = _date(m.group(2))
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", m.group(2)):
                raise ValueError
        except ValueError:
            out.append((n, "bad-date", None, item))
            continue
        age = (today - when).days
        if age > days:
            out.append((n, "stale", age, item))
    return out


def repos_report(text, listed):
    """(new, gone): repos the person has that are neither in Repos nor under Skip repos, and repos in the
    config that aren't in the list any more. Names compare in any case."""
    known = {r.lower() for r in all_repos(text)} | {r.lower() for r in skip_repos(text)}
    have = {l.strip().lower(): l.strip() for l in listed if REPO.fullmatch(l.strip() or "-")}
    new = sorted(have[k] for k in have if k not in known)
    owners = {o.lower() for o in repo_list(field(text, "Repo owners"))}
    gone = sorted(r for r in all_repos(text) + list(skip_repos(text))
                  if r.lower() not in have and r.split("/")[0].lower() in owners)
    return new, gone


def open_repos(text, listed):
    """Public repos that aren't on the 'Public repos' line ('on' means none should be public); None when it is off or
    missing. A line that can't
    be read counts as open: a check about privacy never passes on what it didn't understand."""
    raw = (field(text, "Public repos") or "off").strip()
    if raw.lower() == "off":
        return None
    meant = set() if raw.lower() == "on" else {r.lower() for r in repo_list(raw)}
    out = []
    for line in listed:
        parts = line.split()
        if not parts:
            continue
        name = parts[0] if REPO.fullmatch(parts[0]) else "unreadable line"
        if name.lower() not in meant and (len(parts) != 2 or parts[1].upper() not in ("PRIVATE", "INTERNAL")):
            out.append(name)
    return sorted(set(out))


def installed_tools(plugins_text):
    """{plugin name: (brief.json path, heartbeat file or None)} for installed plugins with a manifest.
    The same rules as Morning's and HQ's discovery: a file the manifest names must resolve inside its own
    plugin, symlinks included; the same name from two marketplaces, the first by key wins; a broken manifest
    skips that plugin."""
    found = {}
    data = _load_json(plugins_text)
    plugins = data.get("plugins", data)
    if not isinstance(plugins, dict):
        return found
    for pkey in sorted(plugins, key=str):
        installs = plugins[pkey]
        name = str(pkey).split("@")[0].lower()
        if name in found:
            continue
        for inst in installs if isinstance(installs, list) else [installs]:
            root = inst.get("installPath") if isinstance(inst, dict) else None
            if not isinstance(root, str) or not root:
                continue
            real_root = os.path.realpath(root)
            mpath = os.path.realpath(os.path.join(root, ".claude-plugin", "brief.json"))
            if os.path.commonpath([mpath, real_root]) != real_root:
                continue
            try:
                with open(mpath, encoding="utf-8") as f:
                    manifest = json.load(f)
            except (OSError, ValueError):
                continue
            if not isinstance(manifest, dict):
                continue
            hb, target = None, manifest.get("heartbeat")
            if isinstance(target, str) and target and target != "none":
                path = os.path.realpath(os.path.join(root, target))
                if os.path.commonpath([path, real_root]) == real_root and path != real_root \
                        and os.path.isfile(path):
                    hb = path
            found[name] = (mpath, hb)
            break
    return found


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


def _int(raw, low, high):
    if raw is None or not re.fullmatch(r"-?\d+", raw.strip()):
        return None
    v = int(raw)
    return v if low <= v <= high else None


def main(argv, stdin=None):
    stdin = sys.stdin if stdin is None else stdin
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    try:
        today = _date(_opt(argv, "--today")) if _opt(argv, "--today") else dt.date.today()
    except ValueError:
        print("PROBLEM: --today must be YYYY-MM-DD")
        return 2
    state = _opt(argv, "--state")

    if cmd == "check-config" and len(argv) == 3:
        problems = check(_read(argv[2]))
        print("OK" if not problems else "\n".join("PROBLEM: " + p for p in problems))
        return 1 if problems else 0
    if cmd == "due" and _opt(argv, "--config") and state:
        text = _read(_opt(argv, "--config"))
        if results_dir(text) is None:
            print("PROBLEM: Results must be a folder under docs/ in the Brief")
            return 2
        for cid, s, late, path in due(text, _read(state), today):
            print("%s %s late %d %s" % (cid, s.isoformat(), late, path))
        return 0
    if cmd == "ran" and state and _opt(argv, "--id"):
        cid = _opt(argv, "--id")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", cid):
            print("PROBLEM: --id must be a check id like blind-sample")
            return 2
        data = _load_json(_read(state))
        data[cid] = today.isoformat()
        _write(state, json.dumps(data, indent=1, sort_keys=True) + "\n")
        return 0
    if cmd == "path" and _opt(argv, "--brief") and _opt(argv, "--config") and _opt(argv, "--id"):
        try:
            s = _date(_opt(argv, "--slot") or "")
        except ValueError:
            print("PROBLEM: --slot must be YYYY-MM-DD")
            return 2
        p = result_path(_opt(argv, "--brief"), _read(_opt(argv, "--config")), _opt(argv, "--id"), s)
        if p is None:
            print("PROBLEM: that result file would be outside the Brief's results folder, or the check is unknown")
            return 2
        print(p)
        return 0
    if cmd == "sample":
        n = _int(_opt(argv, "--n"), 1, MAX_PICK)
        seed = _int(_opt(argv, "--seed"), 0, 10 ** 12)
        if n is None or seed is None:
            print("PROBLEM: --n must be 1 to %d and --seed a whole number from 0" % MAX_PICK)
            return 2
        for item in pick(stdin.read().splitlines(), n, seed):
            print(item)
        return 0
    if cmd == "stale" and len(argv) > 2 and not argv[2].startswith("--"):
        days = _int(_opt(argv, "--days", "30"), 1, 3650)
        if days is None:
            print("PROBLEM: --days must be 1 to 3650")
            return 2
        if not os.path.isfile(os.path.expanduser(argv[2])):
            print("PROBLEM: no such file")
            return 2
        for n, kind, age, item in stale(_read(argv[2]), today, days):
            item = item if len(item) <= 160 else item[:157] + "..."
            if kind == "stale":
                print("STALE line %d, %d days: %s" % (n, age, item))
            else:
                print("BAD DATE line %d: %s" % (n, item))
        return 0
    if cmd == "repos" and _opt(argv, "--config"):
        new, gone = repos_report(_read(_opt(argv, "--config")), stdin.read().splitlines())
        for r in new:
            print("NEW %s" % r)
        for r in gone:
            print("GONE %s" % r)
        if not new and not gone:
            print("clean")
        return 1 if new or gone else 0
    if cmd == "public" and _opt(argv, "--config"):
        listed = [l for l in stdin.read().splitlines() if l.strip()]
        found = open_repos(_read(_opt(argv, "--config")), listed)
        if found is not None and not listed:
            print("PROBLEM: no repos listed; is gh signed in?")
            return 2
        print("off" if found is None else "\n".join("OPEN %s" % r for r in found) or "clean")
        return 1 if found else 0
    if cmd == "settings" and _opt(argv, "--config") and _opt(argv, "--id"):
        text, cid = _read(_opt(argv, "--config")), _opt(argv, "--id")
        if cid not in {c for c, _, _ in all_checks(text) if c}:
            print("PROBLEM: unknown check; quality.py due lists each check by name")
            return 2
        if cid in REPO_LISTS:
            print("repos: %s" % (", ".join(check_repos(text, cid)) or "none"))
        print("language: %s" % (language(text, cid) or "as config/brief.md says"))
        if cid == "weekly-check":
            print("notify: %s" % weekly_notify(text))
        if cid == "whats-new":
            print("inbox: %s" % ("yes" if whats_new_inbox(text) else "no"))
        if cid == "coverage":
            print("about me checklist: %s" % ((field(text, "About me checklist") or "no").strip().lower()))
        if cid == "blind-sample":
            print("auto facts: %s" % ((field(text, "Auto facts") or "no").strip().lower()))
            print("ask fallback: %s" % (", ".join(ask_fallback(text)) or "none"))
        return 0
    if cmd == "ask" and _opt(argv, "--config") and _opt(argv, "--brief") and _opt(argv, "--pr"):
        m = re.fullmatch(r"(%s)#(\d{1,7})" % REPO.pattern, _opt(argv, "--pr"))
        if not m:
            print("PROBLEM: --pr must look like owner/repo#12")
            return 2
        found = ask_line(stdin.read())
        if found:
            print("body: %s" % found)
            return 0
        brief = os.path.realpath(os.path.expanduser(_opt(argv, "--brief")))
        files = []
        for rel in ask_fallback(_read(_opt(argv, "--config"))):
            rel = _brief_rel(rel)
            want = os.path.join(brief, rel) if rel else None
            if want and os.path.realpath(want) == want and os.path.isfile(want):
                files.append((rel, _read(want)))
        hit = ask_from_files(files, m.group(1), int(m.group(2)))
        print("file %s line %d: %s" % hit if hit else "none")
        return 0
    if cmd == "tools":
        plugins = _opt(argv, "--plugins", "~/.claude/plugins/installed_plugins.json")
        for name, (manifest, hb) in sorted(installed_tools(_read(plugins)).items()):
            print("%s %s %s" % (name, manifest, hb or "none"))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
