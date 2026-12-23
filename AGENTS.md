# Working in brief-tools (for any coding agent: Claude Code, Codex CLI, Gemini CLI or others)

This repo is public. Nothing personal goes in it: no real names, places, schedules, emails, phones, data files or
links to anyone's own repos and documents. Each person's details live in their private Brief and data repos; plugins
read them at run time. Examples and tests use only the fake persona Dana (`dana@example.com`, `050-0000000`).

1. Setup, once per clone (every worktree of the clone shares it): `git config core.hooksPath .githooks`. Then
   `pre-commit` scans what you stage and `pre-push` scans every branch you push (changes, commit messages, commit
   emails) before it is public. Never bypass it (`--no-verify`); a block names the rule and the place.
2. Commit with your GitHub noreply email (`git config user.email <id>+<user>@users.noreply.github.com`).
3. Never push to `main`. Open a pull request. Two checks must pass before the owner merges it:
   - `leak-gate` (GitHub Actions, `.github/leak-gate/`): the hashed personal word list, generic detectors, data files,
     image metadata, commit messages, the PR text, gitleaks.
   - `model-review`: Claude reads the change for hints about a real life. It runs on the maintainer's Mac, not in
     GitHub. **Maintainer's sessions: right after every push to a PR branch, run** `/dev-loop:review` ("review
     <number>") from the installed dev-loop plugin, never the script in this checkout: a pull request could change
     its own reviewer. It sets the `model-review` status in about a minute. Nothing runs it later on its own; hq only
     says when a pull request has no review.
4. Every plugin needs `.claude-plugin/brief.json` (the interface v2 manifest) and a sample message file named in its
   `sample` field, using only Dana. A new plugin without them fails; older plugins get a warning until migrated.
   A new plugin also needs its card on the sales page: an entry in `site/tools.js` (English and Hebrew);
   `.github/site-check/check.py` fails the PR without it.
   Every setting a plugin's config can have is described in its manifest: under `options` when it's something a person
   can turn on (the "what can I turn on?" list is built from these), or by name under `settings` when it isn't (a
   time, a folder). `python3 plugins/brief/scripts/options.py check plugins/<name>` says what's missing; the
   options-check workflow fails the PR.
5. A failed check names the rule and the place, never the value. Fix the text; never add a personal word to this repo
   to "allow" it. Details: `.github/leak-gate/README.md`.
6. Notes for the next session: `docs/from-old-sessions.md`.
