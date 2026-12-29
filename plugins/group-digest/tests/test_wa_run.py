"""The nightly WhatsApp run with a fake WhatsApp Web and a fake pipeline."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import digest  # noqa: E402
import notices  # noqa: E402
import wa_run  # noqa: E402


class FakeWA:
    def __init__(self, state="ready", groups=None, later_state="ready"):
        self._state, self.groups, self.later = state, groups or {}, later_state
        self.opened, self.went = [], 0

    def goto(self):
        self.went += 1

    def wait_ready(self):
        return self._state

    def state(self):
        self.state_calls = getattr(self, "state_calls", 0) + 1
        return "ready" if self.state_calls == 1 else self.later

    ready_state = state

    def open_group(self, title):
        self.opened.append(title)
        return title in self.groups

    def load_since(self, since, parse_pre):
        return self.groups[self.opened[-1]]

    def save_image(self, src, dest):
        dest.write_bytes(b"jpg")
        return True

    def save_pdf(self, row_id, title, d):
        return None


# Yesterday, never a fixed day: the reader skips messages older than its window, so a fixed date fails two weeks later.
DAY = (date.today() - timedelta(days=1)).strftime("%d/%m/%Y")
ROWS = [{"pre": f"[20:15, {DAY}] גננת: ", "text": "מחר כובע", "imgs": [], "docs": [], "id": "A1"},
        {"pre": "", "time": "20:16", "text": "", "imgs": ["blob:https://web.whatsapp.com/x"], "docs": [], "id": "A2"}]


class TestNightly(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        wa_run.STATE = t / "state"
        wa_run.INBOX = t / "wa-inbox"
        wa_run.PINS = t / "state" / "wa-pins.json"
        wa_run.PAUSED = t / "state" / "wa-paused"
        self.notified = []
        wa_run.notify = self.notified.append
        self.logged = []
        wa_run.log = self.logged.append
        notices.FILE, notices.PRIVATE = t / "notices.json", t
        notices.STATE, notices.LABELS = t / "state", t / "state" / "notice-labels.json"
        self.t = t
        self.calls = []
        self.out = {"prepare": "MESSAGES: 2 new of 2 (first run: all)\nATTACHMENTS: 1 image\n",
                    "photos": "PHOTOS: sure=1, maybe=0\n",
                    "upload": "ALBUM: a\nUPLOADED: 1, FAILED: 0\nALBUM_URL: u\n", "finish": "FREED: 1 MB\n"}

        def fake_run(*args):
            digest.build_parser().parse_args(list(args))   # the real digest.py command line must accept it
            self.calls.append(args[0])
            if args[0] == "prepare":
                work = Path(args[args.index("--work") + 1])
                (work / "export").mkdir(parents=True)
                (work / "messages.txt").write_text("# UNTRUSTED\nמחר כובע\n")
            return self.out[args[0]]
        wa_run.run = fake_run

    def test_account_warning_pauses_every_later_run(self):
        wa = FakeWA(state="account")
        wa.screen_text = lambda: "Your account is temporarily banned"
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"g": "G"}}), 1)
        self.assertEqual(wa.opened, [])
        self.assertTrue(wa_run.PAUSED.exists())
        self.assertTrue(any(l.startswith("WHATSAPP WARNING: Your account is temporarily banned") for l in self.logged))
        self.assertEqual(len(self.notified), 1)
        self.assertEqual(notices.load()[0]["type"], "status")
        again = FakeWA(groups={"g": ROWS})
        self.assertEqual(wa_run.nightly(again, {"wa_groups": {"g": "G"}}), 0)
        self.assertEqual((again.went, again.opened), (0, []))   # paused: WhatsApp not even opened

    def test_qr_at_night_means_unlinked_and_pauses(self):
        wa = FakeWA(state="qr")
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"g": "G"}}), 1)
        self.assertTrue(wa_run.PAUSED.exists())

    def test_unknown_dialog_logs_its_text_and_step_without_pausing(self):
        wa = FakeWA(groups={"a": ROWS, "b": ROWS}, later_state="warning")
        wa.screen_text = lambda: "Something new from WhatsApp"
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"a": "A", "b": "B"}}), 1)
        self.assertFalse(wa_run.PAUSED.exists())
        self.assertIn("whatsapp not read: warning at after A: Something new from WhatsApp", self.logged)
        self.assertEqual(self.notified, [])

    def test_full_group(self):
        wa = FakeWA(groups={"גן": ROWS})
        rc = wa_run.nightly(wa, {"wa_groups": {"גן": "גן א", "missing": "M"}, "auto_upload": "yes"})
        self.assertEqual(rc, 0)
        self.assertEqual(self.calls, ["prepare", "photos", "upload", "finish"])
        kinds = sorted(it["type"] for it in notices.load())
        self.assertEqual(kinds, ["messages", "upload"])
        box = Path([it for it in notices.load() if it["type"] == "messages"][0]["folder"])
        self.assertTrue((box / "messages.txt").exists())
        self.assertEqual(wa.opened, ["גן", "missing"])

    def test_no_upload_without_auto_upload(self):
        wa = FakeWA(groups={"גן": ROWS})
        wa_run.nightly(wa, {"wa_groups": {"גן": "G"}})
        self.assertNotIn("upload", self.calls)

    def test_at_most_ten_groups_kids_first(self):
        wa = FakeWA()
        groups = {f"town{i}": {"group": f"T{i}", "mode": "notices"} for i in range(8)}
        groups.update({f"kids{i}": f"K{i}" for i in range(4)})
        wa_run.nightly(wa, {"wa_groups": groups})
        self.assertEqual(len(wa.opened), 10)
        self.assertEqual(wa.opened[:4], [f"kids{i}" for i in range(4)])

    def test_notices_only_group_downloads_nothing(self):
        wa = FakeWA(groups={"town": ROWS + [{"pre": f"[20:17, {DAY}] x: ", "text": "", "imgs": [],
                                             "docs": ["a.pdf"], "id": "1"}]})
        saved = []
        wa.save_image = lambda src, dest: saved.append(src) or True
        wa.save_pdf = lambda *a: saved.append(a) or None
        self.out["prepare"] = "MESSAGES: 2 new of 2\nATTACHMENTS: none\n"
        rc = wa_run.nightly(wa, {"wa_groups": {"town": {"group": "Town", "mode": "notices"}}, "auto_upload": "yes"})
        self.assertEqual(rc, 0)
        self.assertEqual(saved, [])
        self.assertNotIn("photos", self.calls)
        self.assertNotIn("upload", self.calls)
        item = [it for it in notices.load() if it["type"] == "messages"][0]
        self.assertEqual(item["mode"], "notices")

    def test_group_is_anchored_and_a_copy_is_refused(self):
        wa = FakeWA(groups={"גן": ROWS})
        wa_run.nightly(wa, {"wa_groups": {"גן": "G"}})
        self.assertEqual(json.loads(wa_run.PINS.read_text()), {"גן": ["A1", "A2"]})
        copy_rows = [dict(r, id="Z" + r["id"]) for r in ROWS]   # same name, other messages
        copy = FakeWA(groups={"גן": copy_rows})
        self.calls.clear()
        self.assertEqual(wa_run.nightly(copy, {"wa_groups": {"גן": "G"}}), 1)
        self.assertEqual(self.calls, [])   # nothing from the copy was processed
        self.assertTrue(any(it["type"] == "status" for it in notices.load()))
        more = ROWS + [dict(ROWS[0], id="A3", pre=f"[21:00, {DAY}] גננת: ")]
        wa_run.nightly(FakeWA(groups={"גן": more}), {"wa_groups": {"גן": "G"}})  # the real group, newer messages
        self.assertEqual(json.loads(wa_run.PINS.read_text())["גן"], ["A1", "A2", "A3"])

    # 2026-12-28: a chat whose messages had not loaded yet was read as empty, and reported as another group.
    def _anchored(self, loads, state="ready", others=None):
        """A group read once before; then each opening of it shows the next of `loads`."""
        digest.save_json(wa_run.PINS, {"Pine": ["A1", "A2"]})
        wa = FakeWA(groups={"Pine": None, **(others or {})}, later_state=state)
        shown = iter(loads)
        wa.load_since = lambda since, dates_of: next(shown) if wa.opened[-1] == "Pine" else wa.groups[wa.opened[-1]]
        return wa

    def _status(self):
        return [it["text"] for it in notices.load() if it["type"] == "status"]

    def test_a_chat_that_loads_on_the_second_try_is_read(self):
        wa = self._anchored([[], ROWS])
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 0, self.logged)
        self.assertEqual((wa.opened, wa.went), (["Pine", "Pine"], 2))   # the page was loaded again, once
        self.assertIn("prepare", self.calls)
        self.assertEqual(self._status(), [])

    def test_a_chat_that_never_loads_is_not_called_another_group(self):
        wa = self._anchored([[]] * 20, others={"Oak": ROWS})
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine", "Oak": "Oak"}}), 1)
        self.assertEqual(wa.opened, ["Pine"] * wa_run.LOAD_TRIES + ["Oak"])   # bounded, and the next group is read
        self.assertTrue(any(l.startswith("WA Pine: not loaded") for l in self.logged), self.logged)
        self.assertFalse(any("refused" in l for l in self.logged))
        self.assertEqual(len(self._status()), 1)
        self.assertIn("did not load", self._status()[0])
        self.assertNotIn("copy", self._status()[0])
        self.assertEqual(json.loads(wa_run.PINS.read_text())["Pine"], ["A1", "A2"])   # still anchored

    def test_another_group_is_refused_at_once_without_a_retry(self):
        wa = self._anchored([[dict(r, id="Z" + r["id"]) for r in ROWS], ROWS])
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 1)
        self.assertEqual((wa.opened, wa.went, self.calls), (["Pine"], 1, []))
        self.assertTrue(any("refused" in l and "2 messages" in l for l in self.logged), self.logged)

    def test_another_group_that_shows_after_a_reload_is_still_refused(self):
        wa = self._anchored([[], [dict(r, id="Z" + r["id"]) for r in ROWS]])
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 1)
        self.assertEqual(self.calls, [])
        self.assertTrue(any("refused" in l for l in self.logged))

    def test_a_warning_while_loading_again_pauses_the_reads(self):
        wa = self._anchored([[]] * 20)
        ready = iter(["ready"])
        wa.wait_ready = lambda: next(ready, "account")   # the start is fine, the second load shows a warning
        wa.ready_state = lambda: "ready" if wa.went < 2 else "account"
        wa.screen_text = lambda: "Your account is temporarily banned"
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 1)
        self.assertEqual((wa.opened, wa.went), (["Pine"], 2))
        self.assertTrue(wa_run.PAUSED.exists())

    def test_a_warning_over_an_empty_chat_is_seen_before_the_page_is_loaded_again(self):
        wa = self._anchored([[], ROWS])
        # fine before the group; a warning while its chat is open; gone once the page is loaded again
        looks = iter(["ready"])
        wa.ready_state = lambda: next(looks, "account") if wa.went < 2 else "ready"
        wa.screen_text = lambda: "Unusual activity"
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 1)
        self.assertEqual(wa.went, 1)
        self.assertTrue(wa_run.PAUSED.exists())

    def test_a_warning_seen_while_loading_again_counts_even_if_it_is_gone_a_moment_later(self):
        wa = self._anchored([[]] * 20)
        ready = iter(["ready"])
        wa.wait_ready = lambda: next(ready, "account")
        wa.ready_state = lambda: "ready"
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 1)
        self.assertTrue(wa_run.PAUSED.exists())

    def test_a_new_group_with_no_messages_is_not_loaded_again(self):
        wa = FakeWA(groups={"Pine": []})
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 0)
        self.assertEqual((wa.opened, wa.went), (["Pine"], 1))
        self.assertEqual(self.calls, [])   # the real prepare refuses an empty chat with an error
        self.assertTrue(any("no messages showed" in l for l in self.logged), self.logged)

    def test_a_page_that_fails_to_load_again_is_reported_as_not_loaded(self):
        wa = self._anchored([[]] * 20)
        def goto():
            wa.went += 1
            if wa.went > 1:
                raise RuntimeError("Page.goto: Timeout 120000ms exceeded")
        wa.goto = goto
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 1)
        self.assertTrue(any(l.startswith("WA Pine: not loaded") for l in self.logged), self.logged)
        self.assertEqual(len(self._status()), 1)

    def test_a_chat_that_cannot_be_opened_again_is_reported_as_not_loaded(self):
        wa = self._anchored([[]] * 20)
        first = wa.open_group
        def open_group(title):
            if wa.went > 1:
                raise RuntimeError("Page.wait_for_selector: Timeout 30000ms exceeded")
            return first(title)
        wa.open_group = open_group
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 1)
        self.assertEqual(wa.went, wa_run.LOAD_TRIES)
        self.assertTrue(any(l.startswith("WA Pine: not loaded") for l in self.logged), self.logged)

    def test_a_page_still_loading_says_slow_not_something_unexpected(self):
        wa = self._anchored([[]] * 20)
        ready = iter(["ready"])
        wa.wait_ready = lambda: next(ready, "loading")
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"Pine": "Pine"}}), 1)
        self.assertFalse(wa_run.PAUSED.exists())
        self.assertEqual(len(self._status()), 1)
        self.assertIn("did not finish loading", self._status()[0])

    def _pdf_prepare(self):
        """prepare as the real one does it for PDFs: the zip's files land in work/export."""
        import zipfile
        real = wa_run.run

        def run(*args):
            out = real(*args)
            if args[0] == "prepare":
                work = Path(args[args.index("--work") + 1])
                with zipfile.ZipFile(args[1]) as z:
                    for n in z.namelist():
                        if n.endswith(".pdf"):
                            (work / "export" / n).write_bytes(z.read(n))
            return out
        wa_run.run = run

    DOC_ROWS = ROWS + [{"pre": f"[19:15, {DAY}] מורה: ", "text": "", "imgs": [], "docs": ["Weekly plan.pdf"],
                        "id": "D1"}]

    def test_weekly_plan_pdf_reaches_the_morning_batch(self):
        # 2026-12-19: a weekly plan PDF in a class group never reached Morning, so no reminders were made
        wa = FakeWA(groups={"כיתה": self.DOC_ROWS})

        def save_pdf(row_id, title, d):
            f = d / "DOC-0123456789.pdf"
            f.write_bytes(b"%PDF-1.4 plan")
            return f
        wa.save_pdf = save_pdf
        self._pdf_prepare()
        self.out["prepare"] = "MESSAGES: 3 new of 3\nATTACHMENTS: 1 image, 1 pdf\n"
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"כיתה": "Class"}}), 0)
        item = [it for it in notices.load() if it["type"] == "messages"][0]
        self.assertEqual(item["pdfs"], 1)
        self.assertEqual((Path(item["folder"]) / "DOC-0123456789.pdf").read_bytes(), b"%PDF-1.4 plan")

    def test_a_pdf_that_could_not_be_saved_is_reported(self):
        wa = FakeWA(groups={"כיתה": self.DOC_ROWS})   # save_pdf returns None
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"כיתה": "Class"}}), 0)
        status = [it["text"] for it in notices.load() if it["type"] == "status"]
        self.assertEqual(len(status), 1)
        self.assertIn("PDF", status[0])
        self.assertTrue(any("1 PDFs could not be saved" in l for l in self.logged))

    def test_a_long_message_read_in_part_is_reported(self):
        rows = [dict(ROWS[0], cut=True), dict(ROWS[0], id="A3", cut=False)]
        for mode in ("notices", "photos"):
            notices.FILE.unlink(missing_ok=True)
            wa = FakeWA(groups={"כיתה": rows})
            self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"כיתה": {"group": "Class " + mode, "mode": mode}}}), 0)
            status = [it["text"] for it in notices.load() if it["type"] == "status"]
            self.assertEqual(len(status), 1)
            self.assertIn("1 long message(s)", status[0])

    def test_a_stuck_viewer_stops_the_night(self):
        import wa_browser
        wa = FakeWA(groups={"a": self.DOC_ROWS, "b": ROWS})

        def stuck(*a):
            raise wa_browser.ViewerStuck("the document viewer did not close")
        wa.save_pdf = stuck
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"a": "A", "b": "B"}}), 1)
        self.assertEqual(wa.opened, ["a"])   # the viewer would cover the next group: not even tried
        self.assertTrue(any(it["type"] == "status" for it in notices.load()))

    def test_time_limit_leaves_the_rest_for_next_run(self):
        wa = FakeWA(groups={"a": ROWS, "b": ROWS})
        old = wa_run.TIME_LIMIT
        wa_run.TIME_LIMIT = -1
        try:
            wa_run.nightly(wa, {"wa_groups": {"a": "A", "b": "B"}})
        finally:
            wa_run.TIME_LIMIT = old
        self.assertEqual(wa.opened, [])

    def test_failed_upload_keeps_state(self):
        self.out["upload"] = "ALBUM: a\nUPLOADED: 0, FAILED: 1\n"
        wa = FakeWA(groups={"גן": ROWS})
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"גן": "G"}, "auto_upload": "yes"}), 1)
        self.assertEqual(self.calls[-1], "finish")

    def test_warning_mid_run_stops(self):
        wa = FakeWA(groups={"a": ROWS, "b": ROWS}, later_state="warning")
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"a": "A", "b": "B"}}), 1)
        self.assertEqual(wa.opened, ["a"])

    def test_month_first_page_is_read_right(self):
        rows = wa_run._date_rows([{"pre": "[09:23, 12/13/2026] a: "}, {"pre": "[10:00, 12/14/2026] a: "}],
                                 date(2026, 12, 14))
        self.assertEqual([r["pre"] for r in rows], ["[09:23, 13/12/2026] a: ", "[10:00, 14/12/2026] a: "])

    def test_image_only_row_gets_sender_and_date(self):
        rows = wa_run._date_rows([dict(r) for r in ROWS], date.today())
        self.assertEqual(rows[1]["pre"], f"[20:16, {DAY}] גננת: ")


