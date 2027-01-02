"""The evening's "what to wear tomorrow" (`What to wear: on`): a fresh forecast, the day's plan and the child's own
calendar activities become one calendar event per child, at the reminder time. A daily scheduled task in the Claude
desktop app runs it (commands/wear.md): a launchd job could read the forecast, but only Claude has the calendar.

  wear.py when                    the time the daily task runs: LEAD minutes before the reminder time. Or OFF
  wear.py start [--force]         CHECK with DAY=, FROM=, TO= and CALENDAR=, or OFF / DONE / NOT_NOW and why.
                                  --force: the person asked for it in a chat
  wear.py plan --events F --lang he|en [--force]
                                  F: every event from FROM to TO, as list_events gives them. Gets the forecast and
                                  prints {"calendarId", "create": [...], "update": [...], "same", "kept", "twice"}
  wear.py done --events F         read back after writing: WEAR_DONE, or BLOCKED and what is wrong
  wear.py failed --why WHY        calendar or error. Morning gets one line, until it works again
  wear.py weather                 tomorrow's forecast for the place, for setup
  wear.py name --child LABEL --as NAME [--title] [--drop]
                                  one more name for a child: the plan's, or a nickname the calendar uses. The earlier
                                  ones stay. --title shows it in the reminder, --drop forgets it
  wear.py health                  OK, OFF, NEVER, LATE or FAILED, for the heartbeat

Only the place's coordinates, rounded to about a kilometre, leave the Mac (Open-Meteo, no key, no account).
The log gets counts only.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from digest import CONFIG, PRIVATE, STATE, _events, _weeks, die, load_json, private_dirs, save_json  # noqa: E402
import calendar_rule  # noqa: E402
import notices  # noqa: E402
import schedule_check  # noqa: E402
import settings  # noqa: E402
import wear_advice  # noqa: E402

FILE = STATE / "wear.json"       # last_ok, last_fail, why, expect, told
API = "https://api.open-meteo.com/v1/forecast"
FIELDS = {"temp": "temperature_2m", "feels": "apparent_temperature", "rain": "precipitation_probability",
          "mm": "precipitation", "wind": "wind_speed_10m", "uv": "uv_index"}
TRIES = (0, 5, 20)               # seconds to wait before each try
LEAD = timedelta(minutes=45)     # before the reminder time: late enough to be fresh, early enough to be written
EARLIEST = timedelta(hours=3)    # a run further ahead of the reminder than this isn't the evening's forecast
EARLY = timedelta(minutes=15)    # a scheduled run may start a little before its time
LATEST = (23, 30)
GRACE = timedelta(hours=3)
WHY = {"calendar": "the calendar could not be read or written", "config": "config/group-digest.md has a problem",
       "error": "something went wrong"}
NO_SCHOOL = re.compile(r"אין\s+(?:לימודים|גן|בית\s+ספר)|חופש\s+(?:מהגן|מבית\s+הספר)|חופשת\s+\w+|no\s+school|school\s+(?:holiday|break|closed)", re.I)
# fetching a child is no activity of the child's, also when it says from where: "collect Dana from the pottery class"
PICKUP = re.compile(r"(?<!\w)[ולה]{0,2}(?:לאסוף|איסוף|אוסף|אוספת|אוספים|אוספות)(?!\w)|(?<!\w)לקחת\s(?:.*\s)?מ(?:ה)?(?:גן|בית|צהרון|חוג|שיעור|מסיבה)"
                    r"|(?<!\w)(?:collect|fetch|pick(?:ing)?[\s-]?up|pick\s+\w+\s+up)(?!\w)", re.I)
TOMORROW = re.compile(r"(?<!\w)(?:מחר|tomorrow)(?!\w)", re.I)


def log(msg: str) -> None:
    with open(settings.secure_log(), "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} WEAR: {msg}\n")


def now_here() -> datetime:
    return datetime.now(ZoneInfo(settings.time_zone(PRIVATE))).replace(tzinfo=None)


def remind_at(cfg: dict) -> str:
    return cfg.get("reminder_time") or calendar_rule.REMINDER_TIME


def off_reason(cfg: dict) -> str:
    if cfg.get("what_to_wear") != "on":
        return "What to wear is off"
    return "" if settings.weather_place(cfg.get("weather_place") or "") else "it needs Weather place, with coordinates"


def on_day(day: date, hhmm: str) -> datetime:
    return datetime.fromisoformat(f"{day.isoformat()}T{hhmm}:00")


def not_now(cfg: dict, now: datetime, force: bool) -> str:
    """The advice is for tomorrow, and only as good as its forecast: outside the evening there is nothing to do."""
    if (now.hour, now.minute) > LATEST:
        return "it is too late in the evening for a reminder"
    if not force and now < on_day(now.date(), remind_at(cfg)) - EARLIEST:
        return "the forecast is read in the evening"
    return ""


def _when(state: dict, key: str) -> datetime:
    try:
        return datetime.fromisoformat(state[key])
    except (KeyError, TypeError, ValueError):
        return datetime.min


def _save(**new) -> None:
    private_dirs()
    save_json(FILE, {**load_json(FILE, {}), **new})


def health(cfg: dict, state: dict, now: datetime) -> str:
    if off_reason(cfg):
        return "OFF: " + off_reason(cfg)
    ok, fail = _when(state, "last_ok"), _when(state, "last_fail")
    last = max(ok, fail)
    if last == datetime.min:
        return "NEVER: it has not run yet"
    should = on_day(now.date(), remind_at(cfg)) - LEAD
    if should + GRACE > now:
        should -= timedelta(days=1)
    if last < should - EARLIEST:
        return f"LATE: last run {last:%Y-%m-%d %H:%M}"
    if fail > ok:
        return f"FAILED: {state.get('why') if state.get('why') in WHY else 'error'}"
    return "OK"


# ---------- the forecast ----------

def fetch(place: tuple[float, float]) -> dict | None:
    """Open-Meteo's answer, or None. It is asked with the coordinates and nothing else of the person's."""
    url = API + "?" + urllib.parse.urlencode({
        "latitude": f"{place[0]:.2f}", "longitude": f"{place[1]:.2f}", "hourly": ",".join(FIELDS.values()),
        "timezone": "auto", "forecast_days": 3})
    for wait in TRIES:
        time.sleep(wait)
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                data = json.loads(r.read(1_000_000))
            if isinstance(data, dict) and isinstance(data.get("hourly"), dict):
                return data
        except (OSError, ValueError):    # no network, an error status, a timeout, or an answer that isn't JSON
            pass
    return None


def hours_of(data: dict | None, day: str) -> list[dict]:
    """That day's hours, in the place's own time. A number that is missing or impossible is None."""
    hourly = (data or {}).get("hourly") or {}
    times = hourly.get("time")
    out = []
    for i, t in enumerate(times if isinstance(times, list) else []):
        if not re.fullmatch(re.escape(day) + r"T\d\d:00", str(t)):
            continue
        row: dict = {"hour": int(t[11:13])}
        for key, name in FIELDS.items():
            col = hourly.get(name)
            x = col[i] if isinstance(col, list) and i < len(col) else None
            good = isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and -90 <= x <= 500
            row[key] = float(x) if good else None
        out.append(row)
    return out


# ---------- the children, their plan and their events ----------

def known_names(cfg: dict, label: str) -> list[str]:
    """The names `wear.py name` added to this child. An older value was one name, not a list."""
    raw = (cfg.get("wear_names") or {}).get(label) or []
    return [n for n in ([raw] if isinstance(raw, str) else raw) if isinstance(n, str) and n.strip()]


def children(cfg: dict, weeks: list[dict] = ()) -> list[dict]:
    """[{"label", "name", "names", "planned"}], each child once. "names" all find the child: the label, the name in
    the plan's reminders and every nickname. "name" is the one in the title: the person's choice, else the plan's,
    else the label. "planned": this child has had a weekly plan."""
    out: dict[str, dict] = {}
    for group, labels in (cfg.get("people") or {}).items():
        for label in labels:
            c = out.setdefault(label, {"label": label, "name": label, "names": {label, *known_names(cfg, label)},
                                       "planned": False})
            approved = (cfg.get("plan_names") or {}).get(group) if len(labels) == 1 else None
            if approved:
                c["names"].add(approved)
                c.update(name=approved, planned=True)
    for c in out.values():
        for w in weeks:
            if w["child"] in c["names"]:
                c.update(name=w["child"], planned=True)     # the newest plan is the last one
        c["name"] = (cfg.get("wear_title") or {}).get(c["label"]) or c["name"]
    return list(out.values())


def strangers(kids: list[dict], weeks: list[dict], cfg: dict) -> list[str]:
    """Names in the kept plans that belong to no child of the config. With one child, they are that child's."""
    found = list(dict.fromkeys(w["child"] for w in weeks if not any(w["child"] in c["names"] for c in kids)))
    if len(kids) == 1 and found:
        kids[0]["names"] |= set(found)
        kids[0]["name"] = (cfg.get("wear_title") or {}).get(kids[0]["label"]) or found[-1]
        kids[0]["planned"] = True
        return []
    return found


