"""Offline tests for quality.py: python3 -m unittest discover tests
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
