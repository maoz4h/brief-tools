"""The two night jobs, as launchd agents, from config/group-digest.md. Standard library only.

  schedule.py plan --config <config/group-digest.md>
        prints every file install would write (the launchd files word for word), the commands it would
        run, and the wake command the person runs themselves. Writes nothing.
  schedule.py install --config <file> [--yes] [--load]
        without --yes, the same as plan. With --yes (only after the person's typed yes): copies the
        scripts to <data folder>/app (code only, so a plugin update can't break a night run) and writes
        the launchd files; --load also (re)loads them with launchctl.
  schedule.py uninstall [--yes] [--unload]
        without --yes, lists what it would remove. Keeps the data folder, the log and the faces.
        Both install and uninstall replace or remove <data>/app only when it holds the .group-digest-app
        marker that install writes, so a folder of the person's own named app/ is never deleted.
  schedule.py copy-check
        do the night jobs run the scripts of the installed plugin? An update doesn't reach <data>/app by itself.
        OK, OLD (install again), or OFF (no copy: no night job was installed). Changes nothing.

Jobs (each "off" in the config skips it):
  Album run (HH:MM)     com.brief-tools.group-digest.albums     scripts/auto.py
                        (only with a Board group and Auto upload: yes; otherwise there is nothing to run)
  Night read (HH:MM)    com.brief-tools.group-digest.whatsapp   scripts/wa_run.py after a random wait
                        of up to Night window hours
  Evening read (HH:MM)  com.brief-tools.group-digest.evening    scripts/wa_run.py --evening, at that time
                        with no random wait and no browser window; only the groups marked "evening: yes".
                        Off unless the config sets it.
  Wake time (HH:MM)     not a launchd job: waking a sleeping Mac needs sudo, so the person runs the
                        printed pmset line in their own terminal.
  Board check (HH:MM)   not a launchd job either: it needs a browser, so setup makes a scheduled task in
                        the Claude desktop app (commands/board.md, board.py).
"""
from __future__ import annotations

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings  # noqa: E402

PREFIX = "com.brief-tools.group-digest."
JOBS = {"albums": ("album_run", "run-albums.sh"), "whatsapp": ("night_read", "run-whatsapp.sh"),
        "evening": ("evening_read", "run-evening.sh")}
SOURCE = Path(__file__).resolve().parent.parent  # the skill folder: scripts/ and launchd/ (code only)


def agents_dir() -> Path:
    return settings.home() / "Library" / "LaunchAgents"


def plist_for(job: str, at: str, app: Path, window: str = "7") -> bytes:
    h, m = (int(x) for x in at.split(":"))
    args = ["/bin/zsh", str(app / "launchd" / JOBS[job][1])]
    if job == "whatsapp":
        args.append(window)
    return plistlib.dumps({
        "Label": PREFIX + job,
        "ProgramArguments": args,
        "StartCalendarInterval": {"Hour": h, "Minute": m},
        "ProcessType": "Background",
    })


def wake_line(cfg: dict) -> str | None:
    wake = cfg.get("wake_time") or "off"
    if wake == "off":
        return None
    return f"sudo pmset repeat wakeorpoweron MTWRFSU {wake}:00"


def album_run_ready(cfg: dict) -> bool:
    """The album run uploads without review, so it runs only with a board group and Auto upload: yes."""
    return bool(cfg.get("board_group")) and cfg.get("auto_upload") == "yes"


def evening_ready(cfg: dict) -> bool:
    """The evening read runs only when some WhatsApp group is marked for it."""
    return any(g.get("evening") == "yes" and g.get("whatsapp") for g in cfg.get("groups", []))


def plan(cfg: dict, data: Path) -> tuple[dict[Path, bytes], list[list[str]], str | None]:
    app = data / "app"
    files: dict[Path, bytes] = {}
    cmds: list[list[str]] = []
    uid = os.getuid()
    for job, (key, _) in JOBS.items():
        at = cfg.get(key) or "off"
        if at == "off" or (job == "albums" and not album_run_ready(cfg)) or (job == "evening" and not evening_ready(cfg)):
            continue
        p = agents_dir() / f"{PREFIX}{job}.plist"
        files[p] = plist_for(job, at, app, cfg.get("night_window") or "7")
        cmds += [["launchctl", "bootout", f"gui/{uid}/{PREFIX}{job}"],
                 ["launchctl", "bootstrap", f"gui/{uid}", str(p)]]
    return files, cmds, wake_line(cfg)


