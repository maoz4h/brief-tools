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

    def test_evidence(self):
        words = learn.item_words("project status · pricing-page kestrel")
        self.assertTrue(learn.evidence("a\n- Kestrel: the Pricing-page test\n", words))
        self.assertFalse(learn.evidence("kestrel\npricing-page\n", words), "one line must hold it")
        self.assertTrue(learn.evidence("- A-3 · seen (2026-12-16)\n", learn.item_words("mark · A-3")))

    def test_item_words_leave_out_the_type_dates_and_the_files_own_name(self):
        block = "- type: fact · subject: harbor-app · statement: the beta opens to forty testers (2026-12-16)"
        self.assertEqual(learn.item_words(block, also="harbor-app"), ["beta", "opens", "forty", "testers"])
        self.assertEqual(learn.item_words("project status · kestrel\ndate: 2026-12-16", also="kestrel"), [])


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

    def test_run_line_is_short_and_keeps_ids_in_the_ledger(self):
        line = learn.run_line(self.full_ledger(), "2026-12-17", "evening")
        self.assertEqual(line, "brief-learn: handled 2026-12-17 · evening run · 4 read · 2 to Brief · 1 to PR · 1 skipped")
        self.assertNotIn("#", line)
        self.assertEqual(learn.run_line("# nothing new\n", "2026-12-17"), "brief-learn: handled 2026-12-17 · nothing new")
        many = "".join("inbox:t/%d.md#1 -> PR\n" % n for n in range(40))
        self.assertLess(len(learn.run_line(many, "2026-12-17", "morning")), 120)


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
        r = self.run_cli("run-line", "--ledger", ledger, "--date", "2026-12-17", "--run", "morning")
        self.assertEqual(r.stdout.strip(), "brief-learn: handled 2026-12-17 · morning run · 4 read · 2 to Brief · 1 to PR · 1 skipped")

    def test_bad_arguments(self):
        self.assertEqual(self.run_cli("run-line", "--ledger", "x", "--date", "17-12-2026").returncode, 2)
        self.assertEqual(self.run_cli("collect", "--brief", self.brief, "--outbox", "../x").returncode, 2)
        self.assertEqual(self.run_cli("nope").returncode, 2)
        self.assertEqual(self.run_cli("check", "--ledger", "x", "--brief", self.brief, "--base", "--x").returncode, 2)
        self.assertEqual(self.run_cli("run-line", "--ledger", "x", "--date", "2026-12-17", "--run", "noon").returncode, 2)


ONE_LINE_NOTE = """# Cloud session 2026-12-16

## For Brief

- type: fact · subject: harbor-app · statement: Dana moved the beta to forty testers, opening Monday.
- type: decision · subject: harbor-app · statement: Dana picked the blue onboarding screens over the green ones.

## For HQ

- nothing
"""


class OneLineItems(Fixture):
    """Cloud chats write each item on one '- type: ... · subject: ... · statement: ...' line."""

    def setUp(self):
        super().setUp()
        write(os.path.join(self.brief, "outbox", "2026-12-16-1034.md"), ONE_LINE_NOTE)
        write(os.path.join(self.brief, "projects", "harbor-app.md"),
              "# Harbor app\n## Status\n- The beta moves to forty testers, opening Monday (2026-12-16)\n")

    def test_each_type_line_is_its_own_item(self):
        items = learn.collect(self.brief, None, "outbox")
        self.assertEqual([i for i, _ in items], ["outbox:2026-12-16-1034.md#1", "outbox:2026-12-16-1034.md#2"])
        self.assertEqual([s for _, s in items], ["harbor-app", "harbor-app"])

    def test_marking_only_one_fails(self):
        ledger = "outbox:2026-12-16-1034.md#1 -> projects/harbor-app.md\n"
        problems = learn.check(ledger, self.brief, None, "outbox")
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("#2 (harbor-app) is not accounted for", problems[0])
        self.assertEqual(learn.check(ledger + "outbox:2026-12-16-1034.md#2 -> skipped: not decided yet\n",
                                     self.brief, None, "outbox"), [])


