"""Does an evening reminder hold the things of its own day? Standard library only, no calendar access.

A weekly timetable is easy to read across columns, so one day's reminder can end up with the next day's
things. This compares each reminder with that day's column (timetable.py's day file):
  wrong    an item of the reminder that no single lesson of that day mentions
  missing  a notebook, folder and so on that the day's column names and the reminder doesn't
Used by digest.py: schedule-check (before adding), schedule-done (reads the calendar back) and
schedule-tomorrow (each evening).
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date

HEAD = re.compile(r"^=====\s*(.*?)\s*$")
DAY_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
STAMP = re.compile(r"\(עודכן \d\d\.\d\d")      # calendar_rule.py's mark on a reminder a newer message changed
PREFIX = "ובהלכש"
# Things to bring. The first group takes the word after it ("מחברת אדומה"), the second stands alone.
NAMED = ("חוברת", "מחברת", "תיקיית", "תיק")
ALONE = ("תיקייה", "תיקיה", "לוח", "טוש", "מחק", "קלמר", "כובע", "בקבוק")
ENGLISH = ("notebook", "workbook", "folder", "binder", "booklet")   # these take the word before
NOT_A_NAME = {"מס", "מספר", "עם", "של", "את", "או", "וגם", "עמ", "עמוד"}
EN_SKIP = {"the", "a", "an", "and", "or", "your", "bring", "with", "in", "to", "of"}


def _words(text: str) -> list[str]:
    text = re.sub(r"[֑-ׇ‎‏‪-‮⁦-⁩]", "", text)
    text = re.sub(r"(?<=\w)['\"׳״’](?=\w)", "", text)
    return re.findall(r"\w+", text.lower())


def _bare(word: str) -> str:
    """Without one Hebrew prefix letter: "במחברת" is "מחברת"."""
    return word[1:] if len(word) > 3 and word[0] in PREFIX else word


def _has(word: str, words: set[str]) -> bool:
    return word in words or _bare(word) in words


def _set(text: str) -> set[str]:
    ws = _words(text)
    return set(ws) | {_bare(w) for w in ws}


def parse_days(text: str, week: str) -> dict[str, str]:
    """{"YYYY-MM-DD": the day's column}. The year is the one that puts the date nearest to `week`."""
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
        if not d:
            continue
        options = []
        for y in (near.year - 1, near.year, near.year + 1):
            try:
                options.append(date(y, int(d.group(2)), int(d.group(1))))
            except ValueError:
                pass
        if options:
            cur = min(options, key=lambda x: abs((x - near).days)).isoformat()
            out[cur] = []
    return {d: "\n".join(v).strip() for d, v in out.items()}


def _separator(week: dict[str, str]) -> str | None:
    """The line that opens every lesson (the teacher's name): by far the most repeated one."""
    lines = Counter(ln.strip() for t in week.values() for ln in t.splitlines() if len(_words(ln)) > 1)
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
    need = _words(part)
    return bool(need) and any(all(_has(w, s) for w in need) for s in map(_set, lessons))


def things(lesson: str) -> list[tuple[str, str]]:
    """(thing, its name or "") for each thing to bring that a lesson names."""
    toks = re.findall(r"\w+|[^\w\s]", re.sub(r"(?<=\w)['\"׳״’](?=\w)", "", lesson.lower()))
    out = []
    for i, t in enumerate(toks):
        base = t if t in NAMED + ALONE + ENGLISH else _bare(t)
        if base in NAMED:
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            plain = _bare(nxt) if _bare(nxt) in NAMED + ALONE else nxt
            named = re.fullmatch(r"\w+", nxt) and not nxt.isdigit() and plain not in NAMED + ALONE \
                and nxt not in NOT_A_NAME
            out.append((base, nxt if named else ""))
        elif base in ALONE:
            out.append((base, ""))
        elif base in ENGLISH:
            prev = toks[i - 1] if i else ""
            out.append((base, prev if re.fullmatch(r"[^\W\d]\w*", prev) and prev not in EN_SKIP else ""))
    return list(dict.fromkeys(out))


def _label(thing: str, name: str) -> str:
    return (f"{name} {thing}" if thing in ENGLISH else f"{thing} {name}").strip()


def items(title: str) -> list[str]:
    _, sep, rest = title.partition(": ")
    return [x.strip() for x in re.split(r"[,+]", rest if sep else "") if x.strip()]


def check_day(week: dict[str, str], day: str, title: str, description: str = "",
              not_needed: list[str] | tuple = ()) -> dict:
    sep = _separator(week)
    lessons = _lessons(week[day], sep)
    updated = bool(STAMP.search(description or ""))
    wrong = []
    for it in items(title):
        if _in_day(it, lessons):
            continue
        others = [d for d, t in week.items() if d != day and _in_day(it, _lessons(t, sep))]
        if updated and not others:
            continue   # a newer message added it; the timetable can't know it
        wrong.append({"item": it, "other_days": others})
    have = _set(" ".join(items(title)))
    missing = []
    for lesson in lessons:
        for thing, name in things(lesson):
            if name:
                ok = _has(name, have)
            else:   # "תיקייה" is covered by "תיקיית שירים"
                ok = any(w[:4] == thing[:4] for w in have)
            label = _label(thing, name)
            if not ok and label not in missing and label not in not_needed:
                missing.append(label)
    return {"wrong": wrong, "missing": missing}


def describe(day: str, r: dict) -> list[str]:
    out = []
    for w in r["wrong"]:
        where = f" (it is in {', '.join(w['other_days'])})" if w["other_days"] else ""
        out.append(f"WRONG {day}: \"{w['item']}\" is not in that day's plan{where}")
    out += [f"MISSING {day}: \"{m}\" is in that day's plan, not in the reminder" for m in r["missing"]]
    return out
