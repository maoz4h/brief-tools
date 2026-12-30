"""May this week's reminders go into the calendar with nobody asked? Standard library only, no calendar access.

Only with `Weekly plan: add`. It is stricter than schedule_check.py, which a person stands behind: here every
doubt is a reason to ask. One doubt about any day means nothing at all is added.
"""
from __future__ import annotations

import html
import re
from collections import Counter
from datetime import date, datetime, timedelta

import calendar_rule
import schedule_check as sc

MAX_AHEAD = 14          # a timetable that starts later than this is probably read with the wrong date
BRING = sc.BRING
# words that say nothing about which thing it is
FILLER = sc.VERBS | sc.NOT_A_NAME | sc.EN_SKIP | {
    "נא", "לשיעור", "לכיתה", "בבקשה", "גם", "כל", "אחד", "אחת", "לבית", "הספר", "please", "for", "class", "lesson"}


def _named(week: dict[str, str], header_days: dict[str, str]) -> list[str]:
    """The date in each header must fall on the weekday the header names."""
    out = []
    for day, head in header_days.items():
        first = (sc._words(head) or [""])[0]
        d = date.fromisoformat(day)
        if first not in (sc.HE_DAYS[d.weekday()], sc.EN_DAYS[d.weekday()].lower()):
            out.append(f"DATE {day}: the plan calls this day \"{first}\", and that is another weekday")
    return out


def lost(whole: str, columns: str) -> list[str]:
    """The day columns are cut out of the page by position. Every notebook, folder and "bring" on the whole page
    must be in them the same number of times, or a column was cut wrong; a page with no text can't be compared."""
    out = []
    for page in re.split(r"^--- page \d+ ---$", whole, flags=re.M)[1:]:
        if len(page.strip()) < 20:
            out.append("READING: a page of the plan has no text to read")

    def count(text: str) -> Counter:
        ws = sc._words(text)
        return Counter([sc._thing(w) for w in ws if sc._thing(w)] + ["bring"] * len(BRING.findall(text)))
    body = re.sub(r"^#.*$", "", whole, flags=re.M)
    a, b = count(body), count(re.sub(r"^#.*$", "", columns, flags=re.M))
    out += [f"READING: \"{w}\" is {a[w]} times on the page and {b[w]} times in the day columns"
            for w in sorted(set(a) | set(b)) if a[w] != b[w]]
    return out


def headers(text: str, week_start: str) -> dict[str, str]:
    """{"YYYY-MM-DD": the header line}, dated as parse_days dates it."""
    out = {}
    for line in text.splitlines():
        m = sc.HEAD.match(line)
        if m:
            for day in sc.parse_days(line, week_start):
                if day in out:
                    raise ValueError(f"two columns for {day}")
                out[day] = m.group(1)
    return out


def _bring_parts(lesson: str) -> list[str]:
    """What a lesson asks to bring or wear, cut at commas, plus signs and brackets. The list ends at a full stop,
    or at a line with no such mark after a line that doesn't end with one: from there it is the lesson itself.
    After "bring:" at the end of a line, every line is an item."""
    out = []
    found = list(BRING.finditer(lesson))
    for k, m in enumerate(found):
        end = found[k + 1].start() if k + 1 < len(found) else len(lesson)
        tail = re.split(r"[.!?;](?:\s|$)", lesson[m.end():end], maxsplit=1)[0]
        lines = tail.split("\n")
        if lines[0].strip() == ":":
            out += [p for ln in lines[1:] for p in re.split(r"[,+()•]", ln) if p.strip()]
            continue
        kept = [lines[0]]
        for ln in lines[1:]:
            if _content(" ".join(kept)) and not re.search(r"[,+()]", ln) and not re.search(r"[,+(]\s*$", kept[-1]):
                kept.append(ln)     # may still finish the last item's name
                break
            kept.append(ln)
        out += [p for p in re.split(r"[,+()•]", "\n".join(kept)) if p.strip()]
    return out


def _content(text: str) -> list[str]:
    return [w for w in sc._words(text) if w not in FILLER and not w.isdigit()]


def unsure(week: dict[str, str], day: str, title: str) -> list[str]:
    """Things a lesson asks to bring that the title doesn't name. schedule_check knows notebooks, folders and
    the like; this catches the rest (a magnifying glass, sports shoes). The first two words of such a thing must
    both be in the title: "sports shoes" is not covered by "sports clothes"."""
    have = set()
    for it in sc.items(title):
        have |= sc._set(it) | ({sc._thing(w) for w in sc._words(it)} - {""})
    out = []
    for lesson in sc._lessons(week[day], sc._separator(week)):
        for part in _bring_parts(lesson):
            lines = [ln for ln in part.splitlines() if _content(ln)]
            if not lines:
                continue
            words = _content(part)
            if any(sc._thing(w) for w in words):
                # schedule_check compared the notebook itself; "a notebook and crayons" still has the crayons
                rest = [w for w in _content(lines[0]) if len(w) > 3 and w[0] == "ו" and not sc._thing(w)]
            else:
                rest = _content(lines[0])[:2]
            if any(not sc._has(w, have) for w in rest):
                label = " ".join(rest[:4])
                if label not in out:
                    out.append(label)
    return out


