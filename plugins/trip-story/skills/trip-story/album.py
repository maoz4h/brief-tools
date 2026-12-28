"""The album: a list of units (a spread in a layflat book, a page in the others) in trip.json, drawn to Lupa's sizes.

  trip.py album FOLDER draft --style story|order|photos --size 20x20 --book layflat [--pages 24] [--per 3] [--fresh]
  trip.py album FOLDER edit      changes as JSON on standard input
  trip.py album FOLDER check
  trip.py album FOLDER sheet     every unit, numbered, in one picture
  trip.py album FOLDER export    cover.jpg, 001.jpg ... at the exact size, and album.pdf to leaf through
"""
import json
import os
import re
import sys
import tempfile
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import page
import render
from timeline import TripError

HERE = os.path.dirname(os.path.abspath(__file__))
STYLES = ("story", "order", "photos")
LAYOUTS = {"map": (0, 0), "full": (1, 1), "row": (1, 4), "framed": (1, 4), "story": (1, 4),
           "whole": (1, 1), "tall": (1, 1)}  # photos: fewest, most
BODY, HEAD, COVER = 0.0265, 0.062, 0.136  # letter sizes, as a part of the height
SMALLEST = 30  # pixels at 300 DPI, about 7 points: below that it is hard to read
FONTS = "https://fonts.googleapis.com/css2?family=Assistant:wght@400;600&family=Rubik:wght@700&display=block"
_POS = re.compile(r"\d{1,3}% \d{1,3}%\Z")


def rules():
    with open(os.path.join(HERE, "lupa.json"), encoding="utf-8") as f:
        return json.load(f)


def frame(size, book, lupa=None):
    """What one unit is: ("spread" or "page", width, height)."""
    lupa = lupa or rules()
    s = lupa["sizes"].get(size)
    if not s:
        raise TripError("Lupa's sizes are " + ", ".join(lupa["sizes"]))
    if book not in lupa["max_pages"]:
        raise TripError("the book is one of " + ", ".join(lupa["max_pages"]))
    if book not in s["books"]:
        raise TripError("Lupa doesn't sell %s as %s; it comes as %s" % (size, book, " or ".join(s["books"])))
    kind = "spread" if book == "layflat" else "page"
    return (kind, *s[kind])


def _photos(trip):
    return {p["id"]: p for p in trip["photos"] if not p.get("hide")}


def _day(trip, s):
    d = s["from"][:10]
    return "%d.%d.%s" % (int(d[8:]), int(d[5:7]), d[:4])


def _chunks(items, n):
    """n runs in order, as even as can be, the longer ones last."""
    q, r = divmod(len(items), n)
    out, i = [], 0
    for k in range(n):
        size = q + (k >= n - r)
        out.append(items[i:i + size])
        i += size
    return out


