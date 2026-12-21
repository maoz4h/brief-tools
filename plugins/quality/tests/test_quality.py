"""Offline tests for quality.py: python3 -m unittest discover tests
Every config here is the made-up persona Dana."""
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGINS = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "quality"))
import quality as q

CONFIGS = os.path.join(HERE, "configs")
D = dt.date


def read(name):
    with open(os.path.join(CONFIGS, name), encoding="utf-8") as f:
        return f.read()


CFG = read("format-1.md")


def run(*argv, stdin=""):
    out = io.StringIO()
    with redirect_stdout(out):
        code = q.main(["quality.py", *argv], stdin=io.StringIO(stdin))
    return code, out.getvalue()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


class Config(unittest.TestCase):
    def test_saved_current_format_is_valid(self):
        self.assertIn("format-%d.md" % q.CURRENT_FORMAT, os.listdir(CONFIGS))
        self.assertEqual(q.check(CFG), [])

    def test_missing_fields_are_named(self):
        problems = q.check("Format: 1\nUpdated: 2026-12-17\n")
        for key in q.REQUIRED:
            self.assertTrue(any("'- %s:'" % key in p for p in problems), key)
        self.assertTrue(any("Local checks" in p for p in problems))

    def test_old_or_missing_format(self):
        self.assertTrue(any("Format is 0" in p for p in q.check(CFG.replace("Format: 1", ""))))
        self.assertTrue(any("Format is 2" in p for p in q.check(CFG.replace("Format: 1", "Format: 2"))))

    def test_no_updated_line(self):
        self.assertTrue(any("Updated" in p for p in q.check(CFG.replace("Updated: 2026-12-17", "Updated: soon"))))

    def test_bad_schedules_are_named(self):
        for bad in ("sundays", "weekly", "weekly someday", "monthly 31", "monthly 0", "monthly first",
                    "monthly second sunday", "every week", "weekly su", "on", "monthly 1st"):
            problems = q.check(CFG.replace("- Coverage: weekly sunday", "- Coverage: " + bad))
            self.assertTrue(any(p.startswith("Coverage must be") for p in problems), bad)

    def test_good_schedules(self):
        for good in ("off", "daily", "weekly sun", "Weekly Sunday", "monthly first mon", "monthly 1", "monthly 28"):
            self.assertEqual(q.check(CFG.replace("- Coverage: weekly sunday", "- Coverage: " + good)), [], good)

    def test_results_must_stay_under_docs(self):
        for bad in ("/etc", "../docs", "docs/../config", "config", "docs/./x", "docs/..x", "~/docs", "docs\\x",
                    "documents", "docs/a b"):
            problems = q.check(CFG.replace("- Results: docs/quality", "- Results: " + bad))
            self.assertTrue(any("Results" in p for p in problems), bad)
        for good in ("docs", "docs/quality", "docs/quality/"):
            self.assertEqual(q.check(CFG.replace("- Results: docs/quality", "- Results: " + good)), [], good)

    def test_bad_values_are_named(self):
        text = (CFG.replace("dana-example/kestrel-app", "kestrel app")
                .replace("- Repo owners: dana-example", "- Repo owners: dana@example.com")
                .replace("- Blind sample size: 5", "- Blind sample size: 0"))
        problems = q.check(text)
        for word in ("Repos:", "Repo owners", "Blind sample size"):
            self.assertTrue(any(word in p for p in problems), word)

    def test_sample_size_bounds(self):
        for bad in ("21", "-1", "five", "5.5", "100"):
            self.assertTrue(q.check(CFG.replace("size: 5", "size: " + bad)), bad)
        for good in ("1", "20"):
            self.assertEqual(q.check(CFG.replace("size: 5", "size: " + good)), [], good)

    def test_repos_none_is_fine(self):
        text = (CFG.replace("dana-example/kestrel-site, dana-example/kestrel-app", "none")
                .replace("- Repo owners: dana-example", "- Repo owners: none"))
        self.assertEqual(q.check(text), [])

    def test_skip_repos_need_owner_repo_and_a_reason(self):
        text = CFG + "\n"
        text = text.replace("## Local checks", "- not-a-repo: old\n- dana-example/bare\n\n## Local checks")
        problems = q.check(text)
        self.assertTrue(any("not-a-repo" in p for p in problems))
        self.assertTrue(any("bare" in p and "reason" in p for p in problems))

    def test_local_checks(self):
        self.assertEqual(q.local_checks(CFG), [
            ("local-launch-board-dates", "Launch board dates", ("weekly", 4)),
            ("local-pricing-page-copy", "Pricing page copy", ("monthly-day", 15)),
        ])

    def test_a_local_check_with_no_when_is_weekly_on_sunday(self):
        text = CFG + "\n### Team page\n- Read: the team page.\n"
        self.assertIn(("local-team-page", "Team page", ("weekly", 6)), q.local_checks(text))
        self.assertEqual(q.check(text), [])

    def test_bad_local_checks_are_named(self):
        for extra, word in (("\n### Launch board dates\n", "twice"), ("\n### !!!\n", "title"),
                            ("\n### Odd\n- When: fortnightly\n", "Odd")):
            self.assertTrue(any(word in p for p in q.check(CFG + extra)), extra)

    def test_a_local_check_cannot_take_a_built_in_id(self):
        # "local-" is always added, so a local check never writes over a built-in check's results.
        text = CFG + "\n### Coverage\n- When: daily\n"
        self.assertEqual(q.check(text), [])
        self.assertIn("local-coverage", [c for c, _, _ in q.all_checks(text)])

    def test_a_secret_in_the_config_is_refused(self):
        # Fake values are built at run time, so the repo's own secret scanner never sees a key-shaped string.
        fake = "x" * 24
        for line in ("- token: " + fake[:16], "- GitHub: " + "ghp" + "_" + fake + "0123456789ab",
                     "- key: " + "sk" + "-" + fake, "- api_key" + "=" + fake[:12]):
            self.assertTrue(any("secret" in p for p in q.check(CFG + "\n" + line + "\n")), line)

    def test_naming_where_a_secret_lives_is_fine(self):
        self.assertEqual(q.check(CFG + "\nThe GitHub token stays in gh's own login.\n"), [])

    def test_cli_check_config(self):
        with tempfile.TemporaryDirectory() as t:
            path = write(os.path.join(t, "quality.md"), CFG)
            self.assertEqual(run("check-config", path), (0, "OK\n"))
            code, out = run("check-config", os.path.join(t, "missing.md"))
            self.assertEqual(code, 1)
            self.assertIn("PROBLEM", out)


