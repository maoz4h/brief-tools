"""Download a public Google Photos shared album (photos.app.goo.gl link)
straight to a folder on this Mac. The images never pass through the model:
this prints only titles, counts and dates.

How: the shared-album page embeds its items as data (AF_initDataCallback
'ds:1'): id, base image URL, width, height, timestamp. Appending "=d" to the
base URL downloads the original. Only Google hosts are followed.
Standard library only.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
LINK_HOSTS = {"photos.app.goo.gl", "photos.google.com", "goo.gl"}
IMAGE_HOST = "lh3.googleusercontent.com"
MAX_IMAGE = 60 * 1024**2
VIDEO_KEY = "76647426"  # metadata key Google sets on video items


class AlbumError(Exception):
    pass


def _open(url: str, limit: int):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=60) as r:
        host = urllib.parse.urlparse(r.geturl()).hostname or ""
        data = r.read(limit + 1)
    if len(data) > limit:
        raise AlbumError("response too large")
    return host, data


def check_link(url: str) -> str:
    u = urllib.parse.urlparse(url.strip())
    if u.scheme != "https" or u.hostname not in LINK_HOSTS:
        raise AlbumError(f"not a Google Photos album link: {url[:60]}")
    return url.strip()


def parse_album(page: str) -> dict:
    i = page.find("AF_initDataCallback({key: 'ds:1'")
    if i < 0:
        raise AlbumError("album data not found (private album, or a sign-in page)")
    j = page.index("data:", i) + 5
    k = page.index(", sideChannel:", j)
    d = json.loads(page[j:k])
    items, seen = [], set()
    for it in d[1] or []:
        if not (isinstance(it, list) and len(it) > 2 and isinstance(it[1], list)):
            continue
        iid, base = it[0], it[1][0]
        if iid in seen or not isinstance(base, str):
            continue
        seen.add(iid)
        meta = next((x for x in it if isinstance(x, dict)), {})
        if VIDEO_KEY in meta:
            continue
        if urllib.parse.urlparse(base).hostname != IMAGE_HOST:
            continue
        ts = it[2] if isinstance(it[2], int) else 0
        items.append({"id": iid, "url": base, "taken": ts})
    title = d[3][1] if isinstance(d[3], list) and len(d[3]) > 1 and isinstance(d[3][1], str) else ""
    album_id = d[3][0] if isinstance(d[3], list) and d[3] and isinstance(d[3][0], str) else ""
    return {"title": title, "album_id": album_id, "items": items, "partial": bool(d[2])}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def resolve(link: str) -> str:
    """photos.app.goo.gl answers a plain client with a redirect to the album
    (and a browser with a script page), so ask plainly and read Location."""
    link = check_link(link)
    if urllib.parse.urlparse(link).hostname == "photos.google.com":
        return link
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"})
    try:
        opener.open(req, timeout=30)
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location", "")
        if 300 <= e.code < 400 and urllib.parse.urlparse(loc).hostname == "photos.google.com":
            return loc
    raise AlbumError("the short link did not lead to a Google Photos album")


def fetch_album(link: str, dest: Path, skip_ids: set[str] | frozenset = frozenset()) -> dict:
    """Download the album's photos into dest, except items in skip_ids (photos
    already checked in an earlier run). Returns title, album id, counts, the
    list of (date, file name) and the ids of the items downloaded."""
    host, raw = _open(resolve(link), 20 * 1024**2)
    if host not in LINK_HOSTS:
        raise AlbumError(f"the link went to {host}, not Google Photos (needs a sign-in?)")
    album = parse_album(raw.decode("utf-8", "replace"))
    dest.mkdir(parents=True, exist_ok=True)

    def get(n_item):
        n, item = n_item
        name = f"album-{album['album_id'][-10:]}-{n:04d}.jpg"
        try:
            h, data = _open(item["url"] + "=d", MAX_IMAGE)
            if h != IMAGE_HOST and not h.endswith(".googleusercontent.com"):
                return None
        except Exception:
            return None
        (dest / name).write_bytes(data)
        when = datetime.fromtimestamp(item["taken"] / 1000, timezone.utc).date().isoformat() if item["taken"] else None
        return when, name

    todo = [(n, it) for n, it in enumerate(album["items"], 1) if it["id"] not in skip_ids]
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(get, todo))
    got = [r for r in results if r]
    ids = [it["id"] for (n, it), r in zip(todo, results) if r]
    return {"title": album["title"], "album_id": album["album_id"], "link": link,
            "found": len(album["items"]), "new": len(todo), "downloaded": len(got),
            "partial": album["partial"], "files": got, "ids": ids}
