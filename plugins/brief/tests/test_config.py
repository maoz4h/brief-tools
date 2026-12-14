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
        self.assertIn("Format: 1", r.stdout)


if __name__ == "__main__":
    unittest.main()
