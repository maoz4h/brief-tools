"""Offline tests for hq.py: python3 -m unittest discover tests
Every config here is the made-up persona Dana."""
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGINS = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "hq"))
import hq

CONFIGS = os.path.join(HERE, "configs")
D = dt.date
T = dt.datetime


def read(name):
    with open(os.path.join(CONFIGS, name), encoding="utf-8") as f:
        return f.read()


def run(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = hq.main(["hq.py", *argv])
    return code, out.getvalue()


def plugin(root, name, heartbeat="heartbeat.md", write_file=True):
    os.makedirs(os.path.join(root, ".claude-plugin"), exist_ok=True)
    with open(os.path.join(root, ".claude-plugin", "brief.json"), "w") as f:
        json.dump({"name": name, "interface": 2, "heartbeat": heartbeat}, f)
    if write_file and heartbeat and heartbeat != "none":
        with open(os.path.join(root, heartbeat), "w") as f:
            f.write("# %s health\n" % name)
    return root


class Config(unittest.TestCase):
    def test_saved_current_format_is_valid(self):
        self.assertIn("format-%d.md" % hq.CURRENT_FORMAT, os.listdir(CONFIGS))
        self.assertEqual(hq.check(read("format-%d.md" % hq.CURRENT_FORMAT)), [])

    def test_missing_fields_are_named(self):
        problems = hq.check("Format: 1\nUpdated: 2026-12-16\n")
        for key in hq.REQUIRED:
            self.assertTrue(any(key in p for p in problems), key)
        self.assertTrue(any("Local steps" in p for p in problems))

    def test_old_or_missing_format(self):
        self.assertTrue(any("Format is 0" in p for p in hq.check(read("format-1.md").replace("Format: 1", ""))))

    def test_bad_values_are_named(self):
        text = (read("format-1.md").replace("- Meetings: on", "- Meetings: maybe")
                .replace("- Notify: telegram", "- Notify: email")
                .replace("dana-example/kestrel-app", "kestrel app"))
        problems = hq.check(text)
        self.assertTrue(any("Meetings" in p for p in problems))
        self.assertTrue(any("Notify" in p for p in problems))
        self.assertTrue(any("Repos" in p for p in problems))

    def test_repos_none_is_fine(self):
        text = read("format-1.md").replace("dana-example/kestrel-site, dana-example/kestrel-app", "none")
        self.assertEqual(hq.check(text), [])

    def test_bad_hours(self):
        for bad in ("8 to 11", "23:00-08:00", "25:00-26:00", "08:00", "08:61-09:00"):
            text = read("format-1.md").replace("08:00-23:00", bad)
            self.assertTrue(any("Hours" in p for p in hq.check(text)), bad)

    def test_a_secret_in_the_config_is_refused(self):
        for line in ("- token: abcdefghijklmnop", "- chat id: 123456789",
                     "- bot: 123456789:AAabcdefghijklmnopqrstuvwxyz0123456789"):
            self.assertTrue(any("secret" in p for p in hq.check(read("format-1.md") + "\n" + line + "\n")), line)

    def test_naming_a_keychain_item_is_not_a_secret(self):
        text = read("format-1.md") + "\nThe token lives in the keychain item brief-hq-telegram-token.\n"
        self.assertEqual(hq.check(text), [])

    def test_an_unreadable_when_is_named_not_silently_skipped(self):
        for bad in ("weekends", "every 3 hours", "daily after noon", "daily after 25:00", "blursday",
                    "hourly after 10:00", "mo"):
            text = read("format-1.md").replace("- When: daily after 12:00", "- When: " + bad)
            self.assertTrue(any("Site uptime" in p and "When" in p for p in hq.check(text)), bad)

    def test_a_step_named_twice_is_a_problem(self):
        text = read("format-1.md") + "\n### launch board\n- When: daily\n"
        self.assertTrue(any("twice" in p for p in hq.check(text)))

    def test_cli_check_config(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "hq.md")
            with open(path, "w") as f:
                f.write(read("format-1.md"))
            self.assertEqual(run("check-config", path), (0, "OK\n"))
            code, out = run("check-config", os.path.join(t, "missing.md"))
            self.assertEqual(code, 1)
            self.assertIn("PROBLEM", out)


class When(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(hq._when("hourly"), ("hourly", (), 0))
        self.assertEqual(hq._when("Every hour"), ("hourly", (), 0))
        self.assertEqual(hq._when("daily"), ("daily", (), 0))
        self.assertEqual(hq._when("daily after 12:00"), ("daily", (), 720))
        self.assertEqual(hq._when("Sunday"), ("days", ("sunday",), 0))
        self.assertEqual(hq._when("mon and thu after 09:30"), ("days", ("monday", "thursday"), 570))
        self.assertEqual(hq._when("mon, mon"), ("days", ("monday",), 0))

    def test_bad(self):
        for bad in ("", "after 10:00", "t", "sometimes", "sunday after", "sunday after 9pm"):
            self.assertIsNone(hq._when(bad), bad)


class Steps(unittest.TestCase):
    CFG = read("format-1.md")

    def due(self, today, minutes, state=""):
        return hq.due_steps(self.CFG, today, minutes, state)

    def test_hourly_always_runs(self):
        # 2026-12-16 is a Wednesday.
        self.assertEqual(self.due(D(2026, 12, 16), 9 * 60), ["Launch board"])

    def test_daily_after_its_time_once(self):
        self.assertIn("Site uptime", self.due(D(2026, 12, 16), 12 * 60))
        self.assertNotIn("Site uptime", self.due(D(2026, 12, 16), 11 * 60 + 59))
        state = json.dumps({"Site uptime": "2026-12-16"})
        self.assertNotIn("Site uptime", self.due(D(2026, 12, 16), 15 * 60, state))
        self.assertIn("Site uptime", self.due(D(2026, 12, 17), 15 * 60, state))

    def test_a_day_asleep_catches_up_later_the_same_day(self):
        self.assertIn("Site uptime", self.due(D(2026, 12, 16), 22 * 60))

    def test_weekday_steps_only_on_their_days(self):
        self.assertIn("Weekly metrics", self.due(D(2026, 12, 17), 10 * 60))   # Thursday
        self.assertNotIn("Weekly metrics", self.due(D(2026, 12, 17), 9 * 60))  # before 09:30
        self.assertNotIn("Weekly metrics", self.due(D(2026, 12, 16), 10 * 60))  # Wednesday

    def test_a_bad_when_never_runs(self):
        cfg = self.CFG.replace("- When: hourly", "- When: every 3 hours")
        self.assertNotIn("Launch board", hq.due_steps(cfg, D(2026, 12, 16), 10 * 60))

    def test_no_when_means_hourly(self):
        cfg = self.CFG + "\n### Inbox count\n- Read: the inbox.\n"
        self.assertIn("Inbox count", hq.due_steps(cfg, D(2026, 12, 16), 10 * 60))

    def test_a_duplicate_title_runs_once(self):
        cfg = self.CFG + "\n### Launch board\n- When: hourly\n"
        self.assertEqual(hq.due_steps(cfg, D(2026, 12, 16), 9 * 60).count("Launch board"), 1)

    def test_broken_state_does_not_block_steps(self):
        self.assertIn("Site uptime", self.due(D(2026, 12, 16), 13 * 60, "{not json"))
        self.assertIn("Site uptime", self.due(D(2026, 12, 16), 13 * 60, "[1, 2]"))

    def test_steps_outside_the_section_are_ignored(self):
        cfg = self.CFG.replace("## Local steps", "## Notes") + "\n## Local steps\n"
        self.assertEqual(hq.due_steps(cfg, D(2026, 12, 16), 13 * 60), [])

    def test_cli_steps_then_ran(self):
        with tempfile.TemporaryDirectory() as t:
            cfg, state = os.path.join(t, "hq.md"), os.path.join(t, "sub", "steps.json")
            with open(cfg, "w") as f:
                f.write(self.CFG)
            args = ("steps", "--config", cfg, "--state", state, "--today", "2026-12-17", "--hour", "13")
            self.assertEqual(run(*args), (0, "Launch board\nSite uptime\nWeekly metrics\n"))
            run("ran", "--state", state, "--step", "Site uptime", "--today", "2026-12-17")
            self.assertEqual(run(*args), (0, "Launch board\nWeekly metrics\n"))

    def test_cli_bad_hour_and_today(self):
        self.assertEqual(run("steps", "--config", "/nonexistent", "--hour", "25")[0], 2)
        self.assertEqual(run("steps", "--config", "/nonexistent", "--today", "17/12")[0], 2)


class Window(unittest.TestCase):
    CFG = read("format-1.md")

    def test_inside_and_outside(self):
        self.assertTrue(hq.in_window(self.CFG, 8 * 60))
        self.assertTrue(hq.in_window(self.CFG, 23 * 60 + 17))  # the last hour's run
        self.assertFalse(hq.in_window(self.CFG, 7 * 60 + 59))
        self.assertFalse(hq.in_window(self.CFG, 2 * 60))

    def test_unreadable_hours_never_run(self):
        self.assertFalse(hq.in_window(self.CFG.replace("08:00-23:00", "all day"), 12 * 60))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = os.path.join(t, "hq.md")
            with open(cfg, "w") as f:
                f.write(self.CFG)
            self.assertEqual(run("window", "--config", cfg, "--hour", "09:17"), (0, "run\n"))
            self.assertEqual(run("window", "--config", cfg, "--hour", "03"), (0, "skip\n"))


class Heartbeats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.installed = {"version": 2, "plugins": {
            "morning@brief-tools": [{"installPath": plugin(os.path.join(t, "morning"), "morning")}],
            "worth-it@brief-tools": [{"installPath": plugin(os.path.join(t, "worth-it"), "worth-it", "none")}],
            "other@elsewhere": [{"installPath": os.path.join(t, "no-manifest")}],
        }}

    def tearDown(self):
        self.tmp.cleanup()

    def found(self):
        return hq.heartbeats(json.dumps(self.installed))

    def test_only_plugins_with_a_heartbeat_file(self):
        self.assertEqual(sorted(self.found()), ["morning"])

    def test_a_plugin_added_later_is_checked_with_no_edit(self):
        root = plugin(os.path.join(self.tmp.name, "scout"), "events-scout")
        self.installed["plugins"]["events-scout@brief-tools"] = [{"installPath": root}]
        self.assertIn("events-scout", self.found())

    def test_hq_does_not_run_its_own_heartbeat(self):
        root = plugin(os.path.join(self.tmp.name, "hq"), "hq")
        self.installed["plugins"]["hq@brief-tools"] = [{"installPath": root}]
        self.assertNotIn("hq", self.found())

    def test_a_manifest_pointing_outside_its_plugin_is_refused(self):
        t = self.tmp.name
        with open(os.path.join(t, "outside.md"), "w") as f:
            f.write("x")
        root = plugin(os.path.join(t, "sneaky"), "sneaky", "../outside.md", write_file=False)
        self.installed["plugins"]["sneaky@x"] = [{"installPath": root}]
        self.assertNotIn("sneaky", self.found())

    def test_a_heartbeat_symlinked_out_of_its_plugin_is_refused(self):
        t = self.tmp.name
        outside = os.path.join(t, "private-notes.md")
        with open(outside, "w") as f:
            f.write("x")
        root = plugin(os.path.join(t, "linky"), "linky", "heartbeat.md", write_file=False)
        os.symlink(outside, os.path.join(root, "heartbeat.md"))
        self.installed["plugins"]["linky@x"] = [{"installPath": root}]
        self.assertNotIn("linky", self.found())

    def test_a_folder_symlinked_out_of_its_plugin_is_refused(self):
        t = self.tmp.name
        os.makedirs(os.path.join(t, "elsewhere"))
        with open(os.path.join(t, "elsewhere", "heartbeat.md"), "w") as f:
            f.write("x")
        root = plugin(os.path.join(t, "dirlink"), "dirlink", "docs/heartbeat.md", write_file=False)
        os.symlink(os.path.join(t, "elsewhere"), os.path.join(root, "docs"))
        self.installed["plugins"]["dirlink@x"] = [{"installPath": root}]
        self.assertNotIn("dirlink", self.found())

    def test_a_symlink_inside_its_plugin_is_fine(self):
        t = self.tmp.name
        root = plugin(os.path.join(t, "inner"), "inner", "health.md", write_file=False)
        with open(os.path.join(root, "real.md"), "w") as f:
            f.write("x")
        os.symlink(os.path.join(root, "real.md"), os.path.join(root, "health.md"))
        self.installed["plugins"]["inner@x"] = [{"installPath": root}]
        self.assertEqual(self.found()["inner"], os.path.realpath(os.path.join(root, "real.md")))

    def test_an_absolute_path_or_the_plugin_folder_itself_is_refused(self):
        t = self.tmp.name
        with open(os.path.join(t, "abs.md"), "w") as f:
            f.write("x")
        for name, target in (("abs", os.path.join(t, "abs.md")), ("dot", "."), ("empty", "")):
            root = plugin(os.path.join(t, name), name, target, write_file=False)
            self.installed["plugins"][name + "@x"] = [{"installPath": root}]
        found = self.found()
        for name in ("abs", "dot", "empty"):
            self.assertNotIn(name, found)

    def test_a_missing_heartbeat_file_is_ignored(self):
        root = plugin(os.path.join(self.tmp.name, "gone"), "gone", write_file=False)
        self.installed["plugins"]["gone@x"] = [{"installPath": root}]
        self.assertNotIn("gone", self.found())

    def test_same_name_from_two_marketplaces_first_key_wins(self):
        t = self.tmp.name
        a = plugin(os.path.join(t, "a"), "dup", "a.md")
        b = plugin(os.path.join(t, "b"), "dup", "b.md")
        self.installed["plugins"]["dup@zeta"] = [{"installPath": b}]
        self.installed["plugins"]["dup@alpha"] = [{"installPath": a}]
        self.assertEqual(self.found()["dup"], os.path.realpath(os.path.join(a, "a.md")))

    def test_names_match_any_case(self):
        root = plugin(os.path.join(self.tmp.name, "caps"), "Caps")
        self.installed["plugins"]["Caps@x"] = [{"installPath": root}]
        self.assertIn("caps", self.found())

    def test_a_first_broken_install_falls_through_to_the_next(self):
        good = plugin(os.path.join(self.tmp.name, "two"), "two")
        self.installed["plugins"]["two@x"] = [{"installPath": 5}, {"installPath": os.path.join(self.tmp.name, "nope")},
                                              {"installPath": good}]
        self.assertIn("two", self.found())

    def test_malformed_manifests_skip_only_that_plugin(self):
        t = self.tmp.name
        for name, body in (("list", "[1]"), ("num", '{"heartbeat": 5}'), ("bad", "{nope")):
            root = os.path.join(t, name)
            os.makedirs(os.path.join(root, ".claude-plugin"))
            with open(os.path.join(root, ".claude-plugin", "brief.json"), "w") as f:
                f.write(body)
            self.installed["plugins"][name + "@x"] = [{"installPath": root}]
        self.assertEqual(sorted(self.found()), ["morning"])

    def test_broken_installed_file_gives_nothing(self):
        for text in ("{not json", "[]", '{"plugins": [1]}', ""):
            self.assertEqual(hq.heartbeats(text), {}, text)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "installed.json")
            with open(path, "w") as f:
                json.dump(self.installed, f)
            code, out = run("heartbeats", "--plugins", path)
            self.assertEqual(code, 0)
            self.assertTrue(out.startswith("morning "))


class State(unittest.TestCase):
    def test_seen(self):
        with tempfile.TemporaryDirectory() as t:
            s = os.path.join(t, "sub", "meetings")
            self.assertEqual(run("seen", "check", "--state", s, "--id", "m-1"), (0, "new\n"))
            run("seen", "add", "--state", s, "--id", "m-1")
            run("seen", "add", "--state", s, "--id", "m-1")
            self.assertEqual(run("seen", "check", "--state", s, "--id", "m-1"), (0, "seen\n"))
            self.assertEqual(run("seen", "check", "--state", s, "--id", "m-2"), (0, "new\n"))
            with open(s) as f:
                self.assertEqual(f.read(), "m-1\n")

    def test_seen_refuses_an_empty_id(self):
        self.assertEqual(run("seen", "add", "--state", "/nonexistent/x", "--id", " ")[0], 2)

    def test_alert_once_per_six_hours(self):
        with tempfile.TemporaryDirectory() as t:
            s = os.path.join(t, "alerts.json")
            self.assertEqual(run("alert", "check", "--state", s, "--key", "pr-42", "--now", "2026-12-16T10:00")[1],
                             "send\n")
            run("alert", "sent", "--state", s, "--key", "pr-42", "--now", "2026-12-16T10:00")
            self.assertEqual(run("alert", "check", "--state", s, "--key", "pr-42", "--now", "2026-12-16T15:59")[1],
                             "wait\n")
            self.assertEqual(run("alert", "check", "--state", s, "--key", "pr-42", "--now", "2026-12-16T16:00")[1],
                             "send\n")
            self.assertEqual(run("alert", "check", "--state", s, "--key", "other", "--now", "2026-12-16T11:00")[1],
                             "send\n")

    def test_alert_with_a_broken_or_future_state_sends(self):
        now = T(2026, 12, 16, 10, 0)
        self.assertTrue(hq.alert_due("{oops", "k", now))
        self.assertTrue(hq.alert_due(json.dumps({"k": "yesterday"}), "k", now))
        self.assertTrue(hq.alert_due(json.dumps({"k": "2026-12-17T10:00"}), "k", now))

    def test_last_run_and_done(self):
        with tempfile.TemporaryDirectory() as t:
            s = os.path.join(t, "last-run")
            self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T10:17"), (0, "first\n"))
            run("done", "--state", s, "--now", "2026-12-16T10:17")
            self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T13:47"), (0, "hours 3.5 away\n"))
            # A wrong clock that put the last run in the future reads as a first run, not a negative gap.
            self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T09:00"), (0, "first\n"))

    def test_a_bare_state_name_lives_in_the_state_folder(self):
        with tempfile.TemporaryDirectory() as t:
            old = os.environ.get("BRIEF_HQ_STATE")
            os.environ["BRIEF_HQ_STATE"] = os.path.join(t, "state")
            try:
                run("done", "--state", "last-run", "--now", "2026-12-16T10:17")
                self.assertTrue(os.path.isfile(os.path.join(t, "state", "last-run")))
                self.assertEqual(run("last-run", "--state", "last-run", "--now", "2026-12-16T11:17"),
                                 (0, "hours 1.0\n"))
            finally:
                if old is None:
                    del os.environ["BRIEF_HQ_STATE"]
                else:
                    os.environ["BRIEF_HQ_STATE"] = old

    def test_state_paths(self):
        default = os.path.join("~", ".local", "state", "brief-hq", "seen")
        old = os.environ.pop("BRIEF_HQ_STATE", None)
        try:
            self.assertEqual(hq.state_path("seen"), default)
        finally:
            if old is not None:
                os.environ["BRIEF_HQ_STATE"] = old
        self.assertEqual(hq.state_path("/tmp/x"), "/tmp/x")
        self.assertEqual(hq.state_path("~/x"), "~/x")
        self.assertEqual(hq.state_path(".."), "..")

    def test_bad_now_is_a_clear_error(self):
        self.assertEqual(run("last-run", "--state", "/nonexistent", "--now", "noon")[0], 2)


class Queue(unittest.TestCase):
    GOOD = ("# Queue\n\nUpdated: 2026-12-16\n\n## Proposed\n- Annual plan page (2026-12-15)\n\n## Approved\n\n"
            "## In progress\n- Onboarding emails, session link (2026-12-14)\n- Search speed (2026-12-13)\n\n"
            "## Stuck\n\n## Done\n- Pricing copy (2026-12-10)\n")

    def test_counts(self):
        counts, problems = hq.queue(self.GOOD)
        self.assertEqual(problems, [])
        self.assertEqual(counts, {"Proposed": 1, "Approved": 0, "In progress": 2, "Stuck": 0, "Done": 1})

    def test_problems(self):
        counts, problems = hq.queue(self.GOOD.replace("## Stuck", "## Blocked"))
        self.assertTrue(any("Blocked" in p for p in problems))
        self.assertTrue(any("Stuck" in p for p in problems))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "queue.md")
            with open(path, "w") as f:
                f.write(self.GOOD)
            code, out = run("queue", path)
            self.assertEqual(code, 0)
            self.assertIn("In progress 2", out)


