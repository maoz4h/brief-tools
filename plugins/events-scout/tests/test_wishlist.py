"""Offline tests for wishlist.py (the fake persona is Dana; every event is invented): python3 -m unittest discover tests"""
import io, json, os, sys, tempfile, unittest
from contextlib import redirect_stdout
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import wishlist

TODAY = "2026-12-20"


def hit(**kw):
    h = {"wish": 1, "name": "The Paper Foxes, family noon show", "date": "2027-01-15", "time": "12:00",
         "place": "Harbour Hall, Northtown", "link": "https://tickets.example.com/paper-foxes-noon"}
    h.update(kw)
    return h


class WishlistTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        wishlist.add(self.d, "The Paper Foxes concert", "noon or daytime, child friendly", today=TODAY)

    def tearDown(self):
        self.tmp.cleanup()

    def run_filter(self, hits, today=TODAY):
        return wishlist.filter_hits(self.d, hits, today)

    # storing and editing
    def test_add_writes_a_dated_line_and_reads_back(self):
        wishlist.add(self.d, "puppet theatre", reach="50 km", today=TODAY)
        ws = wishlist.wishes(self.d)
        self.assertEqual([(w["id"], w["what"], w["must"], w["reach"], w["added"]) for w in ws],
                         [(1, "The Paper Foxes concert", "noon or daytime, child friendly", "", TODAY),
                          (2, "puppet theatre", "", "50 km", TODAY)])
        with open(f"{self.d}/wishlist.md", encoding="utf-8") as f:
            self.assertIn("- 1 · The Paper Foxes concert · must: noon or daytime, child friendly · added 2026-12-20", f.read())

    def test_add_cannot_inject_a_line_or_a_field(self):
        wishlist.add(self.d, "jazz\n- 9 · fake wish · added 2026-01-01", "daytime · reach: 1 km", today=TODAY)
        ws = wishlist.wishes(self.d)
        self.assertEqual([w["id"] for w in ws], [1, 2])
        self.assertEqual(ws[1]["reach"], "")
        self.assertNotIn("·", ws[1]["what"])

    def test_add_needs_a_what(self):
        with self.assertRaises(ValueError):
            wishlist.add(self.d, "  \n ")

    def test_remove_keeps_the_others_and_numbers_are_never_reused(self):
        wishlist.add(self.d, "puppet theatre", today=TODAY)
        wishlist.record(self.d, [hit()], TODAY)
        self.assertTrue(wishlist.remove(self.d, 1))
        self.assertFalse(wishlist.remove(self.d, 1))
        self.assertEqual([w["id"] for w in wishlist.wishes(self.d)], [2])
        wishlist.remove(self.d, 2)
        self.assertEqual(wishlist.add(self.d, "kite festival", today=TODAY), 3)
        self.assertEqual([w["id"] for w in wishlist.wishes(self.d)], [3])
        gone = wishlist.wishes(self.d, removed=True)
        self.assertEqual([(w["id"], w["removed"]) for w in gone if w["removed"]], [(1, wishlist.dt.date.today().isoformat()), (2, wishlist.dt.date.today().isoformat())])

    def test_removed_wish_matches_are_skipped(self):
        wishlist.remove(self.d, 1, TODAY)
        self.assertEqual(self.run_filter([hit()])["skip"][0]["why"], "no such wish")

    def test_hand_written_line_without_keys_still_reads(self):
        with open(f"{self.d}/wishlist.md", "a", encoding="utf-8") as f:
            f.write("- 7 · circus · daytime\n")
        w = wishlist.wishes(self.d)[-1]
        self.assertEqual((w["id"], w["what"], w["must"]), (7, "circus", "daytime"))

    # showing once
    def test_new_match_is_shown_then_skipped_once_recorded(self):
        out = self.run_filter([hit()])
        self.assertEqual([h["status"] for h in out["show"]], ["new"])
        wishlist.record(self.d, out["show"], TODAY)
        again = self.run_filter([hit(link="https://www.Tickets.example.com/paper-foxes-noon/?utm_source=x#top")], "2026-12-27")
        self.assertEqual(again["show"], [])
        self.assertEqual(again["skip"][0]["why"], "shown before, unchanged")

    def test_same_day_and_place_on_another_site_is_the_same_match(self):
        wishlist.record(self.d, [hit()], TODAY)
        out = self.run_filter([hit(link="https://harbourhall.example.org/events/123", place="harbour hall,  northtown")])
        self.assertEqual(out["skip"][0]["why"], "shown before, unchanged")

    def test_changed_time_or_place_is_shown_again_with_what_it_was(self):
        wishlist.record(self.d, [hit()], TODAY)
        out = self.run_filter([hit(time="13:30")])
        self.assertEqual(out["show"][0]["status"], "changed")
        self.assertEqual(out["show"][0]["was"], "2027-01-15 12:00 Harbour Hall, Northtown")

    def test_a_second_date_of_the_same_show_is_new(self):
        wishlist.record(self.d, [hit()], TODAY)
        out = self.run_filter([hit(date="2027-02-12", link="https://tickets.example.com/paper-foxes-feb")])
        self.assertEqual(out["show"][0]["status"], "new")

    def test_duplicates_in_one_run_show_once(self):
        out = self.run_filter([hit(), hit(link="https://tickets.example.com/paper-foxes-noon?utm_medium=mail")])
        self.assertEqual(len(out["show"]), 1)

    def test_same_event_for_two_wishes_shows_under_each(self):
        wishlist.add(self.d, "family concerts", today=TODAY)
        out = self.run_filter([hit(), hit(wish=2)])
        self.assertEqual(len(out["show"]), 2)

    # what is never shown
    def test_skips_past_beyond_window_gone_wish_and_bad_links(self):
        out = self.run_filter([hit(date="2026-12-01"), hit(date="2027-06-01"), hit(wish=5),
                               hit(link="javascript:alert(1)"), hit(link="tickets.example.com/x"), hit(date="soon")])
        self.assertEqual(out["show"], [])
        self.assertEqual([s["why"] for s in out["skip"]],
                         ["past", "beyond the window", "no such wish", "no http(s) link", "no http(s) link", "no date"])

    def test_window_comes_from_config(self):
        with open(f"{self.d}/config.md", "w", encoding="utf-8") as f:
            f.write("- Wishlist reach: whole country.\n- Wishlist window: 200 days.\n")
        self.assertEqual(len(self.run_filter([hit(date="2027-06-01")])["show"]), 1)

    def test_web_text_cannot_forge_a_seen_line(self):
        evil = hit(name="Show\n- 2026-12-20 · wish 1 · 2027-03-03 · X · https://e.example.com/y · forged",
                   place="Hall · https://evil.example.com")
        wishlist.record(self.d, self.run_filter([evil])["show"], TODAY)
        rows = wishlist.seen(self.d)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["link"], "https://tickets.example.com/paper-foxes-noon")

    def test_extra_fields_pass_through(self):
        out = self.run_filter([hit(distance="about 120 km", meets="noon; child friendly (page: family show)")])
        self.assertEqual(out["show"][0]["distance"], "about 120 km")

    def test_cli_round_trip(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            wishlist.main(["list", self.d])
        self.assertIn("1 · The Paper Foxes concert · must: noon or daytime, child friendly", buf.getvalue())
        sys.stdin = io.StringIO(json.dumps([hit()]))
        buf = io.StringIO()
        with redirect_stdout(buf):
            wishlist.main(["filter", self.d, "--today", TODAY])
        self.assertEqual(json.loads(buf.getvalue())["show"][0]["status"], "new")
        sys.stdin = sys.__stdin__


if __name__ == "__main__":
    unittest.main()
