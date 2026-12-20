"""Offline tests for morning.py: python3 -m unittest discover tests
Every config here is the made-up persona Dana."""
import contextlib
import datetime as dt
import io
import json
import re
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "morning"))
import morning as m

CONFIGS = os.path.join(HERE, "configs")
D = dt.date


def run(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        m.main(["morning.py"] + args)
    return buf.getvalue()


def read(name):
    return open(os.path.join(CONFIGS, name), encoding="utf-8").read()


def plugin(root, name, section="morning.md", write_section=True):
    os.makedirs(os.path.join(root, ".claude-plugin"), exist_ok=True)
    json.dump({"name": name, "interface": 2, "morning": section},
              open(os.path.join(root, ".claude-plugin", "brief.json"), "w"))
    if write_section and section and section != "none":
        open(os.path.join(root, section), "w").write("# %s in Morning\n" % name)
    return root


def at(day, hh=8, mm=0):
    """A moment in a fixed time zone, so the tests don't depend on the machine's."""
    return dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=TZ)


TZ = dt.timezone(dt.timedelta(hours=2))


class Since(unittest.TestCase):
    def s(self, state, today, force=False):
        skip, start, days, moment = m.since(state, at(today), force)
        return skip, start, days

    def test_first_run_covers_yesterday(self):
        self.assertEqual(self.s("", D(2026, 12, 16)), (False, D(2026, 12, 15), 1))
        self.assertEqual(m.since("", at(D(2026, 12, 16)))[3], at(D(2026, 12, 15), 0))

    def test_ran_today_skips(self):
        self.assertTrue(self.s("2026-12-16\n", D(2026, 12, 16))[0])

    # "if the mac slept for a few days, the next morning should pick all the relevant items from the last run"
    def test_after_days_asleep_covers_every_day_since_the_last_run(self):
        self.assertEqual(self.s("2026-12-12", D(2026, 12, 16)), (False, D(2026, 12, 12), 4))

    def test_broken_state_file_falls_back_to_yesterday(self):
        self.assertEqual(self.s("not a date", D(2026, 12, 16)), (False, D(2026, 12, 15), 1))

    def test_a_future_date_from_a_wrong_clock_does_not_block_morning(self):
        self.assertEqual(self.s("2026-12-20", D(2026, 12, 16)), (False, D(2026, 12, 15), 1))

    def test_asked_again_the_same_day_runs_with_force(self):
        self.assertEqual(self.s("2026-12-16", D(2026, 12, 16), force=True), (False, D(2026, 12, 16), 0))

    def test_a_bad_today_is_a_clear_error(self):
        self.assertEqual(m.main(["x", "since", "--state", "/nonexistent", "--today", "16/12"]), 2)

    def test_done_then_since_skips(self):
        with tempfile.TemporaryDirectory() as t:
            state = os.path.join(t, "sub", "morning-date")
            m.main(["x", "done", "--state", state, "--now", "2026-12-16T08:05:00+02:00", "--plugins", "/nonexistent"])
            self.assertTrue(self.s(open(state).read(), D(2026, 12, 16))[0])

    # Shipped counts by time since the last Morning, not by date: a PR merged at 07:00 on the day of an 08:05
    # Morning was in that Morning, one merged at 09:00 wasn't.
    def test_since_gives_the_moment_of_the_last_morning(self):
        state = m.write_state(at(D(2026, 12, 16), 8, 5), {})
        self.assertTrue(state.startswith("2026-12-16\n"))  # line 1 stays the date, for older readers
        skip, start, days, moment = m.since(state, at(D(2026, 12, 17)))
        self.assertEqual((skip, start, days), (False, D(2026, 12, 16), 1))
        self.assertEqual(moment, at(D(2026, 12, 16), 8, 5))

    def test_an_old_date_only_state_counts_from_that_midnight(self):
        self.assertEqual(m.since("2026-12-16\n", at(D(2026, 12, 17)))[3], at(D(2026, 12, 16), 0))

    def test_a_moment_that_disagrees_with_the_date_line_is_not_trusted(self):
        state = "2026-12-16\nat 2026-12-10T08:00:00+02:00\n"
        self.assertEqual(m.since(state, at(D(2026, 12, 17)))[3], at(D(2026, 12, 16), 0))
        self.assertEqual(m.since("2026-12-16\nat nonsense\n", at(D(2026, 12, 17)))[3], at(D(2026, 12, 16), 0))

    def test_since_prints_the_moment(self):
        with tempfile.TemporaryDirectory() as t:
            state = os.path.join(t, "s")
            open(state, "w").write(m.write_state(at(D(2026, 12, 16), 8, 5), {}))
            out = run(["since", "--state", state, "--now", "2026-12-17T08:00:00+02:00"])
            self.assertEqual(out.strip(), "since 2026-12-16 days 1 from 2026-12-16T08:05:00+02:00")

    def test_done_never_overwrites_a_file_that_is_not_a_state_file(self):
        with tempfile.TemporaryDirectory() as t:
            other = os.path.join(t, "notes.md")
            open(other, "w").write("# Dana's notes\n")
            code = m.main(["x", "done", "--state", other, "--plugins", "/nonexistent"])
            self.assertEqual(code, 1)
            self.assertEqual(open(other).read(), "# Dana's notes\n")
            self.assertEqual(m.main(["x", "done", "--state", t, "--plugins", "/nonexistent"]), 1)

    def test_today_alone_still_works_for_since(self):
        out = run(["since", "--state", "/nonexistent", "--today", "2026-12-16"])
        self.assertTrue(out.startswith("since 2026-12-15 days 1 from 2026-12-15T00:00:00"), out)

    def test_the_state_path_comes_from_the_config(self):
        with tempfile.TemporaryDirectory() as t:
            state = os.path.join(t, "elsewhere", "state")
            cfg = os.path.join(t, "morning.md")
            open(cfg, "w").write(read("format-1.md").replace("- Phone push: on", "- Phone push: on\n- State: " + state))
            m.main(["x", "done", "--config", cfg, "--now", "2026-12-16T08:05:00+02:00", "--plugins", "/nonexistent"])
            self.assertTrue(open(state).read().startswith("2026-12-16"))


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

    def names(self, today, config=None, pr=None):
        return [(k, n) for k, n, _ in m.sections(config or read("format-1.md"), json.dumps(self.installed), today, pr)]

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


