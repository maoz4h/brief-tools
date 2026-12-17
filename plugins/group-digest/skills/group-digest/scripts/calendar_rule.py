"""The calendar rule for a dated notice or a schedule day, as a helper. Standard library only.
It never calls the calendar: it reads what the calendar connector returned and says what to offer.

  calendar_rule.py decide --notice notice.json --events events.json
        notice: {"day": "YYYY-MM-DD", "child": "<label>", "title": "...", "items": ["...", ...],
                 "line": "<the day's full line>", "source": "<group or schedule>", "today": "YYYY-MM-DD"}
        events: the list_events result for the evening before and the day itself (a list, or {"events": [...]})
        prints one JSON object:
          {"action": "add"}                                   nothing there yet: offer to add it
          {"action": "skip", "event_id": ...}                 the same event is already there
          {"action": "offer_update", "event_id": ..., "question": ..., "update": {...}}
                an event for the same child and day is already there: never a second event. Ask the
                question; only on the person's yes call update_event with "update" as it is
                (notificationLevel NONE, so nobody is pinged by the change).

The rule (2026-12-17): a newer notice for a day that already has a reminder is offered as an update of that
event, never a second event, and never changed without a yes. The newer message wins where the two conflict;
items the newer message doesn't contradict stay.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path


def _start_day(ev: dict) -> str:
    s = ev.get("start") or {}
    if isinstance(s, str):
        return s[:10]
    return (s.get("date") or s.get("dateTime") or "")[:10]


def _items(text: str) -> list[str]:
    """The items after the first ': ' of a title, split on commas."""
    _, sep, rest = text.partition(": ")
    return [x.strip() for x in (rest if sep else "").split(",") if x.strip()]


def same_day(events: list[dict], day: str, child: str, notice_title: str = "") -> list[dict]:
    """Events for this child on this day: a reminder on the evening before, or an event on the day itself."""
    eve = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    out = []
    for ev in events:
        if _start_day(ev) not in (eve, day):
            continue
        title = ev.get("summary") or ev.get("title") or ""
        if child:
            if title != child and not title.startswith(child + " "):
                continue  # another child's reminder (or another event) that day
        elif title != notice_title:
            continue      # a notice for no particular child matches only the very same event
        out.append(ev)
    return out


def merge(old_items: list[str], new_items: list[str], drop: list[str] | None = None) -> list[str]:
    """Old items the newer notice doesn't drop, then the newer notice's items, each once."""
    drop = {d.strip() for d in (drop or [])}
    out = [x for x in old_items if x not in drop]
    for x in new_items:
        if x not in out:
            out.append(x)
    return out


def decide(notice: dict, events: list[dict]) -> dict:
    found = same_day(events, notice["day"], notice.get("child", ""), notice.get("title", ""))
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
        "question": f"לעדכן את התזכורת של {d:%d.%m}?",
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
