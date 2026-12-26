#!/usr/bin/env python3
"""Helpers for the safety-net plugin. Standard library only; runs on the macOS system Python (3.9) too.
Everything personal (folders, remote, keychain item name) comes from the person's config/safety-net.md.
No secret ever passes through this file: restic reads its password from the keychain by itself.

  safety_net.py check-config <config/safety-net.md>
        prints OK or one PROBLEM line per problem
  safety_net.py backup --config <config> [--dry-run]
        the nightly run: settings copy, restic backup of the config's folders, cleanup of old snapshots,
        then one status line in ~/.local/state/brief-safety-net/status. Output goes to the log file.
        --dry-run prints what it would back up and the restic command, and runs nothing.
  safety_net.py settings-copy [--dest <folder>]
        copies Claude's settings, memory and installed-plugins list into the backup set, secrets left out
  safety_net.py check --config <config> [--now YYYY-MM-DDTHH:MM]
        prints OK, or one PROBLEM line per problem with the last backup (age, failure, unreadable files)
  safety_net.py drill-due --config <config> --brief <Brief folder> [--today YYYY-MM-DD]
        prints "due <slot date> late <days>" when the portability drill is due, else nothing
  safety_net.py drill-record --config <config> --brief <Brief folder> --result "<one line>" [--today ...]
        appends a dated line to the drill log in the Brief
  safety_net.py plan --config <config>
        prints exactly what install would write and run; writes nothing
  safety_net.py install --config <config> [--yes] [--load]
        without --yes, the same as plan. With --yes, copies this script to a stable place and writes the
        launchd plist; --load also (re)loads it with launchctl. Only after the person's yes.
  safety_net.py uninstall [--yes] [--unload]
        removes the plist and the script copy; keeps the status, the log, the settings copy and the backup
  safety_net.py init --config <config>
        creates the encrypted restic repository on the remote (once, at setup)
  safety_net.py restic-args --config <config>
        prints the options every restic command needs for this config (the rclone limits), one per line,
        and the RESTIC_PACK_SIZE to set, so a drill or a restore runs restic the way the backup does
"""
import bisect
import datetime as dt
import fnmatch
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys

CURRENT_FORMAT = 1
LABEL = "com.brief-tools.safety-net"
TAG = "safety-net"
REQUIRED = ["Remote", "Remote folder", "Password item", "Time", "Max age", "Keep", "Settings copy",
            "Lost-laptop page", "Portability page", "Drill", "Drill log"]
OPTIONAL = ["Remote options", "Alert after", "Also forget tags"]  # a config without them works as before
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
# Remote options: name -> (low, high). Pack size in MiB (restic), requests per second and the Drive pacer's
# minimum sleep in milliseconds (rclone, through restic's rclone.args).
REMOTE_OPTIONS = {"pack size": (4, 128), "requests per second": (1, 100), "drive pacer": (1, 10000)}
RCLONE_DEFAULT = "serve restic --stdio --b2-hard-delete"  # restic's own default rclone.args
TAG_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
ALERT_EVERY = 7  # after the first alert, one more each week while it keeps failing
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
SYSTEM_PATH = ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]  # what launchd gives; restic needs `security`
STATES = ("OK", "PARTIAL", "FAILED")
MAX_COPY_BYTES = 5 * 1024 * 1024

# Settings copy: what to take from ~/.claude, and the name patterns that are never copied.
COPY_FILES = ["CLAUDE.md", "settings.json", "keybindings.json",
              "plugins/installed_plugins.json", "plugins/known_marketplaces.json"]
COPY_DIRS = ["skills", "agents", "commands", "scheduled-tasks"]
SECRET_NAMES = ["*credential*", "*token*", "*secret*", "*password*", "*passwd*", "*apikey*", "*api_key*",
                "*api-key*", ".env", ".env.*", "*.env", "*.key", "*.pem", "*.p12", "*.pfx", "*.keychain*",
                "id_rsa*", "id_ed25519*", "id_ecdsa*", "*.netrc", ".npmrc", ".pypirc", "auth.json", "*oauth*",
                "*cookie*", "*session*.json"]
SECRET_KEY = re.compile(r"(key$|_key|apikey|pat$|auth|webhook|dsn|_url$|token|secret|passw|credential|cookie"
                        r"|oauth|bearer|private)", re.I)
DROP_WHOLE = {"env", "headers"}  # every value under these goes, whatever its name
URL_USERINFO = re.compile(r"[a-z][a-z0-9+.-]*://[^/\s@]+@", re.I)
URL_QUERY_KEY = re.compile(r"[?&#](key|api[_-]?key|apikey|token|access[_-]?token|auth|sig|signature|secret|"
                           r"password|pass|pwd|code|client[_-]?secret)=", re.I)
REMOVED = "<removed by safety-net>"
HIDDEN_LINE = "<line removed by safety-net: it looked like a secret>"
# A memory note may be about these ("token rotation"); any other file with such a name is left out.
NOTE_SUBJECTS = ["*token*", "*cookie*", "*oauth*"]
MARKER = ".safety-net-settings-copy"


# ---------- config ----------

def config_format(text):
    m = re.search(r"^Format:\s*(\d+)\s*$", text or "", re.M)
    return int(m.group(1)) if m else 0


def field(text, key):
    m = re.search(r"^- " + re.escape(key) + r":\s*(.*?)\s*$", text or "", re.M)
    return m.group(1) if m else None


def _section(text, heading):
    m = re.search(r"^## " + re.escape(heading) + r"\s*$(.*?)(?=^## |\Z)", text or "", re.M | re.S)
    return m.group(1) if m else None


def _items(text, heading):
    return [l[2:].strip() for l in (_section(text, heading) or "").splitlines() if l.startswith("- ")]


def folders(text):
    return _items(text, "Folders")


def excludes(text):
    return _items(text, "Excludes")


