"""Upload matched photos to a Google Photos album this app created.

Google Photos Library API rules since 2025-03-31: an app may only upload and
manage what it created itself (scopes photoslibrary.appendonly and
photoslibrary.readonly.appcreateddata). Sharing an album through the API is
gone, so the user shares the album once by hand in the Photos app.

The OAuth client (id and secret) and the refresh token live only in the macOS
Keychain (service "group-digest-google-photos"), never in files or output.
Standard library plus keyring.
"""
from __future__ import annotations

import base64
import configparser
import hashlib
import http.server
import json
import secrets
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import keyring

SERVICE = "group-digest-google-photos"
SCOPES = "https://www.googleapis.com/auth/photoslibrary.appendonly " \
         "https://www.googleapis.com/auth/photoslibrary.readonly.appcreateddata"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://photoslibrary.googleapis.com/v1"
BATCH = 50  # batchCreate limit


class PhotosError(Exception):
    pass


# ---------- credentials (Keychain only) ----------

def import_client(client_json: str | None = None, rclone_remote: str | None = None) -> None:
    """Store an OAuth Desktop client in the Keychain. From a client JSON file
    downloaded from Google Cloud, or from an rclone remote that already uses
    the user's own client. Values are never printed."""
    if client_json:
        data = json.loads(Path(client_json).expanduser().read_text("utf-8"))
        c = data.get("installed") or data.get("web") or data
        cid, csec = c.get("client_id"), c.get("client_secret")
    else:
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(Path.home() / ".config/rclone/rclone.conf")
        if rclone_remote not in cp:
            raise PhotosError(f"rclone remote not found: {rclone_remote}")
        cid = cp[rclone_remote].get("client_id")
        csec = cp[rclone_remote].get("client_secret")
    if not cid or not csec:
        raise PhotosError("no client id/secret found there")
    keyring.set_password(SERVICE, "client", json.dumps({"id": cid, "secret": csec}))


def _client() -> dict:
    raw = keyring.get_password(SERVICE, "client")
    if not raw:
        raise PhotosError("no OAuth client yet: run gphotos-login")
    return json.loads(raw)


def _post_form(url: str, fields: dict) -> dict:
    body = urllib.parse.urlencode(fields).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body), timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise PhotosError(f"sign-in failed ({e.code}): {_err(e)}") from None


def _err(e: urllib.error.HTTPError) -> str:
    try:
        d = json.loads(e.read())
        return d.get("error_description") or d.get("error", {}).get("message") or str(d.get("error"))
    except Exception:
        return e.reason


def login(timeout: int = 300) -> None:
    """Loopback OAuth with PKCE: opens the browser, the user signs in and
    approves, Google redirects to 127.0.0.1 here. Stores the refresh token."""
    c = _client()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state:
                got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<p>Done. You can close this tab.</p>".encode())

        def log_message(self, *args):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": c["id"], "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPES, "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})
    srv.timeout = 2

    def serve():
        deadline = time.monotonic() + timeout
        while "code" not in got and "error" not in got and time.monotonic() < deadline:
            srv.handle_request()

    t = threading.Thread(target=serve)
    t.start()
    subprocess.run(["/usr/bin/open", url], check=False)
    t.join(timeout + 5)
    srv.server_close()
    if "code" not in got:
        raise PhotosError("sign-in not completed" + (f": {got['error']}" if "error" in got else ""))
    tok = _post_form(TOKEN_URL, {
        "client_id": c["id"], "client_secret": c["secret"], "code": got["code"],
        "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect})
    if not tok.get("refresh_token"):
        raise PhotosError("Google returned no refresh token")
    keyring.set_password(SERVICE, "refresh_token", tok["refresh_token"])


def signed_in() -> bool:
    return bool(keyring.get_password(SERVICE, "refresh_token") and keyring.get_password(SERVICE, "client"))


def _access_token() -> str:
    c = _client()
    rt = keyring.get_password(SERVICE, "refresh_token")
    if not rt:
        raise PhotosError("not signed in: run gphotos-login")
    return _post_form(TOKEN_URL, {"client_id": c["id"], "client_secret": c["secret"],
                                  "refresh_token": rt, "grant_type": "refresh_token"})["access_token"]


# ---------- API ----------

class Photos:
    def __init__(self):
        self.token = _access_token()
        self.last_ids: dict[str, str] = {}  # upload token -> media item id, from add_batch

    def _call(self, method: str, path: str, body=None, headers=None, raw: bytes | None = None):
        h = {"Authorization": f"Bearer {self.token}", **(headers or {})}
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(API + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                out = r.read()
        except urllib.error.HTTPError as e:
            raise PhotosError(f"Google Photos {e.code}: {_err(e)}") from None
        return out

    def album(self, album_id: str | None, title: str) -> tuple[str, str]:
        """Return (id, url) of the app's album, creating it if needed."""
        if album_id:
            try:
                a = json.loads(self._call("GET", f"/albums/{album_id}"))
                return a["id"], a.get("productUrl", "")
            except PhotosError:
                pass  # deleted or not ours: make a new one
        a = json.loads(self._call("POST", "/albums", {"album": {"title": title}}))
        return a["id"], a.get("productUrl", "")

    def upload(self, path: Path) -> str:
        return self._call("POST", "/uploads", raw=path.read_bytes(), headers={
            "Content-Type": "application/octet-stream",
            "X-Goog-Upload-Content-Type": "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png",
            "X-Goog-Upload-Protocol": "raw"}).decode()

    def album_items(self, album_id: str) -> list[dict]:
        """The items now in one of the app's albums (id, filename). Items the
        user deleted or removed from the album are not listed."""
        out, token = [], None
        while True:
            body = {"albumId": album_id, "pageSize": 100, **({"pageToken": token} if token else {})}
            res = json.loads(self._call("POST", "/mediaItems:search", body))
            out += [{"id": m["id"], "filename": m.get("filename", "")} for m in res.get("mediaItems", [])]
            token = res.get("nextPageToken")
            if not token:
                return out

    def add_batch(self, album_id: str, items: list[tuple[str, str]]) -> list[bool]:
        """items: (upload token, file name). Adds them to the album in as few
        calls as possible (50 per call), back to back, so the people sharing
        the album get one notification per run. Returns success per item."""
        ok: list[bool] = []
        for i in range(0, len(items), BATCH):
            chunk = items[i:i + BATCH]
            try:
                res = json.loads(self._call("POST", "/mediaItems:batchCreate", {
                    "albumId": album_id,
                    "newMediaItems": [{"simpleMediaItem": {"uploadToken": t, "fileName": n}} for t, n in chunk]}))
            except PhotosError:
                res = {}  # this chunk failed; earlier chunks still count as done
            results = res.get("newMediaItemResults", [])
            by_token = {r.get("uploadToken"): r for r in results}
            for t, _ in chunk:
                r = by_token.get(t, {})
                code = r.get("status", {}).get("code", 0)
                good = bool(r.get("mediaItem")) and not code
                ok.append(good)
                self.last_ids[t] = r["mediaItem"].get("id", "") if good else ""
        return ok
