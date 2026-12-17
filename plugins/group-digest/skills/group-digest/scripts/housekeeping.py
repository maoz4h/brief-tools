"""Keep the Mac light: clean up every day, as much as possible. Run at the end of every nightly
job, and by hand with no arguments:

  - temporary work folders of group-digest: deleted (all of them, once the job is done)
  - private/outbox, untouched for 12 hours (a review in progress stays), by "Photos" in the config:
    upload-then-delete: the copies Google confirmed are deleted, the rest stay; keep or both (the
    default): everything moves to the photos folder (default ~/Pictures/group-digest), never deleted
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
from digest import PRIVATE, STATE, _P, _sha, load_json, save_json  # noqa: E402
import settings  # noqa: E402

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


def _touched(p: Path) -> float:
    """When anything in p last changed. ctime too: a staged copy keeps the photo's own (old) mtime."""
    st = p.lstat()
    t = max(st.st_mtime, st.st_ctime)
    if p.is_dir() and not p.is_symlink():
        for g in p.rglob("*"):
            try:
                gs = g.lstat()
                t = max(t, gs.st_mtime, gs.st_ctime)
            except OSError:
                pass
    return t


def _free_name(target: Path) -> Path:
    n, out = 1, target
    while out.exists():
        out = target.with_name(f"{target.stem}~{n}{target.suffix}")
        n += 1
    return out


def _drop_empty_dirs(top: Path) -> None:
    for d in sorted((x for x in top.rglob("*") if x.is_dir() and not x.is_symlink()), key=lambda x: -len(x.parts)):
        try:
            d.rmdir()
        except OSError:
            pass
    try:
        top.rmdir()
    except OSError:
        pass


def clean_outbox(outbox: Path | None = None, now: float | None = None, cfg: dict | None = None,
                 uploaded: set | None = None, keep_root: Path | None = None) -> dict:
    """Staged photos untouched for 12 hours (a review in progress stays), by the person's Photos setting:
    upload-then-delete: delete only the copies Google confirmed (in uploaded.json); the rest stay.
    keep / both (and no setting): move everything to the photos folder, never deleted."""
    outbox = outbox or PRIVATE / "outbox"
    now = now or time.time()
    cfg = load_json(PRIVATE / "config.json", {}) if cfg is None else cfg
    mode = settings.photos_mode(cfg)
    done = {"deleted": 0, "moved": 0}
    if not outbox.is_dir():
        return done
    if mode == "upload-then-delete":
        if uploaded is None:
            uploaded = set(load_json(PRIVATE / "uploaded.json", {}))
    else:
        keep_root = keep_root or settings.photos_folder(cfg)
    for top in outbox.iterdir():
        if top.is_symlink() or now - _touched(top) <= OUTBOX_HOURS * 3600:
            continue
        files = [top] if top.is_file() else [f for f in top.rglob("*") if f.is_file() and not f.is_symlink()]
        for f in files:
            if mode == "upload-then-delete":
                if _sha(f) in uploaded:
                    f.unlink()
                    done["deleted"] += 1
                continue
            keep_root.mkdir(parents=True, exist_ok=True, mode=0o700)
            dest = _free_name(keep_root / f.relative_to(outbox))
            dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.move(str(f), str(dest))
            done["moved"] += 1
        if top.is_dir():
            _drop_empty_dirs(top)
    return done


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
    import notices
    with notices.locked():
        items = notices.load()
        old = (datetime.now() - timedelta(days=NOTICES_DAYS)).isoformat()
        kept = [it for it in items if it.get("status") == "new" or it.get("answered", it.get("found", "")) >= old]
        if len(kept) != len(items):
            notices.save(kept)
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