class OptionalSettings(unittest.TestCase):
    """Settings added to format 1 without a format change: every one is optional, and checked when present."""

    def test_a_config_with_every_optional_setting_is_valid(self):
        self.assertEqual(m.check(read("format-1-optional.md")), [])

    def test_the_first_format_1_config_still_passes(self):
        self.assertEqual(m.check(read("format-1.md")), [])

    def test_a_local_section_line_is_never_a_setting(self):
        text = read("format-1-optional.md")
        self.assertEqual(m.field(text, "State"), "~/.local/state/brief-morning-date")
        self.assertIsNone(m.field(read("format-1.md") + "\n### X\n- State: nope\n", "State"))

    def test_leave_out_words(self):
        self.assertEqual(m.leave_out(read("format-1-optional.md")), ["pinecrest bank", "bake sale"])
        self.assertEqual(m.leave_out(read("format-1.md")), [])

    def test_a_trailing_comma_in_reminders_from_is_fine(self):
        # due ignores the empty item, so check-config must not call it a problem.
        text = read("format-1-optional.md").replace("- Reminders from: ", "- Reminders from: queue.md, ", 1)
        if "- Reminders from:" not in text:
            text = read("format-1-optional.md").replace("## Local sections", "- Reminders from: queue.md,\n\n## Local sections", 1)
        else:
            text = re.sub(r"(- Reminders from: [^\n]*)", r"\1,", text, count=1)
        self.assertEqual(m.check(text), [])

    def test_bad_optional_values_are_named(self):
        base = read("format-1-optional.md")
        cases = {
            "- Log: log.md": "- Log: ../outside.md",
            "- Push log: log-pushes.md": "- Push log: /etc/passwd",
            "- State: ~/.local/state/brief-morning-date": "- State: state.txt",
            "- Waiting PR: dana-example/brief proposals": "- Waiting PR: proposals",
            "- Waiting PR first after: 3 days": "- Waiting PR first after: soon",
            "- Reminders from: queue.md, CONTEXT.md, projects/kestrel.md": "- Reminders from: queue.md, ~/x.md",
        }
        for good, bad in cases.items():
            key = good[2:].split(":")[0]
            problems = m.check(base.replace(good, bad))
            self.assertTrue(any(p.startswith(key) for p in problems), (key, problems))

    def test_inbox_follow_ups_must_be_all_or_marked(self):
        base = read("format-1.md")
        for good in ("all", "marked", "All"):
            self.assertEqual(m.check(base.replace("## Local sections", "- Inbox follow-ups: %s\n\n## Local sections" % good, 1)), [])
        bad = m.check(base.replace("## Local sections", "- Inbox follow-ups: some\n\n## Local sections", 1))
        self.assertTrue(any("Inbox follow-ups" in p for p in bad))

    def test_first_must_be_a_known_value(self):
        problems = m.check(read("format-1-optional.md").replace("- First: yes", "- First: always"))
        self.assertTrue(any("Repo checks" in p and "First" in p for p in problems))

    def test_late_pr_needs_a_waiting_pr(self):
        text = read("format-1-optional.md").replace("- Waiting PR: dana-example/brief proposals\n", "")
        self.assertTrue(any("Brief proposals" in p and "Waiting PR" in p for p in m.check(text)))

    def test_a_filter_cannot_also_go_first(self):
        text = read("format-1-optional.md").replace("- Filters: job-scout", "- Filters: job-scout\n- First: yes")
        self.assertTrue(any("Jobs extras" in p for p in m.check(text)))


