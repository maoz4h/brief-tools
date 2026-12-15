"""Keeps the sales page in step with the tools.

Fails when a plugin in .claude-plugin/marketplace.json has no card in site/tools.js,
when a card names a plugin that doesn't exist, or when a card is missing its
English or Hebrew title and line. Run: python3 .github/site-check/check.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SKIP = {"brief"}  # the base itself; the page is about it


def load_cards(text):
    start = text.index("window.TOOLS")
    body = text[text.index("=", start) + 1:].strip()
    if body.endswith(";"):
        body = body[:-1]
    return json.loads(body)


def problems(marketplace, cards):
    out = []
    plugins = {p["name"] for p in marketplace["plugins"]} - SKIP
    named = [c.get("plugin", "") for c in cards]
    for name in sorted(plugins - set(named)):
        out.append(f"no card for plugin '{name}': add one to site/tools.js")
    for c in cards:
        name = c.get("plugin", "")
        if name and name not in plugins:
            out.append(f"card names plugin '{name}', which is not in marketplace.json")
        if not name and not c.get("coming"):
            out.append("a card with no plugin must say \"coming\": true")
        if name and c.get("coming"):
            out.append(f"'{name}' is out, so its card can't say coming")
        for lang in ("en", "he"):
            v = c.get(lang)
            if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) and x.strip() for x in v)):
                out.append(f"card '{name or c.get('icon', '?')}' needs a title and a line in '{lang}'")
    if len(named) != len(set(n for n in named if n)) + named.count(""):
        out.append("a plugin has more than one card")
    return out


def main():
    marketplace = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    cards = load_cards((ROOT / "site/tools.js").read_text(encoding="utf-8"))
    found = problems(marketplace, cards)
    for p in found:
        print("site check:", p)
    print("site check:", "FAILED" if found else "ok")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
