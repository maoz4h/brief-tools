#!/usr/bin/env python3
"""trip-story's helper. Everything lives in one private trip folder: trip.json, cards.json, photos/ and out/.

  trip.py new FOLDER --from DAY --to DAY [--timeline FILE] [--lang en] [--home LAT,LNG | --no-home]
             [--guessed home|stop[,...]]
  trip.py fetch FOLDER --link ALBUM    a shared Google Photos album's photos of these dates, into FOLDER/in
  trip.py photos FOLDER --in PHOTOS [--on-the-way] [--home LAT,LNG | --no-home]
  trip.py show FOLDER            the stops, what is known about each and from where
  trip.py edit FOLDER            changes as JSON on standard input (see SKILL.md)
  trip.py check FOLDER           what still has to be checked or asked
  trip.py cards FOLDER [--widget]
  trip.py maps FOLDER [--only s1,s2]
  trip.py message FOLDER
  trip.py page FOLDER
  trip.py album FOLDER draft|edit|check|sheet|export ...   (see album.py)
"""
import json
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True  # nothing is written into the plugin's own folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cards  # noqa: E402
import page  # noqa: E402
import photos  # noqa: E402
import timeline  # noqa: E402
from timeline import TripError  # noqa: E402

FORMAT = 1
LEVELS = ("unchecked", "guess", "missing", "sure")
MAX_CARDS = 12
MAPS_MAX = 20  # Google's own limit for one link
_URL = re.compile(r"https?://[^\s\"'<>`\\]+\Z")
_ID = re.compile(r"[\w-]{10,200}\Z", re.ASCII)


def _time(v):
    return isinstance(v, str) and bool(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", v)) and bool(
        timeline.local(v + ":00"))


def _s(limit):
    return lambda v: isinstance(v, str) and len(v) <= limit


def _num(top):
    return lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) <= top


def _ids(v):
    return isinstance(v, list) and all(isinstance(x, str) and re.fullmatch(r"p\d{3,}", x) for x in v)


STOP = {"name": _s(120), "text": _s(3000), "note": _s(1000), "why": _s(300), "source": _s(500), "kind": _s(60),
        "level": lambda v: v in LEVELS, "place_id": lambda v: v is None or (isinstance(v, str) and bool(_ID.match(v))),
        "url": lambda v: v is None or (isinstance(v, str) and len(v) <= 1000 and bool(_URL.match(v))),
        "lat": _num(90), "lng": _num(180), "from": _time,
        "to": _time, "photos": _ids, "page_photos": _ids,
        "save": lambda v: isinstance(v, bool)}
TRIP = {"title": _s(120), "intro": _s(2000), "message": _s(3000), "lang": lambda v: isinstance(v, str) and bool(
            re.fullmatch(r"[a-z]{2,3}", v)), "dir": lambda v: v in ("ltr", "rtl"),
        "labels": lambda v: isinstance(v, dict) and all(isinstance(x, str) and len(x) <= 80 for x in v.values()),
        "days": lambda v: isinstance(v, dict) and all(
            re.fullmatch(r"\d{4}-\d\d-\d\d", k) and isinstance(d, dict) and set(d) <= {"heading", "text"}
            and all(isinstance(x, str) and len(x) <= 3000 for x in d.values()) for k, d in v.items())}
PHOTO = {"hide": lambda v: isinstance(v, bool), "note": _s(300)}


def in_a_repo(folder):
    at = os.path.realpath(folder)
    while True:
        if os.path.exists(os.path.join(at, ".git")):
            return True
        up = os.path.dirname(at)
        if up == at:
            return False
        at = up


def load(folder):
    try:
        with open(os.path.join(folder, "trip.json"), encoding="utf-8") as f:
            trip = json.load(f)
    except OSError:
        raise TripError("no trip.json in that folder; start with `trip.py new`")
    except ValueError:
        raise TripError("trip.json is broken")
    if not isinstance(trip, dict) or trip.get("format") != FORMAT:
        raise TripError("trip.json is from another version of trip-story")
    named = [p["id"] for p in trip["photos"]] + [x for s in trip["stops"] for x in s["photos"]]
    if not _ids(named):  # these become file names
        raise TripError("trip.json is broken: a photo's id isn't one of ours")
    return trip


