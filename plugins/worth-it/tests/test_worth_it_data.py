"""Offline tests for worth_it_data.py: python3 -m unittest discover tests
Every config here is the made-up persona Dana."""
import os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "worth-it"))
import worth_it_data as w

CONFIGS = os.path.join(HERE, "configs")


def read(name):
    return open(os.path.join(CONFIGS, name), encoding="utf-8").read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)


class ConfigUpgrade(unittest.TestCase):
    def test_every_saved_format_upgrades_to_a_valid_current_config(self):
        names = sorted(f for f in os.listdir(CONFIGS) if f.startswith("format-"))
        self.assertIn("format-%d.md" % w.CURRENT_FORMAT, names, "save a Dana config for the current format")
        for name in names:
            with self.subTest(name):
                out = w.upgrade(read(name), "~/Dev/worth-it-data", "2026-12-14")
                self.assertEqual(w.check(out), [])

    def test_format_0_keeps_every_line_she_wrote(self):
        out = w.upgrade(read("format-0.md"), "~/Dev/worth-it-data", "2026-12-14")
        for line in ["Head of Product at Kestrel", "running, cooking", "Never show: crypto", "Answers: English, short."]:
            self.assertIn(line, out)
        self.assertIn("- Auto-updates: on", out)
        self.assertIn("- Phone: none", out)
        self.assertIn("- Data: ~/Dev/worth-it-data", out)

    def test_format_0_without_keyed_lines_gets_safe_defaults(self):
        out = w.upgrade("Works in product.\n", "/tmp/x", "2026-12-14")
        self.assertEqual(w.check(out), [])
        self.assertIn("- Auto-updates: ask", out)

    def test_current_format_is_left_alone(self):
        self.assertEqual(w.upgrade(read("format-1.md"), "elsewhere", "2030-01-01"), read("format-1.md"))

    def test_a_newer_format_is_refused_not_guessed(self):
        with self.assertRaises(ValueError):
            w.upgrade("Format: 99\n", "x")

    def test_check_flags_missing_lines_and_secrets(self):
        self.assertTrue(w.check("Format: 1\n"))
        bad = read("format-1.md") + "\n- api_" + "key: " + "x" * 16 + "\n"  # built at run time, so secret scanners don't flag the test
        self.assertTrue(any("secret" in p for p in w.check(bad)))


class MoveData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "old")
        self.dst = os.path.join(self.tmp, "new")

    def test_copies_everything_and_never_touches_the_source(self):
        write(os.path.join(self.src, "log.md"), "- 2026-12-01 · Later · pricing trick · - · https://example.com/1\n")
        write(os.path.join(self.src, "lessons.md"), "- rule\n")
        write(os.path.join(self.src, "brief-outbox", "2026-12-01.md"), "x\n")
        report = w.move(self.src, self.dst, "2026-12-14")
        self.assertIn("COPIED: log.md", report)
        self.assertIn("COPIED: brief-outbox/2026-12-01.md", report)
        self.assertEqual(open(os.path.join(self.dst, "lessons.md")).read(), "- rule\n")
        self.assertTrue(os.path.isfile(os.path.join(self.src, "log.md")))

    def test_a_differing_file_keeps_the_new_one_and_saves_the_old_beside_it(self):
        write(os.path.join(self.src, "todo.md"), "old\n")
        write(os.path.join(self.dst, "todo.md"), "new\n")
        report = w.move(self.src, self.dst, "2026-12-14")
        self.assertTrue(report[0].startswith("CONFLICT: todo.md"))
        self.assertEqual(open(os.path.join(self.dst, "todo.md")).read(), "new\n")
        self.assertEqual(open(os.path.join(self.dst, "todo.md.old-2026-12-14")).read(), "old\n")

    def test_an_empty_destination_file_is_replaced(self):
        write(os.path.join(self.src, "asked.md"), "q\n")
        write(os.path.join(self.dst, "asked.md"), "")
        self.assertEqual(w.move(self.src, self.dst), ["COPIED: asked.md"])

    def test_same_folder_does_nothing(self):
        write(os.path.join(self.src, "log.md"), "x\n")
        self.assertEqual(w.move(self.src, self.src)[0][:4], "SAME")

    def test_symlinks_are_not_followed(self):
        outside = os.path.join(self.tmp, "outside.txt")
        write(outside, "private\n")
        os.makedirs(self.src)
        os.symlink(outside, os.path.join(self.src, "log.md"))
        self.assertEqual(w.move(self.src, self.dst), [])

    def test_never_writes_through_a_link_in_the_destination(self):
        # security review 2026-12-14: a dangling link in the new folder must not redirect the copy
        target = os.path.join(self.tmp, "elsewhere.md")
        write(os.path.join(self.src, "log.md"), "x\n")
        write(os.path.join(self.src, "brief-outbox", "a.md"), "y\n")
        os.makedirs(self.dst)
        os.symlink(target, os.path.join(self.dst, "log.md"))
        os.symlink(os.path.join(self.tmp, "elsewhere-dir"), os.path.join(self.dst, "brief-outbox"))
        report = w.move(self.src, self.dst)
        self.assertFalse(os.path.lexists(target))
        self.assertFalse(os.path.lexists(os.path.join(self.tmp, "elsewhere-dir")))
        self.assertTrue(all(r.startswith("SKIPPED") for r in report))

    def test_finds_old_plugin_and_git_clone_folders_that_hold_data(self):
        home = os.path.join(self.tmp, "home")
        old_plugin = os.path.join(home, ".claude", "plugins", "data", "worth-it-worth-it-skill")
        clone = os.path.join(home, ".claude", "skills", "worth-it")
        write(os.path.join(old_plugin, "profile.md"), "x\n")
        write(os.path.join(clone, "SKILL.md"), "only code, no data\n")
        self.assertEqual(w.old_folders(home), [old_plugin])
        write(os.path.join(clone, "log.md"), "x\n")
        self.assertEqual(w.old_folders(home), [old_plugin, clone])


if __name__ == "__main__":
    unittest.main()