def draft(trip, style, size, book, pages=24, per=4):
    """Every photo in order, filled to at least the pages asked for. Returns notes for the person."""
    if style not in STYLES:
        raise TripError("the style is one of " + ", ".join(STYLES))
    lupa = rules()
    kind, _, _ = frame(size, book, lupa)
    if pages < lupa["min_pages"] or pages > lupa["max_pages"][book] or pages % 2:
        raise TripError("Lupa's %s books have %d to %d pages, an even number" % (book, lupa["min_pages"],
                                                                                 lupa["max_pages"][book]))
    if not 1 <= per <= 4:
        raise TripError("--per is 1 to 4 photos")
    ok = _photos(trip)
    groups, placed = [], set()
    for s in page.shown(trip):
        ids = [p for p in s["photos"] if p in ok and p not in placed]
        placed.update(ids)
        if ids:
            groups.append([s, ids])
    if not groups:
        raise TripError("no checked stop has photos, so there is no album")
    upright = {p for p, x in ok.items() if x["h"] > x["w"]}

    def one(pid):  # a tall photo alone on a wide spread would lose most of itself
        return "whole" if kind == "spread" and pid in upright else "full"
    units = []
    if style == "story" and page.route_svg(trip):
        units.append({"layout": "map", "photos": [], "heading": trip.get("title") or "", "text": trip.get("intro") or "",
                      "stop": None})
    want = pages // 2 if kind == "spread" else pages
    count = [-(-len(ids) // per) for _, ids in groups]
    while len(units) + sum(count) < want:
        room = [i for i, (_, ids) in enumerate(groups) if count[i] < len(ids)]
        if not room:
            break
        count[max(room, key=lambda i: len(groups[i][1]) / count[i])] += 1
    for (s, ids), n in zip(groups, count):
        for k, part in enumerate(_chunks(ids, n)):
            u = {"layout": one(part[0]) if len(part) == 1 else "row", "photos": part, "heading": "", "text": "", "stop": s["id"]}
            if style == "story" and k == 0:
                tall = len(part) == 1 and one(part[0]) == "whole"
                u.update(layout="tall" if tall else "story", heading=s["name"], text=s.get("text") or "")
            elif style == "order":
                u.update(layout="framed", heading=s["name"], text=_day(trip, s))
            units.append(u)
    notes = []
    if kind == "page" and len(units) % 2:  # pages come in twos
        big = next((i for i in range(len(units) - 1, -1, -1) if len(units[i]["photos"]) > 1), None)
        pair = next((i for i in range(len(units) - 2, -1, -1) if units[i]["photos"]
                     and units[i]["stop"] == units[i + 1]["stop"]), None)
        if big is None and pair is not None:  # one photo on every page: two of a stop's share one
            u = units[pair]
            u["photos"] = u["photos"] + units.pop(pair + 1)["photos"]
            u["layout"] = "row" if u["layout"] == "full" else u["layout"]
        elif big is not None:
            u = units[big]
            cut = len(u["photos"]) // 2
            two = dict(u, photos=u["photos"][cut:], heading=u["heading"] if style == "order" else "",
                       text=u["text"] if style == "order" else "")
            u["photos"] = u["photos"][:cut]
            for x in (u, two):
                if x["layout"] in ("row", "full") or (x is two and style != "order"):
                    x["layout"] = "full" if len(x["photos"]) == 1 else "row"
            units.insert(big + 1, two)
    for i, u in enumerate(units, 1):
        u.update(id="b%d" % i, locked=False)
    first = next((p for p in groups[0][1]), None)
    trip["album"] = {"style": style, "size": size, "book": book, "units": units, "last": len(units),
                     "cover": {"photo": first, "title": trip.get("title") or "", "text": ""}}
    off = [p for p in ok if p not in placed]
    if off:
        notes.append("%d photos belong to no checked stop and are not in the album: %s" % (len(off), ", ".join(off[:20])))
    return notes


def _unit(album, uid):
    u = next((u for u in album["units"] if u["id"] == uid), None)
    if not u:
        raise TripError("no %s in the album" % uid)
    return u


def _change(u, new, where):
    for k, v in new.items():
        good = {"layout": lambda: isinstance(v, str) and v in LAYOUTS, "photos": lambda: isinstance(v, list) and all(
                    isinstance(p, str) for p in v),
                "heading": lambda: isinstance(v, str), "text": lambda: isinstance(v, str),
                "locked": lambda: isinstance(v, bool),
                "pos": lambda: isinstance(v, dict) and all(isinstance(x, str) and _POS.match(x) for x in v.values())}
        if k not in good or not good[k]():
            raise TripError("%s: can't set '%s' to that" % (where, k))
        u[k] = v


def edit(trip, changes):
    """Change the list of units. "all" skips approved (locked) ones; a locked one changes only when it is named with
    "named": true, which is for when the person named it."""
    album = trip.get("album")
    if not album:
        raise TripError("no album yet; make a draft first")
    if not isinstance(changes, list) or not changes:
        raise TripError("give a list of changes")
    skipped = set()
    ok = _photos(trip)
    for n, c in enumerate(changes, 1):
        where = "change %d" % n
        if not isinstance(c, dict):
            raise TripError(where + ": not an object")
        if len({"unit", "all", "add", "cover"} & set(c)) != 1 or ("add" not in c and len(
                {"set", "after", "drop"} & set(c)) != ("cover" not in c)):
            raise TripError(where + ": one of unit, all, add or cover, with one of set, after or drop")
        album["edited"] = True
        if c.get("all") is True:
            new = c.get("set")
            if not isinstance(new, dict) or not new or set(new) - {"text", "heading", "locked"}:
                raise TripError(where + ": all can set text, heading or locked")
            for u in album["units"]:
                if u["locked"]:
                    if new != {"locked": True}:
                        skipped.add(u["id"])
                else:
                    _change(u, new, where)
            continue
        if "cover" in c:
            new = c["cover"]
            if not isinstance(new, dict) or set(new) - {"photo", "title", "text", "pos"} or not all(
                    isinstance(v, str) for v in new.values()) or not _POS.match(new.get("pos", "50% 50%")):
                raise TripError(where + ": the cover has photo, title, text and pos")
            album["cover"].update(new)
            continue
        if "add" in c:
            new = c["add"]
            after = c.get("after")
            at = album["units"].index(_unit(album, after)) + 1 if after else 0
            if not isinstance(new, dict) or "layout" not in new:
                raise TripError(where + ": a new one needs a layout")
            album["last"] += 1
            u = {"id": "b%d" % album["last"], "layout": "full", "photos": [], "heading": "", "text": "", "stop": None,
                 "locked": False}
            _change(u, new, where)
            album["units"].insert(at, u)
        elif "unit" in c:
            u = _unit(album, c["unit"])
            if u["locked"] and c.get("named") is not True and c.get("set") != {"locked": True}:
                raise TripError("%s: %s is approved; change it only if the person named it" % (where, u["id"]))
            if c.get("drop") is True:
                album["units"].remove(u)
                continue
            if "after" in c:
                if c["after"] == u["id"]:
                    raise TripError(where + ": can't go after itself")
                to = _unit(album, c["after"]) if c["after"] else None
                album["units"].remove(u)
                album["units"].insert(album["units"].index(to) + 1 if to else 0, u)
            elif isinstance(c.get("set"), dict) and c["set"]:
                _change(u, c["set"], where)
            else:
                raise TripError(where + ": give set, after or drop")
        else:
            raise TripError(where + ": use unit, all, add or cover")
        low, high = LAYOUTS[u["layout"]]
        if not low <= len(u["photos"]) <= high:
            raise TripError("%s: '%s' holds %d to %d photos" % (where, u["layout"], low, high))
        if set(u["photos"]) - set(ok):
            raise TripError(where + ": no such photo, or it's hidden")
    if "photo" in album["cover"] and album["cover"]["photo"] not in ok:
        raise TripError("the cover's photo isn't in the trip, or it's hidden")
    return sorted(skipped, key=lambda x: int(x[1:]))


def boxes(layout, w, h, n, rtl=False):
    """([photo boxes], text box or None), each (x, y, w, h) in pixels. In a spread nothing but a photo touches the
    fold, and text keeps a wide margin from every edge."""
    m = round(h * 0.075)
    g = round(h * 0.025)
    wide = w / h > 1.5
    pics, text = [], None
    if layout == "full":
        pics = [(0, 0, w, h)]
    elif layout == "whole":  # shown whole, with white around it
        pics = [(m, m, w - 2 * m, h - 2 * m)]
    elif layout == "tall" and wide:
        pics = [(w - h * 0.75, 0, h * 0.75, h)]
        text = (m, m, w / 2 - 2 * m, h - 2 * m)
    elif layout == "row":
        if wide or n == 1:
            pics = [(i * w / n, 0, w / n, h) for i in range(n)]
        elif n == 2:
            pics = [(0, i * h / 2, w, h / 2) for i in range(2)]
        elif n == 3:
            pics = [(0, 0, w, h * 0.55), (0, h * 0.55, w / 2, h * 0.45), (w / 2, h * 0.55, w / 2, h * 0.45)]
        else:
            pics = [(i % 2 * w / 2, i // 2 * h / 2, w / 2, h / 2) for i in range(4)]
    elif layout == "map":
        text = (m, m, w / 2 - 2 * m, h - 2 * m) if wide else (m, m, w - 2 * m, h * 0.3)
        pics = [(w / 2 + m, m, w / 2 - 2 * m, h - 2 * m) if wide else (m, h * 0.38, w - 2 * m, h * 0.62 - m)]
    elif wide:  # a spread, first page first
        half = w / 2
        if layout == "framed":
            th = h * 0.13
            text = (m, h - m - th, half - 2 * m, th)
            ph = h - 2 * m - th - g
            if n == 1:
                pics = [(m, m, half - 2 * m, ph)]
                text = (half + m, h / 2 - th / 2, half - 2 * m, th)
            elif n == 2:
                pics = [(m, m, half - 2 * m, ph), (half + m, m, half - 2 * m, ph)]
            elif n == 3:
                c = (half - 2 * m - g) / 2
                pics = [(m, m, half - 2 * m, ph), (half + m, m, c, ph), (half + m + c + g, m, c, ph)]
            else:
                c = (half - 2 * m - g) / 2
                pics = [(m, m, c, ph), (m + c + g, m, c, ph), (half + m, m, c, ph), (half + m + c + g, m, c, ph)]
        elif n == 1:
            pics = [(w * 0.36, 0, w * 0.64, h)]
            text = (m, m, w * 0.36 - 2 * m, h - 2 * m)
        else:
            pics = [(half + m, m, half - 2 * m, h - 2 * m)]
            k = n - 1
            c = (half - 2 * m - g * (k - 1)) / k
            top = h * 0.52 - m
            pics += [(m + i * (c + g), m, c, top) for i in range(k)]
            text = (m, h * 0.52 + 1.5 * g, half - 2 * m, h * 0.48 - 1.5 * g - m)
    else:  # one page
        th = h * (0.13 if layout == "framed" else 0.3)
        text = (m, h - m - th, w - 2 * m, th)
        ph, pw = h - 2 * m - th - g, w - 2 * m
        if n == 1:
            pics = [(m, m, pw, ph)]
        elif n == 2:
            pics = [(m + i * (pw + g) / 2, m, (pw - g) / 2, ph) for i in range(2)]
        elif n == 3:
            a = (ph - g) / 2
            pics = [(m, m, pw, a)] + [(m + i * (pw + g) / 2, m + a + g, (pw - g) / 2, a) for i in range(2)]
        else:
            pics = [(m + i % 2 * (pw + g) / 2, m + i // 2 * (ph + g) / 2, (pw - g) / 2, (ph - g) / 2) for i in range(4)]
    if rtl:
        def flip(b):
            return (w - b[0] - b[2], b[1], b[2], b[3])
        pics, text = [flip(b) for b in pics], flip(text) if text else None
    return pics, text


def _lines(text, width, size, low, high):
    """How many lines a text takes, counted a little wide: low is a small letter's width in ems, high a capital's."""
    n = 0
    for part in text.split("\n"):
        x, n = 0, n + 1
        for word in part.split(" "):
            long = sum(1.4 if ord(ch) > 0x1F000 else 1.05 if unicodedata.east_asian_width(ch) in "WF" else
                       high if ch.isupper() or ord(ch) > 0x2000 else low for ch in word) * size
            if x and x + low * size + long > width:
                x, n = 0, n + 1
            elif x:
                x += low * size
            x += long
            while x > width:  # a word longer than the line is cut between letters
                x, n = x - max(width - size, size), n + 1
    return n


def fit(heading, text, box, h, head=HEAD):
    """(heading size, text size) in pixels so that the words fit their box; None when they would be too small to read.
    The heading gives way first."""
    body, least = h * BODY, min(h * BODY, max(SMALLEST, h * BODY * 0.6))
    top = h * head
    while True:
        tall = 0
        if heading:
            tall += (_lines(heading, box[2], top, 0.64, 1.0) * 1.12 + 0.3) * top
        if text:
            tall += _lines(text, box[2], body, 0.54, 0.9) * 1.5 * body
        if tall <= box[3]:
            return top, body
        if heading and top * 0.95 > body * 1.05:
            top *= 0.95
        elif body * 0.97 >= least:
            body *= 0.97
        else:
            return None


def _cover_box(w, h):
    m = h * 0.11
    return m, m, w - 2 * m, h * 0.5


def check(trip):
    """(problems, notes): what Lupa would refuse or print badly."""
    album = trip.get("album")
    if not album:
        raise TripError("no album yet; make a draft first")
    lupa = rules()
    kind, w, h = frame(album["size"], album["book"], lupa)
    bad, notes = [], []
    n = len(album["units"]) * (2 if kind == "spread" else 1)
    low, high = lupa["min_pages"], lupa["max_pages"][album["book"]]
    if n < low:
        bad.append("%d pages, and Lupa's shortest book is %d: %d more %ss are needed (more photos, or fewer on each)"
                   % (n, low, (low - n + 1) // 2 if kind == "spread" else low - n, kind))
    if n > high:
        bad.append("%d pages, and Lupa's longest %s book is %d" % (n, album["book"], high))
    if n % 2:
        bad.append("an odd number of pages, and Lupa adds them two at a time: add one, or put two photos on one page")
    ok = _photos(trip)
    rtl = trip.get("dir") == "rtl"

    def sharp(pid, box, where, whole=False):
        p = ok.get(pid)
        if not p:
            bad.append("%s: photo %s isn't in the trip any more, or it's hidden" % (where, pid))
            return
        dpi = 300 * (max if whole else min)(p["w"] / box[2], p["h"] / box[3])
        if dpi < 150:
            bad.append("%s: %s is too small for its place (%d DPI, needs 150 or more)" % (where, pid, dpi))
        elif dpi < 200:
            notes.append("%s: %s will print a little soft (%d DPI)" % (where, pid, dpi))
    used, stops = {}, {s["id"] for s in trip["stops"]}
    for i, u in enumerate(album["units"], 1):
        where = "%d (%s)" % (i, u["id"])
        pics, text = boxes(u["layout"], w, h, len(u["photos"]), rtl)
        if u.get("stop") and u["stop"] not in stops:
            bad.append("%s: it is about %s, which was dropped from the trip; drop it here too" % (where, u["stop"]))
        for pid, box in zip(u["photos"], pics):
            sharp(pid, box, where, u["layout"] == "whole")
            used.setdefault(pid, []).append(str(i))
        if u["layout"] in ("full", "row", "whole") and (u["heading"] or u["text"]):
            notes.append(where + ": this layout shows no words, so its words won't print")
        elif text and not fit(u["heading"], u["text"], text, h):
            bad.append("%s: too many words to print at a size people can read; shorten them" % where)
    for pid, at in used.items():
        if len(at) > 1:
            notes.append("%s shows more than once: %s" % (pid, ", ".join(at)))
    cw, ch = lupa["sizes"][album["size"]]["cover"]
    sharp(album["cover"].get("photo"), (0, 0, cw, ch), "cover")
    if not fit(album["cover"].get("title", ""), album["cover"].get("text", ""), _cover_box(cw, ch), ch, COVER):
        bad.append("cover: too many words; shorten the title or the line under it")
    return bad, notes


def _doc(trip, w, h, body, sizes=None):
    e = page.e
    top, small = sizes or (h * HEAD, h * BODY)
    return ('<!DOCTYPE html><html lang="%s" dir="%s"><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="%s"><link rel="stylesheet" href="%s"><style>'
            '*{box-sizing:border-box;margin:0}html,body{width:%dpx;height:%dpx;overflow:hidden;background:#fff}'
            'body{position:relative;color:#26302b;font:400 %.1fpx/1.5 Assistant,"Arial Hebrew",Arial,sans-serif}'
            'img,.t,.m{position:absolute}img{object-fit:cover}.t{overflow:hidden;overflow-wrap:anywhere;display:flex;flex-direction:column}'
            'h1{font:700 %.1fpx/1.12 Rubik,"Arial Hebrew",Arial,sans-serif;margin-bottom:.3em}.t p{white-space:pre-line}'
            '.mid{justify-content:center}.m{display:flex;align-items:center;justify-content:center}'
            '.m svg{width:100%%;height:100%%}.shade{position:absolute;inset:0;background:linear-gradient(#0009,#0000 60%%)}'
            '.none{position:absolute;background:#ddd}.cover{color:#fff}</style></head><body>%s</body></html>'
            % (e(trip.get("lang")), e(trip.get("dir")), e(page.CSP), e(FONTS), w, h, small, top, body))


def _at(b):
    return 'style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx' % b


def unit_html(trip, u, w, h, folder):
    e = page.e
    pics, text = boxes(u["layout"], w, h, len(u["photos"]), trip.get("dir") == "rtl")
    out = []
    if u["layout"] == "map":
        out.append('<div class="m" dir="ltr" %s">%s</div>' % (_at(pics[0]), page.route_svg(trip) or ""))
    for pid, b in zip(u["photos"], pics):
        # half a pixel over, so no white line shows between two photos
        grow = (b[0], b[1], b[2] + 0.5, b[3] + 0.5)
        p = _photos(trip).get(pid)
        if not p:  # hidden since: never drawn, not even in the picture for review
            out.append('<div class="none" %s"></div>' % _at(grow))
            continue
        pos = (u.get("pos") or {}).get(pid) or ("50% 25%" if p["h"] > p["w"] else "50% 40%")  # faces are high up
        whole = ";object-fit:contain" if u["layout"] == "whole" else ""
        out.append('<img src="%s" %s;object-position:%s%s">' % (e(_src(folder, pid)), _at(grow),
                                                                 e("50% 50%" if whole else pos), whole))
    if text and (u["heading"] or u["text"]):
        beside = w / h > 1.5 and u["layout"] in ("map", "tall", "story") and len(u["photos"]) <= 1
        cls = "mid" if beside else ""
        out.append('<div class="t %s" %s">%s%s</div>' % (cls, _at(text),
                                                         "<h1>%s</h1>" % e(u["heading"]) if u["heading"] else "",
                                                         "<p>%s</p>" % e(u["text"]) if u["text"] else ""))
    return _doc(trip, w, h, "".join(out), fit(u["heading"], u["text"], text, h) if text else None)


def cover_html(trip, w, h, folder):
    e = page.e
    c = trip["album"]["cover"]
    return _doc(trip, w, h, '<img src="%s" %s;object-position:%s"><div class="shade"></div>'
                '<div class="t cover" %s"><h1>%s</h1><p>%s</p></div>'
                % (e(_src(folder, c["photo"])), _at((0, 0, w, h)), e(c.get("pos", "50% 50%")),
                   _at(_cover_box(w, h)), e(c.get("title")), e(c.get("text"))),
                fit(c.get("title", ""), c.get("text", ""), _cover_box(w, h), h, COVER))


def _src(folder, pid):
    return "file://" + render._url(os.path.join(folder, "photos", pid + ".jpg"))


def _draw(html_text, png, w, h, tmp):
    f = os.path.join(tmp, os.path.basename(png) + ".html")
    with open(f, "w", encoding="utf-8") as out:
        out.write(html_text)
    render.draw(f, png, w, h)


def export(trip, folder):
    """The files for Lupa, in out/album. Their made-up times put them in order, because Lupa sorts by time taken."""
    bad, notes = check(trip)
    if bad:
        raise TripError("not exported:\n" + "\n".join(bad))
    album, lupa = trip["album"], rules()
    kind, w, h = frame(album["size"], album["book"], lupa)
    out = os.path.join(folder, "out", "album")
    os.makedirs(out, exist_ok=True)
    render.clear(out, "*.jpg")
    render.clear(out, "*.pdf")
    base = datetime.strptime(trip["dates"][0], "%Y-%m-%d") + timedelta(hours=8)
    with tempfile.TemporaryDirectory() as tmp:
        todo = [("cover.jpg", cover_html, *lupa["sizes"][album["size"]]["cover"])]
        todo += [("%03d.jpg" % i, u, w, h) for i, u in enumerate(album["units"], 1)]

        def one(job):
            i, (name, what, uw, uh) = job
            png = os.path.join(tmp, "%d.png" % i)
            code = what(trip, uw, uh, folder) if callable(what) else unit_html(trip, what, uw, uh, folder)
            _draw(code, png, uw, uh, tmp)
            f = os.path.join(out, name)
            render.to_print(png, f, base + timedelta(minutes=i), lupa["max_mb"])
            os.remove(png)
            s = os.path.join(tmp, "s%03d.jpg" % i)
            render.photos.to_jpeg(f, s, 1800, 82)
            return f, s
        with ThreadPoolExecutor(3) as pool:  # three at a time: quicker, and light on the computer
            files, small = zip(*pool.map(one, enumerate(todo)))
        render.pdf(small, os.path.join(out, "album.pdf"))
    return list(files), notes


def sheet(trip, folder):
    """Every unit in one picture, numbered as the person will name them."""
    album = trip["album"] if trip.get("album") else None
    if not album:
        raise TripError("no album yet; make a draft first")
    lupa = rules()
    kind, w, h = frame(album["size"], album["book"], lupa)
    cols = 3 if kind == "spread" else 5
    cw = 1800 // cols - 20
    ch = round(cw * h / w)
    out = os.path.join(folder, "out")
    os.makedirs(out, exist_ok=True)
    k = cw / w
    with tempfile.TemporaryDirectory() as tmp:
        cells = []
        for i, u in enumerate(album["units"], 1):
            f = os.path.join(tmp, "%d.html" % i)
            with open(f, "w", encoding="utf-8") as x:
                x.write(unit_html(trip, u, w, h, folder))
            cells.append('<div class="c"><b>%d%s</b><div class="f"><iframe src="%s"></iframe></div></div>'
                         % (i, " ✓" if u["locked"] else "", page.e("file://" + render._url(f))))
        rows = -(-len(cells) // cols)
        H = rows * (ch + 56) + 20
        code = ('<!DOCTYPE html><html dir="%s"><head><meta charset="utf-8"><style>*{box-sizing:border-box;margin:0}'
                'body{width:1800px;padding:10px;background:#dcdcd6;display:grid;grid-template-columns:repeat(%d,%dpx);'
                'gap:16px 20px;font:700 24px Arial}.f{width:%dpx;height:%dpx;overflow:hidden;direction:ltr}'
                'iframe{border:0;width:%dpx;height:%dpx;transform:scale(%.6f);transform-origin:0 0}</style></head>'
                '<body>%s</body></html>' % (page.e(trip.get("dir")), cols, cw, cw, ch, w, h, k, "".join(cells)))
        png = os.path.join(tmp, "x.png")
        _draw(code, png, 1800, H, tmp)
        jpg = os.path.join(out, "album-sheet.jpg")
        render.photos.to_jpeg(png, jpg, None, 85)
    return jpg


def listing(trip):
    a = trip["album"]
    out = ["%s, %s, %s: %d %ss" % (a["style"], a["size"], a["book"], len(a["units"]), frame(a["size"], a["book"])[0])]
    for i, u in enumerate(a["units"], 1):
        out.append("%d · %s · %s · %s%s%s" % (i, u["id"], u["layout"], ", ".join(u["photos"]) or "no photos",
                                              " · " + u["heading"] if u["heading"] else "", " · approved" if u["locked"] else ""))
    return "\n".join(out)


def main(folder, trip, words, opts, save):
    cmd = words[0] if words else ""
    if cmd == "draft":
        old = trip.get("album")
        if old and any(u["locked"] for u in old["units"]) and not opts.get("fresh"):
            raise TripError("this album has approved pages; a new draft would lose them. Say --fresh to start over")
        if old and old.get("edited") and not opts.get("fresh"):
            raise TripError("this album was changed since its draft; a new draft would lose that. Say --fresh to start over")
        try:
            pages, per = int(opts.get("pages", 24)), int(opts.get("per", 4))
        except ValueError:
            raise TripError("--pages and --per are numbers")
        notes = draft(trip, opts.get("style", "story"), opts.get("size", "20x20"), opts.get("book", "layflat"), pages, per)
        save()
        bad, more = check(trip)
        print("\n".join([listing(trip)] + ["NOTE: " + n for n in notes + more] + ["PROBLEM: " + b for b in bad]))
        return 1 if bad else 0
    if cmd == "edit":
        try:
            changes = json.loads(sys.stdin.read())
        except ValueError:
            raise TripError("the changes aren't JSON")
        skipped = edit(trip, changes)
        save()
        print("Saved.\n" + listing(trip))
        if skipped:
            print("Approved, so not changed: " + ", ".join(skipped))
        return 0
    if cmd == "check":
        bad, notes = check(trip)
        print("\n".join([listing(trip)] + ["NOTE: " + n for n in notes] + ["PROBLEM: " + b for b in bad]
                        + ([] if bad else ["Fits Lupa's rules."])))
        return 1 if bad else 0
    if cmd == "sheet":
        print(sheet(trip, folder) + "\n" + listing(trip))
        return 0
    if cmd == "export":
        files, notes = export(trip, folder)
        print("\n".join(files + [os.path.join(folder, "out", "album", "album.pdf")] + ["NOTE: " + n for n in notes]))
        return 0
    raise TripError(__doc__.strip())
