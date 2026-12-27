"""config/brief.md: every saved old format upgrades to a valid current config (interface v2, part 7)."""
import glob
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import config  # noqa: E402

TODAY = "2026-12-14"


class SavedFormats(unittest.TestCase):
    def test_every_saved_format_upgrades_to_valid(self):
        files = sorted(glob.glob(os.path.join(HERE, "configs", "format-*.md")))
        self.assertTrue(files)
        nums = {int(os.path.basename(f)[7:-3]) for f in files}
        self.assertEqual(nums, set(range(config.CURRENT + 1)), "keep one saved Dana config per format ever shipped")
        for f in files:
            with self.subTest(f=os.path.basename(f)):
                out = config.upgrade(open(f, encoding="utf-8").read(), TODAY)
                self.assertEqual(config.check(out), [])
                self.assertEqual(config.upgrade(out, TODAY), out, "upgrading twice changes nothing")

    def test_format_0_keeps_values_and_notes(self):
        out = config.upgrade(open(os.path.join(HERE, "configs", "format-0.md")).read(), TODAY)
        self.assertIn("- Channel: main", out)
        self.assertIn("- Brief inbox: dana-example/brief-updates", out)
        self.assertIn("- Runs by default: ask", out)
        self.assertIn("- Morning order: inbox first, then leads", out)

    def test_format_1_values_unchanged(self):
        out = config.upgrade(open(os.path.join(HERE, "configs", "format-1.md")).read(), TODAY)
        self.assertIn("- Runs by default: cloud", out)
        self.assertIn("- Brief inbox: dana-example/brief-updates", out)

    def test_format_1_to_2_keeps_learn_off(self):
        out = config.upgrade(open(os.path.join(HERE, "configs", "format-1.md")).read(), TODAY)
        for line in ("- Learn: off", "- Inbox folder: inbox", "- Outbox folder: outbox", "- Learn runs: ask", "- Learn log: log.md"):
            self.assertIn(line, out)

    def test_format_2_values_unchanged(self):
        out = config.upgrade(open(os.path.join(HERE, "configs", "format-2.md")).read(), TODAY)
        self.assertIn("- Learn: 07:30, 20:30", out)
        self.assertIn("- Learn runs: cloud", out)

    def test_format_2_to_3_reads_only_sources_and_no_push_log(self):
        out = config.upgrade(open(os.path.join(HERE, "configs", "format-2.md")).read(), TODAY)
        for line in ("- Learn repos: sources", "- Learn signals only: none", "- Learn skip: none", "- Push log: none"):
            self.assertIn(line, out)

    def test_format_3_values_unchanged(self):
        out = config.upgrade(open(os.path.join(HERE, "configs", "format-3.md")).read(), TODAY)
        for line in ("- Learn repos: all", "- Learn signals only: dana-watchlist, dana-kids-photos",
                     "- Learn skip: dana-family", "- Push log: log-pushes.md"):
            self.assertIn(line, out)

    def test_bad_repo_lists_and_push_log_fall_back(self):
        out = config.upgrade("Format: 3\n- Learn repos: some\n- Learn skip: ../x\n- Learn signals only: a, ..\n"
                             "- Push log: ../log.md\n", TODAY)
        for line in ("- Learn repos: sources", "- Learn skip: none", "- Learn signals only: none", "- Push log: none"):
            self.assertIn(line, out)
        self.assertIn("- Push log: none", config.upgrade("Format: 3\n- Push log: /etc/passwd.md\n", TODAY))

    def test_own_sections_are_kept_word_for_word(self):
        text = open(os.path.join(HERE, "configs", "format-2.md")).read().replace("Format: 2", "Format: 1")
        out = config.upgrade(text, TODAY)
        self.assertIn("## Rules on top of the plugin\n\n- Questions from tools reach Dana", out)
        self.assertNotIn("## My notes", out, "a section's bullets are not pulled into notes")

    def test_a_field_name_inside_a_section_is_not_a_setting(self):
        text = "Format: 2\n- Channel: stable\n\n## Notes\n- Channel: main\n"
        self.assertIn("- Channel: stable", config.upgrade(text, TODAY).split("## Notes")[0])

    def test_a_bare_inbox_repo_name_is_kept(self):
        self.assertIn("- Brief inbox: brief-updates", config.upgrade("Format: 1\n- Brief inbox: brief-updates\n", TODAY))

    def test_bad_learn_values_fall_back(self):
        out = config.upgrade("Format: 2\n- Learn: 25:00\n- Inbox folder: ../x\n- Learn log: /etc/x.md\n- Outbox folder: a/../b\n", TODAY)
        for line in ("- Learn: off", "- Inbox folder: inbox", "- Learn log: log.md", "- Outbox folder: outbox"):
            self.assertIn(line, out)

    def test_optional_lines_may_be_missing_and_survive_an_upgrade(self):
        base = config.upgrade("", TODAY)
        self.assertNotIn("Weekly review", base)
        out = config.upgrade(base.replace("- Push log: none\n", "- Push log: none\n- Weekly review: On\n- Proposals in Morning: maybe\n"), TODAY)
        self.assertIn("- Weekly review: on\n", out)
        self.assertNotIn("Proposals in Morning", out)
        self.assertEqual(config.check(out), [])
        self.assertEqual(len(config.check(out.replace("review: on", "review: monthly"))), 1)
        sure = out.replace("- Weekly review: on\n", "- Weekly review: on\n- Merge sure proposals: on\n")
        self.assertEqual(config.check(sure), [])
        self.assertIn("- Merge sure proposals: on\n", config.upgrade(sure, TODAY))
        self.assertEqual(len(config.check(sure.replace("proposals: on", "proposals: always"))), 1)
        strip = out.replace("- Weekly review: on\n", "- Weekly review: on\n- Open questions strip: Everywhere\n")
        self.assertIn("- Open questions strip: everywhere\n", config.upgrade(strip, TODAY))
        self.assertEqual(config.check(strip.replace("Everywhere", "brief")), [])
        self.assertEqual(len(config.check(strip.replace("Everywhere", "here"))), 1)

    def test_missing_file_gets_defaults(self):
        out = config.upgrade("", TODAY)
        self.assertEqual(config.check(out), [])
        self.assertIn("- Channel: stable", out)

    def test_bad_values_fall_back_to_defaults(self):
        out = config.upgrade("Format: 1\n- Channel: nightly\n- Brief inbox: not a repo\n", TODAY)
        self.assertIn("- Channel: stable", out)
        self.assertIn("- Brief inbox: none", out)
        self.assertIn("- Brief inbox: none", config.upgrade("- Brief inbox: dana-example/..\n", TODAY))

    def test_newer_format_is_refused(self):
        with self.assertRaises(ValueError):
            config.upgrade("Format: 99\n", TODAY)

    def test_check_flags_secrets_and_old_format(self):
        bad = config.upgrade("", TODAY) + "- token: ghp_" + "a" * 36 + "\n"
        self.assertTrue(any("key or token" in p for p in config.check(bad)))
        self.assertTrue(any("Format is 0" in p for p in config.check("- Channel: main\n")))

    def test_cli(self):
        script = os.path.join(HERE, "..", "scripts", "config.py")
        r = subprocess.run([sys.executable, "-I", script, "upgrade", os.path.join(HERE, "configs", "format-0.md"), "--today", TODAY], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Format: 3", r.stdout)


if __name__ == "__main__":
    unittest.main()