def _title(ev: dict) -> str:
    return str(ev.get("summary") or ev.get("title") or "")


def marker(label: str, day: str) -> str:
    return f"[group-digest wear {day} {label}]"


def ours(ev: dict) -> bool:
    return "[group-digest wear " in str(ev.get("description") or "")


def written_here(ev: dict, label: str, day: str) -> bool:
    """Our event for this child and day. An invitation from somebody else never counts, whatever it says."""
    return marker(label, day) in str(ev.get("description") or "") and going(ev) \
        and not (ev.get("attendees") and not (ev.get("organizer") or {}).get("self"))


def about(ev: dict, names: set[str]) -> bool:
    """The child's name is in the title, as a word of its own ("לדנה" counts; "לבן" is not a child called בן)."""
    return any(re.search(r"(?<!\w)" + ("[ולבשמהכ]?" if len(n) > 2 else "") + re.escape(n) + r"(?!\w)", _title(ev), re.I)
               for n in names if n)


def going(ev: dict) -> bool:
    if ev.get("status") == "cancelled":
        return False
    return not any(isinstance(a, dict) and a.get("self") and a.get("responseStatus") == "declined"
                   for a in ev.get("attendees") or [])


def covers(ev: dict, day: str) -> bool:
    """The event is on that day, also in the middle of an all-day one that is longer (its end is the day after)."""
    first, stop = calendar_rule._start_day(ev), ev.get("end") or {}
    last = str(stop if isinstance(stop, str) else stop.get("date") or "")[:10]
    return first == day or (not calendar_rule._start_time(ev) and first < day < last)


