import unittest

from made_up import CAFE, HOME, LAKE, MAC, Case
import jpeg
import photos
import timeline
from timeline import TripError


@unittest.skipUnless(MAC, "needs a Mac's sips")
class Photos(Case):
    def trip(self, **k):
        t = {"dates": ["2030-05-10", "2030-05-11"], "stops": [], "photos": []}
        t.update(k)
        return t

    def with_timeline(self):
        got, _ = timeline.cut(self.timeline(), "2030-05-10", "2030-05-11")
        return self.trip(**got)

    def test_reads_time_place_size_and_turn(self):
        x = jpeg.info(self.photo("a.jpg", orientation=6).read_bytes())
        self.assertEqual((x["w"], x["h"], x["turn"]), (1200, 1600, 6))
        self.assertEqual(str(x["taken"]), "2030-05-10 10:30:00")
        self.assertLess(timeline.meters(x["at"], CAFE), 5)

    def test_clean_keeps_the_picture_and_drops_the_place(self):
        raw = self.photo("a.jpg", orientation=6, tail=b"ftypmp42 a short video 10.4N").read_bytes()
        out = jpeg.clean(raw)
        x = jpeg.info(out)
        self.assertEqual((x["w"], x["h"], x["turn"], x["at"]), (1200, 1600, 6, None))
        self.assertNotIn(b"ftyp", out)
        self.assertNotIn(b"\x88\x25", out[:400])
        self.assertTrue(out.endswith(b"\xff\xd9"))
        sos = raw.index(b"\xff\xda")
        self.assertIn(raw[sos:sos + 500], out)

    def test_no_saved_photo_keeps_its_place(self):
        for i, at in enumerate((CAFE, LAKE)):
            self.photo("%d.jpg" % i, "2030:05:10 1%d:45:00" % i, at)
        t = self.with_timeline()
        n, _ = photos.add(t, str(self.dir / "in"), str(self.dir / "out"))
        self.assertEqual(n, 2)
        for f in (self.dir / "out" / "photos").iterdir():
            self.assertIsNone(jpeg.info(f.read_bytes())["at"])
            self.assertNotIn(b"\x88\x25", f.read_bytes()[:400])

    def test_matched_by_time_and_what_stays_out(self):
        self.photo("cafe.jpg", "2030:05:10 10:30:00")
        self.photo("before-lake.jpg", "2030:05:10 11:25:00")
        self.photo("old.jpg", "2030:05:03 10:00:00")
        self.photo("home.jpg", "2030:05:10 07:00:00", HOME)
        t = self.with_timeline()
        n, left = photos.add(t, str(self.dir / "in"), str(self.dir / "out"))
        self.assertEqual((n, left["other_dates"], left["at_home"]), (2, 1, 1))
        self.assertEqual([s["photos"] for s in t["stops"]], [["p001"], ["p002"], []])
        n, left = photos.add(t, str(self.dir / "in"), str(self.dir / "out"))
        self.assertEqual((n, left["same"]), (0, 2))

    def test_photos_only_makes_guessed_stops_and_asks_about_home(self):
        self.photo("1.jpg", "2030:05:10 10:00:00")
        self.photo("2.jpg", "2030:05:10 10:20:00")
        self.photo("3.jpg", "2030:05:10 13:00:00", LAKE)
        self.photo("4.jpg", "2030:05:10 20:00:00", HOME)
        t = self.trip()
        with self.assertRaisesRegex(TripError, "where home is"):
            photos.add(t, str(self.dir / "in"), str(self.dir / "out"))
        n, left = photos.add(t, str(self.dir / "in"), str(self.dir / "out"), home=HOME)
        self.assertEqual((n, left["at_home"]), (3, 1))
        self.assertEqual([(s["level"], len(s["photos"])) for s in t["stops"]], [("guess", 2), ("guess", 1)])

    def test_photos_just_outside_a_stop_make_it_a_guess(self):
        self.photo("1.jpg", "2030:05:10 09:35:00")
        t = self.with_timeline()
        with self.assertRaisesRegex(TripError, "can include home"):
            photos.add(t, str(self.dir / "in"), str(self.dir / "out"), on_the_way=True)
        photos.add(t, str(self.dir / "in"), str(self.dir / "out"), on_the_way=True, home=HOME)
        self.assertEqual((t["stops"][0]["photos"], t["stops"][0]["level"]), (["p001"], "guess"))

    def test_late_photos_dont_undo_what_the_person_confirmed(self):
        self.photo("1.jpg", "2030:05:10 09:35:00")
        t = self.with_timeline()
        t["stops"][0].update(level="sure", source="the person")
        photos.add(t, str(self.dir / "in"), str(self.dir / "out"), on_the_way=True, home=HOME)
        self.assertEqual(t["stops"][0]["level"], "sure")

    def test_photos_from_home_stay_out(self):
        self.photo("1.jpg", "2030:05:10 09:52:00", HOME)
        self.photo("2.jpg", "2030:05:10 08:00:00", HOME)
        t = self.with_timeline()
        self.assertEqual(photos.add(t, str(self.dir / "in"), str(self.dir / "o"))[0], 0)
        self.assertEqual(photos.add(t, str(self.dir / "in"), str(self.dir / "o"), on_the_way=True, home=HOME)[0], 0)
        t["stops"], t["away"] = [], []
        t["timeline"] = True
        photos.add(t, str(self.dir / "in"), str(self.dir / "o"))
        self.assertEqual((t["stops"], t["photos"]), ([], []))

    def test_photos_with_no_place_are_counted(self):
        raw = jpeg.clean(self.photo("1.jpg").read_bytes())
        (self.dir / "in" / "1.jpg").write_bytes(raw)
        (self.dir / "in" / "times.json").write_text('{"1.jpg": "2030-05-10T10:30:00"}')
        t = self.trip()
        self.assertEqual(photos.add(t, str(self.dir / "in"), str(self.dir / "o"), home=HOME)[1]["no_place"], 1)

    def test_the_same_name_from_two_people_is_two_photos(self):
        self.photo("1.jpg", rgb=(1, 2, 3))
        t = self.with_timeline()
        photos.add(t, str(self.dir / "in"), str(self.dir / "o"))
        self.photo("1.jpg", rgb=(200, 2, 3))
        self.assertEqual(photos.add(t, str(self.dir / "in"), str(self.dir / "o"))[0], 1)

    def test_a_link_to_another_file_is_not_followed(self):
        real = self.photo("1.jpg").rename(self.dir / "outside.jpg")
        (self.dir / "in" / "2.jpg").symlink_to(real)
        self.assertEqual(photos.add(self.with_timeline(), str(self.dir / "in"), str(self.dir / "o"))[0], 0)

    def test_a_damaged_note_doesnt_stop_the_others(self):
        good, bad = self.photo("1.jpg"), self.photo("2.jpg", rgb=(9, 9, 9))
        raw = bytearray(bad.read_bytes())
        for tag in (b"\x87\x69\x00\x04", b"\x00\x02\x00\x05"):  # a pointer that is text, a place that isn't numbers
            one = bytes(raw).replace(tag, tag[:3] + b"\x02", 1)
            bad.write_bytes(one)
            jpeg.info(one)
        self.assertEqual(photos.add(self.with_timeline(), str(self.dir / "in"), str(self.dir / "o"))[0], 2)
        self.assertTrue(good.is_file())

    def test_times_beside_the_photos(self):
        raw = jpeg.clean(self.photo("1.jpg").read_bytes())
        (self.dir / "in" / "1.jpg").write_bytes(raw)
        t = self.with_timeline()
        self.assertEqual(photos.add(t, str(self.dir / "in"), str(self.dir / "out"))[1]["no_time"], 1)
        (self.dir / "in" / "times.json").write_text('{"1.jpg": "2030-05-10T10:30:00", "x": 5}')
        self.assertEqual(photos.add(t, str(self.dir / "in"), str(self.dir / "out"))[0], 1)
        self.assertEqual(t["stops"][0]["photos"], ["p001"])

    def test_a_broken_file_is_counted_not_fatal(self):
        self.photo("1.jpg")
        (self.dir / "in" / "2.jpg").write_bytes(b"\xff\xd8\xff\xe1\x00")
        n, left = photos.add(self.with_timeline(), str(self.dir / "in"), str(self.dir / "out"))
        self.assertEqual((n, left["unreadable"]), (1, 1))