def keep(raw):
    """'daily 7, weekly 4, monthly 12' -> [('daily', 7), ...], None when unreadable."""
    out = []
    for part in (raw or "").split(","):
        m = re.fullmatch(r"\s*(hourly|daily|weekly|monthly|yearly)\s+(\d{1,3})\s*", part)
        if not m or int(m.group(2)) < 1:
            return None
        out.append((m.group(1), int(m.group(2))))
    return out or None


def hhmm(raw):
    m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", (raw or "").strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def _day(word):
    match = [d for d in DAYS if len(word) >= 3 and d.startswith(word)]
    return DAYS.index(match[0]) if len(match) == 1 else None


def _month(word):
    match = [m for m in MONTHS if len(word) >= 3 and m.startswith(word)]
    return MONTHS.index(match[0]) + 1 if len(match) == 1 else None


def drill_schedule(raw):
    """'off' -> ('off',); 'monthly 1' -> ('monthly-day', 1) (1-28); 'monthly first sunday' -> ('monthly-first', 6).
    A monthly schedule may end with 'in <month>, <month>': then the months come third, as a sorted tuple
    ('monthly 1 in june, december' -> ('monthly-day', 1, (6, 12)))."""
    text = (raw or "").strip().lower()
    m = re.fullmatch(r"(monthly .*?)\s+in\s+(.*)", text)
    if m:
        base = drill_schedule(m.group(1))
        months = set()
        for part in m.group(2).split(","):
            words = part.split()
            n = _month(words[0]) if len(words) == 1 else None
            if n is None:
                return None
            months.add(n)
        if not base or base[0] == "off" or not months:
            return None
        return base + (tuple(sorted(months)),)
    words = text.split()
    if words == ["off"]:
        return ("off",)
    if len(words) == 2 and words[0] == "monthly" and re.fullmatch(r"\d{1,2}", words[1]):
        n = int(words[1])
        return ("monthly-day", n) if 1 <= n <= 28 else None
    if len(words) == 3 and words[:2] == ["monthly", "first"]:
        d = _day(words[2])
        return None if d is None else ("monthly-first", d)
    return None


def _prev_month(d):
    return (d.replace(day=1) - dt.timedelta(days=1)).replace(day=1)


def _first_weekday(month_start, wd):
    return month_start + dt.timedelta(days=(wd - month_start.weekday()) % 7)


def drill_slot(sched, today):
    """The latest drill day on or before today, in one of the schedule's months when it names any; None when
    off or unreadable."""
    if not sched or sched[0] == "off":
        return None
    months = sched[2] if len(sched) > 2 else None
    month = today.replace(day=1)
    for _ in range(25):
        if sched[0] == "monthly-day":
            s = month.replace(day=sched[1])
        else:
            s = _first_weekday(month, sched[1])
        if s <= today and (months is None or s.month in months):
            return s
        month = _prev_month(month)
    return None


def remote_options(text):
    """{option: number} from '- Remote options:', {} when there's no line or it can't be read."""
    return _remote_options(field(text, "Remote options")) or {}


def _remote_options(raw):
    """{option: number}, {} for no line, None when unreadable (unknown option, out of range, or twice)."""
    if raw is None or not raw.strip():
        return {}
    out = {}
    for part in raw.split(","):
        m = re.fullmatch(r"\s*([a-z ]+?)\s+(\d{1,5})\s*", part.lower())
        if not m or m.group(1) not in REMOTE_OPTIONS or m.group(1) in out:
            return None
        low, high = REMOTE_OPTIONS[m.group(1)]
        if not low <= int(m.group(2)) <= high:
            return None
        out[m.group(1)] = int(m.group(2))
    return out


def rclone_args(text):
    """restic's '-o rclone.args=...' value when the config limits rclone, else None (restic's default holds)."""
    opts = remote_options(text)
    extra = ""
    if "requests per second" in opts:
        extra += " --tpslimit %d --tpslimit-burst %d" % (opts["requests per second"], opts["requests per second"])
    if "drive pacer" in opts:
        extra += " --drive-pacer-min-sleep %dms" % opts["drive pacer"]
    return "rclone.args=" + RCLONE_DEFAULT + extra if extra else None


def restic_args(text, restic, rest):
    """[restic, (-o rclone.args=... when set), *rest]: every restic command goes through here."""
    extra = rclone_args(text)
    return [restic] + (["-o", extra] if extra else []) + list(rest)


def forget_tags(text):
    """Other tags whose snapshots follow the same keep policy (an older backup in the same repository)."""
    raw = field(text, "Also forget tags")
    if not raw or raw.strip().lower() == "none":
        return []
    return [t.strip() for t in raw.split(",") if t.strip()]


def alert_after(text):
    """Failed nights in a row before one alert through hq's notify script; None when off or missing."""
    raw = (field(text, "Alert after") or "").strip().lower()
    return int(raw) if re.fullmatch(r"\d{1,2}", raw) and 1 <= int(raw) <= 30 else None


def _brief_rel(raw):
    """A relative path inside the Brief (no leading /, no ~, no '..'), or None."""
    raw = (raw or "").strip()
    if not raw or raw.startswith(("/", "~")) or "\\" in raw:
        return None
    if any(p in ("", ".", "..") for p in raw.split("/")):
        return None
    return raw if re.fullmatch(r"[A-Za-z0-9._/-]+", raw) else None


# Built from parts so this file itself holds no key-shaped string.
_KEY_PREFIXES = "|".join(["gh[pousr]_", "github_pat_", "sk-", "sk_live_", "rk_live_", "xox[abposr]-", "AKIA",
                          "AIza", "npm_", "glpat-"])
KEY_BLOCK = re.compile("-----BEGIN " + "[A-Z ]*" + "PRIVATE " + "KEY-----")
SECRET_TEXT = [re.compile(r"(api[_-]?key|token|password|secret)\s*[:=]\s*\S{6,}", re.I),
               re.compile(r"\b(%s)[A-Za-z0-9_-]{16,}" % _KEY_PREFIXES)]
SECRET_LINE = re.compile(r"\b[A-Za-z0-9_-]*(key|pat|auth|token|secret|passw|dsn|webhook)[A-Za-z0-9_-]*"
                         r"\s*[:=]\s*['\"]?[A-Za-z0-9_./+=-]{12,}", re.I)


