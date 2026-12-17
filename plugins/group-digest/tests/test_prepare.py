"""Tests for unzipping and the "only new messages" mark. Standard library only.
Run: python3 -I -m unittest discover -s tests"""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import io
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"
sys.path.insert(0, str(SCRIPTS))
import digest  # noqa: E402

CHAT = "14/12/2026, 08:01 - גננת: שלום\n14/12/2026, 08:02 - גננת: IMG-1.jpg (קובץ מצורף)\n"


def make_zip(path: Path, entries: dict, links: dict | None = None):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
        for name, target in (links or {}).items():
            info = zipfile.ZipInfo(name)
            info.external_attr = (0o120777 << 16)
            z.writestr(info, target)


class TestExtract(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_traversal_and_absolute_names_are_flattened(self):
        zp = self.tmp / "a.zip"
        make_zip(zp, {"../../evil.txt": "x", "/abs/evil2.jpg": "y", "sub/ok.jpg": "z", "_chat.txt": CHAT})
        names = digest.extract(zp, self.tmp / "out")
        self.assertEqual(sorted(names), ["_chat.txt", "evil.txt", "evil2.jpg", "ok.jpg"])
        self.assertEqual({p.name for p in (self.tmp / "out").iterdir()}, set(names))
        self.assertFalse((self.tmp / "evil.txt").exists())

    def test_symlinks_and_mac_junk_skipped(self):
        zp = self.tmp / "b.zip"
        make_zip(zp, {"_chat.txt": CHAT, "__MACOSX/._x": "j", ".hidden": "h"}, links={"link.jpg": "/etc/passwd"})
        self.assertEqual(digest.extract(zp, self.tmp / "out"), ["_chat.txt"])

    def test_duplicate_base_names_kept_apart(self):
        zp = self.tmp / "c.zip"
        make_zip(zp, {"a/IMG.jpg": "1", "b/IMG.jpg": "2"})
        self.assertEqual(sorted(digest.extract(zp, self.tmp / "out")), ["IMG.jpg", "IMG~1.jpg"])


class TestFindChat(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def touch(self, *names, big=""):
        for n in names:
            (self.d / n).write_text("x" + (big if "notes" in n else ""))
        return list(names)

    def test_iphone_and_mac_chat_used_when_no_stem_match(self):
        names = self.touch("_chat.txt", "WhatsApp notes.txt", big="y" * 5000)
        self.assertEqual(digest.find_chat(self.d, names, "WhatsApp Chat - גן").name, "_chat.txt")

    def test_android_chat_named_like_zip(self):
        names = self.touch("WhatsApp Chat with גן.txt", "WhatsApp Chat with notes.txt", big="y" * 5000)
        self.assertEqual(digest.find_chat(self.d, names, "WhatsApp Chat with גן").name, "WhatsApp Chat with גן.txt")


class TestGroupName(unittest.TestCase):
    def test_names(self):
        self.assertEqual(digest.group_name("WhatsApp Chat with גן הכלניות"), "גן הכלניות")
        self.assertEqual(digest.group_name("WhatsApp Chat - כיתה א'2"), "כיתה א'2")
        self.assertEqual(digest.group_name("צ'אט WhatsApp עם גן"), "גן")
        self.assertEqual(digest.group_name("my export"), "my export")


class TestDocs(unittest.TestCase):
    """Needs pypdfium2 (the skill's venv); skipped with plain python3."""

    def test_pdf_text_extracted(self):
        try:
            import pypdfium2  # noqa: F401
        except ImportError:
            self.skipTest("pypdfium2 not installed")
        tmp = Path(tempfile.mkdtemp())
        (tmp / "w.txt").write_text("יום ראשון 21.12: להביא קופסת קרטון\n", "utf-8")
        pdf = subprocess.run(["/usr/sbin/cupsfilter", str(tmp / "w.txt")], capture_output=True).stdout
        (tmp / "week.pdf").write_bytes(pdf)
        env = dict(os.environ, GROUP_DIGEST_DATA=str(tmp / "home"), HOME=str(Path(tmp / "home").parent))
        r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "digest.py"), "docs", "--work", str(tmp / "w"),
                            "--pdf", str(tmp / "week.pdf")], capture_output=True, text=True, env=env)
        self.assertIn("DOC 1: week.pdf", r.stdout)
        self.assertIn("קופסת קרטון", (tmp / "w" / "docs" / "1.txt").read_text("utf-8"))