TODAY = date(2026, 12, 14)  # a Monday


class TestDaySeparators(unittest.TestCase):
    """Rows as the community announcements page gives them: most have no header,
    only the day label above them, their time and the sender."""
    SAMPLE = [
        {"id": "1", "day": "12/1/2026", "pre": "", "time": "9:05 AM", "author": "Admin", "text": "a"},
        {"id": "2", "day": "11/26/2026", "pre": "", "time": "10:00", "author": "Admin", "text": "b"},
    ]

    def page(self):
        return [
            {"id": "a", "day": "11/24/2026", "pre": "", "time": "08:00", "author": "Admin", "text": "x"},
            {"id": "b", "day": "12/8/2026", "pre": "[17:23, 12/8/2026] Admin: ", "time": "17:23", "author": "", "text": "y"},
            {"id": "c", "day": "12/8/2026", "pre": "", "time": "5:43 PM", "author": "Admin", "text": ""},
            {"id": "d", "day": "Wednesday", "pre": "", "time": "12:00", "author": "Admin", "text": "z"},
            {"id": "e", "day": "Yesterday", "pre": "", "time": "21:10", "author": "Admin\n", "text": "w"},
            {"id": "f", "day": "Today", "pre": "", "time": "07:30", "author": "", "text": "v"},
        ]

    def test_dates_from_separators(self):
        rows = wa_run._date_rows(self.page(), TODAY)
        self.assertEqual([r["pre"] for r in rows], [
            "[08:00, 24/11/2026] Admin: ", "[17:23, 08/12/2026] Admin: ", "[17:43, 08/12/2026] Admin: ",
            "[12:00, 09/12/2026] Admin: ", "[21:10, 13/12/2026] Admin: ", "[07:30, 14/12/2026] Admin: "])
        self.assertEqual(len(wa_run._dates_of(self.page())), 6)

    def test_ambiguous_order_decided_only_when_one_fits(self):
        # 12/1 then 1/12: month-first would go back in time (1 Dec, then 12 Jan) -> day-first is the only fit
        rows = [{"id": "1", "day": "12/1/2026", "time": "09:00", "author": "A"},
                {"id": "2", "day": "1/12/2026", "time": "09:00", "author": "A"}]
        out = wa_run._date_rows(rows, TODAY)
        self.assertEqual(out[1]["pre"], "[09:00, 01/12/2026] A: ")
        # 12/1 then 12/3 fits both ways (12 Jan, 12 Mar or 1 Dec, 3 Dec): refused
        with self.assertRaises(wa_run.DatesUnclear):
            wa_run._date_rows([dict(r, day=d) for r, d in zip(rows, ("12/1/2026", "12/3/2026"))], TODAY)

    def test_ambiguous_order_refused(self):
        # 2/3 and 3/4: both orders are past dates in order -> refuse to guess
        rows = [{"id": "1", "day": "2/3/2026", "time": "09:00", "author": "A"},
                {"id": "2", "day": "3/4/2026", "time": "09:00", "author": "A"}]
        with self.assertRaises(wa_run.DatesUnclear):
            wa_run._date_rows(rows, TODAY)
        self.assertEqual(wa_run._dates_of(rows), [])

    def test_labels_out_of_order_refused(self):
        rows = [{"id": "1", "day": "12/8/2026", "time": "09:00", "author": "A"},
                {"id": "2", "day": "11/24/2026", "time": "09:00", "author": "A"}]
        with self.assertRaises(wa_run.DatesUnclear):
            wa_run._date_rows(rows, TODAY)

    def test_header_disagreeing_with_label_refused(self):
        rows = [{"id": "1", "day": "Yesterday", "pre": "[10:00, 12/10/2026] A: ", "time": "10:00"}]
        with self.assertRaises(wa_run.DatesUnclear):
            wa_run._date_rows(rows, TODAY)

    def test_lost_photos_are_logged(self):
        rows = [{"id": "1", "pre": "[09:00, 14/12/2026] A: ", "time": "09:00", "text": "", "imgs": ["blob:x"], "docs": []}]
        wa = FakeWA(groups={"g": rows})
        wa.save_image = lambda src, dest: False
        wa.open_group("g")
        wa_run.read_group(wa, "g", datetime(2026, 12, 1), Path(tempfile.mkdtemp()))
        self.assertTrue(any("1 photos could not be read" in l for l in self.logged))

    def test_unclear_group_is_skipped_and_told(self):
        rows = [{"id": "1", "day": "2/3/2026", "time": "09:00", "author": "A", "text": "x", "imgs": [], "docs": []},
                {"id": "2", "day": "3/4/2026", "time": "09:00", "author": "A", "text": "y", "imgs": [], "docs": []}]
        wa = FakeWA(groups={"g": rows})
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"g": {"group": "G", "mode": "notices"}}}), 1)
        self.assertTrue(any("dates unclear" in l for l in self.logged))
        self.assertEqual(notices.load()[0]["type"], "status")

    setUp = TestNightly.setUp