def _looks_secret(text):
    return any(p.search(text or "") for p in SECRET_TEXT + [KEY_BLOCK])


def text_has_secret(text):
    """A copied text file is left out when this is true: key-shaped values, NAME_KEY=value lines, private key
    blocks, or a URL that carries a password or a key."""
    return _looks_secret(text) or any(p.search(text or "") for p in (SECRET_LINE, URL_USERINFO, URL_QUERY_KEY))


def hide_secret_lines(text):
    """(text, lines hidden): every line that touches something text_has_secret finds is replaced whole. None when the
    note can't be made safe that way (a private key block): it is then left out."""
    if KEY_BLOCK.search(text):
        return None, 0
    lines, hide = text.splitlines(True), set()
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    for p in SECRET_TEXT + [SECRET_LINE, URL_USERINFO, URL_QUERY_KEY]:
        for m in p.finditer(text):  # a match can run over a line end: "token:" with its value on the next line
            hide.update(range(bisect.bisect_right(starts, m.start()) - 1, bisect.bisect_right(starts, m.end() - 1)))
    out = "".join(HIDDEN_LINE + "\n" if n in hide else line for n, line in enumerate(lines))
    return (None, 0) if text_has_secret(out) else (out, len(hide))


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
    v = field(text, "Remote")
    if v and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", v):
        problems.append("Remote must be an rclone remote name: letters, numbers, - and _")
    v = field(text, "Remote folder")
    if v and _brief_rel(v) is None:
        problems.append("Remote folder must be a folder name like laptop-backup (no '..', no leading /)")
    v = field(text, "Password item")
    if v and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", v):
        problems.append("Password item must be a keychain item name: letters, numbers, ., - and _")
    v = field(text, "Time")
    if v and hhmm(v) is None:
        problems.append("Time must be HH:MM, like 02:30")
    v = field(text, "Max age")
    if v and not (re.fullmatch(r"\d{1,3}", v) and 1 <= int(v) <= 720):
        problems.append("Max age must be hours, 1 to 720")
    v = field(text, "Keep")
    if v and keep(v) is None:
        problems.append("Keep must look like: daily 7, weekly 4, monthly 12")
    v = field(text, "Settings copy")
    if v and v.lower() not in ("yes", "no"):
        problems.append("Settings copy must be yes or no")
    for key in ("Lost-laptop page", "Portability page", "Drill log"):
        v = field(text, key)
        if v and _brief_rel(v) is None:
            problems.append("%s must be a path inside the Brief, like docs/portability.md" % key)
    v = field(text, "Drill")
    if v and drill_schedule(v) is None:
        problems.append("Drill must be off, monthly <1-28> or monthly first <day>, and may end with "
                        "'in <month>, <month>'")
    if _remote_options(field(text, "Remote options")) is None:
        problems.append("Remote options must look like: pack size 64, requests per second 4, drive pacer 250 "
                        "(each at most once; pack size 4-128, requests 1-100, pacer 1-10000 ms)")
    v = field(text, "Alert after")
    if v is not None and v.strip().lower() != "off" and alert_after(text) is None:
        problems.append("Alert after must be off or a number of failed nights, 1 to 30")
    for t in forget_tags(text):
        if not TAG_NAME.fullmatch(t):
            problems.append("Also forget tags: '%s' must be a restic tag: letters, numbers, ., - and _" % t)
    if _section(text, "Folders") is None:
        problems.append("no '## Folders' heading")
    elif not folders(text):
        problems.append("Folders: list at least one folder")
    for f in folders(text):
        if not (f == "~" or f.startswith("~/")) or any(p == ".." for p in f.split("/")):
            problems.append("Folders: '%s' must be inside your home folder, written as ~/<folder>" % f)
    if _section(text, "Excludes") is None:
        problems.append("no '## Excludes' heading (it may be empty)")
    for e in excludes(text):
        if len(e) > 200 or any(ord(c) < 32 for c in e):
            problems.append("Excludes: a pattern is too long or has a control character")
    if _looks_secret(text):
        problems.append("looks like it holds a secret; a config may name a keychain item, never hold the value")
    return problems


# ---------- paths ----------

