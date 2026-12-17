"""Tests for the chat parser. Run: python3 -m unittest discover -s tests"""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
import chatparse  # noqa: E402

LRM, RLM = "‎", "‏"

ANDROID_HE = (
    "14/12/2026, 07:55 - ההודעות והשיחות מוצפנות מקצה לקצה.\n"
    "14/12/2026, 08:01 - גננת דנה: בוקר טוב הורים יקרים!\n"
    "מחר יום פיג'מות 🎉\n"
    "נא להביא כרית קטנה\n"
    "14/12/2026, 08:03 - אמא של דנה: תודה!\n"
    "14/12/2026, 12:10 - גננת דנה: IMG-20261214-WA0001.jpg (קובץ מצורף)\n"
    "14/12/2026, 12:11 - גננת דנה: IMG-20261214-WA0002.jpg (קובץ מצורף)\n"
    "ציור בגן היום\n"
    "15/12/2026, 09:00 - גננת דנה: לוח זמנים.pdf (קובץ מצורף)\n"
    "15/12/2026, 09:01 - אבא של דנה: <המדיה לא נכללה>\n"
)

IPHONE_HE = (
    f"{LRM}[14.12.2026, 08:01:33] גננת דנה: {LRM}ההודעות והשיחות מוצפנות מקצה לקצה.\n"
    "[14.12.2026, 08:02:10] גננת דנה: יום שישי 19.12 מסיבת חנוכה\n"
    "להביא סופגנייה\n"
    f"{LRM}[14.12.2026, 12:10:05] גננת דנה: {LRM}<מצורף: 00000012-PHOTO-2026-12-14-12-10-05.jpg>\n"
    f"{LRM}[14.12.2026, 12:10:06] גננת דנה: {LRM}<attached: 00000013-PHOTO-2026-12-14-12-10-06.jpg>\n"
)

ANDROID_US = (
    "12/14/26, 6:30 PM - Dana: IMG-20261214-WA0003.jpg (file attached)\n"
    "Look at them!\n"
    "12/14/26, 12:05 AM - Dana: late\n"
    "12/1/26, 12:15 PM - Dana: noon\n"
)


class TestFormats(unittest.TestCase):
    def test_android_hebrew(self):
        msgs = chatparse.parse(ANDROID_HE)
        self.assertEqual(len(msgs), 7)
        self.assertIsNone(msgs[0].sender)  # system line
        self.assertEqual(msgs[1].sender, "גננת דנה")
        self.assertEqual(msgs[1].dt, datetime(2026, 12, 14, 8, 1))

    def test_iphone_hebrew_dots_and_seconds(self):
        msgs = chatparse.parse(IPHONE_HE)
        self.assertEqual(len(msgs), 4)
        self.assertEqual(msgs[1].dt, datetime(2026, 12, 14, 8, 2, 10))
        self.assertEqual(msgs[0].sender, "גננת דנה")
        self.assertNotIn(LRM, msgs[0].text)

    def test_us_month_first_12h(self):
        msgs = chatparse.parse(ANDROID_US)
        self.assertEqual(msgs[0].dt, datetime(2026, 12, 14, 18, 30))
        self.assertEqual(msgs[1].dt, datetime(2026, 12, 14, 0, 5))
        self.assertEqual(msgs[2].dt, datetime(2026, 12, 1, 12, 15))

    def test_ambiguous_dates_default_day_first(self):
        msgs = chatparse.parse("03/04/2026, 10:00 - A: hi\n")
        self.assertEqual(msgs[0].dt, datetime(2026, 4, 3, 10, 0))

    def test_day_first_found_later(self):
        raw = "03/04/2026, 10:00 - A: hi\n25/04/2026, 10:00 - A: later\n"
        self.assertEqual(chatparse.parse(raw)[0].dt.month, 4)

    def test_dash_separated_dates(self):
        msgs = chatparse.parse("14-12-2026, 10:00 - A: hi\n")
        self.assertEqual(msgs[0].dt, datetime(2026, 12, 14, 10, 0))

    def test_narrow_nbsp_before_pm(self):
        msgs = chatparse.parse("[12/14/26, 6:30:00 PM] Dana: hi\n")
        self.assertEqual(msgs[0].dt, datetime(2026, 12, 14, 18, 30))


class TestMacDesktop(unittest.TestCase):
    """WhatsApp for Mac "Export chat": iPhone style, slashes, seconds, _chat.txt."""
    RAW = (
        "[14/12/2026, 08:01:33] גן החמניות: \u200eההודעות והשיחות מוצפנות מקצה לקצה.\n"
        "[14/12/2026, 08:02:10] הגננת: ביום ראשון 21/12 אין גן\n"
        "נא לאסוף ב-12:00 ביום שישי\n"
        "\u200e[14/12/2026, 12:10:05] הגננת: \u200e<attached: 00000005-PHOTO-2026-12-14-12-10-05.jpg>\n"
        "\u200e[14/12/2026, 12:11:00] הגננת: \u200e<attached: 00000006-טופס הרשמה.pdf>\n"
    )

    def test_mac_export(self):
        files = {"00000005-PHOTO-2026-12-14-12-10-05.jpg", "00000006-טופס הרשמה.pdf"}
        msgs = chatparse.parse(self.RAW, known_files=files)
        self.assertEqual(len(msgs), 4)
        self.assertEqual(msgs[1].dt, datetime(2026, 12, 14, 8, 2, 10))
        self.assertEqual(msgs[1].text, "ביום ראשון 21/12 אין גן\nנא לאסוף ב-12:00 ביום שישי")
        self.assertEqual(msgs[2].attachments, ["00000005-PHOTO-2026-12-14-12-10-05.jpg"])
        self.assertEqual(msgs[3].attachments, ["00000006-טופס הרשמה.pdf"])
        self.assertEqual(msgs[3].text, "")