class FirstAndFilters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.installed = json.dumps({"plugins": {
            n + "@brief-tools": [{"installPath": plugin(os.path.join(t, n), n)}]
            for n in ("worth-it", "newsletter", "job-scout")}})
        self.cfg = read("format-1-optional.md")

    def tearDown(self):
        self.tmp.cleanup()

    def names(self, today, pr=None, cfg=None):
        return [(k, n) for k, n, _ in m.sections(cfg or self.cfg, self.installed, today, pr)]

    def test_a_section_marked_first_comes_first(self):
        self.assertEqual(self.names(D(2026, 12, 16))[0], ("first-local", "Repo checks"))

    def test_a_late_waiting_pr_goes_first_with_its_section(self):
        out = m.sections(self.cfg, self.installed, D(2026, 12, 17), D(2026, 12, 13))
        self.assertEqual(out[0], ("first-pr", "dana-example/brief proposals", 4))
        self.assertEqual([n for k, n, _ in out[1:3]], ["Repo checks", "Brief proposals"])

    def test_a_pr_waiting_less_than_n_days_stays_in_its_place(self):
        names = self.names(D(2026, 12, 17), D(2026, 12, 15))
        self.assertNotIn("first-pr", [k for k, _ in names])
        self.assertIn(("local", "Brief proposals"), names)
        self.assertNotIn(("first-local", "Brief proposals"), names)

    def test_the_day_count_is_configurable(self):
        cfg = self.cfg.replace("first after: 3 days", "first after: 1 day")
        self.assertEqual(self.names(D(2026, 12, 17), D(2026, 12, 16), cfg)[0][0], "first-pr")

    def test_a_filter_follows_its_plugin(self):
        names = self.names(D(2026, 12, 16))
        i = names.index(("plugin", "job-scout"))
        self.assertEqual(names[i + 1], ("filter", "Jobs extras"))
        self.assertNotIn(("local", "Jobs extras"), names)

    def test_a_filter_whose_plugin_is_missing_stands_alone(self):
        installed = json.loads(self.installed)
        del installed["plugins"]["job-scout@brief-tools"]
        names = [(k, n) for k, n, _ in m.sections(self.cfg, json.dumps(installed), D(2026, 12, 16))]
        self.assertIn(("local", "Jobs extras"), names)

    def test_sections_prints_the_new_kinds(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = os.path.join(t, "morning.md")
            plugins = os.path.join(t, "installed.json")
            open(cfg, "w").write(self.cfg)
            open(plugins, "w").write(self.installed)
            out = run(["sections", "--config", cfg, "--plugins", plugins, "--today", "2026-12-17",
                       "--pr-opened", "2026-12-13T06:00:00Z"]).splitlines()
            self.assertEqual(out[0], "first pr dana-example/brief proposals days 4")
            self.assertEqual(out[1], "first local Repo checks")
            self.assertIn("filter job-scout Jobs extras", out)


def changelog_plugin(root, name, text, where="CHANGELOG.md"):
    plugin(root, name)
    path = os.path.join(root, where)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)
    return root


LOG = "# What's new\n\nNewest first.\n\n## 2026-12-17\nDana's tool now does B.\n- detail\n\n## 2026-12-10\nIt does A.\n"