class TestOnlyNew(unittest.TestCase):
    def run_cli(self, home, *args):
        env = dict(os.environ, GROUP_DIGEST_DATA=str(home), HOME=str(Path(home).parent))
        r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "digest.py"), *args],
                           capture_output=True, text=True, env=env)
        return r.stdout + r.stderr

    def test_second_run_reads_only_new(self):
        tmp = Path(tempfile.mkdtemp())
        home = tmp / "home"
        z1 = tmp / "one" / "WhatsApp Chat with גן.zip"
        z1.parent.mkdir()
        make_zip(z1, {"WhatsApp Chat with גן.txt": CHAT, "IMG-1.jpg": "x"})
        out = self.run_cli(home, "prepare", str(z1), "--work", str(tmp / "w1"))
        self.assertIn("MESSAGES: 2 new of 2", out)
        self.assertIn("1 image", out)
        self.assertIn("DELETED", self.run_cli(home, "finish", "--work", str(tmp / "w1")))
        self.assertFalse((tmp / "w1").exists())

        more = CHAT + "14/12/2026, 08:02 - הורה: עוד באותה דקה\n15/12/2026, 09:00 - גננת: מחר חופש\n"
        z2 = tmp / "two" / "WhatsApp Chat with גן.zip"
        z2.parent.mkdir()
        make_zip(z2, {"WhatsApp Chat with גן.txt": more})
        out = self.run_cli(home, "prepare", str(z2), "--work", str(tmp / "w2"))
        self.assertIn("MESSAGES: 2 new of 4", out)
        text = (tmp / "w2" / "messages.txt").read_text("utf-8")
        self.assertIn("עוד באותה דקה", text)
        self.assertIn("מחר חופש", text)
        self.assertNotIn("שלום", text)

    def test_finish_deletes_scratch_and_trashes_zip(self):
        tmp = Path(tempfile.mkdtemp())
        home, trash = tmp / "home", tmp / "trash"
        zp = tmp / "dl" / "WhatsApp Chat - גן.zip"
        zp.parent.mkdir()
        make_zip(zp, {"_chat.txt": CHAT, "IMG-1.jpg": "x" * 5000})
        self.run_cli(home, "prepare", str(zp), "--work", str(tmp / "w"))
        self.assertTrue((tmp / "w" / "export" / "IMG-1.jpg").exists())
        env = dict(os.environ, GROUP_DIGEST_DATA=str(home), HOME=str(Path(home).parent), GROUP_DIGEST_TRASH=str(trash))
        r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "digest.py"), "finish", "--work", str(tmp / "w"),
                            "--trash-zip"], capture_output=True, text=True, env=env)
        self.assertFalse((tmp / "w").exists())          # scratch gone
        self.assertFalse(zp.exists())                   # zip moved...
        self.assertTrue((trash / zp.name).exists())     # ...to the Trash, not deleted
        self.assertIn("ZIP_TRASHED", r.stdout)
        self.assertIn("FREED:", r.stdout)

    def test_refuses_non_empty_work_folder(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "w").mkdir()
        (tmp / "w" / "x").write_text("keep me")
        zp = tmp / "a.zip"
        make_zip(zp, {"_chat.txt": CHAT})
        self.assertIn("not empty", self.run_cli(tmp / "home", "prepare", str(zp), "--work", str(tmp / "w")))
        self.assertTrue((tmp / "w" / "x").exists())

    def test_finish_refuses_random_folder(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "w").mkdir()
        (tmp / "w" / "meta.json").write_text('{"slug": "x", "group": "x", "last": "2026-01-01T00:00:00", "seen_at_last": 1}')
        out = self.run_cli(tmp / "home", "finish", "--work", str(tmp / "w"))
        self.assertIn("refusing", out)
        self.assertTrue((tmp / "w").exists())


if __name__ == "__main__":
    unittest.main()
