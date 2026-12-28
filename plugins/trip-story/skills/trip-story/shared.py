"""Download one trip's photos from a shared Google Photos album (a link anyone with it can open). No sign-in.

Google has no official way to read a shared album, so this reads the album's own page. When the page changes it stops
and says to download the album by hand."""
import hashlib
import http.client
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from timeline import TripError, window

SHORT, LONG = "photos.app.goo.gl", "photos.google.com"  # where a shared album's link starts
_LINK = re.compile(r"https://(?:%s/\w+|%s/share/[\w-]+(?:\?key=[\w-]+)?)\Z" % (re.escape(SHORT), re.escape(LONG)), re.ASCII)
_ITEM = re.compile(r'\["(AF1Qip[\w-]+)",\["(https://lh3\.googleusercontent\.com/[\w/=.-]+)",(\d+),(\d+)'
                   r'(.*?)\],(\d{12,13}),"[^"]*",(-?\d+)', re.S)
HAND = ("couldn't read that album; in Google Photos open it, choose Download all, and give the folder with "
        "`trip.py photos --in`")
MAX_MB = 60


class _Only(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if u.scheme != "https" or u.hostname not in (SHORT, LONG):
            raise TripError("that album isn't open to anyone with the link, so it can't be read")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.build_opener(_Only).open(req, timeout=60) as r:
            raw = r.read(limit + 1)
    except (urllib.error.URLError, OSError, http.client.HTTPException):
        return None
    return raw if len(raw) <= limit else None


def items(html):
    """[(id, address, local time)] from the album's page."""
    out, seen = [], set()
    for pid, url, _, _, extra, ms, off in _ITEM.findall(html):
        if pid in seen:
            continue
        seen.add(pid)
        t = datetime.fromtimestamp(int(ms) / 1000, timezone.utc).replace(tzinfo=None) + timedelta(milliseconds=int(off))
        out.append((pid, url, t))
    return out


def fetch(link, dates, into):
    if not _LINK.match(link):
        raise TripError("give the album's own share link from Google Photos")
    raw = _get(link, 40000000)
    found = items(raw.decode("utf-8", "replace")) if raw else []
    if not found:
        raise TripError(HAND)
    start, end = window(*dates)
    want = sorted((f for f in found if start <= f[2] < end), key=lambda f: (f[2], f[0]))
    os.makedirs(into, mode=0o700, exist_ok=True)

    def one(job):
        pid, url, t = job
        raw = _get(url.split("=")[0] + "=w16383-h16383", MAX_MB * 1000000)
        if not raw or raw[:3] != b"\xff\xd8\xff":
            return None
        name = hashlib.sha256(pid.encode()).hexdigest()[:16] + ".jpg"  # the same photo keeps its name next time
        with open(os.path.join(into, name), "wb") as f:
            f.write(raw)
        return name, t.strftime("%Y-%m-%dT%H:%M:%S")
    with ThreadPoolExecutor(6) as pool:
        times = dict(r for r in pool.map(one, want) if r)
    if not times:
        raise TripError("the album has no photos from these dates" if not want else HAND)
    book = os.path.join(into, "times.json")
    try:
        with open(book, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    with open(book, "w", encoding="utf-8") as f:
        json.dump({**(old if isinstance(old, dict) else {}), **times}, f)
    return len(times), len(found) - len(times), into
