"""The calendar rule for a dated notice or a schedule day, as a helper. Standard library only.
It never calls the calendar: it reads what the calendar connector returned and says what to offer.

  calendar_rule.py decide --notice notice.json --events events.json
        notice: {"day": "YYYY-MM-DD", "child": "<label>", "title": "...", "items": ["...", ...],
                 "line": "<the day's full line>", "source": "<group or schedule>", "today": "YYYY-MM-DD",
                 "reminder_time": "HH:MM"}   (REMINDER_TIME from status; default 20:00)
        events: the list_events result for the evening before and the day itself (a list, or {"events": [...]})
        prints one JSON object:
          {"action": "add"}                                   nothing there yet: offer to add it
          {"action": "skip", "event_id": ...}                 the same event is already there
          {"action": "offer_update", "event_id": ..., "question": ..., "update": {...}}
                a reminder this skill made for the same child and day is already there: never a second
                event. Ask the question (it shows the reminder's title now and after); only on the person's yes call update_event with "update" as it is
                (notificationLevel NONE, so nobody is pinged by the change).

The rule (2026-12-17): a newer notice for a day that already has a reminder is offered as an update of that
event, never a second event, and never changed without a yes. The newer message wins where the two conflict;
items the newer message doesn't contradict stay.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

REMINDER_TIME = "20:00"   # the default evening reminder time ("Reminder time" in the config)


def _start_day(ev: dict) -> str:
    s = ev.get("start") or {}
    if isinstance(s, str):
        return s[:10]
    return (s.get("date") or s.get("dateTime") or "")[:10]


def _items(text: str) -> list[str]:
    """The items after the first ': ' of a title, split on commas."""
    _, sep, rest = text.partition(": ")
    return [x.strip() for x in (rest if sep else "").split(",") if x.strip()]


HE_DAYS = ("שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון")   # Monday first, as date.weekday()
EN_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


# A plan that names no things to bring gives no details; that is not the same as "nothing is needed".
_TAIL = r"(?:\s+(?:מיוחד|מיוחדים|נוסף|נוספים|כלשהו|להביא|מהבית|מחר|היום|needed|required|necessary|is needed|to bring|today|tomorrow))*" \
        r"\s*(?=$|[.,;:!?()<\-–])"
_NO_NEED = r"(?:אין\s+צורך|לא\s+צריך|לא\s+צריכים|לא\s+נדרש)"
_WHAT = r"(?:שום\s+)?(?:ציוד|דברים|דבר|משהו|כלום)"
_NOTHING = re.compile(
    r"(?<!\w)(?:(?:אין|ללא|בלי)\s+" + _WHAT + "|" + _NO_NEED + r"\s+(?:ב|להביא\s+)?" + _WHAT
    + "|(?:" + _NO_NEED + r"|אין\s+מה)\s+להביא"
    r"|no\s+(?:special\s+|extra\s+|particular\s+)?(?:equipment|gear|items?|things?|supplies)"
    r"|nothing(?:\s+(?:special|extra|is|else))*\s+(?:to\s+bring|needed|required|special)|nothing\s+special"
    r"|(?:no\s+need|(?:don['’]t|do\s+not|not)\s+need)\s+(?:to\s+bring\s+)?(?:anything|equipment|any\s+equipment))"
    + _TAIL, re.I)
_NO_DETAILS = re.compile(r"\s*(?:אין\s+פרטים\s+בתכנון|(?:the\s+plan\s+gives\s+)?no\s+details(?:\s+in\s+the\s+plan)?)\s*\.?\s*", re.I)


def says_nothing_needed(text: str) -> bool:
    """The text claims that nothing has to be brought ("no special equipment"). "No need to bring a notebook"
    is about the notebook only, so it doesn't count."""
    return bool(nothing_claims(" ".join(text.split())))


def nothing_claims(text: str) -> list[str]:
    """The claims themselves, line by line."""
    return [m.group().strip() for ln in text.splitlines() for m in _NOTHING.finditer(ln.strip())]


def says_no_details(item: str) -> bool:
    """The item is "אין פרטים בתכנון" / "no details in the plan"."""
    return bool(_NO_DETAILS.fullmatch(item))


def _start_time(ev: dict) -> str:
    """HH:MM of a timed event in its own zone, "" for an all-day event."""
    s = ev.get("start") or {}
    raw = s if isinstance(s, str) else (s.get("dateTime") or "")
    return raw[11:16] if len(raw) >= 16 and raw[10] in "T " else ""


