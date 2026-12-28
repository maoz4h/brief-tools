"""Offline tests for the check before the daily commit (collect.py --check-steps): python3 -m unittest discover tests
The data is Dana's, a made-up user."""
import contextlib, inspect, io, os, re, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import collect

CONFIG = """# job-scout config
- Runs: daily 07:00, time zone Asia/Jerusalem.
- Founding roles: yes (founder searches on), founder posts daily (or once a week: name the day).
- Hiring posts: on, topics: AI, AI agents.
- Funding radar: on. Acquisitions radar: on (skip hardware). Recruiter radar: on, daily.
- Remote: no.
- Gmail: attached, read only.
- Posts: off.
"""
DAY = "2026-01-08"  # a Thursday
FULL = {step: "0" for step in ("collect", "alerts", "applications", "boards", "LinkedIn search", "founder posts",
                               "hiring posts", "funding", "acquisitions", "recruiters")}
FULL.update(collect="3", remote="off", posts="off")


def line(day=DAY, failed="none", **changes):
    steps = {**FULL, **{k.replace("_", " "): v for k, v in changes.items()}}
    parts = [f"{k} {v}" for k, v in steps.items() if v is not None]
    return f"- {day} · Steps · " + " · ".join(parts) + (f" · failed: {failed}" if failed else "") + "\n"


def problems(seen, config=CONFIG, headhunters=True):
    return collect.check_steps(config, seen, DAY, headhunters)[0]


def broken(seen):
    return collect.check_steps(CONFIG, seen, DAY, True)[1]


class StepsTest(unittest.TestCase):
    def test_full_line_passes(self):
        self.assertEqual(problems(line()), [])

    def test_not_run_without_a_reason_names_each_step(self):
        # The bug: a day like this was committed as if nothing was missing.
        skipped = ["boards", "hiring posts", "funding", "acquisitions", "recruiters"]
        found = problems(line(**{step: "not run" for step in skipped}))
        self.assertEqual([p.split(":")[0] for p in found], skipped)

    def test_not_run_with_an_excuse_is_still_a_problem(self):
        for why in ("not run (no new signals)", "not run (no budget this run)", "failed: no budget this run", "failed:", "failed"):
            self.assertEqual(len(problems(line(boards=why))), 1, why)

    def test_what_stopped_it_is_accepted(self):
        self.assertEqual(problems(line(boards="failed: WebSearch refused the query")), [])

    def test_a_real_reason_that_mentions_time_or_skipping_is_accepted(self):
        for why in ("search timed out", "sign-in page, 3 results skipped", "monthly search budget used up"):
            self.assertEqual(problems(line(boards="failed: " + why)), [], why)

    def test_count_with_a_note_is_accepted(self):
        self.assertEqual(problems(line(collect="0 (4 seen before)")), [])

    def test_off_is_only_for_steps_config_turns_off(self):
        self.assertEqual(len(problems(line(acquisitions="off"))), 1)
        self.assertEqual(problems(line(acquisitions="not run"), CONFIG.replace("Acquisitions radar: on", "Acquisitions radar: off")), [])

    def test_step_left_out_of_the_line(self):
        self.assertIn("applications", problems(line(applications=None))[0])

    def test_posts_count_when_on(self):
        self.assertEqual(len(problems(line(), CONFIG.replace("- Posts: off", "- Posts: on"))), 1)

    def test_no_line_today_is_a_problem(self):
        self.assertEqual(len(problems(line("2026-01-07"))), 1)

    def test_last_line_of_the_day_counts(self):
        self.assertEqual(problems(line(boards="not run") + line()), [])

    def test_failed_part_is_required(self):
        self.assertIn("failed:", problems(line(failed=None))[0])

    def test_hiring_posts_are_on_by_default(self):
        self.assertEqual(len(problems(line(hiring_posts="off"), CONFIG.replace("- Hiring posts: on, topics: AI, AI agents.\n", ""))), 1)

    def test_recruiters_need_the_headhunters_file(self):
        self.assertEqual(problems(line(recruiters="off"), headhunters=False), [])

    def test_no_gmail(self):
        self.assertEqual(problems(line(alerts="off", applications="off"), CONFIG.replace("Gmail: attached", "Gmail: not attached")), [])

    def test_weekly_founder_posts(self):
        for day, count in (("Sunday", 0), ("Thursday", 1)):
            cfg = CONFIG.replace("founder posts daily", f"founder posts once a week: {day}")
            self.assertEqual(len(problems(line(founder_posts="off"), cfg)), count, day)

    def test_unclear_setting_accepts_off_but_not_a_silent_skip(self):
        cfg = CONFIG.replace("Remote: no", "Remote: not preferred; strong matches only")
        self.assertEqual(problems(line(remote="off"), cfg), [])
        self.assertEqual(len(problems(line(remote="not run"), cfg)), 1)

    def test_the_template_config_can_be_read(self):
        with open(os.path.join(os.path.dirname(collect.__file__), "templates", "config.md"), encoding="utf-8") as f:
            on = collect.steps_on(f.read(), DAY, True)
        self.assertEqual({k for k, v in on.items() if v is not True}, {"posts"})


