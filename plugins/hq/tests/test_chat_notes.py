"""Chat notes: what HQ reads from the person's own Brief chats. Made-up chats in a temporary folder only."""
import contextlib
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import chat_notes  # noqa: E402

HUMAN = {"kind": "human"}


class ChatNotes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = os.path.realpath(self.tmp.name)
        self.brief = os.path.join(d, "Dev", "my brief")
        os.makedirs(self.brief)
        self.folder = os.path.join(d, "claude", "projects", re.sub(r"[^A-Za-z0-9]", "-", self.brief))
        os.makedirs(self.folder)
        old = {k: os.environ.get(k) for k in ("CLAUDE_CONFIG_DIR", "BRIEF_HQ_STATE")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in old.items()])
        os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(d, "claude")
        os.environ["BRIEF_HQ_STATE"] = os.path.join(d, "state")

    def add(self, text, chat="a", kind="user", hours=0, end="\n", **more):
        at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        if kind == "user":
            more.setdefault("origin", HUMAN)
        line = json.dumps({"type": kind, "timestamp": at, "message": {"role": kind, "content": text}, **more}, ensure_ascii=False)
        with open(os.path.join(self.folder, chat + ".jsonl"), "a", encoding="utf-8") as f:
            f.write(line + end)

    def run_it(self, what="new"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(chat_notes.main(["chat_notes.py", what, "--brief", self.brief]), 0)
        return out.getvalue()

    def test_prints_until_done_then_only_what_is_new(self):
        self.add("Launch moves to May")
        self.add("Noted, May it is", kind="assistant")
        first = self.run_it()
        self.assertIn("person] Launch moves to May", first)
        self.assertIn("claude] Noted, May it is", first)
        self.assertEqual(self.run_it(), first)  # not filed yet: it comes again
        self.run_it("done")
        self.assertEqual(self.run_it(), "")
        self.add("And the price stays")
        again = self.run_it()
        self.assertIn("And the price stays", again)
        self.assertNotIn("Launch", again)

    def test_a_message_that_arrives_between_new_and_done_is_not_lost(self):
        self.add("one")
        self.run_it()
        self.add("two")
        self.run_it("done")
        self.assertIn("two", self.run_it())

    def test_only_what_people_and_claude_wrote(self):
        self.add("hello")
        self.add("from a task", origin={"kind": "task-notification"})
        self.add("from another session", origin={"kind": "peer"})
        self.add("meta", isMeta=True)
        self.add("summary", isCompactSummary=True)
        self.add("<bash-input>export X=1</bash-input>")
        self.add("Base directory for this skill: x")
        self.add([{"type": "tool_result", "content": "tool output"}, {"type": "image", "source": {}}])
        self.add([{"type": "thinking", "thinking": "private thought"}, {"type": "tool_use", "input": {"command": "ls"}}], kind="assistant")
        self.add("<system-reminder>app note</system-reminder>typed after it")
        self.add("unmarked", origin=None)
        out = self.run_it()
        self.assertEqual(re.findall(r"^\[\S+ (\w+)\] (.*)$", out, re.M),
                         [("person", "hello"), ("person", "typed after it"), ("unconfirmed", "unmarked")])

    def ask(self, id="q1", name="AskUserQuestion"):
        self.add([{"type": "tool_use", "id": id, "name": name, "input": {}}], kind="assistant")

    def answer(self, id="q1", text="In May"):
        self.add([{"type": "tool_result", "tool_use_id": id, "content": "x"}], origin=None,
                 toolUseResult={"questions": [], "answers": {"When do we launch?": text, "Odd": 3}})

    def test_answers_given_with_buttons_are_the_persons(self):
        self.ask()
        self.answer()
        self.assertIn("person] Asked: When do we launch?\nAnswered: In May", self.run_it())

    def test_a_question_answered_after_the_last_check(self):
        self.ask()
        self.add("asked above", kind="assistant")
        self.run_it()
        self.run_it("done")
        self.answer()
        self.assertIn("person] Asked: When do we launch?", self.run_it())

    def test_another_tools_result_is_never_the_persons_answer(self):
        self.ask(name="SomeOtherTool")
        self.answer()
        out = self.run_it()
        self.assertNotIn("person]", out)
        self.assertIn("unconfirmed] Asked", out)

    def test_scheduled_chats_are_left_out(self):
        self.add('<scheduled-task name="hq">run hq</scheduled-task>', chat="s", origin={"kind": "task-notification", "subkind": "scheduled-trigger"})
        self.add("a quiet hour", chat="s", kind="assistant")
        self.add('<scheduled-task name="old">x</scheduled-task>', chat="t", origin=None)
        self.add("another", chat="t", kind="assistant")
        self.assertEqual(self.run_it(), "")

    def test_first_run_reads_one_day(self):
        self.add("last week", hours=170)
        self.add("this morning", hours=3)
        out = self.run_it()
        self.assertIn("this morning", out)
        self.assertNotIn("last week", out)

    def test_after_days_off_nothing_is_skipped(self):
        self.add("before", hours=100)
        self.run_it()
        self.run_it("done")
        with open(os.path.join(os.environ["BRIEF_HQ_STATE"], "chats-read.json"), "w") as f:
            json.dump({"done": {"a.jsonl": 0}, "printed": {}}, f)
        self.assertIn("before", self.run_it())

    def test_a_half_written_line_waits(self):
        self.add("whole")
        self.add("half", end="")
        self.assertNotIn("half", self.run_it())
        self.run_it("done")
        with open(os.path.join(self.folder, "a.jsonl"), "a") as f:
            f.write("\n")
        self.assertIn("half", self.run_it())

    def test_long_chats_come_in_pieces(self):
        for i in range(12):
            self.add("part%d " % i + "x" * 7000)
        seen = ""
        for _ in range(4):
            got = self.run_it()
            seen += got
            self.run_it("done")
            if "MORE" not in got:
                break
        self.assertEqual(re.findall(r"part(\d+) ", seen), [str(i) for i in range(12)])

    def test_a_huge_message_is_cut_and_says_so(self):
        self.add("y" * 200000)
        out = self.run_it()
        self.assertLess(len(out), 9000)
        self.assertIn("[cut: 192000 more characters]", out)

    def test_keys_and_passwords_are_hidden(self):
        for secret in ("ghp_" + "a1" * 15, "sk-" + "b2" * 15, "123456789:" + "c3" * 18, "password: hunter22", "הסיסמה: abcd1234",
                       "https://dana:pa55word@example.com/x"):
            self.add("use " + secret + " now")
        out = self.run_it()
        self.assertEqual(out.count("[hidden]"), 6)
        for piece in ("a1a1", "b2b2", "c3c3", "hunter22", "abcd1234", "pa55word"):
            self.assertNotIn(piece, out)

    def test_other_folders_are_never_read(self):
        other = self.folder + "-web"
        os.makedirs(other)
        with open(os.path.join(other, "b.jsonl"), "w") as f:
            f.write(json.dumps({"type": "user", "origin": HUMAN, "timestamp": "2999", "message": {"content": "elsewhere"}}) + "\n")
        os.symlink(os.path.join(other, "b.jsonl"), os.path.join(self.folder, "b.jsonl"))
        self.assertEqual(self.run_it(), "")

    def test_state_holds_no_text_and_bad_state_starts_over(self):
        self.add("a private plan")
        self.run_it()
        path = os.path.join(os.environ["BRIEF_HQ_STATE"], "chats-read.json")
        with open(path) as f:
            self.assertNotIn("private plan", f.read())
        for bad in ("{", "[]", '{"done": {"a.jsonl": "x"}}', '{"done": {"a.jsonl": 99999999}}'):
            with open(path, "w") as f:
                f.write(bad)
            self.assertIn("a private plan", self.run_it())

    def test_odd_lines_are_skipped(self):
        with open(os.path.join(self.folder, "a.jsonl"), "w") as f:
            f.write('not json\n[]\n{"type": "user"}\n{"type": "user", "message": "x"}\n{"type": "assistant", "message": {"content": [null, 3]}}\n')
        self.add("still read")
        self.assertIn("still read", self.run_it())


if __name__ == "__main__":
    unittest.main()
