"""The board check's bookkeeping: when it is due, what it logs, what Morning and the heartbeat hear.
No test opens a board or the network."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN / "skills" / "group-digest" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import board  # noqa: E402
import board_read  # noqa: E402
import notices  # noqa: E402
import settings  # noqa: E402

CFG = (Path(__file__).resolve().parent / "configs" / "format-1.md").read_text("utf-8")
ON = CFG.replace("- Album run:", "- Board: https://board.example/x\n- Board group: Class 2B\n- Board check: 19:30\n- Album run:")
LOCAL = {"auto_upload": "yes", "board": "https://board.example/x", "board_group": "Class 2B", "board_check": "19:30",
         "people": {settings.slug("Class 2B"): ["kid1"]}}


def t(s):
    return datetime.fromisoformat(s)


class Config(unittest.TestCase):
    def test_line_is_optional_and_checked(self):
        self.assertEqual(settings.problems(settings.parse_config(CFG)), [])
        self.assertEqual(settings.problems(settings.parse_config(ON)), [])
        self.assertIn("board check must be HH:MM or off",
                      settings.problems(settings.parse_config(ON.replace("check: 19:30", "check: evening"))))
        alone = settings.parse_config(ON.replace("- Board: https://board.example/x\n", ""))
        self.assertIn("board check needs Board and Board group", settings.problems(alone))

    def test_known_events_is_hide_or_show(self):
        for value, bad in (("hide", False), ("show", False), ("yes", True)):
            cfg = settings.parse_config(CFG.replace("- Photos: keep\n", f"- Photos: keep\n- Known events: {value}\n"))
            self.assertEqual("known events must be hide or show" in settings.problems(cfg), bad, value)

    def test_a_notice_left_out_is_not_the_persons_answer(self):
        text = (Path(__file__).resolve().parents[1] / "sections" / "morning.md").read_text("utf-8")
        part = text.split("**Already in the calendar**")[1].split("**Shown once:**")[0]
        for words in ("--status known", "reopen --id", "Known events: hide", "never hidden on a guess", "not shown: <event>", "accepted",
                      "same child or group", "`keep`"):
            self.assertIn(words, part)

    def test_a_notice_left_out_can_come_back_and_be_answered(self):
        notices.add_notices([{"type": "notice", "date": "2027-03-04", "group": "Class 2B", "text": "Known sports day",
                              "kind": "event"}])
        nid = [it["id"] for it in notices.load() if it.get("text") == "Known sports day"][0]
        labels = notices.load_json(notices.LABELS, [])
        self.assertEqual(notices.done([nid], "known"), 1)
        self.assertEqual(notices.load_json(notices.LABELS, []), labels, "not the person's answer")
        self.assertIn(nid, [it["id"] for it in notices.hidden()])
        self.assertEqual(notices.reopen([nid]), 1)
        it = [it for it in notices.load() if it["id"] == nid][0]
        self.assertEqual((it["status"], it["keep"]), ("new", True))
        self.assertEqual(notices.done([nid], "irrelevant"), 1)
        self.assertEqual(notices.reopen([nid]), 0, "an answered notice stays answered")

    def test_a_safety_notice_or_one_asked_back_is_never_left_out(self):
        notices.add_notices([{"type": "notice", "date": "2027-03-05", "group": "Class 2B", "text": "Known trip, bring a hat",
                              "kind": "safety"},
                             {"type": "notice", "date": "2027-03-06", "group": "Class 2B", "text": "Known play",
                              "kind": "event"}])
        ids = {it["text"]: it["id"] for it in notices.load()}
        self.assertEqual(notices.done([ids["Known trip, bring a hat"]], "known"), 0)
        play = ids["Known play"]
        self.assertEqual(notices.done([play], "known"), 1)
        self.assertEqual(notices.reopen([play]), 1)
        self.assertEqual(notices.done([play], "known"), 0, "asked back stays shown")
        self.assertEqual(notices.done([play], "seen"), 1, "the person can still answer it")

    def test_every_setting_the_script_reads_is_in_the_manifest(self):
        manifest = json.loads((Path(__file__).resolve().parents[1] / ".claude-plugin" / "brief.json").read_text("utf-8"))
        said = {o["setting"].lower() for o in manifest["options"]} | {s.lower() for s in manifest["settings"]}
        self.assertEqual(set(settings.KEYS), said)

    def test_removing_the_line_turns_it_off(self):
        on = settings.to_local(settings.parse_config(ON), {})
        self.assertEqual(on["board_check"], "19:30")
        off = settings.to_local(settings.parse_config(ON.replace("- Board check: 19:30\n", "")), on)
        self.assertEqual(off["board_check"], "off")
        self.assertIn("off", board.off_reason(off))


class Due(unittest.TestCase):
    def done(self, last, now):
        return board.is_done({"last_ok": last}, "19:30", t(now))

    def test_once_a_day(self):
        self.assertFalse(board.is_done({}, "19:30", t("2027-03-08T19:30:00")))
        self.assertTrue(self.done("2027-03-08T19:31:00", "2027-03-08T21:00:00"))
        self.assertTrue(self.done("2027-03-08T19:31:00", "2027-03-09T08:00:00"))   # a late start next morning
        self.assertFalse(self.done("2027-03-08T19:31:00", "2027-03-09T19:30:00"))

    def test_a_midday_check_does_not_cancel_the_evening_one(self):
        self.assertFalse(self.done("2027-03-08T10:00:00", "2027-03-08T19:30:00"))

    def test_a_run_a_few_minutes_early_counts(self):
        self.assertFalse(self.done("2027-03-07T19:31:00", "2027-03-08T19:25:00"))
        self.assertTrue(self.done("2027-03-08T19:25:00", "2027-03-08T19:30:00"))


class Health(unittest.TestCase):
    def h(self, state, now="2027-03-09T08:00:00", cfg=LOCAL):
        return board.health(cfg, state, t(now)).split(":")[0]

    def test_states(self):
        self.assertEqual(self.h({}, cfg={}), "OFF")
        self.assertEqual(self.h({}), "NEVER")
        self.assertEqual(self.h({"last_ok": "2027-03-08T19:31:00"}), "OK")
        self.assertEqual(self.h({"last_ok": "2027-03-07T19:31:00"}), "LATE")
        self.assertEqual(self.h({"last_ok": "2027-03-07T19:31:00"}, "2027-03-08T21:00:00"), "OK")  # still in grace
        bad = {"last_ok": "2027-03-07T19:31:00", "last_fail": "2027-03-08T19:31:00", "why": "captcha"}
        self.assertEqual(board.health(LOCAL, bad, t("2027-03-09T08:00:00")), "FAILED: captcha")
        self.assertEqual(self.h({**bad, "last_ok": "2027-03-08T20:00:00"}), "OK")


class Runs(unittest.TestCase):
    def setUp(self):
        board.private_dirs()
        board.save_json(board.CONFIG, LOCAL)
        for f in (board.FILE, notices.FILE, settings.paths()["log"]):
            f.unlink(missing_ok=True)

    def cli(self, *args):
        import contextlib
        import io
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["board.py", *args]), contextlib.redirect_stdout(out):
            code = board.main()
        return code, out.getvalue()

    def test_start_then_done_then_nothing(self):
        out = self.cli("start")[1]
        self.assertIn("CHECK\nBOARD=https://board.example/x\nGROUP=Class 2B\nCHILD=kid1", out)
        self.cli("done", "--notices", "2")
        self.assertTrue(self.cli("start")[1].startswith("DONE"))
        self.assertTrue(self.cli("start", "--force")[1].startswith("CHECK"))
        self.assertIn("BOARD: checked, 2 new notices", settings.paths()["log"].read_text())
        self.assertNotIn("board.example", settings.paths()["log"].read_text())

    def test_off_by_default_but_works_when_asked(self):
        board.save_json(board.CONFIG, {**LOCAL, "board_check": "off"})
        self.assertTrue(self.cli("start")[1].startswith("OFF"))
        self.assertTrue(self.cli("start", "--force")[1].startswith("CHECK"))
        board.save_json(board.CONFIG, {})
        self.assertTrue(self.cli("start", "--force")[1].startswith("OFF"))

    def test_a_failure_reaches_morning_once_until_it_changes(self):
        waiting = lambda: [i["text"] for i in notices.load()]  # noqa: E731
        self.cli("failed", "--why", "captcha")
        self.cli("failed", "--why", "captcha")
        self.assertEqual(waiting(), ["The kindergarten's board was not read: it shows a security check."])
        self.cli("failed", "--why", "sign-in")
        self.assertEqual(len(waiting()), 2)
        self.cli("done")
        with mock.patch.object(board, "now_text", lambda: "2999-01-01T00:00:00"):
            self.cli("failed", "--why", "sign-in")   # broken again after a good check: say it again
        self.assertEqual(len(waiting()), 3)
        self.assertEqual(settings.paths()["log"].read_text().count("ERROR: not read"), 4)

    def test_only_album_links_reach_the_photo_run(self):
        host = "photos.app.goo.gl"   # made-up links, put together here: the leak gate stops whole album links
        good = f"https://{host}/AbC_1-2"
        f = Path(_isolate.FAKE_HOME) / "links.json"
        f.write_text(json.dumps([good, good, f"https://evil.example/{host}/x", "--work", 7,
                                 good + "\n--group", f"http://{host}/x", good + ";rm -rf x"]))
        with mock.patch.object(board.subprocess, "run") as run:
            run.return_value.returncode = 0
            code, out = self.cli("photos", "--file", str(f))
        self.assertEqual(code, 0)
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[cmd.index("--link") + 1:], [good])
        self.assertIn("1 albums, 6 links left out", out)
        self.assertIn("WARN: 6 links", settings.paths()["log"].read_text())
        f.write_text('{"a": 1}')
        with self.assertRaises(SystemExit):
            self.cli("photos", "--file", str(f))


    def test_links_as_phones_share_them(self):
        short, long = "https://" + "photos.app.goo.gl", "https://" + "photos.google.com"
        for x, want in ((f"{short}/Ab1?g_st=ic", f"{short}/Ab1"), (f"{short}/Ab1/", f"{short}/Ab1"),
                        (f"{long}/u/0/share/Ab1?pli=1&key=K_2", f"{long}/share/Ab1?key=K_2"),
                        (f"{long}/share/Ab1?key=K2&pli=1", f"{long}/share/Ab1?key=K2"),
                        (f"{long}/album/Ab1", None), (f"{short}:443@evil.example/Ab1", None),
                        (f"{short}.evil.example/Ab1", None), (f"{short}/a/b", None), ("https://[x", None)):
            self.assertEqual(board.album_link(x), want, x)

    def links_file(self):
        f = Path(_isolate.FAKE_HOME) / "links.json"
        f.write_text(json.dumps(["https://" + "photos.app.goo.gl" + "/Ab1"]))
        return str(f)

    def test_a_failed_album_is_not_a_failed_board(self):
        with mock.patch.object(board.subprocess, "run") as run:
            run.return_value.returncode = 1
            self.assertEqual(self.cli("photos", "--file", self.links_file())[0], 0)
            self.cli("photos", "--file", self.links_file())
            self.assertEqual(len(notices.load()), 1)   # said once while it lasts
            run.return_value.returncode = 0
            self.cli("photos", "--file", self.links_file())
        self.cli("done")
        self.assertFalse(board.load_json(board.FILE, {})["albums_failed"])
        self.assertIn("was read, but", notices.load()[0]["text"])

    def test_auto_upload_off_says_albums_wait(self):
        board.save_json(board.CONFIG, {**LOCAL, "auto_upload": "no"})
        with mock.patch.object(board.subprocess, "run") as run:
            out = self.cli("photos", "--file", self.links_file())[1]
            self.cli("photos", "--file", self.links_file())
            run.assert_not_called()
        self.assertIn("not checked: Auto upload is no", out)
        self.assertEqual(len(notices.load()), 1)   # the same album is mentioned once

    def new(self, *posts):
        f = Path(_isolate.FAKE_HOME) / "posts.json"
        f.write_text(json.dumps(posts))
        return json.loads(self.cli("posts", "--file", str(f))[1].split("NEW: ")[1])

    def test_a_post_is_new_only_once(self):
        a, b = ["11", "2026-12-17T10:00:00.123Z"], ["12", "2026-12-14T10:00:00.123Z"]
        self.assertEqual(self.new(a, b), ["11", "12"])
        self.cli("failed", "--why", "error")   # not finished: they are still new
        self.assertEqual(self.new(a, b), ["11", "12"])
        self.cli("done")
        self.assertEqual(self.new(b, a), [])
        self.cli("done")
        # the same post edited (another picture under the same title), and a new post
        edited = ["11", "2026-12-18T10:00:00.123Z"]
        self.assertEqual(self.new(edited, b, ["13", "2026-12-18T11:00:00.123Z"]), ["11", "13"])

    def test_posts_in_another_form_are_an_error(self):
        f = Path(_isolate.FAKE_HOME) / "posts.json"
        for bad in (["text"], [["1", "yesterday"]], [["x; rm", "2026-01-01T10:00:00Z"]], [["1"]]):
            f.write_text(json.dumps(bad))
            with self.assertRaises(SystemExit):
                self.cli("posts", "--file", str(f))

    def test_a_broken_config_is_not_called_off(self):
        with mock.patch.object(settings, "sync_if_changed", return_value="not synced: x"):
            self.assertIn("BOARD_FAILED", self.cli("start")[1])
        self.assertIn("has a problem", notices.load()[0]["text"])


PADLET = "https://padlet.com/x/y"


class FakeChrome:
    """Stands in for playwright: one page, whose answers the test sets."""
    def __init__(self, url=PADLET, found=None, ok=True, text="", launch=True, opens=True):
        self.url, self.found, self.ok, self.text, self.launches, self.opens = url, found, ok, text, launch, opens
        self.ran, self.closed, self.route_fn, self.chromium = [], False, None, self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def launch(self, channel, headless):
        assert channel == "chrome" and headless
        if not self.launches:
            raise RuntimeError("no Chrome")
        return self

    def new_page(self, service_workers):
        assert service_workers == "block"
        return self

    def close(self):
        self.closed = True

    def route(self, _pattern, fn):
        self.route_fn = fn

    def goto(self, _url, **_kw):
        if not self.opens:
            raise RuntimeError("timeout")
        return mock.Mock(ok=self.ok)

    def wait_for_timeout(self, _ms):
        pass

    def evaluate(self, js):
        self.ran.append(js)
        if js == board_read.CHECK:
            return "captcha" in self.text
        if self.found is None:
            raise RuntimeError("no board on this page")
        return self.found["words"] if js == "window.boardPosts" else {k: v for k, v in self.found.items() if k != "words"}


class HiddenChrome(unittest.TestCase):
    FOUND = {"total": 3, "albums": ["a"], "posts": [["11", "2026-12-17T10:00:00Z"], ["12", "2026-12-17T10:00:00Z"]],
             "words": {"11": {"text": "bring a hat"}, "12": {"text": "old"}, "9": {"text": "older"}}}

    def setUp(self):
        board.private_dirs()
        board.save_json(board.CONFIG, {**LOCAL, "board": PADLET})
        board.FILE.unlink(missing_ok=True)
        self.out = Path(tempfile.mkdtemp()) / "d"
        self.addCleanup(shutil.rmtree, self.out.parent)

    cli = Runs.cli

    def why(self, chrome, address=PADLET):
        with self.assertRaises(board_read.NotRead) as e:
            board_read.read(address, self.out, lambda: chrome)
        self.assertIn(str(e.exception), board.WHY)
        self.assertFalse(self.out.exists(), "nothing is written from a board that was not read")
        return str(e.exception)

    def test_writes_what_board_py_needs(self):
        chrome = FakeChrome(found=self.FOUND)
        self.assertEqual(board_read.read(PADLET, self.out, lambda: chrome), {"total": 3, "albums": 1, "recent": 2})
        self.assertTrue(chrome.closed)
        for name in ("albums", "posts", "words"):
            self.assertEqual(json.loads((self.out / f"{name}.json").read_text("utf-8")), self.FOUND[name])
        self.assertTrue(chrome.ran[0].startswith("(async"))

    def test_no_picture_is_loaded(self):
        chrome = FakeChrome(found=self.FOUND)
        board_read.read(PADLET, self.out, lambda: chrome)
        for kind, stopped in (("image", True), ("media", True), ("font", True), ("fetch", False), ("document", False)):
            r = mock.Mock()
            r.request.resource_type = kind
            chrome.route_fn(r)
            self.assertEqual((r.abort.called, r.continue_.called), (stopped, not stopped), kind)

    def test_every_way_it_can_fail(self):
        self.assertEqual(self.why(FakeChrome(launch=False)), "no-browser")
        self.assertEqual(self.why(FakeChrome(opens=False)), "no-access")
        self.assertEqual(self.why(FakeChrome(ok=False)), "no-access")
        self.assertEqual(self.why(FakeChrome()), "error")
        self.assertEqual(self.why(FakeChrome(text="captcha", ok=False)), "captcha")
        self.assertEqual(self.why(FakeChrome(url="https://padlet.com/auth/login", found=self.FOUND)), "sign-in")

    def test_nothing_runs_on_another_site(self):
        chrome = FakeChrome(url="https://evil.example/x", found=self.FOUND)
        self.assertEqual(self.why(chrome), "no-access")
        self.assertEqual(chrome.ran, [])
        self.assertTrue(chrome.closed)

    def test_only_a_padlet_address_is_opened(self):
        for good in (PADLET, "https://school.padlet.org/x/y"):
            self.assertTrue(board_read.is_board(good), good)
        for bad in ("", "http://padlet.com/x", "https://padlet.com.evil.example/x", "https://notpadlet.com/x",
                    "https://padlet.com@evil.example/x", "file:///etc/passwd", "https://padlet.com:8443/x", "https://[x"):
            self.assertEqual(self.why(FakeChrome(found=self.FOUND), bad), "config", bad)

    def test_the_command_prints_counts_or_the_reason_and_never_the_address(self):
        for chrome, code, want in ((FakeChrome(found=self.FOUND), 0, "READ: 3 posts, 2 recent, 1 albums\n"),
                                   (FakeChrome(launch=False), 1, "NOT_READ=no-browser\n")):
            with mock.patch.object(board_read.read, "__defaults__", (lambda c=chrome: c,)):
                self.assertEqual(self.cli("read", "--out", str(self.out)), (code, want))

    def test_a_changed_address_is_the_one_that_is_read(self):
        new = "https://padlet.com/x/new"
        def sync(_folder):
            board.save_json(board.CONFIG, {**LOCAL, "board": new})
            return "synced"
        with mock.patch.object(settings, "sync_if_changed", side_effect=sync), \
                mock.patch.object(board_read, "read", return_value={"total": 1, "albums": 0, "recent": 0}) as r:
            self.cli("read", "--out", str(self.out))
        self.assertEqual(r.call_args[0][0], new)
        with mock.patch.object(settings, "sync_if_changed", return_value="not synced: x"):
            self.assertEqual(self.cli("read", "--out", str(self.out)), (1, "NOT_READ=config\n"))

    def test_a_crash_is_an_answer_too(self):
        with mock.patch.object(board_read, "read", side_effect=OSError(PADLET)):
            self.assertEqual(self.cli("read", "--out", str(self.out)), (1, "NOT_READ=error\n"))
        self.assertNotIn("padlet.com", settings.paths()["log"].read_text())

    def test_only_the_new_posts_words_are_handed_on(self):
        board_read.read(PADLET, self.out, lambda: FakeChrome(found=self.FOUND))
        board.save_json(board.FILE, {"posts": ["12 2026-12-17T10:00:00Z"]})
        args = ("posts", "--file", str(self.out / "posts.json"), "--words", str(self.out / "words.json"))
        self.assertNotIn("hat", self.cli(*args)[1])
        self.assertEqual(json.loads((self.out / "new.json").read_text("utf-8")), {"11": {"text": "bring a hat"}})
        (self.out / "words.json").write_text("{}")
        with self.assertRaises(SystemExit):
            self.cli(*args)


@unittest.skipUnless(shutil.which("node"), "needs node")
class Reader(unittest.TestCase):
    """board.js on a made-up board: a page, its two answers, and nothing from the network."""
    STUB = """
    const [ids, pages] = JSON.parse(process.argv[1]);
    globalThis.window = {};
    globalThis.document = {documentElement: {innerHTML: ids.join(' ')}};
    globalThis.DOMParser = class { parseFromString(s) { return {querySelectorAll: () => [], body: {textContent: s}}; } };
    globalThis.fetch = async u => ({ok: true, json: async () => pages[u.endsWith('=') ? 0 : 1]});
    const AF = (async () => {}).constructor;
    const src = require('fs').readFileSync(process.argv[2], 'utf8');
    new AF('return ' + src.slice(src.indexOf('await (async')))().then(r => console.log(JSON.stringify(r)),
      e => { console.error(e.message); process.exit(1); });
    """

    def read(self, *posts, ids=("board_abcdefghij12",)):
        pages = [{"data": [{"attributes": p}], "meta": {"next": "n" if i + 1 < len(posts) else None}}
                 for i, p in enumerate(posts)]
        return subprocess.run(["node", "-e", self.STUB, json.dumps([ids, pages]), str(SCRIPTS / "board.js")],
                              capture_output=True, text=True)

    def post(self, n, **kw):
        now = datetime.now().strftime("%Y-%m-%dT10:00:00.000Z")
        return {"id": n, "published": True, "is_content_hidden": False, "content_updated_at": now, "headline": "",
                "body": "", "attachment": None, **kw}

    def test_reads_every_page(self):
        album = "https://" + "photos.app.goo.gl" + "/Ab"
        out = json.loads(self.read(self.post(1, attachment=album + "1"), self.post(2, body="see " + album + "2 today")).stdout)
        self.assertEqual((out["total"], [p[0] for p in out["posts"]]), (2, ["1", "2"]))
        self.assertEqual(out["albums"], [album + "1", album + "2"])   # attached, and only typed

    def test_an_old_post_is_not_news(self):
        out = json.loads(self.read(self.post(1), self.post(2, content_updated_at="2020-01-01T10:00:00.000Z")).stdout)
        self.assertEqual((out["total"], len(out["posts"])), (2, 1))

    def test_anything_unexpected_is_an_error_not_an_empty_day(self):
        renamed = self.post(1)
        del renamed["attachment"]
        for r in (self.read(self.post(1, content_updated_at=None)), self.read(renamed),
                  self.read(self.post(1), ids=()), self.read(self.post(1), ids=("board_abcdefghij12", "board_zyxwvutsrq34"))):
            self.assertEqual(r.returncode, 1, r.stdout)


class Texts(unittest.TestCase):
    def test_the_check_never_takes_a_picture_and_every_reason_exists(self):
        text = (PLUGIN / "commands" / "board.md").read_text("utf-8")
        self.assertIn("Never take a screenshot", text)
        self.assertIn("Never open an image from the board", text)
        self.assertLess(text.index("board.py read"), text.index("## Without Chrome"))
        self.assertIn("built-in browser", text.split("## Without Chrome")[1])
        js = (SCRIPTS / "board.js").read_text("utf-8")
        self.assertEqual(js.count("fetch("), 1)   # the list of posts, never a picture
        self.assertNotIn("innerHTML =", js)
        for why in re.findall(r"--why ([\w-]+)", text):
            self.assertIn(why, board.WHY)

    def test_the_heartbeat_only_reads(self):
        text = (PLUGIN / "heartbeat.md").read_text("utf-8")
        self.assertIn("Never open the board from here", text)
        self.assertNotIn("run the skill's", text)


if __name__ == "__main__":
    unittest.main()
