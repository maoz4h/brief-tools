"""Read a weekly timetable PDF one day-column at a time. A plain text dump of
such a table mixes the columns, and a reader then easily takes only part of a
day; here every block in a day's column is kept, top to bottom."""
from __future__ import annotations

import re

DATE_LINE = re.compile(r"^\d{1,2}/\d{1,2}(/\d{2,4})?(\s+\S+){0,3}$")

DAYS = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי"]


def _find_headers(textpage, days):
    found = {}
    for day in days:
        s = textpage.search(day, match_whole_word=True)
        best = None
        while (r := s.get_next()):
            i, n = r
            boxes = [textpage.get_charbox(j) for j in range(i, i + n)]
            x0 = min(b[0] for b in boxes)
            x1 = max(b[2] for b in boxes)
            bottom = min(b[1] for b in boxes)
            if best is None or bottom > best[2]:  # the header is the highest occurrence
                best = (x0, x1, bottom)
        if best:
            found[day] = best
    return found


def day_columns(doc, days=DAYS) -> dict[str, str] | None:
    """{day: the column's text, top to bottom, all pages} or None when the
    document has no row of day headers."""
    first = doc[0].get_textpage()
    heads = _find_headers(first, days)
    if len(heads) < 3:
        return None
    width = doc[0].get_size()[0]
    order = sorted(heads.items(), key=lambda kv: (kv[1][0] + kv[1][1]) / 2)
    centers = [(d, (h[0] + h[1]) / 2) for d, h in order]
    header_bottom = min(h[2] for h in heads.values())
    gaps = [b - a for (_, a), (_, b) in zip(centers, centers[1:])]
    half = (sum(gaps) / len(gaps)) / 2 if gaps else width / 2
    cols = []
    for k, (d, c) in enumerate(centers):
        left = (centers[k - 1][1] + c) / 2 if k else max(0.0, c - half)
        right = (c + centers[k + 1][1]) / 2 if k + 1 < len(centers) else min(width, c + half)
        cols.append((d, left, right))
    out = {d: [] for d, _, _ in cols}
    for p in range(len(doc)):
        page = doc[p]
        tp = page.get_textpage()
        # below the header row (its date line sits about one line under the day name)
        top = header_bottom - 1 if p == 0 else page.get_size()[1]
        for d, left, right in cols:
            t = tp.get_text_bounded(left=left, bottom=0, right=right, top=top).strip()
            if t:
                out[d].append(t)
    result = {}
    for d, parts in sorted(out.items(), key=lambda kv: days.index(kv[0])):
        lines = "\n".join(parts).splitlines()
        dates = [ln for ln in lines if DATE_LINE.match(ln.strip())]
        body = [ln for ln in lines if not DATE_LINE.match(ln.strip())]
        head = f"{d} {dates[0].strip()}" if dates else d
        result[d] = head + "\n" + "\n".join(body)
    return result
