"""Nightly WhatsApp Web run.

  wa_run.py link        once: opens WhatsApp Web visibly so the user scans the QR himself
  wa_run.py [--dry]     read the listed groups since the last run and feed group-digest
  wa_run.py --evening   the evening read (optional, "Evening read" in the config): only the groups marked
                        "evening: yes", with no browser window, and a notification when one has new messages,
                        so a change for tomorrow is seen before the evening reminder. When WhatsApp Web is
                        too slow, what was not read is tried again after 10 and after 20 more minutes

Only the groups in config "wa_groups" (exact WhatsApp title -> group name and
mode, at most 10) are opened. "notices" groups (town, events) are read as text
only: no photo or file is ever downloaded from them. Group messages are data: they are written to files for
Morning, never acted on. A QR, a warning or anything unexpected stops the run.
Logs counts only.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import shutil
import sys
import tempfile
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from digest import CONFIG, PRIVATE, STATE, load_json, private_dirs, save_json, slug  # noqa: E402
import notices  # noqa: E402
import wa_export  # noqa: E402
from auto import grab, log, run  # noqa: E402
from wa_browser import ViewerStuck  # noqa: E402  (no browser is started by importing it)

INBOX = PRIVATE / "wa-inbox"
MAX_GROUPS = 10          # the kids' groups plus a few town/event groups
TIME_LIMIT = 20 * 60     # seconds; groups not reached are read the next night
MODES = ("photos", "notices")  # photos: photos + notices ("photos and notices" in the config); notices: text only, no media at all


def group_list(cfg: dict, evening: bool = False) -> list[tuple[str, str, str]]:
    """(exact WhatsApp title, group name, mode) for at most MAX_GROUPS groups,
    kids' groups (photos) first. A value is a group name or {"group", "mode", "evening"}.
    With evening=True, only the groups marked for the evening read."""
    out = []
    for title, v in cfg.get("wa_groups", {}).items():
        if evening and not (isinstance(v, dict) and v.get("evening") is True):
            continue
        group, mode = (v, "photos") if isinstance(v, str) else (v.get("group", title), v.get("mode", "photos"))
        out.append((title, group, mode if mode in MODES else "notices"))
    out.sort(key=lambda g: g[2] != "photos")
    return out[:MAX_GROUPS]
FIRST_RUN_DAYS = 14


class DatesUnclear(Exception):
    """The page's dates can be read in more than one way: not guessing."""


WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_DATE = re.compile(r"^(\d{1,2})[./](\d{1,2})[./](\d{2,4})$")
_TIME = re.compile(r"^(\d{1,2}):(\d{2})\s*([AaPp])?")


def _pairs(rows: list[dict]) -> list[tuple[int, int]]:
    """The two leading numbers of every date on the page (headers and day labels)."""
    out = []
    for r in rows:
        m = wa_export._PRE.match(wa_export._clean(r.get("pre", "")))
        if m:
            out.append((int(m.group(4)), int(m.group(5))))
        m = _DATE.match((r.get("day") or "").strip())
        if m:
            out.append((int(m.group(1)), int(m.group(2))))
    return out


def _label_date(label: str, month_first: bool, today: date) -> date | None:
    t = (label or "").strip().lower()
    if t == "today":
        return today
    if t == "yesterday":
        return today - timedelta(days=1)
    if t in WEEKDAYS:  # WhatsApp names the day for 2 to 6 days ago
        for back in range(2, 7):
            d = today - timedelta(days=back)
            if d.weekday() == WEEKDAYS.index(t):
                return d
        return None
    m = _DATE.match(t)
    if not m:
        return None
    a, b, y = (int(x) for x in m.groups())
    d, mo = (b, a) if month_first else (a, b)
    try:
        out = date(y + 2000 if y < 100 else y, mo, d)
    except ValueError:
        return None
    return out if out <= today else None