class Updates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.installed = json.dumps({"plugins": {
            "kestrel@x": [{"installPath": changelog_plugin(os.path.join(t, "k"), "kestrel", LOG)}],
            "wren@x": [{"installPath": changelog_plugin(os.path.join(t, "w"), "wren", LOG,
                                                       os.path.join("skills", "wren", "CHANGELOG.md"))}],
        }})

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_root_changelog_without_dates_falls_back_to_the_skills_one(self):
        root = os.path.join(self.tmp.name, "w")
        with open(os.path.join(root, "CHANGELOG.md"), "w", encoding="utf-8") as f:
            f.write("# Changelog\n\nSee the skill's changelog.\n")
        self.assertTrue(m.changelog(root))

    def test_first_time_shows_only_the_newest_line(self):
        self.assertEqual(m.updates("", self.installed), [
            ("kestrel", D(2026, 12, 17), "Dana's tool now does B."),
            ("wren", D(2026, 12, 17), "Dana's tool now does B.")])

    def test_lines_show_once(self):
        state = m.write_state(at(D(2026, 12, 17)), m.newest_shown("", self.installed))
        self.assertEqual(m.updates(state, self.installed), [])

    def test_only_entries_newer_than_the_last_shown(self):
        state = "2026-12-12\nshown kestrel 2026-12-01\nshown wren 2026-12-10\n"
        self.assertEqual(m.updates(state, self.installed), [
            ("kestrel", D(2026, 12, 10), "It does A."), ("kestrel", D(2026, 12, 17), "Dana's tool now does B."),
            ("wren", D(2026, 12, 17), "Dana's tool now does B.")])

    def test_done_keeps_shown_lines_and_the_date_first(self):
        with tempfile.TemporaryDirectory() as t:
            state, plugins = os.path.join(t, "s"), os.path.join(t, "p.json")
            open(plugins, "w").write(self.installed)
            open(state, "w").write("2026-12-12\nshown gone 2026-11-01\n")
            m.main(["x", "done", "--state", state, "--plugins", plugins, "--now", "2026-12-17T08:00:00+02:00"])
            text = open(state).read()
            self.assertEqual(text.splitlines()[0], "2026-12-17")
            self.assertIn("shown gone 2026-11-01", text)
            self.assertIn("shown kestrel 2026-12-17", text)
            self.assertEqual(run(["updates", "--state", state, "--plugins", plugins]), "")

    def test_a_second_release_on_the_same_day_shows_once(self):
        # Two releases on one day: a Morning between them recorded the date, and the second never showed.
        state = m.write_state(at(D(2026, 12, 17)), m.newest_shown("", self.installed))
        self.assertIn("shown kestrel 2026-12-17 1", state)
        root = os.path.join(self.tmp.name, "k")
        with open(os.path.join(root, "CHANGELOG.md"), "w", encoding="utf-8") as f:
            f.write(LOG.replace("## 2026-12-17\n", "## 2026-12-17 (1.0.1)\nKestrel now does C.\n\n## 2026-12-17\n", 1))
        self.assertEqual(m.updates(state, self.installed), [("kestrel", D(2026, 12, 17), "Kestrel now does C.")])
        state = m.write_state(at(D(2026, 12, 18)), m.newest_shown(state, self.installed))
        self.assertIn("shown kestrel 2026-12-17 2", state)
        self.assertEqual(m.updates(state, self.installed), [])

    def test_an_old_shown_line_without_a_count_still_hides_that_day(self):
        root = os.path.join(self.tmp.name, "k")
        with open(os.path.join(root, "CHANGELOG.md"), "w", encoding="utf-8") as f:
            f.write(LOG.replace("## 2026-12-17\n", "## 2026-12-17 (1.0.1)\nKestrel now does C.\n\n## 2026-12-17\n", 1))
        self.assertEqual(m.updates("2026-12-17\nshown kestrel 2026-12-17\nshown wren 2026-12-17\n", self.installed), [])

    def test_a_changelog_symlinked_outside_is_ignored(self):
        t = self.tmp.name
        outside = os.path.join(t, "outside.md")
        open(outside, "w").write(LOG)
        root = plugin(os.path.join(t, "l"), "linky")
        os.symlink(outside, os.path.join(root, "CHANGELOG.md"))
        installed = json.dumps({"plugins": {"linky@x": [{"installPath": root}]}})
        self.assertEqual(m.updates("", installed), [])