def _inside(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return os.path.commonpath([path, root]) == root


def resolve_folders(text, home):
    """(paths to back up, missing count, refused count). A folder is refused when it resolves (symlinks
    followed) outside the home folder; a missing one is skipped and counted."""
    paths, missing, refused = [], 0, 0
    for f in folders(text):
        if not (f == "~" or f.startswith("~/")) or any(p == ".." for p in f.split("/")):
            refused += 1
            continue
        full = os.path.join(home, f[2:]) if f != "~" else home
        if not os.path.exists(full):
            missing += 1
            continue
        if not _inside(full, home):
            refused += 1
            continue
        real = os.path.realpath(full)
        if real not in paths:
            paths.append(real)
    return paths, missing, refused


def default_dirs(home):
    return {
        "state": os.path.join(home, ".local", "state", "brief-safety-net"),
        "share": os.path.join(home, ".local", "share", "brief-safety-net"),
        "log": os.path.join(home, "Library", "Logs", "brief-safety-net.log"),
        "agents": os.path.join(home, "Library", "LaunchAgents"),
        "claude": os.path.join(home, ".claude"),
    }


def repository(text):
    return "rclone:%s:%s" % (field(text, "Remote"), field(text, "Remote folder"))


def password_command(text):
    return "security find-generic-password -s %s -w" % field(text, "Password item")


def restic_env(text, base=None):
    env = dict(base if base is not None else os.environ)
    env["PATH"] = join_path((env.get("PATH") or "").split(os.pathsep))
    env["RESTIC_REPOSITORY"] = repository(text)
    env["RESTIC_PASSWORD_COMMAND"] = password_command(text)
    env.pop("RESTIC_PASSWORD", None)  # only the keychain, never a password in the environment
    pack = remote_options(text).get("pack size")
    if pack:
        env["RESTIC_PACK_SIZE"] = str(pack)
    return env


def join_path(dirs):
    """dirs, then the system folders, each once, in order."""
    out = []
    for d in list(dirs) + SYSTEM_PATH:
        if d and d not in out:
            out.append(d)
    return os.pathsep.join(out)


def tool_dirs(restic="restic"):
    """The folders restic and rclone are in, found now (setup runs with the person's full PATH), or None
    when either is missing. launchd starts jobs with only the system folders, so the plist carries these."""
    found = []
    for tool in (restic, "rclone"):
        path = tool if os.path.isabs(tool) else shutil.which(tool)
        if not path or not os.access(path, os.X_OK):
            return None
        found.append(os.path.dirname(path))
    return found


def backup_command(text, paths, restic="restic"):
    cmd = restic_args(text, restic, ["backup"] + list(paths))
    cmd += ["--exclude=" + e for e in excludes(text)]
    return cmd + ["--exclude-caches", "--one-file-system", "--tag", TAG]


def forget_command(text, restic="restic", merge=False):
    """Cleans up old snapshots by the Keep policy, our tag only. With merge (only once the old backup has
    stopped, see old_job_stopped), the 'Also forget tags' snapshots join ours in one group per host, so they age
    out as new ones arrive. Merging while the old job still runs would make keep-daily keep one snapshot a day
    across both jobs and delete the other job's every day."""
    cmd = restic_args(text, restic, ["forget", "--tag", TAG])
    others = also_tags(text) if merge else []
    for t in others:
        cmd += ["--tag", t]
    if others:
        cmd += ["--group-by", "host"]
    for kind, n in keep(field(text, "Keep")) or []:
        cmd += ["--keep-%s" % kind, str(n)]
    return cmd + ["--prune"]


def also_tags(text):
    """The valid 'Also forget tags', without our own."""
    return [t for t in forget_tags(text) if TAG_NAME.fullmatch(t) and t != TAG]


def snapshots_command(text, restic="restic"):
    """Lists our snapshots and the older tags' ones as JSON, to see whether the old backup has stopped."""
    cmd = restic_args(text, restic, ["snapshots", "--json", "--tag", TAG])
    for t in also_tags(text):
        cmd += ["--tag", t]
    return cmd


RESTIC_TIME = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:\d\d)")


def _snapshot_time(raw):
    m = RESTIC_TIME.fullmatch(raw) if isinstance(raw, str) else None
    if not m:
        return None
    frac = (m.group(2) or "")[:6].ljust(6, "0")
    zone = "+00:00" if m.group(3) == "Z" else m.group(3)
    try:
        return dt.datetime.fromisoformat("%s.%s%s" % (m.group(1), frac, zone))
    except ValueError:
        return None


def oldest_ours(snapshots_json):
    """The date (YYYY-MM-DD, in the snapshot's own time zone) of our oldest snapshot, or None."""
    try:
        snaps = json.loads(snapshots_json)
    except (TypeError, ValueError):
        return None
    times = [_snapshot_time(x.get("time")) for x in snaps if isinstance(x, dict)
             and isinstance(x.get("tags"), list) and TAG in x["tags"]] if isinstance(snaps, list) else []
    times = [t for t in times if t is not None]
    return min(times).date().isoformat() if times else None


STOPPED_AFTER = dt.timedelta(days=3)  # nights the old job must skip while safety-net runs


def old_job_stopped(snapshots_json, others, now):
    """True only when the old backup has clearly stopped: we have at least 2 snapshots of our own, and the
    newest snapshot with one of the other tags is at least 3 days older than both our newest snapshot and now,
    so safety-net kept running for 3 nights the old job skipped. Comparing with our oldest snapshot is not
    enough: on the first run that is the snapshot just made, and every old snapshot (last night's too) is
    older. Anything unreadable counts as still running (nothing is merged)."""
    try:
        snaps = json.loads(snapshots_json)
    except (TypeError, ValueError):
        return False
    if not isinstance(snaps, list):
        return False
    ours, theirs = [], []
    for snap in snaps:
        tags = snap.get("tags") if isinstance(snap, dict) else None
        if not isinstance(tags, list):
            return False
        mine, old = TAG in tags, any(t in tags for t in others)
        if not (mine or old):
            continue
        when = _snapshot_time(snap.get("time"))
        if when is None:
            return False
        (ours if mine else theirs).append(when)
    if len(ours) < 2:
        return False
    if not theirs:
        return True
    if now.tzinfo is None:
        now = now.astimezone()
    newest_old = max(theirs)
    return newest_old <= max(ours) - STOPPED_AFTER and newest_old <= now - STOPPED_AFTER


# ---------- settings copy ----------

def secret_name(name):
    low = name.lower()
    return any(fnmatch.fnmatch(low, p) for p in SECRET_NAMES)


def strip_secrets(data):
    """A JSON value with every env and headers object dropped whole, every key whose name looks secret removed,
    and every string holding a URL with a password or a key replaced, at any depth."""
    if isinstance(data, dict):
        return {k: strip_secrets(v) for k, v in data.items()
                if str(k).lower() not in DROP_WHOLE and not SECRET_KEY.search(str(k))}
    if isinstance(data, list):
        return [strip_secrets(v) for v in data]
    if isinstance(data, str) and (URL_USERINFO.search(data) or URL_QUERY_KEY.search(data)):
        return REMOVED
    return data


def _private_dirs(path, top):
    """Makes every folder from top down to path, each 0700."""
    rel = os.path.relpath(path, top)
    cur = top
    for part in ([] if rel == "." else rel.split(os.sep)):
        cur = os.path.join(cur, part)
        if not os.path.isdir(cur):
            os.mkdir(cur, 0o700)
        os.chmod(cur, 0o700)


def _write_private(dst, data):
    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(dst, 0o600)


