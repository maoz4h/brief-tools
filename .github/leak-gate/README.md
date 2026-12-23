# leak-gate

brief-tools is public. Each person's own details live in their private Brief and data repos and never come here.
This gate checks that. It is the required `leak-gate` check on `main`: no change merges without passing it.

## What it checks, on every pull request and every push to main

| Layer | What it catches | Where |
|---|---|---|
| Personal word list | names, people, places, groups, companies, project and repo names, emails and phones from the owner's private Brief and data repos; any run of 11+ words copied from a private data file | `leakgate.py`, hashes from the `LEAK_HASHES_*` secrets |
| Generic detectors | emails, phone numbers (Israeli and international), ID-shaped and card numbers, bank accounts, chat ids, `/Users/<name>` paths, links to the owner's private repos, links to someone's own documents, chats and hosted apps | `leakgate.py`, `config.json` |
| Data files | data-shaped files by name, folder and type (profile, seen, leads, config with values, contacts, calendars, mail, databases, media) outside `templates/`, `examples/` and `tests/` | `config.json` |
| The fake persona | in examples, tests, fixtures, templates and demo, the only person is **Dana** (דנה). Any other common first name is a hit | `common-names.hashes` |
| Hidden places | file names, code comments, commit messages and their author emails, the pull request's title, body and branch name, text and metadata inside images and PDFs (any EXIF, XMP or PNG text is refused) | `leakgate.py` |
| Plugin manifests | a plugin a pull request adds or changes needs `.claude-plugin/brief.json` (interface v2) and a `sample` message file (Dana only); plugins already on main without one only get a warning until migrated (`leakgate.py manifests` lists them) | `leakgate.py` |
| Secrets | keys and tokens | gitleaks, pinned and checksum-checked |
| Model review | what word lists miss: hints about a specific life (a child's school, a real schedule, a real client) | runs on the owner's Mac with their own Claude Code (no Claude token in GitHub) and sets the commit status `model-review`, also required |

Each finding names the rule and the place (file and line, or the commit), never the value it saw, so the public
check log repeats nothing. The gate fails closed: no word list or an error is a failure, and without a `model-review`
status there is no merge. A pull request may not add a job named like a required check (`check-name` rule).

## Why it cannot be skipped or switched off

- It runs on `pull_request_target`: the workflow and the gate's code come from `main`, never from the pull request.
  A pull request that edits the gate only changes it after it has merged. Nothing from the pull request is run;
  its commits are read as data. Pull requests from forks are refused.
- Branch protection on `main` (pull request required, `leak-gate` and `model-review` required, admins included) means
  every change passes through it.
- A pull request cannot add its own job called `leak-gate` or `model-review` to pass in place of the real one: the gate
  refuses any workflow that defines such a job with triggers other than main's gate workflow.
- Limit: a commit status can be set by anyone with write access. The owner's Mac logs every review it runs, and
  dev-loop's `Review check` compares the statuses on open pull requests with that log.

## The personal word list, without a word list in public

The owner's private Brief holds the builder (`scripts/leak-hashes-build.py` there, never here). It collects the
terms, hashes each one with HMAC-SHA256 under a fresh random salt, keeps 48 bits of each, and stores the result
(salt included) in the GitHub secrets `LEAK_HASHES_1` to `LEAK_HASHES_12`. It runs nightly, so a new person or group
in the Brief is protected the next day. Text already meant to be public (this repo, the plugins' source) is left out
of the list, so ordinary words don't trip it.

The gate splits the change into words (lowercased, accents and invisible characters removed, look-alike letters
folded, camelCase and Hebrew prefixes split), hashes every run of up to 6 words the same way, and fails on a match.
Long private lines are matched by 8-word shingles (winnowed, so any copied run of 11+ words is caught).

## Run it yourself

```bash
python3 .github/leak-gate/leakgate.py staged            # what you are about to commit
python3 .github/leak-gate/leakgate.py tree              # every file at HEAD
python3 .github/leak-gate/leakgate.py history           # every commit ever
python3 -m unittest discover -s .github/leak-gate/tests # the planted-leak tests
```

Before anything is public (the server gate is what counts; these stop it reaching GitHub at all):
- `git config core.hooksPath .githooks` once per clone (worktrees share it): `pre-commit` scans what you stage,
  `commit-msg` the message, `pre-push` every branch you push (`.githooks/prepush.py`).
- Draft, not installed: `.githooks/claude-guard.py`, a Claude Code PreToolUse hook (settings in
  `.githooks/claude-settings.draft.json`). Installed as `.claude/settings.json`, it would run before every Bash
  command in every session and block `git push` (also with `--no-verify`) and `gh pr`/`gh issue` create, edit and
  comment whose title, body or body file has a finding. Git can't force hooks from a repo; this is the part a session
  can't skip. It waits for the owner's yes.

The workflow uses `pull_request_target`, which GitHub blocks on public repos by default since December 2026 (the
run ends in `startup_failure`). The owner allows it with an Actions policy (Settings, Actions, Policies: allow the
`pull_request_target` event for this repo). The policy targets the workflow file by path, so a workflow added or
renamed later needs its own target in the policy, or it is blocked again. That is safe only while the workflow never checks out or runs the pull
request's code; `tests/test_workflow.py` pins that.
Locally the word list is read from `~/.config/leak-gate/hashes.json`, which the private builder writes.

## When it fails

Open the file and line it names and take the personal detail out, or write it generally ("the user", "your city").
Examples use Dana, `dana@example.com`, `050-0000000`. Strip image metadata with `exiftool -all= <file>`.
A real false alarm: change the wording, or (for the owner) add the word to the builder's allow list in the private
Brief. Never add a personal word to anything in this repo.

## Tests

`tests/` plants terms from an invented test Brief (`tests/fixtures/test-brief`, made-up words only) in every place a
leak could hide: text, comments, file names, examples, commit messages, the pull request body, PNG and JPEG
metadata, and copied private lines, plus disguises (invisible characters, look-alike letters, camelCase, joined
words). The gate must fail on each, and pass clean changes. Every miss found later becomes a new case.