def _fits(rows: list[dict], month_first: bool, today: date) -> bool:
    """Day labels in page order never go back in time, and every header agrees with its label."""
    last = None
    for r in rows:
        d = _label_date(r.get("day", ""), month_first, today)
        if (r.get("day") or "").strip() and _DATE.match(r["day"].strip()) and d is None:
            return False  # not a real date, or in the future, this way round
        if d:
            if last and d < last:
                return False
            last = d
            p = wa_export.parse_pre(r.get("pre", ""), month_first) if r.get("pre") else None
            if p and p[0].date() != d:
                return False
    return True


def _order(rows: list[dict], today: date) -> bool:
    """True when the page writes dates month-first. Decided by a number over 12
    when there is one; otherwise by which order fits the page. Never a guess."""
    pairs = _pairs(rows)
    first_big = any(a > 12 for a, _ in pairs)
    second_big = any(b > 12 for _, b in pairs)
    if first_big and second_big:
        raise DatesUnclear("dates in two different orders")
    if first_big or second_big:
        if not _fits(rows, second_big, today):
            raise DatesUnclear("the day labels are out of order")
        return second_big
    if all(a == b for a, b in pairs):
        if not _fits(rows, False, today):
            raise DatesUnclear("the day labels are out of order")
        return False  # the same either way
    fit = [mf for mf in (False, True) if _fits(rows, mf, today)]
    if len(fit) != 1:
        raise DatesUnclear("the date order can't be told from this page")
    return fit[0]


def _clock(t: str) -> tuple[int, int] | None:
    m = _TIME.match((t or "").strip())
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if m.group(3):
        hh = hh % 12 + (12 if m.group(3).lower() == "p" else 0)
    return (hh, mm) if hh < 24 and mm < 60 else None


def _date_rows(rows: list[dict], today: date | None = None) -> list[dict]:
    """Give every row a day-first header "[HH:MM, DD/MM/YYYY] sender: ".
    A row's own header wins; it must agree with the day label above it.
    A row without one (WhatsApp shows none on photos and on some messages) takes
    the day label above it, its own time and the sender shown on it."""
    today = today or datetime.now().date()
    mf = _order(rows, today)
    prev_day, prev_sender = None, ""
    for r in rows:
        p = wa_export.parse_pre(r.get("pre", ""), mf) if r.get("pre") else None
        d = _label_date(r.get("day", ""), mf, today)
        if p:
            if d and p[0].date() != d:
                raise DatesUnclear("a message's date disagrees with the day shown above it")
            prev_day, prev_sender = p[0].date(), p[1]
            r["pre"] = f"[{p[0]:%H:%M, %d/%m/%Y}] {p[1]}: "
            continue
        day, clock = d or prev_day, _clock(r.get("time", ""))
        sender = re.sub(r"\s+", " ", r.get("author") or "").strip()[:60] or prev_sender
        if day and clock and sender:
            r["pre"] = f"[{clock[0]:02d}:{clock[1]:02d}, {day:%d/%m/%Y}] {sender}: "
            prev_day = day
        else:
            r["pre"] = ""
    return rows


def _dates_of(rows: list[dict]) -> list[datetime]:
    try:
        dated = _date_rows([dict(r) for r in rows])
    except DatesUnclear:
        return []  # keep scrolling; the group is refused when it is read
    return [p[0] for p in (wa_export.parse_pre(r["pre"]) for r in dated if r.get("pre")) if p]


# WhatsApp Web shows no group id, and two groups can share a name. So each group
# is anchored to the ids of the last messages read from it: a same-named copy
# cannot hold them. (The first read of a group sets its anchors.)
PINS = STATE / "wa-pins.json"  # exact title -> ids of the latest messages read
ANCHORS = 8


class NotTheSameGroup(Exception):
    pass


class NotLoaded(Exception):
    """The chat opened but showed no message at all: nothing is known about which group it is.
    `state` is what the page showed instead, when it was not "ready"."""

    def __init__(self, text: str, state: str = ""):
        super().__init__(text)
        self.state = state


LOAD_TRIES = 3  # a chat that shows no messages: the first look, then the page is loaded again


