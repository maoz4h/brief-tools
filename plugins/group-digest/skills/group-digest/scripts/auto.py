"""Unattended photo run for the kindergarten board's albums (LaunchAgent at
the Album run time in config/group-digest.md, and the evening board routine with new album links):

  known albums (+ new links) -> only photos not checked before -> face match
  -> upload the sure, in-focus matches -> delete confirmed copies -> clean up
  -> one "uploaded N photos" item for Morning.

No browser and no model: only Google hosts are fetched. Prints counts only.
Exit code 0 when all went well (also when there was nothing new, and SKIPPED when no board group is set or
Auto upload is no), 1 on error.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from digest import CONFIG, STATE, load_json  # noqa: E402
import notices  # noqa: E402


def log(msg: str) -> None:
    print(f"{datetime.now().isoformat(timespec='seconds')} {msg}", flush=True)


def run(*args: str) -> str:
    r = subprocess.run([sys.executable, "-I", str(HERE / "digest.py"), *args],
                       capture_output=True, text=True, timeout=3 * 3600)
    if r.returncode != 0:
        raise RuntimeError(f"{args[0]} failed: {(r.stderr or r.stdout).strip().splitlines()[-1:]}")
    return r.stdout


def grab(pattern: str, text: str, default=None):
    m = re.search(pattern, text)
    return m.group(1) if m else default


def drop_own(res: dict) -> int:
    """Delete the maybe and background photos listed in this run's photos.json, and nothing else."""
    out = Path(res.get("out") or "/nonexistent").resolve()
    n = 0
    for f in res.get("maybe_files", []) + res.get("background_files", []):
        p = Path(f)
        if p.resolve().is_relative_to(out) and p.is_file() and not p.is_symlink():
            p.unlink()
            n += 1
    for sub in ("maybe", "background"):
        try:
            (out / sub).rmdir()  # only when nothing else is waiting there
        except OSError:
            pass
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description="unattended run on the board's photo albums")
    ap.add_argument("--link", nargs="*", default=[], help="new album links found on the board")
    a = ap.parse_args()
    import settings
    settings.secure_log()
    log(f"CONFIG: {settings.sync_if_changed(CONFIG.parent)}")  # the person may have changed config/group-digest.md
    cfg = load_json(CONFIG, {})
    group = cfg.get("board_group")
    if not group:
        log("SKIPPED: no board group set (Board group in config/group-digest.md); nothing to do")
        return 0
    if cfg.get("auto_upload") != "yes":
        log("SKIPPED: Auto upload is no; this job uploads without review only when it is yes")
        return 0
    if cfg.get("learn_deletions") == "yes":
        try:
            import learn
            r = learn.check()
            log(f"LEARN_DELETIONS: {r['deleted']} of {r['tracked']} tracked uploads deleted, "
                f"{r.get('negatives', 0)} added as negatives")
        except Exception as e:  # noqa: BLE001  (learning must never stop the upload run)
            log(f"WARN: learning from deletions failed: {e}")
    links = list(dict.fromkeys(a.link + list(load_json(STATE / "albums.json", {}))))
    if not links:
        log("NOTHING: no albums known yet")
        return 0
    work = Path(tempfile.mkdtemp(prefix="group-digest-")) / "w"
    try:
        out = run("albums", "--work", str(work), "--group", group, "--link", *links)
        failed = out.count("ALBUM_FAILED")
        photos = int(grab(r"PHOTOS: (\d+)", out, "0"))
        log(f"ALBUMS: {len(links)} checked, {photos} new photos, {failed} albums failed")
        if photos == 0:
            run("finish", "--work", str(work))
            return 1 if failed else 0
        out = run("photos", "--work", str(work))
        log(grab(r"(PHOTOS: [^\n]*)", out, "PHOTOS: ?"))
        sure = int(grab(r"PHOTOS: sure=(\d+)", out, "0"))
        # unattended: the "maybe" and background photos this run wrote are not kept (no one reviews them).
        # Only those files: the same folders may hold photos from an interactive run, still waiting for review.
        res = load_json(work / "photos.json", {})
        drop_own(res)
        uploaded = 0
        if sure:
            out = run("upload", "--work", str(work))
            uploaded = int(grab(r"UPLOADED: (\d+)", out, "0"))
            up_failed = int(grab(r"FAILED: (\d+)", out, "0"))
            album = grab(r"ALBUM: ([^\n]*)", out, "")
            url = grab(r"ALBUM_URL: (\S+)", out, "")
            log(f"UPLOADED: {uploaded}, FAILED: {up_failed}")
            if uploaded:
                notices.add_upload(uploaded, album, url)
            if up_failed:
                # keep the checked-photos mark unchanged so the failed ones are tried again
                run("finish", "--work", str(work), "--no-state")
                log("ERROR: some uploads failed; they will be retried next run")
                return 1
        run("finish", "--work", str(work))
        return 1 if failed else 0
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: {e}")
        return 1
    finally:
        shutil.rmtree(work.parent, ignore_errors=True)
        import housekeeping
        housekeeping.run(log)


if __name__ == "__main__":
    sys.exit(main())
