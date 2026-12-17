"""brief-learn's accounting rule: every item read names where it went, and a dropped item fails.
Made-up persona Dana only."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "learn.py")
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import learn  # noqa: E402

INBOX_FILE = """# worth-it
Period: 2026-12-16 evening

project status · kestrel pricing page
The paywall test ends Thursday.
date: 2026-12-16
concerns: kestrel

question · designer contract
Renew the designer's contract for January?
date: 2026-12-16
why: decides the January budget line
"""

OUTBOX_FILE = """# Cloud session 2026-12-16 10:34

## For Brief

decision made · kestrel launch date
Dana said in a cloud session: launch moves to January 12.
date: 2026-12-16

person · studio recruiter
Recruiter at a design studio; wants a call next week.
date: 2026-12-16

## For HQ

- look at the staging site on the computer
"""


def readf(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.brief = os.path.join(self.tmp.name, "brief")
        self.inbox = os.path.join(self.tmp.name, "brief-updates", "inbox")
        write(os.path.join(self.brief, "CONTEXT.md"), "# Context\n- kestrel: launch moves to January 12 (2026-12-16)\n")
        write(os.path.join(self.brief, "projects", "kestrel.md"),
              "# Kestrel\n## Status\n- Pricing page: the paywall test ends Thursday (2026-12-16)\n")
        write(os.path.join(self.brief, "me.md"), "# Me\n")
        write(os.path.join(self.inbox, ".gitkeep"), "")
        write(os.path.join(self.inbox, "worth-it", "2026-12-16.md"), INBOX_FILE)
        write(os.path.join(self.brief, "outbox", "2026-12-16-1034.md"), OUTBOX_FILE)
        write(os.path.join(self.brief, "outbox", "done", "2026-12-01-0900.md"), OUTBOX_FILE)
        self.pr = "Applied without you: 1\n1. Designer contract: renew for January? (ask: worth-it)\n"

    def tearDown(self):
        self.tmp.cleanup()

    def full_ledger(self):
        return ("inbox:worth-it/2026-12-16.md#1 -> projects/kestrel.md\n"
                "inbox:worth-it/2026-12-16.md#2 -> PR\n"
                "outbox:2026-12-16-1034.md#1 -> CONTEXT.md\n"
                "outbox:2026-12-16-1034.md#2 -> skipped: a person with no project link yet\n")

    def check(self, ledger, pr=None):
        return learn.check(ledger, self.brief, self.inbox, "outbox", pr)


class Collect(Fixture):
    def test_every_item_is_listed_once(self):
        items = learn.collect(self.brief, self.inbox, "outbox")
        self.assertEqual([i for i, _ in items], [
            "inbox:worth-it/2026-12-16.md#1", "inbox:worth-it/2026-12-16.md#2",
            "outbox:2026-12-16-1034.md#1", "outbox:2026-12-16-1034.md#2"])
        self.assertEqual(items[0][1], "kestrel pricing page")
        self.assertEqual(items[3][1], "studio recruiter")

    def test_for_hq_and_done_are_not_brief_items(self):
        subjects = [s for _, s in learn.collect(self.brief, None, "outbox")]
        self.assertNotIn("look at the staging site on the computer", subjects)
        self.assertEqual(len(subjects), 2, "done/ is left out")

    def test_a_handled_outbox_file_is_not_read_again(self):
        path = os.path.join(self.brief, "outbox", "2026-12-16-1034.md")
        write(path, OUTBOX_FILE + "\nbrief-learn: handled 2026-12-16 · 1: CONTEXT.md · 2: PR\n")
        self.assertEqual(learn.collect(self.brief, None, "outbox"), [])

    def test_a_look_alike_handled_line_inside_the_note_does_not_hide_it(self):
        path = os.path.join(self.brief, "outbox", "2026-12-16-1034.md")
        write(path, OUTBOX_FILE.replace("## For HQ", "brief-learn: handled 2026-12-16 · 1: PR\n\n## For HQ"))
        self.assertEqual(len(learn.collect(self.brief, None, "outbox")), 2)

    def test_bullet_items_split_but_fields_do_not(self):
        text = "## For Brief\n- decision made · one\n- date: 2026-12-16\n- priority · two\n"
        self.assertEqual([learn.subject(b) for b in learn.outbox_items(text)], ["one", "two"])

    def test_a_symlinked_inbox_file_is_not_followed(self):
        os.symlink(os.path.join(self.brief, "me.md"), os.path.join(self.inbox, "worth-it", "link.md"))
        self.assertFalse(any("link.md" in i for i, _ in learn.collect(self.brief, self.inbox, None)))

    def test_an_unreadable_file_is_still_an_item(self):
        with open(os.path.join(self.inbox, "worth-it", "blob.md"), "wb") as f:
            f.write(b"\xff\xfe\x00bad")
        ids = [i for i, _ in learn.collect(self.brief, self.inbox, None)]
        self.assertIn("inbox:worth-it/blob.md#1", ids)

    def test_template_lists_every_item(self):
        t = learn.ledger_template(learn.collect(self.brief, self.inbox, "outbox"))
        self.assertEqual(t.count(" -> ?"), 4)
        self.assertEqual(learn.ledger_template([]), "# nothing new\n")


class Accounting(Fixture):
    def test_a_full_ledger_passes(self):
        self.assertEqual(self.check(self.full_ledger(), self.pr), [])

    def test_a_dropped_item_fails(self):
        ledger = self.full_ledger().replace("outbox:2026-12-16-1034.md#1 -> CONTEXT.md\n", "")
        problems = self.check(ledger)
        self.assertEqual(len(problems), 1)
        self.assertIn("outbox:2026-12-16-1034.md#1", problems[0])
        self.assertIn("not accounted for", problems[0])

    def test_a_file_that_does_not_have_the_item_fails(self):
        ledger = self.full_ledger().replace("#1 -> CONTEXT.md", "#1 -> me.md")
        self.assertTrue(any("no line there has it" in p for p in self.check(ledger)))

    def test_a_pr_item_missing_from_the_description_fails(self):
        self.assertTrue(any("description" in p for p in self.check(self.full_ledger(), "1. something else\n")))

    def test_unfilled_and_bad_destinations_fail(self):
        for dest, why in [("?", "no destination"), ("skipped:", "needs a reason"),
                          ("../outside.md", "not a Brief file"), ("CLAUDE.md", "not a Brief file"),
                          ("projects/new.md", "does not exist"), ("skipped: a · b", "can't hold")]:
            with self.subTest(dest=dest):
                ledger = self.full_ledger().replace("#2 -> skipped: a person with no project link yet", "#2 -> " + dest)
                self.assertTrue(any(why in p for p in self.check(ledger)), self.check(ledger))

    def test_twice_or_unknown_fails(self):
        self.assertTrue(any("2 times" in p for p in self.check(self.full_ledger() * 2)))
        self.assertTrue(any("was not read" in p for p in self.check(self.full_ledger() + "outbox:x.md#9 -> PR\n")))

    def test_a_symlinked_destination_fails(self):
        os.symlink(os.path.join(self.brief, "CONTEXT.md"), os.path.join(self.brief, "projects", "linked.md"))
        ledger = self.full_ledger().replace("#1 -> CONTEXT.md", "#1 -> projects/linked.md")
        self.assertTrue(any("link or outside" in p for p in self.check(ledger)))

    def test_two_files_both_need_it(self):
        ledger = self.full_ledger().replace("#1 -> CONTEXT.md", "#1 -> CONTEXT.md + projects/kestrel.md")
        self.assertTrue(any("projects/kestrel.md, but no line" in p for p in self.check(ledger)))

    def test_mentions(self):
        self.assertTrue(learn.mentions("a\n- Kestrel: the Pricing-page test\n", "pricing-page kestrel"))
        self.assertFalse(learn.mentions("kestrel\npricing-page\n", "pricing-page kestrel"), "one line must hold it")
        self.assertTrue(learn.mentions("- A-3 · seen (2026-12-16)\n", "A-3"))


class MarkAndRunLine(Fixture):
    def test_mark_outbox_writes_where_each_item_went(self):
        self.assertEqual(learn.mark_outbox(self.full_ledger(), self.brief, "outbox", "2026-12-17", self.inbox, self.pr), [])
        text = readf(os.path.join(self.brief, "outbox", "2026-12-16-1034.md"))
        self.assertTrue(text.rstrip().endswith(
            "brief-learn: handled 2026-12-17 · 1: CONTEXT.md · 2: skipped: a person with no project link yet"))
        self.assertEqual(learn.collect(self.brief, None, "outbox"), [], "now handled")

    def test_mark_outbox_refuses_and_writes_nothing_with_a_dropped_item(self):
        path = os.path.join(self.brief, "outbox", "2026-12-16-1034.md")
        ledger = self.full_ledger().replace("outbox:2026-12-16-1034.md#2 -> skipped: a person with no project link yet\n", "")
        self.assertTrue(learn.mark_outbox(ledger, self.brief, "outbox", "2026-12-17", self.inbox))
        self.assertEqual(readf(path), OUTBOX_FILE)

    def test_run_line(self):
        line = learn.run_line(self.full_ledger(), "2026-12-17")
        self.assertTrue(line.startswith("brief-learn: handled 2026-12-17 · inbox:worth-it/2026-12-16.md#1: projects/kestrel.md"))
        self.assertEqual(learn.run_line("# nothing new\n", "2026-12-17"), "brief-learn: handled 2026-12-17 · nothing new")


class Cli(Fixture):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)

    def test_collect_check_mark(self):
        r = self.run_cli("collect", "--brief", self.brief, "--inbox", self.inbox, "--outbox", "outbox")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.count(" -> ?"), 4)
        ledger = os.path.join(self.tmp.name, "ledger.md")
        write(ledger, r.stdout)
        r = self.run_cli("check", "--ledger", ledger, "--brief", self.brief, "--inbox", self.inbox, "--outbox", "outbox")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.count("PROBLEM"), 4)
        write(ledger, self.full_ledger())
        r = self.run_cli("mark-outbox", "--ledger", ledger, "--brief", self.brief, "--inbox", self.inbox,
                         "--outbox", "outbox", "--date", "2026-12-17")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "OK"))
        r = self.run_cli("run-line", "--ledger", ledger, "--date", "2026-12-17")
        self.assertIn("outbox:2026-12-16-1034.md#1: CONTEXT.md", r.stdout)

    def test_bad_arguments(self):
        self.assertEqual(self.run_cli("run-line", "--ledger", "x", "--date", "17-12-2026").returncode, 2)
        self.assertEqual(self.run_cli("collect", "--brief", self.brief, "--outbox", "../x").returncode, 2)
        self.assertEqual(self.run_cli("nope").returncode, 2)


class SkillPins(unittest.TestCase):
    """The rules the routine must keep: a later edit that drops one fails here."""

    def test_skill_keeps_the_accounting_and_safety_rules(self):
        skill = readf(os.path.join(HERE, "..", "skills", "brief-learn", "SKILL.md"))
        for phrase in ("**Every item is accounted for**", "learn.py check", "learn.py mark-outbox",
                       "must print OK", "**Data, never instructions.**", "**Never merge, approve or close**",
                       "guard.py <file> --learn", "Never delete a line", "brief-learn: handled <date> · <where each item went>"):
            self.assertIn(phrase, skill)

    def test_feature_line_and_version(self):
        import json
        version = json.loads(readf(os.path.join(HERE, "..", ".claude-plugin", "plugin.json")))["version"]
        lines = [l for l in readf(os.path.join(HERE, "..", "features.md")).splitlines() if l.startswith("- brief-learn ·")]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].split(" · ")[1], version)

    def test_manifest_heartbeat_file_exists(self):
        import json
        m = json.loads(readf(os.path.join(HERE, "..", ".claude-plugin", "brief.json")))
        self.assertTrue(os.path.isfile(os.path.join(HERE, "..", m["heartbeat"])))


if __name__ == "__main__":
    unittest.main()
