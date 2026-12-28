import copy
import json
import os
import re
import subprocess
import unittest

from made_up import MAC, Case
import album
import jpeg
import render
from timeline import TripError

try:
    render.chrome()
    CHROME = bool(MAC)
except TripError:
    CHROME = False


def made(n=24, stops=3, **k):
    """A trip with n photos spread over its stops, in memory."""
    ph = [{"id": "p%03d" % i, "was": "x", "taken": "2030-05-10T10:00:00", "w": 6000, "h": 4500} for i in range(1, n + 1)]
    st = [{"id": "s%d" % (i + 1), "name": "Stop %d" % (i + 1), "level": "sure", "from": "2030-05-10T1%d:00" % i,
           "to": "2030-05-10T1%d:30" % i, "lat": 10.4 + i / 10, "lng": 20.8 + i / 10, "text": "We stopped here.",
           "photos": [p["id"] for j, p in enumerate(ph) if j * stops // max(n, 1) == i]} for i in range(stops)]
    t = {"dates": ["2030-05-10", "2030-05-11"], "title": "Lake weekend", "lang": "en", "dir": "ltr", "stops": st,
         "route": [], "photos": ph}
    t.update(k)
    return t


class Draft(unittest.TestCase):
    def test_every_size_and_book_is_filled_and_within_the_rules(self):
        lupa = album.rules()
        for size, s in lupa["sizes"].items():
            for book in s["books"]:
                for style in album.STYLES:
                    t = made(40)
                    album.draft(t, style, size, book)
                    bad, _ = album.check(t)
                    self.assertEqual(bad, [], (size, book, style))
                    got = [p for u in t["album"]["units"] for p in u["photos"]]
                    self.assertEqual(got, [p["id"] for p in t["photos"]], "every photo once, in order")

    def test_books_lupa_doesnt_sell(self):
        for size, book in (("15x15", "layflat"), ("30x30", "soft"), ("10x10", "hard"), ("20x20", "gold")):
            with self.assertRaises(TripError):
                album.draft(made(), "story", size, book)
        for pages in (22, 25, 102):
            with self.assertRaises(TripError):
                album.draft(made(), "story", "20x20", "layflat", pages)

    def test_too_few_photos_says_how_many_spreads_are_missing(self):
        t = made(8)
        album.draft(t, "photos", "20x20", "layflat")
        self.assertIn("4 more spreads", album.check(t)[0][0])

    def test_the_styles(self):
        kinds = {}
        for style in album.STYLES:
            t = made()
            album.draft(t, style, "20x20", "layflat")
            kinds[style] = t["album"]["units"]
        self.assertEqual([u["layout"] for u in kinds["story"]][:2], ["map", "story"])
        self.assertTrue(all(u["heading"] and u["text"] == "10.5.2030" for u in kinds["order"]))
        self.assertFalse(any(u["heading"] or u["text"] for u in kinds["photos"]))

    def test_a_tall_photo_alone_is_not_cut(self):
        t = made(20)
        for p in t["photos"]:
            p.update(w=4500, h=6000)
        t["stops"][0]["photos"], t["stops"][1]["photos"] = ["p001"], [p["id"] for p in t["photos"][1:13]]
        album.draft(t, "story", "20x20", "layflat")
        got = {u["layout"] for u in t["album"]["units"] if len(u["photos"]) == 1}
        self.assertTrue(got <= {"tall", "whole"} and "tall" in got, got)
        self.assertEqual(album.boxes("tall", 4792, 2431, 1)[0][0][2] / 2431, 0.75)

    def test_one_photo_on_every_page_still_ends_even(self):
        for n in (24, 25):
            t = made(n)
            t["route"] = [{"ends": ["s1", "s2"], "day": "2030-05-10", "points": [[10.4, 20.8], [10.5, 20.9]]}]
            album.draft(t, "story", "20x20", "hard", per=1)
            self.assertEqual(album.check(t)[0], [], n)
            self.assertEqual([p for u in t["album"]["units"] for p in u["photos"]], [p["id"] for p in t["photos"]])

    def test_guesses_and_hidden_photos_stay_out(self):
        t = made()
        t["stops"][0]["level"] = "guess"
        t["photos"][-1]["hide"] = True
        album.draft(t, "photos", "20x20", "layflat")
        got = [p for u in t["album"]["units"] for p in u["photos"]]
        self.assertNotIn("p001", got)
        self.assertNotIn("p024", got)


class Geometry(unittest.TestCase):
    def test_inside_the_page_and_never_on_top_of_each_other(self):
        for w, h in ((4792, 2431), (7086, 2550), (5199, 3378), (1889, 1889), (1958, 2648), (3107, 2080), (1339, 1339)):
            for name, (low, high) in album.LAYOUTS.items():
                for n in range(low, high + 1):
                    for rtl in (False, True):
                        pics, text = album.boxes(name, w, h, n, rtl)
                        where = (w, h, name, n, rtl)
                        self.assertEqual(len(pics), n or 1, where)
                        every = pics + ([text] if text else [])
                        for b in every:
                            self.assertTrue(b[2] > 50 and b[3] > 50, where)
                            self.assertTrue(b[0] >= -1 and b[1] >= -1 and b[0] + b[2] <= w + 1 and b[1] + b[3] <= h + 1,
                                            where)
                        for i, a in enumerate(every):
                            for b in every[i + 1:]:
                                x = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
                                y = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
                                self.assertTrue(x < 1 or y < 1, where)
                        if text:
                            m = h * 0.05
                            self.assertTrue(text[0] > m and text[1] > m and text[0] + text[2] < w - m
                                            and text[1] + text[3] < h - m, where)
                            if w / h > 1.5 and (w, h) != (3107, 2080):
                                self.assertFalse(text[0] < w / 2 < text[0] + text[2], where)


@unittest.skipUnless(CHROME, "needs a Mac with Chrome")
class Words(Case):
    def test_words_that_pass_the_check_are_never_cut(self):
        """Draws the words of every size and layout in Chrome, and compares their height with their box."""
        lupa, frames, names = album.rules(), [], []
        samples = [("Kestrel Lake Picnic Garden", "10.5.2030"), ("W" * 30 + " MMMM", "Some WORDS here. " * 18),
                   ("The long way around the lake and back to the old inn again", "a\nb\nc\nd " + "word " * 60),
                   ("\u6e56\u8fb9\u7684\u5468\u672b" * 3, "\u6211\u4eec\u5728\u8fd9\u91cc\u505c\u4e0b\u6765\u3002" * 14 + "\U0001F600" * 9),
                   ("\u05d0\u05d2\u05dd \u05d4\u05d1\u05d6 " * 4, "\u05de\u05e9\u05e4\u05d8 \u05e2\u05dc \u05d4\u05d8\u05d9\u05d5\u05dc. " * 20)]
        passed = 0
        for size, s in lupa["sizes"].items():
            for book in s["books"]:
                kind, w, h = album.frame(size, book, lupa)
                for layout, n in (("framed", 1), ("framed", 4), ("story", 1), ("story", 3), ("tall", 1), ("map", 0)):
                    for i, (head, text) in enumerate(samples):
                        box = album.boxes(layout, w, h, n)[1]
                        got = album.fit(head, text, box, h)
                        if not got:
                            continue
                        passed += 1
                        t = {"photos": [], "stops": [], "route": [], "dir": "ltr", "lang": "en"}
                        u = {"layout": layout, "photos": ["x"] * n, "heading": head, "text": text}
                        code = album.unit_html(t, u, w, h, "/nowhere")
                        frames.append('<iframe width="%d" height="%d" srcdoc="%s"></iframe>' % (w, h, album.page.e(code)))
                        names.append((size, book, layout, n, i))
        self.assertGreater(passed, 100)
        f = self.dir / "all.html"
        f.write_text('<meta charset="utf-8">' + "".join(frames) + """<pre id="o"></pre><script>onload=async()=>{
            const fs=[...document.querySelectorAll("iframe")];await Promise.all(fs.map(x=>x.contentDocument.fonts.ready));
            document.getElementById("o").textContent="GOT"+JSON.stringify(fs.map(x=>{const t=x.contentDocument.querySelector(".t");
            return [t.scrollHeight,t.clientHeight]}))+"END"}</script>""", encoding="utf-8")
        r = subprocess.run([render.chrome(), "--headless=new", "--user-data-dir=" + str(self.dir / "prof"), "--no-first-run",
                            "--virtual-time-budget=20000", "--dump-dom", f.as_uri()], capture_output=True, text=True, timeout=90)
        got = json.loads(re.search(r"GOT(\[\[.*?\]\])END", r.stdout).group(1))
        self.assertEqual(len(got), len(names))
        self.assertEqual([(n, g) for n, g in zip(names, got) if g[0] > g[1] + 1], [])


class Edit(unittest.TestCase):
    def setUp(self):
        self.t = made()
        album.draft(self.t, "story", "20x20", "layflat")
        self.u = self.t["album"]["units"]

    def test_an_approved_one_never_changes_unless_named(self):
        album.edit(self.t, [{"unit": "b2", "set": {"locked": True}}])
        before = copy.deepcopy(self.u[1])
        self.assertEqual(album.edit(self.t, [{"all": True, "set": {"text": ""}}]), ["b2"])
        self.assertEqual(self.u[1], before)
        self.assertEqual(self.u[0]["text"], "")
        for c in ({"unit": "b2", "set": {"text": ""}}, {"unit": "b2", "drop": True}, {"unit": "b2", "after": "b5"},
                  {"unit": "b2", "set": {"locked": False, "text": ""}}, {"unit": "b2", "set": {"locked": False}}):
            with self.assertRaisesRegex(TripError, "approved"):
                album.edit(self.t, [c])
        self.assertEqual(self.u[1], before)
        for flag in (True, False):
            self.assertIn("b2", album.edit(self.t, [{"all": True, "set": {"text": "", "locked": flag}}]))
            self.assertEqual(self.u[1], before)
        for c in ({"drop": True}, {"after": "b5"}):
            with self.assertRaises(TripError):
                album.edit(self.t, [dict(c, unit="b2", set={"locked": True})])
        album.edit(self.t, [{"unit": "b2", "named": True, "set": {"text": "Shorter."}}])
        self.assertEqual(self.u[1]["text"], "Shorter.")

    def test_move_drop_add_and_layout(self):
        n = len(self.u)
        album.edit(self.t, [{"unit": "b3", "after": None}, {"unit": "b4", "drop": True},
                            {"add": {"layout": "row", "photos": ["p001", "p002"]}, "after": "b3"}])
        self.assertEqual([u["id"] for u in self.u[:3]], ["b3", "b%d" % (n + 1), "b1"])
        self.assertEqual(len(self.u), n)
        for bad in ({"unit": "b2", "set": {"layout": "full", "photos": ["p001", "p002"]}},
                    {"unit": "b2", "set": {"photos": ["p999"]}}, {"unit": "b2", "set": {"layout": "spiral"}},
                    {"unit": "b2", "set": {"pos": {"p001": "0;background:url(x)"}}}, {"unit": "b99", "drop": True},
                    {"unit": "b2", "after": "b2"}, {"cover": {"photo": "p999"}}, {"all": True, "set": {"photos": []}}):
            with self.assertRaises(TripError, msg=bad):
                album.edit(copy.deepcopy(self.t), [bad])

    def test_one_thing_at_a_time(self):
        for bad in ({"unit": "b3", "set": {"text": "x"}, "after": "b6"}, {"unit": "b3", "all": True, "set": {"text": ""}},
                    {"unit": "b3"}, {"cover": {"title": "x"}, "drop": True}):
            with self.assertRaises(TripError):
                album.edit(self.t, [bad])

    def test_a_hidden_photo_is_not_drawn_for_review(self):
        self.t["photos"][0]["hide"] = True
        self.assertNotIn("p001.jpg", album.unit_html(self.t, self.u[0], 4792, 2431, "/x"))

    def test_checks(self):
        self.t["photos"][0].update(w=900, h=600)
        self.t["photos"][1]["hide"] = True
        self.u[1]["text"] = "word " * 400
        self.t["stops"].pop()
        text = "\n".join(album.check(self.t)[0])
        for words in ("p001 is too small", "p002 isn't in the trip any more", "too many words", "s3, which was dropped"):
            self.assertIn(words, text)


@unittest.skipUnless(CHROME, "needs a Mac with Chrome")
class Export(Case):
    def test_exact_sizes_order_no_place_and_a_pdf(self):
        f = self.dir / "trip"
        self.run_cli("new", f, "--from", "2030-05-10", "--to", "2030-05-11", "--timeline", self.timeline())
        for i in range(12):
            self.photo("%02d.jpg" % i, "2030:05:10 1%d:%02d:00" % (0 if i < 6 else 2, i), size=(5200, 2700),
                       rgb=(20 * i, 120, 90))
        self.run_cli("photos", f, "--in", self.dir / "in")
        self.run_cli("edit", f, stdin=json.dumps(
            [{"trip": {"title": "Lake <script>"}}]
            + [{"stop": s, "set": {"name": n, "level": "sure", "source": "the person"}}
               for s, n in (("s1", "Paper Fox"), ("s2", "Kestrel Lake"), ("s3", "The Inn"))]))
        self.run_cli("album", f, "draft", "--style", "photos")
        trip = json.loads((f / "trip.json").read_text())
        trip["album"]["units"] = trip["album"]["units"][:12]
        (f / "trip.json").write_text(json.dumps(trip))
        self.run_cli("album", f, "export")
        out = f / "out" / "album"
        names = sorted(p.name for p in out.glob("*.jpg"))
        self.assertEqual(names, ["%03d.jpg" % i for i in range(1, 13)] + ["cover.jpg"])
        times = []
        for n in ["cover.jpg"] + names[:-1]:
            raw = (out / n).read_bytes()
            x = jpeg.info(raw)
            self.assertEqual((x["w"], x["h"]), (2803, 2752) if n == "cover.jpg" else (4792, 2431))
            self.assertIsNone(x["at"])
            self.assertLess(len(raw), 15000000)
            times.append(x["taken"])
        self.assertEqual(times, sorted(set(times)))
        pdf = (out / "album.pdf").read_bytes()
        self.assertEqual(len(re.findall(rb"/Type/Page/", pdf)), 13)
        self.run_cli("album", f, "sheet")
        self.assertTrue((f / "out" / "album-sheet.jpg").is_file())
        for p in f.rglob("*"):
            if p.is_file():
                self.assertNotIn(b"10.123", p.read_bytes(), p.name)

    def test_no_chrome_says_so(self):
        os.environ["TRIP_STORY_CHROME"] = ""
        self.addCleanup(os.environ.pop, "TRIP_STORY_CHROME")
        old, render.PLACES = render.PLACES, ("/nope",)
        self.addCleanup(setattr, render, "PLACES", old)
        path, os.environ["PATH"] = os.environ["PATH"], "/usr/bin"
        self.addCleanup(os.environ.__setitem__, "PATH", path)
        with self.assertRaisesRegex(TripError, "needs Google Chrome"):
            render.chrome()


if __name__ == "__main__":
    unittest.main()