def no_school(events: list[dict], day: str, names: set[str], others: set[str]) -> bool:
    """A "no school" that names only another child isn't about this one."""
    return any(covers(e, day) and going(e) and NO_SCHOOL.search(_title(e)) and (about(e, names) or not about(e, others))
               for e in events)


def day_events(events: list[dict], day: str, names: set[str]) -> list[dict]:
    """That child's own events on the day: a class, a party. Not this plugin's reminders for the day after."""
    return [e for e in events if covers(e, day) and going(e) and not ours(e)
            and about(e, names) and not TOMORROW.search(_title(e))]


def fetches(title: str, names: set[str]) -> bool:
    """Somebody collects this child: the name comes right after the verb ("pick up Dana", "collect Noname and Dana"),
    inside it ("pick Dana up") or before "pickup". "Pick up cake for Dana" and "Dana: pickup basketball" are not."""
    title = wear_advice.FORGET.sub(" ", title)
    if re.search(r"(?<!\w)(?:cancel\w*|בוטל\w*)|(?<!\w)(?:no|not|don['’]?t|won['’]?t|לא|אין)\s+(?:(?:need|to|longer|more|be|צורך|צריך|צריכים|היום|מחר)\s+)*"
                 r"(?:collect|fetch|pick|get(?!\w)|take|bring|[לה]?(?:לאסוף|איסוף|אוסף|אוספ)|לקחת|להביא)", title, re.I):
        return False
    who = r"(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True) if n) + r")(?!\w)"
    ends = r"\s*(?:$|[,.!@(\-–&+\d]|(?:from|at|and|after|before|for|early|late|today|tomorrow|to|by|with|home|time)(?!\w)|[א-ת])"     # not "pick up Dana costume"
    gap = r"[\s:\-–]+"
    also = r"(?:(?:the\s+)?(?:kids|children)[\s:]+)?(?:\w+\s*(?:,|and|&)\s*){0,4}(?:and\s+)?"
    he_also = (r"(?:מה?(?:גן|בית(?:\s+ה?ספר)?|צהרון|חוג|שיעור|מסיבה)[\s:\-–]+)?"
               r"(?:(?:את|של|ה?ילדים)[\s:\-–]+(?:\w+,\s*){0,4})?(?:\w+\s+(?=ו))?(?:ואת\s+)?ו?")
    place = r"\s(?:.*\s)?מ(?:ה)?(?:גן|בית|צהרון|חוג|שיעור|מסיבה)"
    return any(re.search(r"(?<!\w)" + x, title, re.I) for x in (
        r"(?:collect(?:s|ing)?|fetch(?:es|ing)?|pick(?:ing|s)?[\s-]?up)" + gap + also + who + ends,
        r"pick(?:ing|s)?\s+" + who + r"\s+up(?!\w)", r"(?:get|take|bring)\s+" + who + r"\s+(?:home|from)(?!\w)", r"pick-?up\s+for\s+" + who + ends,
        "[לה]?(?:לאסוף|איסוף|אוסף|אוספת|אוספים|אוספות)" + gap + he_also + who, r"(?:לקחת|להביא)\s+(?:את\s+)?" + who + place,
        who + r"(?:['’]s)?" + gap + r"(?:pick[\s-]?up\s*(?:$|[,.(\-–\d]|(?:from|at|time|by)(?!\w))|איסוף)"))


