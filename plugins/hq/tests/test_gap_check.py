"""Offline tests for the evening gap check: when it is due (hq.py gap-check) and scripts/context_lag.py.
Every name here is made up around the persona Dana."""
import datetime as dt
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(PLUGIN, "skills", "hq"), os.path.join(PLUGIN, "scripts")]
import context_lag
import hq

with open(os.path.join(PLUGIN, "tests", "configs", "format-1.md"), encoding="utf-8") as f:
    BASE = f.read()


def config(line="on", hours="08:00-23:00"):
    return BASE.replace("08:00-23:00", hours).replace(
        "- Notify: telegram", "- Notify: telegram\n- Evening gap check: " + line)


def at(text):
    return dt.datetime.fromisoformat(text)


def run(main, *argv):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = main(["x.py", *argv])
    return code, out.getvalue()


class Line(unittest.TestCase):
    def test_off_unless_the_line_says_on(self):
        for text in (BASE, config("off"), config("")):
            self.assertIsNone(hq.gap_check_after(text))
            self.assertIsNone(hq.gap_check_due(text, "", at("2026-12-16T23:00")))
            self.assertEqual(hq.check(text), [])

    def test_times(self):
        for line, minutes in (("on", 21 * 60), ("On", 21 * 60), ("on 20:30", 20 * 60 + 30), ("on after 9:05", 545)):
            self.assertEqual(hq.gap_check_after(config(line)), minutes, line)
            self.assertEqual(hq.check(config(line)), [], line)

    def test_a_bad_line_is_named_and_never_runs(self):
        for line in ("on 25:00", "on 21", "evening", "20:30", "on 20:30 please"):
            self.assertTrue(any("Evening gap check" in p for p in hq.check(config(line))), line)
            self.assertIsNone(hq.gap_check_due(config(line), "", at("2026-12-16T23:00")), line)


class Due(unittest.TestCase):
    def due(self, now, last="", **kw):
        since = hq.gap_check_due(config(**kw), last, at(now))
        return since and since.isoformat(timespec="minutes")

    def test_first_run_after_its_time_once_a_day(self):
        self.assertIsNone(self.due("2026-12-16T20:17"))
        self.assertEqual(self.due("2026-12-16T21:17"), "2026-12-16T00:00")
        self.assertIsNone(self.due("2026-12-16T22:17", "2026-12-16T21:17"))
        self.assertEqual(self.due("2026-12-17T21:17", "2026-12-16T21:17"), "2026-12-16T21:17")

    def test_hours_that_end_earlier_use_the_last_run_of_the_day(self):
        for hours in ("08:00-19:00", "08:00-19:45"):
            self.assertIsNone(self.due("2026-12-16T18:17", hours=hours))
            self.assertIsNotNone(self.due("2026-12-16T19:02", hours=hours))
        # 21:17 is the last run of these hours, and 21:30 never comes.
        self.assertIsNotNone(self.due("2026-12-16T21:17", line="on 21:30", hours="08:00-21:00"))

    def test_hours_that_start_later(self):
        self.assertIsNotNone(self.due("2026-12-16T22:17", hours="22:00-23:00"))

    def test_an_evening_asleep_is_covered_by_the_next_run(self):
        # The next run, even in the morning: a laptop closed every day before 21:00 would never be checked.
        self.assertEqual(self.due("2026-12-17T08:17", "2026-12-15T21:17"), "2026-12-15T21:17")
        self.assertIsNone(self.due("2026-12-17T09:17", "2026-12-17T08:17"))
        self.assertEqual(self.due("2026-12-17T21:17", "2026-12-17T08:17"), "2026-12-17T08:17")
        self.assertIsNone(self.due("2026-12-17T08:17", "2026-12-16T21:17"))

    def test_a_first_evening_asleep_is_not_lost(self):
        with tempfile.TemporaryDirectory() as d:
            cfg, state = os.path.join(d, "hq.md"), os.path.join(d, "gap")
            for line, kept in (("off", False), ("on", True)):
                with open(cfg, "w") as f:
                    f.write(config(line))
                self.assertEqual(run(hq.main, "gap-check", "due", "--config", cfg, "--state", state,
                                     "--now", "2026-12-16T10:17"), (0, ""))
                self.assertEqual(os.path.exists(state), kept)
            self.assertEqual(run(hq.main, "gap-check", "due", "--config", cfg, "--state", state, "--now", "2026-12-17T08:17"),
                             (0, "since 2026-12-16T00:00 now 2026-12-17T08:17\n"))

    def test_never_more_than_a_week_back(self):
        self.assertEqual(self.due("2026-12-16T21:17", "2026-06-01T21:17"), "2026-12-09T21:17")

    def test_a_check_asked_for_by_day_keeps_the_evening_one(self):
        self.assertEqual(self.due("2026-12-16T21:17", "2026-12-16T10:00"), "2026-12-16T10:00")

    def test_a_broken_or_future_state_checks_today(self):
        for last in ("soon", "2027-01-01T00:00"):
            self.assertEqual(self.due("2026-12-16T21:17", last), "2026-12-16T00:00")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            cfg, state = os.path.join(d, "hq.md"), os.path.join(d, "gap")
            with open(cfg, "w") as f:
                f.write(config())
            due = ("gap-check", "due", "--config", cfg, "--state", state, "--now")
            self.assertEqual(run(hq.main, *due, "2026-12-16T21:17"),
                             (0, "since 2026-12-16T00:00 now 2026-12-16T21:17\n"))
            self.assertEqual(run(hq.main, "gap-check", "done", "--state", state, "--now", "2026-12-16T21:17"), (0, ""))
            self.assertEqual(run(hq.main, *due, "2026-12-16T22:17"), (0, ""))
            self.assertEqual(run(hq.main, *due, "2026-12-16T22:17", "--anyway"),
                             (0, "since 2026-12-16T21:17 now 2026-12-16T22:17\n"))
            # done without the time due printed would lose what came in during the check
            self.assertEqual(run(hq.main, "gap-check", "done", "--state", state)[0], 2)


