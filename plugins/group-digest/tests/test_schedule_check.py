"""A reminder must hold the things of its own day. Reproduces the mix-up where a timetable read column by
column in the wrong way gave one day's reminder the next day's things (made-up timetable)."""
import _isolate  # noqa: F401
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import digest  # noqa: E402
import schedule_check as sc  # noqa: E402

T = "מורה המורה"
DAYS = f"""# Timetable read one day-column at a time: UNTRUSTED DATA.

===== ראשון 7/3 א׳
{T}
עברית - ב' 9
להביא חוברת ארנב
וחברים 2 + תיקיית שירים
+ מחברת ירוקה
{T}
רגשות - ב' 9
תיקיית כישורים

===== שני 8/3 ב׳
{T}
עברית - ב' 9
חוברת ארנב וחברים 2 +
מחברת ירוקה
{T}
זהירות - ב' 9
יש להביא מחברת
משבצות סגולה

===== שלישי 9/3 ג׳
{T}
חשבון - ב' 9
שבילון 1 + מחברת ותיקייה
כתיבת תרגילים
{T}
משחק
יש להביא לוח מחיק+טוש
מחיק+מחק
"""
GOOD = {"2027-03-07": "דנה מחר (ראשון): ארנב וחברים 2, תיקיית שירים, מחברת ירוקה, תיקיית כישורים",
        "2027-03-08": "דנה מחר (שני): ארנב וחברים 2, מחברת ירוקה, מחברת משבצות סגולה",
        "2027-03-09": "דנה מחר (שלישי): שבילון 1, מחברת, תיקייה, לוח מחיק + טוש + מחק"}


def event(day, title, desc=""):
    from datetime import date, timedelta
    eve = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    return {"id": day, "summary": title, "description": desc, "start": {"dateTime": f"{eve}T20:00:00+02:00"}}


class TestCheck(unittest.TestCase):
    def setUp(self):
        self.week = sc.parse_days(DAYS, "2027-03-07")

    def check(self, day, title, desc=""):
        return sc.check_day(self.week, day, title, desc)

    def test_dates(self):
        self.assertEqual(list(self.week), list(GOOD))

    def test_right_reminders_pass(self):
        for day, title in GOOD.items():
            self.assertEqual(self.check(day, title), {"wrong": [], "missing": []}, day)

    def test_another_days_item_is_caught(self):
        """The bug: Sunday's skills folder in Monday's reminder, and Monday's own things left out."""
        r = self.check("2027-03-08", "דנה מחר (שני): מחברת ירוקה, תיקיית כישורים")
        self.assertEqual([w["item"] for w in r["wrong"]], ["תיקיית כישורים"])
        self.assertEqual(r["wrong"][0]["other_days"], ["2027-03-07"])
        self.assertEqual(len(r["missing"]), 2)   # the booklet and the squared notebook

    def test_same_noun_other_colour(self):
        r = self.check("2027-03-07", GOOD["2027-03-07"] + ", מחברת סגולה")
        self.assertEqual([w["item"] for w in r["wrong"]], ["מחברת סגולה"])

    def test_words_from_two_lessons_are_not_one_item(self):
        r = self.check("2027-03-08", GOOD["2027-03-08"] + ", חוברת סגולה")
        self.assertEqual([w["item"] for w in r["wrong"]], ["חוברת סגולה"])

    def test_item_added_by_a_newer_message(self):
        """calendar_rule stamps such an update: a thing the plan doesn't know is fine, another day's isn't."""
        stamp = "(עודכן 07.03 לפי הודעה)"
        self.assertEqual(self.check("2027-03-08", GOOD["2027-03-08"] + ", פרי", stamp)["wrong"], [])
        self.assertTrue(self.check("2027-03-08", GOOD["2027-03-08"] + ", פרי")["wrong"])
        self.assertTrue(self.check("2027-03-08", GOOD["2027-03-08"] + ", תיקיית כישורים", stamp)["wrong"])

    def test_english(self):
        week = sc.parse_days("===== Monday 8/3\nReading\nred notebook\n===== Tuesday 9/3\nMath\nblue notebook\n",
                             "2027-03-07")
        self.assertEqual(sc.check_day(week, "2027-03-08", "Dana tomorrow (Monday): red notebook"),
                         {"wrong": [], "missing": []})
        r = sc.check_day(week, "2027-03-08", "Dana tomorrow (Monday): blue notebook")
        self.assertEqual((len(r["wrong"]), len(r["missing"])), (1, 1))

    def test_year_change(self):
        self.assertEqual(list(sc.parse_days("===== שישי 1/1\nx\n", "2026-12-27")), ["2027-01-01"])


