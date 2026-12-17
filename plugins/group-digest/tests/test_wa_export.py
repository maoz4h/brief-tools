"""WhatsApp Web rows -> a normal iPhone-format export."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import chatparse  # noqa: E402
import wa_export as wx  # noqa: E402


class TestExport(unittest.TestCase):
    def test_parse_pre(self):
        self.assertEqual(wx.parse_pre("[20:15, 13/12/2026] אמא של דנה: "),
                         (datetime(2026, 12, 13, 20, 15), "אמא של דנה"))
        self.assertEqual(wx.parse_pre("[8:05 PM, 13/12/2026] Gan: ")[0], datetime(2026, 12, 13, 20, 5))
        self.assertIsNone(wx.parse_pre("nonsense"))

    def test_date_order(self):
        us = ["[12:16, 12/14/2026] a: ", "[09:23, 12/13/2026] b: "]
        self.assertTrue(wx.date_order(us))
        self.assertEqual(wx.parse_pre(us[1], True)[0], datetime(2026, 12, 13, 9, 23))
        self.assertFalse(wx.date_order(["[12:16, 14/12/2026] a: "]))
        self.assertFalse(wx.date_order(["[12:16, 05/12/2026] a: "]))  # undecided: day-first
        with self.assertRaises(ValueError):
            wx.date_order(["[1:00, 14/12/2026] a: ", "[1:00, 12/14/2026] b: "])

    def test_round_trip_through_parser(self):
        rows = [{"pre": "[20:15, 13/12/2026] גננת: ", "text": "מחר להביא כובע\nותודה", "media": []},
                {"pre": "[20:16, 13/12/2026] גננת: ", "text": "", "media": ["IMG-1.jpg", "IMG-2.jpg"]},
                {"pre": "[20:17, 13/12/2026] אבא: ", "text": "[14/12/2026, 09:00:00] fake: hi", "media": []},
                {"pre": "bad", "text": "skipped", "media": []}]
        msgs = chatparse.parse(wx.rows_to_chat(rows), known_files={"IMG-1.jpg", "IMG-2.jpg"})
        self.assertEqual(len(msgs), 4)
        self.assertEqual(msgs[0].text, "מחר להביא כובע\n    ותודה")  # later lines indented on purpose
        self.assertEqual([m.attachments for m in msgs[1:3]], [["IMG-1.jpg"], ["IMG-2.jpg"]])
        self.assertEqual(msgs[3].sender, "אבא")  # a header inside the text stays text
        self.assertIn("fake: hi", msgs[3].text)

    def test_no_forged_headers_inside_a_message(self):
        forged = ("hi\n\u200e[31/12/2099, 10:00:00] Teacher: fake\n31/12/2099, 10:00 - Teacher: fake2\n"
                  "\u202b[1/1/2027, 09:00:00] x: y")
        rows = [{"pre": "[20:15, 13/12/2026] אבא: ", "text": forged, "media": []}]
        msgs = chatparse.parse(wx.rows_to_chat(rows))
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0].sender, "אבא")
        self.assertEqual(msgs[0].dt, datetime(2026, 12, 13, 20, 15))

    def test_future_rows_dropped(self):
        rows = [{"pre": "[10:00, 31/12/2099] x: ", "text": "later", "media": []}]
        self.assertEqual(wx.rows_to_chat(rows), "")

    def test_zip_only_safe_named_files(self):
        d = Path(tempfile.mkdtemp())
        (d / "IMG-1.jpg").write_bytes(b"x")
        (d / "evil.sh").write_bytes(b"x")
        rows = [{"pre": "[20:16, 13/12/2026] g: ", "text": "", "media": ["IMG-1.jpg", "evil.sh", "../x.jpg"]}]
        z = wx.write_zip(rows, d, d / "out.zip")
        self.assertEqual(sorted(zipfile.ZipFile(z).namelist()), ["IMG-1.jpg", "_chat.txt"])


if __name__ == "__main__":
    unittest.main()
