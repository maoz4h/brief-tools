#!/usr/bin/env python3
"""Make a Hebrew report display right to left in the Claude app.
   python3 rtl.py report.md   → prints the report so that:
   - every line with Hebrew starts and ends with U+200F (outside code blocks);
   - a line mixing Hebrew and English is split so each language gets its own line
     (hard line breaks, so the app never mixes the two directions on one line);
   - a trailing period after digits or Latin letters is dropped."""
import re, sys

RLM = "‏"
HEBREW = re.compile(r"[֐-׿]")
LATIN = re.compile(r"[A-Za-z]")
BREAK = "  "  # Markdown hard line break

def segments(body: str) -> list[str]:
    """Split a line into runs of words that are Latin (contain a Latin letter) or not."""
    words, out, kind = body.split(" "), [], None
    for w in words:
        k = "latin" if LATIN.search(w) and not HEBREW.search(w.split("-")[-1] if "-" in w else "") else "heb"
        if LATIN.search(w) and HEBREW.search(w):  # e.g. "OAuth-ה": treat as Latin
            k = "latin"
        if out and (k == kind or not w.strip(".,:;!?()\"'")):
            out[-1] += " " + w
        else:
            out.append(w)
            kind = k
    return [s.strip() for s in out if s.strip()]

def fix(text: str) -> str:
    out, in_code = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code or not HEBREW.search(line):
            out.append(line)
            continue
        body = line.strip(RLM).rstrip()
        body = re.sub(r"(?<=[0-9A-Za-z])[.,:]$", "", body)
        lead = re.match(r"^\s*", body).group(0)
        parts = segments(body[len(lead):]) if LATIN.search(body) else [body[len(lead):]]
        rendered = [f"{RLM}{p}{RLM}" if HEBREW.search(p) else p for p in parts]
        out.append(lead + (BREAK + "\n").join(rendered))
    # The app drops invisible characters at the very start of a message, so the first line would lose its
    # right-to-left mark. A visible emoji first keeps the mark in place.
    if out and out[0].startswith(RLM):
        out[0] = "📬 " + out[0]
    return "\n".join(out) + "\n"

if __name__ == "__main__":
    sys.stdout.write(fix(open(sys.argv[1], encoding="utf-8").read()))