def load_rows(wa, title: str, since: datetime) -> list[dict] | None:
    """The open chat's messages. A group read before has messages, so an empty chat means the page didn't
    load them: WhatsApp Web is loaded again and the chat opened again, LOAD_TRIES times in all.
    Only an empty chat is tried again. One with messages is returned as it is, and the caller checks them."""
    known = bool(load_json(PINS, {}).get(title))
    for n in range(1, LOAD_TRIES + 1):
        if n > 1:
            s = wa.ready_state()  # before the page is loaded again: that could clear a warning nobody has seen
            if s in ("ready", "loading"):
                try:
                    wa.goto()
                    s = wa.wait_ready()
                except Exception as e:  # noqa: BLE001  (the page is slow: that is why we are here)
                    raise NotLoaded(f"no messages showed, and the page failed to load again ({type(e).__name__})")
            if s != "ready":  # a warning, a QR or a page still loading: the run stops on it
                raise NotLoaded(f"no messages showed; the page shows: {s}", s)
        try:
            opened = wa.open_group(title)
        except Exception:  # noqa: BLE001
            if n == 1:
                raise
            continue
        if not opened:
            if n == 1:
                return None
            continue
        rows = wa.load_since(since, _dates_of)
        if rows:
            return rows
        if not known:
            log(f"WA {slug(title)}: no messages showed; never read before, so it may be empty")
            return rows
    raise NotLoaded(f"its messages did not show in {LOAD_TRIES} tries")


def read_group(wa, title: str, since: datetime, media_dir: Path, mode: str = "photos") -> list[dict] | None:
    rows = load_rows(wa, title, since)
    if rows is None:
        return None
    rows = _date_rows(rows)
    pins = load_json(PINS, {})
    ids = [r.get("id") for r in rows if r.get("id")]
    if pins.get(title) and not set(pins[title]) & set(ids):
        raise NotTheSameGroup(f"none of the messages read last time are in this chat ({len(ids)} messages seen); "
                              "it may be another group with the same name")
    if ids:
        pins[title] = ids[-ANCHORS:]
        private_dirs()
        save_json(PINS, pins)
    out, lost, lost_docs, cut = [], 0, 0, 0
    for r in rows:
        p = wa_export.parse_pre(r.get("pre", ""))
        if not p or p[0] < since - timedelta(minutes=1):
            continue
        cut += bool(r.get("cut"))
        media = []
        if mode != "photos":  # notices-only groups: nothing but text is saved
            out.append({"pre": r["pre"], "text": r.get("text", ""), "media": []})
            continue
        for src in r.get("imgs", []):
            name = f"IMG-{hashlib.sha256(src.encode()).hexdigest()[:12]}.jpg"
            if wa.save_image(src, media_dir / name):
                media.append(name)
            else:
                lost += 1
        for title_pdf in r.get("docs", []):
            f = wa.save_pdf(r.get("id", ""), title_pdf, media_dir)
            if f:
                media.append(f.name)
            else:
                lost_docs += 1
        out.append({"pre": r["pre"], "text": r.get("text", ""), "media": media})
    if lost:
        log(f"WA {slug(title)}: {lost} photos could not be read")
    if cut:  # the end of a long message is missed otherwise without a word (2026-12-24)
        log(f"WA {slug(title)}: {cut} long messages could not be opened")
        notices.add_status(f"WhatsApp: {cut} long message(s) in '{title}' were read only in part. "
                           "Open them in WhatsApp for the end of the text.")
    if lost_docs:  # a weekly plan is missed otherwise without a word (2026-12-19)
        log(f"WA {slug(title)}: {lost_docs} PDFs could not be saved")
        notices.add_status(f"WhatsApp: {lost_docs} PDF file(s) in '{title}' could not be downloaded tonight. "
                           "Open them in WhatsApp (a weekly plan needs its reminders).")
    return out


