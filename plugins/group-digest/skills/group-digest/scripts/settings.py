"""Where group-digest keeps a person's private data, and their settings from the Brief.

Nothing personal lives in the plugin. Every script takes its paths from here:

  data folder   GROUP_DIGEST_DATA, else the path saved in ~/.config/brief-group-digest/data-folder
                (written by `settings.py set-data`), else ~/.local/share/brief-group-digest.
                It must be inside the home folder and outside the plugin (and outside ~/.claude/plugins,
                which plugin updates replace), outside cloud-synced folders (~/Library/Mobile Documents,
                ~/Library/CloudStorage), and new, empty or already group-digest's (its .group-digest-data
                marker, or only the parts below). Inside it:
                  private/     config.json, reference faces, state, notices, outbox, wa-inbox (mode 700)
                  models/      the two face models (downloaded by setup.sh, hash-checked)
                  venv/        the Python env (setup.sh)
                  wa-profile/  the Chrome profile that holds the WhatsApp Web link
                  app/         a copy of these scripts for launchd (schedule.py install)

  config        config/group-digest.md in the person's Brief (format 1). `settings.py sync --config <file>`
                copies its groups, children, albums, calendar and times into private/config.json; the night
                jobs sync again by themselves when the file changed.

Commands (python3 is enough; standard library only):
  settings.py where                      print the data folder and its parts
  settings.py check-data <folder>        OK, or why the folder is refused
  settings.py set-data <folder>          save a different data folder (checked first, then made and marked)
  settings.py mark-data                  make the data folder and mark it as group-digest's (setup.sh)
  settings.py check-config <file>        OK, or one PROBLEM line per problem
  settings.py sync --config <file>       write the Brief settings into private/config.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ENV = "GROUP_DIGEST_DATA"
APP = "brief-group-digest"
MODES = ("photos", "notices")  # internal values, as config.json and the night read store them
# What config/group-digest.md may say for a group's mode, and the internal value each one means.
# "photos and notices" (a kids' group) reads the notices AND matches the photos; "notices" (a town or
# events group) reads text only and downloads nothing. "photos" is the old name of "photos and notices",
# still accepted so an older config keeps working (it never meant photos only).
MODE_NAMES = {"photos and notices": "photos", "photos": "photos", "notices": "notices"}
MAX_GROUPS = 10


DATA_MARKER = ".group-digest-data"   # written into a data folder group-digest set up
# what a group-digest data folder holds; a folder with anything else in it (and no marker) is someone's own
KNOWN_ENTRIES = {"private", "models", "venv", "wa-profile", "app", "app.new", DATA_MARKER, ".DS_Store"}
SYNCED = ("Library/Mobile Documents", "Library/CloudStorage")   # iCloud Drive, Dropbox, Google Drive, OneDrive


class SettingsError(Exception):
    pass


def home() -> Path:
    return Path(os.path.expanduser("~")).resolve()


def pointer_file() -> Path:
    return home() / ".config" / APP / "data-folder"


def default_data() -> Path:
    return home() / ".local" / "share" / APP


def plugin_root(start: Path | None = None) -> Path | None:
    """The plugin folder these scripts were loaded from (the one with .claude-plugin), if any."""
    p = (start or Path(__file__)).resolve()
    for d in [p, *p.parents]:
        if (d / ".claude-plugin").is_dir():
            return d
    return None


def check_data(folder: str | Path, plugin: Path | None = None) -> Path:
    """The data folder, resolved, or SettingsError saying why it is refused."""
    h = home()
    p = Path(os.path.expanduser(str(folder)))
    if not p.is_absolute():
        raise SettingsError("the data folder must be a full path")
    p = p.resolve()
    if p == h or not p.is_relative_to(h):
        raise SettingsError("the data folder must be inside your home folder (and not the home folder itself)")
    plugin = plugin if plugin is not None else plugin_root()
    if plugin is not None and p.is_relative_to(plugin.resolve()):
        raise SettingsError("the data folder can't be inside the plugin: plugin updates replace that folder")
    if p.is_relative_to(h / ".claude" / "plugins"):
        raise SettingsError("the data folder can't be inside ~/.claude/plugins: plugin updates replace it")
    here = Path(__file__).resolve().parent
    if p == here or p.is_relative_to(here):
        raise SettingsError("the data folder can't be the scripts' own folder")
    if any(p.is_relative_to(h / s) for s in SYNCED):
        raise SettingsError("the data folder can't be in a cloud-synced folder (iCloud Drive, Dropbox, Google "
                            "Drive...): it holds your children's reference faces")
    if p.is_dir() and not (p / DATA_MARKER).is_file():
        other = sorted(x.name for x in p.iterdir() if x.name not in KNOWN_ENTRIES)
        if other:
            raise SettingsError(f"the data folder already holds other things ({', '.join(other[:3])}"
                                f"{'...' if len(other) > 3 else ''}): pick an empty or new folder")
    elif p.exists() and not p.is_dir():
        raise SettingsError("the data folder is a file, not a folder")
    return p


def mark_data(p: Path) -> None:
    """Make the folder (mode 700) and mark it as a group-digest data folder."""
    p.mkdir(parents=True, exist_ok=True)
    os.chmod(p, 0o700)
    m = p / DATA_MARKER
    if not m.exists():
        m.write_text("group-digest data folder (reference faces, state, WhatsApp link). See settings.py.\n",
                     "utf-8")


def data_folder() -> Path:
    raw = os.environ.get(ENV)
    if not raw:
        try:
            raw = pointer_file().read_text("utf-8").strip()
        except OSError:
            raw = ""
    return check_data(raw or default_data())


def paths(data: Path | None = None) -> dict:
    d = data or data_folder()
    return {"data": d, "private": d / "private", "models": d / "models", "venv": d / "venv",
            "profile": d / "wa-profile", "app": d / "app",
            "log": home() / "Library" / "Logs" / f"{APP}.log"}


def secure_log(log: Path | None = None) -> Path:
    """The night jobs' log, made (or tightened) to mode 600: only this user can read it."""
    log = log or paths()["log"]
    log.parent.mkdir(parents=True, exist_ok=True)
    os.close(os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600))
    os.chmod(log, 0o600)
    return log


