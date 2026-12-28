import json
import re
import unittest

from made_up import CAFE, HOME, MAC, SKILL, Case
import cards
import trip as t
from timeline import TripError

MORNING = SKILL.parents[2] / "morning" / "skills" / "morning" / "morning.py"


class Trip(Case):
    def setUp(self):
        super().setUp()
        self.f = self.dir / "trip"
        self.run_cli("new", self.f, "--from", "2030-05-10", "--to", "2030-05-11", "--timeline", self.timeline())

    def edit(self, *changes, ok=True):
        return self.run_cli("edit", self.f, stdin=json.dumps(changes), ok=ok)

    def trip(self):
        return json.loads((self.f / "trip.json").read_text())

    def all_sure(self):
        self.edit(*[{"stop": s, "set": {"name": n, "level": "sure", "source": "the person"}}
                    for s, n in (("s1", "Paper Fox Cafe"), ("s2", "Kestrel Lake"), ("s3", "The Inn"))])

    def cards(self, *items):
        (self.f / "cards.json").write_text(json.dumps({"cards": list(items)}))

    def card(self, stop=None, **k):
        return dict({"tag": "Stop", "title": "Were you here?", "kind": "ask", "answers": ["Yes", "No"], "stop": stop}, **k)


class File(Trip):
    def test_private_and_with_no_home(self):
        self.assertEqual((self.f / "trip.json").stat().st_mode & 0o077, 0)
        self.assertEqual(self.f.stat().st_mode & 0o077, 0)
        text = (self.f / "trip.json").read_text()
        self.assertNotIn("10.123", text)
        self.assertNotIn("PLACE_home", text)

    def test_never_inside_a_repository(self):
        (self.dir / "repo" / ".git").mkdir(parents=True)
        out = self.run_cli("new", self.dir / "repo" / "trips" / "a", "--from", "2030-05-10", "--to", "2030-05-11", ok=False)
        self.assertIn("inside a git repository", out)
        self.assertFalse((self.dir / "repo" / "trips").exists())

    def test_never_over_an_existing_trip(self):
        self.assertIn("already a trip", self.run_cli("new", self.f, "--from", "2030-05-10", "--to", "2030-05-11", ok=False))

    def test_a_bad_change_changes_nothing(self):
        before = self.trip()
        for bad in ({"stop": "s1", "set": {"level": "sure", "name": "X"}},
                    {"stop": "s1", "set": {"level": "sure", "source": "a link"}},
                    {"stop": "s1", "set": {"url": "javascript:alert(1)"}},
                    {"stop": "s1", "set": {"place_id": "a,b&c=1"}},
                    {"stop": "s9", "set": {"name": "X"}}, {"stop": "s1", "set": {"photos": ["p009"]}},
                    {"stop": "s1", "set": {"home": "x"}}, {"trip": {"dir": "up"}}, {"what": 1}):
            out = self.edit({"trip": {"title": "New"}}, bad, ok=False)
            self.assertIn("PROBLEM", out, bad)
            self.assertEqual(self.trip(), before)

    def test_split_and_drop_never_reuse_an_id(self):
        self.edit({"split": "s3", "at": "2030-05-10T17:00"}, {"drop": "s1"})
        ids = [(s["id"], s["from"][11:], s["level"]) for s in self.trip()["stops"]]
        self.assertEqual(ids, [("s2", "11:30", "guess"), ("s3", "15:00", "guess"), ("s4", "17:00", "guess")])
        self.edit({"drop": "s4"}, {"add": {"name": "Bakery", "from": "2030-05-11T09:00"}})
        self.assertEqual(self.trip()["stops"][-1]["id"], "s5")


    def test_a_dropped_stop_takes_its_road_along(self):
        self.edit({"drop": "s3"})
        self.assertEqual([r["ends"] for r in self.trip()["route"]], [["s1", "s2"]])
        self.assertNotIn("10.6", json.dumps(self.trip()["route"]))

    def test_a_stop_dropped_in_the_middle_leaves_no_trace(self):
        import page
        self.edit({"stop": "s1", "set": {"name": "A", "level": "sure", "source": "x"}},
                  {"stop": "s3", "set": {"name": "B", "level": "sure", "source": "x"}}, {"drop": "s2"})
        t = self.trip()
        self.assertEqual(t["route"], [])
        for word in ("10.5", "10.43", "10.46"):
            self.assertNotIn(word, json.dumps(t))
        self.assertNotIn("<polyline", page.route_svg(t) or "")
        self.assertEqual(t["away"], [["2030-05-10T10:00", "2030-05-10T11:00"], ["2030-05-10T15:00", "2030-05-11T10:00"]])

    def test_a_place_that_isnt_private_can_leave_one_road(self):
        self.edit({"drop": "s2", "join": True})
        self.assertEqual([r["ends"] for r in self.trip()["route"]], [["s1", "s3"]])

    def test_half_of_a_split_stay_leaves_no_trace_either(self):
        self.edit({"split": "s2", "at": "2030-05-10T13:00"})
        for half in ("s2", "s4"):
            before = (self.f / "trip.json").read_text()
            self.edit({"drop": half})
            self.assertEqual(self.trip()["route"], [], half)
            (self.f / "trip.json").write_text(before)
            self.edit({"drop": half, "join": True})
            self.assertEqual(len(self.trip()["route"]), 2, half)
            (self.f / "trip.json").write_text(before)

    def test_the_half_that_stays_doesnt_carry_the_others_place(self):
        self.edit({"split": "s2", "at": "2030-05-10T13:00"})
        for half in ("s2", "s4"):
            before = (self.f / "trip.json").read_text()
            self.edit({"drop": half})
            text = (self.f / "trip.json").read_text()
            self.assertNotIn("10.5", text)
            self.assertNotIn("PLACE_lake_lake", text)
            (self.f / "trip.json").write_text(before)

    def test_a_long_dropped_stop_takes_all_its_time_but_not_the_one_inside(self):
        self.edit({"add": {"name": "Kiosk", "from": "2030-05-10T12:00", "to": "2030-05-10T12:10"}}, {"drop": "s2"})
        t = self.trip()
        self.assertEqual(t["dropped"], [["2030-05-10T11:00", "2030-05-10T12:00"], ["2030-05-10T12:10", "2030-05-10T15:00"]])
        self.assertFalse(any(a <= "2030-05-10T13:30" <= b for a, b in t["away"]))
        self.assertTrue(any(a <= "2030-05-10T12:05" <= b for a, b in t["away"]))

    @unittest.skipUnless(MAC, "needs a Mac's sips")
    def test_photos_from_a_dropped_stop_never_come_in(self):
        self.photo("1.jpg", "2030:05:10 11:35:00")
        self.edit({"drop": "s2"})
        for more in ((), ("--on-the-way", "--home", "%s,%s" % HOME)):
            self.assertIn("1 photos from the time of a stop you dropped",
                          self.run_cli("photos", self.f, "--in", self.dir / "in", *more))
        self.assertEqual(self.trip()["photos"], [])

    def test_dropping_the_first_stop_drops_the_way_from_it(self):
        self.edit({"drop": "s1"})
        self.assertEqual(self.trip()["away"], [["2030-05-10T11:30", "2030-05-11T10:00"]])

    def test_a_stop_inside_a_longer_one_doesnt_take_its_time(self):
        self.edit({"add": {"name": "Kiosk", "from": "2030-05-10T12:00", "to": "2030-05-10T12:30"}}, {"drop": "s4"})
        self.assertEqual(self.trip()["away"], [["2030-05-10T10:00", "2030-05-11T10:00"]])

    def test_a_trip_that_became_a_repository_stops(self):
        (self.f / ".git").mkdir()
        self.assertIn("move the trip", self.run_cli("show", self.f, ok=False))

    def test_the_second_half_of_a_split_starts_clean(self):
        self.edit({"stop": "s3", "set": {"name": "Inn", "level": "sure", "source": "x", "text": "Slept", "url": "https://a.example.com"}},
                  {"split": "s3", "at": "2030-05-10T17:00"})
        a, b = self.trip()["stops"][2:]
        for k in ("url", "text", "source"):
            self.assertNotIn(k, b)
        self.assertEqual((a["lat"], b["lat"]), (10.6, 10.602))
        self.assertIn("PROBLEM", self.edit({"stop": "s4", "set": {"name": "Market", "level": "sure"}}, ok=False))

    def test_one_verb_real_times_and_whole_places(self):
        for bad in ({"stop": "s1", "drop": "s2"}, {"stop": "s1", "set": {"from": "2030-05-10T25:99"}},
                    {"split": "s3", "at": "2030-05-10T16:99"},
                    {"add": {"name": "X", "from": "2030-05-10T12:00", "lat": 10.5}}):
            out = self.edit(bad, ok=False)
            self.assertIn("PROBLEM", out)
            self.assertNotIn("broke", out)

    def test_the_last_id_is_not_used_again(self):
        self.edit({"drop": "s3"}, {"add": {"name": "Bakery", "from": "2030-05-11T09:00"}})
        self.assertEqual(self.trip()["stops"][-1]["id"], "s4")

    def test_a_folder_that_was_open_is_closed(self):
        f = self.dir / "open"
        f.mkdir(mode=0o755)
        self.run_cli("new", f, "--from", "2030-05-10", "--to", "2030-05-11", "--timeline", self.timeline())
        self.assertEqual(f.stat().st_mode & 0o077, 0)

    def test_a_photo_name_that_leaves_the_folder_is_refused(self):
        t = self.trip()
        t["photos"] = [{"id": "../../x"}]
        (self.f / "trip.json").write_text(json.dumps(t))
        self.assertIn("isn't one of ours", self.run_cli("show", self.f, ok=False))

    def test_the_map_shows_only_roads_between_checked_stops(self):
        import page
        self.edit({"stop": "s1", "set": {"name": "A", "level": "sure", "source": "x"}},
                  {"stop": "s2", "set": {"name": "B", "level": "sure", "source": "x"}})
        self.assertEqual(page.route_svg(self.trip()).count("<polyline"), 1)