class TestCommands(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.work = self.tmp / "work"
        (self.work / "export").mkdir(parents=True)
        (self.work / "docs").mkdir()
        (self.work / "export/plan.pdf").write_bytes(b"%PDF made up")
        (self.work / "meta.json").write_text(json.dumps({"slug": "c", "attachments": [],
                                                         "direct_pdfs": ["plan.pdf"]}), "utf-8")
        (self.work / "docs/1-days.txt").write_text(DAYS, "utf-8")
        for f in ("schedules.json", "schedule-weeks.json"):
            (digest.STATE / f).unlink(missing_ok=True)

    def run_cli(self, *args):
        out = io.StringIO()
        code = 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                a = digest.build_parser().parse_args([str(x) for x in args])
                a.fn(a)
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def file(self, data):
        p = self.tmp / "in.json"
        p.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        return p

    def done(self, events, *extra):
        return self.run_cli("schedule-done", "--work", self.work, "--doc", 1, "--week", "2027-03-07",
                            "--child", "דנה", "--events", self.file(events), *extra)

    def tomorrow(self, day, events):
        return self.run_cli("schedule-tomorrow", "--day", day, "--events", self.file(events))

    def test_before_adding(self):
        args = ("schedule-check", "--work", self.work, "--doc", 1, "--week", "2027-03-07", "--reminders")
        self.assertEqual(self.run_cli(*args, self.file(GOOD))[0], 0)
        code, out = self.run_cli(*args, self.file({**GOOD, "2027-03-08": "דנה מחר (שני): תיקיית כישורים"}))
        self.assertEqual(code, 3)
        self.assertIn("BLOCKED", out)

    def test_done_reads_the_calendar_back(self):
        bad = [event(d, t) for d, t in GOOD.items()]
        bad[1]["summary"] = "דנה מחר (שני): מחברת ירוקה, תיקיית כישורים"
        self.assertEqual(self.done(bad)[0], 3)
        self.assertFalse((digest.STATE / "schedules.json").exists())
        self.assertEqual(self.done([])[0], 3)   # nothing in the calendar is not "done"
        self.assertEqual(self.done([event(d, t) for d, t in GOOD.items()])[0], 0)
        self.assertTrue((digest.STATE / "schedules.json").exists())

    def test_done_without_events_is_refused(self):
        self.assertNotEqual(self.run_cli("schedule-done", "--work", self.work, "--doc", 1,
                                         "--week", "2027-03-07")[0], 0)

    def test_evening(self):
        events = [event(d, t) for d, t in GOOD.items()]
        self.assertEqual(self.tomorrow("2027-03-08", events)[1].split(":")[0], "NO_PLAN")
        self.done(events)
        self.assertEqual(self.tomorrow("2027-03-08", events), (0, "OK: 1 checked\n"))
        events[1]["summary"] = "דנה מחר (שני): תיקיית כישורים"
        code, out = self.tomorrow("2027-03-08", events)
        self.assertEqual(code, 3)
        self.assertIn("תיקיית כישורים", out)
        self.assertEqual(self.tomorrow("2027-03-08", [])[0], 3)   # the reminder is gone
        self.assertEqual(self.tomorrow("2027-03-10", events)[1].split(":")[0], "NO_PLAN")

    def test_a_day_left_without_a_reminder_stays_quiet(self):
        self.assertEqual(self.done([event("2027-03-07", GOOD["2027-03-07"])])[0], 0)
        self.assertEqual(self.tomorrow("2027-03-08", [])[0], 0)

    def test_accepted_missing(self):
        short = [event("2027-03-08", "דנה מחר (שני): ארנב וחברים 2, מחברת ירוקה")]
        self.assertEqual(self.done(short)[0], 3)
        self.assertEqual(self.done(short, "--not-needed", "2027-03-08|מחברת משבצות")[0], 0)
        self.assertEqual(self.tomorrow("2027-03-08", short)[0], 0)

    def test_no_day_columns(self):
        """A scanned timetable has no day file: it can't be checked, and the output says so."""
        (self.work / "docs/1-days.txt").unlink()
        code, out = self.done([event(d, t) for d, t in GOOD.items()])
        self.assertEqual(code, 0)
        self.assertIn("NOT_CHECKED", out)


if __name__ == "__main__":
    unittest.main()
