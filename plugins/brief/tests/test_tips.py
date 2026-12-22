"""tips.py: the guide's limits. One test per promise."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import tips  # noqa: E402


def opt(name, needs=(), since="1.0.0", does=None):
    return {"name": name, "does": does or "Does %s." % name, "fits": "when %s fits" % name, "needs": list(needs),
            "setting": name, "default": "off", "value": "on", "since": since}


class Guide(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.brief = self.dir / "brief"
        (self.brief / "config").mkdir(parents=True)
        (self.brief / "CONTEXT.md").write_text("# Brief\n")
        self.file = self.brief / "tips.md"
        self.installed = {}
        self.plugin("hq", "1.0.0", [opt("Prep", ["calendar"]), opt("Plain"), opt("Running")])
        (self.brief / "config" / "hq.md").write_text("- Hours: 1\n- Running: on\n")

    def plugin(self, name, version, opts):
        d = self.dir / "plugins" / name / ".claude-plugin"
        d.mkdir(parents=True, exist_ok=True)
        (d / "plugin.json").write_text(json.dumps({"name": name, "version": version}))
        (d / "brief.json").write_text(json.dumps({"interface": 2, "summary": "x", "options": opts}))
        self.installed[name] = [{"installPath": str(d.parent)}]

    def run_cli(self, *args, day="2027-03-01"):
        f = self.dir / "installed.json"
        f.write_text(json.dumps({"version": 2, "plugins": self.installed}))
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_DATA"}
        r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "tips.py"), *args, "--brief", str(self.brief),
                            "--plugins", str(f), "--today", day], capture_output=True, text=True, env=env)
        self.assertEqual(r.stderr, "")
        return r.stdout.strip()

    def ids(self, moment="fits", have="", day="2027-03-01", *extra):
        out = self.run_cli("next", "--moment", moment, "--have", have, *extra, day=day)
        return [] if out.startswith("none:") else [line.split(" | ")[0] for line in out.splitlines()]

    def options(self, *a, **k):
        return [i for i in self.ids(*a, **k) if i.startswith("hq/")]

    def record(self, tip, answer, day="2027-03-01", moment="fits"):
        return self.run_cli("record", "--tip", tip, "--moment", moment, "--answer", answer, day=day)

    # the limits
    def test_one_a_day_whatever_the_moment(self):
        self.assertEqual(self.record("hq/Plain", "offered"), "recorded")
        self.assertIn("already offered today", self.run_cli("next", "--moment", "fits"))
        self.assertIn("already offered today", self.run_cli("next", "--moment", "morning", "--weekly"))
        self.assertIn("PROBLEM", self.record("habit/checks", "offered"))
        self.assertTrue(self.ids(day="2027-03-02"))

    def test_only_what_can_work_here(self):
        self.assertEqual(self.options(), ["hq/Plain"])
        self.assertEqual(self.options(have="calendar"), ["hq/Prep", "hq/Plain"])
        self.assertIn("PROBLEM: --have", self.run_cli("next", "--moment", "fits", "--have", "everything"))

    def test_a_need_for_another_tool(self):
        self.plugin("hq", "1.0.0", [opt("Joint", ["plugin:morning"])])
        self.assertEqual(self.options(), [])
        self.plugin("morning", "1.0.0", [])
        self.assertEqual(self.options(), ["hq/Joint"])

    def test_a_need_for_another_option(self):
        self.plugin("hq", "1.0.0", [opt("Notes"), opt("Coaching", ["option:Notes"])])
        self.assertEqual(self.options(), ["hq/Notes"])
        (self.brief / "config" / "hq.md").write_text("- Hours: 1\n- Notes: on\n")
        self.assertEqual(self.options(), ["hq/Coaching"])

    def test_never_what_is_on_or_unknown(self):
        self.assertNotIn("hq/Running", self.ids())
        self.assertIn("PROBLEM", self.record("hq/Running", "offered"))
        (self.brief / "config" / "hq.md").unlink()
        self.assertEqual(self.options(), [])

    def test_a_no_is_final_until_the_option_changes(self):
        self.record("hq/Plain", "offered")
        self.record("hq/Plain", "no")
        self.assertEqual(self.options(day="2028-03-01"), [])
        self.assertIn("PROBLEM", self.record("hq/Plain", "offered", day="2028-03-01"))
        self.plugin("hq", "1.1.0", [opt("Plain", does="Does something better now.")])
        self.assertEqual(self.options(day="2028-03-01"), ["hq/Plain"])

    def test_later_and_no_answer_wait_two_weeks(self):
        self.record("hq/Plain", "offered")
        self.record("hq/Plain", "later")
        self.assertEqual(self.options(day="2027-03-14"), [])
        self.assertEqual(self.options(day="2027-03-15"), ["hq/Plain"])
        self.record("hq/Plain", "offered", day="2027-03-15")
        self.assertEqual(self.options(day="2027-03-29"), ["hq/Plain"], "one silence after a later: once more")

    def test_two_silences_are_a_no(self):
        self.record("hq/Plain", "offered")
        self.record("hq/Plain", "offered", day="2027-03-15")
        self.assertEqual(self.options(day="2028-01-01"), [])

    def test_stop_the_tips(self):
        self.record("hq/Plain", "offered")
        self.run_cli("stop")
        for m in ("fits", "morning"):
            self.assertIn("none: the tips are stopped", self.run_cli("next", "--moment", m, "--weekly", day="2027-04-01"))
        self.assertIn("PROBLEM", self.record("habit/checks", "offered", day="2027-04-01"))
        self.run_cli("start")
        self.assertTrue(self.ids(day="2027-04-01"))
        self.assertIn("hq/Plain", self.file.read_text(), "the history stays")

    def test_a_no_counts_under_every_name_of_the_same_thing(self):
        self.plugin("brief", "1.0.0", [opt("brief-learn")])
        (self.brief / "config" / "brief.md").write_text("- Hours: 1\n")
        self.assertIn("brief/brief-learn", self.ids())
        self.record("brief/brief-learn", "offered")
        self.record("brief/brief-learn", "no")
        self.assertIn("PROBLEM", self.record("feature/brief-learn", "offered", day="2028-03-01", moment="news"))
        self.assertEqual(self.record("feature/options", "offered", day="2028-03-01", moment="news"), "recorded")

    def test_a_feature_already_offered_as_news_is_not_a_tip(self):
        self.plugin("brief", "1.0.0", [opt("brief-learn")])
        (self.brief / "config" / "brief.md").write_text("- Hours: 1\n")
        (self.brief / ".brief-tools.md").write_text("Feature news: yes\nFeatures offered: remember, brief-learn\n")
        self.assertNotIn("brief/brief-learn", self.ids())
        self.assertIn("habit/remember", self.ids(), "a habit is about what is true now")
        self.run_cli("begin")  # after onboarding the line only says what was taught
        self.assertIn("brief/brief-learn", self.ids())

    def test_two_noes_to_the_news_keep_morning_quiet(self):
        (self.brief / ".brief-tools.md").write_text("Feature news: stopped\n")
        self.assertIn("none: they said no", self.run_cli("next", "--moment", "morning", "--weekly"))
        self.assertTrue(self.ids(), "one that fits what just happened is still fine")
        self.run_cli("start")
        self.assertTrue(self.ids("morning", "", "2027-03-01", "--weekly"))

    def test_an_option_of_a_tool_with_its_own_folder_can_be_offered(self):
        self.plugin("scout", "1.0.0", [opt("Extra")])
        own = self.dir / "scout-data.md"
        own.write_text("- Hours: 1\n")
        given = ("--config", "scout=%s" % own)
        self.assertIn("scout/Extra", self.ids("fits", "", "2027-03-01", *given))
        args = ("record", "--tip", "scout/Extra", "--moment", "fits", "--answer", "offered")
        self.assertIn("PROBLEM", self.run_cli(*args))
        self.assertEqual(self.run_cli(*args, *given), "recorded")
        offering = (ROOT / "commands" / "tips.md").read_text("utf-8").split("## Offering it")[1].split("## My answer")[0]
        self.assertIn("the same `--config`", offering)

    def test_nothing_during_onboarding(self):
        (self.brief / ".onboarding.md").write_text("Setup: done\nNext lesson: 4\n")
        self.assertIn("onboarding", self.run_cli("next", "--moment", "fits"))
        (self.brief / ".onboarding.md").write_text("Setup: done\nNext lesson: none\n")
        self.assertTrue(self.ids())

    def test_an_answer_needs_an_offer(self):
        self.assertIn("never offered", self.record("hq/Plain", "yes"))
        self.record("hq/Plain", "offered")
        (self.brief / "config" / "hq.md").write_text("- Plain: on\n")
        self.assertEqual(self.record("hq/Plain", "yes"), "recorded", "also once it is on")

    # Morning
    def test_an_ordinary_morning_is_silent(self):
        self.assertEqual(self.ids("morning", "calendar"), [])

    def test_a_new_option_is_mentioned_once(self):
        self.assertEqual(self.ids("morning"), [])
        self.run_cli("seen")
        self.plugin("hq", "1.1.0", [opt("Plain"), opt("First", since="1.1.0"), opt("Second", since="1.1.0")])
        self.assertEqual(self.ids("morning"), ["hq/First", "hq/Second"])
        self.record("hq/First", "offered", moment="morning")
        self.run_cli("seen")
        self.assertEqual(self.ids("morning", day="2027-03-02"), ["hq/Second"], "the second waits for its own day")
        self.record("hq/Second", "offered", moment="morning", day="2027-03-02")
        self.run_cli("seen", day="2027-03-02")
        self.assertEqual(self.ids("morning", day="2027-03-20"), [])
        self.assertIn("Versions seen: hq 1.1.0", self.file.read_text())

    def test_a_new_option_that_never_fits_hides_nothing(self):
        self.run_cli("seen")
        self.plugin("hq", "1.1.0", [opt("Plain"), opt("First", since="1.1.0")])
        got = self.ids("morning", "", "2027-03-01", "--weekly")
        self.assertEqual(got[0], "hq/First")
        self.assertIn("habit/checks", got)
        self.assertEqual(got.count("hq/First"), 1)

    def test_seen_keeps_what_it_cannot_judge(self):
        self.run_cli("seen")
        self.plugin("hq", "1.1.0", [opt("First", since="1.1.0")])
        config = self.brief / "config" / "hq.md"
        text = config.read_text()
        config.unlink()  # its settings weren't given this time
        self.run_cli("seen")
        config.write_text(text)
        self.assertEqual(self.ids("morning"), ["hq/First"])
        installed, self.installed = self.installed, {}
        self.run_cli("seen")
        self.installed = installed
        self.assertEqual(self.ids("morning"), ["hq/First"], "no plugins list doesn't wipe the versions")

    def test_a_tool_just_installed_has_no_news(self):
        self.run_cli("seen")
        self.plugin("quality", "2.0.0", [opt("Scan", since="2.0.0")])
        (self.brief / "config" / "quality.md").write_text("- X: 1\n")
        self.assertEqual(self.ids("morning"), [])

    def test_the_first_weeks_mix_tools_and_options_then_end(self):
        self.run_cli("begin")
        got = self.ids("morning")
        for name in ("tool/safety-net", "tool/job-scout", "tool/quality"):
            self.assertIn(name, got, "nothing is hidden behind the first few: most of them won't fit")
        self.assertTrue(any(i.startswith("tool/") for i in got))
        self.assertIn("hq/Plain", got)
        self.assertNotIn("tool/hq", got)
        self.assertEqual(self.ids("morning", day="2027-05-01"), [])
        self.run_cli("begin", day="2027-05-01")
        self.assertEqual(self.ids("morning", day="2027-05-01"), [], "begin never restarts the weeks")

    def test_one_weekly_tip_a_week(self):
        got = self.ids("morning", "", "2027-03-01", "--weekly")
        self.assertTrue(got[0].startswith("habit/"))
        self.assertIn("hq/Plain", got)
        self.assertEqual(len([i for i in got if i.startswith("habit/")]), 7, "every habit can come up")
        self.record(got[0], "offered", moment="morning")
        self.assertEqual(self.ids("morning", "", "2027-03-05", "--weekly"), [])
        self.assertTrue(self.ids("morning", "", "2027-03-08", "--weekly"))

    # the file
    def test_the_persons_own_lines_stay(self):
        self.file.write_text("# Tips\n\nmine\n- a note of mine\n")
        self.record("hq/Plain", "offered")
        self.run_cli("stop")
        text = self.file.read_text()
        self.assertIn("mine\n", text)
        self.assertIn("- a note of mine\n", text)
        self.assertEqual(text.count("Tips: off"), 1)

    def test_a_file_that_cannot_be_read_stops_everything(self):
        raw = b"# Tips\n\nTips: off\n- mine \xff\n"
        self.file.write_bytes(raw)
        for args in (("next", "--moment", "fits"), ("begin",), ("seen",), ("start",)):
            self.assertIn("PROBLEM", self.run_cli(*args))
        self.assertEqual(self.file.read_bytes(), raw)

    def test_windows_line_ends_stay(self):
        self.file.write_bytes(b"# Tips\r\n\r\nTips: on\r\n- a note\r\n")
        self.record("hq/Plain", "offered")
        self.run_cli("begin")
        self.run_cli("stop")
        data = self.file.read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.assertIn("stopped", self.run_cli("next", "--moment", "fits"))

    def test_a_symlinked_file_is_not_written(self):
        other = self.dir / "other.md"
        other.write_text("x\n")
        self.file.symlink_to(other)
        self.assertIn("PROBLEM", self.record("hq/Plain", "offered"))
        self.assertEqual(other.read_text(), "x\n")

    def test_a_tip_name_cannot_add_a_line(self):
        self.assertIn("PROBLEM", self.record("hq/Plain\n- 2027-03-01 · x/y", "offered"))
        self.assertIn("PROBLEM", self.record("hq/Nothing like it", "offered"))
        self.assertFalse(self.file.exists())

    def test_tips_are_only_lines_of_the_brief_folder(self):
        (self.brief / "CONTEXT.md").unlink()
        self.assertIn("no Brief", self.run_cli("stop"))


class DataFolder(Guide):
    """0.12.1: tips.md lives in the plugin's data folder, not the Brief: any chat may record a tip, and only a chat
    working in the Brief may change the Brief."""

    def setUp(self):
        super().setUp()
        self.data = self.dir / "data"

    def test_a_tip_is_recorded_in_the_data_folder_not_the_brief(self):
        self.assertEqual(self.run_cli("record", "--tip", "hq/Plain", "--moment", "fits", "--answer", "offered",
                                      "--data", str(self.data)), "recorded")
        self.assertIn("hq/Plain", (self.data / "tips.md").read_text())
        self.assertFalse(self.file.exists())

    def test_a_brief_from_0_12_0_is_read_once_and_left_alone(self):
        self.file.write_text("# Tips\n\nTips: off\n")
        self.assertTrue(self.run_cli("next", "--moment", "fits", "--have", "", "--data", str(self.data))
                        .startswith("none:"))
        self.assertEqual(self.run_cli("start", "--data", str(self.data)).split()[0] != "PROBLEM", True)
        moved = (self.data / "tips.md").read_text()
        self.assertIn("Tips:", moved)
        self.assertEqual(self.file.read_text(), "# Tips\n\nTips: off\n")

    def test_the_data_folder_comes_from_the_install(self):
        old = tips.ROOT
        self.addCleanup(setattr, tips, "ROOT", old)
        os.environ.pop("CLAUDE_PLUGIN_DATA", None)
        tips.ROOT = "/u/.claude/plugins/cache/brief-tools/brief/0.12.1"
        self.assertEqual(tips.data_folder(), "/u/.claude/plugins/data/brief-brief-tools")
        self.assertEqual(tips.data_folder("${CLAUDE_PLUGIN_DATA}"), "/u/.claude/plugins/data/brief-brief-tools")
        self.assertEqual(tips.data_folder("/x/d"), "/x/d")
        tips.ROOT = "/u/Dev/brief-tools/plugins/brief"
        self.assertIsNone(tips.data_folder())

    def test_a_symlinked_tips_file_is_refused(self):
        self.data.mkdir()
        (self.dir / "elsewhere.md").write_text("x")
        (self.data / "tips.md").symlink_to(self.dir / "elsewhere.md")
        out = self.run_cli("record", "--tip", "hq/Plain", "--moment", "fits", "--answer", "offered",
                           "--data", str(self.data))
        self.assertTrue(out.startswith("PROBLEM"))
        self.assertEqual((self.dir / "elsewhere.md").read_text(), "x")


class TheWords(unittest.TestCase):
    def test_habits_are_all_readable(self):
        text = (ROOT / "habits.md").read_text()
        self.assertEqual(len(tips.habits(text)), len(re.findall(r"^- ", text, re.M)))

    def test_the_tools_table_is_readable(self):
        names = [t[0] for t in tips.table((ROOT / "tools-map.md").read_text())]
        self.assertIn("worth-it", names)

    def test_every_tool_in_the_marketplace_can_be_offered(self):
        market = json.loads((ROOT.parent.parent / ".claude-plugin" / "marketplace.json").read_text())
        names = {t[0] for t in tips.table((ROOT / "tools-map.md").read_text())}
        self.assertEqual({p["name"] for p in market["plugins"]} - {"brief"}, names)

    def test_the_prompts_keep_the_promises(self):
        cmd = (ROOT / "commands" / "tips.md").read_text()
        for phrase in ("say nothing at all about tips", "A maybe is a no", "Nothing turns on without this yes",
                       "never send it", "Only my own words count"):
            self.assertIn(phrase, cmd)
        part_a = (ROOT / "rules.md").read_text().split("## Part B")[0]
        self.assertIn("**One tip when it fits.**", part_a)
        self.assertIn("Not in a scheduled run", part_a)


if __name__ == "__main__":
    unittest.main()