def time_zone(private: Path | None = None) -> str:
    """The person's time zone: "Time zone" in their config, else this Mac's own zone, else UTC."""
    try:
        cfg = json.loads(((private or paths()["private"]) / "config.json").read_text("utf-8"))
        if cfg.get("time_zone"):
            return cfg["time_zone"]
    except (OSError, ValueError, SettingsError):
        pass
    try:
        link = os.readlink("/etc/localtime")
        if "zoneinfo/" in link:
            return link.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    return "UTC"


def set_data(folder: str) -> Path:
    p = check_data(folder)
    mark_data(p)
    f = pointer_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(str(p) + "\n", "utf-8")
    return p


# ---------- config/group-digest.md (format 1) ----------

TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
KEYS = {
    "time zone": "time_zone", "calendar": "calendar_id",
    "reminder time": "reminder_time", "album run": "album_run", "night read": "night_read",
    "evening read": "evening_read",
    "night window": "night_window", "wake time": "wake_time", "auto upload": "auto_upload",
    "learn deletions": "learn_deletions", "board": "board", "board group": "board_group",
    "board check": "board_check", "known events": "known_events",
    "weekly plan": "weekly_plan",
    "what to wear": "what_to_wear", "weather place": "weather_place",
    "school days": "school_days", "school hours": "school_hours",
    "photos": "photos", "photos folder": "photos_folder",
}
# Where matched photos live (asked at setup). keep: moved to the photos folder, never deleted, not uploaded.
# both: uploaded, and the Mac copy moved to the photos folder. upload-then-delete: uploaded, and the Mac copy
# deleted 12 hours after Google confirmed it. A config without the line means keep: nothing is deleted.
PHOTOS = ("upload-then-delete", "keep", "both")
DEFAULT_PHOTOS = "keep"


def photos_mode(cfg: dict) -> str:
    return cfg.get("photos") if cfg.get("photos") in PHOTOS else DEFAULT_PHOTOS


