---
description: Set up quality - scheduled self-checks for your Brief and tools. Reads your Brief, asks only what it doesn't know, schedules a quiet daily run and runs the first due check. Run it again any time to change your answers.
---

# Set up quality

Work with me one short question per message, and end each with the choices in words. Confirm what my Brief already answers in one line instead of asking it. Never write my answers into the plugin or any public repo. The skill's instructions are `${CLAUDE_PLUGIN_ROOT}/skills/quality/SKILL.md`; the helper is `${CLAUDE_PLUGIN_ROOT}/skills/quality/quality.py`.

## 1. Read what you already know
- Find my Brief the way the brief skill says. No Brief: quality needs one; offer `/brief:onboard` and stop.
- Read `CONTEXT.md`, `config/brief.md`, `tools.md` and, if it exists, `config/quality.md`. If it exists, this is a re-run: show my current settings in a short list, ask which to change, and change only those. On a re-run, also offer once, in one message, the options in step 2.7 my config doesn't have yet.
- On a Mac, run `quality.py tools` and show which installed tools the weekly check will look at.
- Check that `gh` is signed in (`gh auth status`); the blind sample and the repo list need it. If not, say how (`gh auth login`, in my own terminal).

## 2. Ask only what's missing, one at a time
1. **Repos:** which of my GitHub repos the checks read (blind sample, alignment, notes for the coverage scan). Offer the repos my Brief's project files name, or none.
2. **Repo owners:** which GitHub accounts to list for "every repo is read or skipped on purpose" (default: the owner of the repos above, or none).
3. **Skip repos:** if the list shows repos that aren't in Repos, ask for each: read it, or skip it, and why? A skipped repo gets a reason, in a few words.
4. **Blind sample size:** how many merged pull requests to sample a week (default 5, at most 20).
5. **Schedules:** show the defaults and ask whether to change any. Weekly check, blind sample, coverage scan: `weekly sunday`. Alignment audit: `monthly first sunday`. What's new: `weekly monday`. Each can be `off`, `daily`, `weekly <day>`, `monthly first <day>` or `monthly <1-28>`.
6. **Results:** where in my Brief the result files go (default `docs/quality`; it must be under `docs/`).
7. **Options, only where they apply** (skip each one that doesn't; a config without these lines works as before):
   - **A check's own repos:** only if I want the blind sample, the coverage scan or the alignment audit to read fewer or other repos than `Repos` (for example a sample from my main repos only). Each gets a `<Check> repos` line; the rest read `Repos`.
   - **Repo check:** only if I want "every repo read or skipped" more often than the weekly coverage scan: its own schedule, like `daily`. It's quiet on clean days.
   - **Language:** only if the result files should be in another language than `config/brief.md` says: `Language` for all of them, or one check's own line, like `Weekly check language`.
   - **Weekly check push:** only if the session can send push notifications and I want the weekly check's result line on my phone: `push`.
   - **Ask fallback:** only if some of my pull requests have no `Ask:` line and I keep a work queue or a push log that names them: the Brief files to search, like `queue.md`.
   - **What's new to inbox:** only if my `config/brief.md` names a Brief inbox and I want what's new's suggestions there too, for my own review of the inbox: `yes`.
   - **Public repos:** only with a repo check: "Tell you when a repo of yours is public and you didn't mean it?" Show the ones that are public now, and write the ones I confirm (`on` when none should be public, `off` to stop).
   - **Auto facts:** only if brief-learn is on: the weekly blind sample also checks up to 3 facts it wrote on its own: `yes`.
   - **About me checklist:** only if I want the coverage scan to say which parts about me are empty: `yes`.
8. **Local checks:** "Anything you want checked weekly or monthly that no tool covers yet?" For each one, write a `### <title>` block saying what to read, what counts as wrong, and when.

## 3. Write it
- Write `config/quality.md` in my Brief in this shape:

      # quality config

      Format: 1
      Updated: <today>

      - Results: docs/quality
      - Repos: <owner/repo, owner/repo> or none
      - Repo owners: <account, account> or none
      - Blind sample size: 5
      - Weekly check: weekly sunday
      - Blind sample: weekly sunday
      - Coverage: weekly sunday
      - Alignment: monthly first sunday
      - What's new: weekly monday
      - Blind sample repos: <owner/repo, owner/repo>
      - Coverage repos: <owner/repo, owner/repo>
      - Alignment repos: <owner/repo, owner/repo>
      - Repo check: daily
      - Language: <language>
      - Weekly check language: <language>
      - Weekly check notify: push
      - Ask fallback: <queue.md, log-pushes.md>
      - What's new to inbox: yes
      - Public repos: <owner/repo, owner/repo> or on
      - Auto facts: yes
      - About me checklist: yes

      ## Skip repos
      - <owner/repo>: <why> (<today>)

      ## Local checks

      ### <title>
      - When: weekly <day>, monthly first <day>, monthly <1-28>, daily or off
      - Read: ...
      - Wrong: ...

  The lines from `Blind sample repos` to `About me checklist` are optional: write only the ones I chose in step 2.7.
- Run `quality.py check-config` on it and fix it until it prints OK. Show it to me, and fix it until I say it's right. Commit it in my Brief ("quality: setup") and push.
- **Schedule:** one daily run, before Morning (default 06:30, my time zone from `config/brief.md`), that says "run quality". Where it runs comes from `config/brief.md`: on a Mac, a scheduled task in the Claude desktop app in my Brief folder; in the cloud, a routine on my Brief repo with `gh` access to the repos above (say that the weekly check then reads `tools.md` instead of the installed list). Never two of them; update one from an earlier setup.
- Add a "## quality" section to my Brief's `tools.md` the way the brief skill builds it.
- Add one line to my Brief's `checks.md` for the day after the first weekly slot: "quality set up · did the first checks find real things, at most 3 per check in Morning · Worse = noise, or a finding that was wrong".

## 4. First run
Run `quality.py due` and say which checks are due now. Ask whether to run them now (each can take a few minutes). On yes, run them as the skill says and show the result files. Each one I decline is marked done for this slot (`quality.py ran --state <Results>/last-runs.json --id <check>`), so it starts at its next slot and the heartbeat doesn't call it late. Commit and push `last-runs.json`.
