"""The evening read when WhatsApp Web is slow: "Your messages are downloading" was still on the screen after 90
seconds, and the read gave up for the evening. It now waits longer and tries again, one try at a time."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import fcntl
import types
import unittest
from datetime import datetime, timedelta

import test_wa_run as base
from test_wa_run import FakeWA, ROWS, notices, wa_run


class PlaywrightTimeout(Exception):
    pass


PlaywrightTimeout.__name__, PlaywrightTimeout.__module__ = "TimeoutError", "playwright._impl._errors"


class TestWait(unittest.TestCase):
    def wait(self, ready_after):
        """wait_ready with a clock that only moves when it sleeps."""
        import wa_browser
        clock = [0.0]
        old, wa_browser.time = wa_browser.time, types.SimpleNamespace(
            time=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s))
        try:
            wa = wa_browser.WA(["Pine"])
            wa.ready_state = lambda: "ready" if clock[0] >= ready_after else "loading"
            return wa.wait_ready(), clock[0]
        finally:
            wa_browser.time = old

    def test_messages_still_downloading_after_90_seconds(self):
        self.assertEqual(self.wait(200)[0], "ready")

    def test_the_wait_ends(self):
        state, seconds = self.wait(10 ** 9)
        self.assertEqual(state, "loading")
        self.assertLessEqual(seconds, 310)


class TestRetry(unittest.TestCase):
    CFG = {"wa_groups": {"Pine": {"group": "Pine", "mode": "notices", "evening": True},
                         "Oak": {"group": "Oak", "mode": "notices", "evening": True},
                         "Elm": {"group": "Elm", "mode": "notices"}}, "evening_read": "19:30"}

    def setUp(self):
        base.TestNightly.setUp(self)
        import housekeeping
        import wa_browser
        saved = (wa_browser.WA, housekeeping.run, wa_run.time, wa_run.LOCK, wa_run.datetime)

        def restore():
            wa_browser.WA, housekeeping.run, wa_run.time, wa_run.LOCK, wa_run.datetime = saved
        self.addCleanup(restore)
        self.pages, self.used, self.waits, self.held = [], [], [], []
        self.now = datetime.now().replace(hour=19, minute=30)
        self.while_waiting = lambda: None
        test = self

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return test.now

        def sleep(s):
            test.now += timedelta(seconds=s)
            if s >= 60:
                test.waits.append(s / 60)
                test.assertTrue(all(w.closed for w in test.used), "Chrome is closed while it waits")
                if not test.held:
                    with open(wa_run.LOCK, "w") as f:
                        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)   # raises if this run still holds the lock
                test.while_waiting()

        def browser(titles, headless=False, **kw):
            wa = test.pages.pop(0)
            wa.titles, wa.headless, wa.closed = titles, headless, False
            wa.launch = getattr(wa, "launch", lambda: None)
            wa.close = lambda: setattr(wa, "closed", True)
            test.used.append(wa)
            return wa
        wa_browser.WA, housekeeping.run = browser, lambda *a: None
        wa_run.time = types.SimpleNamespace(sleep=sleep, monotonic=saved[2].monotonic, time=saved[2].time)
        wa_run.LOCK, wa_run.datetime = self.t / "test.lock", Clock

    def go(self, *pages):
        self.pages = list(pages)
        return wa_run.evening_run(self.CFG)

    def good(self):
        return FakeWA(groups={"Pine": ROWS, "Oak": ROWS})

    def status(self):
        return [it["text"] for it in notices.load() if it["type"] == "status"]

    def test_a_slow_start_is_read_on_the_next_try(self):
        self.assertEqual(self.go(FakeWA(state="loading"), self.good()), 0, self.logged)
        self.assertEqual(self.waits, [10])
        self.assertEqual(self.used[1].opened, ["Pine", "Oak"])   # only the evening groups
        self.assertTrue(all(w.headless for w in self.used))
        self.assertEqual(self.status(), [])                      # it was read: nothing to tell
        self.assertEqual(len(self.notified), 1)

    def test_it_stops_after_three_tries_and_says_so_once(self):
        self.assertEqual(self.go(*[FakeWA(state="loading") for _ in range(9)]), 1)
        self.assertEqual((self.waits, len(self.used)), ([10, 20], 3))
        self.assertEqual(len(self.status()), 1)
        self.assertEqual(self.notified, [])

    def test_only_the_group_that_did_not_load_is_read_again(self):
        first = self.good()
        first.load_since = lambda *a: (_ for _ in ()).throw(PlaywrightTimeout("30000ms")) \
            if first.opened[-1] == "Oak" else ROWS
        self.assertEqual(self.go(first, self.good()), 0, self.logged)
        self.assertEqual((first.opened, self.used[1].opened), (["Pine", "Oak"], ["Oak"]))
        self.assertEqual(["Pine" in n for n in self.notified], [True, False])   # each group is announced once
        self.assertEqual(self.status(), [])

    def test_a_page_that_goes_back_to_loading_leaves_the_rest_for_the_next_try(self):
        first = FakeWA(groups={"Pine": ROWS, "Oak": ROWS}, later_state="loading")
        self.assertEqual(self.go(first, self.good()), 0, self.logged)
        self.assertEqual((first.opened, self.used[1].opened), (["Pine"], ["Oak"]))

    def test_a_warning_a_qr_or_a_dialog_is_never_tried_again(self):
        for state in ("account", "qr", "warning"):
            self.setUp()
            self.assertEqual(self.go(FakeWA(state=state), self.good()), 1)
            self.assertEqual((self.waits, len(self.used), len(self.status())), ([], 1, 1), state)

    def test_a_warning_behind_a_timeout_is_seen_before_the_page_is_loaded_again(self):
        def timeout(*a):
            raise PlaywrightTimeout("30000ms")
        for step in ("goto", "load_since"):
            self.setUp()
            wa = FakeWA(groups={"Pine": ROWS, "Oak": ROWS})
            setattr(wa, step, timeout)
            wa.ready_state = lambda wa=wa, step=step: "account" if step == "goto" or wa.opened else "ready"
            wa.screen_text = lambda: "Your account is temporarily banned"
            self.assertEqual(self.go(wa, self.good()), 1)
            self.assertEqual((self.waits, len(self.used)), ([], 1), step)
            self.assertTrue(wa_run.PAUSED.exists(), step)

    def test_a_refused_group_is_told_once_and_not_tried_again(self):
        wa_run.save_json(wa_run.PINS, {"Pine": ["Z1"]}) if wa_run.PINS.parent.is_dir() else (
            wa_run.PINS.parent.mkdir(parents=True), wa_run.save_json(wa_run.PINS, {"Pine": ["Z1"]}))
        first = self.good()
        first.load_since = lambda *a: (_ for _ in ()).throw(PlaywrightTimeout("x")) if first.opened[-1] == "Oak" else ROWS
        self.assertEqual(self.go(first, self.good()), 1)
        self.assertEqual(self.used[1].opened, ["Oak"])
        self.assertEqual(len(self.status()), 1)

    def test_a_mac_that_slept_until_morning_does_not_try_at_dawn(self):
        self.while_waiting = lambda: setattr(self, "now", self.now + timedelta(hours=10))
        self.assertEqual(self.go(FakeWA(state="loading"), self.good()), 1)
        self.assertEqual((len(self.used), len(self.status())), (1, 1))

    def test_another_read_that_is_going_is_never_joined(self):
        def night_read_starts():
            if not self.held:
                self.held.append(open(wa_run.LOCK, "w"))
                fcntl.flock(self.held[0], fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.while_waiting = night_read_starts
        self.addCleanup(lambda: [f.close() for f in self.held])
        self.assertEqual(self.go(FakeWA(state="loading"), self.good()), 1)
        self.assertEqual((self.waits, len(self.used)), ([10, 20], 1))   # WhatsApp was not opened again
        self.assertEqual(len(self.status()), 1)

    def test_a_slow_chrome_start_is_tried_again(self):
        slow = FakeWA()
        slow.launch = lambda: (_ for _ in ()).throw(PlaywrightTimeout("180000ms"))
        self.assertEqual(self.go(slow, self.good()), 0, self.logged)

    def test_any_other_error_is_not_tried_again(self):
        broken = FakeWA()
        broken.launch = lambda: (_ for _ in ()).throw(RuntimeError("no Chrome"))
        self.assertEqual(self.go(broken, self.good()), 1)
        self.assertEqual(self.waits, [])


if __name__ == "__main__":
    unittest.main()
