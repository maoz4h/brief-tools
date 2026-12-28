---
description: Set up trip-story - where your trips are kept, the language, and what this computer needs for albums. Run it again any time to change your answers.
---

# Set up trip-story

One short question per message, ending with the choices in words. Never write my answers into the plugin or any public repo.

## 1. Read what you already know
- Find my Brief the way the brief skill says. Read `CONTEXT.md`, `config/brief.md` and, if it exists, `config/trip-story.md` (then this is a re-run: show the settings, ask which to change). No Brief: trip-story works without one; say so, use the defaults and go to step 3.

## 2. Ask only what's missing
1. **Trips folder:** where trips are kept, default `~/Documents/trip-story`. It holds places and photos, so it can't be inside a git repository. If the folder is synced to a cloud drive, say so and ask if that's fine.
2. **Language** of the pages and messages. Offer the one my Brief shows.

Write `config/trip-story.md` in my Brief, commit, and push when the Brief has a remote:

    # trip-story config

    Format: 1
    Updated: <today>

    - Trips folder: ~/Documents/trip-story
    - Language: en
    - Album style: ask                 (or story, order, photos)
    - Book: ask                        (or a size and a kind, like 20x20 layflat)

## 3. This computer
It runs on a Mac. Check Google Chrome is in Applications: only the album needs it. If it's missing, tell me where to get it; don't install it.

## 4. A test
Run the plugin's own tests: `cd ${CLAUDE_PLUGIN_ROOT}/tests && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest`. They use a made-up trip and take under a minute. Say what passed.

## 5. Finish
- Add trip-story to my Brief's `tools.md` the way the brief plugin's setup does.
- Say: "Next time you're back from a trip, say 'trip story' with the dates, and give a Timeline export, a shared album, or both." Offer to start with a trip now: yes or no.