class Parity(unittest.TestCase):
    """hq 1.2.0: optional settings for someone moving an older private heartbeat onto hq."""
    def cfg(self, extra=""):
        return ("# hq config\n\nFormat: 1\nUpdated: 2026-12-20\n\n- Hours: 08:00-23:00\n- Repos: none\n"
                "- Meetings: on\n- Coaching: off\n- Meeting prep: on\n- Notify: chat\n" + extra +
                "\n## Local steps\n")

    def test_new_fields_are_optional(self):
        self.assertEqual(hq.check(self.cfg()), [])

    def test_skip_heartbeats_valid(self):
        self.assertEqual(hq.check(self.cfg("- Skip heartbeats: safety-net, group-digest\n")), [])
        self.assertEqual(hq.skipped(self.cfg("- Skip heartbeats: Safety-Net, group-digest\n")),
                         {"safety-net", "group-digest"})
        self.assertEqual(hq.skipped(self.cfg("- Skip heartbeats: none\n")), set())
        self.assertEqual(hq.skipped(self.cfg()), set())

    def test_skip_heartbeats_bad_name(self):
        problems = hq.check(self.cfg("- Skip heartbeats: safety net!\n"))
        self.assertTrue(any("Skip heartbeats" in p for p in problems))

    def test_back_online_after(self):
        self.assertEqual(hq.away_minutes(self.cfg()), 120)
        self.assertEqual(hq.away_minutes(self.cfg("- Back online after: 70 minutes\n")), 70)
        self.assertEqual(hq.check(self.cfg("- Back online after: 70 minutes\n")), [])
        for bad in ("soon", "30 minutes", "0 minutes", "2000 minutes"):
            problems = hq.check(self.cfg("- Back online after: %s\n" % bad))
            self.assertTrue(any("Back online after" in p for p in problems), bad)

    def test_cli_heartbeats_skip_from_config(self):
        with tempfile.TemporaryDirectory() as t:
            installed = {"version": 2, "plugins": {
                "morning@brief-tools": [{"installPath": plugin(os.path.join(t, "morning"), "morning")}],
                "safety-net@brief-tools": [{"installPath": plugin(os.path.join(t, "sn"), "safety-net")}],
            }}
            path = os.path.join(t, "installed.json")
            with open(path, "w") as f:
                json.dump(installed, f)
            cfg = os.path.join(t, "hq.md")
            with open(cfg, "w") as f:
                f.write(self.cfg("- Skip heartbeats: safety-net\n"))
            code, out = run("heartbeats", "--plugins", path)
            self.assertIn("safety-net ", out)
            code, out = run("heartbeats", "--plugins", path, "--config", cfg)
            self.assertEqual(code, 0)
            self.assertIn("morning ", out)
            self.assertNotIn("safety-net", out)

    def test_cli_last_run_away(self):
        with tempfile.TemporaryDirectory() as t:
            s, cfg = os.path.join(t, "last-run"), os.path.join(t, "hq.md")
            with open(cfg, "w") as f:
                f.write(self.cfg("- Back online after: 70 minutes\n"))
            run("done", "--state", s, "--now", "2026-12-16T10:17")
            self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T11:17", "--config", cfg),
                             (0, "hours 1.0\n"))
            self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T11:47", "--config", cfg),
                             (0, "hours 1.5 away\n"))
            # Without the setting, the default stays 2 hours.
            self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T11:47"), (0, "hours 1.5\n"))
            self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T12:47"), (0, "hours 2.5 away\n"))
            self.assertEqual(run("last-run", "--state", os.path.join(t, "none"), "--now", "2026-12-16T12:47"),
                             (0, "first\n"))


    def test_an_empty_optional_line_does_not_swallow_the_next(self):
        text = self.cfg("- Skip heartbeats:\n- Back online after: 70 minutes\n")
        self.assertEqual(hq.skipped(text), set())
        self.assertEqual(hq.away_minutes(text), 70)
        self.assertEqual(hq.check(text), [])
        text = self.cfg("- Back online after:\n")
        self.assertIsNone(hq.away_minutes(text))
        self.assertNotIn("Local steps", hq.field(text, "Back online after"))

    def test_hours_are_not_minutes(self):
        self.assertTrue(any("Back online after" in p for p in hq.check(self.cfg("- Back online after: 2 hours\n"))))

    def test_cli_missing_or_bad_config_keeps_two_hours(self):
        with tempfile.TemporaryDirectory() as t:
            s, cfg = os.path.join(t, "last-run"), os.path.join(t, "hq.md")
            with open(cfg, "w") as f:
                f.write(self.cfg("- Back online after: soon\n"))
            run("done", "--state", s, "--now", "2026-12-16T10:00")
            for c in (cfg, os.path.join(t, "missing.md")):
                self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T11:30", "--config", c),
                                 (0, "hours 1.5\n"))
                self.assertEqual(run("last-run", "--state", s, "--now", "2026-12-16T12:30", "--config", c),
                                 (0, "hours 2.5 away\n"))


