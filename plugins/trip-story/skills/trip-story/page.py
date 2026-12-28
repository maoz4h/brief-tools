"""The recommendation page: the trip by day, a route map, and a link for every stop. One HTML file and its photos."""
import html
import os
import shutil
from urllib.parse import quote

import jpeg
import photos
from timeline import meters

WORDS = {
    "en": {"map": "Map", "site": "Website", "all": "All the stops in Google Maps", "route": "The route"},
    "he": {"map": "מפה", "site": "אתר", "all": "כל העצירות ב-Google Maps", "route": "המסלול"},
}
COLORS = ("#b3432b", "#1f6f78", "#8a6d1d", "#5a4a9c", "#3d7a3a", "#a03a72")
CSP = ("default-src 'none'; img-src 'self' data: file:; style-src 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com")
FONTS = "https://fonts.googleapis.com/css2?family=Assistant:wght@400;600;700&family=Rubik:wght@700&display=swap"


def e(t):
    return html.escape(str(t or ""), quote=True)


def shown(trip):
    """The stops outputs may name: checked ones, with a name."""
    return [s for s in trip["stops"] if s["level"] == "sure" and s.get("name")]


def place_link(s):
    if s.get("place_id"):
        return "https://www.google.com/maps/search/?api=1&query=%s&query_place_id=%s" % (quote(s["name"], safe=""),
                                                                                         s["place_id"])
    if s.get("lat") is not None:
        return "https://www.google.com/maps/search/?api=1&query=%s,%s" % (s["lat"], s["lng"])
    return None


def days(trip):
    return sorted({s["from"][:10] for s in shown(trip)})


def route_svg(trip, width=640, ink="#26302b", paper="#ffffff"):
    """The route as a drawing: one colour a day, a dot and a name for every stop. None when there is no place at all."""
    import math
    stops = [s for s in shown(trip) if s.get("lat") is not None]
    if not stops:
        return None
    order = days(trip)
    named = {s["id"] for s in stops}
    lines = [r for r in trip.get("route") or [] if r["day"] in order and set(r["ends"]) <= named]
    pts = [p for r in lines for p in r["points"]] + [[s["lat"], s["lng"]] for s in stops]
    k = math.cos(math.radians(sum(p[0] for p in pts) / len(pts)))
    x0, x1 = min(p[1] for p in pts) * k, max(p[1] for p in pts) * k
    y0, y1 = min(p[0] for p in pts), max(p[0] for p in pts)
    span = max(x1 - x0, y1 - y0, 0.005)
    size, pad = width - 180.0, 90.0
    height = (y1 - y0) / span * size + 2 * pad

    def xy(la, lo):
        return (pad + (lo * k - x0) / span * size + (size - (x1 - x0) / span * size) / 2,
                pad + (y1 - la) / span * size)
    dots = []  # stops at the same place share one dot and the first one's name
    for s in stops:
        if not any(meters((s["lat"], s["lng"]), (d["lat"], d["lng"])) < 300 for d in dots):
            dots.append(s)
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="%s" xmlns="http://www.w3.org/2000/svg">'
           % (width, height, e(trip.get("title") or "route"))]
    for r in lines:
        out.append('<polyline fill="none" stroke="%s" stroke-width="4" stroke-linejoin="round" stroke-linecap="round" '
                   'points="%s"/>' % (COLORS[order.index(r["day"]) % len(COLORS)],
                                      " ".join("%.1f,%.1f" % xy(*p) for p in r["points"])))
    used = []
    for s in dots:
        x, y = xy(s["lat"], s["lng"])
        out.append('<circle cx="%.1f" cy="%.1f" r="7" fill="%s" stroke="%s" stroke-width="3"/>' % (x, y, paper, ink))
        used.append((x - 10, y - 10, x + 10, y + 10))
    for s in dots:
        x, y = xy(s["lat"], s["lng"])
        w = min(len(s["name"]), 26) * 9 + 6
        spots = [(x, y + 28), (x, y - 16), (x + 14 + w / 2, y + 6), (x - 14 - w / 2, y + 6), (x, y + 46), (x, y - 34)]

        def bad(c):
            b = (c[0] - w / 2, c[1] - 14, c[0] + w / 2, c[1] + 5)
            hit = sum(1 for u in used if b[0] < u[2] and u[0] < b[2] and b[1] < u[3] and u[1] < b[3])
            return hit + 5 * (b[0] < 0 or b[2] > width or b[1] < 0 or b[3] > height)
        cx, cy = min(spots, key=bad)
        used.append((cx - w / 2, cy - 14, cx + w / 2, cy + 5))
        name = s["name"] if len(s["name"]) <= 26 else s["name"][:25] + "…"
        out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="17" font-weight="700" fill="%s" '
                   'stroke="%s" stroke-width="5" stroke-linejoin="round" paint-order="stroke">%s</text>'
                   % (cx, cy, ink, paper, e(name)))
    return "".join(out) + "</svg>"