def photos_folder(cfg: dict) -> Path:
    """The person's own folder for kept photos (default ~/Pictures/group-digest)."""
    raw = cfg.get("photos_folder") or ""
    p = Path(os.path.expanduser(raw)).resolve() if raw else home() / "Pictures" / "group-digest"
    if not p.is_absolute() or p == home() or not p.is_relative_to(home()):
        raise SettingsError("the photos folder must be inside your home folder (and not the home folder itself)")
    return p


# ---------- "What to wear" ----------

PLACE = re.compile(r"(?:^|[\s(])(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\)?$")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
HOURS = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)\s*-\s*([01]\d|2[0-3]):([0-5]\d)$")


def weather_place(text: str) -> tuple[float, float] | None:
    """The coordinates in "Springfield (39.80, -89.64)" or "39.80, -89.64", rounded to about a kilometre. The
    town's name alone is not enough: looking it up would mean sending it to somebody."""
    m = PLACE.search(text.strip())
    if not m:
        return None
    lat, lon = round(float(m.group(1)), 2), round(float(m.group(2)), 2)
    return (lat, lon) if abs(lat) <= 90 and abs(lon) <= 180 else None


def school_days(text: str, lang: str = "en") -> set[int]:
    """"Sunday-Friday" or "Monday, Wednesday" as date.weekday() numbers. Without a line: Sunday to Friday for a
    person who reads Hebrew, else Monday to Friday. Empty when the line can't be read."""
    if not text.strip():
        return {6, 0, 1, 2, 3, 4} if lang == "he" else {0, 1, 2, 3, 4}
    out: set[int] = set()
    for part in text.lower().split(","):
        ends = [x.strip() for x in part.split("-")]
        if len(ends) > 2 or any(x not in WEEKDAYS for x in ends):
            return set()
        a, b = WEEKDAYS.index(ends[0]), WEEKDAYS.index(ends[-1])
        out |= {(a + k) % 7 for k in range((b - a) % 7 + 1)}
    return out


def school_hours(text: str) -> tuple[int, int]:
    """(first hour, last hour) the child is out. 08:00-16:00 without a line."""
    m = HOURS.match(text.strip())
    if not m:
        return 8, 16
    return int(m.group(1)), min(int(m.group(3)) + (m.group(4) != "00"), 23)


def parse_config(text: str) -> dict:
    """The settings and the Groups section. Raises SettingsError on a format it doesn't know."""
    out: dict = {"groups": []}
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        m = re.match(r"^Format:\s*(\d+)$", line)
        if m:
            out["format"] = int(m.group(1))
            continue
        if not line.startswith("- "):
            continue
        item = line[2:].strip()
        if section == "groups":
            parts = [x.strip() for x in item.split("|")]
            g = {"name": parts[0]}
            for part in parts[1:]:
                k, _, v = part.partition(":")
                g[k.strip().lower()] = v.strip()
            if "mode" in g:  # case and extra spaces don't matter; an unknown value stays for problems()
                g["mode"] = MODE_NAMES.get(" ".join(g["mode"].lower().split()), g["mode"])
            out["groups"].append(g)
            continue
        k, _, v = item.partition(":")
        if k.strip().lower() == "data folder":
            out["data_folder_line"] = True  # not read from here: settings.py set-data picks the folder
        key = KEYS.get(k.strip().lower())
        if key:
            out[key] = v.strip()
    if out.get("format") != 1:
        raise SettingsError("config/group-digest.md needs 'Format: 1'")
    return out


