"""Does an evening reminder hold the things of its own day? Standard library only, no calendar access.

A weekly timetable is easy to read across columns, so one day's reminder can end up with the next day's
things. This compares each reminder with that day's column (timetable.py's day file):
  wrong    an item of the reminder that no single lesson of that day mentions
  missing  a notebook, folder and so on that the day's column names and the reminder doesn't
A plan that only names activities gives no details about what to bring. A reminder may then say that
("אין פרטים בתכנון"), and may say that nothing is needed only when the plan itself does.
Used by digest.py: schedule-check (before adding), schedule-done (reads the calendar back) and
schedule-tomorrow (each evening).
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta

from calendar_rule import EN_DAYS, HE_DAYS, nothing_claims, says_no_details, says_nothing_needed

HEAD = re.compile(r"^=====\s*(.*?)\s*$")
DAY_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
STAMP = re.compile(r"\(עודכן \d\d\.\d\d")      # calendar_rule.py's mark on a reminder a newer message changed
PREFIX = "ובהלכש"
# Things to bring. The first group takes the word after it ("מחברת אדומה"), the second stands alone.
NAMED = ("חוברת", "מחברת", "תיקיית", "תיק")
ALONE = ("תיקייה", "תיקיה", "לוח", "טוש", "מחק", "קלמר", "כובע", "בקבוק")
ENGLISH = ("notebook", "workbook", "folder", "binder", "booklet")   # these take the word before
PLURAL = {"חוברות": "חוברת", "מחברות": "מחברת", "תיקיות": "תיקייה", "תיקים": "תיק", "לוחות": "לוח",
          "טושים": "טוש", "מחקים": "מחק", "כובעים": "כובע", "בקבוקים": "בקבוק",
          **{f"{w}s": w for w in ENGLISH}}
NOT_A_THING = {("לוח", "הכפל"), ("לוח", "השנה")}   # a multiplication table, a calendar
VERBS = {"להביא", "ללבוש", "לבוא", "יש", "bring", "wear"}
NOT_A_NAME = {"מס", "מספר", "עם", "של", "את", "או", "וגם", "עמ", "עמוד"}
BRING = re.compile(r"(?<!\w)(?:[ושל]?להביא|[ול]?הביאו|תביאו|מביאים|ללבוש|לבשו|ציוד|bring|wear|equipment)(?!\w)", re.I)
# "no equipment", "no need to bring": here these words ask for nothing
NOT_ASKED = re.compile(r"(?<!\w)(?:(?:אין|ללא|בלי)\s+(?:שום\s+)?ציוד|(?:אין\s+צורך|לא\s+צריך|לא\s+צריכים|לא\s+נדרש|אין\s+מה)"
                       r"\s+(?:להביא(?:\s+(?:שום\s+)?ציוד)?|ציוד)"
                       r"|no\s+(?:\w+\s+)?equipment|no\s+need\s+to\s+bring(?:\s+(?:any\s+)?equipment)?|nothing\s+to\s+bring)(?!\w)", re.I)
EN_SKIP = {"the", "a", "an", "and", "or", "your", "bring", "with", "in", "to", "of"}


def _words(text: str) -> list[str]:
    text = re.sub(r"[֑-ׇ‎‏‪-‮⁦-⁩]", "", text)
    text = re.sub(r"(?<=\w)['\"׳״’](?=\w)", "", text)
    return re.findall(r"\w+", text.lower())


def _bare(word: str) -> str:
    """Without one Hebrew prefix letter: "במחברת" is "מחברת"."""
    return word[1:] if len(word) > 3 and word[0] in PREFIX else word


def _thing(word: str) -> str:
    """The thing a word names, in the singular and without up to two prefix letters, or ""."""
    for w in (word, word[1:] if word[:1] in PREFIX else "", word[2:] if set(word[:2]) <= set(PREFIX) else ""):
        w = PLURAL.get(w, w)
        if w in NAMED + ALONE + ENGLISH:
            return w
    return ""


def _has(word: str, words: set[str]) -> bool:
    return word in words or _bare(word) in words


def _set(text: str) -> set[str]:
    ws = _words(text)
    return set(ws) | {_bare(w) for w in ws}


def parse_days(text: str, week: str) -> dict[str, str]:
    """{"YYYY-MM-DD": the day's column}. The year is the one that puts the date nearest to `week`; a day
    with no date in its header gets it from its name. ValueError when a day can't be placed."""
    near = date.fromisoformat(week)
    out: dict[str, list[str]] = {}
    cur = None
    for line in text.splitlines():
        m = HEAD.match(line)
        if not m:
            if cur is not None:
                out[cur].append(line)
            continue
        cur = None
        d = DAY_DATE.search(m.group(1))
        options = []
        for y in (near.year - 1, near.year, near.year + 1) if d else ():
            try:
                options.append(date(y, int(d.group(2)), int(d.group(1))))
            except ValueError:
                pass
        if not options:
            first = (_words(m.group(1)) or [""])[0]
            options = [x for x in (near + timedelta(days=k) for k in range(7))
                       if first in (HE_DAYS[x.weekday()], EN_DAYS[x.weekday()].lower())]
        if not options:
            raise ValueError(f"no date for the day {m.group(1)!r}")
        cur = min(options, key=lambda x: abs((x - near).days)).isoformat()
        out.setdefault(cur, [])
    return {d: "\n".join(v).strip() for d, v in out.items()}


def _separator(week: dict[str, str]) -> str | None:
    """The line that opens every lesson (the teacher's name): by far the most repeated one."""
    lines = Counter(ln.strip() for t in week.values() for ln in t.splitlines()
                    if len(_words(ln)) > 1 and not things(ln))
    top = lines.most_common(1)
    return top[0][0] if top and top[0][1] >= max(3, len(week)) else None


def _lessons(text: str, sep: str | None) -> list[str]:
    if not sep:
        return [text]
    out, cur = [], []
    for ln in text.splitlines():
        if ln.strip() == sep:
            out.append("\n".join(cur))
            cur = []
        else:
            cur.append(ln)
    out.append("\n".join(cur))
    return [x for x in out if x.strip()]


def _in_day(part: str, lessons: list[str]) -> bool:
    need = [w for w in _words(part) if w not in VERBS]
    # "notebook" is fine for a lesson that says "notebooks"
    return bool(need) and any(all(_has(w, s | {_thing(x) for x in s if x in PLURAL}) for w in need)
                              for s in map(_set, lessons))


def things(lesson: str) -> list[tuple[str, str, bool]]:
    """(thing, its name or "", sure) for each thing to bring that a lesson names. Not sure: the name is the
    first word of the next line, which may be the start of something else."""
    toks = re.findall(r"\w+|\n|[^\w\s]", re.sub(r"(?<=\w)['\"׳״’](?=\w)", "", lesson.lower()))
    out = []
    for i, t in enumerate(toks):
        thing = _thing(t)
        after = toks[i + 1:i + 3]
        broken = after[:1] == ["\n"]
        nxt = (after[1:] if broken else after[:1] or [""]) or [""]
        nxt = nxt[0]
        if not thing or (thing, nxt) in NOT_A_THING:
            continue
        name, sure = "", True
        if thing in NAMED:
            if re.fullmatch(r"\w+", nxt) and not nxt.isdigit() and not _thing(nxt) and nxt not in NOT_A_NAME:
                name, sure = nxt, not broken
        elif thing in ENGLISH:
            prev = toks[i - 1] if i else ""
            if re.fullmatch(r"[^\W\d]\w*", prev) and prev not in EN_SKIP and not _thing(prev):
                name = prev
        out.append((thing, name, sure))
    return list(dict.fromkeys(out))


def day_kind(week: dict[str, str], day: str) -> str:
    """"things": the day names something to bring. "nothing": every lesson says that nothing is needed.
    "no_details": neither, so nobody can tell from the plan. An empty day is "no_details" too."""
    sep = _separator(week)
    lessons = _lessons(week[day], sep)
    if any(things(x) or BRING.search(NOT_ASKED.sub(" ", x)) for x in lessons):
        return "things"
    if not sep and len([ln for ln in week[day].splitlines() if ln.strip()]) > 2:
        return "no_details"   # maybe several lessons, and nothing shows where one ends: whose claim is it?
    return "nothing" if lessons and all(says_nothing_needed(x) for x in lessons) else "no_details"


def activities(week: dict[str, str], day: str) -> list[str]:
    """What the day's plan names: the first line of each lesson, without the class number after the dash."""
    sep = _separator(week)
    lines = [x.strip().splitlines()[0] for x in _lessons(week[day], sep)] if sep else week[day].splitlines()
    names = (re.split(r"\s[-–]\s", " ".join(ln.split()))[0][:60] for ln in lines)
    return list(dict.fromkeys(n for n in names if _words(n)))[:12]


def no_details_line(week: dict[str, str], day: str) -> str:
    """One line for a day that names nothing to bring, or "" for a day that does."""
    kind, names = day_kind(week, day), ", ".join(activities(week, day))
    if kind == "things":
        return ""
    if kind == "nothing":
        return f"NOTHING_NEEDED {day}: the plan itself says so. It names: {names}"
    return (f"NO_DETAILS {day}: the plan doesn't say what to bring; say that, never that nothing is needed. "
            + (f"It names: {names}" if names else "It names no activity"))


def _covered(thing: str, name: str, sure: bool, title_items: list[str]) -> bool:
    """One item of the title names this thing: its name next to the same thing word ("מחברת ירוקה"), or its
    name with no thing word ("ארנב וחברים 2")."""
    for it in title_items:
        kinds = {_thing(w)[:4] for w in _words(it)} - {""}
        if thing[:4] in kinds:
            if not name or _has(name, _set(it)) or (not sure and len(_words(it)) == 1):
                return True
        elif name and not kinds and _has(name, _set(it)):
            return True
    return False


def _label(thing: str, name: str) -> str:
    return (f"{name} {thing}" if thing in ENGLISH else f"{thing} {name}").strip()


def items(title: str) -> list[str]:
    _, sep, rest = title.partition(": ")
    return [x.strip() for x in re.split(r"[,+]", rest if sep else "") if x.strip()]


def own_reminders(events: list[dict], child: str) -> list[dict]:
    """Only "<child> tomorrow ...: <items>" titles: not a class at 20:00, not a child with a longer name."""
    head = re.compile(re.escape(child) + r"\s+(מחר|tomorrow)\b", re.I)
    return [e for e in events if head.match(e.get("summary") or e.get("title") or "")]


def check_day(week: dict[str, str], day: str, title: str, description: str = "",
              not_needed: list[str] | tuple = ()) -> dict:
    return check_events(week, day, [{"summary": title, "description": description}], not_needed)


_WHY = {"things": "the plan names things to bring that day",
        "nothing": "the plan itself says that nothing is needed",
        "no_details": "the plan doesn't say that; it gives no details about what to bring"}


def check_events(week: dict[str, str], day: str, events: list[dict], not_needed: list[str] | tuple = ()) -> dict:
    """All of one day's reminders together. In a reminder that a newer message changed, an item the timetable
    doesn't know is fine, and one left out is only a note: the message may have cancelled it."""
    sep = _separator(week)
    lessons = _lessons(week[day], sep)
    wrong, have, updated = [], [], False
    kind = day_kind(week, day)
    for ev in events:
        stamped = bool(STAMP.search(ev.get("description") or ""))
        updated = updated or stamped
        for claim in nothing_claims(ev.get("description") or ""):   # there, only in the plan's own words
            if not stamped and kind != "nothing" and not _in_day(claim, lessons):
                wrong.append({"item": claim, "other_days": [], "why": _WHY[kind]})
        for it in items(ev.get("summary") or ev.get("title") or ""):
            if says_no_details(it) or says_nothing_needed(it):
                if not stamped and kind != ("no_details" if says_no_details(it) else "nothing"):
                    wrong.append({"item": it, "other_days": [], "why": _WHY[kind]})
                continue
            have.append(it)
            if _in_day(it, lessons):
                continue
            others = [d for d, t in week.items() if d != day and _in_day(it, _lessons(t, sep))]
            if not stamped or others:
                wrong.append({"item": it, "other_days": others})
    missing = []
    for lesson in lessons:
        for thing, name, sure in things(lesson):
            label = _label(thing, name)
            if not _covered(thing, name, sure, have) and label not in missing and label not in not_needed:
                missing.append(label)
    return {"wrong": wrong, "missing": [] if updated else missing, "notes": missing if updated else []}


def describe(day: str, r: dict) -> list[str]:
    out = []
    for w in r["wrong"]:
        if w.get("why"):
            out.append(f"WRONG {day}: \"{w['item']}\": {w['why']}")
            continue
        where = f" (it is in {', '.join(w['other_days'])})" if w["other_days"] else ""
        out.append(f"WRONG {day}: \"{w['item']}\" is not in that day's plan{where}")
    out += [f"MISSING {day}: \"{m}\" is in that day's plan, not in the reminder" for m in r["missing"]]
    return out


def note_lines(day: str, r: dict) -> list[str]:
    """Things a reminder changed by a newer message leaves out: said, never a reason to stop."""
    return [f"NOTE {day}: \"{m}\" is in that day's plan; a newer message changed this reminder"
            for m in r.get("notes", ())]