QUEUE = """# Work queue

Updated: 2026-12-17

## In progress
- Kestrel pricing page (2026-12-14)

## Proposed (waiting for Dana)
- Garden app: start with a brainstorm? (2026-12-08)
- Pinecrest Bank statement export (2026-12-09)
- Kestrel beta feedback form closes 2027-01-05. In the 2027-01-03 Morning, ask Dana which answers to read first. (2026-12-15)
- Wren plan: Dana moves it to monthly billing; reminder Sunday 2026-12-27. (2026-11-30)

## Done
- Check the invoice by 2026-12-01 (2026-11-20)
"""

CONTEXT = """# Context

Updated: 2026-12-17

- **Kestrel**: the app. Keys rotated 2026-12-01; next check 2026-12-23 (Dana 2026-12-02). (2026-12-02)
- Old note, struck: ~~check 2026-12-02~~ (2026-12-02)
- [x] check 2026-12-03 (2026-12-03)

## Coming up
- 2026-12-27: Dana pays the Wren invoice. 2026-12-30: Kestrel plan up for its yearly price review. (2026-12-01)
- Sign Dana up for the school bake sale stall by 2026-12-20 (2026-12-01)
- Board meeting check 2026-13-45 (2026-12-01)
- Typo date: due 2026-02-30 (2026-12-01)
- Wren: go (Dana 2026-12-05: "start now"); latest 2026-12-06: kickoff held. (2026-12-06)
"""


