"""Fixes from the 2026-12-17 code review: the data folder guard, the Photos setting, status on other state
files, Morning closing what it showed, the notices lock, odd dates in a chat, PDF names and the log mode.
Standard library only. Every name here is made up."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
SKILL = PLUGIN / "skills" / "group-digest"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
import chatparse  # noqa: E402
import digest  # noqa: E402
import notices  # noqa: E402
import settings  # noqa: E402

HOME = Path(_isolate.FAKE_HOME)
CFG = (Path(__file__).resolve().parent / "configs" / "format-1.md").read_text("utf-8")


def cli(script, *args, env=None):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *args], capture_output=True, text=True, env=e)
    return r.returncode, r.stdout + r.stderr


class DataFolderGuard(unittest.TestCase):
    def test_refuses_a_folder_with_other_things_in_it(self):
        proj = HOME / "code" / "my-project"
        (proj / "src").mkdir(parents=True)
        (proj / "app").mkdir()
        with self.assertRaisesRegex(settings.SettingsError, "already holds other things"):
            settings.check_data(proj)
        with self.assertRaises(settings.SettingsError):
            settings.set_data(str(proj))
        self.assertFalse((proj / settings.DATA_MARKER).exists())

    def test_accepts_new_empty_known_layout_or_marked(self):
        settings.check_data(HOME / "new-gd")                      # does not exist yet
        empty = HOME / "empty-gd"
        empty.mkdir()
        settings.check_data(empty)
        known = HOME / "known-gd"
        for d in ("private", "models", "venv", "wa-profile", "app"):
            (known / d).mkdir(parents=True)
        settings.check_data(known)
        marked = HOME / "marked-gd"
        marked.mkdir()
        (marked / "notes.txt").write_text("x")
        (marked / settings.DATA_MARKER).write_text("")
        settings.check_data(marked)

    def test_set_data_marks_the_folder(self):
        try:
            d = settings.set_data(str(HOME / "Family" / "gd-marked"))
            self.assertTrue((d / settings.DATA_MARKER).is_file())
            self.assertEqual(oct(d.stat().st_mode & 0o777), "0o700")
        finally:
            settings.pointer_file().unlink(missing_ok=True)

    def test_refuses_cloud_synced_folders(self):
        for sub in ("Library/Mobile Documents/com~apple~CloudDocs/gd", "Library/CloudStorage/Dropbox/gd"):
            with self.assertRaisesRegex(settings.SettingsError, "cloud-synced", msg=sub):
                settings.check_data(HOME / sub)


class PhotosSetting(unittest.TestCase):
    def test_each_value_parses_and_syncs(self):
        for mode in ("upload-then-delete", "keep", "both"):
            cfg = settings.parse_config(CFG.replace("- Photos: keep", f"- Photos: {mode}"))
            self.assertEqual(settings.problems(cfg), [], mode)
            self.assertEqual(settings.photos_mode(cfg), mode)
            self.assertEqual(settings.to_local(cfg, {})["photos"], mode)

    def test_missing_line_means_keep(self):
        cfg = settings.parse_config(CFG.replace("- Photos: keep\n", ""))
        self.assertEqual(settings.problems(cfg), [])
        self.assertEqual(settings.photos_mode(cfg), "keep")
        self.assertEqual(settings.photos_mode({}), "keep")

    def test_bad_values(self):
        out = " ".join(settings.problems(settings.parse_config(CFG.replace("- Photos: keep", "- Photos: delete"))))
        self.assertIn("photos must be upload-then-delete, keep or both", out)
        auto = CFG.replace("- Auto upload: no", "- Auto upload: yes")
        out = " ".join(settings.problems(settings.parse_config(auto)))
        self.assertIn("keep never uploads", out)
        self.assertEqual(settings.problems(settings.parse_config(auto.replace("Photos: keep", "Photos: both"))), [])
        out = " ".join(settings.problems(settings.parse_config(CFG + "\n")))
        self.assertEqual(out, "")
        far = CFG.replace("- Photos: keep", "- Photos: keep\n- Photos folder: /Volumes/x")
        self.assertIn("inside your home", " ".join(settings.problems(settings.parse_config(far))))
        mine = CFG.replace("- Photos: keep", "- Photos: keep\n- Photos folder: ~/Pictures/Kids")
        cfg = settings.parse_config(mine)
        self.assertEqual(settings.problems(cfg), [])
        self.assertEqual(settings.photos_folder(cfg), settings.home() / "Pictures" / "Kids")

    def test_setup_asks_the_question(self):
        setup = (PLUGIN / "commands" / "setup.md").read_text("utf-8")
        self.assertIn("where should they live?", setup)
        self.assertIn("- Photos: <upload-then-delete, keep or both>", setup)
        skill = (SKILL / "SKILL.md").read_text("utf-8")
        for mode in ("upload-then-delete", "keep", "both"):
            self.assertIn(f"`{mode}`", skill)


class DataFolderLine(unittest.TestCase):
    def test_the_line_is_not_in_the_template_and_is_flagged(self):
        self.assertNotIn("- Data folder:", (PLUGIN / "commands" / "setup.md").read_text("utf-8"))
        bad = CFG.replace("Format: 1\n", "Format: 1\n- Data folder: ~/elsewhere\n")
        self.assertIn("remove the 'Data folder' line", " ".join(settings.problems(settings.parse_config(bad))))


class StatusOnOtherState(unittest.TestCase):
    def test_list_and_odd_state_files_are_skipped(self):
        data = HOME / "status-data"
        st = data / "private" / "state"
        st.mkdir(parents=True)
        (st / "calendar.json").write_text(json.dumps([{"date": "2099-01-01", "title": "x"}]))
        (st / "notice-labels.json").write_text(json.dumps([{"group": "g"}]))
        (st / "deletion-labels.json").write_text("[]")
        (st / "albums.json").write_text(json.dumps({"https://photos.google.com/share/a": {"ids": []}}))
        (st / "gan-hachamaniyot.json").write_text(json.dumps({"group": "גן החמניות", "last": "2026-12-16T08:30:00"}))
        code, out = cli("digest.py", "status", env={"GROUP_DIGEST_DATA": str(data)})
        self.assertEqual(code, 0, out)
        self.assertNotIn("Traceback", out)
        groups = [l for l in out.splitlines() if l.startswith("GROUP:")]
        self.assertEqual(groups, ["GROUP: גן החמניות read up to 2026-12-16 08:30"])


class MorningClosesWhatItShowed(unittest.TestCase):
    def test_upload_and_status_items_are_marked_shown(self):
        text = (PLUGIN / "sections" / "morning.md").read_text("utf-8")
        self.assertIn("notices.py done --id <id> --status shown", text)
        self.assertRegex(text, r"`upload`[^\n]*`status`[^\n]*--status shown")

    def test_shown_closes_an_upload_item(self):
        t = Path(tempfile.mkdtemp())
        notices.FILE, notices.PRIVATE = t / "notices.json", t
        notices.STATE, notices.LABELS = t / "state", t / "state" / "notice-labels.json"
        notices.add_upload(3, "a", "u")
        nid = notices.load()[0]["id"]
        self.assertEqual(notices.done([nid], "shown"), 1)
        self.assertEqual([i for i in notices.load() if i["status"] == "new"], [])


class NoticesFile(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        notices.FILE, notices.PRIVATE = self.t / "notices.json", self.t
        notices.STATE, notices.LABELS = self.t / "state", self.t / "state" / "notice-labels.json"

    def test_damaged_file_stops_and_is_not_wiped(self):
        notices.FILE.write_text('{"items": [{"id": "a", "status": "new"')   # cut short
        with self.assertRaises(SystemExit):
            notices.add_status("x")
        self.assertEqual(notices.FILE.read_text(), '{"items": [{"id": "a", "status": "new"')

    def test_damaged_file_through_the_command_line(self):
        data = HOME / "dmg-data"
        (data / "private").mkdir(parents=True)
        (data / "private" / "notices.json").write_text("{not json")
        code, out = cli("notices.py", "list", env={"GROUP_DIGEST_DATA": str(data)})
        self.assertNotEqual(code, 0)
        self.assertIn("damaged", out)
        self.assertEqual((data / "private" / "notices.json").read_text(), "{not json")

    def test_writers_take_the_lock(self):
        held = []
        real = notices.save

        def spy(items):
            import fcntl
            with open(self.t / ".notices.lock", "a") as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    held.append(False)
                    fcntl.flock(f, fcntl.LOCK_UN)
                except OSError:
                    held.append(True)
            real(items)
        notices.save = spy
        try:
            notices.add_status("a")
            notices.add_upload(1, "a", "u")
            notices.add_messages("g", 1, self.t / "wa-inbox" / "x")
            notices.add_notices([{"date": "2099-01-01", "text": "יום פיג'מות", "group": "g"}])
            notices.done([notices.load()[0]["id"]], "shown")
        finally:
            notices.save = real
        self.assertEqual(held, [True] * 5)

    def test_concurrent_writers_lose_nothing(self):
        def add(i):
            for j in range(15):
                notices.add_status(f"{i}-{j}")
        ts = [threading.Thread(target=add, args=(i,)) for i in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(len(notices.load()), 60)
        self.assertEqual([p.name for p in self.t.iterdir() if p.name.endswith(".tmp")], [])

    def test_save_json_uses_its_own_temp_file(self):
        target = self.t / "x.json"
        (self.t / "x.tmp").write_text("someone else's temp file")
        digest.save_json(target, {"a": 1})
        self.assertEqual(json.loads(target.read_text()), {"a": 1})
        self.assertEqual((self.t / "x.tmp").read_text(), "someone else's temp file")
        self.assertEqual(oct(target.stat().st_mode & 0o777), "0o600")


class OddDatesInAChat(unittest.TestCase):
    def test_impossible_date_is_part_of_the_message(self):
        raw = ("[15/12/2026, 08:00:00] Teacher: מחר יום ספורט\n"
               "[31/02/2026, 09:00:00] this line only looks like a header\n"
               "[16/12/2026, 10:00:00] Teacher: להביא כובע\n")
        msgs = chatparse.parse(raw)
        self.assertEqual(len(msgs), 2)
        self.assertIn("this line only looks like a header", msgs[0].text)
        self.assertEqual(msgs[1].text, "להביא כובע")


class PdfNames(unittest.TestCase):
    def test_two_pdfs_in_one_message_get_two_names(self):
        import wa_browser
        a = wa_browser.doc_name("true_123@g.us_ABC", "מערכת שבועית.pdf")
        b = wa_browser.doc_name("true_123@g.us_ABC", "תפריט.pdf")
        self.assertNotEqual(a, b)
        self.assertRegex(a, r"^DOC-[0-9a-f]{10}\.pdf$")
        self.assertEqual(a, wa_browser.doc_name("true_123@g.us_ABC", "מערכת שבועית.pdf"))


class LogMode(unittest.TestCase):
    def test_secure_log_creates_and_tightens_to_600(self):
        old = os.umask(0o022)
        try:
            log = HOME / "Library" / "Logs" / "gd-test.log"
            settings.secure_log(log)
            self.assertEqual(oct(log.stat().st_mode & 0o777), "0o600")
            log.chmod(0o644)
            settings.secure_log(log)
            self.assertEqual(oct(log.stat().st_mode & 0o777), "0o600")
        finally:
            os.umask(old)

    def test_stop_leaves_the_log_private(self):
        import wa_run
        log = settings.paths()["log"]
        log.unlink(missing_ok=True)

        class WA:
            def screen_text(self):
                return "Something went wrong"
        t = Path(tempfile.mkdtemp())
        notices.FILE, notices.PRIVATE = t / "notices.json", t
        old = os.umask(0o022)
        try:
            self.assertEqual(wa_run.stop(WA(), "dialog", "start"), 1)
        finally:
            os.umask(old)
        self.assertEqual(oct(log.stat().st_mode & 0o777), "0o600")

    def test_run_scripts_create_the_log_private(self):
        for f in (SKILL / "launchd").glob("run-*.sh"):
            text = f.read_text()
            self.assertIn("umask 077", text, f.name)
            self.assertRegex(text, r'chmod 600 "\$LOG"', f.name)
            self.assertLess(text.index("umask 077"), text.index('>> "$LOG"'), f.name)


if __name__ == "__main__":
    unittest.main()
