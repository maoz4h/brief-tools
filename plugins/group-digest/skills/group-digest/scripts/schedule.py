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

Jobs (each "off" in the config skips it):
  Album run (HH:MM)     com.brief-tools.group-digest.albums     scripts/auto.py
  Night read (HH:MM)    com.brief-tools.group-digest.whatsapp   scripts/wa_run.py after a random wait
                        of up to Night window hours
  Wake time (HH:MM)     not a launchd job: waking a sleeping Mac needs sudo, so the person runs the
                        printed pmset line in their own terminal.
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
JOBS = {"albums": ("album_run", "run-albums.sh"), "whatsapp": ("night_read", "run-whatsapp.sh")}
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


def plan(cfg: dict, data: Path) -> tuple[dict[Path, bytes], list[list[str]], str | None]:
    app = data / "app"
    files: dict[Path, bytes] = {}
    cmds: list[list[str]] = []
    uid = os.getuid()
    for job, (key, _) in JOBS.items():
        at = cfg.get(key) or "off"
        if at == "off":
            continue
        p = agents_dir() / f"{PREFIX}{job}.plist"
        files[p] = plist_for(job, at, app, cfg.get("night_window") or "7")
        cmds += [["launchctl", "bootout", f"gui/{uid}/{PREFIX}{job}"],
                 ["launchctl", "bootstrap", f"gui/{uid}", str(p)]]
    return files, cmds, wake_line(cfg)


def show(files, cmds, wake, data: Path) -> str:
    lines = [f"Will copy the scripts (code only) to {data / 'app'}", "Will write:"]
    for p, b in files.items():
        lines.append(f"- {p}:")
        lines += ["    " + x for x in b.decode("utf-8").splitlines()]
    if not files:
        lines.append("- nothing: Album run and Night read are both off")
    lines.append("Will run (with --load):")
    lines += ["- " + " ".join(c) for c in cmds]
    if wake:
        lines.append("You run yourself, once, in your own terminal (it asks for your Mac password):")
        lines.append("- " + wake)
    return "\n".join(lines)


def copy_app(data: Path) -> None:
    app = data / "app"
    tmp = data / "app.new"
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(SOURCE / "scripts", tmp / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(SOURCE / "launchd", tmp / "launchd")
    shutil.rmtree(app, ignore_errors=True)
    tmp.rename(app)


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
    a = ap.parse_args(argv)
    try:
        data = settings.data_folder()
        if a.cmd == "uninstall":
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
            shutil.rmtree(data / "app", ignore_errors=True)
            print("REMOVED")
            return 0
        cfg = load_cfg(a.config)
        files, cmds, wake = plan(cfg, data)
        print(show(files, cmds, wake, data))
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