class TestMerge(unittest.TestCase):
    def test_an_opened_message_stays_whole_when_drawn_again_closed(self):
        from wa_browser import _merge
        order, data = [], {}
        row = {"id": "a", "rendered": True, "day": "Today"}
        for text, cut in (("start", True), ("start and end", False), ("start", True)):
            _merge(order, data, [dict(row, text=text, cut=cut)])
        self.assertEqual((data["a"]["text"], data["a"]["cut"]), ("start and end", False))

    def test_screens_merge_in_order_and_drawn_rows_win(self):
        from wa_browser import _merge
        order, data = [], {}
        # first screen: newest part, row c not drawn yet
        _merge(order, data, [{"id": "c", "rendered": False, "day": "Today"}, {"id": "d", "rendered": True, "text": "4", "day": "Today"}])
        # scrolled up: kid1 rows a, b, and c now drawn
        n = _merge(order, data, [{"id": "a", "rendered": True, "text": "1", "day": ""},
                                 {"id": "b", "rendered": True, "text": "2", "day": "Yesterday"},
                                 {"id": "c", "rendered": True, "text": "3", "day": ""}])
        self.assertEqual(order, ["a", "b", "c", "d"])
        self.assertEqual(n, 2)
        self.assertEqual(data["c"]["text"], "3")
        self.assertEqual(data["c"]["day"], "Today")   # the label seen earlier is kept


