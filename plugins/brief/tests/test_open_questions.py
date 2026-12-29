"""The open-questions list: on, off, add, remove, and one shared path with hq's sync and the strip.
Made-up persona Dana only."""
import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ROOT.parent


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


oq = load(ROOT / "scripts" / "open_questions.py", "brief_open_questions")


class OpenQuestions(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name
        self.file = os.path.join(self.dir, "open-questions.json")
        os.environ["BRIEF_OPEN_QUESTIONS"] = self.file
        self.addCleanup(os.environ.pop, "BRIEF_OPEN_QUESTIONS", None)

    def run_oq(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = oq.main(["open_questions.py", *argv])
        return code, out.getvalue()

    def items(self):
        with open(self.file) as f:
            return json.load(f)

    def test_off_by_default_adds_nothing(self):
        q = os.path.join(self.dir, "q.json")
        with open(q, "w") as f:
            json.dump({"q": "Send the draft to Dana?"}, f)
        self.assertEqual(self.run_oq("add", "--file", q), (0, ""))
        self.assertFalse(os.path.exists(self.file))
        self.assertEqual(self.run_oq("status")[1].strip(), "off")

    def test_on_add_remove_off(self):
        self.run_oq("on")
        q = os.path.join(self.dir, "q.json")
        with open(q, "w") as f:
            json.dump({"q": "Send the draft to Dana?", "answers": ["Send", "Not yet"], "src": "chat:draft"}, f)
        self.run_oq("add", "--file", q)
        self.assertEqual(self.items()[0]["answers"], ["Send", "Not yet"])
        self.assertEqual(self.run_oq("status")[1].strip(), "on, 1 waiting")
        self.run_oq("remove", "--src", "chat:draft")
        self.assertEqual(self.items(), [])
        for name in ("open-questions-dismissed.json", "open-questions-morning-2026-12-22", "open-questions-cards.json",
                     "open-questions-empty.json", "open-questions-empty.json.s1.tmp",
                     "open-questions-answered.json", "open-questions-answered.json.s1.tmp",
                     "open-questions.json.s1.tmp",
                     "other-tool.json"):
            open(os.path.join(self.dir, name), "w").close()
        self.run_oq("off")
        self.assertEqual(sorted(os.listdir(self.dir)), ["other-tool.json", "q.json"])

    def test_a_folder_named_as_the_list_is_refused(self):
        os.mkdir(self.file)
        self.assertEqual(self.run_oq("off")[0], 2)
        self.assertTrue(os.path.isdir(self.file))

    def test_a_half_written_list_is_never_written_over(self):
        with open(self.file, "w") as f:
            f.write('[{"q": "Send the draft?"')
        self.assertEqual(self.run_oq("remove", "--src", "x")[0], 1)
        with open(self.file) as f:
            self.assertIn("Send the draft?", f.read())


class OnePath(unittest.TestCase):
    """The strip, brief's script and hq's sync must read and write the same file."""

    def test_all_three_agree(self):
        hq = load(PLUGINS / "hq" / "scripts" / "open_questions_sync.py", "hq_sync")
        saved = os.environ.pop("BRIEF_OPEN_QUESTIONS", None)
        try:
            self.assertEqual(oq.paths(), hq.paths()[:3])
            os.environ["BRIEF_OPEN_QUESTIONS"] = "/tmp/dana/q.json"
            self.assertEqual(oq.paths(), hq.paths()[:3])
            self.assertEqual(oq.paths()[2], "/tmp/dana/q-dismissed.json")
            os.environ["BRIEF_OPEN_QUESTIONS"] = "~/q.json"
            self.assertEqual(oq.paths()[1], os.path.expanduser("~/q.json"))
            self.assertEqual(oq.paths(), hq.paths()[:3])
            os.environ["BRIEF_OPEN_QUESTIONS"] = "q.json"
            self.assertTrue(oq.paths()[1].endswith("/.local/state/brief/open-questions.json"))
            self.assertEqual(oq.paths(), hq.paths()[:3])
        finally:
            os.environ.pop("BRIEF_OPEN_QUESTIONS", None)
            if saved is not None:
                os.environ["BRIEF_OPEN_QUESTIONS"] = saved
        module = (ROOT / "hooks" / "open-questions.tsx").read_text()
        self.assertIn("/.local/state/brief/open-questions.json", module)
        self.assertIn("'BRIEF_OPEN_QUESTIONS'", module)
        self.assertTrue(re.search(r"-dismissed\.json", module))
        self.assertIn("'-cards.json'", module)  # the names `off` deletes
        self.assertIn("'-empty.json'", module)
        self.assertIn("'-answered.json'", module)
        self.assertEqual(hq.answered_file("/tmp/dana/q.json"), "/tmp/dana/q-answered.json")
        self.assertEqual(oq.context_of(["a\nb\u202e", 5, " ", "c" * 300, "d", "e"]), ["a b", "c" * 200, "d"])
        self.assertEqual(oq.context_of("text"), hq.context_of("text"))


if __name__ == "__main__":
    unittest.main()
