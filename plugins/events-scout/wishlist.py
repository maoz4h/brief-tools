#!/usr/bin/env python3
"""The wishlist's bookkeeping for events-scout: the things a person wants to catch even far from home.

Usage: python3 wishlist.py list   <data folder>
       python3 wishlist.py add    <data folder> --what "<artist, show or kind of event>" [--must "<conditions>"] [--reach "<e.g. 50 km>"] [--today YYYY-MM-DD]
       python3 wishlist.py remove <data folder> <wish number>
       python3 wishlist.py filter <data folder> [--today YYYY-MM-DD] < hits.json
       python3 wishlist.py record <data folder> [--today YYYY-MM-DD] < shown.json

The data folder holds wishlist.md (one wish per line, kept until removed), wishlist-seen.md (each match shown, so it is
shown once) and config.md (its "Wishlist window: <N> days" line, default 90).
hits.json is a list of matches the run found: {"wish": <number>, "name", "date": "YYYY-MM-DD", "time": "HH:MM" or "",
"place", "link", ...any other fields, kept as they are}. filter prints {"show": [...], "skip": [...]}: a match is shown
when it's new, or again when its date, time or place changed since it was shown ("status": "changed", "was": the old
details). It is skipped when it was shown before unchanged, is past or beyond the window, has no http(s) link, or its
wish is gone. record appends the shown matches to wishlist-seen.md. Standard library only; writes only the data folder.
"""
import datetime as dt, json, re, sys, urllib.parse

SEP = " · "
WISH_LINE = re.compile(r"^- (\d+) · (.+)$")
SEEN_LINE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) · wish (\d+) · (\d{4}-\d{2}-\d{2}) ?(\d{1,2}:\d{2})? · (.*?) · (\S+) · (.*)$")
DEFAULT_WINDOW = 90
REMOVED = "## Removed"
MAX_FIELD = 200

WISHLIST_HEAD = """# Wishlist

Things you want to catch even far from home: an artist, a show, a kind of event, with conditions.
One line each, kept until you remove it (it then moves under "## Removed", and its number isn't reused). events-scout looks for them every run, as far as config.md's Wishlist reach.
Format: - <number> · <what> · must: <conditions> · reach: <optional, overrides config> · added <date>

"""
SEEN_HEAD = """# Wishlist seen

Matches already shown, so each is shown once (again only if its date, time or place changes).
One line each: - <shown on> · wish <number> · <date> <time> · <place> · <link> · <name>

"""


def clean(text, limit=MAX_FIELD):
    """One line, no field separator, no control characters: web text can't add a line or a field."""
    text = "".join(" " if (ord(c) < 32 or c in "  \x7f") else c for c in str(text or ""))
    text = text.replace("·", "-")
    return re.sub(r"\s+", " ", text).strip()[:limit]


def norm_link(link):
    """Same page, same key: lower-case host, no fragment, no utm_ tracking, no trailing slash."""
    link = clean(link, 2000)
    p = urllib.parse.urlsplit(link)
    if p.scheme.lower() not in ("http", "https") or not p.netloc or " " in link:
        return ""
    query = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
    path = p.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit(("https", p.netloc.lower().removeprefix("www."), path, urllib.parse.urlencode(query), ""))


def norm_place(place):
    return re.sub(r"[^\w]+", " ", clean(place).lower()).strip()