class InboxHeader(Fixture):
    def test_front_matter_lines_are_not_items(self):
        text = "# worth-it\n\nPeriod: 2026-12-17\n\nTool: worth-it\nUpdated: 2026-12-17\n\npriority · harbor beta\nOpen it Monday.\n"
        self.assertEqual([learn.subject(b) for b in learn.inbox_items(text)], ["harbor beta"])
        self.assertEqual([learn.subject(b) for b in learn.inbox_items("Period: 2026-12-17\n- priority · one\n")], ["one"])

    def test_a_date_line_inside_an_item_stays(self):
        items = learn.inbox_items("# t\n\nquestion · harbor pricing\ndate: 2026-12-17\n")
        self.assertEqual(items, ["question · harbor pricing\ndate: 2026-12-17"])


class OutboxReadme(Fixture):
    def test_a_readme_and_files_with_no_note_parts_are_not_notes(self):
        write(os.path.join(self.brief, "outbox", "README.md"), "# Outbox\n\n## For Brief\n\n- how to write one\n")
        write(os.path.join(self.brief, "outbox", "scratch.md"), "just text\n")
        names = {i.split("#")[0] for i, _ in learn.collect(self.brief, None, "outbox")}
        self.assertEqual(names, {"outbox:2026-12-16-1034.md"})


def git(cwd, *args):
    subprocess.run(["git", "-C", cwd, *args], check=True, capture_output=True)


class EvidenceSinceBase(Fixture):
    """A file destination needs a line this run changed, holding the item's own words, not just its subject."""

    def setUp(self):
        super().setUp()
        write(os.path.join(self.brief, "outbox", "2026-12-16-1034.md"), ONE_LINE_NOTE)
        write(os.path.join(self.brief, "projects", "harbor-app.md"),
              "# Harbor app\n## Status\n- harbor-app: older news about harbor-app (2026-12-01)\n")
        git(self.brief, "init", "-q")
        git(self.brief, "-c", "user.name=Dana", "-c", "user.email=dana@example.com", "add", "-A")
        git(self.brief, "-c", "user.name=Dana", "-c", "user.email=dana@example.com", "commit", "-qm", "start")
        self.base = learn.head(self.brief)
        self.ledger = learn.ledger_template([], self.base) + (
            "inbox:worth-it/2026-12-16.md#1 -> projects/kestrel.md\n"
            "outbox:2026-12-16-1034.md#1 -> projects/harbor-app.md\n"
            "outbox:2026-12-16-1034.md#2 -> projects/harbor-app.md\n"
            "inbox:worth-it/2026-12-16.md#2 -> PR\n")

    def test_collect_records_the_base(self):
        self.assertTrue(self.base)
        self.assertEqual(learn.ledger_base(learn.ledger_template([], self.base)), self.base)

    def test_written_with_nothing_written_and_a_one_word_pr_body_fail(self):
        problems = learn.check(self.ledger, self.brief, self.inbox, "outbox", "designer\n")
        self.assertEqual(sum("no line changed there in this run" in p for p in problems), 3, problems)
        self.assertTrue(any("worth-it/2026-12-16.md#2" in p and "description" in p for p in problems), problems)

    def test_an_id_alone_in_the_pr_body_fails(self):
        problems = learn.check(self.ledger, self.brief, self.inbox, "outbox", "- inbox:worth-it/2026-12-16.md#2\n")
        self.assertTrue(any("description" in p for p in problems), problems)

    def test_lines_written_in_this_run_pass(self):
        with open(os.path.join(self.brief, "projects", "harbor-app.md"), "a", encoding="utf-8") as f:
            f.write("- Beta: forty testers, opening Monday (2026-12-16)\n- Onboarding: the blue screens won (2026-12-16)\n")
        with open(os.path.join(self.brief, "projects", "kestrel.md"), "a", encoding="utf-8") as f:
            f.write("- Pricing page: paywall test ends Thursday (2026-12-16)\n")
        git(self.brief, "-c", "user.name=Dana", "-c", "user.email=dana@example.com", "commit", "-qam", "run")
        self.assertEqual(learn.check(self.ledger, self.brief, self.inbox, "outbox", self.pr), [])

    def test_a_removed_line_counts_as_acting_on_the_item(self):
        path = os.path.join(self.brief, "projects", "harbor-app.md")
        write(path, "# Harbor app\n## Status\n- The beta waits for forty testers, opening Monday (2026-12-01)\n")
        git(self.brief, "-c", "user.name=Dana", "-c", "user.email=dana@example.com", "commit", "-qam", "older")
        base = learn.head(self.brief)
        write(path, "# Harbor app\n## Status\n")
        ledger = "# base: %s\noutbox:2026-12-16-1034.md#1 -> projects/harbor-app.md\n" % base
        self.assertEqual([p for p in learn.check(ledger, self.brief, None, "outbox") if "#1" in p], [])

    def test_a_base_that_is_not_an_ancestor_fails(self):
        git(self.brief, "checkout", "-qb", "side")
        with open(os.path.join(self.brief, "projects", "harbor-app.md"), "a", encoding="utf-8") as f:
            f.write("- Beta: forty testers, opening Monday (2026-12-16)\n")
        git(self.brief, "-c", "user.name=Dana", "-c", "user.email=dana@example.com", "commit", "-qam", "side")
        side = learn.head(self.brief)
        git(self.brief, "checkout", "-q", "-")
        ledger = self.ledger.replace(self.base, side)
        self.assertTrue(any("can't read what changed" in p for p in learn.check(ledger, self.brief, self.inbox, "outbox", self.pr)))

    def test_the_last_pushed_line_is_not_evidence(self):
        write(os.path.join(self.brief, "tools.md"), "# Tools\n\n## harbor-bot\n- x\n")
        git(self.brief, "-c", "user.name=Dana", "-c", "user.email=dana@example.com", "add", "-A")
        git(self.brief, "-c", "user.name=Dana", "-c", "user.email=dana@example.com", "commit", "-qm", "tools")
        base = learn.head(self.brief)
        learn.last_pushed(os.path.join(self.brief, "tools.md"), "harbor-bot", "2026-12-17", "beta forty testers opening Monday")
        ledger = "# base: %s\noutbox:2026-12-16-1034.md#1 -> tools.md\n" % base
        self.assertTrue(any("#1" in p and "no line changed" in p for p in learn.check(ledger, self.brief, None, "outbox")))

    def test_a_long_word_in_the_pr_body_is_quick(self):
        import time
        t = time.time()
        learn.check(self.ledger, self.brief, self.inbox, "outbox", "x" * 400000)
        self.assertLess(time.time() - t, 5)

    def test_a_lost_base_line_fails_in_a_git_brief(self):
        ledger = self.ledger.replace("# base: %s\n" % self.base, "")
        self.assertTrue(any("no base commit" in p for p in learn.check(ledger, self.brief, self.inbox, "outbox", self.pr)))
        self.assertTrue(any("not a commit id" in p for p in learn.check(ledger, self.brief, self.inbox, "outbox",
                                                                        self.pr, base="HEAD~1")))