def _plain(description: str) -> str:
    """A description without what changes on every run (the time it was checked) or in the calendar (markup, spaces)."""
    text = html.unescape(re.sub(r"<[^>]*>", " ", description))
    return " ".join(re.sub(r"(checked at |נבדקה ב-)\d\d:\d\d", "", text).split())


def unnamed(events: list[dict], day: str, everyone: set[str]) -> list[dict]:
    """Activities tomorrow that carry no child's name. Whose they are is never guessed: the person is told, in this
    file's own words (the kind and the time, not the event's title)."""
    out = []
    for e in events:
        title = _title(e)
        if not covers(e, day) or not going(e) or ours(e) or about(e, everyone) or TOMORROW.search(title) or PICKUP.search(title):
            continue
        kinds = wear_advice.activities(title)
        if kinds:
            out.append({"he": kinds[0][1], "en": kinds[0][2], "at": calendar_rule._start_time(e),
                        "key": hashlib.sha256(" ".join(title.split()).lower().encode()).hexdigest()[:16]})
    return out


def last_hour(events: list[dict], day: str, end: int, zone: str, pickups: list[dict] = ()) -> int:
    """The child is out until the last pickup, or until school ends, and then until the last activity ends."""
    home = [int(t[:2]) + (t[3:] != "00") for e in pickups if calendar_rule._start_day(e) == day
            and (t := calendar_rule._start_time(e)) >= "11:00"]     # earlier, and it is the way to school
    end = max(home) if home else end
    for e in events:
        if not calendar_rule._start_time(e):
            continue
        stop = e.get("end") or {}
        raw = str(stop if isinstance(stop, str) else stop.get("dateTime") or "")
        try:
            t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            raw = (t.astimezone(ZoneInfo(zone)) if t.tzinfo else t).isoformat()
        except ValueError:
            continue
        if raw[:10] == day and re.fullmatch(r"\d\d:\d\d", raw[11:16]):
            end = max(end, int(raw[11:13]) + (raw[14:16] != "00"))
        elif raw[:10] > day:
            end = 22
    return min(end, 22)