class Slot(unittest.TestCase):
    # 2026-12-17 is a Thursday; 2026-12-13 a Sunday; 2026-12-06 the first Sunday of December.
    def test_weekly(self):
        self.assertEqual(q.slot(("weekly", 6), D(2026, 12, 17)), D(2026, 12, 13))
        self.assertEqual(q.slot(("weekly", 6), D(2026, 12, 13)), D(2026, 12, 13))
        self.assertEqual(q.slot(("weekly", 3), D(2026, 12, 17)), D(2026, 12, 17))

    def test_weekly_across_a_year(self):
        self.assertEqual(q.slot(("weekly", 6), D(2027, 1, 2)), D(2026, 12, 27))

    def test_monthly_first(self):
        self.assertEqual(q.slot(("monthly-first", 6), D(2026, 12, 17)), D(2026, 12, 6))
        self.assertEqual(q.slot(("monthly-first", 6), D(2026, 12, 6)), D(2026, 12, 6))
        # Before this month's first Sunday: last month's.
        self.assertEqual(q.slot(("monthly-first", 6), D(2026, 12, 5)), D(2026, 11, 1))
        self.assertEqual(q.slot(("monthly-first", 0), D(2027, 1, 3)), D(2026, 12, 7))

    def test_monthly_day(self):
        self.assertEqual(q.slot(("monthly-day", 15), D(2026, 12, 17)), D(2026, 12, 15))
        self.assertEqual(q.slot(("monthly-day", 15), D(2026, 12, 14)), D(2026, 11, 15))
        self.assertEqual(q.slot(("monthly-day", 28), D(2027, 3, 1)), D(2027, 2, 28))
        self.assertEqual(q.slot(("monthly-day", 20), D(2027, 1, 5)), D(2026, 12, 20))

    def test_off_daily_and_unreadable(self):
        self.assertIsNone(q.slot(("off",), D(2026, 12, 17)))
        self.assertIsNone(q.slot(None, D(2026, 12, 17)))
        self.assertEqual(q.slot(("daily",), D(2026, 12, 17)), D(2026, 12, 17))

    def test_every_day_of_a_year_gives_a_slot_on_or_before_it(self):
        day = D(2026, 1, 1)
        for _ in range(400):
            for s in (("weekly", 2), ("monthly-first", 4), ("monthly-day", 28), ("monthly-day", 1)):
                got = q.slot(s, day)
                self.assertLessEqual(got, day)
                self.assertLess((day - got).days, 40)
            day += dt.timedelta(days=1)