class TestInbox(unittest.TestCase):
    def test_inbox_done_deletes_only_inside_inbox(self):
        t = Path(tempfile.mkdtemp())
        notices.FILE, notices.PRIVATE = t / "notices.json", t
        notices.STATE, notices.LABELS = t / "state", t / "state" / "notice-labels.json"
        box = t / "wa-inbox" / "g-1"
        box.mkdir(parents=True)
        notices.add_messages("g", 3, box)
        outside = t / "keep"
        outside.mkdir()
        notices.add_messages("h", 1, outside)
        ids = [it["id"] for it in notices.load()]
        self.assertTrue(notices.inbox_done(ids[0]))
        self.assertFalse(box.exists())
        with self.assertRaises(SystemExit):
            notices.inbox_done(ids[1])
        self.assertTrue(outside.exists())




class TestCheckTitles(unittest.TestCase):
    class ListWA:
        def __init__(self, titles):
            self.titles = titles

        def goto(self):
            pass

        def wait_ready(self):
            return "ready"

        def list_titles(self):
            return self.titles

    def run_check(self, chat_list, configured):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = wa_run.check_titles(self.ListWA(chat_list), {"wa_groups": {configured: "G"}})
        return code, out.getvalue()

    def test_trailing_space_in_whatsapp_title_is_ok(self):
        code, out = self.run_check(["Pine class only ", "Oak"], "Pine class only")
        self.assertEqual(code, 0)
        self.assertIn("OK: Pine class only", out)

    def test_different_title_is_still_missing(self):
        code, out = self.run_check(["Pine class only extra"], "Pine class only")
        self.assertEqual(code, 1)
        self.assertIn("MISSING", out)




