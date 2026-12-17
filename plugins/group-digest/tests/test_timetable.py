"""A day with several lesson blocks: every block must come out under that day
(bug 2026-12-14: a Tuesday with four blocks came out as only one item)."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import ctypes
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"))
try:
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw
    import timetable
except ImportError:
    pdfium = None

DAYS = ["Sunday", "Monday", "Tuesday"]


def make_pdf(cells):
    """cells: [(x, y, text)] on one landscape page, Helvetica 9 pt."""
    pdf = raw.FPDF_CreateNewDocument()
    page = raw.FPDFPage_New(pdf, 0, 842, 595)
    font = raw.FPDFText_LoadStandardFont(pdf, b"Helvetica")
    for x, y, text in cells:
        obj = raw.FPDFPageObj_CreateTextObj(pdf, font, 9)
        buf = (text + "\x00").encode("utf-16-le")
        raw.FPDFText_SetText(obj, ctypes.cast(ctypes.c_char_p(buf), ctypes.POINTER(raw.FPDF_WCHAR)))
        raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, x, y)
        raw.FPDFPage_InsertObject(page, obj)
    raw.FPDFPage_GenerateContent(page)
    raw.FPDF_ClosePage(page)
    return pdfium.PdfDocument(pdf)


@unittest.skipIf(pdfium is None, "needs pypdfium2")
class TestDayColumns(unittest.TestCase):
    def test_every_block_of_a_busy_day(self):
        cells = [(100, 540, "Sunday"), (100, 528, "13/12"), (350, 540, "Monday"), (350, 528, "14/12"),
                 (600, 540, "Tuesday"), (600, 528, "15/12"),
                 (100, 480, "Sunday lesson bring library bag")]
        tuesday = ["Hebrew: Kesem 2, folder", "homework questions 77-78",
                   "Hebrew Dana red notebook", "Creative thinking", "Road safety yellow notebook"]
        for k, t in enumerate(tuesday):
            cells.append((580, 480 - 60 * k, t))
        cells.append((350, 300, "Monday math blue notebook"))
        doc = make_pdf(cells)
        cols = timetable.day_columns(doc, DAYS)
        self.assertEqual(list(cols), DAYS)
        self.assertTrue(cols["Tuesday"].startswith("Tuesday 15/12"))
        for t in tuesday:
            self.assertIn(t, cols["Tuesday"])
            self.assertNotIn(t, cols["Monday"] + cols["Sunday"])
        self.assertIn("blue notebook", cols["Monday"])
        self.assertNotIn("library", cols["Tuesday"])

    def test_no_header_row(self):
        self.assertIsNone(timetable.day_columns(make_pdf([(100, 500, "just a letter")]), DAYS))


if __name__ == "__main__":
    unittest.main()