class Due(unittest.TestCase):
    def ids(self, today, state=None, text=CFG):
        return [c for c, _, _, _ in q.due(text, json.dumps(state or {}), today)]

    def test_first_run_everything_with_a_slot_is_due(self):
        self.assertEqual(self.ids(D(2026, 12, 17)), [
            "weekly-check", "blind-sample", "coverage", "alignment", "whats-new",
            "local-launch-board-dates", "local-pricing-page-copy"])

    def test_ran_since_the_slot_is_not_due(self):
        state = {"weekly-check": "2026-12-13", "blind-sample": "2026-12-14", "coverage": "2026-12-12",
                 "alignment": "2026-12-06", "whats-new": "2026-12-14", "local-launch-board-dates": "2026-12-11",
                 "local-pricing-page-copy": "2026-12-15"}
        self.assertEqual(self.ids(D(2026, 12, 17), state), ["coverage"])

    def test_a_missed_sunday_catches_up_later_in_the_week_with_how_late(self):
        got = q.due(CFG, json.dumps({"weekly-check": "2026-12-06"}), D(2026, 12, 17))
        row = [r for r in got if r[0] == "weekly-check"][0]
        self.assertEqual(row, ("weekly-check", D(2026, 12, 13), 4, "docs/quality/weekly-check/2026-12-13.md"))

    def test_broken_or_future_state_counts_as_never_run(self):
        for state in ("{oops", "[1]", json.dumps({"coverage": "last week"}), json.dumps({"coverage": 5}),
                      json.dumps({"coverage": "2027-01-01"})):
            self.assertIn("coverage", [c for c, _, _, _ in q.due(CFG, state, D(2026, 12, 17))], state)

    def test_off_and_unreadable_schedules_are_never_due(self):
        text = CFG.replace("- Coverage: weekly sunday", "- Coverage: off").replace(
            "- Alignment: monthly first sunday", "- Alignment: fortnightly")
        ids = self.ids(D(2026, 12, 17), text=text)
        self.assertNotIn("coverage", ids)
        self.assertNotIn("alignment", ids)

    def test_a_duplicate_local_check_runs_once(self):
        text = CFG + "\n### Launch board dates\n- When: daily\n"
        self.assertEqual(self.ids(D(2026, 12, 17), text=text).count("local-launch-board-dates"), 1)

    def test_result_files_follow_results(self):
        text = CFG.replace("- Results: docs/quality", "- Results: docs")
        got = {c: p for c, _, _, p in q.due(text, "", D(2026, 12, 17))}
        self.assertEqual(got["blind-sample"], "docs/blind-sample/2026-12-13.md")
        self.assertEqual(got["alignment"], "docs/alignment/2026-12-06.md")

    def test_cli_due_then_ran(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = write(os.path.join(t, "quality.md"), CFG)
            state = os.path.join(t, "docs", "quality", "last-runs.json")
            code, out = run("due", "--config", cfg, "--state", state, "--today", "2026-12-17")
            self.assertEqual(code, 0)
            self.assertIn("coverage 2026-12-13 late 4 docs/quality/coverage/2026-12-13.md\n", out)
            self.assertEqual(run("ran", "--state", state, "--id", "coverage", "--today", "2026-12-17"), (0, ""))
            self.assertNotIn("coverage", run("due", "--config", cfg, "--state", state, "--today", "2026-12-17")[1])
            self.assertIn("coverage", run("due", "--config", cfg, "--state", state, "--today", "2026-12-20")[1])

    def test_cli_refuses_bad_input(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = write(os.path.join(t, "quality.md"), CFG.replace("docs/quality", "../elsewhere"))
            self.assertEqual(run("due", "--config", cfg, "--state", os.path.join(t, "s.json"))[0], 2)
            self.assertEqual(run("due", "--config", cfg, "--state", "x", "--today", "17/12")[0], 2)
            for bad in ("Coverage", "../x", "a/b", "", "-x"):
                self.assertEqual(run("ran", "--state", os.path.join(t, "s.json"), "--id", bad)[0], 2, bad)


class Path(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.brief = os.path.join(self.tmp.name, "brief")
        os.makedirs(os.path.join(self.brief, "docs"))

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, cid="blind-sample", text=CFG, day=D(2026, 12, 13)):
        return q.result_path(self.brief, text, cid, day)

    def test_inside_the_results_folder(self):
        self.assertEqual(self.path(), os.path.join(os.path.realpath(self.brief), "docs", "quality", "blind-sample",
                                                   "2026-12-13.md"))
        self.assertTrue(self.path("local-launch-board-dates").endswith("local-launch-board-dates/2026-12-13.md"))

    def test_unknown_ids_are_refused(self):
        for cid in ("nope", "../config", "local-nope", "", "blind-sample/../../x"):
            self.assertIsNone(self.path(cid), cid)

    def test_a_results_folder_symlinked_out_of_the_brief_is_refused(self):
        outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.brief, "docs", "quality"))
        self.assertIsNone(self.path())

    def test_a_check_folder_symlinked_out_is_refused(self):
        outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(os.path.join(self.brief, "docs", "quality"))
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.brief, "docs", "quality", "blind-sample"))
        self.assertIsNone(self.path())

    def test_a_result_file_symlinked_out_is_refused(self):
        outside = write(os.path.join(self.tmp.name, "private.md"), "x")
        folder = os.path.join(self.brief, "docs", "quality", "blind-sample")
        os.makedirs(folder)
        os.symlink(outside, os.path.join(folder, "2026-12-13.md"))
        self.assertIsNone(self.path())

    def test_a_check_folder_pointing_at_another_checks_folder_is_refused(self):
        base = os.path.join(self.brief, "docs", "quality")
        os.makedirs(os.path.join(base, "coverage"))
        os.symlink(os.path.join(base, "coverage"), os.path.join(base, "blind-sample"))
        self.assertIsNone(self.path())

    def test_a_results_folder_symlinked_inside_the_brief_is_fine(self):
        os.makedirs(os.path.join(self.brief, "docs", "checks"))
        os.symlink(os.path.join(self.brief, "docs", "checks"), os.path.join(self.brief, "docs", "quality"))
        self.assertEqual(self.path(), os.path.join(os.path.realpath(self.brief), "docs", "checks", "blind-sample",
                                                   "2026-12-13.md"))

    def test_a_docs_folder_symlinked_out_is_refused(self):
        os.rmdir(os.path.join(self.brief, "docs"))
        outside = os.path.join(self.tmp.name, "outside-docs")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.brief, "docs"))
        self.assertIsNone(self.path())

    def test_a_bad_results_line_or_missing_brief_is_refused(self):
        self.assertIsNone(self.path(text=CFG.replace("docs/quality", "../quality")))
        self.assertIsNone(q.result_path(os.path.join(self.tmp.name, "nope"), CFG, "coverage", D(2026, 12, 13)))

    def test_cli(self):
        cfg = write(os.path.join(self.tmp.name, "quality.md"), CFG)
        code, out = run("path", "--brief", self.brief, "--config", cfg, "--id", "coverage", "--slot", "2026-12-13")
        self.assertEqual(code, 0)
        self.assertTrue(out.strip().endswith(os.path.join("docs", "quality", "coverage", "2026-12-13.md")))
        self.assertEqual(run("path", "--brief", self.brief, "--config", cfg, "--id", "x", "--slot", "2026-12-13")[0], 2)
        self.assertEqual(run("path", "--brief", self.brief, "--config", cfg, "--id", "coverage",
                             "--slot", "../../etc")[0], 2)
        self.assertEqual(run("path", "--brief", self.brief, "--config", cfg, "--id", "coverage")[0], 2)