def _copy_one(src, dst, top):
    """Copies one regular file (never a symlink) into a 0700 folder as 0600. JSON files lose their secrets;
    a Markdown note loses only the lines that look like one; other files are left out whole when their text holds
    one. Returns the number of lines hidden (0: copied as it is), or None when left out."""
    if os.path.islink(src) or not os.path.isfile(src) or os.path.getsize(src) > MAX_COPY_BYTES:
        return None
    try:
        with open(src, "rb") as f:
            raw = f.read()
    except OSError:
        return None
    hidden = 0
    if src.endswith(".json"):
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:
            return None
        out = (json.dumps(strip_secrets(data), indent=1, sort_keys=True) + "\n").encode("utf-8")
        if text_has_secret(out.decode("utf-8")):
            return None
    elif src.lower().endswith(".md"):
        text, hidden = hide_secret_lines(raw.decode("utf-8", "replace"))
        if text is None:
            return None
        out = text.encode("utf-8") if hidden else raw
    else:
        if text_has_secret(raw.decode("utf-8", "replace")):
            return None
        out = raw
    _private_dirs(os.path.dirname(dst), top)
    _write_private(dst, out)
    return hidden


def _left_out_by_name(rel):
    """True when a part of the path is named like a secret. A Markdown note right in a project's memory folder may be
    named after a subject like tokens or cookies: its lines are still checked."""
    parts = rel.split(os.sep)
    if len(parts) == 4 and parts[0] == "projects" and parts[2] == "memory" and parts[3].lower().endswith(".md"):
        name = parts.pop().lower()
        if any(fnmatch.fnmatch(name, p) for p in SECRET_NAMES if p not in NOTE_SUBJECTS):
            return True
    return any(secret_name(p) for p in parts)


def _walk(root):
    """Regular files under root, not following symlinked folders, skipping secret-named parts."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if not secret_name(d) and not os.path.islink(os.path.join(dirpath, d))]
        for fn in filenames:
            yield os.path.join(dirpath, fn)


def settings_copy(claude, dest):
    """Rebuilds dest (0700, files 0600) from ~/.claude. Returns (copied, left out, what was left out: names
    relative to ~/.claude, and "<n> lines of <name>" for a note that lost lines; never contents). Refuses to clear
    a dest folder it didn't make."""
    if os.path.lexists(dest):
        if os.path.islink(dest) or not os.path.isfile(os.path.join(dest, MARKER)):
            raise ValueError("the settings copy folder exists and wasn't made by safety-net; not touching it")
        shutil.rmtree(dest)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    os.mkdir(dest, 0o700)
    os.chmod(dest, 0o700)
    _write_private(os.path.join(dest, MARKER),
                   b"Made by safety-net. Rebuilt on every backup; anything that looks secret is left out.\n")
    copied = skipped = 0
    left_out = []
    claude_real = os.path.realpath(claude)
    candidates = [os.path.join(claude, p) for p in COPY_FILES]
    for d in COPY_DIRS:
        full = os.path.join(claude, d)
        if os.path.isdir(full) and not os.path.islink(full):
            candidates += list(_walk(full))
    projects = os.path.join(claude, "projects")
    if os.path.isdir(projects) and not os.path.islink(projects):
        for p in sorted(os.listdir(projects)):
            mem = os.path.join(projects, p, "memory")
            if os.path.isdir(mem) and not os.path.islink(mem):
                candidates += list(_walk(mem))
    for src in candidates:
        if not os.path.lexists(src):
            continue
        rel = os.path.relpath(src, claude)
        if _left_out_by_name(rel) or not _inside(src, claude_real):
            skipped += 1
            left_out.append(rel)
            continue
        hidden = _copy_one(src, os.path.join(dest, rel), dest)
        if hidden is None:
            skipped += 1
            left_out.append(rel)
        else:
            copied += 1
            if hidden:
                left_out.append("%d line%s of %s" % (hidden, "" if hidden == 1 else "s", rel))
    return copied, skipped, left_out


# ---------- status ----------

def status_line(when, state, code, last_ok, **extra):
    parts = [when.strftime("%Y-%m-%dT%H:%M"), state, "exit=%d" % code,
             "last-ok=%s" % (last_ok.strftime("%Y-%m-%dT%H:%M") if last_ok else "none")]
    parts += ["%s=%s" % (k, v) for k, v in sorted(extra.items()) if v not in (0, None, "")]
    return " ".join(parts)


def parse_status(line):
    """{'when', 'state', 'exit', 'last-ok', and any extra key=value}, or None when unreadable."""
    words = (line or "").strip().split()
    if len(words) < 4 or words[1] not in STATES:
        return None
    try:
        out = {"when": dt.datetime.strptime(words[0], "%Y-%m-%dT%H:%M"), "state": words[1]}
    except ValueError:
        return None
    for w in words[2:]:
        k, sep, v = w.partition("=")
        if not sep:
            return None
        out[k] = v
    try:
        out["exit"] = int(out.get("exit", ""))
        out["last-ok"] = None if out.get("last-ok") in (None, "none") else \
            dt.datetime.strptime(out["last-ok"], "%Y-%m-%dT%H:%M")
    except ValueError:
        return None
    return out