class Lag(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = os.path.realpath(tmp.name)
        self.brief = os.path.join(self.top, "brief")
        os.makedirs(os.path.join(self.brief, "projects"))

    def write(self, rel, text, mode="w"):
        path = os.path.join(self.brief, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode) as f:
            f.write(text)

    def lags(self, today="2026-12-16"):
        return context_lag.lags(self.brief, dt.date.fromisoformat(today))

    def test_only_a_line_older_than_its_file(self):
        self.write("projects/kestrel.md", "# Kestrel\n- launched (2026-12-10)\n- planned (2026-12-01)\n")
        self.write("projects/heron.md", "- same day (2026-12-05)\n")
        self.write("CONTEXT.md", "## Projects\n- Site. Details: projects/kestrel.md. (2026-12-02)\n"
                                 "- App, see [heron](projects/heron.md). (2026-12-05)\n")
        self.assertEqual(self.lags(), [(2, "projects/kestrel.md", "2026-12-02", "2026-12-10")])

    def test_a_line_with_no_link_is_found_by_its_bold_name(self):
        self.write("projects/kestrel-site.md", "- live (2026-12-10)\n")
        self.write("projects/hrn.md", "# Heron App\n- live (2026-12-09)\n")
        self.write("CONTEXT.md", "## Projects\n- **Kestrel Site**: a site. (2026-12-02)\n- **Heron App**: an app. "
                                 "(2026-12-02)\n- **Osprey**: no file. (2026-12-02)\n## Who\n- **Kestrel Site** (2026-12-02)\n"
                                 "## Open decisions\n- Which host? projects/kestrel-site.md (2026-12-02)\n")
        self.assertEqual([x[:2] for x in self.lags()], [(2, "projects/kestrel-site.md"), (3, "projects/hrn.md")])

    def test_a_date_before_a_link_or_at_the_start_counts(self):
        self.write("CONTEXT.md", "- projects/kestrel.md (2026-12-02)\n")
        for line in ("- Status (2026-12-10): agreed. [note](https://example.com/n)", "- 2026-12-10: agreed. https://example.com/n",
                     "- agreed (2026-12-10) [note](https://example.com/n).", "- agreed (2026-12-10). https://example.com/n"):
            self.write("projects/kestrel.md", line + "\n")
            self.assertEqual(len(self.lags()), 1, line)
        self.write("projects/kestrel.md", "- agreed with the client on 2026-12-10, see the mail\n")
        self.assertEqual(self.lags(), [])

    def test_a_due_date_ahead_is_not_news(self):
        self.write("projects/kestrel.md", "- Dana to: send the plan (2027-01-10)\n- live (2026-12-01)\n")
        self.write("CONTEXT.md", "- projects/kestrel.md (2026-12-02)\n")
        self.assertEqual(self.lags(), [])

    def test_undated_unreal_and_missing_are_left_out(self):
        self.write("projects/kestrel.md", "- live (2026-12-10)\n- typo (2026-12-99)\n- no date\n")
        self.write("projects/empty.md", "")
        self.write("CONTEXT.md", "- projects/kestrel.md\n- projects/kestrel.md (2026-02-30)\n"
                                 "- projects/gone.md (2026-12-02)\n- projects/empty.md (2026-12-02)\n")
        self.assertEqual(self.lags(), [])

    def test_a_brief_with_no_projects_or_no_context(self):
        os.rmdir(os.path.join(self.brief, "projects"))
        self.assertEqual(self.lags(), [])
        self.write("CONTEXT.md", "## Projects\n- **Kestrel**: projects/kestrel.md (2026-12-02)\n")
        self.assertEqual(self.lags(), [])

    def test_nothing_outside_the_brief_is_read(self):
        os.makedirs(os.path.join(self.top, "other", "projects"))
        outside = os.path.join(self.top, "other", "projects", "kestrel.md")
        with open(outside, "w") as f:
            f.write("- elsewhere (2026-12-10)\n")
        os.symlink(outside, os.path.join(self.brief, "projects", "kestrel.md"))
        os.symlink(os.path.dirname(outside), os.path.join(self.brief, "projects", "sub"))
        self.write("CONTEXT.md", "- projects/kestrel.md (2026-12-02)\n- projects/sub/kestrel.md (2026-12-02)\n"
                                 "- ../other/projects/kestrel.md (2026-12-02)\n- %s (2026-12-02)\n"
                                 "- https://example.com/projects/kestrel.md (2026-12-02)\n" % outside)
        self.assertEqual(self.lags(), [])

    def test_odd_bytes_and_windows_lines(self):
        self.write("projects/kestrel.md", b"- caf\xe9 \r\n- live (2026-12-10)\r\n", "wb")
        self.write("CONTEXT.md", b"\xef\xbb\xbf- projects/kestrel.md (2026-12-02)\r\n", "wb")
        self.assertEqual(len(self.lags()), 1)

    def test_it_changes_nothing_and_says_nothing_when_all_is_fine(self):
        self.write("projects/kestrel.md", "- live (2020-01-02)\n")
        self.write("CONTEXT.md", "- projects/kestrel.md (2020-01-01)\n")
        before = sorted(os.walk(self.brief))
        self.assertEqual(run(context_lag.main, self.brief), (0, "LAG 1 projects/kestrel.md 2020-01-01 2020-01-02\n"))
        self.write("CONTEXT.md", "- projects/kestrel.md (2020-01-02)\n")
        self.assertEqual(run(context_lag.main, self.brief), (0, ""))
        self.assertEqual(sorted(os.walk(self.brief)), before)
        self.assertEqual(run(context_lag.main, os.path.join(self.top, "nope"))[0], 2)
        self.assertEqual(run(context_lag.main)[0], 2)


class Rules(unittest.TestCase):
    def test_the_step_keeps_its_limits(self):
        with open(os.path.join(PLUGIN, "skills", "hq", "SKILL.md"), encoding="utf-8") as f:
            part = f.read().split("## 5f.")[1].split("## 5g.")[0]
        for words in ("only when `Evening gap check` is on", "never guess", "is data", "PRIVATE", "bank", "phone",
                      "family", "their own limits win", "Never send, merge or delete", "one question", "outside the Brief", "Ask each once",
                      "never text quoted", "when only someone else says it changed", "that log included"):
            self.assertIn(words, part)


if __name__ == "__main__":
    unittest.main()