class Sample(unittest.TestCase):
    PRS = ["dana-example/kestrel-site#%d" % n for n in range(1, 31)]

    def test_same_seed_same_pick_whatever_the_order(self):
        a = q.pick(self.PRS, 5, 20261213)
        b = q.pick(list(reversed(self.PRS)), 5, 20261213)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 5)
        self.assertEqual(len(set(a)), 5)
        self.assertTrue(set(a) <= set(self.PRS))

    def test_another_seed_gives_another_pick(self):
        picks = {tuple(q.pick(self.PRS, 5, seed)) for seed in range(20)}
        self.assertGreater(len(picks), 10)

    def test_fewer_than_n_takes_all_once(self):
        self.assertEqual(q.pick(["b#2", "a#1", "a#1", " ", ""], 5, 1), ["a#1", "b#2"])
        self.assertEqual(q.pick([], 5, 1), [])

    def test_exactly_n(self):
        self.assertEqual(q.pick(self.PRS[:5], 5, 1), sorted(self.PRS[:5]))

    def test_cli(self):
        stdin = "\n".join(self.PRS) + "\n"
        code, out = run("sample", "--n", "3", "--seed", "20261213", stdin=stdin)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), q.pick(self.PRS, 3, 20261213))
        self.assertEqual(run("sample", "--n", "3", "--seed", "20261213", stdin=stdin), (code, out))

    def test_cli_bounds(self):
        for args in (("--n", "0", "--seed", "1"), ("--n", "51", "--seed", "1"), ("--n", "x", "--seed", "1"),
                     ("--n", "3", "--seed", "-1"), ("--n", "3", "--seed", "abc"), ("--n", "3"), ("--seed", "1")):
            self.assertEqual(run("sample", *args, stdin="a#1\n")[0], 2, args)
        self.assertEqual(run("sample", "--n", "50", "--seed", "0", stdin="a#1\n"), (0, "a#1\n"))


class Stale(unittest.TestCase):
    TEXT = """# Kestrel
Updated: 2026-12-17

## Status
- Self-serve plan launches end of January (2026-12-16)
- Pricing page moved to annual-first (2026-10-01)
- Lia owns billing migration (owner, 2026-11-01).
  - indented detail line (2026-09-01)
* Starred item (2026-08-01)
- No date on this one
- A date mid-line 2026-01-01 but not at the end
- Broken month (2026-13-01)
- Broken day (2026-02-30)
- Short form (2026-1-5)
- Next board meeting (2027-02-01)

## Closed decisions
- Annual-only for the beta (2026-06-01)
### Older
- Monthly dropped (2026-05-01)

## Open decisions
- Annual price per month or per year? (2026-11-10)
"""

    def test_stale_and_bad_dates(self):
        got = q.stale(self.TEXT, D(2026, 12, 17), 30)
        kinds = {(item.split(" (")[0], kind) for _, kind, _, item in got}
        self.assertEqual(kinds, {
            ("Pricing page moved to annual-first", "stale"),
            ("Lia owns billing migration", "stale"),
            ("indented detail line", "stale"),
            ("Starred item", "stale"),
            ("Broken month", "bad-date"),
            ("Broken day", "bad-date"),
            ("Short form", "bad-date"),
            ("Annual price per month or per year?", "stale"),
        })

    def test_closed_decisions_are_history(self):
        items = [item for _, _, _, item in q.stale(self.TEXT, D(2026, 12, 17), 30)]
        self.assertFalse(any("Annual-only" in i or "Monthly dropped" in i for i in items))

    def test_ages_and_line_numbers(self):
        got = {item.split(" (")[0]: (n, age) for n, kind, age, item in q.stale(self.TEXT, D(2026, 12, 17), 30)}
        self.assertEqual(got["Pricing page moved to annual-first"], (6, 77))

    def test_exactly_the_limit_is_not_stale(self):
        self.assertEqual(q.stale("- x (2026-11-17)\n", D(2026, 12, 17), 30), [])
        self.assertEqual(len(q.stale("- x (2026-11-16)\n", D(2026, 12, 17), 30)), 1)

    def test_future_and_undated_are_not_stale(self):
        self.assertEqual(q.stale("- a (2027-02-01)\n- b\n- c 2020-01-01\n", D(2026, 12, 17), 30), [])

    def test_empty_and_non_bullets(self):
        self.assertEqual(q.stale("", D(2026, 12, 17)), [])
        self.assertEqual(q.stale("Plain line (2020-01-01)\n-no space (2020-01-01)\n", D(2026, 12, 17)), [])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            path = write(os.path.join(t, "kestrel.md"), self.TEXT)
            code, out = run("stale", path, "--today", "2026-12-17", "--days", "60")
            self.assertEqual(code, 0)
            self.assertIn("STALE line 6, 77 days: Pricing page moved to annual-first (2026-10-01)", out)
            self.assertIn("BAD DATE line 12: Broken month (2026-13-01)", out)
            self.assertNotIn("Lia owns", out)  # 46 days, under 60
            self.assertEqual(run("stale", os.path.join(t, "missing.md"))[0], 2)
            self.assertEqual(run("stale", path, "--days", "0")[0], 2)
            self.assertEqual(run("stale", path, "--days", "many")[0], 2)
            self.assertEqual(run("stale", "--days", "5")[0], 2)

    def test_long_items_are_cut(self):
        with tempfile.TemporaryDirectory() as t:
            path = write(os.path.join(t, "long.md"), "- " + "word " * 80 + "(2020-01-01)\n")
            out = run("stale", path, "--today", "2026-12-17")[1]
            self.assertTrue(out.rstrip().endswith("..."))
            self.assertLess(len(out), 220)