def read_lines(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()
    except FileNotFoundError:
        return []


def wishes(folder, removed=False):
    """[{id, what, must, reach, added, line}] from wishlist.md; the lines under "## Removed" only with removed=True."""
    out, gone = [], False
    for line in read_lines(f"{folder}/wishlist.md"):
        if line.strip().lower() == REMOVED.lower():
            gone = True
        m = WISH_LINE.match(line.strip())
        if gone and not removed:
            break
        if not m:
            continue
        w = {"id": int(m.group(1)), "what": "", "must": "", "reach": "", "added": "", "removed": "", "line": line}
        for i, part in enumerate(m.group(2).split(SEP)):
            part = part.strip()
            key, _, value = part.partition(":")
            if i == 0:
                w["what"] = part
            elif key.strip().lower() in ("must", "reach"):
                w[key.strip().lower()] = value.strip()
            elif part.lower().startswith(("added ", "removed ")):
                w[part.split()[0].lower()] = part.split(" ", 1)[1].strip()
            else:
                w["must"] = ", ".join(x for x in (w["must"], part) if x)
        out.append(w)
    return out


def seen(folder):
    out = []
    for line in read_lines(f"{folder}/wishlist-seen.md"):
        m = SEEN_LINE.match(line.strip())
        if m:
            out.append({"wish": int(m.group(2)), "date": m.group(3), "time": m.group(4) or "", "place": m.group(5),
                        "link": m.group(6), "name": m.group(7)})
    return out


def window_days(folder):
    for line in read_lines(f"{folder}/config.md"):
        m = re.search(r"Wishlist window:\s*(\d+)\s*days", line, re.I)
        if m:
            return int(m.group(1))
    return DEFAULT_WINDOW


def next_id(folder):
    ids = [w["id"] for w in wishes(folder, removed=True)] + [s["wish"] for s in seen(folder)]
    return max(ids, default=0) + 1


def _write(folder, lines):
    with open(f"{folder}/wishlist.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines).rstrip("\n") + "\n")


def add(folder, what, must="", reach="", today=None):
    what, must, reach = clean(what), clean(must), clean(reach, 40)
    if not what:
        raise ValueError("a wish needs a what: an artist, a show or a kind of event")
    lines = read_lines(f"{folder}/wishlist.md") or WISHLIST_HEAD.rstrip("\n").split("\n") + [""]
    wid = next_id(folder)
    parts = [str(wid), what] + ([f"must: {must}"] if must else []) + ([f"reach: {reach}"] if reach else [])
    parts.append(f"added {today or dt.date.today().isoformat()}")
    line = "- " + SEP.join(parts)
    cut = next((i for i, l in enumerate(lines) if l.strip().lower() == REMOVED.lower()), None)
    if cut is None:
        lines.append(line)
    else:
        before = lines[:cut]
        while before and not before[-1].strip():
            before.pop()
        lines = before + [line, ""] + lines[cut:]
    _write(folder, lines)
    return wid


def remove(folder, wid, today=None):
    """Moves the wish under "## Removed" (dated), so it is no longer searched and its number is never reused."""
    if wid not in {w["id"] for w in wishes(folder)}:
        return False
    lines = read_lines(f"{folder}/wishlist.md")
    i = next(i for i, l in enumerate(lines) if (m := WISH_LINE.match(l.strip())) and int(m.group(1)) == wid)
    line = lines.pop(i).rstrip() + f"{SEP}removed {today or dt.date.today().isoformat()}"
    if not any(l.strip().lower() == REMOVED.lower() for l in lines):
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", REMOVED, ""]
    lines.append(line)
    _write(folder, lines)
    return True


def _time(value):
    value = clean(value, 5)
    return value if re.fullmatch(r"\d{1,2}:\d{2}", value) else ""


def _same_event(a, b):
    """Two records are the same match for one wish: the same page, or the same day at the same place."""
    if a["wish"] != b["wish"]:
        return False
    if norm_link(a["link"]) and norm_link(a["link"]) == norm_link(b["link"]):
        return True
    return a["date"] == b["date"] and norm_place(a["place"]) and norm_place(a["place"]) == norm_place(b["place"])


def filter_hits(folder, hits, today=None):
    today = dt.date.fromisoformat(today) if today else dt.date.today()
    last = today + dt.timedelta(days=window_days(folder))
    live = {w["id"] for w in wishes(folder)}
    shown, show, skip = seen(folder), [], []
    for hit in hits if isinstance(hits, list) else []:
        if not isinstance(hit, dict):
            continue
        h = dict(hit)
        try:
            h["wish"] = int(h.get("wish"))
        except (TypeError, ValueError):
            h["wish"] = None
        h.update(name=clean(h.get("name")), place=clean(h.get("place")), time=_time(h.get("time")), link=clean(h.get("link"), 2000))
        why = ""
        try:
            day = dt.date.fromisoformat(str(h.get("date", "")))
            h["date"] = day.isoformat()
        except ValueError:
            day, why = None, "no date"
        if h["wish"] not in live:
            why = "no such wish"
        elif not norm_link(h["link"]):
            why = "no http(s) link"
        elif day and day < today:
            why = "past"
        elif day and day > last:
            why = "beyond the window"
        if not why:
            before = [s for s in shown + show if _same_event(s, h)]
            if any(s["date"] == h["date"] and s["time"] == h["time"] and norm_place(s["place"]) == norm_place(h["place"]) for s in before):
                why = "shown before, unchanged"
            elif before:
                b = before[-1]
                h["status"], h["was"] = "changed", " ".join(x for x in (b["date"], b["time"], b["place"]) if x)
            else:
                h["status"] = "new"
        if why:
            skip.append({**h, "why": why})
        else:
            show.append(h)
    return {"show": show, "skip": skip}


def record(folder, shown, today=None):
    today = today or dt.date.today().isoformat()
    lines = read_lines(f"{folder}/wishlist-seen.md") or SEEN_HEAD.rstrip("\n").split("\n") + [""]
    n = 0
    for h in shown if isinstance(shown, list) else []:
        if not isinstance(h, dict) or not norm_link(h.get("link", "")):
            continue
        try:
            date = dt.date.fromisoformat(str(h.get("date", ""))).isoformat()
            wid = int(h.get("wish"))
        except (TypeError, ValueError):
            continue
        when = " ".join(x for x in (date, _time(h.get("time"))) if x)
        lines.append("- " + SEP.join([today, f"wish {wid}", when, clean(h.get("place")) or "place not listed",
                                      norm_link(h["link"]), clean(h.get("name")) or "no name"]))
        n += 1
    with open(f"{folder}/wishlist-seen.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines).rstrip("\n") + "\n")
    return n


def main(argv):
    if len(argv) < 2 or argv[0] not in ("list", "add", "remove", "filter", "record"):
        print(__doc__)
        return 2
    cmd, folder, rest = argv[0], argv[1].rstrip("/"), argv[2:]
    opts, args = {}, []
    while rest:
        a = rest.pop(0)
        if a.startswith("--") and rest:
            opts[a[2:]] = rest.pop(0)
        else:
            args.append(a)
    today = opts.get("today")
    if cmd == "list":
        ws = wishes(folder)
        for w in ws:
            print(SEP.join(x for x in (str(w["id"]), w["what"], w["must"] and f"must: {w['must']}", w["reach"] and f"reach: {w['reach']}") if x))
        if not ws:
            print("The wishlist is empty.")
    elif cmd == "add":
        print(f"Added wish {add(folder, opts.get('what', ''), opts.get('must', ''), opts.get('reach', ''), today)}.")
    elif cmd == "remove":
        if not args or not args[0].isdigit():
            print("Say which wish number to remove.")
            return 2
        print(f"Removed wish {args[0]}." if remove(folder, int(args[0]), today) else f"No wish {args[0]} on the list.")
    elif cmd == "filter":
        print(json.dumps(filter_hits(folder, json.load(sys.stdin), today), ensure_ascii=False, indent=1))
    elif cmd == "record":
        print(f"Recorded {record(folder, json.load(sys.stdin), today)} shown matches.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, json.JSONDecodeError) as e:
        print(f"wishlist.py: {e}")
        sys.exit(2)