def one_child(kid: dict, day: str, events: list[dict], weeks: list[dict], cfg: dict, lang: str, data: dict | None,
              checked: str, unknown: bool, others: set[str]) -> tuple[dict | None, bool, bool]:
    """(the event's words or None when there is nothing to dress for, is there a forecast, is there a plan)."""
    d = date.fromisoformat(day)
    mine = [w for w in weeks if w["child"] in kid["names"]]
    lessons = [w["days"][day]["text"] for w in mine if day in w["days"]]
    reminders: list[dict] = []
    for n in sorted(kid["names"]):
        reminders += [e for e in calendar_rule.same_day(events, day, n, reminder_time=remind_at(cfg))
                      if e not in reminders and going(e) and not ours(e)]
    acts = [e for e in day_events(events, day, kid["names"]) if e not in reminders]
    pickups = [e for e in acts if fetches(_title(e), kid["names"])]
    acts = [e for e in acts if e not in pickups]
    planned = bool(lessons or reminders)
    if not planned:
        if no_school(events, day, kid["names"], others):
            return None, False, False
        if d.weekday() not in settings.school_days(cfg.get("school_days") or "", lang) and not acts:
            return None, False, False
    words = [_title(e).partition(": ")[2] for e in reminders]
    notes = [re.sub(r"<[^>]*>", "\n", str(e.get("description") or "")) for e in reminders]
    # a newer message changed the reminder: its title is the latest word on clothes, the plan's page is not
    changed = any(schedule_check.STAMP.search(n) for n in notes)
    start, end = settings.school_hours(cfg.get("school_hours") or "")
    w = wear_advice.weather(hours_of(data, day), start, max(start, last_hour(acts, day, end, settings.time_zone(PRIVATE), pickups)))
    state = "here" if planned else "unknown" if unknown else "late" if kid["planned"] else "none"
    r = wear_advice.build(child=kid["name"], weekday=d.weekday(), lang=lang, plan=lessons + words + notes,
                          said_in=words if changed else lessons + words + notes, events=[_title(e) for e in acts],
                          w=w, checked=checked, plan_state=state)
    r["description"] += "\n" + marker(kid["label"], day) + ("" if w else " no forecast")
    return r, bool(w), planned


def decide(cfg: dict, events: list[dict], weeks: list[dict], data: dict | None, now: datetime, lang: str) -> dict:
    """What to write, for the calendar connector. One event per child and day: an event of ours that is already
    there is updated, never doubled."""
    day = (now.date() + timedelta(days=1)).isoformat()
    zone = settings.time_zone(PRIVATE)
    kids = children(cfg, weeks)
    odd = strangers(kids, weeks, cfg)
    out: dict = {"calendarId": cfg.get("calendar_id", "primary"), "create": [], "update": [], "same": 0, "kept": 0,
                 "twice": [], "unknown_names": odd, "nothing": 0, "no_forecast": 0, "expect": [],
                 "unnamed": unnamed(events, day, set().union(*(k["names"] for k in kids)) if kids else set())}
    begin = max(on_day(now.date(), remind_at(cfg)), _next_five(now))
    for kid in kids:
        r, dry, _ = one_child(kid, day, events, weeks, cfg, lang, data, f"{now:%H:%M}", bool(odd),
                              set().union(*(k["names"] for k in kids if k is not kid)))
        if r is None:
            out["nothing"] += 1
            continue
        out["no_forecast"] += not dry
        found = [e for e in events if written_here(e, kid["label"], day)]
        out["twice"] += [e.get("id") for e in found[1:]]
        want = {"label": kid["label"], "day": day, "summary": r["summary"], "count": max(1, len(found))}
        if not found:
            out["create"].append({
                "summary": r["summary"], "description": r["description"], "startTime": begin.isoformat(),
                "endTime": (begin + timedelta(minutes=15)).isoformat(), "timeZone": zone,
                "availability": "AVAILABILITY_FREE", "notificationLevel": "NONE",
                "overrideReminders": [{"method": "popup", "minutes": 0}]})
        elif not dry and "] no forecast" not in str(found[0].get("description") or ""):
            out["kept"] += 1      # it holds a real forecast from earlier today; "no forecast" would only lose it
            want["summary"] = _title(found[0])
        elif _title(found[0]) == r["summary"] and _plain(str(found[0].get("description") or "")) == _plain(r["description"]):
            out["same"] += 1
        else:
            out["update"].append({"eventId": found[0].get("id"), "summary": r["summary"],
                                  "description": r["description"], "notificationLevel": "NONE"})
        out["expect"].append(want)
    return out