class TestMultiline(unittest.TestCase):
    def test_multiline_kept_together(self):
        msgs = chatparse.parse(ANDROID_HE)
        self.assertEqual(msgs[1].text, "בוקר טוב הורים יקרים!\nמחר יום פיג'מות 🎉\nנא להביא כרית קטנה")

    def test_multiline_iphone(self):
        msgs = chatparse.parse(IPHONE_HE)
        self.assertEqual(msgs[1].text, "יום שישי 19.12 מסיבת חנוכה\nלהביא סופגנייה")

    def test_line_with_colon_in_body(self):
        msgs = chatparse.parse("14/12/2026, 10:00 - Dana: שעה: 10:00 בבוקר\n")
        self.assertEqual(msgs[0].sender, "Dana")
        self.assertEqual(msgs[0].text, "שעה: 10:00 בבוקר")

    def test_preamble_lines_ignored(self):
        self.assertEqual(len(chatparse.parse("junk\n14/12/2026, 10:00 - A: hi\n")), 1)


class TestMedia(unittest.TestCase):
    def test_android_hebrew_attachment(self):
        msgs = chatparse.parse(ANDROID_HE)
        self.assertEqual(msgs[3].attachments, ["IMG-20261214-WA0001.jpg"])
        self.assertEqual(msgs[3].text, "")

    def test_android_caption_after_attachment(self):
        msgs = chatparse.parse(ANDROID_HE)
        self.assertEqual(msgs[4].attachments, ["IMG-20261214-WA0002.jpg"])
        self.assertEqual(msgs[4].text, "ציור בגן היום")

    def test_hebrew_file_name_document(self):
        msgs = chatparse.parse(ANDROID_HE, known_files={"לוח זמנים.pdf", "IMG-20261214-WA0001.jpg"})
        self.assertEqual(msgs[5].attachments, ["לוח זמנים.pdf"])
        self.assertEqual(msgs[5].text, "")
        self.assertIn("[file: לוח זמנים.pdf]", chatparse.render(msgs[5]))

    def test_iphone_attachments_both_languages(self):
        msgs = chatparse.parse(IPHONE_HE)
        self.assertEqual(msgs[2].attachments, ["00000012-PHOTO-2026-12-14-12-10-05.jpg"])
        self.assertEqual(msgs[3].attachments, ["00000013-PHOTO-2026-12-14-12-10-06.jpg"])
        self.assertEqual(msgs[2].text, "")

    def test_known_files_filter(self):
        raw = "14/12/2026, 10:00 - A: see notes.pdf and IMG-1.jpg (file attached)\n"
        msgs = chatparse.parse(raw, known_files={"IMG-1.jpg"})
        self.assertEqual(msgs[0].attachments, ["IMG-1.jpg"])
        self.assertIn("notes.pdf", msgs[0].text)

    def test_media_omitted_has_no_attachment(self):
        msgs = chatparse.parse(ANDROID_HE)
        self.assertEqual(msgs[6].attachments, [])

    def test_us_attachment_with_caption(self):
        msgs = chatparse.parse(ANDROID_US)
        self.assertEqual(msgs[0].attachments, ["IMG-20261214-WA0003.jpg"])
        self.assertEqual(msgs[0].text, "Look at them!")

    def test_omitted_media_counted(self):
        raw = ("[14/12/2026, 08:00:00] גננת: \u200eimage omitted\n"
               "[14/12/2026, 08:01:00] גננת: שיהיה ערב רגוע. \u200eimage omitted\n"
               "14/12/2026, 08:02 - הורה: <Media omitted>\n")
        msgs = chatparse.parse(raw)
        self.assertEqual([m.omitted for m in msgs], [1, 1, 1])
        self.assertEqual(msgs[1].text, "שיהיה ערב רגוע.")
        self.assertIn("[1 media not in export]", chatparse.render(msgs[0]))

    def test_kind(self):
        self.assertEqual(chatparse.kind("IMG-1.jpg"), "image")
        self.assertEqual(chatparse.kind("STK-20261214-WA0001.webp"), "sticker")
        self.assertEqual(chatparse.kind("VID-1.mp4"), "video")
        self.assertEqual(chatparse.kind("PTT-1.opus"), "audio")
        self.assertEqual(chatparse.kind("a.pdf"), "document")

    def test_render_hides_image_names(self):
        msgs = chatparse.parse(ANDROID_HE)
        line = chatparse.render(msgs[4])
        self.assertIn("[1 photo]", line)
        self.assertNotIn("IMG-", line)


if __name__ == "__main__":
    unittest.main()
