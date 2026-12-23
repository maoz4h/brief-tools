"""Is group-digest staying small, and does its nightly cleanup still run? For the heartbeat. Standard library only.

  size_check.py       prints OK, OFF, or one line per problem:
    PRIVATE: 61.2 MB          the private folder is over 50 MB
    PROFILE: 340.0 MB         the WhatsApp Chrome profile is over 300 MB
    TEMP: 12.0 MB             temporary folders were left behind after two runs in a row
    NO_SIZE: last 2027-03-07T03:10:00     no SIZE line for 36 hours ("last never": none at all)

It only reads the log's SIZE lines (written by housekeeping.py at the end of every night job) and whether a
night job is installed. A file of its own on purpose: running housekeeping.py cleans up.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule  # noqa: E402
import settings  # noqa: E402

PRIVATE_MB, PROFILE_MB = 50, 300
QUIET = timedelta(hours=36)
LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d) SIZE: private (\d+(?:\.\d+)?) MB, "
                  r"wa-profile (\d+(?:\.\d+)?) MB, temp (\d+(?:\.\d+)?) MB\s*$", re.M)


def size_lines(text: str) -> list[tuple[datetime, float, float, float]]:
    out = []
    for at, *mb in LINE.findall(text):
        try:
            out.append((datetime.fromisoformat(at), *(float(x) for x in mb)))
        except ValueError:
            pass  # not a real time
    return out


def jobs_since() -> datetime | None:
    """When the night jobs were last installed; None when none is."""
    times = []
    for job in schedule.JOBS:
        try:
            times.append((schedule.agents_dir() / f"{schedule.PREFIX}{job}.plist").stat().st_mtime)
        except OSError:
            pass
    return datetime.fromtimestamp(max(times)) if times else None


def check(text: str, installed: datetime | None, now: datetime) -> list[str]:
    if installed is None:
        return ["OFF: no night job is installed"]
    lines = size_lines(text)
    last = lines[-1][0] if lines else None
    if now - max(installed, last or installed) > QUIET:
        return [f"NO_SIZE: last {last.isoformat() if last else 'never'}"]   # older sizes say nothing about today
    if not lines:
        return ["OK"]   # just installed: the first run is still to come
    _, private, profile, temp = lines[-1]
    bad = []
    if private > PRIVATE_MB:
        bad.append(f"PRIVATE: {private:.1f} MB")
    if profile > PROFILE_MB:
        bad.append(f"PROFILE: {profile:.1f} MB")
    if temp > 0 and len(lines) > 1 and lines[-2][3] > 0:
        bad.append(f"TEMP: {temp:.1f} MB")
    return bad or ["OK"]


def main() -> int:
    try:
        log = settings.paths()["log"]
    except settings.SettingsError as e:
        print(f"ERROR: {e}")
        return 2
    try:
        text = log.read_text("utf-8", errors="replace")
    except FileNotFoundError:
        text = ""
    except OSError:
        print("ERROR: the log can't be read")
        return 2
    print("\n".join(check(text, jobs_since(), datetime.now())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