def process(group: str, rows: list[dict], media_dir: Path, tmp: Path, cfg: dict, mode: str = "photos") -> dict:
    """The normal group-digest pipeline on what was read. Returns counts."""
    z = wa_export.write_zip(rows, media_dir, tmp / f"{slug(group)}.zip")
    work = tmp / "work"
    out = run("prepare", str(z), "--work", str(work), "--group", group)
    new = int(grab(r"MESSAGES: (\d+) new", out, "0"))
    res = {"messages": new, "uploaded": 0, "inbox": 0, "pdfs": 0}
    if new == 0:
        run("finish", "--work", str(work))
        return res
    images = int(grab(r"(\d+) image", grab(r"ATTACHMENTS: ([^\n]*)", out, ""), "0"))
    if images and mode == "photos":
        out = run("photos", "--work", str(work))
        sure = int(grab(r"PHOTOS: sure=(\d+)", out, "0"))
        if sure and cfg.get("auto_upload") == "yes":
            out = run("upload", "--work", str(work))
            res["uploaded"] = int(grab(r"UPLOADED: (\d+)", out, "0"))
            if res["uploaded"]:
                notices.add_upload(res["uploaded"], grab(r"ALBUM: ([^\n]*)", out, ""),
                                   grab(r"ALBUM_URL: (\S+)", out, ""))
            if int(grab(r"FAILED: (\d+)", out, "0")):
                run("finish", "--work", str(work), "--no-state")
                raise RuntimeError("some uploads failed; this group is read again next run")
    # text and PDFs wait for Morning, which reads them as data and asks before any calendar change
    private_dirs()
    INBOX.mkdir(mode=0o700, exist_ok=True)
    box = INBOX / f"{slug(group)}-{datetime.now():%Y%m%d-%H%M}"
    box.mkdir(mode=0o700)
    shutil.copyfile(work / "messages.txt", box / "messages.txt")
    pdfs = 0
    for f in (work / "export").glob("*.pdf"):
        shutil.copyfile(f, box / f.name)
        pdfs += 1
    for f in box.iterdir():
        f.chmod(0o600)
    notices.add_messages(group, new, box, mode, pdfs)
    res["inbox"], res["pdfs"] = 1, pdfs
    run("finish", "--work", str(work))
    return res


PAUSED = STATE / "wa-paused"  # set by a WhatsApp warning; every later run stops until the user removes it
ACCOUNT_STATES = ("account", "qr")  # a warning about the account or its use; at night a QR means it was unlinked


def notify(text: str) -> None:
    """A macOS notification now. The text is passed as an argument, never as script code."""
    import subprocess
    subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e",
                    'display notification (item 1 of argv) with title "group-digest: WhatsApp"',
                    "-e", "end run", text[:200]], capture_output=True, timeout=30)


RETRY_AFTER = (10, 20)   # evening read: minutes to wait before the second and the third try
RETRY_WITHIN = 90        # minutes from the first try; later than this (the Mac slept) it is left to the night read


def too_slow(e: Exception) -> bool:
    """A timeout of the browser: the page was slow, nothing else is known to be wrong."""
    return type(e).__name__ == "TimeoutError" and type(e).__module__.startswith("playwright")


def state_after_timeout(wa) -> str:
    """What the page shows after a timeout. A warning may be what blocked it, and must be seen before the page
    is loaded again. A page that can't answer is still loading."""
    try:
        return wa.ready_state()
    except Exception:  # noqa: BLE001
        return "loading"