def show(files, cmds, wake, data: Path, cfg: dict | None = None) -> str:
    lines = [f"Will copy the scripts (code only) to {data / 'app'}", "Will write:"]
    for p, b in files.items():
        lines.append(f"- {p}:")
        lines += ["    " + x for x in b.decode("utf-8").splitlines()]
    if not files:
        lines.append("- nothing: no night job is on")
    if cfg is not None and (cfg.get("album_run") or "off") != "off" and not album_run_ready(cfg):
        lines.append("Album run skipped: it needs 'Board group' and 'Auto upload: yes' in the config")
    lines.append("Will run (with --load):")
    lines += ["- " + " ".join(c) for c in cmds]
    if wake:
        lines.append("You run yourself, once, in your own terminal (it asks for your Mac password):")
        lines.append("- " + wake)
    return "\n".join(lines)


APP_MARKER = ".group-digest-app"   # in <data>/app: proof that this folder is our copy, safe to replace


def ours(folder: Path) -> bool:
    return folder.is_dir() and not folder.is_symlink() and (folder / APP_MARKER).is_file()


def remove_app(folder: Path) -> None:
    """Delete our copy of the scripts; refuse any app/ folder this script didn't write."""
    if not folder.exists() and not folder.is_symlink():
        return
    if not ours(folder):
        raise settings.SettingsError(f"{folder} is not group-digest's copy of the scripts (no {APP_MARKER}); "
                                     "left alone. Move it away or pick another data folder.")
    shutil.rmtree(folder)


def copy_app(data: Path) -> None:
    app = data / "app"
    tmp = data / "app.new"
    if (app.exists() or app.is_symlink()) and not ours(app):
        remove_app(app)  # raises: never replace a folder we didn't write
    remove_app(tmp)      # a leftover from a broken install (ours), or raises
    tmp.mkdir()
    (tmp / APP_MARKER).write_text("written by group-digest schedule.py install; this folder is replaced on "
                                  "every install\n", "utf-8")   # first, so a broken copy is still ours
    shutil.copytree(SOURCE / "scripts", tmp / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(SOURCE / "launchd", tmp / "launchd")
    remove_app(app)
    tmp.rename(app)


def _code(folder: Path) -> dict[str, bytes]:
    """Every file of the copied folders, by its path. What Python or Finder leave there doesn't count."""
    return {str(p.relative_to(folder)): p.read_bytes() for part in ("scripts", "launchd")
            for p in sorted((folder / part).rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"}


def copy_check(data: Path) -> str:
    app = data / "app"
    if not ours(app):
        return "OFF"
    return "OK" if _code(app) == _code(SOURCE) else "OLD"


def load_cfg(path: str) -> dict:
    cfg = settings.parse_config(Path(path).expanduser().read_text("utf-8"))
    bad = settings.problems(cfg)
    if bad:
        raise settings.SettingsError("; ".join(bad))
    return cfg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="schedule.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "install"):
        p = sub.add_parser(name)
        p.add_argument("--config", required=True)
        p.add_argument("--yes", action="store_true")
        p.add_argument("--load", action="store_true")
    p = sub.add_parser("uninstall")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--unload", action="store_true")
    sub.add_parser("copy-check")
    a = ap.parse_args(argv)
    try:
        data = settings.data_folder()
        if a.cmd == "copy-check":
            print(copy_check(data))
            return 0
        if a.cmd == "uninstall":
            if (data / "app").exists() and not ours(data / "app"):
                raise settings.SettingsError(f"{data / 'app'} is not group-digest's copy of the scripts; "
                                             "nothing removed")
            targets = [agents_dir() / f"{PREFIX}{j}.plist" for j in JOBS] + [data / "app"]
            print("Will remove:\n" + "\n".join(f"- {t}" for t in targets if t.exists()))
            if not a.yes:
                print("Nothing removed (add --yes after the person's yes).")
                return 0
            for j in JOBS:
                p = agents_dir() / f"{PREFIX}{j}.plist"
                if a.unload:
                    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{PREFIX}{j}"], capture_output=True)
                p.unlink(missing_ok=True)
            remove_app(data / "app")
            print("REMOVED")
            return 0
        cfg = load_cfg(a.config)
        files, cmds, wake = plan(cfg, data)
        print(show(files, cmds, wake, data, cfg))
        if a.cmd == "plan" or not a.yes:
            print("Nothing written (install needs --yes, after the person's yes).")
            return 0
        copy_app(data)
        agents_dir().mkdir(parents=True, exist_ok=True)
        for p, b in files.items():
            p.write_bytes(b)
        for j in JOBS:  # a job switched off is removed
            p = agents_dir() / f"{PREFIX}{j}.plist"
            if p not in files and p.exists():
                if a.load:
                    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{PREFIX}{j}"], capture_output=True)
                p.unlink()
        if a.load:
            for c in cmds:
                r = subprocess.run(c, capture_output=True)
                if c[1] == "bootstrap" and r.returncode != 0:
                    print(f"PROBLEM: launchctl bootstrap failed (exit {r.returncode})")
                    return 1
        print("INSTALLED")
        return 0
    except settings.SettingsError as e:
        print(f"PROBLEM: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