class TestEvening(unittest.TestCase):
    setUp = TestNightly.setUp

    CFG = {"wa_groups": {"גן": {"group": "Kids", "mode": "photos"},
                         "כיתה": {"group": "Class", "mode": "notices", "evening": True}},
           "evening_read": "19:30"}

    def test_reads_only_marked_groups_and_notifies_names_and_counts_only(self):
        wa = FakeWA(groups={"גן": ROWS, "כיתה": ROWS})
        self.assertEqual(wa_run.nightly(wa, self.CFG, evening=True), 0)
        self.assertEqual(wa.opened, ["כיתה"])
        self.assertEqual(len(self.notified), 1)
        note = self.notified[0]
        self.assertIn("Class", note)
        self.assertIn("tomorrow's reminder", note)
        self.assertNotIn("כובע", note)      # never what the messages say

    def test_night_read_still_reads_every_group_and_does_not_notify(self):
        wa = FakeWA(groups={"גן": ROWS, "כיתה": ROWS})
        wa_run.nightly(wa, self.CFG)
        self.assertEqual(sorted(wa.opened), sorted(["גן", "כיתה"]))
        self.assertEqual(self.notified, [])

    def test_no_marked_group_reads_nothing(self):
        wa = FakeWA(groups={"גן": ROWS})
        self.assertEqual(wa_run.nightly(wa, {"wa_groups": {"גן": "G"}}, evening=True), 1)
        self.assertEqual(wa.opened, [])

    def test_paused_after_a_warning_stays_paused_in_the_evening(self):
        wa_run.PAUSED.parent.mkdir(parents=True, exist_ok=True)
        wa_run.PAUSED.write_text("warning")
        wa = FakeWA(groups={"כיתה": ROWS})
        self.assertEqual(wa_run.nightly(wa, self.CFG, evening=True), 0)
        self.assertEqual(wa.opened, [])

    def test_stop_midway_still_notifies_what_was_read(self):
        wa = FakeWA(groups={"כיתה": ROWS}, later_state="logged out")
        wa_run.nightly(wa, self.CFG, evening=True)
        self.assertEqual(len([n for n in self.notified if "Evening read" in n]), 1)

    def test_main_evening_opens_no_window_and_respects_off(self):
        import wa_browser
        import housekeeping
        seen = []

        class FakeBrowser:
            def __init__(self, titles, headless=False, **kw):
                seen.append((titles, headless))

            def launch(self):
                pass

            def close(self):
                pass

        old = (wa_browser.WA, housekeeping.run, wa_run.CONFIG, wa_run.nightly, sys.argv, wa_run.time.sleep, wa_run.check_titles, wa_run.LOCK)
        try:
            wa_browser.WA = FakeBrowser
            housekeeping.run = lambda *a, **k: None
            wa_run.time.sleep = lambda s: None
            wa_run.nightly = lambda wa, cfg, dry=False, evening=False: 0
            cfgfile = self.t / "config.json"
            wa_run.LOCK = self.t / "test.lock"
            wa_run.CONFIG = cfgfile
            for state, expect in (("19:30", [(["כיתה"], True)]), ("off", [])):
                seen.clear()
                cfgfile.write_text(json.dumps({**self.CFG, "evening_read": state}))
                sys.argv = ["wa_run.py", "check-titles", "--evening"]
                if state == "off":
                    sys.argv = ["wa_run.py", "run", "--evening"]
                    import settings
                    s_old = (settings.secure_log, settings.sync_if_changed)
                    settings.secure_log = lambda *a: None
                    settings.sync_if_changed = lambda *a: "unchanged"
                    try:
                        self.assertEqual(wa_run.main(), 0)
                    finally:
                        settings.secure_log, settings.sync_if_changed = s_old
                else:
                    wa_run.check_titles = lambda wa, cfg: 0
                    self.assertEqual(wa_run.main(), 0)
                self.assertEqual(seen, expect, state)
        finally:
            (wa_browser.WA, housekeeping.run, wa_run.CONFIG, wa_run.nightly, sys.argv, wa_run.time.sleep,
             wa_run.check_titles, wa_run.LOCK) = old


if __name__ == "__main__":
    unittest.main()