class Shared(unittest.TestCase):
    PAGE = ('x["AF1QipMadeUp1",["https://lh3.googleusercontent.com/pw/AAA",3000,4000,null,[3000,4000,1]],1904639400000,'
            '"k",7200000,1,["z"]],["AF1QipMadeUp2",["https://lh3.googleusercontent.com/pw/BBB=s",3000,4000],1904725800000,'
            '"k",7200000],["AF1QipMadeUp1",["https://lh3.googleusercontent.com/pw/AAA",3000,4000],1904639400000,"k",0]')

    def test_reads_each_photo_once_with_its_local_time(self):
        import shared
        got = shared.items(self.PAGE)
        self.assertEqual([(p, str(t)) for p, _, t in got],
                         [("AF1QipMadeUp1", "2030-05-10 12:30:00"), ("AF1QipMadeUp2", "2030-05-11 12:30:00")])

    def test_only_these_dates_and_only_googles_addresses(self):
        import shared
        import tempfile
        asked = []
        real, shared._get = shared._get, lambda u, n: asked.append(u) or (
            self.PAGE.encode() if "goo.gl" in u else b"\xff\xd8\xff")
        self.addCleanup(setattr, shared, "_get", real)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(shared.fetch("https://%s/abc" % shared.SHORT, ["2030-05-10", "2030-05-10"], d)[:2], (1, 1))
        self.assertEqual(len(asked), 2)
        for bad in ("http://%s/abc" % shared.SHORT, "https://evil.example.com/a", "file:///etc/hosts",
                    "https://%s@evil.example.com/a" % shared.SHORT, ""):
            with self.assertRaises(TripError):
                shared.fetch(bad, ["2030-05-10", "2030-05-10"], "/nowhere")


