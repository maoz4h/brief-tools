"""The size rules the heartbeat reads from the cleanup's SIZE line."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "skills/group-digest/scripts"))
import housekeeping  # noqa: E402
import schedule  # noqa: E402
import settings  # noqa: E402
import size_check as sc  # noqa: E402

NOW = datetime(2027, 3, 9, 8, 0)
LONG_AGO = NOW - timedelta(days=30)


def line(hours_ago, private=6.4, profile=180.6, temp=0.0):
    at = (NOW - timedelta(hours=hours_ago)).isoformat(timespec="seconds")
    return f"{at} SIZE: private {private} MB, wa-profile {profile} MB, temp {temp} MB\n"


class Rules(unittest.TestCase):
    def check(self, text, installed=LONG_AGO):
        return sc.check(text, installed, NOW)

    def test_small_and_recent_is_ok(self):
        self.assertEqual(self.check("2027-03-09T03:00:00 WA: waiting 5 minutes\n" + line(4)), ["OK"])

    def test_the_limits_themselves_are_ok(self):
        self.assertEqual(self.check(line(4, private=50.0, profile=300.0)), ["OK"])

    def test_each_folder_over_its_limit(self):
        self.assertEqual(self.check(line(4, private=50.1)), ["PRIVATE: 50.1 MB"])
        self.assertEqual(self.check(line(4, profile=300.1)), ["PROFILE: 300.1 MB"])
        self.assertEqual(self.check(line(4, private=61.2, profile=340.0)), ["PRIVATE: 61.2 MB", "PROFILE: 340.0 MB"])

    def test_only_the_newest_line_counts(self):
        self.assertEqual(self.check(line(20, private=86.4) + line(4)), ["OK"])

    def test_temp_needs_two_runs_in_a_row(self):
        self.assertEqual(self.check(line(4, temp=12.0)), ["OK"])
        self.assertEqual(self.check(line(12) + line(4, temp=12.0)), ["OK"])
        self.assertEqual(self.check(line(12, temp=3.0) + line(4)), ["OK"])
        self.assertEqual(self.check(line(12, temp=3.0) + line(4, temp=12.0)), ["TEMP: 12.0 MB"])

    def test_no_line_for_36_hours(self):
        self.assertEqual(self.check(line(35)), ["OK"])
        self.assertEqual(self.check(line(37, private=86.4)), ["NO_SIZE: last 2027-03-07T19:00:00"])
        self.assertEqual(self.check(""), ["NO_SIZE: last never"])

    def test_jobs_just_installed_or_not_installed(self):
        self.assertEqual(self.check("", NOW - timedelta(hours=2)), ["OK"])
        self.assertEqual(self.check(line(200), NOW - timedelta(hours=2)), ["OK"])
        self.assertEqual(self.check(line(200, private=86.4), None), ["OFF: no night job is installed"])

    def test_a_group_name_or_error_that_mentions_size_is_not_a_size_line(self):
        self.assertEqual(self.check(line(4) + "2027-03-09T07:00:00 ERROR WA: SIZE: private 99.0 MB, wa-profile 1.0 MB, "
                                    "temp 0.0 MB\n2027-99-99T07:00:00 SIZE: private 99.0 MB, wa-profile 1.0 MB, "
                                    "temp 0.0 MB\n"), ["OK"])


class Reads(unittest.TestCase):
    def setUp(self):
        self.log = settings.secure_log()
        self.addCleanup(self.log.unlink, True)
        self.job = schedule.agents_dir() / f"{schedule.PREFIX}whatsapp.plist"
        self.job.parent.mkdir(parents=True, exist_ok=True)
        self.job.write_text("x")
        self.addCleanup(self.job.unlink, True)

    def run_main(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(sc.main(), 0)
        return out.getvalue().strip()

    def test_reads_the_line_housekeeping_really_writes(self):
        self.log.write_text(f"{datetime.now().isoformat(timespec='seconds')} {housekeeping.sizes()}\n", "utf-8")
        self.assertEqual(len(sc.size_lines(self.log.read_text("utf-8"))), 1)
        self.assertEqual(self.run_main(), "OK")

    def test_an_old_install_with_no_log(self):
        old = (datetime.now() - timedelta(days=3)).timestamp()
        os.utime(self.job, (old, old))
        self.log.unlink()
        self.assertEqual(self.run_main(), "NO_SIZE: last never")

    def test_no_job(self):
        self.job.unlink()
        self.assertEqual(self.run_main(), "OFF: no night job is installed")

    def test_the_heartbeat_explains_every_line_and_never_cleans(self):
        text = (PLUGIN / "heartbeat.md").read_text("utf-8")
        self.assertIn("size_check.py", text)
        for code in ("PRIVATE", "PROFILE", "TEMP", "NO_SIZE", "ERROR"):
            self.assertIn(f"`{code}`", text)
        self.assertIn("Never run `housekeeping.py` from here", text)


if __name__ == "__main__":
    unittest.main()