def _file_hash(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


OVERLAP_DAYS = 14  # the old backup may keep running this long after our first snapshot, as a planned overlap


def overlap_day(st, now):
    """Which day of the planned overlap this is (1 = the day of our oldest snapshot), or None when it is over or
    the start date is missing or unreadable."""
    try:
        since = dt.date.fromisoformat(st.get("old-since", ""))
    except ValueError:
        return None
    day = (now.date() - since).days + 1
    return day if 1 <= day <= OVERLAP_DAYS else None


def notes(status_text, now):
    """[plain notes] from the last status line: things to know that aren't problems."""
    st = parse_status(((status_text or "").strip().splitlines() or [""])[-1])
    day = overlap_day(st, now) if st and st.get("old-backup") == "running" else None
    if day:
        return ["old backup still running (day %d of a %d-day overlap); its snapshots are kept until it stops"
                % (day, OVERLAP_DAYS)]
    return []


def health(text, status_text, now, plist_exists=True, copy_hash=None, own_hash=None):
    """[problem lines] for the backup; [] means OK."""
    out = []
    if not plist_exists:
        out.append("the nightly backup isn't scheduled: run /safety-net:setup")
    if copy_hash is not None and own_hash is not None and copy_hash != own_hash:
        out.append("the nightly script is an older copy than the installed plugin: run /safety-net:setup to refresh it")
    if not (status_text or "").strip():
        out.append("no backup has run yet")
        return out
    st = parse_status(status_text.strip().splitlines()[-1])
    if st is None:
        out.append("the status file can't be read; the next backup rewrites it")
        return out
    raw = field(text, "Max age") or ""
    max_age = int(raw) if re.fullmatch(r"\d{1,3}", raw) else 30
    if st["last-ok"] is None:
        out.append("no good backup yet")
    else:
        hours = int((now - st["last-ok"]).total_seconds() // 3600)
        if hours > max_age:
            out.append("last good backup %d hours ago (limit %d)" % (hours, max_age))
    if st["state"] == "FAILED":
        out.append("last backup failed (exit %d, %s); details in the log" % (st["exit"], st.get("reason", "restic")))
        if re.fullmatch(r"\d+", st.get("fails", "")) and int(st["fails"]) >= 2:
            out.append("the backup failed %s nights in a row" % st["fails"])
    if st.get("denied", "0") != "0":
        out.append("%s files or folders could not be read (permission denied): restic may have lost Full Disk "
                   "Access" % st["denied"])
    elif st["state"] == "PARTIAL" and st.get("refused", "0") == "0":
        out.append("some files could not be read; details in the log")
    if st.get("refused", "0") != "0":
        out.append("%s folders were refused: they lead outside your home folder" % st["refused"])
    if st.get("missing", "0") != "0":
        out.append("%s folders in your config don't exist" % st["missing"])
    if st.get("old-backup") == "running" and overlap_day(st, now) is None:
        out.append("old backup still running after %d days; unload it so old snapshots get managed" % OVERLAP_DAYS)
    elif st.get("old-backup") == "unchecked":
        out.append("couldn't list the snapshots to see whether the old backup stopped; its snapshots are kept")
    if st.get("prune") == "failed":
        out.append("old snapshots weren't cleaned up; the backup itself is fine")
    if st.get("settings") == "failed":
        out.append("the settings copy failed; the folders were still backed up")
    return out


# ---------- backup run ----------

def _run(cmd, env, log):
    """Runs cmd, appends its output to the log, returns (exit code, output text)."""
    try:
        p = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=6 * 3600)
        out = p.stdout.decode("utf-8", "replace")
        code = p.returncode
    except (OSError, subprocess.TimeoutExpired) as e:
        out, code = "could not run %s: %s\n" % (os.path.basename(cmd[0]), type(e).__name__), 127
    log.write(out)
    log.flush()
    return code, out


def _capture(cmd, env, log):
    """Runs cmd and returns (exit code, its standard output); only the exit code goes to the log."""
    try:
        p = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3600)
        out, code = p.stdout.decode("utf-8", "replace"), p.returncode
    except (OSError, subprocess.TimeoutExpired):
        out, code = "", 127
    log.write("snapshots: exit %d\n" % code)
    return code, out


def _write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _read(path):
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return f.read()
    except (OSError, TypeError):
        return ""