def save(folder, trip):
    """Written whole or not at all, and readable only by this person."""
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".trip")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(trip, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(folder, "trip.json"))


def _set(target, new, rules, where):
    if not isinstance(new, dict) or not new:
        raise TripError(where + ": nothing to set")
    for k, v in new.items():
        if k not in rules:
            raise TripError("%s: can't set '%s'" % (where, k))
        if not rules[k](v):
            raise TripError("%s: '%s' isn't valid" % (where, k))
        target[k] = v


def edit(trip, changes):
    """Apply a list of changes, all or none."""
    if not isinstance(changes, list) or not changes:
        raise TripError("give a list of changes")
    known = {p["id"] for p in trip["photos"]}
    for n, c in enumerate(changes, 1):
        where = "change %d" % n
        if not isinstance(c, dict):
            raise TripError(where + ": not an object")
        if len(set(c) & {"trip", "stop", "add", "drop", "split", "photo"}) != 1:
            raise TripError(where + ": one of trip, stop, add, drop, split or photo")
        stop = None
        if "stop" in c or "drop" in c or "split" in c:
            sid = c.get("stop") or c.get("drop") or c.get("split")
            stop = next((s for s in trip["stops"] if s["id"] == sid), None)
            if not stop:
                raise TripError("%s: no stop %s" % (where, sid))
        if "trip" in c:
            _set(trip, c["trip"], TRIP, where)
        elif "photo" in c:
            p = next((p for p in trip["photos"] if p["id"] == c["photo"]), None)
            if not p:
                raise TripError("%s: no photo %s" % (where, c["photo"]))
            _set(p, c.get("set"), PHOTO, where)
        elif "drop" in c:
            trip["last_stop"] = max(trip.get("last_stop", 0), int(stop["id"][1:]))
            trip["stops"].remove(stop)
            _unroute(trip, stop, c.get("join") is True)
        elif "split" in c:
            at = c.get("at")
            if not isinstance(at, str) or not _time(at) or not stop["from"] < at < stop["to"]:
                raise TripError(where + ": 'at' must be a time inside that stop")
            taken = {p["id"]: p["taken"] for p in trip["photos"]}
            new = dict(stop, id=_next(trip), level="guess", why="split from " + stop["id"], name=None, place_id=None,
                       photos=[p for p in stop["photos"] if taken.get(p, "") >= at], **{"from": at})
            for k in ("url", "text", "source", "note", "kind", "page_photos", "save"):
                new.pop(k, None)  # those were about the first place
            stop["place_id"] = stop["name"] = None  # Google's place may be either half, so neither keeps it
            for s in (stop, new):
                s["lat"] = s["lng"] = None
            for x in stop.get("spots") or []:
                half = new if x["from"] >= at or (x["to"] > at and x["from"] > stop["from"]) else stop
                half["lat"], half["lng"] = x["lat"], x["lng"]
            for s in (stop, new):
                s.pop("spots", None)
                s["part_of"] = stop.get("part_of", stop["id"])  # their roads end where Google put the whole stay
            stop.update(to=at, level="guess", why="split in two", photos=[p for p in stop["photos"] if p not in new["photos"]])
            for r in trip["route"]:
                if r["ends"][0] == stop["id"]:
                    r["ends"][0] = new["id"]
            trip["stops"].insert(trip["stops"].index(stop) + 1, new)
        elif "add" in c:
            new = {"id": _next(trip), "name": None, "lat": None, "lng": None, "place_id": None, "score": 0,
                   "level": "guess", "why": "", "photos": []}
            _set(new, c["add"], STOP, where)
            if "from" not in new:
                raise TripError(where + ": a new stop needs 'from'")
            new.setdefault("to", new["from"])
            trip["dropped"] = timeline.without(trip.get("dropped", []), new["from"], new["to"])
            if trip.get("away") and not any(a <= new["from"] and new["to"] <= b for a, b in trip["away"]):
                trip["away"].append([new["from"], new["to"]])
            stop = new
            trip["stops"].append(new)
        else:
            _set(stop, c.get("set"), STOP, where)
        if stop and "drop" not in c:
            if stop["level"] == "sure" and not (stop.get("source") or "").strip():
                raise TripError(where + ": a stop is sure only with a 'source' (a link, or the person)")
            if stop["level"] == "sure" and not (stop.get("name") or "").strip():
                raise TripError(where + ": a stop is sure only with a name")
            if (stop.get("lat") is None) != (stop.get("lng") is None):
                raise TripError(where + ": give both lat and lng")
            if stop["to"] < stop["from"]:
                raise TripError(where + ": it ends before it starts")
            if not set(stop["photos"] + (stop.get("page_photos") or [])) <= known:
                raise TripError(where + ": no such photo")
    trip["stops"].sort(key=lambda s: s["from"])