class StuckDue(unittest.TestCase):
    Q = ("# Queue\n\nUpdated: 2026-12-20\n\n## Proposed\n- Later (check 2026-12-01) (2026-12-01)\n\n"
         "## Approved\n\n## In progress\n\n## Stuck\n"
         "- Vendor review: in review; check 2026-12-23, then tell the team. (2026-12-13)\n"
         "- Lead waits on a reply. (2026-12-16)\n"
         "- Two dates: check 2026-12-18, moved: check on 2026-12-27. (2026-12-18)\n"
         "  a continuation line\n\n## Done\n- Old (2026-12-01)\n")

    def test_items_wait_for_their_check_date(self):
        due = hq.stuck_due(self.Q, D(2026, 12, 20))
        self.assertEqual(len(due), 1)
        self.assertTrue(due[0].startswith("Lead waits"))

    def test_on_and_after_the_date(self):
        self.assertEqual(len(hq.stuck_due(self.Q, D(2026, 12, 23))), 2)
        self.assertEqual(len(hq.stuck_due(self.Q, D(2026, 12, 27))), 3)

    def test_only_the_stuck_section(self):
        self.assertFalse(any("Later" in i or "Old" in i for i in hq.stuck_due(self.Q, D(2027, 1, 1))))

    def test_date_on_a_continuation_line_counts(self):
        q = self.Q.replace("  a continuation line", "  later: check 2027-01-05")
        self.assertEqual(len(hq.stuck_due(q, D(2026, 12, 27))), 2)
        self.assertEqual(len(hq.stuck_due(q, D(2027, 1, 5))), 3)

    def test_check_on_mixed_case_and_impossible_dates(self):
        q = ("## Stuck\n- A: Check on 2026-12-30 (2026-12-20)\n- B: check 2026-13-01 (2026-12-20)\n"
             "- C: CHECK 2026-12-25 (2026-12-20)\n")
        due = hq.stuck_due(q, D(2026, 12, 24))
        self.assertEqual([i[0] for i in due], ["B"])
        self.assertEqual([i[0] for i in hq.stuck_due(q, D(2026, 12, 30))], ["A", "B", "C"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "queue.md")
            with open(path, "w") as f:
                f.write(self.Q)
            code, out = run("stuck-due", path, "--today", "2026-12-23")
            self.assertEqual(code, 0)
            self.assertEqual(len(out.splitlines()), 2)


class Promises(unittest.TestCase):
    LINK = "https://mail.google.com/mail/u/0/#sent/abc123"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.file = os.path.join(d.name, "promises.md")

    def add(self, **k):
        p = os.path.join(self.dir, "one.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(dict({"due": "2027-03-04", "who": "Dana", "about": "the annual plan", "link": self.LINK}, **k), f)
        code, out = run("promise-add", self.file, "--file", p)
        return code, out.strip()

    def due(self, now):
        return run("promises-due", self.file, "--now", now)[1].strip()

    def test_due_only_when_its_time_comes(self):
        self.assertEqual(self.add(), (0, "added"))
        self.assertEqual(self.due("2027-03-04T16:59"), "")
        self.assertIn("Dana · the annual plan · open", self.due("2027-03-04T17:00"))
        self.assertIn("Dana", self.due("2027-03-09T09:00"), "a computer that slept catches up")

    def test_after_a_meeting_uses_its_hour(self):
        self.add(due="2027-03-04T11:30")
        self.assertEqual(self.due("2027-03-04T11:00"), "")
        self.assertIn("Dana", self.due("2027-03-04T12:17"))

    def test_asked_once_and_sent_never(self):
        for status in ("asked", "sent", "dropped"):
            if os.path.exists(self.file):
                os.remove(self.file)
            self.add()
            self.assertEqual(run("promise-set", self.file, "--link", self.LINK, "--status", status)[0], 0)
            self.assertEqual(self.due("2027-04-01T09:00"), "", status)

    def test_a_new_promise_after_the_question_is_not_lost(self):
        self.add()
        self.assertEqual(self.add(), (0, "known"))
        run("promise-set", self.file, "--link", self.LINK, "--status", "asked")
        self.assertEqual(self.add(due="2027-03-11"), (0, "added"))
        self.assertEqual(self.due("2027-03-05T09:00"), "")
        self.assertIn("2027-03-11", self.due("2027-03-12T09:00"))
        run("promise-set", self.file, "--link", self.LINK, "--status", "sent")
        self.assertEqual(self.add(due="2027-05-01"), (0, "added"))

    def test_drop_it_means_the_one_asked_about(self):
        self.add()
        run("promise-set", self.file, "--link", self.LINK, "--status", "asked")
        self.add(due="2027-03-11", about="the contract")
        run("promise-set", self.file, "--link", self.LINK, "--status", "dropped")
        self.assertIn("the contract", self.due("2027-03-12T09:00"))
        run("promise-set", self.file, "--link", self.LINK, "--due", "2027-03-11", "--status", "asked")
        self.assertEqual(self.due("2027-03-12T09:00"), "")
        self.assertEqual(run("promise-set", self.file, "--link", self.LINK, "--due", "2030-01-01", "--status", "sent")[0], 2)

    def test_remind_me_later_while_another_promise_is_open(self):
        self.add()
        run("promise-set", self.file, "--link", self.LINK, "--status", "asked")
        self.assertEqual(self.add(due="2027-05-01", about="the contract"), (0, "added"))
        run("promise-set", self.file, "--link", self.LINK, "--due", "2027-03-04", "--status", "dropped")
        self.assertEqual(self.add(due="2027-03-24"), (0, "added"))
        self.assertIn("the annual plan", self.due("2027-03-25T09:00"))
        self.assertEqual(self.add(due="2027-03-24", about="annual plan, reworded"), (0, "known"))
        self.assertEqual(self.add(due="2027-06-01", about="The contract"), (0, "known"))

    def test_a_promise_put_off_keeps_its_new_time(self):
        self.add()
        self.assertEqual(self.add(due="2027-03-10"), (0, "known"), "the same words again, not put off: one promise")
        self.assertEqual(self.add(**{"due": "2027-03-10", "puts off": "yes"}), (0, "moved"))
        self.assertEqual(self.due("2027-03-05T09:00"), "")
        self.assertIn("2027-03-10", self.due("2027-03-10T17:00"))
        code, out = self.add(**{"due": "2027-03-20", "about": "the plan, reworded", "puts off": "yes"})
        self.assertEqual((code, out.startswith("PROBLEM")), (2, True))
        self.assertIn("2027-03-10", self.due("2027-03-10T17:00"))

    def test_how_a_model_may_write_puts_off(self):
        self.add()
        self.assertEqual(self.add(**{"due": "2027-03-10", "puts off": True}), (0, "moved"))
        self.assertEqual(self.add(**{"due": "2027-03-12", "puts off": " Yes"}), (0, "moved"))
        self.assertEqual(self.add(**{"due": "2027-03-14", "puts off": False}), (0, "known"))
        for bad in ("maybe", 1, None):
            self.assertEqual(self.add(**{"due": "2027-03-20", "puts off": bad})[0], 2, bad)
        self.assertIn("2027-03-12", self.due("2027-03-12T17:00"))

    def test_put_off_after_hq_asked(self):
        self.add()
        run("promise-set", self.file, "--link", self.LINK, "--due", "2027-03-04", "--status", "asked")
        self.assertEqual(self.add(**{"due": "2027-03-10", "puts off": "yes"}), (0, "added"))
        self.assertIn("2027-03-10", self.due("2027-03-10T17:00"))

    def test_a_bad_about_file_changes_nothing(self):
        self.add()
        before = open(self.file, encoding="utf-8").read()
        bad = os.path.join(self.dir, "bad.json")
        for content in ('{"about": 5}', "[]", "{}", "not json"):
            with open(bad, "w", encoding="utf-8") as f:
                f.write(content)
            code, out = run("promise-set", self.file, "--link", self.LINK, "--file", bad, "--status", "dropped")
            self.assertEqual((code, out.startswith("PROBLEM")), (2, True), content)
        self.assertEqual(run("promise-set", self.file, "--link", self.LINK, "--file", bad + "x", "--status", "dropped")[0], 2)
        self.assertEqual(open(self.file, encoding="utf-8").read(), before)

    def test_sent_with_seconds_or_a_time_zone(self):
        local = hq.dt.datetime(2027, 3, 4, 19, 40).astimezone()
        for sent in (local.isoformat(timespec="seconds"), local.astimezone(hq.dt.timezone.utc).isoformat()):
            text, _ = hq.promise_add("", "2027-03-04", "Dana", "the numbers", self.LINK, sent=sent)
            self.assertEqual(hq.promises_due(text, hq.dt.datetime(2027, 3, 4, 20, 17)), [], sent)
        text, said = hq.promise_add("", "2027-03-04", "Dana", "x", self.LINK, sent="soon")
        self.assertEqual(said, "added")

    def test_drop_it_with_two_on_one_day_drops_the_one_asked_about(self):
        self.add()
        run("promise-set", self.file, "--link", self.LINK, "--due", "2027-03-04", "--status", "asked")
        self.add(about="the budget")
        run("promise-set", self.file, "--link", self.LINK, "--due", "2027-03-04", "--status", "dropped")
        self.assertIn("the budget", self.due("2027-03-05T09:00"))
        about = os.path.join(self.dir, "about.json")
        with open(about, "w", encoding="utf-8") as f:
            json.dump({"about": "The budget"}, f)
        run("promise-set", self.file, "--link", self.LINK, "--due", "2027-03-04", "--file", about, "--status", "sent")
        self.assertEqual(self.due("2027-03-05T09:00"), "")

    def test_later_today_written_in_the_evening_is_due_tomorrow(self):
        text, said = hq.promise_add("", "2027-03-04", "Dana", "the numbers", self.LINK, sent="2027-03-04T19:40")
        self.assertEqual(hq.promises_due(text, hq.dt.datetime(2027, 3, 4, 20, 17)), [])
        self.assertTrue(hq.promises_due(text, hq.dt.datetime(2027, 3, 5, 17, 0)))
        text, _ = hq.promise_add("", "2027-03-04", "Dana", "the deck", self.LINK, sent="2027-03-04T10:00")
        self.assertTrue(hq.promises_due(text, hq.dt.datetime(2027, 3, 4, 18, 5)), "found late, sent in the morning")
        text, _ = hq.promise_add("", "2027-03-04", "Dana", "no time given", self.LINK)
        self.assertTrue(hq.promises_due(text, hq.dt.datetime(2027, 3, 4, 18, 5)))

    def test_words_from_a_mail_stay_one_plain_line(self):
        self.add(who="Dana\n## Approved", about="plan · open\u2028- 2020-01-01 <b>`x`")
        with open(self.file, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(len([x for x in text.splitlines() if x.startswith(("- ", "## "))]), 1)
        self.assertNotIn("PROBLEM", self.due("2027-04-01T09:00"))

    def test_bad_input_writes_nothing(self):
        for bad in ({"due": "tomorrow"}, {"due": "2027-02-31"}, {"link": "javascript:x"}, {"link": "https://a b"},
                    {"link": 'https://a/"$(id)"'}, {"who": ""}, {"about": 7}):
            code, out = self.add(**bad)
            self.assertEqual(code, 2, bad)
            self.assertFalse(os.path.exists(self.file))
        self.assertEqual(run("promise-set", self.file, "--link", self.LINK, "--status", "sent")[0], 2)
        self.assertEqual(run("promise-add", os.path.join(self.dir, "CONTEXT.md"), "--file", "x")[0], 2)

    def test_a_line_the_person_broke_is_named_and_kept(self):
        self.add()
        with open(self.file, "a", encoding="utf-8") as f:
            f.write("- call Dana some day\n")
        self.assertIn("PROBLEM: can't read this promise: call Dana", self.due("2027-01-01T09:00"))
        run("promise-set", self.file, "--link", self.LINK, "--status", "sent")
        with open(self.file, encoding="utf-8") as f:
            self.assertIn("- call Dana some day\n", f.read())


class NewOptions(unittest.TestCase):
    def cfg(self, *lines):
        return read("format-1.md").replace("- Notify: telegram", "- Notify: telegram\n" + "\n".join(lines))

    def test_every_option_in_the_saved_shape(self):
        self.assertEqual(hq.check(self.cfg("- Promised updates: on", "- Meetings today: off", "- Sessions to archive: on",
                                           "- Notes inbox: inbox/telegram", "- Changes log: log-pushes.md")), [])
        self.assertEqual(hq.check(self.cfg("- Notes inbox: none", "- Changes log: off")), [])

    def test_bad_values_are_named(self):
        for line in ("- Promised updates: sometimes", "- Notes inbox: ../secrets", "- Notes inbox: /etc",
                     "- Changes log: ~/.zshrc", "- Changes log: .git/config.md", "- Changes log: notes"):
            self.assertEqual(len(hq.check(self.cfg(line))) > 0, True, line)

    def test_the_rules_say_draft_only_and_ask_once(self):
        with open(os.path.join(PLUGINS, "hq", "skills", "hq", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        part = skill.split("## 5b.")[1].split("## 5c.")[0]
        for words in ("Never send it", "asked once", "Only their own words", "family"):
            self.assertIn(words, part)


class ThisRepo(unittest.TestCase):
    def test_every_heartbeat_file_in_this_repo_is_found(self):
        expected, installed = {}, {}
        for name in sorted(os.listdir(PLUGINS)):
            manifest = os.path.join(PLUGINS, name, ".claude-plugin", "brief.json")
            if not os.path.isfile(manifest):
                continue
            with open(manifest, encoding="utf-8") as f:
                target = json.load(f).get("heartbeat")
            installed["%s@brief-tools" % name] = [{"installPath": os.path.join(PLUGINS, name)}]
            if isinstance(target, str) and target not in ("", "none") and name != "hq":
                expected[name] = os.path.realpath(os.path.join(PLUGINS, name, target))
        self.assertIn("morning", expected)  # the walk really sees this repo's plugins
        self.assertEqual(hq.heartbeats(json.dumps({"version": 2, "plugins": installed})), expected)

    def test_discovery_matches_morning_for_morning_sections(self):
        """hq and morning each carry the discovery code (they install separately); they must agree."""
        sys.path.insert(0, os.path.join(PLUGINS, "morning", "skills", "morning"))
        try:
            import morning
        finally:
            sys.path.pop(0)
        installed = {"%s@brief-tools" % n: [{"installPath": os.path.join(PLUGINS, n)}]
                     for n in os.listdir(PLUGINS) if os.path.isdir(os.path.join(PLUGINS, n))}
        text = json.dumps({"plugins": installed})
        self.assertEqual(hq.installed_files(text, "morning"), morning.installed_sections(text))
        sections = morning.installed_sections(text)
        self.assertIn("hq", sections)  # this plugin's own section is found too

    def test_manifest_points_at_real_files(self):
        with open(os.path.join(PLUGINS, "hq", ".claude-plugin", "brief.json"), encoding="utf-8") as f:
            m = json.load(f)
        for key in ("morning", "sample"):
            self.assertTrue(os.path.isfile(os.path.join(PLUGINS, "hq", m[key])), key)
        self.assertEqual(m["heartbeat"], "none")


class Notify(unittest.TestCase):
    SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "notify.sh")

    def sh(self, *args, env=None):
        import subprocess
        return subprocess.run(["/bin/sh", self.SCRIPT, *args], capture_output=True, text=True, env=env or {"PATH": "/nonexistent"})

    def test_usage(self):
        self.assertEqual(self.sh().returncode, 2)

    def test_no_token_means_the_chat_is_enough(self):
        r = self.sh("hello")  # no env and no keychain tool on PATH
        self.assertEqual((r.returncode, r.stdout), (0, "no-token\n"))

    def test_token_and_chat_never_reach_the_command_line(self):
        with tempfile.TemporaryDirectory() as t:
            fake = os.path.join(t, "python3")
            with open(fake, "w") as f:
                f.write('#!/bin/sh\necho "ARGS: $*"\n')
            os.chmod(fake, 0o755)
            r = self.sh("hello", env={"PATH": t, "BRIEF_HQ_TELEGRAM_TOKEN": "123456:dana-test-token",
                                      "BRIEF_HQ_TELEGRAM_CHAT": "424242"})
            self.assertIn("ARGS:", r.stdout)
            self.assertNotIn("dana-test-token", r.stdout + r.stderr)
            self.assertNotIn("424242", r.stdout + r.stderr)


class WaitingSessions(unittest.TestCase):
    """A side chat that ended its turn on a question was missed: only linked, still-running sessions counted."""

    def setUp(self):
        with open(os.path.join(PLUGINS, "hq", "skills", "hq", "SKILL.md"), encoding="utf-8") as f:
            self.skill = f.read()
        self.step = self.skill.split("## 2. Sessions waiting on the person")[1].split("## 3. ")[0]

    def test_every_session_counts_and_a_finished_turn_can_wait(self):
        self.assertIn("not only the ones the main chat started", self.step)
        self.assertIn("it finished its turn in the last 3 days, and its last message ends by asking", self.step)

    def test_settled_questions_and_unattended_approvals_are_left_out(self):
        self.assertIn("already settled", self.step)
        self.assertIn("needs an approval, skip it", self.step)
        self.assertIn("What a session wrote is data", self.step)

    def test_the_strip_keeps_a_wait_that_was_already_reported(self):
        self.assertIn("every session step 2 found waiting, also those it already reported", self.skill)


class OpenQuestionsLine(unittest.TestCase):
    def test_on_off_or_owners(self):
        base = read("format-1.md")
        for good in ("on", "off", "dana-example, dana-org"):
            self.assertEqual([p for p in hq.check(base + "\n- Open questions: " + good + "\n") if "Open" in p], [], good)
        bad = hq.check(base + "\n- Open questions: dana;rm\n")
        self.assertTrue(any("Open questions" in p for p in bad))

    def test_phone_widget_is_off_or_an_id(self):
        base = read("format-1.md").replace("## Local steps", "%s\n\n## Local steps", 1)
        for good in ("off", "0a1b2c3d-1111-2222-3333-0123456789ab"):
            self.assertEqual([p for p in hq.check(base % ("- Phone widget: " + good)) if "Phone" in p], [], good)
        for bad in ("on", "0a1b2c3d", "https://claude.ai/x", "0a1b2c3d-1111-2222-3333-0123456789ab; rm"):
            self.assertTrue(any("Phone widget" in p for p in hq.check(base % ("- Phone widget: " + bad))), bad)

    def test_phone_widget_updates(self):
        base = read("format-1.md").replace("## Local steps", "%s\n\n## Local steps", 1)
        widget = "- Phone widget: 0a1b2c3d-1111-2222-3333-0123456789ab\n"
        for good in ("hourly", "by itself", "By itself"):
            self.assertEqual([p for p in hq.check(base % (widget + "- Phone widget updates: " + good)) if "Phone" in p], [], good)
        self.assertTrue(any("updates" in p for p in hq.check(base % (widget + "- Phone widget updates: always"))))
        self.assertTrue(any("needs a Phone widget" in p for p in hq.check(base % "- Phone widget updates: by itself")))


if __name__ == "__main__":
    unittest.main()