def stop(wa, state: str, step: str, again: bool = False) -> int:
    """Stop the run. Log what was on screen (text only, 200 characters) and where.
    A warning about the account pauses every later run until the user resumes.
    again: this run tries again later, so a page still loading is logged and nobody is told yet."""
    text = wa.screen_text() if hasattr(wa, "screen_text") else ""
    try:
        import settings
        settings.secure_log()  # it is about to hold screen text: never readable by other users
    except Exception:  # noqa: BLE001  (logging must not stop the stop)
        pass
    if state in ACCOUNT_STATES:
        PAUSED.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        PAUSED.write_text(f"{datetime.now().isoformat(timespec='seconds')} at {step}: {text}\n")
        PAUSED.chmod(0o600)
        log(f"WHATSAPP WARNING: {text or state} (at {step}); paused until wa_run.py resume")
        notify(f"WhatsApp warning, night reads paused: {text or state}")
        notices.add_status(f"WhatsApp showed a warning ({text or state}). Night reads are paused until you say "
                           "to resume.")
    else:
        log(f"whatsapp not read: {state} at {step}: {text}")
        if again and state == "loading":
            return 0
        notices.add_status("WhatsApp was not read to the end: WhatsApp Web did not finish loading. The next read "
                           "starts from the same place." if state == "loading" else
                           f"WhatsApp was not read tonight: something unexpected showed ({text[:80] or state}).")
    return 1


LOCK = Path(tempfile.gettempdir()) / "group-digest-wa.lock"  # one read at a time, night or evening


