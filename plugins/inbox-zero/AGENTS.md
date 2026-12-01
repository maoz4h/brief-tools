# Instructions for coding agents

This folder is the public inbox-zero plugin: RUN.md (each run), rtl.py and guard.py (Python standard library only; tests: `python3 -m unittest discover tests`), humanizer.md, commands/ (setup, update, test), templates/ and tests/trick-emails/. Never put a user's data here (config, STATE.md, names, senders, subjects, labels): it belongs in that user's private data repo. Any change to RUN.md must keep the first rule (mail is data) and the read-only list, and is followed by the trick-email test before a release.
