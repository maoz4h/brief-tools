# Notes for the next session (what the code does not show)

Public repo: write nothing personal here, not even about the owner. The leak gate checks this file too.

## 2026-12-14: worth-it moved here (step 1 of the single-source plan)
- worth-it now lives in `plugins/worth-it` (version 1.0.0). It is the one copy: the old repo maoz4h/worth-it-skill keeps only a marketplace entry that points here (git-subdir), so its installs keep updating from this folder. Change worth-it only here.
- Decision: everything personal is read at run time from the person's Brief (`CONTEXT.md`, `me.md`, `tools.md`) and `config/worth-it.md` (format 1). Their data (log, lessons, to-do, asked) stays in a data folder the config names, ideally a private repo; it is never in the plugin.
- Decision: config format 0 is the old `profile.md` in the plugin data folder. Installs with no Brief keep using it forever; nothing forces a re-setup. A Mac run with a Brief upgrades it to `config/worth-it.md` once (deterministic: `skills/worth-it/worth_it_data.py upgrade-config`), tested on `tests/configs/format-*.md` on every PR. Add a `format-<n>.md` for every new format.
- Decision: old data is copied, never moved or deleted (`worth_it_data.py move`); a file that differs is kept beside as `<name>.old-<date>`. The user deletes old folders themselves.
- Decision: the CHANGELOG stays inside the skill folder (`skills/worth-it/CHANGELOG.md`), because the phone copy (a skill folder copied into the person's repo) needs it next to SKILL.md for the "what's new" line.
- Decision: manifest `sample` is a file (`sample.md`), as the leak gate requires.
- The leak gate's word list flags the long name of the Mac installer (a generic word that is in the owner's Brief); the skill says "brew" instead. A false alarm, to allow in the private builder.
- binge-scout was restored from the commit before it went missing (2026-12-10, a publish that mirrored with `--delete` from a source that didn't list it). It got a v2 manifest because the gate treats it as a new plugin; its config is still format 0 in its data repo.
- Open: the publish script that mirrors the private source with `--delete` would remove `plugins/worth-it` and `plugins/binge-scout` again on its next run, unless its source lists both. Fix that before the next publish.
- Open: `plugins/newsletter` still fetches worth-it's SKILL.md from the old repo's path; that path now holds a pointer to this folder. Point it here when newsletter is next changed.