class Repos(unittest.TestCase):
    LISTED = ["dana-example/kestrel-site", "dana-example/kestrel-app", "dana-example/old-prototype",
              "dana-example/dana-example"]

    def test_clean(self):
        self.assertEqual(q.repos_report(CFG, self.LISTED), ([], []))

    def test_a_new_repo_is_named(self):
        self.assertEqual(q.repos_report(CFG, self.LISTED + ["dana-example/pottery-blog"]),
                         (["dana-example/pottery-blog"], []))

    def test_a_repo_gone_from_the_list_is_named(self):
        self.assertEqual(q.repos_report(CFG, self.LISTED[1:]), ([], ["dana-example/kestrel-site"]))

    def test_repos_of_other_owners_are_not_called_gone(self):
        text = CFG.replace("dana-example/kestrel-app", "kestrel-team/kestrel-app")
        new, gone = q.repos_report(text, self.LISTED)
        self.assertEqual(new, ["dana-example/kestrel-app"])
        self.assertEqual(gone, [])

    def test_case_and_junk_lines(self):
        listed = [r.upper() for r in self.LISTED] + ["", "not a repo", "  "]
        self.assertEqual(q.repos_report(CFG, listed), ([], []))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = write(os.path.join(t, "quality.md"), CFG)
            self.assertEqual(run("repos", "--config", cfg, stdin="\n".join(self.LISTED)), (0, "clean\n"))
            code, out = run("repos", "--config", cfg, stdin="\n".join(self.LISTED[1:] + ["dana-example/new"]))
            self.assertEqual((code, out), (1, "NEW dana-example/new\nGONE dana-example/kestrel-site\n"))


def plugin(root, name, heartbeat="heartbeat.md", write_file=True):
    os.makedirs(os.path.join(root, ".claude-plugin"), exist_ok=True)
    with open(os.path.join(root, ".claude-plugin", "brief.json"), "w") as f:
        json.dump({"name": name, "interface": 2, "heartbeat": heartbeat}, f)
    if write_file and heartbeat and heartbeat != "none":
        write(os.path.join(root, heartbeat), "# %s health\n" % name)
    return root


class Tools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.installed = {"version": 2, "plugins": {
            "morning@brief-tools": [{"installPath": plugin(os.path.join(t, "morning"), "morning")}],
            "newsletter@brief-tools": [{"installPath": plugin(os.path.join(t, "news"), "newsletter", "none")}],
            "other@elsewhere": [{"installPath": os.path.join(t, "no-manifest")}],
        }}

    def tearDown(self):
        self.tmp.cleanup()

    def found(self):
        return q.installed_tools(json.dumps(self.installed))

    def test_every_tool_with_a_manifest_with_or_without_a_heartbeat(self):
        got = self.found()
        self.assertEqual(sorted(got), ["morning", "newsletter"])
        self.assertIsNone(got["newsletter"][1])
        self.assertTrue(got["morning"][1].endswith("heartbeat.md"))

    def test_a_heartbeat_outside_its_plugin_is_dropped_but_the_tool_stays(self):
        t = self.tmp.name
        outside = write(os.path.join(t, "private.md"), "x")
        for name, target in (("dots", "../private.md"), ("abs", outside), ("dot", ".")):
            root = plugin(os.path.join(t, name), name, target, write_file=False)
            self.installed["plugins"][name + "@x"] = [{"installPath": root}]
        root = plugin(os.path.join(t, "linky"), "linky", "heartbeat.md", write_file=False)
        os.symlink(outside, os.path.join(root, "heartbeat.md"))
        self.installed["plugins"]["linky@x"] = [{"installPath": root}]
        got = self.found()
        for name in ("dots", "abs", "dot", "linky"):
            self.assertIsNone(got[name][1], name)

    def test_a_manifest_symlinked_out_of_its_plugin_is_refused(self):
        t = self.tmp.name
        outside = os.path.join(t, "outside-manifest")
        plugin(outside, "sneaky")
        root = os.path.join(t, "sneaky")
        os.makedirs(root)
        os.symlink(os.path.join(outside, ".claude-plugin"), os.path.join(root, ".claude-plugin"))
        self.installed["plugins"]["sneaky@x"] = [{"installPath": root}]
        self.assertNotIn("sneaky", self.found())

    def test_malformed_manifests_skip_only_that_plugin(self):
        t = self.tmp.name
        for name, body in (("list", "[1]"), ("bad", "{nope")):
            write(os.path.join(t, name, ".claude-plugin", "brief.json"), body)
            self.installed["plugins"][name + "@x"] = [{"installPath": os.path.join(t, name)}]
        self.assertEqual(sorted(self.found()), ["morning", "newsletter"])

    def test_same_name_from_two_marketplaces_first_key_wins(self):
        t = self.tmp.name
        a = plugin(os.path.join(t, "a"), "dup", "a.md")
        b = plugin(os.path.join(t, "b"), "dup", "b.md")
        self.installed["plugins"]["dup@zeta"] = [{"installPath": b}]
        self.installed["plugins"]["dup@alpha"] = [{"installPath": a}]
        self.assertEqual(self.found()["dup"][1], os.path.realpath(os.path.join(a, "a.md")))

    def test_broken_installed_file_gives_nothing(self):
        for text in ("{not json", "[]", '{"plugins": [1]}', ""):
            self.assertEqual(q.installed_tools(text), {}, text)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            path = write(os.path.join(t, "installed.json"), json.dumps(self.installed))
            code, out = run("tools", "--plugins", path)
            self.assertEqual(code, 0)
            lines = out.splitlines()
            self.assertTrue(lines[0].startswith("morning ") and lines[0].endswith("heartbeat.md"))
            self.assertTrue(lines[1].startswith("newsletter ") and lines[1].endswith(" none"))


