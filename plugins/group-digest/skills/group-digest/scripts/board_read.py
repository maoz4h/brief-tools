"""Read the kindergarten's board in a hidden Chrome of its own, signed in to nothing.

The Claude app's browser refuses new tabs once too many are open, and a scheduled run then had no browser.
This runs board.js, loads no picture, and writes into the folder it is given:
  albums.json, posts.json   for board.py
  words.json                {post id: its words}
It returns the counts, or raises NotRead with a reason board.py knows. The address and the words are never printed.
"""
from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
NO_LOAD = {"image", "media", "font"}
CHECK = "/security check|verify you are human|captcha/i.test(document.body ? document.body.innerText : '')"


class NotRead(Exception):
    """Its text is one of board.WHY."""


def is_board(url: str) -> bool:
    try:
        u = urllib.parse.urlsplit(url)
        host = u.hostname or ""
        plain = u.port is None and u.username is None
    except ValueError:
        return False
    return (u.scheme == "https" and plain
            and (host in ("padlet.com", "padlet.org") or host.endswith((".padlet.com", ".padlet.org"))))


def is_sign_in(url: str) -> bool:
    return urllib.parse.urlsplit(url).path.lower().startswith(("/auth", "/login", "/signin", "/sign-in"))


def script() -> str:
    """board.js as page.evaluate wants it: the function call itself, without the comments and the await."""
    js = (HERE / "board.js").read_text("utf-8")
    return js[js.index("await (async") + len("await "):].strip()


def _playwright():
    from playwright.sync_api import sync_playwright
    return sync_playwright()


def _route(r) -> None:
    if r.request.resource_type in NO_LOAD:
        r.abort()
    else:
        r.continue_()


def _load(page, address: str) -> dict:
    try:
        answer = page.goto(address, wait_until="domcontentloaded", timeout=45000)
    except Exception:
        raise NotRead("no-access") from None
    page.wait_for_timeout(3000)
    if is_sign_in(page.url):
        raise NotRead("sign-in")
    if not is_board(page.url):   # sent on to another site: nothing runs there
        raise NotRead("no-access")
    try:
        found = page.evaluate(script())
        return {**found, "words": page.evaluate("window.boardPosts")}
    except Exception:
        pass
    try:
        blocked = page.evaluate(CHECK)
    except Exception:
        blocked = False
    raise NotRead("captcha" if blocked else "error" if answer and answer.ok else "no-access")


def read(address: str, out: Path, playwright=_playwright) -> dict:
    if not is_board(address):
        raise NotRead("config")
    try:
        ctx = playwright()
    except ImportError:
        raise NotRead("no-browser") from None
    with ctx as p:
        try:
            chrome = p.chromium.launch(channel="chrome", headless=True)
        except Exception:
            raise NotRead("no-browser") from None
        try:
            page = chrome.new_page(service_workers="block")   # so that _route sees every request
            page.route("**/*", _route)
            found = _load(page, address)
        finally:
            chrome.close()
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ("albums", "posts", "words"):
        (out / f"{name}.json").write_text(json.dumps(found[name], ensure_ascii=False), "utf-8")
    return {"total": found["total"], "albums": len(found["albums"]), "recent": len(found["posts"])}
