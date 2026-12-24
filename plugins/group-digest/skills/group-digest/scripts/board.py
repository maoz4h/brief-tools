"""The daily check of the kindergarten's board (a web page), run by a Claude session because its notices need
reading. This helper reads the board and keeps the bookkeeping: whether a check is due, what it logs, what
Morning hears.

  board.py start [--force]        prints CHECK with BOARD=, GROUP= and CHILD=, or OFF / DONE and why
  board.py read --out DIR         reads the board in a hidden Chrome (board_read.py) and writes albums.json,
                                  posts.json and words.json into DIR. Prints counts, or NOT_READ=<why>
  board.py photos --file F        F: a JSON list of album links found on the board. Runs auto.py on the
                                  Google Photos ones; its output (counts only) goes to the log. An album that
                                  fails, or albums waiting because Auto upload is no, become one line in Morning
  board.py posts --file F         F: the board's posts as board.js gives them, [[id, last edit]]. Prints which are new or
                                  edited since the last finished check (NEW: their ids). With --words W (words.json),
                                  the words of those posts alone go to new.json beside it
  board.py done --notices N       the check finished
  board.py failed --why WHY       it could not be read: sign-in, captcha, no-browser, no-access, config, error.
                                  Morning gets one line, not one more every day it keeps failing
  board.py health                 OK, OFF, NEVER, LATE or FAILED, for the heartbeat

The board's address and text are never logged. Times are this Mac's own.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from digest import CONFIG, STATE, die, load_json, private_dirs, save_json  # noqa: E402
import board_read  # noqa: E402
import notices  # noqa: E402
import settings  # noqa: E402

FILE = STATE / "board.json"   # last_ok, last_fail, why, posts, pending, albums_failed, albums_told
SHORT = re.compile(r"/[\w-]+")
SHARE = re.compile(r"(?:/u/\d+)?(/share/[\w-]+)")
KEY = re.compile(r"[\w-]+")
KEEP = 5000   # how many handled posts are remembered
WHY = {
    "sign-in": "it asks for a sign-in",
    "captcha": "it shows a security check",
    "no-browser": "the scheduled run had no browser",
    "no-access": "the page did not open",
    "config": "config/group-digest.md has a problem",
    "error": "something went wrong",
}
EARLY = timedelta(minutes=15)   # a scheduled run may start a little before its time
GRACE = timedelta(hours=3)      # how long after its time a check counts as missed


def log(msg: str) -> None:
    with open(settings.secure_log(), "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} BOARD: {msg}\n")


def off_reason(cfg: dict) -> str:
    if not settings.TIME.match(cfg.get("board_check") or ""):
        return "Board check is off"
    return "" if cfg.get("board") and cfg.get("board_group") else "it needs Board and Board group"


def due(at: str, now: datetime) -> datetime:
    """The latest time a check should have started."""
    h, m = map(int, at.split(":"))
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t <= now else t - timedelta(days=1)


def _when(state: dict, key: str) -> datetime:
    try:
        return datetime.fromisoformat(state[key])
    except (KeyError, TypeError, ValueError):
        return datetime.min


def is_done(state: dict, at: str, now: datetime) -> bool:
    return _when(state, "last_ok") >= due(at, now + EARLY) - EARLY


def health(cfg: dict, state: dict, now: datetime) -> str:
    if off_reason(cfg):
        return "OFF: " + off_reason(cfg)
    ok, fail = _when(state, "last_ok"), _when(state, "last_fail")
    last = max(ok, fail)
    if last == datetime.min:
        return "NEVER: no check has run yet"
    if last < due(cfg["board_check"], now - GRACE) - EARLY:
        return f"LATE: last check {last:%Y-%m-%d %H:%M}"
    if fail > ok:
        return f"FAILED: {state.get('why') if state.get('why') in WHY else 'error'}"
    return "OK"


def _save(**new) -> None:
    private_dirs()
    save_json(FILE, {**load_json(FILE, {}), **new})


def now_text() -> str:
    return datetime.now().isoformat(timespec="seconds")


def start(force: bool) -> None:
    synced = settings.sync_if_changed(CONFIG.parent)   # the person may have changed config/group-digest.md
    if synced.startswith("not synced"):
        failed("config")   # never go on with old settings, or call it "off"
        return
    cfg = load_json(CONFIG, {})
    reason = off_reason(cfg)
    if force and cfg.get("board") and cfg.get("board_group"):
        reason = ""   # asked for by the person: the daily time doesn't matter
    if reason:
        print("OFF: " + reason)
        return
    if not force and is_done(load_json(FILE, {}), cfg["board_check"], datetime.now()):
        print("DONE: already checked")
        return
    s = settings.slug(cfg["board_group"])
    print(f"CHECK\nBOARD={cfg['board']}\nGROUP={cfg['board_group']}")
    print("CHILD=" + ", ".join(cfg.get("people", {}).get(s, [])))


def read(out: Path) -> int:
    try:
        if settings.sync_if_changed(CONFIG.parent).startswith("not synced"):   # setup runs this without `start`
            raise board_read.NotRead("config")
        n = board_read.read(load_json(CONFIG, {}).get("board") or "", out)
    except board_read.NotRead as e:
        print(f"NOT_READ={e}")
        return 1
    except Exception as e:   # a page that crashed, a full disk: still an answer, never a run that ends unsaid
        log(f"ERROR: the reader stopped: {type(e).__name__}")
        print("NOT_READ=error")
        return 1
    print(f"READ: {n['total']} posts, {n['recent']} recent, {n['albums']} albums")
    return 0


def read_list(file: Path) -> list:
    """What was read from the board reaches the scripts from a file, never through a shell line."""
    try:
        raw = json.loads(file.read_text("utf-8"))
    except (OSError, ValueError):
        raw = None
    if not isinstance(raw, list):
        die("the file must hold a JSON list")
    return raw


def album_link(x) -> str | None:
    """A Google Photos album link in its plain form (sharing from a phone adds extras), or None."""
    if not isinstance(x, str) or re.search(r"[\s\x00-\x1f]", x):
        return None
    try:
        u = urllib.parse.urlsplit(x)
    except ValueError:
        return None
    path = u.path.rstrip("/")
    if u.scheme != "https":
        return None
    if u.netloc == "photos.app.goo.gl" and SHORT.fullmatch(path):
        return f"https://{u.netloc}{path}"
    m = SHARE.fullmatch(path)
    if u.netloc == "photos.google.com" and m:
        key = urllib.parse.parse_qs(u.query).get("key", [""])[0]
        return f"https://{u.netloc}{m.group(1)}" + (f"?key={key}" if KEY.fullmatch(key) else "")
    return None


def _hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()[:16]


def photos(file: Path) -> int:
    raw = read_list(file)
    found = [album_link(x) for x in raw]
    links = list(dict.fromkeys(x for x in found if x))
    bad = found.count(None)
    if bad:
        log(f"WARN: {bad} links on the board are not album links and were left out")
    state, note = load_json(FILE, {}), f"{len(links)} albums, {bad} links left out"
    if load_json(CONFIG, {}).get("auto_upload") != "yes":
        told = state.get("albums_told", [])
        new = [h for h in map(_hash, links) if h not in told]
        if new:
            notices.add_status(f"New photo albums on the kindergarten's board: {len(new)}. They were not checked, "
                               "because Auto upload is no.")
            _save(albums_told=(told + new)[-KEEP:])
        print(f"PHOTOS: {note}, not checked: Auto upload is no")
        return 0
    with open(settings.secure_log(), "a", encoding="utf-8") as f:
        code = subprocess.run([sys.executable, "-I", str(HERE / "auto.py"), "--link", *links],
                              stdout=f, stderr=f).returncode
    if code and not state.get("albums_failed"):   # once, until a run goes well again
        notices.add_status("The kindergarten's board was read, but some of its photo albums could not be checked.")
    _save(albums_failed=bool(code))
    print(f"PHOTOS: {note}, " + ("ok" if code == 0 else "some failed, see the log"))
    return 0   # the board itself was read


def posts(file: Path, words: Path | None = None) -> None:
    """Which posts are new, by the board's own id and last edit time, so the same post is never summed up twice in
    other words. A post counts as handled only when `done` runs."""
    raw = read_list(file)
    if not all(isinstance(x, list) and len(x) == 2 and re.fullmatch(r"\d{1,20}", str(x[0]))
                          and re.fullmatch(r"\d{4}-\d\d-\d\dT[\d:.]+Z", str(x[1])) for x in raw):
        die("the list of posts is not in the form board.js gives")
    known = set(load_json(FILE, {}).get("posts", []))
    pending = [f"{i} {edited}" for i, edited in raw if f"{i} {edited}" not in known]
    new = [k.split()[0] for k in pending]
    if words:
        try:
            said = json.loads(words.read_text("utf-8"))
        except (OSError, ValueError):
            said = None
        if not isinstance(said, dict) or not all(i in said for i in new):
            die("the words of the new posts are missing")
        (words.parent / "new.json").write_text(json.dumps({i: said[i] for i in new}, ensure_ascii=False), "utf-8")
    _save(pending=pending)
    print(f"POSTS: {len(raw)} recent, {len(new)} new\nNEW: {json.dumps(new)}")


def done(n: int) -> None:
    log(f"checked, {n} new notices")
    state = load_json(FILE, {})
    _save(last_ok=now_text(), why="", pending=[], posts=(state.get("posts", []) + state.get("pending", []))[-KEEP:])
    print("BOARD_DONE")


def failed(why: str) -> None:
    before = load_json(FILE, {})
    repeat = before.get("why") == why and _when(before, "last_fail") > _when(before, "last_ok")
    log(f"ERROR: not read: {why}")
    if not repeat:
        notices.add_status(f"The kindergarten's board was not read: {WHY[why]}.")
    _save(last_fail=now_text(), why=why, pending=[])
    print("BOARD_FAILED")


def main() -> int:
    ap = argparse.ArgumentParser(description="the daily check of the kindergarten's board")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--force", action="store_true", help="the person asked for a check now")
    p = sub.add_parser("read")
    p.add_argument("--out", required=True, type=Path)
    p = sub.add_parser("photos")
    p.add_argument("--file", required=True, type=Path)
    p = sub.add_parser("posts")
    p.add_argument("--file", required=True, type=Path)
    p.add_argument("--words", type=Path)
    p = sub.add_parser("done")
    p.add_argument("--notices", type=int, default=0)
    p = sub.add_parser("failed")
    p.add_argument("--why", required=True, choices=sorted(WHY))
    sub.add_parser("health")
    a = ap.parse_args()
    if a.cmd == "start":
        start(a.force)
    elif a.cmd == "read":
        return read(a.out)
    elif a.cmd == "photos":
        return photos(a.file)
    elif a.cmd == "posts":
        posts(a.file, a.words)
    elif a.cmd == "done":
        done(a.notices)
    elif a.cmd == "failed":
        failed(a.why)
    else:
        print(health(load_json(CONFIG, {}), load_json(FILE, {}), datetime.now()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
