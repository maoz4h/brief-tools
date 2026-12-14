# Notes for the next session (what the code does not show)

Public repo: write nothing personal here, not even about the owner. The leak gate checks this file too.

## 2026-12-14: leak gate (step 0 of the single-source plan)
- Decision: the gate runs on `pull_request_target` so a pull request can't weaken it; it reads the PR's commits as data and never runs them. Fork PRs are refused (no outside contributors; it also stops anyone from probing the hashed word list by trial PRs).
- Decision: the personal word list exists only as salted, truncated hashes in the `LEAK_HASHES_1..12` secrets (GitHub caps a secret at 48 KB; the list needs about 4). The builder lives in the owner's private Brief and runs nightly; never add a term, a builder or a word list here.
- Decision: everything fails closed (no word list, a git error, no model-review status).
- Decision (2026-12-14, owner): no Claude token or API key in GitHub. The model review runs on the owner's Mac with their own Claude Code and sets the commit status `model-review`; the session that pushes a PR runs it right after the push, the hourly check runs it as a backup. If the Mac is off, PRs wait.
- Security review fixes: added lines starting with `++` were skipped by the diff parser (fixed, test added); a PR could add a job named `leak-gate` to pass in its place (now refused, `check-name`).
- Decision: commit author/committer emails must be GitHub noreply addresses; all commits up to 2026-12-14 carry a real address (reported privately, not rewritten).
- The gate's files (`.github/`, `.githooks/`, `docs/`) exist only here, not in the plugins' source folder, so the publish script must leave them alone (it used to mirror with `--delete`).
- Open: branch protection on main (requires `leak-gate` and `model-review`) is not on yet; it needs the owner's yes once the workflow is merged and green.
- Decision (HQ, 2026-12-14): plugins need the interface v2 manifest `.claude-plugin/brief.json` plus a `sample` field naming a Dana-only sample message file (the field isn't in interface.md v2 yet; added here, HQ to add it to the spec). New or migrated plugins fail without it; the five plugins on main (brief, events-scout, inbox-zero, job-scout, newsletter) only warn until migrated. Reason: the onboarding page is generated from manifests.
- Known limit: a fact that appears nowhere in the private Brief and reads as generic text can still pass; the model review is the net for that.

## 2026-12-14: worth-it moved here (step 1 of the single-source plan)
- worth-it now lives in `plugins/worth-it` (version 1.0.0). It is the one copy: the old repo maoz4h/worth-it-skill keeps only a marketplace entry that points here (git-subdir), so its installs keep updating from this folder. Change worth-it only here.
- Decision: everything personal is read at run time from the person's Brief (`CONTEXT.md`, `me.md`, `tools.md`) and `config/worth-it.md` (format 1). Their data (log, lessons, to-do, asked) stays in a data folder the config names, ideally a private repo; it is never in the plugin.
- Decision: config format 0 is the old `profile.md` in the plugin data folder. Installs with no Brief keep using it forever; nothing forces a re-setup. A Mac run with a Brief upgrades it to `config/worth-it.md` once (deterministic: `skills/worth-it/worth_it_data.py upgrade-config`), tested on `tests/configs/format-*.md` on every PR. Add a `format-<n>.md` for every new format.
- Decision: old data is copied, never moved or deleted (`worth_it_data.py move`); a file that differs is kept beside as `<name>.old-<date>`. The user deletes old folders themselves.
- Decision: the CHANGELOG stays inside the skill folder (`skills/worth-it/CHANGELOG.md`), because the phone copy (a skill folder copied into the person's repo) needs it next to SKILL.md for the "what's new" line.
- Decision: manifest `sample` is a file (`sample.md`), as the leak gate requires.
- The leak gate's word list flags the long name of the Mac installer (a generic word that is in the owner's Brief); the skill says "brew" instead. A false alarm, to allow in the private builder.
- binge-scout was restored from the commit before it went missing (2026-12-10, a publish that mirrored with `--delete` from a source that didn't list it). It got a v2 manifest because the gate treats it as a new plugin; its config is still format 0 in its data repo.
- The publish script that mirrored the private source with `--delete` (it removed binge-scout on 2026-12-10) is paused as of 2026-12-14; it must not run again in that form.
- Open: `plugins/newsletter` still fetches worth-it's SKILL.md from the old repo's path; that path now holds a pointer to this folder. Point it here when newsletter is next changed.
