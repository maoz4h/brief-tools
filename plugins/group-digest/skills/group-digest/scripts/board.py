"""The daily check of the kindergarten's board (a web page), run by a Claude session because it needs a
browser. This helper keeps the bookkeeping: whether a check is due, what it logs, what Morning hears.

  board.py start [--force]        prints CHECK with BOARD=, GROUP= and CHILD=, or OFF / DONE and why
  board.py photos --file F        F: a JSON list of album links found on the board. Runs auto.py on the
                                  Google Photos ones; its output (counts only) goes to the log
  board.py done --notices N       the check finished
  board.py failed --why WHY       it could not be read: sign-in, captcha, no-browser, no-access, error.
                                  Morning gets one line, not one more every day it keeps failing
  board.py health                 OK, OFF, NEVER, LATE or FAILED, for the heartbeat

The board's address and text are never logged. Times are this Mac's own.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from digest import CONFIG, STATE, die, load_json, private_dirs, save_json  # noqa: E402
import notices  # noqa: E402
import settings  # noqa: E402

FILE = STATE / "board.json"   # last_ok, last_fail, why
LINK = re.compile(r"https://(photos\.app\.goo\.gl/[\w-]+|photos\.google\.com/share/[\w-]+(\?key=[\w-]+)?)")
WHY = {
    "sign-in": "it asks for a sign-in",
    "captcha": "it shows a security check",
    "no-browser": "the scheduled run had no browser",
    "no-access": "the page did not open",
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
    settings.sync_if_changed(CONFIG.parent)   # the person may have changed config/group-digest.md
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


def photos(file: Path) -> int:
    """The links come from a web page: they reach auto.py from a file, never through a shell line."""
    try:
        raw = json.loads(file.read_text("utf-8"))
    except (OSError, ValueError):
        die("the file must hold a JSON list of links")
    if not isinstance(raw, list):
        die("the file must hold a JSON list of links")
    links = list(dict.fromkeys(x for x in raw if isinstance(x, str) and LINK.fullmatch(x)))
    skipped = len(raw) - len(links)
    with open(settings.secure_log(), "a", encoding="utf-8") as f:
        code = subprocess.run([sys.executable, "-I", str(HERE / "auto.py"), "--link", *links],
                              stdout=f, stderr=f).returncode
    print(f"PHOTOS: {len(links)} albums, {skipped} other or repeated links left out, "
          + ("ok" if code == 0 else "errors, see the log"))
    return code


def failed(why: str) -> None:
    before = load_json(FILE, {})
    repeat = before.get("why") == why and _when(before, "last_fail") > _when(before, "last_ok")
    log(f"ERROR: not read: {why}")
    if not repeat:
        notices.add_status(f"The kindergarten's board was not read: {WHY[why]}.")
    _save(last_fail=now_text(), why=why)
    print("BOARD_FAILED")


def main() -> int:
    ap = argparse.ArgumentParser(description="the daily check of the kindergarten's board")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--force", action="store_true", help="the person asked for a check now")
    p = sub.add_parser("photos")
    p.add_argument("--file", required=True, type=Path)
    p = sub.add_parser("done")
    p.add_argument("--notices", type=int, default=0)
    p = sub.add_parser("failed")
    p.add_argument("--why", required=True, choices=sorted(WHY))
    sub.add_parser("health")
    a = ap.parse_args()
    if a.cmd == "start":
        start(a.force)
    elif a.cmd == "photos":
        return photos(a.file)
    elif a.cmd == "done":
        log(f"checked, {a.notices} new notices")
        _save(last_ok=now_text(), why="")
        print("BOARD_DONE")
    elif a.cmd == "failed":
        failed(a.why)
    else:
        print(health(load_json(CONFIG, {}), load_json(FILE, {}), datetime.now()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
