---
description: Set up dev-loop - a leak scan before you push to a public repo, a model review of each pull request, and one page with all your roadmaps. Each part is optional. Run it again any time to change your answers.
---

# Set up dev-loop

Work with me one short question per message, and end each with the choices in words. Confirm what my Brief already answers in one line instead of asking it. Never write my words, files or answers into the plugin or any public repo. The scripts are in `${CLAUDE_PLUGIN_ROOT}/scripts`.

## 1. Read what you already know
- Find my Brief the way the brief skill says. No Brief: dev-loop needs one; offer `/brief:onboard` and stop.
- Read `CONTEXT.md`, `tools.md` and, if it exists, `config/dev-loop.md`. If it exists, this is a re-run: show my settings in a short list, ask which to change, and change only those. If I say "refresh the leak scan", or `devloop.py copy-check --brief <Brief>` prints `OLD` or `MISSING`: run `devloop.py copy-refresh` (it replaces only the copy in `~/.local/share/dev-loop`, no hook and no repo), then `copy-check` again: it should say `OK`. That one needs no other question.
- List my GitHub repos and which are public (`gh repo list <me> --json nameWithOwner,visibility`), if `gh` is signed in. If not, say how (`gh auth login`, in my own terminal) and go on without it.

## 2. What to look for (needed by the leak scan)
1. **Private words:** "Which words must never appear in a public repo? Your name, family, town, employer, clients, phone, private email..." Suggest ones from my Brief (names in `CONTEXT.md` and `me.md`), and let me remove any. Write them to `config/dev-loop-words.txt` in my Brief, one per line; a line may be a regular expression, `allow: <text>` lines mark text that's fine (for example the public name of a repo), and `binary: <pattern>` lines name binary files I checked myself (images are always fine; any other binary file stops the push, because it can't be read). Never show the file outside this chat.
2. **Private data:** which of my files hold my own life (default `CONTEXT.md, me.md, projects/*.md`; paths inside my Brief, or starting with `~/`). Any line of 40 or more characters copied from them into a public repo is a hit, and so is a file with one of their names.
3. **Secrets:** the scan uses gitleaks. If `gitleaks` isn't installed, say how (`brew install gitleaks`), and that until then every scan fails, so nothing goes out unchecked. No `brew` either (a new Mac doesn't have it): it is the Mac's standard installer; I install it first by pasting the one command from https://brew.sh into my own terminal.

## 3. The options, one at a time (skip any I don't want)
1. **Leak scan before push:** "Scan every push to your public repos first? A hit stops the push." For each public repo I have checked out on this computer, ask whether to add it. Write `Scan repos: <folder, folder>`, then run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/devloop.py hook-install <folder> --brief <Brief>` for each one and show what it printed. A repo that already has its own pre-push hook, or sets `core.hooksPath`, gets nothing: tell me to add one line to its own hook, `python3 ~/.local/share/dev-loop/devloop.py pre-push "$@" --brief "<Brief>"`.
2. **Model review:** "Have Claude read each pull request of a public repo for hints about your life, and set a check?" Write `Model review: <owner/repo, owner/repo>`. Tell me: run `/dev-loop:review` right after each push (it uses my own Claude Code, no token on GitHub), and to make it count, add `model-review` as a required check in the repo's branch protection, which I do myself on GitHub.
3. **Review check** (only with Model review on and the hq plugin installed): "Hear from HQ when a pull request's review never ran or never finished? yes or no" Write `Review check: on`. Tell me: it reports the pull request's number and the reason, and never starts a review.
4. **One roadmap:** "One page in your Brief with every project's Now, Next and Later?" Find roadmap files in my repos (ROADMAP.md, docs/roadmap.md, a roadmap.json) and ask which to list. Write `Roadmap file: docs/roadmaps.md` (or where I say, inside the Brief) and the list under `## Roadmaps`.

## 4. Write it
- Write `config/dev-loop.md` in my Brief in this shape (leave out the lines of options I said no to):

      # dev-loop config

      Format: 1
      Updated: <today>

      - Private words: config/dev-loop-words.txt
      - Private data: CONTEXT.md, me.md, projects/*.md
      - Scan repos: <~/Dev/repo, ~/Dev/other>
      - Model review: <owner/repo, owner/repo>
      - Review check: on
      - Roadmap file: docs/roadmaps.md

      ## Roadmaps
      - <name> | <path to its roadmap file>

- Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/devloop.py check-config --brief <Brief>` and fix what it says.
- Add a "## dev-loop" section to my Brief's `tools.md`: what it does for me, in one line, and which options are on.
- Commit and push the Brief.

## 5. Try it once
- With the leak scan on: run `devloop.py scan <one of the folders> --brief <Brief>` and show the result. A hit there is real: list it, and fix it with me before anything is pushed.
- With One roadmap on: run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/roadmap.py --brief <Brief>` and show the page's first lines.
- Say how to turn each part off: delete its line in `config/dev-loop.md` (and for the scan, the hook file it named).
