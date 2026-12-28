import json

from made_up import CAFE, HOME, Case, export, path, visit
import timeline
from timeline import TripError


class Cut(Case):
    def cut(self, data=None, first="2030-05-10", last="2030-05-11", **k):
        return timeline.cut(self.timeline(data), first, last, **k)

    def test_only_the_chosen_dates(self):
        trip, _ = self.cut()
        text = json.dumps(trip)
        self.assertNotIn("other_week", text)
        self.assertNotIn("11.777", text)
        self.assertEqual([s["place_id"] for s in trip["stops"]],
                         ["PLACE_cafe_cafe", "PLACE_lake_lake", "PLACE_inn_inn_"])

    def test_the_home_and_the_legs_next_to_it_are_gone(self):
        trip, left = self.cut()
        text = json.dumps(trip)
        for word in ("PLACE_home", "10.123", "10.129", "10.127", "20.54", "10.3", "20.7"):
            self.assertNotIn(word, text)
        self.assertEqual(left["home"], 2)
        self.assertEqual(len(trip["route"]), 2)
        self.assertEqual(trip["away"], [["2030-05-10T10:00", "2030-05-11T10:00"]])

    def test_a_leg_that_passes_home_with_no_visit_there_is_dropped_whole(self):
        data = {"semanticSegments": [
            visit("2030-05-10T10:00", "2030-05-10T11:00", CAFE, "PLACE_cafe_cafe"),
            path([("2030-05-10T11:20", (10.2, 20.61)), ("2030-05-10T11:40", (HOME[0] + .001, HOME[1]))]),
            visit("2030-05-10T13:00", "2030-05-10T14:00", (10.5, 20.9), "PLACE_lake_lake")],
            "userLocationProfile": export()["userLocationProfile"]}
        trip, left = self.cut(data)
        self.assertEqual((trip["route"], left["legs"]), ([], 1))
        self.assertEqual(len(trip["away"]), 2)

    def test_a_stop_by_the_home_is_home_even_unlabelled(self):
        data = export()
        data["semanticSegments"].append(
            visit("2030-05-11T21:00", "2030-05-11T22:00", (HOME[0] + .002, HOME[1]), "PLACE_corner_shop"))
        self.assertNotIn("corner", json.dumps(self.cut(data)[0]))

    def test_no_known_home_writes_nothing_until_told(self):
        data = export(profile=False)
        for s in data["semanticSegments"]:
            if "visit" in s:
                s["visit"]["topCandidate"]["semanticType"] = "UNKNOWN"
        with self.assertRaisesRegex(TripError, "where home is"):
            self.cut(data)
        self.assertNotIn("PLACE_home", json.dumps(self.cut(data, home=HOME)[0]))
        self.assertIn("PLACE_home", json.dumps(self.cut(data, no_home=True)[0]))

    def test_home_from_the_visits_when_there_is_no_profile(self):
        self.assertNotIn("PLACE_home", json.dumps(self.cut(export(profile=False))[0]))

    def test_a_low_score_is_a_guess_and_a_good_one_still_needs_checking(self):
        stops = self.cut()[0]["stops"]
        self.assertEqual([s["level"] for s in stops], ["unchecked", "guess", "guess"])

    def test_two_spots_in_one_stay(self):
        inn = self.cut()[0]["stops"][2]
        self.assertEqual(len(inn["spots"]), 2)
        self.assertIn("more than one spot", inn["why"])

    def test_files_it_cant_read_say_so(self):
        for data, words in (([{"visit": {}}], "iPhone"), ({"locations": []}, "isn't a Timeline")):
            f = self.dir / "t.json"
            f.write_text(json.dumps(data))
            with self.assertRaisesRegex(TripError, words):
                timeline.cut(str(f), "2030-05-10", "2030-05-11")

    def test_a_start_time_keeps_the_morning_out(self):
        trip, _ = self.cut(first="2030-05-10T11:15", last="2030-05-10T14:30")
        self.assertEqual([s["place_id"] for s in trip["stops"]], ["PLACE_lake_lake"])

    def test_dates(self):
        for a, b in (("10.5.2030", "2030-05-11"), ("2030-05-12", "2030-05-11"), ("2030-01-01", "2030-12-01"),
                     ("2031-01-01", "2031-01-02")):
            with self.assertRaises(TripError):
                self.cut(first=a, last=b)
