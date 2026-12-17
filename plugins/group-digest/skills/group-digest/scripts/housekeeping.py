"""Keep the Mac light: clean up every day, as much as possible. Run at the end of every nightly
job, and by hand with no arguments:

  - temporary work folders of group-digest: deleted (all of them, once the job is done)
  - private/outbox: anything older than 12 hours deleted (a review in progress stays)
  - the WhatsApp Chrome profile: caches deleted, never the WhatsApp login
    (IndexedDB, Local Storage, Session Storage, Cookies, Service Worker database
    and scripts, Preferences) and only while Chrome is not running on it
  - the log: only the last 30 days kept
  - state files: capped
  - one line: "SIZE: private X MB, wa-profile Y MB, temp Z MB"
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from digest import PRIVATE, STATE, _P, load_json, save_json  # noqa: E402

PROFILE = _P["profile"]   # in the person's data folder, never in the plugin
LOG = _P["log"]
TEMP_PREFIXES = ("group-digest-", "gd-wa-")
# Caches only. Everything else in the profile stays, above all what holds the login.
PROFILE_CACHES = ("GraphiteDawnCache", "GrShaderCache", "ShaderCache", "Crashpad", "Crash Reports",
                  "BrowserMetrics", "BrowserMetrics-spare.pma", "component_crx_cache", "extensions_crx_cache")
DEFAULT_CACHES = ("Cache", "Code Cache", "GPUCache", "DawnGraphiteCache", "DawnWebGPUCache", "Shared Dictionary",
                  "blob_storage", "Service Worker/CacheStorage")
KEEP = ("IndexedDB", "Local Storage", "Session Storage", "Cookies", "Preferences", "Service Worker/Database",
        "Service Worker/ScriptCache")
LOG_DAYS, OUTBOX_HOURS = 30, 12
LABELS_PER_GROUP, NOTICES_DAYS = 300, 60


def size_mb(p: Path) -> float:
    total = 0
    for root, _dirs, files in os.walk(p, onerror=lambda e: None):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass  # a file removed while counting
    if p.is_file():
        total = p.stat().st_size
    return total / 1e6


def _rm(p: Path) -> None:
    if p.is_symlink() or p.is_file():
        p.unlink(missing_ok=True)
    elif p.is_dir():
        shutil.rmtree(p, ignore_errors=True)


def temp_dirs(tmp: Path | None = None) -> list[Path]:
    tmp = tmp or Path(tempfile.gettempdir())
    return [d for d in tmp.iterdir() if d.is_dir() and not d.is_symlink() and d.name.startswith(TEMP_PREFIXES)]


TEMP_HOURS = 3  # a job's own folder is gone when it ends; older ones are leftovers. Never a running job's.


def clean_temp(tmp: Path | None = None, now: float | None = None) -> None:
    now = now or time.time()
    for d in temp_dirs(tmp):
        try:
            if now - d.stat().st_mtime > TEMP_HOURS * 3600:
                _rm(d)
        except OSError:
            pass


def clean_outbox(outbox: Path | None = None, now: float | None = None) -> None:
    outbox = outbox or PRIVATE / "outbox"
    now = now or time.time()
    if not outbox.is_dir():
        return
    for f in outbox.iterdir():
        newest = max([f.stat().st_mtime] + [g.stat().st_mtime for g in f.rglob("*")] if f.is_dir() else [f.stat().st_mtime])
        if now - newest > OUTBOX_HOURS * 3600:
            _rm(f)


def chrome_running(profile: Path) -> bool:
    r = subprocess.run(["/usr/bin/pgrep", "-f", str(profile)], capture_output=True)
    return r.returncode == 0


def clean_profile(profile: Path = PROFILE, check_running: bool = True) -> bool:
    if not profile.is_dir() or (check_running and chrome_running(profile)):
        return False
    for name in PROFILE_CACHES:
        _rm(profile / name)
    for name in DEFAULT_CACHES:
        _rm(profile / "Default" / name)
    return True


def trim_log(log: Path = LOG, days: int = LOG_DAYS) -> None:
    """Keep lines from the first one dated within `days` (undated lines stay with
    the dated line before them)."""
    if not log.exists():
        return
    cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    lines = log.read_text("utf-8", errors="replace").splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line[:4].isdigit() and line[:19] >= cutoff:
            if i:
                log.write_text("".join(lines[i:]), "utf-8")
            return
    if any(l[:4].isdigit() and l[4:5] == "-" for l in lines):  # all dated lines are old
        log.write_text("", "utf-8")


def cap_state() -> None:
    p = STATE / "notice-labels.json"
    labels = load_json(p, [])
    if labels:
        kept, seen = [], {}
        for l in reversed(labels):
            seen[l.get("group")] = seen.get(l.get("group"), 0) + 1
            if seen[l.get("group")] <= LABELS_PER_GROUP:
                kept.append(l)
        if len(kept) != len(labels):
            save_json(p, list(reversed(kept)))
    p = PRIVATE / "notices.json"
    data = load_json(p, None)
    if data:
        old = (datetime.now() - timedelta(days=NOTICES_DAYS)).isoformat()
        items = [it for it in data.get("items", []) if it.get("status") == "new" or it.get("answered", it.get("found", "")) >= old]
        if len(items) != len(data.get("items", [])):
            save_json(p, {"items": items})
    p = STATE / "deletion-labels.json"
    dl = load_json(p, [])
    if len(dl) > 3000:
        save_json(p, dl[-3000:])


def sizes() -> str:
    temp = sum(size_mb(d) for d in temp_dirs())
    return f"SIZE: private {size_mb(PRIVATE):.1f} MB, wa-profile {size_mb(PROFILE):.1f} MB, temp {temp:.1f} MB"


def run(log=print) -> None:
    for step in (clean_temp, clean_outbox, clean_profile, trim_log, cap_state):
        try:
            step()
        except Exception as e:  # noqa: BLE001  (cleanup must never fail a job)
            log(f"WARN: cleanup {step.__name__}: {e}")
    try:
        log(sizes())
    except Exception as e:  # noqa: BLE001
        log(f"WARN: cleanup sizes: {e}")


if __name__ == "__main__":
    run(lambda m: print(f"{datetime.now().isoformat(timespec='seconds')} {m}", flush=True))