def _unroute(trip, stop, join=False):
    """A dropped stop takes its roads and its time with it, so nothing shows where it was. Half of a split stay takes
    the whole stay's roads, because they end at the point Google gave for both. With join, for a place that isn't
    private, the road stays and passes through it."""
    sid = stop["id"]
    if join:
        half = next((s for s in trip["stops"] if stop.get("part_of") and s.get("part_of") == stop["part_of"]), None)
        before = next((r for r in trip["route"] if r["ends"][1] == sid), None)
        after = next((r for r in trip["route"] if r["ends"][0] == sid), None)
        if half:
            for r in trip["route"]:
                r["ends"] = [half["id"] if x == sid else x for x in r["ends"]]
        elif before and after:
            before.update(day=after["day"], ends=[before["ends"][0], after["ends"][1]],
                          points=before["points"] + after["points"])
            trip["route"].remove(after)
        trip["route"] = [r for r in trip["route"] if sid not in r["ends"]]
        return
    gone = {sid} | {s["id"] for s in trip["stops"] if stop.get("part_of") and s.get("part_of") == stop["part_of"]}
    trip["route"] = [r for r in trip["route"] if not gone & set(r["ends"])]
    # its time, and the way to it and from it
    a = max([s["to"] for s in trip["stops"] if s["from"] <= stop["from"]], default="")
    b = min([s["from"] for s in trip["stops"] if s["from"] > stop["from"] and s["to"] > stop["to"]], default="~")
    if a < stop["to"]:  # else it was inside a longer stop, whose time stays
        out = [[a, max(b, stop["to"])]]
        for s in trip["stops"]:
            out = timeline.without(out, s["from"], s["to"])
        for x, y in out:
            trip["away"] = timeline.without(trip.get("away") or [], x, y)
        trip["dropped"] = trip.get("dropped", []) + out  # photos from these times never come in


def _next(trip):
    """A new stop id, never one that was used before."""
    trip["last_stop"] = max([trip.get("last_stop", 0)] + [int(s["id"][1:]) for s in trip["stops"]]) + 1
    return "s%d" % trip["last_stop"]


def read_cards(folder):
    try:
        with open(os.path.join(folder, "cards.json"), encoding="utf-8") as f:
            raw = f.read()
    except (OSError, UnicodeDecodeError):
        return None, ["no cards.json in the trip folder"], set()
    doc, bad = cards.load_cards(raw)
    if doc is None:
        return None, bad, set()
    data = json.loads(raw)
    items = data if isinstance(data, list) else data["cards"]
    if len(items) > MAX_CARDS:
        bad.append("more than %d cards; ask only what changes the result" % MAX_CARDS)
    asked = set()
    for c in items:
        if isinstance(c, dict):
            many = c.get("stops") if isinstance(c.get("stops"), list) else []
            asked.update(x for x in [c.get("stop"), *many] if isinstance(x, str))
    return doc, bad, asked


def open_stops(trip):
    return [s for s in trip["stops"] if s["level"] != "sure"]


def maps(trip, only=None):
    """([links], [names left out]). Each link opens up to 20 places, with Save and Share in Google Maps."""
    ids, left = [], []
    for s in trip["stops"]:
        if only and s["id"] not in only:
            continue
        if s["level"] != "sure" or not s.get("place_id"):
            left.append(s.get("name") or s["id"])
        elif s.get("save") is not False and s["place_id"] not in ids:
            ids.append(s["place_id"])
    return ["https://www.google.com/maps/@?api=1&map_action=shortlist&place_ids=" + ",".join(ids[i:i + MAPS_MAX])
            for i in range(0, len(ids), MAPS_MAX)], left