def _day_tag(title: str, d: date) -> bool:
    """The title carries "(<weekday of d>)", as the skill's own reminders do: "(שני)", "(יום שני)", "(Monday)"."""
    he, en = HE_DAYS[d.weekday()], EN_DAYS[d.weekday()]
    return bool(re.search(r"\((?:יום\s+)?" + he + r"(?=[\s)]|$)", title)
                or re.search(r"\(" + en + r"(?=[\s),.]|$)", title, re.I))


def same_day(events: list[dict], day: str, child: str, notice_title: str = "",
             reminder_time: str = REMINDER_TIME) -> list[dict]:
    """The reminders this skill made for this child and day, and only those: a title "<child> ...: <items>",
    and either a timed event on the evening before at or after the reminder time, or the day's own weekday tag
    in the title. A timed event on the day itself at or after the reminder time is the next day's reminder,
    never this one. A notice for no particular child matches only the very same event."""
    d = date.fromisoformat(day)
    eve = (d - timedelta(days=1)).isoformat()
    out = []
    for ev in events:
        start, at = _start_day(ev), _start_time(ev)
        if start not in (eve, day):
            continue
        title = ev.get("summary") or ev.get("title") or ""
        if not child:
            if title == notice_title:
                out.append(ev)
            continue
        if not title.startswith(child + " ") or ": " not in title or not _items(title):
            continue  # another child's event, or not one of this skill's reminders (no ": items")
        if start == day and at and at >= reminder_time:
            continue  # the reminder for the day after
        evening_reminder = start == eve and at and at >= reminder_time
        if evening_reminder or _day_tag(title.partition(": ")[0], d):
            out.append(ev)
    return out


def merge(old_items: list[str], new_items: list[str], drop: list[str] | None = None) -> list[str]:
    """Old items the newer notice doesn't drop, then the newer notice's items, each once. Once a newer notice
    names something, "no details in the plan" or "nothing to bring" is no longer true and goes."""
    drop = {d.strip() for d in (drop or [])}
    empty = lambda x: says_no_details(x) or says_nothing_needed(x)  # noqa: E731
    named = any(not empty(x) for x in new_items)
    out = [x for x in old_items if x not in drop and not (named and empty(x))]
    for x in new_items:
        if x not in out:
            out.append(x)
    return out


def decide(notice: dict, events: list[dict]) -> dict:
    found = same_day(events, notice["day"], notice.get("child", ""), notice.get("title", ""),
                     notice.get("reminder_time") or REMINDER_TIME)
    if not found:
        return {"action": "add"}
    ev = found[0]
    title = ev.get("summary") or ev.get("title") or ""
    old = _items(title)
    new = notice.get("items") or _items(notice.get("title", ""))
    merged = merge(old, new, notice.get("drop"))
    if title == notice.get("title") or merged == old:
        return {"action": "skip", "event_id": ev.get("id"), "reason": "already in the calendar"}
    head = title.partition(": ")[0] if ": " in title else notice.get("title", "").partition(": ")[0]
    today = date.fromisoformat(notice.get("today") or date.today().isoformat())
    stamp = f"(עודכן {today:%d.%m} לפי {notice.get('source', 'הודעה חדשה')})"
    desc = (ev.get("description") or "").rstrip()
    line = notice.get("line", "")
    desc = "\n".join(x for x in (desc, line, stamp) if x)
    d = date.fromisoformat(notice["day"])
    return {
        "action": "offer_update",
        "event_id": ev.get("id"),
        "question": f"לעדכן את התזכורת של {d:%d.%m}?\nעכשיו: {title}\nאחרי: {head}: {', '.join(merged)}",
        "old_title": title,
        "update": {"eventId": ev.get("id"), "summary": f"{head}: {', '.join(merged)}", "description": desc,
                   "notificationLevel": "NONE"},
        "more_events_that_day": len(found) - 1,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="calendar_rule.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("decide")
    p.add_argument("--notice", required=True)
    p.add_argument("--events", required=True)
    a = ap.parse_args(argv)
    notice = json.loads(Path(a.notice).read_text("utf-8"))
    events = json.loads(Path(a.events).read_text("utf-8"))
    if isinstance(events, dict):
        events = events.get("events") or events.get("items") or []
    print(json.dumps(decide(notice, events), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
