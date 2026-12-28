"""Cut one trip out of a Google Timeline export.

Reads the export on this computer and returns only the chosen dates. The home, every leg that starts or ends there,
and every point around it are removed here, so nothing later ever sees them. Standard library only."""
import json
import math
import re
from datetime import datetime, timedelta

HOME_M = 500       # anything this close to home is home
SPOT_M = 60        # points this close together are one spot
SPOT_MIN = 15      # minutes at a spot before it counts
THIN_M = 150       # distance between route points we keep
SURE_SCORE = 0.7   # below this Google's place is a guess
_NUM = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*°?\s*,\s*(-?\d+(?:\.\d+)?)\s*°?\s*$")


class TripError(Exception):
    """A problem to show the person in plain words."""


def meters(a, b):
    """Distance between two (lat, lng) pairs."""
    la, lb = math.radians(a[0]), math.radians(b[0])
    h = (math.sin((lb - la) / 2) ** 2
         + math.cos(la) * math.cos(lb) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2)
    return 2 * 6371000 * math.asin(min(1, math.sqrt(h)))


def latlng(raw):
    m = _NUM.match(raw) if isinstance(raw, str) else None
    if not m:
        return None
    p = (float(m.group(1)), float(m.group(2)))
    return p if abs(p[0]) <= 90 and abs(p[1]) <= 180 else None


