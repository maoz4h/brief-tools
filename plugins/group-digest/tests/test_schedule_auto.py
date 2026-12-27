"""`Weekly plan: add`: reminders go in with nobody asked only when every day of the plan is proven right.
Anything else asks and adds nothing (made-up timetable and child)."""
import _isolate  # noqa: F401
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import digest  # noqa: E402
import schedule_auto as sa  # noqa: E402
import schedule_check as sc  # noqa: E402
import settings  # noqa: E402
import test_schedule_check as base  # noqa: E402

DAYS, GOOD, event = base.DAYS, base.GOOD, base.event
NOW = "2027-03-06T09:00"


def go(titles=None, text=DAYS, events=(), now=NOW, week="2027-03-07", child="דנה"):
    return sa.plan(text=text, week_start=week, child=child, titles=GOOD if titles is None else titles,
                   events=list(events), zone="Asia/Jerusalem", reminder_time="20:00",
                   now=datetime.fromisoformat(now), note="(נוסף אוטומטית)")


class TestPlan(unittest.TestCase):
    def asks(self, r, *words):
        self.assertEqual((r["add"], r["check"]), ([], {}), "a doubt must add nothing")
        for w in words:
            self.assertIn(w, "\n".join(r["ask"]))

    def test_a_right_week(self):
        r = go()
        self.assertEqual(r["ask"], [])
        self.assertEqual([e["summary"] for e in r["add"]], list(GOOD.values()))
        self.assertEqual([e["startTime"] for e in r["add"]],
                         ["2027-03-06T20:00:00", "2027-03-07T20:00:00", "2027-03-08T20:00:00"])
        self.assertEqual(r["add"][0]["endTime"], "2027-03-06T20:15:00")
        self.assertEqual(r["check"], GOOD)
        self.assertIn("תיקיית כישורים", r["add"][0]["description"])
        self.assertNotIn(base.T, r["add"][0]["description"])

    def test_one_wrong_day_stops_the_whole_week(self):
        self.asks(go({**GOOD, "2027-03-08": "דנה מחר (שני): מחברת ירוקה, תיקיית כישורים"}), "WRONG", "MISSING")

    def test_a_day_left_out(self):
        self.asks(go({d: t for d, t in GOOD.items() if d != "2027-03-09"}), "MISSING 2027-03-09")

    def test_a_day_with_nothing_to_bring_may_be_left_out(self):
        text = DAYS + f"\n===== רביעי 10/3 ד׳\n{base.T}\nסדנה\n"
        self.assertEqual(go(text=text)["ask"], [])
        self.asks(go(text=text + "נא להביא פרי\n"), "UNSURE 2027-03-10")

    def test_things_the_other_check_does_not_know(self):
        text = DAYS + f"{base.T}\nמדעים\nנא להביא זכוכית מגדלת.\nחקיינות בטבע\n"
        self.assertEqual(sc.check_day(sc.parse_days(text, "2027-03-07"), "2027-03-09", GOOD["2027-03-09"]), base.CLEAN)
        self.asks(go(text=text), "זכוכית מגדלת")
        self.assertEqual(go({**GOOD, "2027-03-09": GOOD["2027-03-09"] + ", זכוכית מגדלת"}, text=text)["ask"], [])

    def test_a_shared_word_is_not_enough(self):
        text = DAYS + f"{base.T}\nספורט\nציוד: כפפות ספורט, מכנסי ספורט\n"
        self.asks(go({**GOOD, "2027-03-09": GOOD["2027-03-09"] + ", כפפות ספורט"}, text=text), "מכנסי ספורט")
        self.assertEqual(go({**GOOD, "2027-03-09": GOOD["2027-03-09"] + ", כפפות ספורט, מכנסי ספורט"}, text=text)["ask"], [])

    def test_a_notebook_and_something_else(self):
        text = DAYS + f"{base.T}\nאומנות\nלהביא מחברת וצבעים\n"
        self.asks(go(text=text), "וצבעים")

    def test_a_list_with_one_thing_on_each_line(self):
        text = DAYS + f"{base.T}\nטיול\nלהביא:\nפרי\nצבעים\n"
        self.asks(go(text=text), "פרי", "צבעים")

    def test_commas_in_the_lesson_itself_are_not_a_list(self):
        text = DAYS + f"{base.T}\nחשבון\nיש להביא מחברת\nותיקייה\nהמשך תרגול\nמספרים, ותרגול נוסף, כתיבת תרגיל\n"
        self.assertEqual(go(text=text)["ask"], [])

    # each of these passed the first version of this check, on a plan with several booklets of one series
    SERIES = (f"===== ראשון 7/3\n{base.T}\nחשבון - ב' 1\nחוברת שבילון 2 + מחברת\nכחולה + תיקייה\n{base.T}\nשירה\nתיקיית שירים\n"
              f"===== שני 8/3\n{base.T}\nחשבון - ב' 1\nשבילון 2 תיקייה ומחברת\nעמ 5-8\n{base.T}\nכתיבה\nמחברת\nאדומה\n"
              f"===== שלישי 9/3\n{base.T}\nגאומטריה - ב' 1\nחוברת שבילון 1 צורות\n")
    RIGHT = {"2027-03-07": "דנה מחר (ראשון): שבילון 2, מחברת כחולה, תיקייה, תיקיית שירים",
             "2027-03-08": "דנה מחר (שני): שבילון 2, תיקייה, מחברת, מחברת אדומה",
             "2027-03-09": "דנה מחר (שלישי): חוברת שבילון 1"}

    def test_every_single_mistake_in_a_series(self):
        self.assertEqual(go(self.RIGHT, text=self.SERIES)["ask"], [])
        for day, title in self.RIGHT.items():
            head, things = title.partition(": ")[0], sc.items(title)
            for k, thing in enumerate(things):
                rest = things[:k] + things[k + 1:]
                self.asks(go({**self.RIGHT, day: head + ": " + ", ".join(rest)}, text=self.SERIES))
        for day, thing in (("2027-03-07", "חוברת שבילון 1"), ("2027-03-07", "מחברת אדומה"), ("2027-03-08", "תיקיית שירים"),
                           ("2027-03-08", "שבילון 1"), ("2027-03-09", "שבילון 2")):
            self.asks(go({**self.RIGHT, day: self.RIGHT[day] + ", " + thing}, text=self.SERIES))

    def test_dates(self):
        self.asks(go(text=DAYS.replace("שני 8/3", "שני 9/3").replace("שלישי 9/3", "שלישי 10/3")), "DATE")
        self.asks(go(text=DAYS.replace("שני 8/3", "שני 9/3")), "two columns")
        self.asks(go(week="2027-02-28"), "outside the week")
        self.asks(go(now="2027-02-10T09:00"), "days from now")

    def test_titles(self):
        for bad in ("דנה מחר (ראשון): ארנב וחברים 2", "kid2 מחר (שני): ארנב וחברים 2", "דנה מחר: ארנב וחברים 2",
                    "דנה מחר (שני)", GOOD["2027-03-08"] + "\nעוד", GOOD["2027-03-08"] + ", ירוקה" * 80):
            self.asks(go({**GOOD, "2027-03-08": bad}), "TITLE 2027-03-08")
        self.asks(go({**GOOD, "2027-03-14": GOOD["2027-03-07"]}), "not a day of this plan")

    def test_what_is_in_the_calendar(self):
        r = go(events=[event("2027-03-08", GOOD["2027-03-08"])])
        self.assertEqual((r["ask"], r["same"], len(r["add"])), ([], ["2027-03-08"], 2))
        self.assertEqual(r["check"], GOOD)
        self.asks(go(events=[event("2027-03-08", "דנה מחר (שני): פרי")]), "already there")
        self.asks(go(events=[event("2027-03-08", GOOD["2027-03-08"])] * 2), "already there")

    def test_an_evening_that_is_over(self):
        r = go(now="2027-03-06T20:00")
        self.assertEqual((r["ask"], r["passed"], len(r["add"])), ([], ["2027-03-07"], 2))
        self.assertNotIn("2027-03-07", r["check"])

    def test_plan_text_reaches_the_calendar_as_plain_text(self):
        r = go(text=DAYS.replace("כתיבת תרגילים", '<a href="https://bad.example">x</a> )שיעור('))
        self.assertEqual(r["ask"], [])
        self.assertNotIn("<", r["add"][2]["description"])
        self.assertIn("(שיעור)", r["add"][2]["description"])

    def test_english(self):
        text = "===== Monday 8/3\nReading\nred notebook\n===== Tuesday 9/3\nMath\nbring blue notebook\n"
        plan = {"2027-03-08": "Dana tomorrow (Monday): red notebook", "2027-03-09": "Dana tomorrow (Tuesday): blue notebook"}
        self.assertEqual(go(plan, text=text, child="Dana")["ask"], [])

    def test_exact(self):
        ok = [event(d, t) for d, t in GOOD.items()]
        self.assertEqual(sa.exact(GOOD, ok, "דנה", "20:00"), [])
        self.assertEqual(len(sa.exact(GOOD, ok + ok[:1], "דנה", "20:00")), 1)
        self.assertEqual(len(sa.exact(GOOD, ok[1:], "דנה", "20:00")), 1)
        late = [{**ok[0], "start": {"dateTime": "2027-03-06T21:00:00+02:00"}}] + ok[1:]
        self.assertEqual(len(sa.exact(GOOD, late, "דנה", "20:00")), 1)
        other = [{**ok[0], "summary": GOOD["2027-03-07"] + ", פרי"}] + ok[1:]
        self.assertEqual(len(sa.exact(GOOD, other, "דנה", "20:00")), 1)