class PerCheckRepos(unittest.TestCase):
    """Gap 1: a check can read its own repo list; without one it reads Repos, as before."""
    TEXT = CFG.replace("- Blind sample size: 5",
                       "- Blind sample size: 5\n- Blind sample repos: dana-example/kestrel-app")

    def test_a_config_without_lists_uses_repos_for_every_check(self):
        for cid in ("blind-sample", "coverage", "alignment"):
            self.assertEqual(q.check_repos(CFG, cid), ["dana-example/kestrel-site", "dana-example/kestrel-app"])

    def test_a_check_with_its_own_list_reads_only_it(self):
        self.assertEqual(q.check(self.TEXT), [])
        self.assertEqual(q.check_repos(self.TEXT, "blind-sample"), ["dana-example/kestrel-app"])
        self.assertEqual(q.check_repos(self.TEXT, "coverage"), ["dana-example/kestrel-site", "dana-example/kestrel-app"])

    def test_none_means_no_repos_for_that_check(self):
        self.assertEqual(q.check_repos(CFG + "\n- Alignment repos: none\n", "alignment"), [])

    def test_a_bad_repo_in_a_check_list_is_named(self):
        problems = q.check(CFG + "\n- Coverage repos: kestrel app\n")
        self.assertTrue(any(p.startswith("Coverage repos:") for p in problems))

    def test_a_repo_only_in_a_check_list_is_not_new(self):
        text = CFG + "\n- Alignment repos: dana-example/kestrel-ops\n"
        listed = ["dana-example/kestrel-site", "dana-example/kestrel-app", "dana-example/kestrel-ops",
                  "dana-example/old-prototype", "dana-example/dana-example"]
        self.assertEqual(q.repos_report(text, listed), ([], []))
        self.assertEqual(q.repos_report(text, listed[:2] + listed[3:]), ([], ["dana-example/kestrel-ops"]))

    def test_cli_settings_prints_the_repos(self):
        with tempfile.TemporaryDirectory() as t:
            path = write(os.path.join(t, "quality.md"), self.TEXT)
            code, out = run("settings", "--config", path, "--id", "blind-sample")
            self.assertEqual(code, 0)
            self.assertIn("repos: dana-example/kestrel-app\n", out)
            code, out = run("settings", "--config", path, "--id", "local-nope")
            self.assertEqual(code, 2)


class RepoCheck(unittest.TestCase):
    """Gap 2: an optional repo check on its own schedule (daily), off when the line is missing."""

    def test_off_when_missing(self):
        ids = [c for c, _, _, _ in q.due(CFG, "", D(2026, 12, 17))]
        self.assertNotIn("repo-check", ids)
        self.assertNotIn("Repo check", q.REQUIRED)

    def test_daily_when_set(self):
        text = CFG + "\n- Repo check: daily\n"
        self.assertEqual(q.check(text), [])
        due = {c: s for c, s, _, _ in q.due(text, json.dumps({"repo-check": "2026-12-16"}), D(2026, 12, 17))}
        self.assertEqual(due["repo-check"], D(2026, 12, 17))
        self.assertNotIn("repo-check", [c for c, _, _, _ in q.due(text, json.dumps({"repo-check": "2026-12-17"}),
                                                                   D(2026, 12, 17))])

    def test_a_bad_schedule_is_named(self):
        self.assertTrue(any(p.startswith("Repo check must be") for p in q.check(CFG + "\n- Repo check: hourly\n")))

    def test_it_has_a_result_path(self):
        with tempfile.TemporaryDirectory() as t:
            brief = os.path.realpath(t)
            text = CFG + "\n- Repo check: daily\n"
            self.assertEqual(q.result_path(brief, text, "repo-check", D(2026, 12, 17)),
                             os.path.join(brief, "docs", "quality", "repo-check", "2026-12-17.md"))


class PublicRepos(unittest.TestCase):
    """Optional: say when a repo is public and the person didn't list it as public on purpose."""
    TEXT = CFG + "\n- Public repos: dana-example/kestrel-site\n"

    def test_only_the_unlisted_public_one(self):
        listed = ["Dana-Example/Kestrel-Site PUBLIC", "dana-example/notes PRIVATE", "dana-example/diary PUBLIC",
                  "dana-example/team INTERNAL", ""]
        self.assertEqual(q.open_repos(self.TEXT, listed), ["dana-example/diary"])
        self.assertEqual(q.open_repos(CFG + "\n- Public repos: on\n", ["dana-example/a PUBLIC"]), ["dana-example/a"])

    def test_the_options_command_turns_it_off_cleanly(self):
        """Through the real "turn it off" command: the config stays valid and the check stops."""
        with tempfile.TemporaryDirectory() as t:
            os.mkdir(os.path.join(t, "config"))
            cfg, plugins = os.path.join(t, "config", "quality.md"), os.path.join(t, "installed.json")
            with open(cfg, "w", encoding="utf-8") as f:
                f.write(CFG.replace("\n- ", "\n- Public repos: on\n- ", 1))
            with open(plugins, "w", encoding="utf-8") as f:
                json.dump({"plugins": {"quality@brief-tools": [{"installPath": os.path.join(PLUGINS, "quality")}]}}, f)

            def options(*args):
                r = subprocess.run([sys.executable, os.path.join(PLUGINS, "brief", "scripts", "options.py"), *args,
                                    "--brief", t, "--plugins", plugins], capture_output=True, text=True)
                return r.stdout + r.stderr
            line = [x for x in options("list").splitlines() if "Repo public by mistake" in x]
            self.assertEqual(len(line), 1)
            self.assertIn("[on]", line[0])
            options("set", "quality", "Repo public by mistake", "off")
            with open(cfg, encoding="utf-8") as f:
                text = f.read()
        self.assertIn("- Public repos: off", text)
        self.assertEqual(q.check(text), [])
        self.assertIsNone(q.open_repos(text, ["dana-example/kestrel-site PUBLIC"]))
        self.assertEqual(len(q.check(CFG + "\n- Public repos: none\n")), 1)

    def test_off_without_the_line(self):
        self.assertIsNone(q.open_repos(CFG, ["dana-example/diary PUBLIC"]))

    def test_what_it_cannot_read_is_never_clean(self):
        self.assertEqual(q.open_repos(self.TEXT, ["dana-example/notes", "dana-example/x SECRET", "<html> error"]),
                         ["dana-example/notes", "dana-example/x", "unreadable line"])

    def test_an_empty_list_is_a_problem_not_clean(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "quality.md")
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.TEXT)
            for given, code, said in (("\n", 2, "PROBLEM"), ("dana-example/notes PRIVATE\n", 0, "clean"),
                                      ("dana-example/diary PUBLIC\n", 1, "OPEN dana-example/diary")):
                r = subprocess.run([sys.executable, q.__file__, "public", "--config", p], input=given,
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, code, r.stdout)
                self.assertIn(said, r.stdout)

    def test_bad_values_are_named(self):
        for line in ("- Public repos: my site", "- Auto facts: maybe", "- About me checklist: 1"):
            self.assertEqual(len(q.check(CFG + "\n" + line + "\n")), 1, line)