def show(trip):
    out = ["%s, %s to %s: %d stops, %d photos" % (trip.get("title") or "(no title)", trip["dates"][0],
                                                  trip["dates"][1], len(trip["stops"]), len(trip["photos"]))]
    for s in trip["stops"]:
        out.append("%s · %s to %s · %s · %s · place id %s · %s,%s · %d photos%s%s" % (
            s["id"], s["from"].replace("T", " "), s["to"][11:], s.get("name") or "no name", s["level"],
            s.get("place_id") or "none", s.get("lat"), s.get("lng"), len(s["photos"]),
            " · why: " + s["why"] if s.get("why") and s["level"] != "sure" else "",
            " · source: " + s["source"] if s.get("source") else ""))
        for x in s.get("spots") or []:
            out.append("   spot %s,%s from %s to %s" % (x["lat"], x["lng"], x["from"][11:], x["to"][11:]))
    placed = {p for s in trip["stops"] for p in s["photos"]}
    loose = [p for p in trip["photos"] if p["id"] not in placed]
    if loose:
        out.append("Photos at no stop: " + ", ".join("%s (%s)" % (p["id"], p["taken"][:16].replace("T", " "))
                                                     for p in loose[:30]) + (" ..." if len(loose) > 30 else ""))
    return "\n".join(out)


VALUED = {"--from", "--to", "--timeline", "--lang", "--home", "--in", "--only", "--style", "--size", "--book",
          "--pages", "--per", "--link", "--guessed"}
FLAGS = {"--no-home", "--on-the-way", "--widget", "--fresh"}


def parse(argv):
    words, opts, i = [], {}, 0
    while i < len(argv):
        a = argv[i]
        if a in VALUED:
            if i + 1 >= len(argv):
                raise TripError(a + " needs a value")
            opts[a[2:]] = argv[i + 1]
            i += 1
        elif a in FLAGS:
            opts[a[2:]] = True
        elif a.startswith("--"):
            raise TripError("unknown option " + a)
        else:
            words.append(a)
        i += 1
    if "home" in opts:
        opts["home"] = timeline.latlng(opts["home"])
        if not opts["home"]:
            raise TripError("--home needs LAT,LNG")
    return words, opts


def left_out(left):
    said = {"home": "home visits", "legs": "legs that passed home", "other_dates": "photos from other dates",
            "no_time": "photos with no time in them", "at_home": "photos taken at home or on the way from or to it",
            "unreadable": "files that couldn't be read", "dropped": "photos from the time of a stop you dropped", "same": "photos already in"}
    blind = left.pop("no_place", 0)
    got = ["%d %s" % (n, said[k]) for k, n in left.items() if n]
    said = "Left out: " + ", ".join(got) if got else "Nothing left out"
    if blind:
        said += "\nNOTE: %d photos have no place in them, so I can't tell if they were taken at home" % blind
    return said