COLOURS = set("אדום אדומה כחול כחולה ירוק ירוקה צהוב צהובה כתום כתומה סגול סגולה ורוד ורודה שחור שחורה לבן לבנה "
              "אפור אפורה חום חומה תכלת טורקיז".split())
KINDS = ("חובר", "מחבר", "תיקי")     # booklet, notebook, folder: a child has several of each


def _tokens(text: str) -> list[str]:
    text = re.sub(r"[֑-ׇ\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", text.lower())
    return re.findall(r"\w+|\n|[^\w\s]", re.sub(r"(?<=\w)['\"׳״’](?=\w)", "", text))


def _same(a: str, b: str) -> bool:
    return a == b or sc._bare(a) == b or a == sc._bare(b) or bool(sc._thing(a) and sc._thing(a) == sc._thing(b))


def _phrase(words: list[str], text: list[str]) -> bool:
    """The words stand next to each other, in this order."""
    n = len(words)
    return bool(n) and any(all(_same(x, y) for x, y in zip(words, text[k:k + n])) for k in range(len(text) - n + 1))


def _mentions(lesson: str) -> list[tuple[str, str, bool]]:
    """(kind, name or "", sure) for each booklet, notebook or folder. Not sure: the name is on the next line."""
    toks, out = _tokens(lesson), []
    for i, t in enumerate(toks):
        thing = sc._thing(t)
        if thing[:4] not in KINDS:
            continue
        k = i + 1
        if toks[k:k + 1] and toks[k] in "-–:":
            k += 1
        broken = toks[k:k + 1] == ["\n"]
        name = (toks[k + broken:k + broken + 1] or [""])[0]
        if not re.fullmatch(r"[^\W\d]\w*", name) or sc._thing(name) or name in sc.NOT_A_NAME:
            name, broken = "", False
        out.append((thing, name, bool(name) and not broken))
    return out


def _volumes(lesson: str) -> list[list[str]]:
    """["paths", "2"] for "paths 2": which booklet of a series. Not page numbers, and not the lesson's first
    line, which holds the class's own number."""
    toks, out, line = _tokens(lesson.strip()), [], 0
    for i, t in enumerate(toks):
        line += t == "\n"
        if not line or not re.fullmatch(r"[1-9]", t):
            continue
        k = i - 1
        if k >= 0 and toks[k] in "+-,":
            k -= 1
        word = toks[k] if k >= 0 else ""
        after = (toks[i + 1:i + 2] or ["\n"])[0]
        if len(word) > 1 and re.fullmatch(r"[^\W\d]+", word) and word not in sc.NOT_A_NAME \
                and (sc._thing(after) or not re.match(r"\w", after)):
            out.append([word, t])
    return out


def strict(week: dict[str, str], day: str, title: str) -> list[str]:
    """What schedule_check lets through because a person looks too: words of an item that only stand apart in
    the lesson ("paths ... 1" for paths 2), a series number left out, one folder standing in for another."""
    sep = sc._separator(week)
    lessons = sc._lessons(week[day], sep)
    texts = [sc._words(x) for x in lessons]
    # "no details in the plan" and "nothing to bring" are about the plan, not words of it: check_events judges them
    have = [[w for w in sc._words(it) if w not in sc.VERBS] for it in sc.items(title)
            if not calendar_rule.says_no_details(it) and not calendar_rule.says_nothing_needed(it)]
    known = {(thing[:4], name) for t in week.values() for x in sc._lessons(t, sep)
             for thing, name, sure in _mentions(x) if sure}
    out = [f"\"{' '.join(it)}\" does not stand together in that day's plan"
           for it in have if not any(_phrase(it, t) for t in texts)]
    for lesson, text in zip(lessons, texts):
        for v in _volumes(lesson):
            if not any(_phrase(v, it) for it in have):
                out.append(f"\"{' '.join(v)}\" is in that day's plan, not in the reminder")
        for thing, name, sure in _mentions(lesson):
            kind = thing[:4]
            of_kind = [it for it in have if any(sc._thing(w)[:4] == kind for w in it)]
            plain = [it for it in have if not any(sc._thing(w) for w in it)]
            if name and (sure or name in COLOURS or (kind, name) in known):
                ok = any(_same(b, name) for it in of_kind for a, b in zip(it, it[1:]) if sc._thing(a)[:4] == kind) \
                    or any(_same(w, name) for it in plain for w in it)
            else:   # just "a folder": that word alone, or the one this same lesson names
                ok = any(len(it) == 1 or _phrase(it, text) for it in of_kind)
                name = ""
            if not ok:
                out.append(f"\"{(thing + ' ' + name).strip()}\" is in that day's plan, not in the reminder")
    return list(dict.fromkeys(out))