class BrokenTest(unittest.TestCase):
    def days(self, first, last, **kw):
        return "".join(line(f"2026-01-{d:02d}", **kw) for d in range(first, last + 1))

    def test_count_goes_up_by_one_each_run(self):
        for n in range(3, 8):
            self.assertEqual(broken(self.days(9 - n, 8, failed="Goozali (no key)")), {"Goozali": n})

    def test_two_runs_are_a_blip(self):
        self.assertEqual(broken(self.days(7, 8, failed="Goozali (no key)")), {})

    def test_working_day_resets_the_count(self):
        seen = self.days(1, 5, failed="Goozali (x)") + line("2026-01-06") + self.days(7, 8, failed="Goozali (x)")
        self.assertEqual(broken(seen), {})

    def test_working_today_is_not_broken(self):
        self.assertEqual(broken(self.days(1, 7, failed="Goozali (x)") + line()), {})

    def test_failures_logged_only_in_the_collect_line_count(self):
        # Older runs wrote the failure in the Collect line, or in the Steps line with no "failed:" part.
        seen = ("- 2026-01-05 · Collect · 5 candidates; Target list 2 of 2 checked, 0 failed; Goozali failed (HTTP 500)\n"
                + line("2026-01-05", failed=None) + line("2026-01-06", failed=None).strip() + " · Goozali failed (HTTP 500)\n"
                + self.days(7, 8, failed="Goozali (no key)"))
        self.assertEqual(broken(seen), {"Goozali": 4})

    def test_quick_checks_and_missed_days_do_not_matter(self):
        quick = "".join(f"- 2026-01-0{d} 11:40 · Quick check · collect 0 new · nothing\n" for d in range(1, 9)) * 20
        seen = line("2026-01-03", failed="Goozali (x)") + quick + self.days(5, 8, failed="Drushim (y), Goozali (x)")
        self.assertEqual(broken(seen), {"Drushim": 4, "Goozali": 5})

    def test_a_name_inside_a_reason_is_not_a_failure(self):
        self.assertEqual(broken(self.days(1, 8, failed="Goozali (no key; GotFriends ok)")), {"Goozali": 8})

    def test_every_source_of_collect_is_known(self):
        names = re.findall(r'\("([^"]+)", \w+\)', inspect.getsource(collect.collect_all))
        self.assertGreater(len(names), 5)
        for name in names:
            self.assertEqual(len(broken(self.days(1, 8, failed=f"{name} (x)"))), 1, name)


class CommandTest(unittest.TestCase):
    def run_it(self, seen, config=CONFIG, day=DAY):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("seen.md", seen), ("config.md", config), ("headhunters.md", "")):
                if text is not None:
                    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                        f.write(text)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = collect.check_steps_main(d, day)
        return code, out.getvalue()

    def test_exit_codes_and_commit_text(self):
        three = "".join(line(f"2026-01-0{d}", failed="Goozali (x)") for d in (6, 7, 8))
        code, out = self.run_it(three)
        self.assertEqual(code, 0)
        self.assertIn(", broken: Goozali 3 days", out)
        code, out = self.run_it(line(boards="not run"))
        self.assertEqual(code, 1)
        self.assertIn("boards", out)

    def test_missing_config_or_bad_date_never_passes(self):
        self.assertEqual(self.run_it(line(), config=None)[0], 2)
        self.assertEqual(self.run_it(line(), day="today")[0], 2)


class SourcesTest(unittest.TestCase):
    """The bug: Goozali was read, but the run copied "failed: Goozali" from the day before and reported it broken."""
    OLD = "".join(line(f"2026-01-0{d}", failed="Goozali (no GOOZALI_API_KEY)") for d in (5, 6, 7))

    def check(self, seen, really_failed):
        return collect.check_steps(CONFIG, seen, DAY, True, really_failed)[0]

    def test_a_failure_copied_from_yesterday_is_named(self):
        found = self.check(self.OLD + line(failed="Goozali (no GOOZALI_API_KEY)"), set())
        self.assertEqual(len(found), 1)
        self.assertIn("says Goozali failed, but collect.py read it", found[0])
        self.assertEqual(self.check(self.OLD + line(), set()), [])

    def test_the_collect_line_counts_too(self):
        self.assertIn("Collect line", self.check(f"- {DAY} · Collect · 3 new; Drushim failed (403)\n" + line(), set())[0])

    def test_a_failure_left_out_is_named(self):
        self.assertIn("Goozali failed this run", self.check(line(), {"Goozali"})[0])
        self.assertEqual(self.check(line(failed="Goozali (HTTP 401)"), {"Goozali"}), [])

    def test_a_corrected_line_later_that_day_counts(self):
        self.assertEqual(self.check(line(failed="Goozali (x)") + line(), set()), [])

    def test_nothing_to_compare_with_changes_nothing(self):
        self.assertEqual(self.check(line(failed="Goozali (x)"), None), [])

    def test_a_run_leaves_its_failures_for_the_check(self):
        with tempfile.TemporaryDirectory() as d:
            self.addCleanup(lambda p=collect.report_path(d): os.path.exists(p) and os.remove(p))
            self.assertIsNone(collect.load_report(d))
            real = collect.DATA, collect.collect_all
            self.addCleanup(lambda: (setattr(collect, "DATA", real[0]), setattr(collect, "collect_all", real[1])))
            collect.DATA = d
            collect.collect_all = lambda failed=None: failed.extend(["Getro VC boards", "HN Who is hiring"]) or []
            with contextlib.redirect_stdout(io.StringIO()):
                collect.main(os.path.join(d, "candidates.json"))
            self.assertEqual(collect.load_report(d), {"Getro", "HN"})
            self.assertEqual(os.listdir(d), ["candidates.json"], "nothing extra in the data repo")
            self.assertEqual(os.stat(collect.report_path(d)).st_mode & 0o077, 0)
            open(os.path.join(d, "config.md"), "w").write(CONFIG)
            open(os.path.join(d, "seen.md"), "w").write(self.OLD + line(failed="Goozali (x)"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(collect.check_steps_main(d, DAY), 1)
            self.assertNotIn("Add to the commit message", out.getvalue())
            self.assertIsNone(collect.load_report(d, max_hours=-1))


if __name__ == "__main__":
    unittest.main()