CSS = """:root{color-scheme:light dark;--bg:#fbfaf6;--ink:#26302b;--soft:#5d6a63;--line:#d9d8cf;--link:#1f6f78}
@media(prefers-color-scheme:dark){:root{--bg:#161b19;--ink:#ecefe9;--soft:#a9b5ae;--line:#38423d;--link:#8fd0d6}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:18px/1.65 Assistant,system-ui,sans-serif}
main{max-width:960px;margin:0 auto;padding:40px 20px 80px}h1,h2{font-family:Rubik,Assistant,sans-serif;line-height:1.1}
h1{font-size:clamp(36px,8vw,68px);margin:0 0 16px}h2{font-size:clamp(28px,5vw,42px);margin:72px 0 12px}h3{font-size:23px;margin:36px 0 6px}
p{max-width:65ch;margin:0 0 12px;white-space:pre-line}.soft{color:var(--soft)}a{color:var(--link)}.links a{margin-inline-end:18px}
.pics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:10px;margin:16px 0}
.pics img{display:block;width:100%;height:100%;max-height:560px;object-fit:cover}
.map{background:#fff;color:#26302b;border:1px solid var(--line);margin:32px 0}.map svg{display:block;width:100%;height:auto}"""


def build(trip, folder, all_link=None):
    """Write out/page in the trip folder. Returns its path."""
    lang = trip.get("lang") or "en"
    words = dict(WORDS.get(lang, WORDS["en"]))
    words.update({k: v for k, v in (trip.get("labels") or {}).items() if k in words})
    out = os.path.join(folder, "out", "page")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    hidden = {p["id"] for p in trip["photos"] if p.get("hide")}
    size = {p["id"]: p for p in trip["photos"]}

    def pic(pid, alt):
        dst = os.path.join(out, pid + ".jpg")
        if not photos.to_jpeg(os.path.join(folder, "photos", pid + ".jpg"), dst, 1600, 82):
            return ""
        with open(dst, "rb") as f:
            raw = f.read()
        with open(dst, "wb") as f:
            f.write(jpeg.clean(raw))
        p = size[pid]
        return '<img src="%s.jpg" alt="%s" width="%d" height="%d" loading="lazy">' % (pid, e(alt), p["w"], p["h"])

    body = ["<h1>%s</h1>" % e(trip.get("title")), "<p>%s</p>" % e(trip.get("intro")) if trip.get("intro") else ""]
    svg = route_svg(trip)
    if svg:
        body.append('<div class="map" dir="ltr">%s</div>' % svg)
    if all_link:
        body.append('<p><a href="%s" target="_blank" rel="noopener">%s</a></p>' % (e(all_link), e(words["all"])))
    heads = trip.get("days") or {}
    for d in days(trip):
        h = heads.get(d) or {}
        body.append("<h2>%s</h2>" % e(h.get("heading") or "%d.%d.%s" % (int(d[8:]), int(d[5:7]), d[:4])))
        if h.get("text"):
            body.append("<p>%s</p>" % e(h["text"]))
        for s in shown(trip):
            if s["from"][:10] != d:
                continue
            body.append("<h3>%s</h3>" % e(s["name"]))
            if s.get("text"):
                body.append("<p>%s</p>" % e(s["text"]))
            links = [(words["map"], place_link(s)), (words["site"], s.get("url"))]
            links = ['<a href="%s" target="_blank" rel="noopener">%s</a>' % (e(u), e(t)) for t, u in links if u]
            if links:
                body.append('<p class="links soft">%s</p>' % "".join(links))
            pick = [p for p in (s.get("page_photos") or s["photos"][:3]) if p in size and p not in hidden]
            if pick:
                body.append('<div class="pics">%s</div>' % "".join(pic(p, s["name"]) for p in pick))
    doc = ('<!DOCTYPE html>\n<html lang="%s" dir="%s">\n<head>\n<meta charset="utf-8">\n'
           '<meta name="viewport" content="width=device-width,initial-scale=1">\n<meta name="robots" content="noindex">\n'
           '<meta http-equiv="Content-Security-Policy" content="%s">\n<title>%s</title>\n'
           '<link rel="stylesheet" href="%s">\n<style>%s</style>\n</head>\n<body>\n<main>\n%s\n</main>\n</body>\n</html>\n'
           % (e(lang), e(trip.get("dir") or "ltr"), e(CSP), e(trip.get("title")), e(FONTS), CSS,
              "\n".join(b for b in body if b)))
    path = os.path.join(out, "index.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path