class Cards(Trip):
    def test_every_open_stop_needs_a_card(self):
        self.edit({"stop": "s1", "set": {"name": "Paper Fox Cafe", "level": "sure", "source": "its own site"}})
        self.cards(self.card("s2"))
        out = self.run_cli("cards", self.f, ok=False)
        self.assertIn("s3 is guess and has no card", out)
        self.assertNotIn("s2 is", out)
        self.cards(self.card("s2"), self.card("s3"))
        self.assertEqual(len(json.loads(self.run_cli("cards", self.f))["cards"]), 2)
        self.assertIn("waiting for the answer", self.run_cli("check", self.f, ok=False))

    def test_an_unchecked_stop_is_a_problem_too(self):
        self.cards(self.card("s2"), self.card("s3"))
        self.assertIn("s1 is unchecked", self.run_cli("cards", self.f, ok=False))

    def test_one_card_can_ask_about_several_stops(self):
        self.edit({"stop": "s1", "set": {"level": "guess"}})
        self.cards(self.card(stops=["s1", "s2"]), self.card("s3"))
        self.run_cli("cards", self.f)
        self.cards(self.card(["s1"]))
        self.assertNotIn("broke", self.run_cli("cards", self.f, ok=False))

    def test_never_more_than_twelve(self):
        self.all_sure()
        self.cards(*[self.card() for _ in range(13)])
        self.assertIn("more than 12", self.run_cli("cards", self.f, ok=False))

    def test_text_never_becomes_code(self):
        self.all_sure()
        self.cards(self.card(title="</script><img src=x onerror=alert(1)>"))
        out = self.run_cli("cards", self.f, "--widget")
        self.assertNotIn("<img", out)
        self.assertEqual(out.count("</script>"), 1)
        self.assertIn("Your trip, one card at a time", out)

    @unittest.skipUnless(MORNING.is_file(), "only in the repo, next to Morning")
    def test_the_engine_is_still_mornings(self):
        ours = (SKILL / "cards.py").read_text()
        theirs = MORNING.read_text()
        ours = ours[ours.index("# --- copied"):ours.index("# --- end of the copy")]
        parts = re.split(r"\n(?=def |WIDGET = |LABELS = |# No )", ours)[1:]
        self.assertGreater(len(parts), 6)
        for p in parts:
            self.assertIn(p.strip(), theirs, "copy it again from morning.py: " + p[:40])