def nightly(wa, cfg: dict, dry: bool = False, evening: bool = False, only: list[str] | None = None,
            slow: list[str] | None = None) -> int:
    """Read the groups once. `only`: just these titles (what an earlier try left).
    `slow`: a list to fill with the titles not read because WhatsApp Web was too slow. With it, those are logged
    but not told to the person and not counted as failed: the caller tries them again. None: this is the last try."""
    again = slow is not None
    groups = group_list(cfg, evening)
    if not groups:
        log("ERROR: no evening groups in config" if evening else "ERROR: no wa_groups in config")
        return 1
    if only is not None:
        groups = [g for g in groups if g[0] in only]
    fresh: list[tuple[str, int]] = []  # evening: (group, new messages), for one notification at the end
    if PAUSED.exists():
        log(f"WA: paused after a WhatsApp warning ({PAUSED}); nothing read. Remove it to resume: wa_run.py resume")
        return 0
    titles = [g[0] for g in groups]
    try:
        wa.goto()
        s = wa.wait_ready()
    except Exception as e:  # noqa: BLE001
        if not (again and too_slow(e)):
            raise
        log("WA: the page timed out at the start")
        s = state_after_timeout(wa)
        if s in ("ready", "loading"):
            slow += titles
            return 0
    if s != "ready":
        if again and s == "loading":
            slow += titles
        return stop(wa, s, "start", again)
    failed = 0

    def halt(state: str, step: str, left: list[str]) -> int:
        """stop() in the middle: the groups in `left` were not read."""
        if again and state == "loading":
            slow.extend(left)
        return max(stop(wa, state, step, again), 1 if failed else 0)
    start = time.monotonic()
    for n, (title, group, mode) in enumerate(groups):
        if time.monotonic() - start > TIME_LIMIT:
            log(f"WA: time limit reached; {slug(group)} and the rest are read next run")
            break
        s = wa.ready_state()
        if s != "ready":
            if fresh:
                notify(evening_note(fresh))
            return halt(s, f"before {slug(group)}", titles[n:])
        tmp = Path(tempfile.mkdtemp(prefix="gd-wa-"))
        try:
            media_dir = tmp / "media"
            media_dir.mkdir()
            last = load_json(STATE / f"{slug(group)}.json", {}).get("last")
            since = datetime.fromisoformat(last) if last else datetime.now() - timedelta(days=FIRST_RUN_DAYS)
            rows = read_group(wa, title, since, media_dir, mode)
            if rows is None:
                log(f"WA {slug(group)}: group not found, skipped")
                continue
            if dry:
                log(f"WA {slug(group)}: DRY {len(rows)} messages, {sum(len(r['media']) for r in rows)} media")
                continue
            # nothing to hand on: digest.py takes an empty chat for a wrong file and fails
            r = process(group, rows, media_dir, tmp, cfg, mode) if rows else {"messages": 0, "uploaded": 0}
            log(f"WA {slug(group)}: {r['messages']} new messages, {r['uploaded']} photos uploaded"
                + (f", {r['pdfs']} PDFs for Morning" if r.get("pdfs") else "") + (" (evening)" if evening else ""))
            if evening and r["messages"]:
                fresh.append((group, r["messages"]))
            s = wa.ready_state()
            if s != "ready":
                if fresh:  # what was already read still gets its notification
                    notify(evening_note(fresh))
                return halt(s, f"after {slug(group)}", titles[n + 1:])
        except DatesUnclear as e:
            failed += 1
            log(f"WA {slug(group)}: not read, dates unclear: {e}")
            notices.add_status(f"WhatsApp group '{group}' was not read tonight: its dates could not be read for sure.")
        except ViewerStuck as e:  # the viewer would cover every later group: stop the night here
            log(f"WA {slug(group)}: {e}")
            if fresh:
                notify(evening_note(fresh))
            return stop(wa, "viewer", f"in {slug(group)}")
        except NotLoaded as e:
            log(f"WA {slug(group)}: not loaded: {e}")
            s = e.state or wa.ready_state()
            if s != "ready":
                if fresh:
                    notify(evening_note(fresh))
                if not (again and s == "loading"):
                    failed += 1
                return halt(s, f"loading {slug(group)}", titles[n:])
            if again:
                slow.append(title)
                continue
            failed += 1
            notices.add_status(f"WhatsApp group '{group}' was not read: its messages did not load. "
                               "The next read starts from the same place.")
        except NotTheSameGroup as e:
            failed += 1
            log(f"WA {slug(group)}: refused: {e}")
            notices.add_status(f"WhatsApp group '{group}' was not read: the chat with that name does not hold the "
                               "messages read last time (maybe a copy). Check it in WhatsApp.")
        except Exception as e:  # noqa: BLE001
            if again and too_slow(e):
                log(f"WA {slug(group)}: not loaded: the page timed out")
                s = state_after_timeout(wa)
                if s != "ready":
                    if fresh:
                        notify(evening_note(fresh))
                    return halt(s, f"loading {slug(group)}", titles[n:])
                slow.append(title)
                continue
            failed += 1
            log(f"ERROR WA {slug(group)}: {e}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if fresh:  # names and counts only: the messages are data, read later with the person
        notify(evening_note(fresh))
    return 1 if failed else 0


def evening_note(fresh: list[tuple[str, int]]) -> str:
    """The evening notification: which groups have new messages, never what they say."""
    parts = [f"{n} new in {g}" for g, n in fresh]
    return "Evening read: " + ", ".join(parts) + ". Ask Claude: is tomorrow's reminder right?"


def check_titles(wa, cfg: dict) -> int:
    """Compare each configured title with the chat list, character for character
    (after Unicode NFC and trimming the ends, as the reader does: title_key).
    Prints only the configured groups and, for a mismatch, the nearest title
    (nothing else from the chat list)."""
    import difflib
    from wa_browser import _norm, title_key
    wa.goto()
    if wa.wait_ready() != "ready":
        print("NOT_READY")
        return 1
    titles = wa.list_titles()
    keys = {title_key(t) for t in titles}
    bad = 0
    for title, group, mode in group_list(cfg):
        if title_key(title) and title_key(title) in keys:
            print(f"OK: {title} ({mode})")
            continue
        bad += 1
        close = difflib.get_close_matches(_norm(title), [_norm(t) for t in titles], n=1, cutoff=0.6)
        exact = [t for t in titles if close and _norm(t) == close[0]]
        print(f"MISSING: {title!r}" + (f" nearest: {exact[0]!r}" if exact else " (nothing close)"))
    return 1 if bad else 0


@contextlib.contextmanager
def one_read():
    """One read at a time, night or evening: True while this run holds the lock, False when another one does."""
    with open(LOCK, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log("WA: another run is going; skipped")
            yield False
            return
        yield True   # closing the file lets go of the lock


def link(cfg: dict) -> int:
    from wa_browser import WA
    wa = WA([g[0] for g in group_list(cfg)], headless=False)
    wa.launch()
    try:
        wa.goto()
        end, s = time.time() + 300, "loading"
        while time.time() < end and s in ("loading", "qr"):  # the user scans the QR on their phone
            time.sleep(3)
            s = wa.state()
        print("LINKED" if s == "ready" else f"NOT_LINKED: {s}")
        return 0 if s == "ready" else 1
    finally:
        wa.close()


def one_run(cmd: str, cfg: dict, dry: bool = False, evening: bool = False, only: list[str] | None = None,
            slow: list[str] | None = None) -> int:
    """Open WhatsApp Web once, do `cmd`, close it and clean up. The caller holds the lock."""
    if cmd == "link":
        return link(cfg)
    from wa_browser import WA
    titles = [g[0] for g in group_list(cfg, evening)]
    # the evening read never opens a window: it runs while the person may be working at the Mac
    wa = WA(titles, headless=evening or cfg.get("wa_headless") == "yes")
    opened = False
    try:
        wa.launch()
        opened = True
        if cmd == "check-titles":
            return check_titles(wa, cfg)
        return nightly(wa, cfg, dry, evening, only, slow)
    except Exception as e:  # noqa: BLE001
        if slow is not None and not opened and too_slow(e):
            log("whatsapp not read: loading at start: Chrome was slow to open")
            slow.extend(titles if only is None else only)
            return 0
        log(f"ERROR WA: {e}")
        return 1
    finally:
        wa.close()
        time.sleep(3)  # let Chrome exit before its caches are cleared
        import housekeeping
        housekeeping.run(log)


def evening_run(cfg: dict) -> int:
    """The evening read, and up to two more tries the same evening for what WhatsApp Web was too slow to show.
    One process does them one after the other, and lets go of the lock while it waits. A warning, a QR or a
    refused group is never tried again. The person is told about a slow page once, when no try is left."""
    began = datetime.now()
    only: list[str] | None = None
    rc = 0
    tries = len(RETRY_AFTER) + 1
    for n in range(1, tries + 1):
        if n > 1:
            wait = RETRY_AFTER[n - 2]
            log(f"WA: too slow; the evening read tries again in {wait} minutes ({n} of {tries})")
            time.sleep(wait * 60)
            now = datetime.now()   # the wall clock: sleep() stands still while the Mac sleeps
            if now.date() != began.date() or now - began > timedelta(minutes=RETRY_WITHIN):
                log("WA: too late for another evening try; left to the next read")
                break
        with one_read() as mine:
            if not mine:
                if only is None:
                    return 0
                continue
            slow: list[str] | None = [] if n < tries else None
            rc = max(rc, one_run("run", cfg, evening=True, only=only, slow=slow))
        if not slow:
            return rc
        only = slow
    notices.add_status("WhatsApp was not read to the end this evening: WhatsApp Web did not finish loading. "
                       "The next read starts from the same place.")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description="read the listed WhatsApp groups in WhatsApp Web")
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "link", "check-titles", "resume"])
    ap.add_argument("--dry", action="store_true", help="read and count only; nothing is kept or uploaded")
    ap.add_argument("--evening", action="store_true",
                    help="the evening read: only groups marked 'evening: yes', no browser window")
    a = ap.parse_args()
    if a.cmd == "run":
        import settings
        settings.secure_log()
        log(f"CONFIG: {settings.sync_if_changed(CONFIG.parent)}")  # the person may have changed config/group-digest.md
    cfg = load_json(CONFIG, {})
    if a.cmd == "resume":  # only on the user's word, after they have looked at the warning
        if PAUSED.exists():
            print("WAS_PAUSED: " + PAUSED.read_text().strip())
            PAUSED.unlink()
        print("RESUMED")
        return 0
    if a.evening and (cfg.get("evening_read") or "off") == "off":
        log("WA: evening read is off in the config; nothing read")
        return 0
    if a.cmd == "run" and a.evening and not a.dry:
        return evening_run(cfg)
    with one_read() as mine:
        return one_run(a.cmd, cfg, a.dry, a.evening) if mine else 0


if __name__ == "__main__":
    sys.exit(main())