class Due(unittest.TestCase):
    FILES = [("queue.md", QUEUE), ("CONTEXT.md", CONTEXT)]

    def lines(self, today, since=None, words=()):
        hits, _ = m.due(self.FILES, today, since, words)
        return [(d.isoformat(), f, n) for d, f, n, _ in hits]

    def test_a_subheading_under_done_stays_finished(self):
        text = "## Done\n### December\n- 2026-12-01: paid the invoice\n## Open\n- 2026-12-02: call Wren\n"
        hits, _ = m.due([("queue.md", text)], D(2026, 12, 17))
        self.assertEqual([t for _, _, _, t in hits], ["- 2026-12-02: call Wren"])

    def test_nothing_is_due_before_its_date(self):
        self.assertEqual(self.lines(D(2026, 12, 17)), [])

    def test_a_reminder_shows_on_its_day_and_after(self):
        self.assertEqual(self.lines(D(2026, 12, 23)), [
            ("2026-12-20", "CONTEXT.md", 11), ("2026-12-23", "CONTEXT.md", 5)])
        self.assertIn(("2026-12-23", "CONTEXT.md", 5), self.lines(D(2026, 12, 29)))

    def test_since_keeps_only_what_came_due_since_the_last_morning(self):
        # The Morning on 2026-12-20 showed the bake sale; the next one, days later, doesn't repeat it.
        self.assertNotIn(("2026-12-20", "CONTEXT.md", 11), self.lines(D(2026, 12, 23), since=D(2026, 12, 20)))
        self.assertIn(("2026-12-23", "CONTEXT.md", 5), self.lines(D(2026, 12, 23), since=D(2026, 12, 20)))
        self.assertEqual(self.lines(D(2026, 12, 27), since=D(2026, 12, 24)), [
            ("2026-12-27", "CONTEXT.md", 10), ("2026-12-27", "queue.md", 12)])

    def test_the_date_every_line_ends_with_and_past_facts_are_not_reminders(self):
        # 'rotated 2026-12-01', '(Dana 2026-12-02)' and '(2026-12-02)' never show.
        dates = [d for d, _, _ in self.lines(D(2026, 12, 22))]
        self.assertNotIn("2026-12-01", dates)
        self.assertNotIn("2026-12-02", dates)

    def test_a_morning_date_and_a_line_starting_with_a_date_count(self):
        self.assertIn(("2027-01-03", "queue.md", 11), self.lines(D(2027, 1, 3)))
        self.assertIn(("2026-12-30", "CONTEXT.md", 10), self.lines(D(2026, 12, 30)))

    def test_done_struck_and_ticked_lines_never_show(self):
        shown = [(f, n) for _, f, n in self.lines(D(2027, 6, 1))]
        self.assertIn(("CONTEXT.md", 5), shown)  # the walk does reach the far future
        for gone in [("queue.md", 15), ("CONTEXT.md", 6), ("CONTEXT.md", 7)]:
            self.assertNotIn(gone, shown)

    def test_cue_words(self):
        r = m._reminder_dates
        self.assertEqual(r("Wren plan renews on 2026-12-30 for Dana"), ["2026-12-30"])
        self.assertEqual(r("garden note, reminder Sunday 2026-12-27"), ["2026-12-27"])
        self.assertEqual(r("Kestrel: check again 2026-12-23, then decide"), ["2026-12-23"])
        self.assertEqual(r("send the form by 2027-01-04"), ["2027-01-04"])
        self.assertEqual(r("keys rotated 2026-12-01 by Dana (2026-12-02)"), [])

    def test_a_date_the_line_calls_that_morning_counts(self):
        # Found on a real queue: '<thing> is <date> (...): in that Morning, remind ...' never came due.
        r = m._reminder_dates
        self.assertEqual(r("- Wren review is 2026-12-20 (see projects/wren/): in that Morning, remind Dana"),
                         ["2026-12-20"])
        self.assertEqual(r("Kestrel demo 2026-12-21; on that day ask about the slides"), ["2026-12-21"])
        # A sentence between them breaks the link, and past facts stay history.
        self.assertEqual(r("Wren signed 2026-12-01. Next week, in that Morning, ask again"), [])
        self.assertEqual(r("keys rotated 2026-12-01 by Dana (2026-12-02)"), [])

    def test_a_line_starting_with_a_weekday_and_a_date_counts(self):
        # Found on a real queue: '- Mon 2026-12-21, after the meeting: remind Dana ...' never came due.
        r = m._reminder_dates
        self.assertEqual(r("- Mon 2026-12-21, after the 11:00 meeting: remind Dana to send the notes"),
                         ["2026-12-21"])
        self.assertEqual(r("- Wed 2026-12-23: remind Dana to share the write-up"), ["2026-12-23"])
        self.assertEqual(r("- **Sunday 2026-12-27**: Wren key for the scout; remind once"), ["2026-12-27"])
        self.assertEqual(r("* thu. 2026-12-24: call Wren"), ["2026-12-24"])
        # A word that isn't a weekday before the date is still history.
        self.assertEqual(r("- Monitoring 2026-12-01: keys rotated"), [])
        self.assertEqual(r("- Moved 2026-12-01 to the new plan"), [])
        hits, _ = m.due([("queue.md", "## Proposed\n- Mon 2026-12-21: remind Dana to send the notes\n")],
                        D(2026, 12, 21), D(2026, 12, 20))
        self.assertEqual([(d.isoformat(), n) for d, _, n, _ in hits], [("2026-12-21", 2)])

    def test_a_quoted_date_before_a_colon_is_history(self):
        # Found on a real queue: '(<name> <date>: "<quote>")' is who said it when, not a reminder.
        self.assertNotIn(14, [n for _, f, n in self.lines(D(2027, 6, 1)) if f == "CONTEXT.md"])
        self.assertEqual(m._reminder_dates("- a. 2026-12-30: renewal"), ["2026-12-30"])

    def test_malformed_dates_are_named_not_crashed_on(self):
        hits, unclear = m.due(self.FILES, D(2027, 6, 1))
        self.assertEqual([(f, n) for f, n, _ in unclear], [("CONTEXT.md", 12), ("CONTEXT.md", 13)])
        self.assertNotIn(12, [n for _, f, n, _ in hits if f == "CONTEXT.md"])

    def test_leave_out_words_drop_lines(self):
        self.assertNotIn(("2026-12-20", "CONTEXT.md", 11), self.lines(D(2026, 12, 23), words=["bake sale"]))

    def test_due_reads_the_configs_files_from_its_brief(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "config"))
            cfg = os.path.join(t, "config", "morning.md")
            open(cfg, "w").write(read("format-1-optional.md"))
            open(os.path.join(t, "queue.md"), "w").write(QUEUE)
            open(os.path.join(t, "CONTEXT.md"), "w").write(CONTEXT)
            out = run(["due", "--config", cfg, "--today", "2026-12-23"]).splitlines()
            # 'Bake sale' is on the config's Leave out line.
            self.assertEqual([l.split(" ", 2)[:2] for l in out if not l.startswith("unclear")],
                             [["2026-12-23", "CONTEXT.md:5"]])
            self.assertTrue(any(l.startswith("unclear CONTEXT.md:12 ") for l in out))

    def test_due_with_no_files_and_no_config_is_an_error(self):
        self.assertEqual(m.main(["x", "due", "--today", "2026-12-23"]), 2)

    def test_a_bad_since_is_a_clear_error(self):
        self.assertEqual(m.main(["x", "due", "--today", "2026-12-23", "--since", "soon", "q.md"]), 2)