def _next_five(now: datetime) -> datetime:
    """A Mac that woke up late still gives a notification: a few minutes from now, never in the past."""
    t = now.replace(second=0, microsecond=0) + timedelta(minutes=5)
    return t + timedelta(minutes=-t.minute % 5)


def wrong(expect: list[dict], events: list[dict]) -> list[str]:
    """After writing: each child has one event, with the words that were planned. No names: this is printed."""
    out = []
    for n, x in enumerate(expect, 1):
        found = [e for e in events if written_here(e, x["label"], x["day"])]
        eve = (date.fromisoformat(x["day"]) - timedelta(days=1)).isoformat()
        if len(found) != x["count"]:     # a second one from before was told ("twice"), and stays the person's to delete
            out.append(f"CALENDAR child {n}: {len(found)} events instead of {x['count']}")
        elif x["summary"] not in map(_title, found):
            out.append(f"CALENDAR child {n}: the title is not the planned one")
        elif any(calendar_rule._start_day(e) != eve for e in found):
            out.append(f"CALENDAR child {n}: not on the evening before")
    return out


# ---------- commands ----------

def synced_cfg() -> dict | None:
    if settings.sync_if_changed(CONFIG.parent).startswith("not synced"):
        failed("config")     # never go on with old settings, or call it "off"
        return None
    return load_json(CONFIG, {})


def start(force: bool) -> None:
    cfg = synced_cfg()
    if cfg is None:
        return
    now = now_here()
    if off_reason(cfg):
        print("OFF: " + off_reason(cfg))
    elif not_now(cfg, now, force):
        print("NOT_NOW: " + not_now(cfg, now, force))
    elif not force and _when(load_json(FILE, {}), "last_ok") >= on_day(now.date(), remind_at(cfg)) - LEAD - EARLY:
        print("DONE: this evening's advice is in the calendar")
    else:
        day = now.date() + timedelta(days=1)
        print(f"CHECK\nDAY={day}\nFROM={now.date()}T00:00:00\nTO={day}T23:59:59\nZONE={settings.time_zone(PRIVATE)}\n"
              f"CALENDAR={cfg.get('calendar_id', 'primary')}")


def plan(events_file: str, lang: str, force: bool) -> int:
    cfg = synced_cfg()
    if cfg is None:
        return 1
    now = now_here()
    reason = off_reason(cfg) or not_now(cfg, now, force)
    if reason:
        print("STOP: " + reason)
        return 1
    events = _events(events_file)
    data = fetch(settings.weather_place(cfg["weather_place"]))
    r = decide(cfg, events, _weeks(), data, now, lang)
    _save(expect=r.pop("expect"))
    tell_unnamed(r["unnamed"], lang, (now.date() + timedelta(days=1)), quiet=force)
    log(f"{len(r['create'])} to add, {len(r['update'])} to update, {r['same'] + r['kept']} as they are, "
        f"{r['no_forecast']} without a forecast")
    print(json.dumps(r, ensure_ascii=False, indent=1))
    print(f"WEAR: {len(r['create'])} to add, {len(r['update'])} to update")
    return 0


def tell_unnamed(found: list[dict], lang: str, day: date, quiet: bool) -> None:
    """Each event is told once: in Morning, or by the chat the person asked in (quiet)."""
    told = load_json(FILE, {}).get("told", [])
    new = [x for x in found if x["key"] not in told]
    if not new:
        return
    if not quiet:
        what = ", ".join(x[lang] + (f" {x['at']}" if x["at"] else "") for x in new[:5])
        what += f" and {len(new) - 5} more" if len(new) > 5 else ""
        notices.add_status(f"The calendar for {day:%d.%m} has an activity with no child's name I know in its title: {what}. If it is "
                           "your child's, tell me whose, or which nickname the calendar uses. Otherwise ignore this.")
    _save(told=(told + [x["key"] for x in new])[-500:])


def done(events_file: str) -> int:
    expect = load_json(FILE, {}).get("expect")
    if not isinstance(expect, list):
        die("run plan first")
    bad = wrong(expect, _events(events_file))
    if bad:
        print("\n".join(bad) + "\nBLOCKED")
        return 3
    _save(last_ok=now_here().isoformat(timespec="seconds"), why="", expect=None)
    log(f"done, {len(expect)} in the calendar")
    print("WEAR_DONE")
    return 0