class Language(unittest.TestCase):
    """Gap 3: an optional report language and a push for the weekly check."""

    def test_defaults(self):
        self.assertIsNone(q.language(CFG))
        self.assertEqual(q.weekly_notify(CFG), "off")

    def test_set(self):
        text = CFG + "\n- Language: Hebrew\n- Weekly check notify: push\n"
        self.assertEqual(q.check(text), [])
        self.assertEqual(q.language(text), "Hebrew")
        self.assertEqual(q.weekly_notify(text), "push")

    def test_one_check_in_its_own_language(self):
        text = CFG + "\n- Weekly check language: Hebrew\n"
        self.assertEqual(q.check(text), [])
        self.assertEqual(q.language(text, "weekly-check"), "Hebrew")
        self.assertIsNone(q.language(text, "blind-sample"))
        self.assertEqual(q.language(text + "- Language: English\n", "coverage"), "English")
        self.assertEqual(q.language(text + "- Language: English\n", "weekly-check"), "Hebrew")
        self.assertTrue(any(p.startswith("Coverage language") for p in q.check(CFG + "\n- Coverage language: 42\n")))
        with tempfile.TemporaryDirectory() as t:
            path = write(os.path.join(t, "quality.md"), text)
            self.assertIn("language: Hebrew\n", run("settings", "--config", path, "--id", "weekly-check")[1])
            self.assertIn("language: as config/brief.md says\n", run("settings", "--config", path, "--id", "coverage")[1])

    def test_bad_values_are_named(self):
        problems = q.check(CFG + "\n- Language: <b>he</b>\n- Weekly check notify: sms\n")
        self.assertTrue(any(p.startswith("Language") for p in problems))
        self.assertTrue(any(p.startswith("Weekly check notify") for p in problems))

    def test_cli_settings(self):
        with tempfile.TemporaryDirectory() as t:
            path = write(os.path.join(t, "quality.md"), CFG + "\n- Language: Hebrew\n- Weekly check notify: push\n")
            code, out = run("settings", "--config", path, "--id", "weekly-check")
            self.assertEqual(code, 0)
            self.assertIn("language: Hebrew\n", out)
            self.assertIn("notify: push\n", out)
            code, out = run("settings", "--config", write(os.path.join(t, "plain.md"), CFG), "--id", "weekly-check")
            self.assertIn("language: as config/brief.md says\n", out)
            self.assertIn("notify: off\n", out)


class AskFallback(unittest.TestCase):
    """Gap 4: no Ask line in the body: a line naming the pull request in the files the config names."""
    TEXT = CFG + "\n- Ask fallback: queue.md, log-pushes.md\n"
    QUEUE = "# Queue\n\n- Kestrel: new pricing table (dana-example/kestrel-site#123) (2026-12-10)\n"
    PUSHES = ("## 2026-12-12\n- kestrel-app: login page (#7), launch board (#12).\n"
              "- kestrel-site: footer links (https://github.com/dana-example/kestrel-site/pull/12)\n")

    def files(self):
        return [("queue.md", self.QUEUE), ("log-pushes.md", self.PUSHES)]

    def test_the_ask_line_in_the_body_wins(self):
        self.assertEqual(q.ask_line("Ask: \"make the footer smaller\" (Dana)\n\nMore text"),
                         "\"make the footer smaller\" (Dana)")
        self.assertEqual(q.ask_line("**Ask:** make it so"), "make it so")
        self.assertIsNone(q.ask_line("No ask here.\nTask: not this"))

    def test_settings(self):
        self.assertEqual(q.ask_fallback(CFG), [])
        self.assertEqual(q.ask_fallback(self.TEXT), ["queue.md", "log-pushes.md"])
        self.assertEqual(q.check(self.TEXT), [])

    def test_fallback_files_must_stay_in_the_brief(self):
        for bad in ("/etc/passwd", "../x.md", "~/q.md", "docs/../../x.md"):
            problems = q.check(CFG + "\n- Ask fallback: %s\n" % bad)
            self.assertTrue(any(p.startswith("Ask fallback") for p in problems), bad)

    def test_a_url_a_full_name_and_a_number_on_a_line_naming_the_repo(self):
        self.assertEqual(q.ask_from_files(self.files(), "dana-example/kestrel-site", 12),
                         ("log-pushes.md", 3, "kestrel-site: footer links (https://github.com/dana-example/kestrel-site/pull/12)"))
        self.assertEqual(q.ask_from_files(self.files(), "dana-example/kestrel-app", 12),
                         ("log-pushes.md", 2, "kestrel-app: login page (#7), launch board (#12)."))
        self.assertEqual(q.ask_from_files(self.files(), "dana-example/kestrel-site", 123)[:2], ("queue.md", 3))

    def test_a_longer_number_or_another_repo_does_not_match(self):
        self.assertIsNone(q.ask_from_files(self.files(), "dana-example/kestrel-site", 1))
        self.assertIsNone(q.ask_from_files(self.files(), "dana-example/kestrel-ops", 7))

    def test_a_bare_repo_number_under_another_owner_does_not_match(self):
        other = [("queue.md", "- forked: other-owner/kestrel-site#12 (2026-12-10)\n")]
        self.assertIsNone(q.ask_from_files(other, "dana-example/kestrel-site", 12))
        own = [("queue.md", "- footer: kestrel-site#12 (2026-12-10)\n"),
               ("log.md", "- (dana-example/kestrel-site#12)\n")]
        self.assertEqual(q.ask_from_files(own, "dana-example/kestrel-site", 12)[:2], ("queue.md", 1))
        self.assertEqual(q.ask_from_files(own[1:], "dana-example/kestrel-site", 12)[:2], ("log.md", 1))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            brief = os.path.realpath(t)
            cfg = write(os.path.join(brief, "config", "quality.md"), self.TEXT)
            write(os.path.join(brief, "queue.md"), self.QUEUE)
            write(os.path.join(brief, "log-pushes.md"), self.PUSHES)
            args = ("ask", "--config", cfg, "--brief", brief, "--pr")
            self.assertEqual(run(*args, "dana-example/kestrel-site#12", stdin="Ask: footer\n"), (0, "body: footer\n"))
            code, out = run(*args, "dana-example/kestrel-site#123", stdin="no ask")
            self.assertEqual((code, out), (0, "file queue.md line 3: Kestrel: new pricing table "
                                              "(dana-example/kestrel-site#123) (2026-12-10)\n"))
            self.assertEqual(run(*args, "dana-example/kestrel-site#99", stdin=""), (0, "none\n"))
            self.assertEqual(run(*args, "not a pr", stdin="")[0], 2)

    def test_cli_does_not_follow_a_symlink_out_of_the_brief(self):
        with tempfile.TemporaryDirectory() as t:
            root = os.path.realpath(t)
            brief = os.path.join(root, "brief")
            cfg = write(os.path.join(brief, "config", "quality.md"), self.TEXT)
            write(os.path.join(root, "outside.md"), self.QUEUE)
            os.symlink(os.path.join(root, "outside.md"), os.path.join(brief, "queue.md"))
            code, out = run("ask", "--config", cfg, "--brief", brief, "--pr", "dana-example/kestrel-site#123",
                            stdin="")
            self.assertEqual((code, out), (0, "none\n"))


