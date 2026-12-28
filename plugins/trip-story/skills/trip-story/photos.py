"""Bring the trip's photos in: clean copies in the trip folder, matched to the stops by the time they were taken."""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
from datetime import timedelta

import jpeg
from timeline import HOME_M, TripError, local, meters, window

KINDS = (".jpg", ".jpeg", ".heic", ".heif", ".png", ".webp", ".tif", ".tiff")
MAX = 1000
EARLY = timedelta(minutes=10)  # a photo this long before or after a stop still belongs to it
NEAR = timedelta(minutes=45)   # further than EARLY and up to this, it joins that stop and makes it a guess
GAP = timedelta(minutes=60)    # with photos only: a longer pause, or a bigger distance, starts a new stop
FAR_M = 300


def sips(*args):
    if not shutil.which("sips"):
        raise TripError("this needs a Mac (its sips tool turns and resizes the pictures)")
    try:
        r = subprocess.run(["sips", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0


def to_jpeg(src, dst, longest=None, quality=92):
    """A JPEG copy, smaller when asked."""
    size = ["-Z", str(longest)] if longest else []
    return sips("-s", "format", "jpeg", "-s", "formatOptions", str(quality), *size, os.path.abspath(src),
                "--out", os.path.abspath(dst)) and os.path.isfile(dst)


def _load(path, tmp):
    if path.lower().endswith((".jpg", ".jpeg")):
        with open(path, "rb") as f:
            raw = f.read()
        try:
            return raw, jpeg.info(raw)
        except jpeg.NotJpeg:
            pass
    out = os.path.join(tmp, "x.jpg")
    if os.path.exists(out):
        os.remove(out)
    if not to_jpeg(path, out):
        return None, None
    with open(out, "rb") as f:
        raw = f.read()
    try:
        return raw, jpeg.info(raw)
    except jpeg.NotJpeg:
        return None, None


def _plain(path):
    """A real file, not a link to somewhere else."""
    return stat.S_ISREG(os.lstat(path).st_mode)


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M")


def add(trip, folder, into, on_the_way=False, home=None, no_home=False):
    """Copy the trip's photos from `folder` into `into`/photos and note them in `trip`. Returns what was left out."""
    if not os.path.isdir(folder):
        raise TripError("no such folder of photos")
    by_time = bool(trip.get("timeline") or trip.get("away"))
    if by_time and on_the_way and not home and not no_home:
        raise TripError("photos taken on the way can include home; add --home LAT,LNG so those stay out, "
                        "or --no-home if none were")
    if not by_time and not home and not no_home:
        raise TripError("with photos only, say where home is with --home LAT,LNG so photos taken there stay out, "
                        "or --no-home if none were")
    start, end = window(*(trip.get("window") or trip["dates"]))
    times = _times(folder)
    away = [(local(a + ":00"), local(b + ":00")) for a, b in trip.get("away") or []]
    names = sorted(os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs
                   if f.lower().endswith(KINDS) and not f.startswith(".") and _plain(os.path.join(d, f)))
    if len(names) > MAX:
        raise TripError("more than %d photos; pick the trip's own" % MAX)
    left = {"other_dates": 0, "no_time": 0, "at_home": 0, "unreadable": 0, "same": 0, "no_place": 0, "dropped": 0}
    have = {p.get("mark") for p in trip["photos"]}
    found = []
    os.makedirs(os.path.join(into, "photos"), exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for path in names:
            was = os.path.relpath(path, folder)
            with open(path, "rb") as f:
                mark = hashlib.sha256(f.read()).hexdigest()[:20]
            if mark in have:
                left["same"] += 1
                continue
            raw, x = _load(path, tmp)
            if not raw or not x["w"]:
                left["unreadable"] += 1
                continue
            t = x["taken"] or times.get(was)
            if not t:
                left["no_time"] += 1
                continue
            if not start <= t < end:
                left["other_dates"] += 1
                continue
            if home and x["at"] and meters(home, x["at"]) <= HOME_M:
                left["at_home"] += 1
                continue
            at = t.strftime("%Y-%m-%dT%H:%M:%S")
            if any(a < at < b for a, b in trip.get("dropped") or []):
                left["dropped"] += 1
                continue
            if by_time and not on_the_way and not any(a <= t <= b for a, b in away):
                left["at_home"] += 1
                continue
            if home and not x["at"]:
                left["no_place"] += 1
            have.add(mark)
            ready = os.path.join(tmp, "%d.jpg" % len(found))
            with open(ready, "wb") as f:
                f.write(jpeg.clean(raw, x["turn"], t))
            found.append((t, was, mark, ready, x))
        found.sort(key=lambda f: (f[0], f[1]))
        n = max([int(p["id"][1:]) for p in trip["photos"]] or [0])
        new = []
        for t, was, mark, ready, x in found:
            n += 1
            pid = "p%03d" % n
            shutil.move(ready, os.path.join(into, "photos", pid + ".jpg"))
            new.append(({"id": pid, "mark": mark, "taken": t.strftime("%Y-%m-%dT%H:%M:%S"), "w": x["w"], "h": x["h"]}, x))
    if not by_time and not trip["stops"]:
        _stops(trip, new)
    else:
        _match(trip, new)
    trip["photos"] += [p for p, _ in new]
    return len(new), left


def _times(folder):
    """times.json next to the photos ({"name.jpg": "2030-05-10T10:30:00"}), for photos whose own time was removed."""
    try:
        with open(os.path.join(folder, "times.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: local(v) for k, v in data.items() if local(v)} if isinstance(data, dict) else {}


def _match(trip, new):
    for p, _ in new:
        t = local(p["taken"])
        best = None
        for s in trip["stops"]:
            a, b = local(s["from"] + ":00"), local(s["to"] + ":00")
            off = max(a - t, t - b, timedelta(0))
            if off <= NEAR and (best is None or off < best[0]):
                best = (off, s)
        if best:
            best[1]["photos"].append(p["id"])
            if best[0] > EARLY and best[1]["level"] != "sure":
                best[1]["level"] = "guess"
                best[1]["why"] = "photos were taken %d minutes before or after it" % (best[0].seconds // 60)


def _stops(trip, new):
    """No Timeline: the photos' own times, and places when they have them, make the stops. All are guesses."""
    last = None
    for p, x in new:
        t = local(p["taken"])
        if (last is None or t - last["t"] > GAP or t.date() != last["t"].date()
                or (x["at"] and last["at"] and meters(x["at"], last["at"]) > FAR_M)):
            trip["stops"].append({"id": "s%d" % (len(trip["stops"]) + 1), "name": None, "from": _iso(t), "to": _iso(t),
                                  "lat": round(x["at"][0], 5) if x["at"] else None,
                                  "lng": round(x["at"][1], 5) if x["at"] else None, "place_id": None, "score": 0,
                                  "level": "guess", "why": "known only from the photos", "photos": []})
            last = {"at": x["at"]}
        s = trip["stops"][-1]
        s["to"] = _iso(t)
        s["photos"].append(p["id"])
        last = {"t": t, "at": x["at"] or last.get("at")}