def failed(why: str) -> None:
    before = load_json(FILE, {})
    repeat = before.get("why") == why and _when(before, "last_fail") > _when(before, "last_ok")
    log(f"ERROR: {why}")
    if not repeat:
        notices.add_status(f"There is no \"what to wear\" for {now_here().date() + timedelta(days=1):%d.%m}: {WHY[why]}.")
    _save(last_fail=now_here().isoformat(timespec="seconds"), why=why)
    print("WEAR_FAILED")


def show_weather() -> int:
    cfg = synced_cfg()
    place = settings.weather_place((cfg or {}).get("weather_place") or "")
    if not place:
        print("NO_PLACE: add Weather place with coordinates, and sync")
        return 1
    data = fetch(place)
    begin, end = settings.school_hours(cfg.get("school_hours") or "")
    day = (now_here().date() + timedelta(days=1)).isoformat()
    w = wear_advice.weather(hours_of(data, day), begin, end)
    if not w:
        print("NO_FORECAST")
        return 1
    print(f"WEATHER {day}: {w['morning']:.0f} in the morning, {w['noon']:.0f} at {w['noon_hour']}:00, rain up to "
          f"{w['rain']:.0f}%, wind up to {w['wind']:.0f} km/h\nZONE={data.get('timezone')}")
    return 0


def set_name(label: str, name: str, title: bool, drop: bool) -> int:
    """Adds a name; the earlier ones stay. A name two children share would dress one of them for the other's day."""
    cfg, name = load_json(CONFIG, {}), " ".join(name.split())
    kids = {c["label"]: c for c in children(cfg, _weeks())}
    if label not in kids:
        die("no child with that label in the config")
    if not name or len(name) > 40:
        die("a name has 1 to 40 letters")
    have = known_names(cfg, label)
    if drop:
        have = [n for n in have if n != name]
        if (cfg.get("wear_title") or {}).get(label) == name:
            del cfg["wear_title"][label]
    else:
        if any(name.lower() in map(str.lower, c["names"]) for k, c in kids.items() if k != label):
            die("another child already has that name")
        have += [name] if name not in have else []
        if title:
            cfg.setdefault("wear_title", {})[label] = name
    names = cfg["wear_names"] = dict(cfg.get("wear_names") or {})
    names[label] = have
    private_dirs()
    save_json(CONFIG, cfg)
    print(f"NAME_SAVED: {len(have)} added names")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="what to wear tomorrow")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("when")
    p = sub.add_parser("start")
    p.add_argument("--force", action="store_true", help="the person asked for it now")
    p = sub.add_parser("plan")
    p.add_argument("--events", required=True)
    p.add_argument("--lang", required=True, choices=sorted(wear_advice.WORDS))
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("done")
    p.add_argument("--events", required=True)
    p = sub.add_parser("failed")
    p.add_argument("--why", required=True, choices=sorted(WHY))
    sub.add_parser("weather")
    p = sub.add_parser("name")
    p.add_argument("--child", required=True)
    p.add_argument("--as", dest="name", required=True)
    p.add_argument("--title", action="store_true", help="also show this name in the reminder's title")
    p.add_argument("--drop", action="store_true", help="forget this name")
    sub.add_parser("health")
    a = ap.parse_args(argv)
    cfg = load_json(CONFIG, {})
    if a.cmd == "when":
        reason = off_reason(cfg)
        print("OFF: " + reason if reason else f"{on_day(date(2000, 1, 2), remind_at(cfg)) - LEAD:%H:%M}")
    elif a.cmd == "start":
        start(a.force)
    elif a.cmd == "plan":
        return plan(a.events, a.lang, a.force)
    elif a.cmd == "done":
        return done(a.events)
    elif a.cmd == "failed":
        failed(a.why)
    elif a.cmd == "weather":
        return show_weather()
    elif a.cmd == "name":
        return set_name(a.child, a.name, a.title, a.drop)
    else:
        print(health(cfg, load_json(FILE, {}), now_here()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