def problems(cfg: dict) -> list[str]:
    bad = []
    for k in ("reminder_time", "album_run", "night_read", "evening_read", "wake_time", "board_check"):
        v = cfg.get(k)
        if v and v != "off" and not TIME.match(v):
            bad.append(f"{k.replace('_', ' ')} must be HH:MM or off")
    if cfg.get("board_check", "off") != "off" and not (cfg.get("board") and cfg.get("board_group")):
        bad.append("board check needs Board and Board group")
    if cfg.get("known_events") and cfg["known_events"] not in ("hide", "show"):
        bad.append("known events must be hide or show")
    if cfg.get("weekly_plan") and cfg["weekly_plan"] not in ("add", "ask"):
        bad.append("weekly plan must be add or ask")
    if cfg.get("what_to_wear") and cfg["what_to_wear"] not in ("on", "off"):
        bad.append("what to wear must be on or off")
    if cfg.get("weather_place") and not weather_place(cfg["weather_place"]):
        bad.append("weather place needs coordinates, like 'Springfield (39.80, -89.64)'")
    if cfg.get("school_days") and not school_days(cfg["school_days"]):
        bad.append("school days must be like 'Sunday-Friday' or 'Monday, Wednesday'")
    hours = HOURS.match(cfg.get("school_hours") or "")
    if cfg.get("school_hours") and not (hours and hours.group(1, 2) < hours.group(3, 4)):
        bad.append("school hours must be like 08:00-16:00")
    if cfg.get("what_to_wear") == "on":
        if not cfg.get("weather_place"):
            bad.append("what to wear needs Weather place")
        if not "12:00" <= (cfg.get("reminder_time") or "20:00") <= "23:00":
            bad.append("what to wear needs a Reminder time from 12:00 to 23:00")
        if not any(g.get("child") for g in cfg.get("groups", [])):
            bad.append("what to wear needs a group with a child")
    w = cfg.get("night_window")
    if w and not re.fullmatch(r"[0-7]", w):
        bad.append("night window must be 0 to 7 hours")
    for k in ("auto_upload", "learn_deletions"):
        if cfg.get(k) and cfg[k] not in ("yes", "no"):
            bad.append(f"{k.replace('_', ' ')} must be yes or no")
    if cfg.get("photos") and cfg["photos"] not in PHOTOS:
        bad.append("photos must be upload-then-delete, keep or both")
    elif cfg.get("auto_upload") == "yes" and photos_mode(cfg) == "keep":
        bad.append("auto upload: yes needs Photos: upload-then-delete or both (keep never uploads)")
    if cfg.get("photos_folder"):
        if not cfg["photos_folder"].startswith(("/", "~")):
            bad.append("the photos folder must be a full path")
        else:
            try:
                photos_folder(cfg)
            except SettingsError as e:
                bad.append(str(e))
    if cfg.get("data_folder_line"):
        bad.append("remove the 'Data folder' line: the data folder is set on the Mac with settings.py set-data")
    groups = cfg.get("groups", [])
    if not groups:
        bad.append("no groups under '## Groups'")
    names = [g["name"] for g in groups]
    if len(set(names)) != len(names):
        bad.append("two groups have the same name")
    wa = [g for g in groups if g.get("whatsapp")]
    if len(wa) > MAX_GROUPS:
        bad.append(f"at most {MAX_GROUPS} groups can be read in WhatsApp Web")
    evening = [g for g in groups if g.get("evening", "no") == "yes"]
    if cfg.get("evening_read", "off") != "off":
        if not evening:
            bad.append("evening read needs at least one group marked 'evening: yes'")
        if not all(g.get("whatsapp") for g in evening):
            bad.append("a group marked 'evening: yes' needs its 'whatsapp' title")
    for g in groups:
        if g.get("evening") and g["evening"] not in ("yes", "no"):
            bad.append(f"group {g['name']}: evening must be yes or no")
        if not g["name"]:
            bad.append("a group has no name")
        if g.get("mode", "photos") not in MODES:
            bad.append(f"group {g['name']}: mode must be 'photos and notices' or 'notices'")
        if g.get("mode", "photos") == "photos" and not g.get("child"):
            bad.append(f"group {g['name']}: a 'photos and notices' group needs a child")
    return bad


def slug(name: str) -> str:
    s = re.sub(r"[^\w]+", "-", name, flags=re.UNICODE).strip("-")
    return s[:60] or "group"


