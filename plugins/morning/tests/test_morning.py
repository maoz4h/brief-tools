"""Offline tests for morning.py: python3 -m unittest discover tests
Every config here is the made-up persona Dana."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "morning"))
import morning as m

CONFIGS = os.path.join(HERE, "configs")
D = dt.date


def read(name):
    return open(os.path.join(CONFIGS, name), encoding="utf-8").read()


def plugin(root, name, section="morning.md", write_section=True):
    os.makedirs(os.path.join(root, ".claude-plugin"), exist_ok=True)
    json.dump({"name": name, "interface": 2, "morning": section},
              open(os.path.join(root, ".claude-plugin", "brief.json"), "w"))
    if write_section and section and section != "none":
        open(os.path.join(root, section), "w").write("# %s in Morning\n" % name)
    return root


class Since(unittest.TestCase):
    def test_first_run_covers_yesterday(self):
        self.assertEqual(m.since("", D(2026, 12, 16)), (False, D(2026, 12, 15), 1))

    def test_ran_today_skips(self):
        self.assertTrue(m.since("2026-12-16\n", D(2026, 12, 16))[0])

    # "if the mac slept for a few days, the next morning should pick all the relevant items from the last run"
    def test_after_days_asleep_covers_every_day_since_the_last_run(self):
        self.assertEqual(m.since("2026-12-12", D(2026, 12, 16)), (False, D(2026, 12, 12), 4))

    def test_broken_state_file_falls_back_to_yesterday(self):
        self.assertEqual(m.since("not a date", D(2026, 12, 16)), (False, D(2026, 12, 15), 1))

    def test_a_future_date_from_a_wrong_clock_does_not_block_morning(self):
        self.assertEqual(m.since("2026-12-20", D(2026, 12, 16)), (False, D(2026, 12, 15), 1))

    def test_asked_again_the_same_day_runs_with_force(self):
        self.assertEqual(m.since("2026-12-16", D(2026, 12, 16), force=True), (False, D(2026, 12, 16), 0))

    def test_a_bad_today_is_a_clear_error(self):
        self.assertEqual(m.main(["x", "since", "--state", "/nonexistent", "--today", "16/12"]), 2)

    def test_done_then_since_skips(self):
        with tempfile.TemporaryDirectory() as t:
            state = os.path.join(t, "sub", "morning-date")
            m.main(["x", "done", "--state", state, "--today", "2026-12-16"])
            self.assertTrue(m.since(open(state).read(), D(2026, 12, 16))[0])


class Config(unittest.TestCase):
    def test_saved_current_format_is_valid(self):
        self.assertIn("format-%d.md" % m.CURRENT_FORMAT, os.listdir(CONFIGS))
        self.assertEqual(m.check(read("format-%d.md" % m.CURRENT_FORMAT)), [])

    def test_missing_fields_are_named(self):
        problems = m.check("Format: 1\nUpdated: 2026-12-16\n")
        for key in m.REQUIRED:
            self.assertTrue(any(key in p for p in problems), key)

    def test_bad_runs_and_day(self):
        text = read("format-1.md").replace("- Runs: mac", "- Runs: phone").replace("sunday", "someday")
        problems = m.check(text)
        self.assertTrue(any("Runs" in p for p in problems))
        self.assertTrue(any("Weekly day" in p for p in problems))

    def test_an_unreadable_when_is_named_not_silently_skipped(self):
        text = read("format-1.md").replace("- When: saturday", "- When: weekends")
        self.assertTrue(any("Garden" in p and "When" in p for p in m.check(text)))

    def test_when_takes_several_days(self):
        self.assertEqual(m._when("Sunday and Wednesday"), ("sunday", "wednesday"))
        self.assertEqual(m._when("mon, thu"), ("monday", "thursday"))
        self.assertEqual(m._when("daily"), ("daily",))

    def test_a_secret_in_the_config_is_refused(self):
        text = read("format-1.md") + "\n- token: abcdefghijklmnop\n"
        self.assertTrue(any("secret" in p for p in m.check(text)))


class Sections(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.installed = {"plugins": {
            "worth-it@brief-tools": [{"installPath": plugin(os.path.join(t, "worth-it"), "worth-it")}],
            "newsletter@brief-tools": [{"installPath": plugin(os.path.join(t, "newsletter"), "newsletter")}],
            "events-scout@brief-tools": [{"installPath": plugin(os.path.join(t, "events"), "events-scout")}],
            "humanizer@brief-tools": [{"installPath": plugin(os.path.join(t, "humanizer"), "humanizer", "none")}],
            "other@elsewhere": [{"installPath": os.path.join(t, "no-manifest")}],
        }}

    def tearDown(self):
        self.tmp.cleanup()

    def names(self, today, config=None):
        return [(k, n) for k, n, _ in m.sections(config or read("format-1.md"), json.dumps(self.installed), today)]

    def test_config_order_first_then_new_plugins_then_remaining_locals(self):
        # 2026-12-16 is a Wednesday: the Saturday-only local section is left out.
        self.assertEqual(self.names(D(2026, 12, 16)), [
            ("plugin", "worth-it"), ("local", "Kestrel launches"), ("plugin", "newsletter"),
            ("plugin", "events-scout"),
        ])

    def test_a_weekly_local_section_shows_on_its_day(self):
        self.assertIn(("local", "Garden"), self.names(D(2026, 12, 19)))

    def test_plugins_without_a_section_are_left_out(self):
        self.assertNotIn(("plugin", "humanizer"), self.names(D(2026, 12, 16)))
        self.assertNotIn(("plugin", "other"), self.names(D(2026, 12, 16)))

    def test_a_plugin_added_later_shows_up_with_no_config_edit(self):
        t = self.tmp.name
        self.installed["plugins"]["binge-scout@brief-tools"] = [
            {"installPath": plugin(os.path.join(t, "binge"), "binge-scout")}]
        names = self.names(D(2026, 12, 16))
        # After everything the config orders; unnamed plugins sort by name among themselves.
        self.assertGreater(names.index(("plugin", "binge-scout")), names.index(("plugin", "newsletter")))

    def test_an_order_name_that_is_not_installed_is_skipped(self):
        cfg = read("format-1.md").replace("- Order: worth-it,", "- Order: job-scout, worth-it,")
        self.assertNotIn(("plugin", "job-scout"), self.names(D(2026, 12, 16), cfg))

    def test_a_manifest_pointing_outside_its_plugin_is_ignored(self):
        t = self.tmp.name
        outside = os.path.join(t, "secret.md")
        open(outside, "w").write("x")
        root = plugin(os.path.join(t, "sneaky"), "sneaky", "../secret.md", write_section=False)
        self.installed["plugins"]["sneaky@x"] = [{"installPath": root}]
        self.assertNotIn(("plugin", "sneaky"), self.names(D(2026, 12, 16)))

    def test_a_section_symlinked_outside_its_plugin_is_ignored(self):
        t = self.tmp.name
        outside = os.path.join(t, "private-key")
        open(outside, "w").write("x")
        root = plugin(os.path.join(t, "linky"), "linky", "morning.md", write_section=False)
        os.symlink(outside, os.path.join(root, "morning.md"))
        self.installed["plugins"]["linky@x"] = [{"installPath": root}]
        self.assertNotIn(("plugin", "linky"), self.names(D(2026, 12, 16)))

    def test_an_absolute_section_path_is_ignored(self):
        t = self.tmp.name
        outside = os.path.join(t, "abs.md")
        open(outside, "w").write("x")
        root = plugin(os.path.join(t, "abs"), "abs", outside, write_section=False)
        self.installed["plugins"]["abs@x"] = [{"installPath": root}]
        self.assertNotIn(("plugin", "abs"), self.names(D(2026, 12, 16)))

    def test_a_malformed_manifest_skips_only_that_plugin(self):
        t = self.tmp.name
        for name, body in [("list", "[1]"), ("num", '{"morning": 5}')]:
            root = os.path.join(t, name)
            os.makedirs(os.path.join(root, ".claude-plugin"))
            open(os.path.join(root, ".claude-plugin", "brief.json"), "w").write(body)
            self.installed["plugins"][name + "@x"] = [{"installPath": root}]
        names = self.names(D(2026, 12, 16))
        self.assertIn(("plugin", "worth-it"), names)
        self.assertNotIn(("plugin", "list"), names)

    def test_order_names_match_any_case(self):
        cfg = read("format-1.md").replace("- Order: worth-it,", "- Order: Worth-It,")
        self.assertEqual(self.names(D(2026, 12, 16), cfg)[0], ("plugin", "worth-it"))

    def test_a_missing_section_file_is_ignored(self):
        t = self.tmp.name
        root = plugin(os.path.join(t, "gone"), "gone", "morning.md", write_section=False)
        self.installed["plugins"]["gone@x"] = [{"installPath": root}]
        self.assertNotIn(("plugin", "gone"), self.names(D(2026, 12, 16)))

    def test_broken_installed_file_gives_locals_only(self):
        out = [(k, n) for k, n, _ in m.sections(read("format-1.md"), "{not json", D(2026, 12, 16))]
        self.assertEqual(out, [("local", "Kestrel launches")])


class ThisRepo(unittest.TestCase):
    """Every plugin in this repo whose brief.json names a Morning section must be found when installed,
    so a broken section path fails here, not in someone's Morning."""

    def test_every_plugin_section_in_this_repo_is_found(self):
        plugins_dir = os.path.abspath(os.path.join(HERE, "..", ".."))
        expected, installed = {}, {}
        for name in sorted(os.listdir(plugins_dir)):
            manifest = os.path.join(plugins_dir, name, ".claude-plugin", "brief.json")
            if not os.path.isfile(manifest):
                continue
            with open(manifest, encoding="utf-8") as f:
                section = json.load(f).get("morning")
            installed["%s@brief-tools" % name] = [{"installPath": os.path.join(plugins_dir, name)}]
            if isinstance(section, str) and section and section != "none":
                expected[name] = os.path.realpath(os.path.join(plugins_dir, name, section))
        self.assertIn("job-scout", expected)  # the walk really sees this repo's plugins
        found = m.installed_sections(json.dumps({"version": 2, "plugins": installed}))
        self.assertEqual(found, expected)


if __name__ == "__main__":
    unittest.main()
