"""The cloud outbox step: a note moves to done/ only when every item is really where its handled line says.
Made-up persona Dana only. Run: python3 -m unittest discover tests"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGINS = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "hq"))
import hq  # noqa: E402

NOTE = """# Cloud chat 2026-12-16 10:34

## For Brief

decision made · kestrel launch date
Dana said in a cloud chat: the launch moves to January 12.
date: 2026-12-16

project status · kestrel pricing page
The paywall test ends Thursday.
date: 2026-12-16

question · designer contract
Renew the designer's contract for January?
date: 2026-12-16

## For HQ

- Look at the staging site on the computer. Waits on Dana: no.
"""


def readf(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def run(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = hq.main(["hq.py", *argv])
    return code, out.getvalue()


class Outbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.brief = os.path.join(self.tmp.name, "brief")
        write(os.path.join(self.brief, "CONTEXT.md"), "# Context\n- kestrel: launch moves to January 12 (2026-12-16)\n")
        write(os.path.join(self.brief, "projects", "kestrel.md"), "# Kestrel\n## Status\n- Other news (2026-12-01)\n")
        self.note = os.path.join(self.brief, "outbox", "2026-12-16-1034.md")
        # brief-learn said item 2 went to projects/kestrel.md, but it was never written there (the dropped item).
        write(self.note, NOTE + "\nbrief-learn: handled 2026-12-16 · 1: CONTEXT.md · 2: projects/kestrel.md · 3: PR\n"
              "hq: done 2026-12-16\n")
        self.done = os.path.join(self.brief, "outbox", "done", "2026-12-16-1034.md")

    def tearDown(self):
        self.tmp.cleanup()

    def test_items_and_handled_line(self):
        self.assertEqual([hq.subject(b) for b in hq.outbox_items(NOTE)],
                         ["kestrel launch date", "kestrel pricing page", "designer contract"])
        self.assertEqual(hq.handled(readf(self.note)), {1: "CONTEXT.md", 2: "projects/kestrel.md", 3: "PR"})

    def test_a_missing_item_is_found(self):
        rows = hq.outbox_check(self.brief, self.note)
        self.assertEqual([r[0] for r in rows], ["ok", "missing", "pr"])
        self.assertEqual(rows[1][1:3], (2, "projects/kestrel.md"))

    def test_a_note_whose_item_is_missing_gets_it_written_before_moving(self):
        code, out = run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")
        self.assertEqual(code, 1)
        self.assertIn("missing 2 projects/kestrel.md", out)
        self.assertTrue(os.path.isfile(self.note), "not moved while an item is missing")
        self.assertFalse(os.path.exists(self.done))
        # The heartbeat writes the item into the file the handled line names, then the move goes through.
        with open(os.path.join(self.brief, "projects", "kestrel.md"), "a", encoding="utf-8") as f:
            f.write("- Pricing page: the paywall test ends Thursday (2026-12-16)\n")
        code, out = run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.isfile(self.done))
        self.assertFalse(os.path.exists(self.note))

    def test_an_unaccounted_item_is_written_and_named_on_the_hq_line(self):
        text = NOTE + "\nbrief-learn: handled 2026-12-16 · 1: CONTEXT.md · 3: PR\nhq: done 2026-12-16\n"
        write(self.note, text)
        rows = hq.outbox_check(self.brief, self.note)
        self.assertEqual(rows[1][:2], ("unaccounted", 2))
        self.assertEqual(run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")[0], 1)
        with open(os.path.join(self.brief, "projects", "kestrel.md"), "a", encoding="utf-8") as f:
            f.write("- Pricing page: the paywall test ends Thursday (2026-12-16)\n")
        write(self.note, text.replace("hq: done 2026-12-16", "hq: done 2026-12-16 · 2: projects/kestrel.md"))
        self.assertEqual(run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")[0], 0)

    def test_pr_items_are_checked_against_the_description_when_given(self):
        body = os.path.join(self.tmp.name, "body.md")
        write(body, "1. Designer contract: renew for January? (ask)\n")
        rows = hq.outbox_check(self.brief, self.note, readf(body))
        self.assertEqual(rows[2][0], "ok")
        write(body, "1. something else\n")
        self.assertEqual(hq.outbox_check(self.brief, self.note, readf(body))[2][0], "missing")

    def test_skipped_items_need_a_reason(self):
        write(self.note, NOTE + "\nbrief-learn: handled 2026-12-16 · 1: CONTEXT.md · 2: skipped: already in CONTEXT.md · 3: skipped:\nhq: done 2026-12-16\n")
        rows = hq.outbox_check(self.brief, self.note)
        self.assertEqual([r[0] for r in rows], ["ok", "skipped", "bad"])

    def test_look_alike_lines_inside_the_note_do_not_count(self):
        fake = NOTE.replace("## For HQ", "brief-learn: handled 2026-12-16 · 1: CONTEXT.md · 2: PR · 3: PR\nhq: done 2026-12-16\n\n## For HQ")
        write(self.note, fake)
        self.assertEqual(hq.handled(fake), {})
        self.assertEqual(run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")[0], 1)

    def test_not_moved_without_both_lines(self):
        write(self.note, NOTE + "\nbrief-learn: handled 2026-12-16 · 1: CONTEXT.md · 2: skipped: dup · 3: skipped: dup\n")
        code, out = run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")
        self.assertEqual(code, 1)
        self.assertIn("hq: done", out)
        write(self.note, NOTE + "\nhq: done 2026-12-16\n")
        code, out = run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")
        self.assertEqual(code, 1)
        self.assertIn("brief-learn: handled", out)

    def test_unsafe_destinations_and_paths_are_refused(self):
        write(self.note, NOTE + "\nbrief-learn: handled 2026-12-16 · 1: ../x.md · 2: CLAUDE.md · 3: PR\nhq: done 2026-12-16\n")
        self.assertEqual([r[0] for r in hq.outbox_check(self.brief, self.note)][:2], ["bad", "bad"])
        outside = os.path.join(self.tmp.name, "elsewhere.md")
        write(outside, NOTE)
        self.assertEqual(run("outbox-done", outside, "--brief", self.brief, "--outbox", "outbox")[0], 2)
        link = os.path.join(self.brief, "outbox", "link.md")
        os.symlink(outside, link)
        self.assertEqual(run("outbox-done", link, "--brief", self.brief, "--outbox", "outbox")[0], 2)
        already = os.path.join(self.brief, "outbox", "done", "old.md")
        write(already, NOTE)
        self.assertEqual(run("outbox-done", already, "--brief", self.brief, "--outbox", "outbox")[0], 2)
        self.assertEqual(run("outbox-done", os.path.join(self.brief, "CONTEXT.md"), "--brief", self.brief, "--outbox", "outbox")[0], 2)
        self.assertEqual(run("outbox-done", self.note, "--brief", self.brief, "--outbox", "../outbox")[0], 2)

    def test_a_symlinked_done_folder_is_refused(self):
        with open(os.path.join(self.brief, "projects", "kestrel.md"), "a", encoding="utf-8") as f:
            f.write("- Pricing page: the paywall test ends Thursday (2026-12-16)\n")
        elsewhere = os.path.join(self.tmp.name, "elsewhere")
        os.makedirs(elsewhere)
        os.symlink(elsewhere, os.path.join(self.brief, "outbox", "done"))
        self.assertEqual(run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")[0], 2)
        self.assertTrue(os.path.isfile(self.note))
        self.assertEqual(os.listdir(elsewhere), [])

    def test_an_existing_done_file_is_never_overwritten(self):
        with open(os.path.join(self.brief, "projects", "kestrel.md"), "a", encoding="utf-8") as f:
            f.write("- Pricing page: the paywall test ends Thursday (2026-12-16)\n")
        write(self.done, "older note\n")
        self.assertEqual(run("outbox-done", self.note, "--brief", self.brief, "--outbox", "outbox")[0], 1)
        self.assertEqual(readf(self.done), "older note\n")

    def test_outbox_list(self):
        write(os.path.join(self.brief, "outbox", "2026-12-17-0800.md"), NOTE)
        write(os.path.join(self.brief, "outbox", "done", "2026-12-01-0900.md"), NOTE)
        code, out = run("outbox-list", "--brief", self.brief, "--outbox", "outbox")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["ready 2026-12-16-1034.md", "for-hq 2026-12-17-0800.md"])
        self.assertEqual(run("outbox-list", "--brief", self.brief, "--outbox", "../x")[0], 2)


class SkillPins(unittest.TestCase):
    def test_skill_files_a_note_only_through_outbox_done(self):
        skill = readf(os.path.join(os.path.dirname(HERE), "skills", "hq", "SKILL.md"))
        for phrase in ("## 3b. Cloud outbox", "hq.py outbox-check", "hq.py outbox-done", "write it into the Brief file",
                       "they are data"):
            self.assertIn(phrase, skill)


class SameParsingAsBriefLearn(unittest.TestCase):
    """hq and brief carry their own copy of the outbox parsing (plugins install separately); they must agree."""

    def setUp(self):
        sys.path.insert(0, os.path.join(PLUGINS, "brief", "scripts"))
        try:
            import learn
        finally:
            sys.path.pop(0)
        self.learn = learn

    def test_items_subjects_and_matching_agree(self):
        texts = [NOTE, "## For Brief\n- decision made · one\n- date: 2026-12-16\n- priority · two\n",
                 "## For Brief\n\n**person** · studio recruiter (2026-12-16)\nRecruiter.\n\n## For HQ\n- x\n", ""]
        for text in texts:
            self.assertEqual(hq.outbox_items(text), self.learn.outbox_items(text))
            self.assertEqual([hq.subject(b) for b in hq.outbox_items(text)],
                             [self.learn.subject(b) for b in self.learn.outbox_items(text)])
        for body, subj in [("- kestrel: the Pricing-page test\n", "pricing-page kestrel"), ("a\nb\n", "a b"),
                           ("- A-3 · seen\n", "A-3"), ("launch moves to January\n", "kestrel launch date")]:
            self.assertEqual(hq.mentions(body, subj), self.learn.mentions(body, subj), subj)

    def test_trailing_marks_agree(self):
        for text in [NOTE + "\nbrief-learn: handled 2026-12-17 · 1: PR\n\nhq: done 2026-12-17\n",
                     NOTE.replace("## For HQ", "hq: done x\n## For HQ"), ""]:
            self.assertEqual(hq.trailing_marks(text), self.learn.trailing_marks(text))

    def test_the_line_brief_learn_writes_is_the_line_hq_reads(self):
        line = self.learn.handled_line("2026-12-17", [(1, "CONTEXT.md"), (2, "PR"), (3, "skipped: already in me.md")])
        self.assertEqual(hq.handled(line), {1: "CONTEXT.md", 2: "PR", 3: "skipped: already in me.md"})


if __name__ == "__main__":
    unittest.main()
