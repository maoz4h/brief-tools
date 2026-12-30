"""A plan that only names an activity doesn't say that nothing is needed. A reminder once said so, and something
was needed. Now it says that the plan gives no details, and names the activity (made-up timetable and child)."""
import _isolate  # noqa: F401
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import calendar_rule  # noqa: E402
import schedule_check as sc  # noqa: E402
import test_schedule_auto as auto  # noqa: E402
import test_schedule_check as base  # noqa: E402

T, WED = base.T, "2027-03-10"
PLUGIN = Path(__file__).resolve().parents[1]


def wednesday(*lessons):
    return base.DAYS + "\n===== רביעי 10/3 ד׳\n" + "".join(f"{T}\n{x}\n" for x in lessons)


WORKSHOP = wednesday("סדנת אפייה - ב' 9", "ספורט - ב' 9")
SAYS_SO = wednesday("סדנת אפייה - ב' 9\nללא ציוד מיוחד")
NO_DETAILS = "דנה מחר (רביעי): אין פרטים בתכנון, סדנת אפייה, ספורט"
NOTHING = "דנה מחר (רביעי): בלי ציוד מיוחד"


def problems(text, title, desc=""):
    return "\n".join(sc.describe(WED, sc.check_day(sc.parse_days(text, "2027-03-07"), WED, title, desc)))


class TestWords(unittest.TestCase):
    def test_claims(self):
        for t in ("בלי ציוד מיוחד", "אין ציוד מיוחד להביא", "אין צורך בציוד", "לא צריך להביא כלום", "אין מה להביא",
                  "ספורט, ללא ציוד", "No special equipment", "nothing to bring", "no need to bring anything",
                  "nothing special needed", "בלי ציוד מיוחד (סדנה)"):
            self.assertTrue(calendar_rule.says_nothing_needed(t), t)
        for t in ("אין צורך להביא מחברת", "לא צריך להביא\nמחברת", "ציוד: כפפות", "לא לשכוח להביא כובע", "סדנת אפייה",
                  "אין להביא ציוד אלקטרוני", "no need to bring a notebook", "אין פרטים בתכנון", "no equipment room today"):
            self.assertFalse(calendar_rule.says_nothing_needed(t), t)

    def test_kinds(self):
        for lessons, kind in ((["סדנת אפייה"], "no_details"), (["סדנה\nלהביא קמח"], "things"),
                              (["סדנה\nללא ציוד מיוחד"], "nothing"), (["סדנה\nללא ציוד", "ספורט"], "no_details"),
                              (["סדנה\nללא ציוד", "עברית\nמחברת ירוקה"], "things"), ([], "no_details"),
                              (["סדנה\nלא לשכוח להביא כובע"], "things"),
                              (["סדנה\nללא ציוד מיוחד, להביא מצב רוח"], "things")):
            self.assertEqual(sc.day_kind(sc.parse_days(wednesday(*lessons), "2027-03-07"), WED), kind, lessons)


    def test_lessons_that_cant_be_told_apart(self):
        day = lambda text: sc.day_kind(sc.parse_days(f"===== רביעי 10/3\n{text}\n", "2027-03-07"), WED)  # noqa: E731
        self.assertEqual(day("ספורט\nללא ציוד"), "nothing")
        self.assertEqual(day("סדנת אפייה\nספורט\nללא ציוד"), "no_details")


class TestTitles(unittest.TestCase):
    def test_the_plan_only_names_the_activity(self):
        self.assertEqual(problems(WORKSHOP, NO_DETAILS), "")
        self.assertIn("gives no details", problems(WORKSHOP, NOTHING))
        self.assertIn("gives no details", problems(WORKSHOP, NO_DETAILS, "רביעי: סדנת אפייה\nבלי ציוד מיוחד"))

    def test_the_plan_itself_says_nothing_is_needed(self):
        self.assertEqual(problems(SAYS_SO, NOTHING), "")
        self.assertIn("WRONG", problems(SAYS_SO, NO_DETAILS))

    def test_one_lesson_that_needs_nothing_says_nothing_about_the_day(self):
        text = wednesday("ספורט\nללא ציוד", "סדנת אפייה")
        self.assertIn("gives no details", problems(text, "דנה מחר (רביעי): ללא ציוד"))
        self.assertEqual(problems(text, "דנה מחר (רביעי): אין פרטים בתכנון, סדנת אפייה",
                                  "רביעי: ספורט ללא ציוד, סדנת אפייה &amp; עוד<br>מהתכנון"), "")

    def test_a_day_with_things_can_claim_neither(self):
        for title in (NO_DETAILS, NOTHING):
            self.assertIn("names things to bring", problems(wednesday("סדנת אפייה\nלהביא קמח", "ספורט"), title))

    def test_without_asking(self):
        self.assertEqual(auto.go({**base.GOOD, WED: NO_DETAILS}, text=WORKSHOP)["ask"], [])
        r = auto.go({**base.GOOD, WED: NOTHING}, text=WORKSHOP)
        self.assertEqual(r["add"], [])
        self.assertIn("gives no details", "\n".join(r["ask"]))

    def test_a_newer_message_that_names_a_thing_replaces_it(self):
        for old in ("אין פרטים בתכנון", "בלי ציוד מיוחד"):
            self.assertEqual(calendar_rule.merge([old, "סדנת אפייה"], ["קמח"]), ["סדנת אפייה", "קמח"])
        self.assertEqual(calendar_rule.merge(["כובע"], ["אין פרטים בתכנון"]), ["כובע", "אין פרטים בתכנון"])


class TestCommands(unittest.TestCase):
    run_cli, file, done, tomorrow = (getattr(base.TestCommands, n) for n in ("run_cli", "file", "done", "tomorrow"))

    def setUp(self):
        base.TestCommands.setUp(self)
        (self.work / "docs/1-days.txt").write_text(WORKSHOP, "utf-8")

    def test_before_adding_names_the_day_left_out(self):
        code, out = self.run_cli("schedule-check", "--work", self.work, "--doc", 1, "--week", "2027-03-07",
                                 "--reminders", self.file(base.GOOD))
        self.assertEqual(code, 0)
        self.assertIn(f"NO_DETAILS {WED}", out)
        self.assertIn("סדנת אפייה, ספורט", out)
        self.assertNotIn("NO_DETAILS 2027-03-08", out)

    def test_the_evening_check_doesnt_call_it_no_plan(self):
        self.assertEqual(self.done([base.event(d, t) for d, t in base.GOOD.items()])[0], 0)
        code, out = self.tomorrow(WED, [])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith(f"NO_DETAILS {WED}"), out)
        self.assertNotIn("NO_PLAN", out)
        self.assertIn("סדנת אפייה", out)


class TestInstructions(unittest.TestCase):
    def test_the_words_to_use_are_written_where_a_reminder_is_made(self):
        for f in ("skills/group-digest/SKILL.md", "sections/morning.md"):
            text = (PLUGIN / f).read_text("utf-8")
            for words in ("אין פרטים בתכנון", "NO_DETAILS"):
                self.assertTrue(words in text, f"{words} is not in {f}")


if __name__ == "__main__":
    unittest.main()