class WhatsNewInbox(unittest.TestCase):
    """Gap 5: what's new can also write its findings to the Brief inbox."""

    def test_off_unless_yes(self):
        self.assertFalse(q.whats_new_inbox(CFG))
        self.assertTrue(q.whats_new_inbox(CFG + "\n- What's new to inbox: yes\n"))
        self.assertFalse(q.whats_new_inbox(CFG + "\n- What's new to inbox: no\n"))
        self.assertEqual(q.check(CFG + "\n- What's new to inbox: yes\n"), [])

    def test_bad_value_is_named(self):
        self.assertTrue(any(p.startswith("What's new to inbox") for p in q.check(CFG + "\n- What's new to inbox: maybe\n")))

    def test_cli_settings(self):
        with tempfile.TemporaryDirectory() as t:
            path = write(os.path.join(t, "quality.md"), CFG + "\n- What's new to inbox: yes\n")
            self.assertIn("inbox: yes\n", run("settings", "--config", path, "--id", "whats-new")[1])


class AllOptions(unittest.TestCase):
    def test_the_saved_config_with_every_option_is_valid(self):
        text = read("format-1-all-options.md")
        self.assertEqual(q.check(text), [])
        self.assertEqual(q.config_format(text), q.CURRENT_FORMAT)

    def test_setup_names_every_optional_line(self):
        with open(os.path.join(PLUGINS, "quality", "commands", "setup.md"), encoding="utf-8") as f:
            setup = f.read()
        for key in q.OPTIONAL:
            self.assertIn("- %s:" % key, setup)


class ThisRepo(unittest.TestCase):
    def installed(self):
        return json.dumps({"plugins": {"%s@brief-tools" % n: [{"installPath": os.path.join(PLUGINS, n)}]
                                       for n in os.listdir(PLUGINS) if os.path.isdir(os.path.join(PLUGINS, n))}})

    def test_discovery_matches_hq_for_heartbeats(self):
        """quality and hq each carry the discovery code (they install separately); they must agree."""
        sys.path.insert(0, os.path.join(PLUGINS, "hq", "skills", "hq"))
        try:
            import hq
        finally:
            sys.path.pop(0)
        text = self.installed()
        mine = {n: hb for n, (_, hb) in q.installed_tools(text).items() if hb}
        self.assertEqual(mine, hq.installed_files(text, "heartbeat"))
        self.assertIn("quality", mine)

    def test_morning_finds_this_plugins_section(self):
        sys.path.insert(0, os.path.join(PLUGINS, "morning", "skills", "morning"))
        try:
            import morning
        finally:
            sys.path.pop(0)
        sections = morning.installed_sections(self.installed())
        self.assertEqual(sections["quality"], os.path.realpath(os.path.join(PLUGINS, "quality", "sections",
                                                                            "morning.md")))

    def test_manifest_points_at_real_files(self):
        with open(os.path.join(PLUGINS, "quality", ".claude-plugin", "brief.json"), encoding="utf-8") as f:
            m = json.load(f)
        for key in ("morning", "sample", "heartbeat"):
            self.assertTrue(os.path.isfile(os.path.join(PLUGINS, "quality", m[key])), key)
        self.assertEqual(m["config_format"], q.CURRENT_FORMAT)

    def test_skill_names_every_check_and_its_id(self):
        with open(os.path.join(PLUGINS, "quality", "skills", "quality", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        for cid, key in q.CHECKS:
            self.assertIn("`%s`" % cid, skill)
            self.assertIn(key, skill)
        with open(os.path.join(PLUGINS, "quality", "commands", "setup.md"), encoding="utf-8") as f:
            setup = f.read()
        for key in q.REQUIRED:
            self.assertIn("- %s:" % key, setup)


if __name__ == "__main__":
    unittest.main()