def to_local(cfg: dict, local: dict) -> dict:
    """private/config.json with the Brief's settings applied. The groups (children, people, albums, WhatsApp
    groups) are replaced as a whole; a setting the Brief leaves out keeps its local value; what only the Mac
    knows (thresholds, album ids, learned values) is kept."""
    out = dict(local)
    for k in ("children", "people", "albums", "wa_groups"):
        out[k] = {}
    for g in cfg["groups"]:
        s = slug(g["name"])
        kids = [x.strip() for x in g.get("child", "").split(",") if x.strip()]
        if kids:
            out["people"][s] = kids
            if len(kids) == 1:
                out["children"][s] = kids[0]
        if g.get("album"):
            out["albums"][s] = g["album"]
        if g.get("whatsapp"):
            out["wa_groups"][g["whatsapp"]] = {"group": g["name"], "mode": g.get("mode", "photos")}
            if g.get("evening") == "yes":
                out["wa_groups"][g["whatsapp"]]["evening"] = True
    for k in ("time_zone", "calendar_id", "reminder_time", "auto_upload", "learn_deletions", "board",
              "board_group", "photos", "photos_folder"):
        if cfg.get(k):  # the Brief wins when it says something; otherwise what the Mac has stays
            out[k] = cfg[k]
    out["board_check"] = cfg.get("board_check") or "off"  # no line means off, also after it was on
    out["evening_read"] = cfg.get("evening_read") or "off"  # the same: off unless the Brief turns it on
    out["weekly_plan"] = cfg.get("weekly_plan") or "ask"  # the same: no line means every reminder is asked
    out["what_to_wear"] = cfg.get("what_to_wear") or "off"  # the same: no line means off
    for k in ("weather_place", "school_days", "school_hours"):
        out[k] = cfg.get(k) or ""
    return out


def sync(config_file: Path, private: Path | None = None) -> dict:
    cfg = parse_config(config_file.read_text("utf-8"))
    bad = problems(cfg)
    if bad:
        raise SettingsError("; ".join(bad))
    private = private or paths()["private"]
    target = private / "config.json"
    try:
        local = json.loads(target.read_text("utf-8"))
    except (OSError, ValueError):
        local = {}
    out = to_local(cfg, local)
    out["brief_config"] = str(config_file.resolve())
    out["brief_config_mtime"] = config_file.stat().st_mtime
    private.mkdir(parents=True, exist_ok=True)
    os.chmod(private, 0o700)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(target)
    os.chmod(target, 0o600)
    return out


def sync_if_changed(private: Path | None = None) -> str:
    """For the night jobs: re-read the Brief config when it changed since the last sync."""
    private = private or paths()["private"]
    try:
        local = json.loads((private / "config.json").read_text("utf-8"))
    except (OSError, ValueError):
        return "no local config"
    f = Path(local.get("brief_config") or "")
    if not local.get("brief_config") or not f.is_file():
        return "no Brief config"
    if f.stat().st_mtime == local.get("brief_config_mtime"):
        return "unchanged"
    try:
        sync(f, private)
    except (SettingsError, OSError) as e:
        return f"not synced: {e}"
    return "synced"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="settings.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("where")
    p = sub.add_parser("check-data")
    p.add_argument("folder")
    p = sub.add_parser("set-data")
    p.add_argument("folder")
    sub.add_parser("mark-data")
    p = sub.add_parser("check-config")
    p.add_argument("file")
    p = sub.add_parser("sync")
    p.add_argument("--config", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "where":
            for k, v in paths().items():
                print(f"{k.upper()}={v}")
        elif a.cmd == "check-data":
            check_data(a.folder)
            print("OK")
        elif a.cmd == "mark-data":
            d = data_folder()
            mark_data(d)
            print(f"DATA={d}")
        elif a.cmd == "set-data":
            print(f"DATA={set_data(a.folder)}")
        elif a.cmd == "check-config":
            bad = problems(parse_config(Path(a.file).expanduser().read_text("utf-8")))
            for b in bad:
                print(f"PROBLEM: {b}")
            if not bad:
                print("OK")
            return 1 if bad else 0
        elif a.cmd == "sync":
            out = sync(Path(a.config).expanduser())
            print(f"SYNCED: {len(out['people'])} groups with children, {len(out['wa_groups'])} WhatsApp groups")
    except SettingsError as e:
        print(f"PROBLEM: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