class Out(Trip):
    def test_the_link_holds_twenty(self):
        trip = {"stops": [{"id": "s%d" % i, "name": "x", "level": "sure", "place_id": "PLACE_number_%d" % i}
                          for i in range(45)]}
        links, left = t.maps(trip)
        self.assertEqual([x.split("place_ids=")[1].count(",") + 1 for x in links], [20, 20, 5])
        self.assertEqual(left, [])

    def test_the_link_leaves_out_guesses_and_says_so(self):
        self.edit({"stop": "s1", "set": {"name": "Paper Fox Cafe", "level": "sure", "source": "its site"}})
        out = self.run_cli("maps", self.f)
        self.assertIn("place_ids=PLACE_cafe_cafe\n", out)
        self.assertIn("Left out, with no exact place: s2, s3", out)

    def test_the_message_ends_with_the_link(self):
        self.all_sure()
        self.edit({"trip": {"message": "Two days by the lake."}}, {"stop": "s3", "set": {"save": False}})
        out = self.run_cli("message", self.f).strip()
        self.assertTrue(out.startswith("Two days by the lake."))
        self.assertTrue(out.endswith("place_ids=PLACE_cafe_cafe,PLACE_lake_lake"))

    @unittest.skipUnless(MAC, "needs a Mac's sips")
    def test_the_page(self):
        import jpeg
        self.photo("a.jpg")
        self.photo("b.jpg", "2030:05:10 12:00:00")
        self.run_cli("photos", self.f, "--in", self.dir / "in")
        self.all_sure()
        self.edit({"trip": {"title": "<b>Lake</b> weekend", "days": {"2030-05-10": {"heading": "Friday"}}}},
                  {"stop": "s1", "set": {"text": "Coffee & \"cake\" <script>x</script>", "url": "https://fox.example.com/"}},
                  {"photo": "p002", "set": {"hide": True}})
        self.run_cli("page", self.f)
        out = self.f / "out" / "page"
        text = (out / "index.html").read_text()
        self.assertNotIn("<script", text)
        self.assertNotIn("<b>Lake", text)
        self.assertIn("&lt;b&gt;Lake", text)
        self.assertIn("https://fox.example.com/", text)
        self.assertEqual(sorted(p.name for p in out.glob("*.jpg")), ["p001.jpg"], "a hidden photo stays out")
        for word in ("10.123", "20.543", "PLACE_home", "other_week"):
            self.assertNotIn(word, text)
        self.assertIsNone(jpeg.info((out / "p001.jpg").read_bytes())["at"])

    def test_a_guess_is_not_on_the_page(self):
        self.edit({"stop": "s1", "set": {"name": "Paper Fox Cafe", "level": "sure", "source": "its site"}},
                  {"stop": "s2", "set": {"name": "Wrong Lake"}})
        out = self.run_cli("page", self.f)
        self.assertIn("still open: s2, s3", out)
        self.assertNotIn("Wrong Lake", (self.f / "out" / "page" / "index.html").read_text())


if __name__ == "__main__":
    unittest.main()
