"""Shared-album page parsing and link checks (no network)."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import albums  # noqa: E402


def page(items, token=""):
    data = [None, items, token, ["AF1QipALBUMID", "שבוע שכולו חנוכה", []]]
    return ("<script>AF_initDataCallback({key: 'ds:0', hash: '1', data:[], sideChannel: {}});</script>"
            "<script>AF_initDataCallback({key: 'ds:1', hash: '2', data:" + json.dumps(data, ensure_ascii=False)
            + ", sideChannel: {}});</script>")


IMG = "https://lh3.googleusercontent.com/pw/ABC"


class TestParse(unittest.TestCase):
    def test_items_title_dedupe_video_and_hosts(self):
        items = [
            ["AF1Qip1", [IMG + "1", 4000, 3000], 1765000000000, "x", 0, 0, [], [], 0, {"15": []}],
            ["AF1Qip1", [IMG + "1", 4000, 3000], 1765000000000, "x", 0, 0, [], [], 0, {"15": []}],
            ["AF1Qip2", [IMG + "2", 4000, 3000], 1765000000000, "x", 0, 0, [], [], 0, {"76647426": []}],
            ["AF1Qip3", ["https://evil.example/pw/x", 1, 1], 0, "x", 0, 0, [], [], 0, {}],
        ]
        a = albums.parse_album(page(items))
        self.assertEqual(a["title"], "שבוע שכולו חנוכה")
        self.assertEqual([i["id"] for i in a["items"]], ["AF1Qip1"])
        self.assertFalse(a["partial"])

    def test_partial_flag(self):
        self.assertTrue(albums.parse_album(page([], token="NEXT"))["partial"])

    def test_sign_in_page_rejected(self):
        with self.assertRaises(albums.AlbumError):
            albums.parse_album("<html>Sign in</html>")


class TestLinks(unittest.TestCase):
    def test_only_google_photos_links(self):
        short = "https://" + ".".join(["photos", "app", "goo", "gl"])  # built here: an album short link is never in a file
        albums.check_link(short + "/exampleAlbum")
        albums.check_link("https://photos.google.com/share/exampleAlbum")
        for bad in (short.replace("https", "http") + "/x", "https://evil.example/x", "file:///etc/passwd",
                    short + ".evil.example/x"):
            with self.assertRaises(albums.AlbumError):
                albums.check_link(bad)


if __name__ == "__main__":
    unittest.main()