def hq_notify(claude):
    """The installed hq plugin's notify script, or None: no hq, or a script that resolves outside hq's own
    folder (symlinks followed). Found the way Morning and hq find plugin files."""
    try:
        with open(os.path.join(claude, "plugins", "installed_plugins.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    plugins = data.get("plugins", data) if isinstance(data, dict) else None
    if not isinstance(plugins, dict):
        return None
    for key in sorted(plugins, key=str):
        if str(key).split("@")[0].lower() != "hq":
            continue
        installs = plugins[key]
        for inst in installs if isinstance(installs, list) else [installs]:
            root = inst.get("installPath") if isinstance(inst, dict) else None
            if not isinstance(root, str) or not root:
                continue
            script = os.path.realpath(os.path.join(root, "scripts", "notify.sh"))
            if _inside(script, root) and os.path.isfile(script):
                return script
    return None


def send_alert(claude, text, log):
    """Runs hq's notify script with one line. Returns sent, no-token, failed or no-hq. The token stays in the
    person's keychain: the script reads it itself, and it never passes through here."""
    script = hq_notify(claude)
    if script is None:
        return "no-hq"
    try:
        p = subprocess.run(["/bin/sh", script, text], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        out = p.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    result = "sent" if out.startswith("sent") else "no-token" if out.startswith("no-token") else "failed"
    log.write("alert: %s\n" % result)
    return result


def _finish(text, dirs, now, state, code, last_ok, old, log, **extra):
    """The status line for this night, with the count of failed nights in a row; sends the alert when the
    count reaches 'Alert after', and once a week after that while it keeps failing."""
    if state == "FAILED":
        prev = 0
        if old and old["state"] == "FAILED":  # a failed night from before this count started counts as one
            raw = old.get("fails", "")
            prev = int(raw) if re.fullmatch(r"\d{1,5}", raw) else 1
        fails = prev + 1
        extra["fails"] = fails
        limit = alert_after(text)
        if limit and fails >= limit and (fails - limit) % ALERT_EVERY == 0:
            msg = ("safety-net: the nightly backup failed %d nights in a row (exit %d). The log is "
                   "~/Library/Logs/brief-safety-net.log. Reply in the Claude app." % (fails, code))
            extra["alert"] = send_alert(dirs["claude"], msg, log)
    return status_line(now, state, code, last_ok, **extra)


def run_backup(text, home, dirs, restic="restic", now=None, base_env=None):
    """The nightly run. Returns the status line it wrote."""
    now = now or dt.datetime.now()
    status_path = os.path.join(dirs["state"], "status")
    old = parse_status((_read(status_path).strip().splitlines() or [""])[-1])
    last_ok = old["last-ok"] if old else None
    os.makedirs(os.path.dirname(dirs["log"]), exist_ok=True)
    with open(dirs["log"], "a", encoding="utf-8") as log:
        log.write("=== %s backup start\n" % now.strftime("%Y-%m-%d %H:%M"))
        problems = check(text)
        if problems:
            log.write("config problems: %d (run check-config)\n" % len(problems))
            line = _finish(text, dirs, now, "FAILED", 2, last_ok, old, log, reason="config")
            _write(status_path, line + "\n")
            return line
        paths, missing, refused = resolve_folders(text, home)
        extra = {"missing": missing, "refused": refused}
        if (field(text, "Settings copy") or "").lower() == "yes":
            dest = os.path.join(dirs["share"], "settings-copy")
            try:
                copied, skipped, left_out = settings_copy(dirs["claude"], dest)
                log.write("settings copy: %d files, %d left out\n" % (copied, skipped))
                for name in left_out:
                    log.write("  left out: %s\n" % name)
                if dest not in paths:
                    paths.append(dest)
            except (OSError, ValueError) as e:
                log.write("settings copy failed: %s\n" % e)
                extra["settings"] = "failed"
        if not paths:
            line = _finish(text, dirs, now, "FAILED", 2, last_ok, old, log, reason="no-folders", **extra)
            _write(status_path, line + "\n")
            return line
        env = restic_env(text, base_env)
        code, out = _run(backup_command(text, paths, restic), env, log)
        denied = len(re.findall(r"operation not permitted|permission denied", out, re.I))
        if code in (0, 3):
            last_ok = now
            merge = False
            others = also_tags(text)
            if others:
                scode, listing = _capture(snapshots_command(text, restic), env, log)
                if scode != 0:
                    extra["old-backup"] = "unchecked"
                elif old_job_stopped(listing, others, now):
                    merge = True
                else:
                    extra["old-backup"] = "running"
                    extra["old-since"] = oldest_ours(listing)
                    log.write("old backup still running; its snapshots are kept until it stops\n")
            pcode, _ = _run(forget_command(text, restic, merge), env, log)
            if pcode != 0:
                extra["prune"] = "failed"
            state = "OK" if code == 0 and not refused and not denied else "PARTIAL"
            line = status_line(now, state, code, last_ok, denied=denied, **extra)
        else:
            line = _finish(text, dirs, now, "FAILED", code, last_ok, old, log, reason="restic", denied=denied, **extra)
        log.write("=== %s backup done: %s\n" % (dt.datetime.now().strftime("%Y-%m-%d %H:%M"), line))
    _write(status_path, line + "\n")
    return line


# ---------- drill ----------

def last_drill(log_text):
    dates = []
    for m in re.finditer(r"^- (\d{4}-\d{2}-\d{2})\b", log_text or "", re.M):
        try:
            dates.append(dt.date.fromisoformat(m.group(1)))
        except ValueError:
            pass
    return max(dates) if dates else None


def drill_due(text, log_text, today):
    """(slot, days late) when the drill is due, else None. A drill dated in the future counts as never."""
    s = drill_slot(drill_schedule(field(text, "Drill")), today)
    if s is None:
        return None
    last = last_drill(log_text)
    if last is not None and s <= last <= today:
        return None
    return s, (today - s).days


def brief_file(brief, rel):
    """Full path of a file inside the Brief, or None when it would land outside (symlinks included)."""
    rel = _brief_rel(rel)
    if rel is None or not os.path.isdir(brief):
        return None
    root = os.path.realpath(brief)
    want = os.path.join(root, rel)
    if os.path.realpath(want) != want:
        return None
    return want


# ---------- launchd ----------

def plist_data(text, python, script, config, log, path):
    hour, minute = hhmm(field(text, "Time"))
    return {
        "Label": LABEL,
        "EnvironmentVariables": {"PATH": path},
        "ProgramArguments": [python, "-I", script, "backup", "--config", config],
        "StartCalendarInterval": {"Hour": hour, "Minute": minute},
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "LowPriorityIO": True,
        "Nice": 10,
        "ProcessType": "Background",
    }


def plan(text, config, dirs, python="/usr/bin/python3", restic="restic"):
    """(files to write {path: bytes}, commands to run) for install, or None when restic or rclone is missing."""
    tools = tool_dirs(restic)
    if tools is None:
        return None
    script = os.path.join(dirs["share"], "safety_net.py")
    plist_path = os.path.join(dirs["agents"], LABEL + ".plist")
    with open(os.path.abspath(__file__), "rb") as f:
        me = f.read()
    data = plistlib.dumps(plist_data(text, python, script, os.path.realpath(config), dirs["log"], join_path(tools)))
    uid = os.getuid()
    cmds = [["launchctl", "bootout", "gui/%d/%s" % (uid, LABEL)],
            ["launchctl", "bootstrap", "gui/%d" % uid, plist_path]]
    return {script: me, plist_path: data}, cmds


def _home_rel(path, home):
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path


def show_plan(files, cmds, home):
    lines = ["Will write:"]
    for path, data in files.items():
        if path.endswith(".plist"):
            lines.append("- %s:" % _home_rel(path, home))
            lines += ["    " + l for l in data.decode("utf-8").splitlines()]
        else:
            lines.append("- %s (a copy of this plugin's safety_net.py, %d bytes)" % (_home_rel(path, home), len(data)))
    lines.append("Will run (with --load):")
    lines += ["- " + " ".join(c) for c in cmds]
    return "\n".join(lines)


# ---------- CLI ----------

def _opt(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default


def main(argv, home=None, dirs=None, restic="restic"):
    home = os.path.realpath(home or os.path.expanduser("~"))
    dirs = dirs or default_dirs(home)
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    config = _opt(argv, "--config")
    text = _read(config) if config else ""

    if cmd == "check-config" and len(argv) == 3:
        problems = check(_read(argv[2]))
        print("OK" if not problems else "\n".join("PROBLEM: " + p for p in problems))
        return 1 if problems else 0
    if cmd == "backup" and config:
        if "--dry-run" in argv:
            problems = check(text)
            if problems:
                print("\n".join("PROBLEM: " + p for p in problems))
                return 1
            paths, missing, refused = resolve_folders(text, home)
            print("Repository: %s" % repository(text))
            if field(text, "Remote options"):
                print("Remote options: %s" % field(text, "Remote options"))
            print("Folders: %d (missing %d, refused %d)" % (len(paths), missing, refused))
            for p in paths:
                print("- " + _home_rel(p, home))
            if (field(text, "Settings copy") or "").lower() == "yes":
                print("- " + _home_rel(os.path.join(dirs["share"], "settings-copy"), home) + " (settings copy)")
            print("Command: " + " ".join(backup_command(text, [_home_rel(p, home) for p in paths], restic)))
            return 0
        line = run_backup(text, home, dirs, restic)
        print(line)
        return 0 if line.split()[1] == "OK" else 1
    if cmd == "settings-copy":
        dest = _opt(argv, "--dest", os.path.join(dirs["share"], "settings-copy"))
        if not _inside(dest, home):
            print("PROBLEM: --dest must be inside your home folder")
            return 2
        try:
            copied, skipped, left_out = settings_copy(dirs["claude"], dest)
        except (OSError, ValueError) as e:
            print("PROBLEM: %s" % e)
            return 2
        print("copied %d files, left out %d" % (copied, skipped))
        for name in left_out:
            print("left out: %s" % name)
        return 0
    if cmd == "check" and config:
        try:
            now = dt.datetime.strptime(_opt(argv, "--now"), "%Y-%m-%dT%H:%M") if _opt(argv, "--now") \
                else dt.datetime.now()
        except ValueError:
            print("PROBLEM: --now must be YYYY-MM-DDTHH:MM")
            return 2
        if not text.strip():
            print("PROBLEM: no safety-net settings at that path: run /safety-net:setup")
            return 1
        problems = ["your safety-net settings need a fix (%s): run /safety-net:setup" % p for p in check(text)]
        copy = os.path.join(dirs["share"], "safety_net.py")
        scheduled = os.path.isfile(os.path.join(dirs["agents"], LABEL + ".plist"))
        if scheduled and not os.path.isfile(copy):
            problems.append("the nightly script is missing, so the backup can't start: run /safety-net:setup")
        problems += health(text, _read(os.path.join(dirs["state"], "status")), now, scheduled,
                           _file_hash(copy), _file_hash(os.path.abspath(__file__)))
        if problems:
            print("\n".join("PROBLEM: " + p for p in problems))
        else:
            print("\n".join(["OK"] + ["NOTE: " + n for n in
                                       notes(_read(os.path.join(dirs["state"], "status")), now)]))
        return 1 if problems else 0
    if cmd in ("drill-due", "drill-record") and config and _opt(argv, "--brief"):
        try:
            today = dt.date.fromisoformat(_opt(argv, "--today")) if _opt(argv, "--today") else dt.date.today()
        except ValueError:
            print("PROBLEM: --today must be YYYY-MM-DD")
            return 2
        path = brief_file(_opt(argv, "--brief"), field(text, "Drill log"))
        if path is None:
            print("PROBLEM: the Drill log must be a file inside the Brief")
            return 2
        if cmd == "drill-due":
            d = drill_due(text, _read(path), today)
            if d:
                print("due %s late %d" % (d[0].isoformat(), d[1]))
            return 0
        result = " ".join((_opt(argv, "--result") or "").split())
        if not result:
            print("PROBLEM: --result needs one line")
            return 2
        old = _read(path) or "# Portability drills\n\nOne line per drill, newest last.\n\n"
        _write(path, old.rstrip("\n") + "\n- %s: %s\n" % (today.isoformat(), result[:300]))
        return 0
    if cmd in ("plan", "install") and config:
        problems = check(text)
        if problems:
            print("\n".join("PROBLEM: " + p for p in problems))
            return 1
        planned = plan(text, config, dirs, _opt(argv, "--python", "/usr/bin/python3"), restic)
        if planned is None:
            print("PROBLEM: restic or rclone isn't installed (brew install restic rclone), so there's nothing to schedule")
            return 1
        files, cmds = planned
        if cmd == "plan" or "--yes" not in argv:
            print(show_plan(files, cmds, home))
            print("Nothing written. Run install --yes only after the person's yes.")
            return 0
        for path, data in files.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "wb") as f:
                f.write(data)
            os.replace(path + ".tmp", path)
        print("written: " + ", ".join(_home_rel(p, home) for p in files))
        if "--load" in argv:
            subprocess.run(cmds[0], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            r = subprocess.run(cmds[1])
            print("loaded" if r.returncode == 0 else "PROBLEM: launchctl bootstrap failed (exit %d)" % r.returncode)
            return 0 if r.returncode == 0 else 1
        return 0
    if cmd == "uninstall":
        plist_path = os.path.join(dirs["agents"], LABEL + ".plist")
        script = os.path.join(dirs["share"], "safety_net.py")
        found = [p for p in (plist_path, script) if os.path.isfile(p)]
        if "--yes" not in argv:
            print("Will remove: " + (", ".join(_home_rel(p, home) for p in found) or "nothing (not installed)"))
            print("Keeps: the status file, the log, the settings copy and the backup on your remote.")
            return 0
        if "--unload" in argv:
            subprocess.run(["launchctl", "bootout", "gui/%d/%s" % (os.getuid(), LABEL)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for p in found:
            os.remove(p)
        print("removed: " + (", ".join(_home_rel(p, home) for p in found) or "nothing"))
        return 0
    if cmd == "restic-args" and config:
        for arg in restic_args(text, "", [])[1:]:
            print(arg)
        pack = remote_options(text).get("pack size")
        if pack:
            print("RESTIC_PACK_SIZE=%d" % pack)
        return 0
    if cmd == "init" and config:
        problems = check(text)
        if problems:
            print("\n".join("PROBLEM: " + p for p in problems))
            return 1
        r = subprocess.run(restic_args(text, restic, ["init"]), env=restic_env(text))
        return r.returncode
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