class TestCommand(base.TestCommands):
    """The command itself, with the config and the state files. (Runs the base class's tests again too.)"""
    CFG = {"weekly_plan": "add", "children": {"class": "דנה"}, "reminder_time": "20:00", "time_zone": "Asia/Jerusalem",
           "calendar_id": "family"}

    def setUp(self):
        super().setUp()
        (self.work / "docs/1.txt").write_text("# PDF\n\n--- page 1 ---\n" + DAYS.partition("\n\n")[2], "utf-8")
        self.before = digest.load_json(digest.CONFIG, None)
        self.cfg()

    def tearDown(self):
        if self.before is None:
            digest.CONFIG.unlink(missing_ok=True)
        else:
            digest.save_json(digest.CONFIG, self.before)

    def cfg(self, **change):
        digest.private_dirs()
        digest.save_json(digest.CONFIG, {**self.CFG, **change})

    def auto(self, events=(), plan=None, group="class", child="דנה"):
        return self.run_cli("schedule-auto", "--work", self.work, "--doc", 1, "--week", "2027-03-07", "--child", child,
                            "--group", group, "--reminders", self.file(plan or GOOD, "plan.json"),
                            "--events", self.file(list(events)), "--now", NOW)

    def test_adds(self):
        code, out = self.auto()
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("ADD: 3\n"))
        data = json.loads(out.rpartition("ADD:")[0])
        self.assertEqual((data["calendarId"], len(data["add"]), data["check"]), ("family", 3, GOOD))
        self.assertFalse((digest.STATE / "schedules.json").exists())   # only schedule-done marks it handled

    def test_off_unless_the_config_says_add(self):
        for value in ("ask", None, "yes"):
            self.cfg(weekly_plan=value)
            code, out = self.auto()
            self.assertEqual(code, 3)
            self.assertNotIn("summary", out)

    def test_whose_class(self):
        self.assertEqual(self.auto(group="another")[0], 3)
        self.cfg(children={"class": "kid1"})
        self.assertIn("ask this time", self.auto()[1])
        events = [event(d, t) for d, t in GOOD.items()]
        self.assertEqual(self.done(events, "--group", "class")[0], 0)   # approved once by the person
        (digest.STATE / "schedules.json").unlink()
        self.assertEqual(self.auto()[0], 0)
        self.assertEqual(self.auto(child="kid2")[0], 3)

    def test_the_same_pdf_twice(self):
        self.done([event(d, t) for d, t in GOOD.items()])
        self.assertIn("ALREADY_DONE", self.auto()[1])

    def test_a_scan_always_asks(self):
        (self.work / "docs/1-days.txt").unlink()
        self.assertEqual(self.auto()[0], 3)
        self.assertEqual(self.done([event(d, t) for d, t in GOOD.items()], "--exact")[0], 3)

    def test_a_column_that_lost_text(self):
        page = self.work / "docs/1.txt"
        whole = page.read_text("utf-8")
        page.write_text(whole + "מחברת כתומה\n", "utf-8")
        self.assertIn("READING", self.auto()[1])
        page.write_text(whole + "\n--- page 2 ---\n\n", "utf-8")   # a scanned second page
        self.assertIn("no text to read", self.auto()[1])
        page.unlink()
        self.assertEqual(self.auto()[0], 3)

    def test_read_back_word_for_word(self):
        events = [event(d, t) for d, t in GOOD.items()]
        self.assertEqual(self.done(events + events[:1], "--exact")[0], 3)
        self.assertFalse((digest.STATE / "schedules.json").exists())
        self.assertEqual(self.done(events, "--exact")[0], 0)

    def test_no_way_to_wave_a_line_through(self):
        self.assertEqual(self.run_cli("schedule-auto", "--work", self.work, "--doc", 1, "--week", "2027-03-07",
                                      "--child", "דנה", "--group", "class", "--reminders", "x", "--events", "x",
                                      "--not-needed", "2027-03-08|x")[0], 2)


class TestSetting(unittest.TestCase):
    CFG = (Path(__file__).parent / "configs/format-1.md").read_text("utf-8")

    def test_values(self):
        for value, bad in (("add", False), ("ask", False), ("yes", True)):
            cfg = settings.parse_config(self.CFG.replace("- Photos: keep\n", f"- Photos: keep\n- Weekly plan: {value}\n"))
            self.assertEqual("weekly plan must be add or ask" in settings.problems(cfg), bad, value)

    def test_taking_the_line_out_turns_it_off(self):
        self.assertEqual(settings.to_local(settings.parse_config(self.CFG), {"weekly_plan": "add"})["weekly_plan"], "ask")


if __name__ == "__main__":
    unittest.main()