def local(raw):
    """Local clock time, as people remember it: the export's times carry their own offset."""
    try:
        return datetime.strptime(str(raw)[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def day(raw):
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date() if re.fullmatch(r"\d{4}-\d\d-\d\d", raw) else _bad()
    except (ValueError, TypeError):
        raise TripError("dates are written like 2030-05-14, or 2030-05-14T09:00 with a time")


def _bad():
    raise ValueError


def window(first, last):
    """(start, end) from two days, or days with a time (2030-05-14T09:00), so a morning at home can stay out."""
    def one(raw, whole_day):
        if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", str(raw)) and local(raw + ":00"):
            return local(raw + ":00")
        d = day(raw)
        return datetime(d.year, d.month, d.day) + timedelta(days=whole_day)
    a, b = one(first, 0), one(last, 1)
    if b <= a:
        raise TripError("the end is before the start")
    if (b - a).days > 61:
        raise TripError("that is more than 60 days; pick one trip")
    return a, b


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        raise TripError("can't open the Timeline file")
    except ValueError:
        raise TripError("the Timeline file isn't complete JSON; export it again")
    if isinstance(data, list):
        raise TripError("this looks like an iPhone Timeline export, which trip-story can't read yet; use the photos")
    if not isinstance(data, dict) or not isinstance(data.get("semanticSegments"), list):
        raise TripError("this isn't a Timeline export from the phone (no semanticSegments in it)")
    return data


def _dict(v):
    return v if isinstance(v, dict) else {}


def _homes(data, visits, home, guessed):
    """Every home there is: the one given, the export's own profile, and the visits labelled as home. Google also
    guesses homes, and a guess can be a hotel: when it isn't one of the known homes, the person says which it is."""
    homes = [home] if home else []
    places = _dict(data.get("userLocationProfile")).get("frequentPlaces")
    for p in places if isinstance(places, list) else []:
        if _dict(p).get("label") == "HOME":
            homes.append(latlng(p.get("placeLocation")))
    homes = [h for h in homes + [v["at"] for v in visits if v["type"] == "HOME"] if h]
    places = []  # each guessed place once, with every visit to it
    for v in visits:
        if v["type"] != "INFERRED_HOME" or (v["at"] and any(meters(h, v["at"]) <= HOME_M for h in homes)):
            continue
        if not v["at"]:
            v["type"] = "HOME"  # nothing to show or ask about; it only breaks the way
            continue
        group = next((g for g in places if any(meters(x["at"], v["at"]) <= HOME_M for x in g)), None)
        if group:
            group.append(v)
        else:
            places.append([v])
    answers = guessed.split(",") if guessed else []
    if answers and not places:
        raise TripError("there is no guessed home to ask about on these dates; run it again without --guessed")
    if len(answers) != len(places):
        when = ["%d) from %s to %s" % (n, _iso(g[0]["from"]).replace("T", " "), _iso(g[0]["to"]).replace("T", " "))
                for n, g in enumerate(places, 1)]
        raise TripError("nothing was written: Google guesses that %d places could be the home: %s. Say for each, in this "
                        "order, home or stop (a hotel, a friend's), like --guessed %s"
                        % (len(places), "; ".join(when), ",".join(["stop"] * (len(places) - 1) + ["home"])))
    for g, answer in zip(places, answers):
        for v in g if answer == "home" else []:
            v["type"] = "HOME"
            homes.append(v["at"])
    return homes


def spots(points):
    """Split the points of one stay into the spots it was spent at: [{at, from, to}], each long enough to count."""
    out = []
    for t, p in points:
        if out and meters(out[-1]["at"], p) <= SPOT_M:
            s = out[-1]
            s["n"] += 1
            s["at"] = (s["at"][0] + (p[0] - s["at"][0]) / s["n"], s["at"][1] + (p[1] - s["at"][1]) / s["n"])
            s["to"] = t
        else:
            out.append({"at": p, "from": t, "to": t, "n": 1})
    return [s for s in out if s["n"] >= 2 and s["to"] - s["from"] >= timedelta(minutes=SPOT_MIN)]


def _pt(p):
    return [round(p[0], 5), round(p[1], 5)]


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M")


def without(spans, a, b):
    """The spans with the time from a to b taken out."""
    out = []
    for x, y in spans:
        if b <= x or a >= y:
            out.append([x, y])
        else:
            out += [s for s in ([x, a], [b, y]) if s[0] < s[1]]
    return out


def cut(path, first, last, home=None, no_home=False, guessed=None):
    """({"stops", "route", "away"}, what was left out). Fails when it can't tell where home is."""
    start, end = window(first, last)
    data = _read(path)
    visits, points = [], []
    for seg in data["semanticSegments"]:
        seg = _dict(seg)
        a, b = local(seg.get("startTime")), local(seg.get("endTime"))
        if not a or not b or b <= start or a >= end:
            continue
        for x in seg["timelinePath"] if isinstance(seg.get("timelinePath"), list) else []:
            t, p = local(_dict(x).get("time")), latlng(_dict(x).get("point"))
            if t and p and start <= t < end:
                points.append((t, p))
        v = _dict(seg.get("visit"))
        top = _dict(v.get("topCandidate"))
        at = latlng(_dict(top.get("placeLocation")).get("latLng"))
        kind = top.get("semanticType")
        if kind in ("HOME", "INFERRED_HOME") or (at and not v.get("hierarchyLevel")):
            # deeper levels are places inside this one; a home counts at any level, even with no place written
            score = top.get("probability")
            pid = top.get("placeId")
            visits.append({"at": at, "from": max(a, start), "to": min(b, end), "type": kind,
                           "score": float(score) if isinstance(score, (int, float)) else 0.0,
                           "place_id": pid if isinstance(pid, str) and re.fullmatch(r"[\w-]{10,200}", pid) else None})
    if not visits and not points:
        raise TripError("the Timeline has nothing on these dates")
    visits.sort(key=lambda v: v["from"])
    points.sort(key=lambda x: x[0])
    homes = _homes(data, visits, home, guessed)
    blind = next((v for v in visits if v["type"] == "HOME" and not v["at"]), None)
    if blind and not homes:
        raise TripError("the export says there was a stay at home from %s to %s but not where, so nothing was written; "
                        "give the home with --home LAT,LNG" % (_iso(blind["from"]).replace("T", " "),
                                                               _iso(blind["to"]).replace("T", " ")))
    if not homes and not no_home:
        raise TripError("can't tell where home is in this export, so nothing was written; "
                        "give it with --home LAT,LNG, or say --no-home if the trip never touched home")

    def near(p):
        return any(meters(h, p) <= HOME_M for h in homes)

    left = {"home": 0, "legs": 0}
    kept, chain, prev = [], [], None  # chain = the current unbroken run of stops away from home; prev = (stop id, visit)
    route, away, at_home = [], [], []
    for v in visits:
        if v["type"] == "HOME" or near(v["at"]):
            left["home"] += 1
            at_home.append((v["from"], v["to"]))
            prev, chain = None, []
            continue
        if prev:
            leg = [(t, p) for t, p in points if prev[1]["to"] < t < v["from"]]
            if any(near(p) for _, p in leg):
                left["legs"] += 1
                chain = []
            else:
                line = [prev[1]["at"]]
                for _, p in leg:
                    if meters(line[-1], p) >= THIN_M:
                        line.append(p)
                line.append(v["at"])
                route.append({"day": v["from"].date().isoformat(), "ends": [prev[0], "s%d" % (len(kept) + 1)],
                              "points": [_pt(p) for p in line]})
        if chain:
            away[-1][1] = max(away[-1][1], v["to"])
        else:
            away.append([v["from"], v["to"]])
        chain.append(v)
        inside = [(t, p) for t, p in points if v["from"] <= t <= v["to"] and not near(p)]
        found = spots(inside)
        stop = {"id": "s%d" % (len(kept) + 1), "name": None, "from": _iso(v["from"]), "to": _iso(v["to"]),
                "lat": _pt(v["at"])[0], "lng": _pt(v["at"])[1], "place_id": v["place_id"],
                "score": round(v["score"], 2), "level": "unchecked", "why": "", "photos": []}
        if v["score"] < SURE_SCORE or not v["place_id"]:
            stop["level"], stop["why"] = "guess", "Google isn't sure about this place"
        if len(found) > 1:
            stop["level"], stop["why"] = "guess", "the points show more than one spot during this stay"
            stop["spots"] = [{"lat": _pt(s["at"])[0], "lng": _pt(s["at"])[1], "from": _iso(s["from"]),
                              "to": _iso(s["to"])} for s in found]
        kept.append(stop)
        if not prev or v["to"] >= prev[1]["to"]:  # a visit inside a longer one doesn't end it
            prev = (stop["id"], v)
    if not kept:
        raise TripError("on these dates the Timeline has no stop away from home")
    for a, b in at_home:
        away = without(away, a, b)
    return {"stops": kept, "route": route, "away": [[_iso(a), _iso(b)] for a, b in away]}, left
