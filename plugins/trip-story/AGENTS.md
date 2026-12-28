# Instructions for coding agents

This folder is the public trip-story plugin. `skills/trip-story/SKILL.md` is what a run does; `commands/` holds new, setup and remove. Never put a real trip here: no places, photos, coordinates or names. Tests build a made-up trip and its pictures when they run (`tests/made_up.py`).

- `timeline.py` is the only code that opens a Timeline export. Nothing about the home may leave it.
- `cards.py` is a copy of Morning's card engine; change it there and copy it.
- `lupa.json` holds Lupa's sizes and limits with the day they were read.
- Run the tests: `cd tests && python3 -m unittest`. The photo and album ones need a Mac, and Chrome for the export.