def describe_day(text: str, sep: str | None, note: str) -> str:
    """The day's lessons in the plan's own words, as plain text: a calendar shows HTML, so none gets through."""
    rows = []
    for lesson in sc._lessons(text, sep):
        row = " ".join(re.sub(r"\)\s*([^()]*?)\s*\(", r" (\1) ", lesson).split())   # right-to-left text comes with turned brackets
        rows.append("• " + html.escape(row, quote=False))
    return "\n".join(rows)[:3000] + "\n" + note


def plan(*, text: str, week_start: str, child: str, titles: dict, events: list[dict], zone: str,
         reminder_time: str, now: datetime, note: str) -> dict:
    """{"add": [events to create], "check": {day: title} to read back after adding, "passed": [days whose evening is over], "same": [days already there],
    "ask": [reasons]}. With any reason, "add" is empty."""
    ask: list[str] = []
    try:
        week = sc.parse_days(text, week_start)
        heads = headers(text, week_start)
    except ValueError as e:
        return {"add": [], "check": {}, "passed": [], "same": [], "ask": [f"DATE: {e}"]}
    start = date.fromisoformat(week_start)
    if not week:
        ask.append("DATE: the plan has no days")
    ask += _named(week, heads)
    for day in week:
        if not start <= date.fromisoformat(day) < start + timedelta(days=7):
            ask.append(f"DATE {day}: outside the week that starts on {week_start}")
    if start > now.date() + timedelta(days=MAX_AHEAD):
        ask.append(f"DATE: the week starts more than {MAX_AHEAD} days from now")
    for day in titles:
        if day not in week:
            ask.append(f"WRONG {day}: not a day of this plan")
    add, passed, same = [], [], []
    sep = sc._separator(week)
    for day, column in week.items():
        d = date.fromisoformat(day)
        title = titles.get(day)
        if title is None:
            # a day left out must really have nothing to bring
            ask += sc.describe(day, sc.check_day(week, day, ""))
            ask += [f"UNSURE {day}: \"{u}\" is in that day's plan, and the day has no reminder" for u in unsure(week, day, "")]
            ask += [f"UNSURE {day}: {u}" for u in strict(week, day, "")]
            continue
        title = str(title)
        head = title.partition(": ")[0]
        if not sc.own_reminders([{"summary": title}], child) or not calendar_rule._day_tag(head, d):
            ask.append(f"TITLE {day}: it must start with \"{child} tomorrow (<that weekday>): \" in the person's language")
            continue
        if not sc.items(title) or len(title) > 400 or "\n" in title:
            ask.append(f"TITLE {day}: no items, or not one short line")
            continue
        ask += sc.describe(day, sc.check_day(week, day, title))
        ask += [f"UNSURE {day}: \"{u}\" is in that day's plan, not in the reminder" for u in unsure(week, day, title)]
        ask += [f"UNSURE {day}: {u}" for u in strict(week, day, title)]
        there = calendar_rule.same_day(events, day, child, reminder_time=reminder_time)
        if there:
            if len(there) == 1 and (there[0].get("summary") or there[0].get("title")) == title:
                same.append(day)
            else:
                ask.append(f"CALENDAR {day}: another reminder for {child} is already there")
            continue
        eve = (d - timedelta(days=1)).isoformat()
        begin = datetime.fromisoformat(f"{eve}T{reminder_time}:00")
        if begin <= now:
            passed.append(day)
            continue
        add.append({"day": day, "summary": title, "description": describe_day(column, sep, note),
                    "startTime": begin.isoformat(), "endTime": (begin + timedelta(minutes=15)).isoformat(),
                    "timeZone": zone, "availability": "AVAILABILITY_FREE", "notificationLevel": "NONE",
                    "overrideReminders": [{"method": "popup", "minutes": 0}]})
    check = {day: str(titles[day]) for day in same + [e["day"] for e in add]}
    return {"add": [] if ask else add, "check": {} if ask else check, "passed": passed, "same": same, "ask": list(dict.fromkeys(ask))}


def exact(planned: dict, events: list[dict], child: str, reminder_time: str) -> list[str]:
    """After adding: each planned day has one reminder, word for word, on its evening at the reminder time."""
    out = []
    for day, title in planned.items():
        eve = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        found = sc.own_reminders(calendar_rule.same_day(events, day, child, reminder_time=reminder_time), child)
        if len(found) != 1:
            out.append(f"CALENDAR {day}: {len(found)} reminders instead of one")
        elif (found[0].get("summary") or found[0].get("title")) != title:
            out.append(f"CALENDAR {day}: the title is not the one that was checked")
        elif (calendar_rule._start_day(found[0]), calendar_rule._start_time(found[0])) != (eve, reminder_time):
            out.append(f"CALENDAR {day}: not on {eve} at {reminder_time}")
    return out