def main(argv):
    os.umask(0o077)  # everything written is for this person only
    words, opts = parse(argv)
    if len(words) < 2:
        raise TripError(__doc__.strip())
    cmd, folder = words[0], os.path.abspath(os.path.expanduser(words[1]))
    if in_a_repo(folder):
        raise TripError("that folder is inside a git repository, where a trip's places and photos could be pushed; "
                        "%s outside it" % ("pick a folder" if cmd == "new" else "move the trip"))
    if cmd == "new":
        if os.path.exists(os.path.join(folder, "trip.json")):
            raise TripError("there is already a trip in that folder")
        if not re.fullmatch(r"(home|stop)(,(home|stop))*", opts.get("guessed", "home")):
            raise TripError("--guessed is home or stop, one for each place, with commas between")
        if "from" not in opts or "to" not in opts:
            raise TripError("give --from and --to")
        timeline.window(opts["from"], opts["to"])
        lang = opts.get("lang", "en")
        trip = {"format": FORMAT, "dates": [opts["from"][:10], opts["to"][:10]],
                "window": [opts["from"], opts["to"]], "title": "", "lang": lang,
                "dir": "rtl" if lang in ("he", "ar", "fa", "ur", "yi") else "ltr", "stops": [], "route": [],
                "away": [], "photos": [], "timeline": "timeline" in opts}
        if not TRIP["lang"](lang):
            raise TripError("--lang is a short code like en or he")
        said = "No Timeline: the photos will make the stops"
        if "timeline" in opts:
            got, left = timeline.cut(os.path.expanduser(opts["timeline"]), opts["from"], opts["to"], opts.get("home"),
                                     opts.get("no-home", False), opts.get("guessed"))
            trip.update(got, last_stop=len(got["stops"]))
            said = left_out(left)
        os.makedirs(folder, exist_ok=True)
        os.chmod(folder, 0o700)
        save(folder, trip)
        print(show(trip) + "\n" + said)
        return 0
    trip = load(folder)
    if cmd == "fetch":
        import shared
        n, other, where = shared.fetch(opts.get("link", ""), trip.get("window") or trip["dates"], os.path.join(folder, "in"))
        print("%d photos downloaded to %s; %d more in the album are from other dates or couldn't be downloaded"
              % (n, where, other))
        if n + other >= 300:
            print("NOTE: a long album may show only its first photos this way; compare the number with the album")
    elif cmd == "photos":
        if "in" not in opts:
            raise TripError("give the folder of photos with --in")
        n, left = photos.add(trip, os.path.expanduser(opts["in"]), folder, opts.get("on-the-way", False),
                             opts.get("home"), opts.get("no-home", False))
        save(folder, trip)
        print("%d photos in. %s\n%s" % (n, left_out(left), show(trip)))
    elif cmd == "show":
        print(show(trip))
    elif cmd == "edit":
        try:
            changes = json.loads(sys.stdin.read())
        except ValueError:
            raise TripError("the changes aren't JSON")
        edit(trip, changes)
        save(folder, trip)
        print("Saved.\n" + show(trip))
    elif cmd == "check":
        doc, bad, asked = read_cards(folder)
        todo = open_stops(trip)
        for s in todo:
            print("PROBLEM: %s is %s%s%s" % (s["id"], s["level"], " (%s)" % s["why"] if s.get("why") else "",
                                             "; it has a card, waiting for the answer" if s["id"] in asked else
                                             "; check it, or ask with a card"))
        if not todo:
            print("Every stop is checked.")
        return 1 if todo else 0
    elif cmd == "cards":
        doc, bad, asked = read_cards(folder)
        for s in open_stops(trip):
            if s["id"] not in asked:
                bad.append("%s is %s and has no card (check it, or give a card \"stop\": \"%s\")"
                           % (s["id"], s["level"], s["id"]))
        if bad:
            print("\n".join("PROBLEM: " + b for b in bad))
            return 1
        print(cards.widget(doc) if opts.get("widget") else json.dumps(doc, ensure_ascii=False))
    elif cmd == "maps":
        links, left = maps(trip, set(opts["only"].split(",")) if "only" in opts else None)
        print("\n".join(links) if links else "No stop has an exact place in Google Maps.")
        if left:
            print("Left out, with no exact place: " + ", ".join(left))
    elif cmd == "message":
        if not (trip.get("message") or "").strip():
            raise TripError("write the message first (edit: trip.message)")
        print("\n\n".join([trip["message"].strip()] + maps(trip)[0]))
    elif cmd == "page":
        todo = open_stops(trip)
        links = maps(trip)[0]
        if not page.shown(trip):
            raise TripError("no stop is checked yet")
        print(page.build(trip, folder, links[0] if len(links) == 1 else None))
        if todo:
            print("NOTE: not on the page, still open: " + ", ".join(s["id"] for s in todo))
    elif cmd == "album":
        import album
        return album.main(folder, trip, words[2:], opts, lambda: save(folder, trip))
    else:
        raise TripError("unknown command " + cmd)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except TripError as err:
        print("PROBLEM: %s" % err)
        sys.exit(1)
    except Exception as err:  # say where, never what was in the data
        at = err.__traceback__
        while at.tb_next:
            at = at.tb_next
        print("PROBLEM: trip-story broke (%s, %s line %d); nothing after this step was saved"
              % (type(err).__name__, os.path.basename(at.tb_frame.f_code.co_filename), at.tb_lineno))
        sys.exit(1)
