"""The switch of the Message times option, and that the drawing part reads the same file."""
import importlib.util
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("brief_message_times", ROOT / "scripts" / "message_times.py")
mt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mt)


class MessageTimes(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        old = os.environ.get("HOME")
        os.environ["HOME"] = t.name
        self.addCleanup(lambda: os.environ.__setitem__("HOME", old) if old else os.environ.pop("HOME", None))
        self.file = Path(t.name) / ".local/state/brief/message-times"

    def run_mt(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = mt.main(["message_times.py", *argv])
        return code, out.getvalue().strip()

    def test_on_off_status(self):
        self.assertEqual(self.run_mt("status"), (0, "off"))
        self.assertEqual(self.run_mt("on"), (0, "message times: on"))
        self.assertTrue(self.file.is_file())
        self.assertEqual(self.run_mt("on"), (0, "message times: on"))
        self.assertEqual(self.run_mt("status"), (0, "on"))
        self.assertEqual(self.run_mt("off"), (0, "message times: off"))
        self.assertEqual(self.run_mt("off"), (0, "message times: off"))
        self.assertFalse(self.file.exists())

    def test_never_touches_something_else_in_its_place(self):
        self.file.mkdir(parents=True)
        for cmd in ("on", "off"):
            code, out = self.run_mt(cmd)
            self.assertEqual(code, 2)
            self.assertIn("PROBLEM", out)
        self.assertTrue(self.file.is_dir())

    def test_a_wrong_word_changes_nothing(self):
        self.assertEqual(self.run_mt("yes")[0], 2)
        self.assertFalse(self.file.exists())

    def test_the_drawing_part_reads_the_same_file(self):
        self.assertIn("/.local/state/brief/message-times`", (ROOT / "hooks" / "message-times.tsx").read_text())


if __name__ == "__main__":
    unittest.main()