class Proposed(unittest.TestCase):
    def test_items_under_proposed_with_a_suffix_in_the_heading(self):
        items = m.proposed(QUEUE)
        self.assertEqual(len(items), 4)
        self.assertTrue(items[0].startswith("Garden app"))

    def test_leave_out_applies(self):
        self.assertEqual(len(m.proposed(QUEUE, ["pinecrest bank"])), 3)

    def test_no_queue_no_items(self):
        self.assertEqual(m.proposed(""), [])


PUSHES = """# Pushes

- 2026-12-15 kestrel#3 merged: pricing page
- 2026-12-16 Morning posted (Wednesday)
- 2026-12-16 kestrel#4 merged: trial banner
- 2026-12-17 wren#9 merged: export
"""

BRIEF_LOG = """# Log

- 2026-12-15 · auto · Kestrel status checked against the repo
- 2026-12-16 Morning posted
- 2026-12-16 · auto · Wren owner updated from the repo
- 2026-12-16 · auto-merge #12: 3 items
- 2026-12-17 · Dana approved the garden note
- 2026-12-17 · AUTO · Kestrel launch date from the board
"""


class Log(unittest.TestCase):
    def test_skill_always_passes_from_to_log(self):
        # A log with no "Morning posted" line yet (the first plugin Morning) must count from the last Morning,
        # not every dated line ever: the side-by-side counted 5 old auto facts as new.
        skill = open(os.path.join(HERE, "..", "skills", "morning", "SKILL.md"), encoding="utf-8").read()
        calls = re.findall(r"`morning\.py log [^`]*`", skill)
        self.assertTrue(calls)
        for call in calls:
            self.assertIn("--from", call)

    def test_with_no_marker_from_limits_the_count(self):
        text = "- 2026-12-01 auto: old fact\n- 2026-12-17 auto: new fact\n"
        self.assertEqual(len(m.log_lines(text, from_day=D(2026, 12, 16), word="auto")), 1)

    def test_shipped_lines_after_the_last_morning(self):
        self.assertEqual(m.log_lines(PUSHES), ["- 2026-12-16 kestrel#4 merged: trial banner",
                                               "- 2026-12-17 wren#9 merged: export"])

    def test_no_marker_falls_back_to_dates(self):
        text = PUSHES.replace("Morning posted", "Dana's day")
        self.assertEqual(len(m.log_lines(text, from_day=D(2026, 12, 16))), 3)

    def test_auto_lines_counted_as_a_word_of_their_own(self):
        self.assertEqual(len(m.log_lines(BRIEF_LOG, word="auto")), 2)

    def test_count_on_the_command_line(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "log.md")
            open(path, "w").write(BRIEF_LOG)
            self.assertEqual(run(["log", path, "--word", "auto", "--count"]).strip(), "2")
            self.assertEqual(run(["log", os.path.join(t, "missing.md"), "--count"]).strip(), "0")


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


class SectionFiles(unittest.TestCase):
    """The sections other plugins bring keep the settings Morning's config gives them."""

    def section(self, name):
        path = os.path.join(HERE, "..", "..", name, "morning.md")
        return open(path, encoding="utf-8").read()

    def test_inbox_zero_reads_the_follow_ups_setting(self):
        text = self.section("inbox-zero")
        self.assertIn("Inbox follow-ups", text)
        self.assertIn("waiting", text)
        self.assertIn("Leave out", text)

    def test_newsletter_writes_ratings_only_where_its_config_says(self):
        text = self.section("newsletter")
        self.assertIn("feedback folder", text)
        self.assertIn("Ratings arrive", text)

    def test_setup_offers_the_follow_ups_setting(self):
        text = open(os.path.join(HERE, "..", "commands", "setup.md"), encoding="utf-8").read()
        self.assertIn("Inbox follow-ups", text)


if __name__ == "__main__":
    unittest.main()