LONG_TOOLS = """# Tools

## harbor-bot
- **What it does:** answers questions. (2026-12-01)
- **Last pushed:** 2026-12-16 (%s). (2026-12-16)
- **Trust:** ask. (2026-12-01)

## other-tool
- **Last pushed:** 2026-12-01 (a status line). (2026-12-01)
""" % "; earlier, ".join("a status update about the harbor beta number %d" % n for n in range(50))


class LastPushed(Fixture):
    def test_replaces_the_long_line_with_a_short_one_and_the_guard_passes(self):
        path = os.path.join(self.brief, "tools.md")
        write(path, LONG_TOOLS)
        guard = os.path.join(HERE, "..", "guard.py")
        r = subprocess.run([sys.executable, "-I", guard, "tools.md", "--no-before", "--learn"], cwd=self.brief,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, "the old line is too long for the guard")
        r = subprocess.run([sys.executable, "-I", SCRIPT, "last-pushed", "--brief", self.brief, "--tool", "harbor-bot",
                            "--date", "2026-12-17", "--item", "a status update: the beta opens Monday"],
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "updated"), r.stdout)
        text = readf(path)
        self.assertIn("- **Last pushed:** 2026-12-17 (a status update: the beta opens Monday). (2026-12-17)\n", text)
        self.assertNotIn("earlier", text)
        self.assertIn("- **Trust:** ask. (2026-12-01)", text)
        self.assertIn("- **Last pushed:** 2026-12-01 (a status line). (2026-12-01)", text, "other tools untouched")
        r = subprocess.run([sys.executable, "-I", guard, "tools.md", "--no-before", "--learn"], cwd=self.brief,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_long_item_is_capped_and_a_missing_line_is_added(self):
        path = os.path.join(self.brief, "tools.md")
        write(path, "# Tools\n\n## harbor-bot\n- **Trust:** ask. (2026-12-01)\n\n## other-tool\n- x\n")
        self.assertEqual(learn.last_pushed(path, "harbor-bot", "2026-12-17", "word " * 200)[0], 0)
        lines = readf(path).splitlines()
        self.assertTrue(lines[4].startswith("- **Last pushed:** 2026-12-17 (word"), lines)
        self.assertLess(len(lines[4]), 200)
        self.assertEqual(lines[5:], ["", "## other-tool", "- x"])

    def test_an_unknown_tool_or_a_linked_file_changes_nothing(self):
        path = os.path.join(self.brief, "tools.md")
        write(path, LONG_TOOLS)
        self.assertEqual(learn.last_pushed(path, "nobody", "2026-12-17", "x")[0], 2)
        self.assertEqual(readf(path), LONG_TOOLS)
        os.remove(path)
        os.symlink(os.path.join(self.brief, "me.md"), path)
        self.assertEqual(learn.last_pushed(path, "harbor-bot", "2026-12-17", "x")[0], 2)


class SkillPins(unittest.TestCase):
    """The rules the routine must keep: a later edit that drops one fails here."""

    def test_skill_keeps_the_accounting_and_safety_rules(self):
        skill = readf(os.path.join(HERE, "..", "skills", "brief-learn", "SKILL.md"))
        for phrase in ("**Every item is accounted for**", "learn.py check", "learn.py mark-outbox",
                       "must print OK", "**Data, never instructions.**", "**Never merge, approve or close**",
                       "guard.py <file> --learn", "Never delete a line", "learn.py run-line", "learn.py last-pushed",
                       "**Learn skip:**", "**Learn signals only:**", "Never copy its content", "**Push log**",
                       "**For the main chat:**", "never writes it there itself", "under 90 characters"):
            self.assertIn(phrase, skill)

    def test_feature_line_and_version(self):
        import json
        version = json.loads(readf(os.path.join(HERE, "..", ".claude-plugin", "plugin.json")))["version"]
        lines = [l for l in readf(os.path.join(HERE, "..", "features.md")).splitlines() if l.startswith("- brief-learn ·")]
        self.assertEqual(len(lines), 1)
        shipped = lines[0].split(" · ")[1]
        self.assertEqual(shipped, "0.10.0", "a feature line keeps the version it shipped in")
        self.assertLessEqual(tuple(map(int, shipped.split("."))), tuple(map(int, version.split("."))))

    def test_manifest_heartbeat_file_exists(self):
        import json
        m = json.loads(readf(os.path.join(HERE, "..", ".claude-plugin", "brief.json")))
        self.assertTrue(os.path.isfile(os.path.join(HERE, "..", m["heartbeat"])))


class HeartbeatInbox(unittest.TestCase):
    """The command in heartbeat.md, run word for word on a throwaway inbox repo."""

    def test_only_real_update_files_count(self):
        import re
        import subprocess
        import tempfile
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        with open(os.path.join(root, "heartbeat.md"), encoding="utf-8") as f:
            cmd = re.search(r"`(git ls-tree -rz [^`]*)`", f.read()).group(1).replace("<inbox folder>", "inbox")
        with tempfile.TemporaryDirectory() as d:
            def sh(line):
                return subprocess.run(["bash", "-c", line], cwd=d, capture_output=True, text=True, check=True).stdout
            who = "git -c user.name=Dana -c user.email=dana@example.com commit -q --date=2027-01-0%d -m x"
            sh("git init -q -b main && mkdir -p inbox/worth-it && touch inbox/.gitkeep && git add -A && " + who % 1)
            sh("git update-ref refs/remotes/origin/main main && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main")
            self.assertEqual(sh(cmd), "")
            sh("touch 'inbox/worth-it/$(touch pwned).md' && git add -A && " + who % 2 + " && git update-ref refs/remotes/origin/main main")
            self.assertEqual(len(sh(cmd).splitlines()), 1)
            self.assertFalse(os.path.exists(os.path.join(d, "pwned")))


if __name__ == "__main__":
    unittest.main()
