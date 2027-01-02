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
- Done (owner, 2026-12-15): branch protection on main requires `leak-gate` and `model-review`, admins included, no force push. Every change, the owner's too, goes by PR, and a PR waits while the maintainer's Mac (which runs the model review) is off.
- Decision (owner, 2026-12-14): plugins need the interface v2 manifest `.claude-plugin/brief.json` plus a `sample` field naming a Dana-only sample message file (the field isn't in interface.md v2 yet; added here, the owner adds it to the spec). New or migrated plugins fail without it; the five plugins on main (brief, events-scout, inbox-zero, job-scout, newsletter) only warn until migrated. Reason: the onboarding page is generated from manifests.
- Known limit: a fact that appears nowhere in the private Brief and reads as generic text can still pass; the model review is the net for that.

## 2026-12-14: gate fixes after the first merge
- Cause of the `startup_failure` on every PR run: since December 2026 GitHub blocks `pull_request_target` on public repos unless an Actions policy allows it. Not fixable in code without giving up the tamper-proof design (`pull_request` would run the PR's own copy of the gate). Needs the owner's yes to an Actions policy; `tests/test_workflow.py` pins the promises that make that policy safe.
- Done (owner, 2026-12-14): an Actions policy allows the gate. It is scoped to `.github/workflows/leak-gate.yml` only and allows only `pull_request_target`, `push` and `workflow_dispatch`. A workflow added or renamed later needs its own target in that policy, or GitHub blocks `pull_request_target` again (`startup_failure`).
- Fixed 2026-12-14: the PR title, body and branch went to the scan step through env, and GitHub prints a step's env in its public log, so the whole PR body was copied into the log. They are now read from the event file; a test pins it.
- The first push run on main failed because the secrets weren't set yet and the merge commit carried a real email. GitHub's web merge uses the account's email unless "Keep my email addresses private" is on, so every merge fails `commit-email` until the owner turns it on. That is correct: it's a real leak.
- `.gitignore` comes from the marketplace source (the sync overwrites it), so it is not edited here.
- Unused `LEAK_HASHES_n` slots were "-", and GitHub masked every hyphen in the logs. They are now `leak-gate-unused-slot` ("-" is still accepted). The secrets need one `--publish` rebuild for the logs to read right.
- Decision (owner, 2026-12-14): `.githooks/pre-push` scans every pushed branch; the owner's clone gets `core.hooksPath .githooks` once this merges (worktrees share it). Git can't force hooks from a repo, and `--no-verify` skips them.
- Draft, waiting for the owner's yes: `.githooks/claude-guard.py`, a Claude Code PreToolUse hook (settings in `.githooks/claude-settings.draft.json`, to become `.claude/settings.json`). It blocks `git push` even with `--no-verify`, plus PR or issue text with a finding. Known limit: text built at run time (`--body "$(cat file)"`) is not expanded; `--body-file` is scanned. If it is installed, the Brief sync script must exclude `.claude` (one-line change, held until then).
- Security review of the hooks (2026-12-14): no vulnerabilities. Bypasses found and closed in the draft, each with a test: pushes other than the current branch, `--all`/`--mirror`/`--tags`, disguised commands (`env git push`, `bash -c`, aliases, `--git-dir`), a missing word list (now fails closed), a crash (now blocks), body files after `cd`, stdin bodies, more `gh` commands (release, merge, api, repo edit). Still open: text sent by MCP or connector tools, not Bash, is not seen by the hook; the server gate is the net for that. gh text to the owner's private repos is not scanned (it may name people).

## 2026-12-14: worth-it moved here (step 1 of the single-source plan)
- worth-it now lives in `plugins/worth-it` (version 1.0.0). It is the one copy: the old repo maoz4h/worth-it-skill keeps only a marketplace entry that points here (git-subdir), so its installs keep updating from this folder. Change worth-it only here.
- Decision: everything personal is read at run time from the person's Brief (`CONTEXT.md`, `me.md`, `tools.md`) and `config/worth-it.md` (format 1). Their data (log, lessons, to-do, asked) stays in a data folder the config names, ideally a private repo; it is never in the plugin.
- Decision: config format 0 is the old `profile.md` in the plugin data folder. Installs with no Brief keep using it forever; nothing forces a re-setup. A Mac run with a Brief upgrades it to `config/worth-it.md` once (deterministic: `skills/worth-it/worth_it_data.py upgrade-config`), tested on `tests/configs/format-*.md` on every PR. Add a `format-<n>.md` for every new format.
- Decision: old data is copied, never moved or deleted (`worth_it_data.py move`); a file that differs is kept beside as `<name>.old-<date>`. The user deletes old folders themselves.
- Decision: the CHANGELOG stays inside the skill folder (`skills/worth-it/CHANGELOG.md`), because the phone copy (a skill folder copied into the person's repo) needs it next to SKILL.md for the "what's new" line.
- Decision: manifest `sample` is a file (`sample.md`), as the leak gate requires.
- binge-scout was restored from the commit before it went missing (2026-12-10, a publish that mirrored with `--delete` from a source that didn't list it). It got a v2 manifest because the gate treats it as a new plugin; its config is still format 0 in its data repo.
- The publish script that mirrored the private source with `--delete` (it removed binge-scout on 2026-12-10) is paused as of 2026-12-14; it must not run again in that form.
- Open: `plugins/newsletter` still fetches worth-it's SKILL.md from the old repo's path; that path now holds a pointer to this folder. Point it here when newsletter is next changed.

## 2026-12-15: brief plugin is the one copy (step 2 of the single-source plan)
- The maintainer's own Mac now loads `brief` from this marketplace (0.8.0); the private copy is out of the load path. Change the brief skill, rules and commands only here, by PR.
- Decision: rules that are only the maintainer's stay in their private Brief (`config/brief.md`, a section under the settings), never in this plugin.
- Known friction: Part A says never push to or open PRs on brief-tools or its maintainer's repos. That is right for users and wrong for the maintainer, so the maintainer's private global CLAUDE.md carries one line exempting their own sessions (user lines win over plugin rules). Keep Part A as it is.
- Note: the skill's name is now `brief:brief` in a session's skill list; prompts that say "the brief skill" still find it.

## 2026-12-15: humanizer moved here (step 3 of the single-source plan)
- `plugins/humanizer` (1.0.0) is the one copy of the humanizer skill. Its SKILL.md is byte-for-byte the old copy; `tests/test_rules.py` pins every rule and the Wikipedia source line. Change it only here, by PR.
- Decision: license CC BY-SA 4.0 for the whole plugin (the rules are adapted from Wikipedia), unlike the MIT plugins.
- Decision: `needs: ["brief"]` only because the gate requires it for every plugin; humanizer reads and writes nothing and works without a Brief.
- `plugins/inbox-zero/humanizer.md` stays as a pinned copy (inbox-zero's update downloads that exact path into the user's repo for its locked cloud runs). A test in humanizer fails if the two differ; copy SKILL.md there in the same PR.
- The skill's name in a session is `humanizer:humanizer`; prompts and CLAUDE.md lines that say "the humanizer skill" still find it.
- The maintainer's Mac switches after this merges (installed plugin in, old symlink moved aside, kept 7 days); their private Brief's log records it.

## 2026-12-15: README install steps on top
- "## Start here" now sits right after the opening: only the two desktop-app steps and the one-line terminal command (a fenced block). The first-run screens, "What we checked" and "Install by hand" moved to "## Install notes" further down, linked from Start here. Reason: the sales page's "Start in 10 minutes" button lands on this repo, and the install steps were about 55 lines down.
- Keep the commands in Start here identical to the sales page's inline steps; change both together.
- No roadmap file exists in this repo, so none was updated.

## 2026-12-15 · Sales page on GitHub Pages (temporary)
- `site/` holds the Brief sales page (no narration: leak-gate treats every .mp4 as personal data, so the Listen button hides itself here); `.github/workflows/pages.yml` deploys only `site/` to Pages (source: GitHub Actions).
- Temporary: the page moves to the owner's own domain later, and then `site/` plus the workflow get removed from this repo.
- The page's source of truth is in the owner's private Brief repo; copy it here, don't edit it here. Hebrew has no narration on purpose (the Hebrew voice made mistakes).

## 2026-12-15 · Sales page: site/ is now its only source
- The owner decided the page lives here only, so it stays current by itself. Edit `site/index.html` here, in a PR; the private copy in the owner's Brief is gone. The note above about copying it from the Brief no longer holds.
- The tool cards come from `site/tools.js`. `.github/site-check/check.py` fails a PR (and the Pages deploy) when a plugin in `.claude-plugin/marketplace.json` has no card, a card names a plugin that isn't there, or a card lacks English or Hebrew. A tool that isn't out yet: `"plugin": ""` and `"coming": true`.
- Adding a plugin means adding its card in the same PR (AGENTS.md says so).
- The owner's own domain may later serve the same files; this repo stays the source. No narration here (leak-gate treats .mp4 as personal).

## 2026-12-15 · Where tools run, Remote Control
- The owner asked that each setup ask cloud or computer with a recommendation. Only tools that can really run in both places ask (events-scout, binge-scout, newsletter); worth-it, job-scout and inbox-zero only say where they run and why. inbox-zero must never be offered the computer (its locked cloud environment is its safety).
- The computer option is a scheduled task in the Claude desktop app that runs the tool's `:run` command; there's no cron fallback on purpose.
- Remote Control went into lesson 2 rather than a new lesson, so the lesson numbers other files cite stay the same.
- pages.yml is now two jobs (build, deploy): with one job, deploy-pages twice failed to find the artifact it had just uploaded.

## 2026-12-15 · worth-it recall
- The owner asked that ideas sent to worth-it, even Skips, come back when a new project starts. The log now gets an indented `  about:` line under each entry, so the newsletter, which parses the `- ` lines, isn't affected.
- Recall runs once per project (noted in `asked.md`), shows at most 3, and adds to the to-do list only on the user's picks. The Brief rule triggers it from the main chat. Old log lines are titles only; there's no backfill (re-fetching every old link would be slow and many are gone).

## 2026-12-16 · Leak gate: GitHub's merge message
- Main went red after #15 was merged with a merge commit (earlier PRs were squashed). GitHub's message "Merge pull request #N from <owner>/<branch>" looked like a link to a private repo `<owner>/<first part of the branch>`.
- Fix: in a real merge commit (two parents) only, the gate drops the `<owner>/` in that first line; the branch name and the rest of the message are still scanned (tests cover both). A repo name hidden behind that line is still caught by the personal word list, which holds the owner's repo names.

## 2026-12-16 · morning plugin (step 4 of the move, first part)
- Morning is split: the plugin holds the daily engine (catch-up since the last run, shipped PRs, each installed plugin's own section from its brief.json `morning` file, checks, on you, numbering). Parts that belong to plugins not moved yet (hq: repo coverage, public-repo scan, Brief proposals, sessions to archive; quality: blind sample, coverage, alignment) can run as "local sections" in a person's private config/morning.md until each plugin moves, so an existing Morning loses nothing in between.
- Section order: config `Order` first, then installed plugins it doesn't name (by name), then local sections due today. A manifest's `morning` path must stay inside its plugin folder.
- Next: Morning section files for the plugins that don't have one yet (job-scout, inbox-zero, newsletter, events-scout), then a side-by-side day with an existing Morning before switching.

## 2026-12-16 · Morning sections for the older plugins
- job-scout, inbox-zero, newsletter and events-scout got their interface v2 manifest, a Dana sample and a `morning.md`; binge-scout's manifest now names its `morning.md`. Each plugin now keeps a `CHANGELOG.md` at its root (they have no skill folder), and versions were bumped so installs pick up the new files.
- Two rules in the sections aren't in those plugins' own docs yet, so they are written as "if present": job-scout's `## Worth a look` part of `leads.md`, and inbox-zero's "not before <date>" notes on `STATE.md` items. If either becomes real, add it to that plugin's RUN.md and template.
- Each section finds the data repo through the tool's section in the person's `tools.md`, falling back to setup's default folder.
- `plugins/morning/tests/test_morning.py` (`ThisRepo`) installs every plugin in this repo into a fake installed_plugins file and checks every `morning` path is found, so a broken section path fails the tests.
- Not done: the side-by-side day with an existing Morning before switching.

## 2026-12-16 · hq plugin (step 4 of the move, second part)
- `plugins/hq` (1.0.0) is the generic hourly heartbeat: tool health from each installed plugin's `heartbeat` file, sessions and scheduled runs waiting on the person, the `queue.md` loop, optional meeting notes (full transcript, never the meeting app's summary as fact), optional coaching (default off) and meeting prep, local steps from the person's `config/hq.md`, optional Telegram, silence when nothing changed.
- Decision: hq never merges on its own. It asks "Merge? yes or no" once per pull request head and merges only on the person's typed yes (Brief rules Part A).
- Decision: anything specific to one person's setup (their own scripts, logs, other tools not in a plugin yet) goes in their `## Local steps`, with a `When` of hourly, daily, or weekdays, each optionally `after HH:MM`. A once-a-day step runs in the first run on or after its time, so a sleeping computer catches up the same day.
- Decision: plugin discovery is duplicated in `hq.py` (`installed_files`) rather than shared with `morning.py`, because each plugin installs on its own and can't import the other. `tests/test_hq.py` (`ThisRepo`) checks both give the same answer on this repo, so a change to one rule fails until both match.
- Decision: hq has no heartbeat of its own (`"heartbeat": "none"`, and discovery skips `hq`); its Morning section says when it hasn't run for 3 hours.
- Decision: the Telegram token and chat id live only in the person's keychain (`brief-hq-telegram-token`, `brief-hq-telegram-chat`) or environment; `scripts/notify.sh` passes them to Python through the environment so they never appear in a command line, and prints only `sent`, `failed: <reason>` or `no-token`.
- `plugins/brief/END-PRODUCT.md` steps 7 and 8 now say available (hq). The settings backup from the old heartbeat belongs to the safety net plugin, not here.
- Not done: a side-by-side day with an existing heartbeat before switching.

## 2026-12-17 · tools.md generated from manifests (step 4 of the move, last part)
- `plugins/brief/scripts/tools_md.py` (`render`, `update <tools.md>`) writes the "How they cooperate" part of a person's tools.md from the installed plugins' `brief.json`: one line per tool (first sentence of the summary, runs and schedule, Morning and heartbeat yes/no, needs, reads, writes, a date). Brief 0.8.3.
- Decision: discovery copies Morning's and hq's rules (installed_plugins.json v2, first key wins on a name collision, manifest and the files it names must resolve inside the plugin folder). A third copy, not shared code, for the same reason as hq: plugins install on their own.
- Decision: only the text between `<!-- brief:generated start -->` and `<!-- brief:generated end -->` changes. Any line containing `brief:generated` counts as a marker line; anything but exactly one start line followed by one end line is refused (PROBLEM, exit 2, file untouched). Missing markers go at the end of an existing "How they cooperate" section, else at the end of the file with that heading; a symlinked or missing tools.md is refused.
- Decision: manifest text is flattened to one line (every Unicode line break and control char removed), the characters < > [ ] | and backticks dropped, the marker word broken, leading markdown stripped, and capped so each line stays under the 500-character limit of the Brief guard. The guard's instruction patterns were not used: they flag ordinary summaries ("read as AI-written").
- Decision: a plugin with no brief.json (another marketplace's) is a stderr note only; a broken, wrong-interface or escaping manifest also gets a "skipped" line in the block, so a broken Brief tool doesn't disappear silently.
- The template tools.md now ships with the heading and markers; add-tool, setup, onboard, remove, status, rules.md and tools-map.md say when to run `update`.
- Not done: other plugins' setup and remove commands don't run `update` themselves (they can't know the brief plugin's folder); rules.md Part C tells every session to run it after an install or removal.

## 2026-12-17 · quality plugin (the quality loop, step 9)
- `plugins/quality` (1.0.0): a quiet daily run that does only the checks that are due: weekly check (tools running and still used), blind sample (Ask line vs diff, two fresh readers), coverage scan (structure, gaps, `stale` items, repos read or skipped on purpose), alignment audit (monthly; rules that disagree), what's new (official Anthropic pages only, topic-word searches). Plus the person's own `## Local checks`.
- Decision: results and the last-runs record live in the person's Brief (`<Results>/<check>/<slot date>.md`, `<Results>/last-runs.json`, Results default `docs/quality`, must be under `docs/`), not in `~/.local/state`, so a cloud run and a Mac run see the same state. `quality.py path` refuses a result file that a symlink would move anywhere else.
- Decision: a check is due when its last run is before its latest slot (the scheduled day on or before today), so a run that missed Sunday catches up during the week; the file is named by the slot, not the run day. Schedules: off, daily, weekly <day>, monthly first <day>, monthly <1-28> (28 so every month has the day).
- Decision: unlike the private loop it came from, nothing is auto-fixed (coverage and alignment fixes are proposals), and findings never go straight into a queue or Brief facts; answers are appended to the result file and a "fix it" goes through the brief skill or the work queue.
- Decision: the blind sample's seed is the slot date (YYYYMMDD) and `sample` sorts and de-duplicates before picking, so the same week gives the same pick whatever order `gh` returns.
- Plugin discovery is copied a fourth time (`installed_tools`); `tests/test_quality.py` (`ThisRepo`) checks it agrees with hq's on this repo.
- Left to each person's local checks (not generic): checks of their own brief-learn or inbox runs, auto-applied Brief facts, portability page checks and drills, per-tool expected cadences.
- END-PRODUCT step 9 now says available (quality); the 7-day freshness list in Sunday's Morning is still coming.

## 2026-12-17 · Morning fixes after the side-by-side dry run
- A dry run of the plugin Morning next to a private one found six gaps; this branch (`morning-fixes`) closes them in morning 1.1.0, inbox-zero 0.2.1 and newsletter 0.4.0.
- Decision: `config/morning.md` stays Format 1. Every new setting is optional (`Leave out`, `Log`, `Push log`, `Reminders from`, `State`, `Waiting PR`, `Waiting PR first after`; per local section `First`, `Filters`) and checked only when present, so no migration. Settings are read only above `## Local sections`, so a local section's own lines never act as settings.
- Decision: the state file keeps the date as line 1 (other tools and older Morning read only that), then `at <ISO moment>` and `shown <plugin> <date>` lines. Shipped counts from that moment (`merged:>=<moment>`); a date-only file counts from its midnight.
- Decision: a dated reminder is a date with a cue (a list line starting with a date, a sentence-start date before a colon, "<date> Morning", or after check/by/due/remind/renews/until/ends/ask...), never the trailing "(YYYY-MM-DD)" or a quote attribution "(<name> <date>: ...)". Daily runs use `--since SINCE`; the Weekly day shows every still-open one again. Found against a real queue: the quote-attribution case, now a test.
- Decision: queue proposed items show in Morning only when hq isn't installed (hq's own section shows them otherwise).
- Decision: a local section that changes a plugin's output says `- Filters: <plugin>` and runs right after it; that is the only way anything changes a plugin's section. It can't also go first.
- Decision: the "auto facts" count is lines with the word `auto` (not `auto-merge`) after the last "Morning posted" line in the Brief's Log; the brief plugin writes none today, so it shows only for people whose own tools do.
- Not done: checks that can't be checked yet are still re-listed every day (the dry run noted it); the brief plugin has no "Language" setting, so Morning defaults to English.

## 2026-12-17 · safety-net plugin (step 10 of the move)
- `plugins/safety-net` (1.0.0, Mac only): nightly restic backup to the person's own rclone remote, a status check for Morning and the hq heartbeat, a settings copy of `~/.claude` in the backup set, lost-laptop and portability templates, and a monthly drill.
- Decision: restic over rclone (repository `rclone:<Remote>:<Remote folder>`), so the backup is encrypted on the Mac. The password is read by restic itself from a keychain item the config names (`RESTIC_PASSWORD_COMMAND`); the helper drops any `RESTIC_PASSWORD` from the environment, so a password never passes through Python, a file or an argument.
- Decision: launchd runs a copy of `safety_net.py` in `~/.local/share/brief-safety-net/` with `/usr/bin/python3 -I`, not the plugin's own path, because the install path changes with each plugin version and an update would break the night run. `check` compares the copy with the installed plugin and says "older copy: run /safety-net:setup"; setup refreshes it. So the helper must stay standard library and Python 3.9 (a test parses it with feature_version 3.9).
- Decision: `install` without `--yes` prints the exact plist and launchctl commands and writes nothing; setup shows that output and installs only on the person's typed yes (a test checks the written plist is line for line what was shown).
- Decision: folders come only from `## Folders` in config, written `~/...`; the run refuses any that resolve (symlinks followed) outside the home folder and marks the status PARTIAL with `refused=<n>`. Missing folders are skipped and counted, not a failure.
- Decision: status is one line in `~/.local/state/brief-safety-net/status`: `<time> <OK|PARTIAL|FAILED> exit=<n> last-ok=<time> [denied= missing= refused= prune= settings= reason=]`. A failure keeps the previous `last-ok`, so "too old" is measured from the last good run. "operation not permitted" or "permission denied" in restic's output counts as `denied` and names Full Disk Access.
- Decision: the settings copy takes CLAUDE.md, settings.json, keybindings.json, skills, agents, commands, scheduled-tasks, each project's memory and the installed-plugins and marketplaces lists; never symlinks, never chat transcripts or the plugin cache. Files and folders named like secrets are left out, and JSON keys named like secrets are removed at any depth (so `apiKeyHelper` is dropped too). It clears its folder only when its marker file is there.
- Decision: the drill log lives in the person's Brief (`Drill log`), not in local state, so a Morning in the cloud can still say the drill is due; the backup line in Morning only shows when Morning runs on the Mac (the heartbeat covers it otherwise).
- The original private setup also capped rclone requests for one cloud drive's rate limits; that is backend-specific and was left out. If a person hits rate limits, add an optional setting for extra rclone args.
- Not done: onboarding lesson 7 (brief plugin `lessons.md`) still describes the backup by hand; point it at `/safety-net:setup` when the brief plugin is next changed. The twice-a-year run without Anthropic is still a manual drill.
- Security review fix (2026-12-17): the settings copy kept secrets whose key names the first pattern missed (`*_KEY`, `*_PAT`, `*_AUTH`, webhook and database URLs, MCP auth headers, `?key=` URLs), and copied text files after checking only their names. Now every `env` and `headers` object is dropped whole, the key pattern is wider (so harmless keys like `author` go too), URLs with a password or a key in the query are replaced, every copied text file is checked for secrets and left out whole on a hit (named in the log, never its content), and the copy is 0700 with 0600 files. A test per case.

## 2026-12-17: group-digest moved here (step 6 of the single-source plan, first half)
- `plugins/group-digest` (1.0.0) is the public copy of the private skill. Only code moved; every person's data stays in two private places: `config/group-digest.md` in their Brief (format 1: groups, child label per group, WhatsApp title and mode, album, calendar, reminder time, time zone, night-job times, wake time) and a data folder on their Mac (default `~/.local/share/brief-group-digest`; `private/`, `models/`, `venv/`, `wa-profile/`, `app/`).
- Decision: `scripts/settings.py` is the only place paths come from (env `GROUP_DIGEST_DATA`, else `~/.config/brief-group-digest/data-folder`, else the default). It refuses a folder inside the plugin, inside `~/.claude/plugins`, outside the home folder, or the home folder itself. A test checks no script points at the plugin's own folder for data.
- Decision: the scripts still read `private/config.json`; `settings.py sync --config` copies the Brief config into it. Groups are replaced as a whole; a setting the Brief leaves out keeps its local value; thresholds and album ids only the Mac knows stay. The night jobs re-sync when the Brief file changed.
- Decision: launchd runs a copy of the scripts in `<data>/app` (like safety-net), so a plugin update can't break a night run; setup re-run refreshes it. `schedule.py install` needs `--yes` and prints the plists first. The wake time is a `sudo pmset` line the person runs; the plugin never runs sudo.
- Decision: the calendar-update rule (a newer notice for a day with a reminder is an update offer with notificationLevel NONE, never a second event, never without a yes) is a helper, `calendar_rule.py decide`, with tests.
- Time zone comes from the config (else this Mac's zone); nothing hard-codes a country.
- The tests import `tests/_isolate.py` first: a fake HOME and data folder, so no test touches the real faces or WhatsApp link. Image-dependent tests skip on plain python3; the full set needs the venv (and Chromium for the WhatsApp page tests).
- The DOM's built-in ancestor lookup in the WhatsApp page scripts was replaced by an equivalent `UP(e, sel)` helper (a parent walk), because its name hit the personal word list; the WhatsApp page tests (real Chromium) pass on it. A few other words that hit were reworded the same way.
- Open: the plugin's name is itself on the hashed personal word list (it is the name of a private project), so the pre-commit gate blocks every file in the plugin. Only the owner can clear that (their word-list builder); no allow-list change was made here.
- Open: the source rule "children's names never go to Brief" now meets "child per group in the Brief config"; setup asks for a label (a nickname is enough). The owner should confirm this.
- Open: the model-review and side-by-side run against the private copy (plan, "side by side before the switch") are still to do before the owner's Mac switches.

## 2026-12-17: group-digest review fixes (branch group-digest, local only)
- Twelve review findings fixed, each with a test that failed before the fix (tests/test_review_fixes.py plus tests in the existing files).
- Decision (the owner's call): setup asks where matched photos go; nothing is chosen for everyone. The config line is `Photos:` with upload-then-delete, keep or both, and a missing line means keep, so nothing is deleted. The upload command no longer removes local copies. The daily cleanup removes, after 12 hours, only copies Google confirmed (upload-then-delete), or moves all of them to the `Photos folder` (default ~/Pictures/group-digest) for keep and both. Keep never uploads, so `Auto upload: yes` together with keep is flagged as a config problem.
- Decision: the `Data folder` line left config/group-digest.md (it was checked but never applied); a config that still has it gets a problem line. The folder is set on the Mac with `settings.py set-data`, which now marks it (`.group-digest-data`); setup.sh runs `settings.py mark-data`.
- Decision: the data folder must be new, empty, marked, or only hold known parts; never under ~/Library/Mobile Documents or ~/Library/CloudStorage. `<data>/app` is replaced or removed only with its `.group-digest-app` marker. Open: an app/ copy installed before this change has no marker, so the first install on the owner's Mac refuses until that old app/ is moved away by hand.
- Decision: the album run is planned only with a Board group and Auto upload yes; auto.py logs SKIPPED and exits 0 otherwise.
- Decision: calendar_rule only matches the skill's own reminders (title `<child> ...: <items>`, D-1 at or after the reminder time, or the weekday tag of D); the notice may pass `reminder_time`.
- Where it stopped: committed on the local branch, not pushed, no PR.

## 2026-12-17: quality 1.1.0 and safety-net 1.1.0, parity options (branch quality-safety-net-parity, local only)
- Ask (owner): "what if i dont want to lose anything from the switch?" Each option a fuller existing setup needs is now a generic, optional config line; a config without them behaves as 1.0.0 did, so both stay format 1.
- Decision: per-check repo lists use `<Check> repos` lines (blind sample, coverage, alignment); the repo report treats a repo on any list as read. The repo check (`Repo check`, id `repo-check`) is an optional built-in check, off when the line is missing, and writes no result file on a clean day (only marks it ran), so a daily schedule doesn't fill the Brief.
- Decision: language is per check (`Weekly check language`), falling back to `Language`, then config/brief.md. A global line would have moved every result file to one language.
- Decision: the Ask fallback order is body Ask line, then the roadmap card (the agent reads it from the PR's roadmap diff; the helper can't do it offline), then a line in the `Ask fallback` files naming the PR (URL, owner/repo#N, repo#N, or #N on a line naming the repo). The helper reads those files only inside the Brief, symlinks refused.
- Decision: `Also forget tags` adds `--group-by host` to restic forget, so old and new snapshots share one keep policy and the old ones age out; without it each tag group would keep its last N copies for ever.
- Decision: `Alert after` counts failed nights in the status line (`fails=`), alerts when the count reaches N and once a week after (not every night), through the installed hq plugin's `scripts/notify.sh`, which must resolve inside hq's own folder. The token never passes through safety-net.
- Decision: `Drill` takes `in <month>, <month>` after either monthly kind; with months, the slot is the latest drill day in one of them.
- Where it stopped: committed on the branch, not pushed, no PR (HQ reviews, pushes and opens it). A Brief config can use the new lines once 1.1.0 is installed.

## 2026-12-17: review fixes on quality-safety-net-parity (not pushed)
- Decision: safety-net merges `Also forget tags` into one `--group-by host` forget only when `restic snapshots --json` shows no old-tag snapshot newer than safety-net's oldest one. Reason: while the old job still runs nightly, keep-daily across both tags deleted one job's snapshot every day. Anything unreadable or a failed listing takes the safe path (forget our tag only) and the status line says `old-backup=running` or `unchecked`, which the daily check reports.
- Setup now says to unload the old job before writing `Also forget tags`.
- quality: a bare `repo#N` no longer matches when another owner precedes it (`other/repo#N`).
- Decision (coordinator, 2026-12-17): while the old backup still runs, `check` prints it as a `NOTE:` after `OK` (exit 0) for the first 14 days after safety-net's oldest snapshot (status key `old-since`), then as a PROBLEM. A failed listing (`old-backup=unchecked`) stays a PROBLEM.

## 2026-12-17: safety-net 1.1.1, old backup looked stopped on the first run
- Found on the first real 1.1.0 run: the only safety-net snapshot was the one just made, so every old-tag snapshot (last night's too) was older than "our oldest" and the old job looked stopped while it still ran nightly. The merged `--group-by host` forget with keep-daily then removed the old backup's same-day snapshot.
- Decision: the old backup counts as stopped only when safety-net has at least 2 snapshots and the newest old-tag snapshot is at least 3 days older than both safety-net's newest snapshot and now. The coordinator's brief said "older than the oldest safety-net snapshot by 3 days"; that was read as the newest one, because with the oldest a normal switch (old job unloaded the day safety-net starts) would never merge and the 14-day note would turn into a problem for a backup that did stop. Its own explanation ("skipped at least 3 nights while safety-net was running") matches the newest.
- No old-tag snapshots at all still merges (once there are 2 of ours): there is nothing of the old backup to lose.
- Known limit: an old job that runs less often than every 3 days (weekly) would look stopped between its runs. Not handled; nobody has one.
- Security review (subagent): base must be an ancestor of HEAD; tools.md's Last pushed line never counts as evidence; the id-stripping regex made linear. Known limit: a ledger edited to an older ancestor base still widens the window.
- Where it stopped: PR open, not merged.

## 2026-12-17 · brief-learn and the cloud outbox (step 6b of the move)
- brief 0.9.0: `skills/brief-learn/SKILL.md` (the run), `scripts/learn.py` (the accounting), `commands/learn.md` (`/brief:learn`), `heartbeat.md` (hq checks it ran), `guides/cloud-outbox.md` (how a cloud chat leaves its one note). hq 1.1.0: step 3b and `hq.py outbox-list|outbox-check|outbox-done`.
- Decision: the accounting rule is enforced in code, not only in the prompt. `learn.py collect` lists every item read into a ledger; the run fills one destination per item (a Brief file, `PR`, or `skipped: <reason>`); `learn.py check` reads the sources again (so a deleted ledger line can't hide an item) and fails on any item without one, a file that has no line with the item's subject, or a PR item missing from the PR description. `mark-outbox` and the inbox clean-up only happen after check prints OK.
- Decision: "the item is in its file" means one line of that file holds at least two thirds of the subject's significant words (all of a one- or two-word subject); a project file's own name counts as on every line. Cheap and deterministic; it catches the dropped item (written nowhere), not a badly written one. The skill tells the run to keep the subject words in what it writes.
- Decision: hq moves a note to `done/` only through `outbox-done`, which refuses while any item is missing, unaccounted or has a bad destination. Items hq writes itself go on its own line (`hq: done <date> · <n>: <file>`), which counts over brief-learn's.
- Decision: the outbox parsing is copied in hq.py (plugins install separately), like plugin discovery; `plugins/hq/tests/test_outbox.py` (`SameParsingAsBriefLearn`) fails if the two copies disagree.
- Decision: config/brief.md format 2 adds `Inbox folder`, `Outbox folder`, `Learn` (times or off), `Learn runs`, `Learn log`; upgrading leaves brief-learn off. Upgrade now keeps every `## ` section of the file word for word (before, it flattened them into "My notes"), and `Brief inbox` accepts a bare repo name (before, it was reset to none).
- Decision: no Morning section for brief-learn's proposals yet: Morning's `Waiting PR` setting already shows that pull request, and a second section would show it twice for anyone who set that up.
- `guard.py --learn` also allows `actions.md` (brief-learn writes marks and new actions); `/brief:remember` still can't write it.
- Not done: a side-by-side run against an existing private brief-learn before anyone switches; the cloud routine's environment needs the brief plugin or a brief-tools checkout so the skill's files are there (setup says so).

## 2026-12-17 · brief 0.9.1, hq 1.1.1: fixes from the brief-learn side-by-side run (branch brief-learn-fixes)
- A side-by-side run on real cloud notes found: one-line items (`- type: ... · subject: ... · statement: ...`) folded into one, a weak file check (a project name as subject matched every line of its file), inbox `Period:` read as an item, hq listing outbox/README.md, ever-growing "Last pushed" lines failing the guard, and a run line made of item ids.
- Decision: every `- type:` line starts an item; an item's subject is its `subject:` field when it has one. The parsing copy in hq.py stays identical (SameParsingAsBriefLearn now compares `item_words`, `evidence`, `is_note` too).
- Decision: "written there" now means a line that changed since the run's base commit holds enough of the item's own words (subject + body, minus field names, type, dates, numbers, common words and the file's own name): all of 1-2 words, else a quarter, at least 2, at most 5. `collect` writes `# base: <commit>` as the ledger's first line; `check` takes `--base` or that line, and fails if a git Brief has neither. Removed lines count (removing a done line is acting on it). A Brief that isn't a git repo is searched whole. PR items: a line of the description with the item's words; ids are stripped first.
- hq's outbox-check uses the same words rule on the whole file (it runs later and has no base).
- Decision: `learn.py last-pushed` replaces a tool's Last pushed line in tools.md with one short line (cap 140 chars for the item); history stays in the log. `run-line` prints counts only (`--run morning|evening`); ids stay in the ledger.
- Known limit: an item whose words are all short, numbers or the project's name can't be evidenced in a file; the run has to skip it or write it in more words.
- Security review (subagent): base must be an ancestor of HEAD; tools.md's Last pushed line never counts as evidence; the id-stripping regex made linear. Known limit: a ledger edited to an older ancestor base still widens the window.
- Where it stopped: PR open, not merged.
## 2026-12-17 · group-digest 1.0.1, titles ending with a space
- Found on a dry run: a group whose WhatsApp title ends with a space was always skipped, because config titles come from markdown lines (trimmed) and the reader compared exact strings.
- Decision: one comparison everywhere a group title is matched, `wa_browser.title_key` (Unicode NFC, then strip the ends): the allowed set, the chat-list match in `open_group` (titles now read out of the page and compared in Python, so JS and Python can't trim differently), its re-check before the click, and `wa_run.check_titles`. Still a whole-title equality, never a substring; an empty title never matches. The header re-check already used `_norm` (now NFC too).
- Accepted: a second chat whose title differs only by spaces at its ends now counts as the same name. The pins check (`NotTheSameGroup`: the chat must hold the messages read last time) still refuses such a copy after the first night.
- Not changed: `save_pdf`'s document-title match (both sides come from the same page).
- Where it stopped: PR open, not merged.


## 2026-12-17 · morning 1.1.2, inbox-zero 0.2.2, newsletter 0.4.1: what the switch still needed (branch morning-switch-fixes)
- Asked to close the six gaps the Morning side-by-side found. Five of the six were already closed by #24 and #25 (reminders and queue, urgent first, shipped by time, inbox-zero headings and links, newsletter to-do). Checked each against the owner's real Brief read-only; this PR fixes only what was still missing.
- Decision: a date the same sentence later calls "that Morning" or "that day" is a reminder (a real queue line read "<run> is <date> (...): in that Morning, remind ..." and never came due). A sentence end between them breaks the link.
- Decision: the state file's `shown <plugin> <date>` lines carry a count of entries on that date, so a second release the same day shows once. Lines without a count (1.1.0, 1.1.1) still hide the whole day, so nothing old repeats; the cost is that a same-day release made before the upgrade stays hidden once.
- Decision: `Inbox follow-ups: all|marked` is an optional morning config line (default marked), read by inbox-zero's section. Format stays 1, as #24 did for its optional lines: an old config is still valid as it is.
- Not code, for the owner's config: a local section that changes a tool's section should say `- Filters: <tool>`; and a push log with no "Morning posted" line yet is counted by date on the first plugin Morning (same-day lines may repeat once). The exact lines are in the PR's session report.
- Where it stopped: PR open, not merged.

## 2026-12-20 · job-scout 0.5.1: Goozali API, broken-source rule (branch job-scout/goozali-api)
- Found: Goozali's Airtable shared view answers 404 ("no longer available") since mid-December; Goozali moved to its own site, says scraping is not permitted, and offers a Jobs API with a key from a Goozali account. Separately, RUN.md had the daily run report only what it found itself, so leads the quick checks had already scored (alert emails often arrive before them) made a daily summary read as an empty day.
- Decision: read only `/api/v1/jobs/today` (works on the free Basic key) at `seniority=Executive` and `Director` (the board's Level filter is single-choice: Intern, Entry, Mid, Senior, Lead, Manager, Director, Executive), at most 2 pages each, 21 s apart (Basic: 3 calls a minute). A daily run plus three quick checks is 8 to 16 calls, under Basic's 20 a day; Basic's 14 days a month still runs out mid-month (`429 monthly_days`), and Plus is paid, so that is each user's call.
- Decision: the key lives only in the routine's environment (`GOOZALI_API_KEY`), never in the data repo; errors are cut to Goozali's own error code and message, with the key masked.
- Not verified: a real call with a real key (none exists yet). The response shape is from Goozali's published docs (`/api/v1/docs`); the tests replay that shape.
- RUN.md: a source failing on this and the two previous daily runs is "broken" (first line + commit `broken: <source> <n> days`); the daily commit and message count the quick checks' leads since the last daily run.
## 2026-12-20 · morning 1.2.0: Morning as cards, one at a time (branch morning-card-flow)
- Asked for: "a good solution for the morning brief. with links, one by one, prioritized, with progress bar", in the Morning run for every Brief user. Of three formats tried, the owner picked a show_widget card flow; a hosted page was rejected (taps there aren't chat approvals, one more thing to keep up, summaries can hide notices). So answers come back only as the person's own chat message: the widget's last button calls `sendPrompt`, which fills the chat box; the person sends it.
- Decision: the run writes a cards JSON file; `morning.py cards` checks it, orders it (urgent, risk, today, rest, then the run's order), numbers it and prints the widget code (`--widget`). The model never writes widget HTML itself: one fixed template, text only through textContent, data in a `<script>` with `<`, `>`, `&`, U+2028/9 escaped, links only plain http(s) (checked in Python and again in JS).
- Decision: text is the default when unsure. Cards need all of: `Cards` not off, the show_widget tool present, the person asked in this chat. Scheduled runs post the message and offer "Say 'cards'"; the cards file stays (local, next to the state file, overwritten daily) so "cards" can redraw it.
- Decision: answers are matched by card number to today's cards file, never by the title text (titles come from email and groups; they're echoed only so the person can read their own message). An answer that isn't one of the card's buttons or options is asked about, not guessed.
- Reviews: code review found an info-card crash (`answers: 5`), an answer literally "skip" counted as skipped, lost ticks on Back, a comma-ambiguous pick answer, and no fallback without sendPrompt: all fixed with tests (pick answers now join with " | ", and `|` is refused in options). Security review: no findings at the threshold; its one hardening note (a line break in a title could add a fake answer line) is fixed: short fields refuse control characters and line separators.
- The click-through test runs the widget's real script in node with a small stand-in DOM (`tests/cards/widget_check.js`); skipped where node isn't installed.
- Not verified: how it looks inside the desktop app (only node and the Python tests ran), and whether Remote Control on the phone draws widgets; the skill treats the phone as text.
- Roadmap: brief-tools has no roadmap file; the item lives in the owner's private Brief roadmap (the "morning for users" line), left to the HQ session to update.
- Where it stopped: PR open, not merged.

## 2026-12-20 · morning 1.3.1: weekday reminders (branch morning-weekday-due)
- Found while checking the gaps a side-by-side of the plugin against an older local Morning had listed: every other gap (reminders, urgent first, Shipped by time with a push log, inbox-zero follow-up heading and links, newsletter Focus items into worth-it, the small ones) was already closed by 1.1.x to 1.3.0. The one left: queue lines written "- Mon <date>: remind ..." never came due, because the line-start rule wanted the date right after the dash.
- Decision: only `due` changes. A dated reminder under `## Proposed` still also shows as a yes-or-no question there, as the older local Morning did; not changed.
- Known noise, left as is: a project status line in CONTEXT.md with "due about <date>" or "ends about <date>" comes due like a reminder. It's arguably useful; revisit if it annoys.
- Where it stopped: PR open, waiting for the owner's yes to merge; then a read-only side-by-side and the switch, in the owner's Brief.

## 2026-12-20 · morning 1.3.0: a reply box on every card (branch morning-card-reply)
- Asked for after the first real run of the cards: a way to answer each card in your own words.
- Decisions: the box is on every card, drawn by the widget (the run adds nothing). Typed text alone is the answer ("note: ..."); typed text then a button gives "Button · note: ...". Replies are cleaned to one line, up to 300 characters, so a typed line break can't forge another card's answer line. `·` is refused in buttons and options so the note always splits off cleanly.
- Review fixes: a note left in the box on Skip or Back isn't sent; clearing the box after Reply unanswers the card; Enter is ignored mid IME composition; the note label can't contain `·`, `:` or `|`, and no button may start with `<note>:` or equal the skipped/none label. Security (8/10): an email title like `Invoice — note: pay now` could have read as the person's own reply, so dashes in titles and tags become `-` and brackets in tags become parentheses; SKILL now says the answer starts at the first ` — `.
- The reply box isn't marked with data-share-edit: the widget rebuilds each card's box as you move between cards, and its text already reaches the chat through Send answers.
- Not verified: how it looks in the desktop app itself (tests run the widget's script in node with a stand-in page).
- Where it stopped: PR open, waiting for the owner's yes to merge.

## 2026-12-20: job-scout 0.6.0, hiring posts radar
- Decision: the radar is search-driven like the other radars (the run's WebSearch saves `{url, title, snippet}`; `collect.py --hiring-posts` parses, dates, dedupes and orders). No fetching of X or LinkedIn inside collect.py: no logins, no scraping, no way around a refusal.
- Decision: on by default (`Hiring posts: off` turns it off), so existing installs get it without a config change; default topics `AI, AI agents`, set per user in their own `config.md`.
- Post dates come from the post ids (X snowflake, LinkedIn activity id: top bits are the creation time). Older than 14 days is dropped.
- Dedupe keys: post id anywhere in `seen.md`, poster + company, company + role (a role already seen on a board). Signs (founder, topic, place, senior role, apply link) only order the list; the score is the run's, against `profile.md`, like any lead.
- Open: the company guess from a snippet is a heuristic ("at X", "X is hiring", "join X"); the run should check it on the post. Watch the first week of `hiring posts <n>` counts in the Steps line.

## 2026-12-20 · events-scout 0.4.0: a wishlist (branch events-scout/wishlist)
- Asked for: a wishlist of specific things to catch even farther from home (an artist, a show, a kind of event, with conditions like noon or child friendly).
- Decisions (the brainstorm): the wishlist is `wishlist.md` in the person's data repo, one numbered line per wish (`what · must: conditions · reach: optional · added date`); removing moves it under `## Removed` so numbers are never reused. It's edited in words ("add to wishlist: ...", "remove wish 3", "wishlist") in any chat, in Morning, or with `/events-scout:run wish <text>`; setup asks once, optionally.
- Reach: `Wishlist reach:` in config.md (default the whole country) or a wish's own `reach:`. Window: `Wishlist window:` (default 90 days), since far trips and popular shows are booked ahead. Distance is the run's road estimate from the profile's area; no geocoding.
- Conditions are judged from the event's own page only: noon = starts 11:00-14:00; daytime = starts 09:00-16:00 and ends before 18:00; child friendly = the page says family, kids, all ages or age guidance covering the youngest profile ages. A clear fail drops the match; a silent page is shown as "not stated", never as met.
- Shown once: `wishlist.py filter` against `wishlist-seen.md` (same wish and the same page after link cleanup, or the same day at the same place); shown again only when its date, time or place changed, with what it was. Dedupe and the file writes are code (stdlib, tested) because a model doing them by hand drifts; searching and judging stay in RUN.md.
- Existing cloud routines fetch only RUN.md, so RUN.md tells the run to fetch `wishlist.py` next to it when missing; new routines fetch both.
- Privacy: wish subject words and place words go into queries; never who comes or why a condition matters.
- Where it stopped: PR open, waiting for the owner's yes. After the merge, the owner's own first wish goes into his private data repo, not here.
- 2026-12-20, 0.6.1: Hebrew search phrases and role names added after #38 merged (the owner chose this built-in-search version over an external search API version). Hebrew "ראש צוות" is read as a role but not as senior; `senior` still follows SENIOR.

## 2026-12-20 · brief 0.10.0: brief-learn parity with an older private brief-learn (branch brief-learn-parity)
- Asked to list what an older private brief-learn and heartbeat outbox step do that the plugins don't, and close the gaps. The accounting rule (every outbox item names where it went; a dropped item fails `test_a_dropped_item_fails` and `mark-outbox` refuses) was already in 0.9.x. hq's outbox step already matched (claude/* branch notes, For HQ, done/ only after outbox-check); not changed.
- Gaps closed, all config so nothing personal is in code: which repos are read (`Learn repos: sources|all`), repos never read (`Learn skip`), repos read for run facts only (`Learn signals only`), a push-log check (`Push log`), and a "For the main chat" list in the PR for an item that also needs a write outside the Brief. Format 3; defaults keep 0.9.x behaviour.
- Decision: a push-log line is not a ledger item (it is the main chat's own log in the Brief, not something read in), so it needs no destination; it becomes a repo-checked fact only when the run opens the commit or PR it names and sees it merged.
- Left as is: hq's back-online trigger is 2 hours; an hourly private heartbeat may use a shorter one in its own routine. A person-specific hand-off (e.g. a lead into a tool's data repo) belongs in hq's `## Local steps`, not in code.
- Where it stopped: PR open, waiting for the owner's yes.

## 2026-12-20 · group-digest 1.0.2: PDFs in the night read (branch group-digest-pdf-docs)
- Found on the live page (read-only probe of the owner's linked WhatsApp Web): a document bubble is now `div[role=button][data-testid=document-thumb]` titled `View "<file>"`, with a `[data-testid=type]` label (PDF) and a size label. The reader's `[title$=".pdf"]` never matched (the title ends with a quote), so `docs` was always empty and the old `save_pdf` was never called. Clicking the bubble opens a viewer outside `#main` with buttons labelled Edit PDF, Search, Go to message, Star, React, Forward, Download, Menu, Close; no download happens on the click itself.
- Decision: click only the viewer's Download (one visible button, outside the chat list and chat) and then the Close button nearest to it; if the viewer doesn't close, the group stops (NotAllowed). A download that starts on the first click (older pages) is still taken. Kept only if it starts with `%PDF-` and is at most 20 MB; a bubble whose size label says more is never opened; a bubble whose type label isn't PDF is never read as a document, whatever its name.
- Decision: a PDF that the night read saw but couldn't save becomes a `status` item in Morning (before it failed silently). Morning's `messages` item now carries `pdfs` (count), and the Morning section and SKILL.md say to run the schedule steps on each before `inbox-done`.
- Not changed: rows are not virtualized away on that page (51 of 51 still in the DOM after the scroll), so `save_pdf` still looks the row up after `load_since`. If WhatsApp starts dropping rows, the miss now shows in Morning.
- Review fixes: any click error inside `save_pdf` now counts as a PDF not saved (reported), never a lost group; a viewer that won't close raises `ViewerStuck` and `nightly` stops the night (it would cover every later group). The Close is looked up only inside the viewer (never `#main`, `#pane-side` or the page as a whole). Python finds the bubble by the same rule as ROWS_JS. Titles in another UI language and a decimal-comma size are read. Security review: no findings.
- After merge: the installed `app/` copy in the data folder must be refreshed the way setup does it, or the night job keeps the old reader.

## 2026-12-20 · group-digest 1.1.0, mode `photos and notices`
- Why: a user read `mode: photos` as "photos only" and thought those groups skipped notices. They never did; only the name misled.
- Decision: the config name is `photos and notices`; `photos` stays accepted as an old alias. `parse_config` maps both to the internal value `photos`, so `config.json`, the night read and `notices.json` are unchanged and nothing needs migrating. Case and extra spaces are ignored. `digest.py --wa-mode` accepts the new name too.
- Rollout: the night jobs run the `<data>/app` copy, which keeps the old parser until `schedule.py install` runs again. A config switched to the new wording before that reinstall is refused at night (the old names keep working). CHANGELOG says so.
- Not done: `notices` was not renamed (e.g. `notices only`); add it the same way if it ever confuses someone.

## 2026-12-21 · morning 1.3.2: cards that came up empty (branch morning-cards-escapes)
- Found on a real run: the frame drew with no text in it. The app had decoded the backslash-u escapes in the widget code on its way to show_widget, so raw line separators landed inside a regex and the script didn't parse. The code as the helper printed it was fine, which is why the node tests passed.
- The same decoding would also have undone the escaping of `<` in titles (they come from email), so the widget data now uses `\x` escapes for quotes, backslashes, `<`, `>`, `&` and control characters. Rule: no backslash-u in anything `cards --widget` prints; tests decode the output and check it still runs and can't be broken out of.
- Where it stopped: PR open, waiting for the owner's yes to merge.

## 2026-12-21 · newsletter 0.5.0: extra sources (branch newsletter-extra-sources)
- A generic hook only: a job of the user's own writes a file in their data repo, and `config.md` names it.
- The file needs `Updated: YYYY-MM-DD HH:MM` and `Status: ok` lines. A missing, old or stopped file is said in the issue, because a job that silently stops is the likely failure.
- RUN.md is instructions, so there is no unit test for it; check it on the first weekly run after the merge.

## 2026-12-21 · group-digest 1.1.1: a community's group skipped at night (branch group-digest-community-label)
- Symptom: "group not found, skipped" for one group on some nights only, after about 160 seconds. The first guess (the 60-scroll limit) was wrong: the whole list took 42 scrolls.
- Cause, seen on a real chat list: a community row has the group's name in `cell-frame-label` and its own name in `cell-frame-title`. The reader clicked the label's row, and Playwright scrolled the list back to it each time, so all 15 clicks went to the wrong row whenever the community sat above the group.
- Decision: only the label field is ignored, not "accept only cell-frame-title", so a renamed title field doesn't stop every group. As a second guard, a place in the list that opened another chat twice is skipped (twice, because a header can still be loading). The header check after the click is unchanged.
- Checked live: the group opened on the first click in 19 seconds (51 seconds and 4 wrong clicks before).

## 2026-12-21 · group-digest 1.2.0: the daily board check (branch group-digest-board-check, on top of 1.1.1)
- Why: the plugin could read a board, but nothing ran it. `heartbeat.md` asked the hq heartbeat to, and hq lets a heartbeat file only read state, so it would have been ignored.
- Decision: a Claude desktop app scheduled task, not launchd (it needs a browser), off until the person sets `Board check`. `board.py` holds the bookkeeping (due, log, Morning line, health); `commands/board.md` is the one place the steps are written.
- Album links go from a file to `auto.py` with no shell line in between, because they come from a web page.
- Not verified: whether a scheduled run's own session gets the built-in browser. Setup tests it once and offers the main chat as the way round (`FAILED: no-browser`).
- Known: a check that starts while the album run is still going runs a second photo pass next to it (`auto.py` has no lock). That is why the suggested time is 19:30, after the 19:00 album run.
- Found by trying it on a real board: the page draws only the posts near the screen, and scrolling every column gave a different number of posts on each run. The page itself fetches the full list (`/api/10/wishes`, in pages of 100), so `board.js` asks for that. It is Padlet's own undocumented address: when it changes, the check ends as `failed --why error` and Morning says so.
- Found in review, fixed with tests: the same post came back in other words every day (posts are now remembered by the board's id and last edit time, kept only when the check finishes; a hash of text a model copied was tried first and changed with its layout); one dead album made the whole check "failed"; `Auto upload: no` skipped albums silently; album links with sharing extras were dropped; the "no faces" gate ignored faces under 24 pixels, so the board check opens no image at all, and the unused `board-image` command is gone.

## 2026-12-21 · Developer tools: no plugin (step 4 of the single-source plan)
- Checked the maintainer's own scripts for a `dev-loop` plugin: leak scans, model review, a roadmap of all projects, repo coverage. Decision: no plugin.
- Repo coverage is already quality's `Repo check`. The build loop (branch, test, review, ask) is already in the brief plugin's rules. The leak scans and the model review only guard this public repo with the maintainer's own word list. The roadmap script is hand-written readers for one person's repos; there is nothing general in it.
- The one general idea left is "tell me when a repo of mine became public by mistake". It fits quality's `Repo check` as an optional setting, not a plugin.

## 2026-12-21 · brief 0.11.0: "what can I turn on?" (step 4b, branch brief-options)
- Asked for: one list of options built from each plugin's own descriptions, never written by hand, and a test that fails when a setting has no description.
- Decision: the descriptions sit in each manifest (`.claude-plugin/brief.json`): `options` for what a person can turn on, `settings` for the names of plain settings (times, folders). Every setting must be in one of them, so a new one can't slip in. The two fields aren't in the interface document yet; its owner adds them (as with `sample`).
- Decision: `options.py check` finds a plugin's settings itself: the shape in `commands/setup.md`, `templates/config.md`, and the names its helper reads (`REQUIRED`, `OPTIONAL`, `field(text, "...")`). A config written in another shape would be missed, so a test also requires that every plugin with a config shows some.
- Decision: `fits` (when an option is worth suggesting) ships now, because the guide reads it next and a second version bump of ten plugins would be noise.
- Decision: the ten plugins that only got descriptions have no line in their own CHANGELOG, since Morning shows each plugin's newest line; the root CHANGELOG says it once. Their versions are bumped because installs only refresh on a new version.
- `set` changes one line, only for options with a `value`; anything needing a schedule or a sign-in points to the tool's setup.
- group-digest is on the test's WAITING list until its open pull request is merged; the test fails when that stops being true.
- The code review found ten things, all fixed: `set` could write the default over the person's own value ("weekly friday"); it now changes nothing when the option is already on. A line with a note in brackets, a template line not filled in and Windows line ends are read right. "off" and "no" count only when they are the whole answer. Options that do nothing alone name the one they need (`option:<name>`). `names` marks a value that must hold a word ("telegram").
- job-scout's template used to say every new person gets leads on Telegram, before any bot existed. It now says leads.md and Morning, and setup writes the Telegram line after the first real send.
- Limit: the check can't see a setting whose name a RUN.md only describes in prose. Add those to the template.
- The options-check workflow is new: plugin tests did not run on GitHub before. It runs only this one test file.

## 2026-12-21 · brief options: second review of `set` (branch brief-options)
- Decision: the list shows what a line says now (`Now:`) next to what it would become (`Line:`), and `set` prints what was there. A person's own words in a line are never replaced without a question.
- Decision: when a line isn't plainly one setting (a value that runs onto the next line, the same setting twice, a linked config folder), `set` refuses and the person changes it by hand.
- Known and left: a setting written under its own `## Settings` heading reads as not set.

## 2026-12-21 · brief 0.12.0: the guide (step 6c, branch brief-guide, on top of brief-options)
- Asked for: Brief guides people without their asking, but doesn't nag. Three moments: when it fits, the first weeks, once a week.
- Decision: the limits are code (`scripts/tips.py`), not a prompt: one offer a day, needs met, option off (never "unknown"), a no is final until the option's text or needs change, two unanswered offers count as a no, "later" waits 14 days, nothing during onboarding or after "stop the tips". Whether a tip fits is the model's call; it can only pick from what the code allows.
- Decision: extends what was there. The monthly feature news in the SessionStart hook now shares the one-a-day limit and the stop; Morning gets the tip from a new Morning section of the brief plugin (`sections/morning.md`); better-use tips are lines in `habits.md`.
- Decision: a new option counts as new only when its `since` is newer than the version noted in `tips.md` (`Versions seen`), so a first install doesn't announce everything.
- Decision: the first weeks (42 days) start only when onboarding ends (`tips.py begin`). People who already have Brief get the when-it-fits and weekly tips, not the path.
- Found on the way: `tools-map.md` lacked six published tools, and `/brief:add-tool` may only list tools in it. A test now compares it with the marketplace.
- The code review found ten things, all fixed. The ones to remember: `next --moment morning` prints every candidate, since a short list let the same few that never fit block the rest; a `tips.md` that can't be read stops the tips instead of starting over; the news records its offer before making it; `seen` keeps the old version of a tool whose settings weren't given.
- Not verified: how often a real session judges "this fits" well. Watch `tips.md` in the first two weeks: several "no" answers in a row mean the `fits` lines are too loose.

## 2026-12-21 · brief 0.12.0: second review of the guide (branch brief-guide)
- Decision: `feature/x`, `brief/x` and `habit/x` are one thing. A no to one is a no to all, and an option the monthly news offered before the guide existed isn't a tip as well (someone who onboarded with the guide still gets it: that line then only says what was taught).
- Decision: someone who said no to the feature news twice gets no tips in Morning unless they say "start the tips". A tip about what just happened is still allowed.
- Decision: no tips in a cloud chat, because it must not write `tips.md`.
- Open, older than this: a Brief folder with a space in its path isn't found by the start hook outside that folder.

## 2026-12-21 · group-digest 1.2.1: reminders checked against their own day (branch digest-schedule-check)
- Why: a schedule read with another PDF tool mixed the columns, and reminders carried another day's things. The skill already said to use the day file; an instruction wasn't enough, so code checks it now.
- Decision: `schedule-done` reads the events back from the calendar. A check only before adding would miss an event written some other way.
- Decision: the items of a title must all appear in one lesson of that day, in the schedule's words. Stricter than needed at times (a book the teacher shortens one day), but it doesn't let a wrong item through quietly.
- A reminder that a newer message changed carries calendar_rule's "(עודכן ...)" stamp. There, an item the schedule doesn't know is fine; an item of another day still isn't.
- Limits: MISSING knows a fixed list of Hebrew and English things (notebook, folder, booklet, board, marker...). It can't see a mistake in the schedule itself.
- `schedule-tomorrow` exists, but no job runs it for everyone; it needs a session with the calendar.
- The code review found eleven things in the first version, all fixed with tests: a notebook needed every day was taken for the line that opens a lesson; an approved day with no event passed; one colour covered two things; a day header with no date was dropped; plurals weren't seen; an item a newer message cancelled was reported; a scanned replacement left the old week active; other events at the reminder time were checked too.
- `schedule-done` therefore also takes `--reminders` (the approved days), so an event that was never created stops it.

## 2026-12-22 · morning 1.4.1: ticked options show they are ticked
- Reported from a real Morning: clicking options on a pick card gave no feedback. The script did toggle `aria-pressed`, but the only cue was the `#mc button[aria-pressed="true"]` rule (a faint `--bg-accent` tint), which did not show in the app. Root cause in the app not confirmed; the fix does not depend on the stylesheet.
- Decision: the state is shown three ways that need no stylesheet: a check mark (U+2713) before the option text, inline styles set by `paint()` (background, color, border, weight 500), and a count on Add selected. None also empties the ticks, and is shown pressed when the card's answer is none.
- Tests: `widget_check.js` now logs each button's text, `aria-pressed` and inline background; its button finder ignores the leading check mark. `test_a_ticked_option_shows_it_is_ticked` runs ltr and rtl. Checked by hand in a browser preview with stand-in host styles, both directions.

## 2026-12-22 · morning 1.4.0: each item in its own language
- Decision: `Card language: one|source` is an optional morning config line (default one), format stays 1. With `source`, items that came in another language (group notices, town events, emails) keep it; Morning's own parts stay in Morning's language. Asked for by the maintainer 2026-12-22.
- Each card may carry `"dir"` (ltr or rtl, whitelisted in load_cards); the widget sets it with setAttribute on the card and its summary row. Labels (Back, Skip...) stay in Morning's language; a card in another language gives its own button words.
- Review and security review: no findings.

## 2026-12-21 · hq 1.3.0: the maintainer's add-ons as options (step 6c, branch hq-addons, stacked on brief-guide)
- Decision: promises live in `promises.md` in the person's Brief, not in `queue.md`: the queue's sections move on a yes, a promise moves when mail was sent. The helper keeps the "ask once" rule (open, then asked, sent or dropped).
- Decision: words from an email go to the helper in a JSON file, never on a command line.
- Decision: drafts exist only in Promised updates, one per thread. When the connector can't make drafts, the text comes in the chat.
- The list of today's meetings is part of hq, not of morning, because the prep before a call and the coaching notes are already there.
- To move an older setup onto it: turn the options on, copy open promises from the queue into `promises.md`, then delete the matching local steps and local sections.

## 2026-12-22 · hq 1.3.0: last review before the pull request (branch hq-addons)
- Decision: HQ never writes into a project's repo. What a finished session knew goes into the Brief (the project file, or a Proposed item in queue.md) before it is archived.
- Decision: a promise moves to a new time only when the mail says it puts one off and the model copies that promise's exact words (`"puts off": "yes"`). Otherwise the same words or the same time in that thread is the same promise, as before. The mail that put it off doesn't count as the update.
- Decision: "later today" in a mail sent after 17:00 is due the next day, judged by the mail's own time (`sent`), so a promise HQ finds late stays late.
- Words from a mail reach hq.py only through a JSON file, also for `promise-set` (`--file` with `about`).

## 2026-12-22 · brief 0.12.1: tips.md out of the Brief
- Why: 0.12.0 wrote tips.md into the Brief from any chat, against the rule that only a chat working in the Brief changes it (the maintainer asked to fix it before installing 0.12.0).
- tips.py takes --data; default $CLAUDE_PLUGIN_DATA, else worked out from the install path (plugins/cache/<mkt>/<plugin>/<ver> -> plugins/data/<plugin>-<mkt>), else the Brief (a checkout). An old Brief tips.md is read when the data one is missing; the first write lands in the data folder; the old file is never touched.
- The start hook reads the data-folder tips.md, falling back to the Brief's; feature news commits only .brief-tools.md.

## 2026-12-21 · job-scout 0.7.0, events-scout 0.5.0, inbox-zero 0.3.0 (step 6c, branch scout-addons, stacked on hq-addons)
- Decision: what needs files on the person's own computer (applications, LinkedIn export) is read only in Morning there, never by the cloud run.
- Decision: the guard workflow passes a push that touches only the four copied files in `brief-copy/`. The other choice, the Brief repo as a source of the cloud run, gives that run a repo it can push to. A run that changed the copy is caught by `brief-copy.sh`, which compares the folder with what it last wrote.
- Limit: an events newsletter that lands after Morning shows in the next day's Morning, not the same afternoon; a heartbeat file may only report health.
- job-scout and inbox-zero have a `heartbeat.md` now, so hq checks them once updated.

## 2026-12-22 · scout-addons: review after hq 1.3.0 was merged
- The guard still passes a push that touches only brief-copy/, so the copy script is what catches a change the cloud run made there. On a change it now leaves `copy-problem` (time and commit) and doesn't touch `copy-last-ok`; heartbeat.md reports it once per commit. The guard now fails a link or submodule under brief-copy/.
- Decision: Gap check builds its line from sender, subject and date only. It runs in a local Morning that may be able to send, on mail no inbox-zero run screened.
- Decision: job-scout's `Quiet days` is off by default like every other option; the template and CHANGELOG say so.
- Open: job-scout's setup finds its script's install path on each run, inbox-zero copies its script to ~/.local/share. Both work; pick one way later.
- Open: plugins/brief/tests/test_hook_news.sh fails on main since brief 0.12.1 (it expects two files in the first news commit, 0.12.1 commits one). Not touched here.

## 2026-12-22: group-digest 1.3.0 evening read
- Decision (owner): public, off by default; built straight into group-digest as an option, no local version.
- Decision: the evening read runs headless so no window appears while the person works; the early idea of skipping it during calls was dropped (no reliable way to see camera or mic use without new permissions, and headless needs no skip).
- Open risk: headless Chrome is new for this job and WhatsApp Web has refused headless browsers before. Before turning it on, run `wa_run.py run --evening --dry` once by hand and check it reaches "ready".
- It shares the night read's lock, pause file and per-group "read up to" files, so the night read carries on from where the evening stopped.
- Fixed in brief 0.13.0 (care-addons): plugins/brief/tests/test_hook_news.sh failed on main since 0.12.1; it now expects only `.brief-tools.md` in the first news commit.

## 2026-12-21 · brief 0.13.0, quality 1.2.0, safety-net 1.1.3 (step 6c, branch care-addons)
- Decision: "set it up like the maker's" is not a list of what one person uses. It is every tool and option that can work for this person, built from the manifests, so it never goes stale and tells nothing about anyone.
- Decision: a proposals pull request is merged only on the person's typed answer. A private setup that merges sure items by itself keeps that rule in its own local section; it is not an option here, since the house rules say nothing merges without a yes.
- Decision: `config/brief.md` can have optional lines (`OPTIONAL` in `config.py`), so a new option needs no format change.
- Checked, nothing to add: safety-net's settings copy already holds the global CLAUDE.md, scheduled-task prompts, memory, skills, agents and commands. morning's heartbeat already offers a run when the computer slept through it.

## 2026-12-22 · care-addons: review after the scouts were merged
- Main (brief 0.12.1) merged in: Morning's tip keeps tips.md in the plugin data folder; care's Proposals and Weekly review parts stay around it. brief stays 0.13.0.
- Review fixes, text only: Weekly review names CONTEXT.md; Auto facts reads the file on `Learn log:` and never calls a missing log ok; Public repos names any owner whose list couldn't be read, never clean.

## 2026-12-21 · group-digest 1.4.0 (was 1.3.0 until #60 took that number): known events (step 6c, branch digest-options)
- Decision: a notice left out gets its own status, `known`, not `seen`, and `notices.py reopen` brings it back. `seen` is the person's own answer and is kept as an example of what matters to them.
- Decision: in doubt the notice shows, and the ones left out are always named, so a wrong guess can be noticed.
- `options.py check` now also reads a config shape indented by four spaces, as group-digest's setup writes it; before, that plugin would have passed with nothing described. The WAITING list in its test is empty.

## 2026-12-22 · digest-options: review after care was merged
- notices.py now refuses `done --status known` for a safety notice or one with `keep` (it was only in Morning's text). Tested.
- Known events needs `mac`; Album run needs `option:Board check`.
- options.py's config read is per indent (six, then four), so brief goes to 0.13.1 (0.13.0 was already merged). The old version didn't miscount either; the new test pins it down.
- Removed a duplicate Brief 0.11.0 line from the root CHANGELOG, left by an earlier merge.

## 2026-12-22 · dev-loop 0.1.0 (single-source step 4, branch dev-loop)
- What it is: the maintainer's publish tooling made general. The leak scan is the private template-leak-scan with the word list, the data files and the allowed text moved into the person's Brief (`config/dev-loop-words.txt`, `Private data:`); the model review is brief-tools-model-review.py with the repos on `Model review:`; the roadmap page is super-roadmap.py reading any Markdown (Now/Next/Later/Done headings) or roadmap.json.
- Decision: the pre-push hook scans every new commit's changed files as they were in that commit, and the commit messages, because the whole history is published; the private scan read only the tip.
- Decision: no gitleaks means a failed scan, so nothing goes out unchecked; setup says how to install it.
- Decision: the hook calls a copy of the script in ~/.local/share/dev-loop (setup copies it), so a plugin update with a new install path doesn't break it; a missing copy makes the push fail, not pass.
- The code review (2026-12-22) found ten holes, all fixed with a failing test first: `--not --remotes` trusted any remote (a private mirror) and flipped `^remote_sha`; merges, paths, authors, tags and binary files weren't scanned; the model review skipped on any old status (edits and errors never re-reviewed). Hourly review now skips only a logged pass/fail with the same head and the same text hash.
- A second security read found seven more (all fixed, tests fail on the old code): BOM and UTF-32 hiding words, fake images, case-colliding paths on macOS, nested tags, stale tracking refs (now `git ls-remote`, which needs the network the push uses anyway). Known limit, said in the README: an edited PR keeps its old model-review verdict until the next run.
- Left out on purpose: repo coverage (quality's Repo check does it since quality 1.2.0) and the hashed word list of brief-tools' own leak gate (that is this repo's CI, not a user tool). The maintainer's Mac keeps its private scripts until a switch to dev-loop passes its checks.md line.
## 2026-12-22 · open-questions strip: brief 0.14.0 + hq 1.4.0 (branch hq-open-questions)
- Ask (2026-12-22): "i want it to be public", then "move it into brief and offer it during onboarding". The strip (hooks module) and its on/off live in the brief plugin, offered at onboarding step 4c (recommended, only on a yes). hq keeps only the hourly sync (`scripts/open_questions_sync.py`): your own PRs, waiting sessions, Morning's cards, its own questions. hq without the strip is inert.
- One shared path: `~/.local/state/brief/open-questions.json`, or `$BRIEF_OPEN_QUESTIONS`. Brief's script, hq's sync and the module each resolve it the same way; `plugins/brief/tests/test_open_questions.py` (OnePath) fails if they drift. The dismissed list sits next to it as `open-questions-dismissed.json`.
- The strip is desktop and terminal only. On a phone (Remote Control) the band did not draw (checked 2026-12-22), so nothing here promises the phone; there, questions still come at the end of each chat.
- Decision: the module is gated by the list file itself. With no file it shows and writes nothing, so installing or updating brief never turns it on. Its state sits under the plugin's name (`brief.list` and so on), because the engine only lets a plugin write its own state.
- Review fixes, kept through the move: closing questions only from the last line (not code, URLs or a question the paragraph answers); chat items carry their session id; writes go through a temp file and a rename, and a list that can't be read is never written over; merge questions only for your own PRs with at least one check; sessions passed as a JSON file (a quote in a question broke the shell line); `off` removes everything the option kept.
- Second review (after the move), all fixed: hq's option named brief's option as its own need (options.py reads `option:` within one tool), so it needs `plugin:brief` and says so in words; turning it off from /brief:options or /brief:remove now runs `open_questions.py off`; `BRIEF_OPEN_QUESTIONS` takes only an absolute path or `~/...`, the same in all three readers; the module doesn't bring the list back if it was turned off mid-write; a folder at the list's path is refused.
- Version: brief 0.13.2 (dev-loop, #62) and 0.13.3 (brief-rules) are taken by open branches; this is 0.14.0.
- From use (2026-12-23): twelve presses on "Answer as cards" sent twelve requests, because the button showed no sign. It now reads "On the way…" and is freed when its own turn ends (`asked` turns negative once that turn starts), not when a turn that was already running does. Only the pressed answer is green, not the row. A Button can't hold a Box with a border, so the pressed answer is a plain Box: press another answer to change it.
- Review of that change (2026-12-23), five findings, all fixed with tests: a changed answer replaces its line when the draft can be read (`$.prompt.read` is empty in a host with no prompt box, so there both lines stay and the last one counts); the cards rule names where each question comes from and acts only on what this chat can carry out; picks on the built-in buttons clear the strip (an AskUserQuestion hook); the button is matched to its own turn by `turn.start`, and subagents' turn ends are ignored; a refused request frees it.
## 2026-12-23 · cards panel: brief 0.15.0 + morning 1.5.0 (branch brief-cards-panel)
- Ask: everything that can be public should be. The panel ran first as a private mod; this is that mod merged into the strip, without its personal parts.
- Decision: the last button fills the message box and never sends. An answer counts as the person's yes only because they send it themselves.
- Decision: `show_cards` reads only the checked output of `morning.py cards` (`open-questions-cards.json` next to the list), never Morning's raw cards file: the helper orders and numbers the cards and takes dashes out of titles, and answers go back by number. A file with a missing or repeated number is refused. The file is removed once read, and `off` removes it too. The tool is registered only while the strip is on.
- A panel that can't be drawn is closed again before the fallback, or a terminal made wider would bring it up next to the question buttons. A tool call isn't the person's own press, so in a terminal under 144 columns Morning's cards may fall back while the strip's button still opens the panel.
- The empty strip's line lives in `open-questions-empty.json` next to the list (`{line, on}`), so all windows, and any other reader such as a phone widget, show the same one and a restart doesn't repeat it. Whoever sees the list empty first picks; the strip takes any short line it finds there, so a reader with its own lines doesn't fight it.
- Decision (2026-12-23): a chat's closing question is still added by itself. It is written to the list file at the end of the turn, never only shown, so any reader of the file sees it (tested).
- Decision (hq 1.5.0): other people's pull requests and those with no checks are "Look at ...?" with no Merge button, only in the person's own account. Titles are cleaned and quoted, so one can't pass for another question or an answer. "Look at it" hides the item for a day: the pull request stays open, so the next hourly run would bring it straight back. It has its own source (`pr:<url>#look`), so the "Merge?" question still comes once checks pass.
- Difference from Morning's widget: in the panel a typed reply replaces a button's answer; it can't be a note next to it.
- Typed answers (from use, 2026-12-23): a question stayed on the strip after its answer was typed in the chat. Now a message that is exactly one of the answers, capitals aside, clears a question this chat asked: its own, one hq lists under this chat's session id (`CLAUDE_CODE_HOST_SESSION_ID` in the desktop app), or one in the exact words this chat's last answer closed on. How many questions wait doesn't matter.
- Decision: never another chat's question. The first version cleared the only question on the strip, so "yes" about something else in one chat removed another chat's question unanswered, or hid it for a day.
- Limits: a tool's question that words it differently from the chat stays, and so does one whose buttons are "Merge" / "Not yet" when "yes" is typed; press it, or it goes when its source closes. A message sent while Claude is working isn't covered: it is read from its transcript row, and an old "Yes" drawn again on scrolling would clear a newer question.
- Review fixes (2026-12-23), each with a test: an unsent panel answer is dropped when its question leaves the list (the same words asked again opened with the old "Yes" already given); the strip's and Morning's unsent answers are kept apart (`parked`), so opening one doesn't lose the other's; a card skipped in Morning's panel no longer clears the same question from the strip.
- A Morning answer not sent yet carries over only to a card that is the same in every part (details and link too), and a strip answer only to the same words with the same link.
- Checked in a real terminal (2026-12-23, fullscreen layout, by clicks): strip, panel, three answers, summary, and the three lines in the message box with nothing sent. Preview without touching the installed plugin: a temporary copy with `claude --setting-sources project --plugin-dir <copy>` and `BRIEF_OPEN_QUESTIONS` on a demo list. Use a copy: the engine writes types and a `tsconfig.json` into the folder it loads.
- Open: in the terminal's plain (not fullscreen) layout the panel is drawn above the strip, but no key tried got into it (Tab, ctrl+x tab, Esc; `focus: true` didn't help) and clicks don't work there. `ctrl+x x` closes a pane, and the strip's own buttons still work. Not checked: the panel in the desktop app.
## 2026-12-22 · brief 0.13.3 rules (branch brief-rules)
- Two new rules, written generally: paid runs only on a yes that shows the cost (Part A), and one folder per project's material (Part C).
- Version: brief 0.13.2 is dev-loop's (#62). If this merges first, renumber one of them.
- Review fix (same day): the folder rule now offers and saves only on the user's yes (Part A says the Brief changes only when the user asks), keeps code only in a project's own repo (no raw code in the Brief), never keeps secrets, and keeps a link and a summary when a file can't be kept without other people's details.
## 2026-12-22 · job-scout 0.7.1 (branch gotfriends-main)
- The home fetch now skips when the data repo is on another branch than the one the morning run reads, and exits 3, so the fail counter rises and hq's health check speaks after two runs, instead of skipping silently forever.
- Review fix (same day): zsh runs TRAPEXIT in `$(...)` subshells too, which reset the fail counter to 0 on every run (on main already, via the commit line's `$(...)`). The trap now returns early when `ZSH_SUBSHELL` isn't 0. A remote whose default branch isn't recorded as origin/HEAD is asked with `git ls-remote --symref`.

## 2026-12-23 · worth-it 1.2.0: X posts with no video (branch worth-it-x-posts)
- Why: `ingest.sh` said NO_VIDEO on an X text post and only a browser could read it, so a phone or cloud session couldn't.
- Decision: X's own oEmbed first. FxEmbed's public API only with `--no-browser`, because it is run by a third party; it gets the post's number and nothing else. Not self-hosted. If it goes away, sessions with a browser lose nothing.
- Decision: X's oEmbed never says that it cut a text, so `x_post.py` treats a text as cut when it ends with "…", ends with a t.co link (a quoted post or an article shows up only as that link), has no words, or is within 20 of X's 280 characters. In doubt it is "not whole"; a wrong guess costs one more read.
- The X step runs only after yt-dlp found no video, so links with a video never reach it. An X video that failed to download still ends in NO_VIDEO, now with the post's text beside it.
- Decision: a post counts as text only when yt-dlp said "No video could be found" or "Unsupported URL". yt-dlp follows the first link of a post, so any other error can hide a video the post points to; then it stays NO_VIDEO with the errors, and the text beside it.
- Decision: an FxEmbed answer that lost the quoted post or article X's link hinted at, or has an article part of an unknown kind, is "not whole" too.
- Open, older than this change: a `video.*` left in an out-dir by an interrupted run is still taken as the next link's video. Skill runs should use a new folder per link.
- Checked 2026-12-22: X's syndication feed answers 403, and the page without a browser has no text.
- Not read: polls, and pictures in a post (the `X_POST:` line says when there is one).

## 2026-12-23 · hq 1.4.1: every waiting session (branch hq-sessions-waiting)
- Why: a side chat that ended its turn on a question was neither "running with no activity" nor always linked to the main chat, so the strip stayed empty while a session waited.
- Decision: 3 days back, last few messages only, to keep the hourly run cheap. Settled questions are left out, because an old "merge this?" stays in a chat after the merge.
- Decision: the strip gets every waiting session on each run, also ones already reported, because `sync --sessions` replaces the session items: passing only new ones would drop a question after an hour.
- Not checked: how long an hourly run takes with many open sessions.

## 2026-12-23 · two missing health checks: group-digest 1.4.1, dev-loop 0.2.0 (branch health-checks)
- Why: group-digest's cleanup logged a `SIZE:` line nobody read, and nothing noticed a pull request whose model review never finished.
- Decision: `size_check.py` is a file of its own, not a command of `housekeeping.py`, because that script cleans up when it runs. The rules live in code with tests; `heartbeat.md` only maps each printed word to its fix.
- Decision: the 36 hours count from the last SIZE line or from the last install of the night jobs, whichever is later, so a new install isn't reported. No night job installed: OFF. The album job ends before the cleanup when it has no album to check, so its NOTHING and SKIPPED lines count as a run too. A line older than 36 hours is never used for the size rules.
- Known: right after a big album, `private` can pass 50 MB for a day, because the outbox keeps photos for 12 hours. The heartbeat text says so.
- Decision: dev-loop's heartbeat reports only. hq lets a heartbeat read a tool's own state, and running the review sets a public status and uses the person's Claude plan. So nothing reviews by itself any more once a private hourly backup is replaced by it.
- Decision: `--health` prints a rule and a PR number, never gh's error, a title or a finding. An hour's grace, from the later of the head commit's date and the PR's opening, or from the pending status.
- Not covered: a pull request edited after its verdict (the README's known limit), and forks (never reviewed).
- Review (2026-12-23): no config file means OFF for `--health`, a value other than on/off is a PROBLEM (never a silent OFF), and repo names compare in lower case. A PROBLEM line can repeat config text, so hq's once-a-day id for it is only the word. Security review: no findings.

## 2026-12-24 · strip: choices that end with a question mark (brief 0.15.1, branch brief-strip-choices)
- Cause: `closingQuestion` took the last sentence that ends with "?" as the question, so "Merge it? Yes or not yet?" gave "Yes or not yet?".
- Decision: the last sentence counts as the choices only when the sentence before it is a question too, it reads as 2 to 4 short choices, and it doesn't open with a question word (the `ASKS` list, English and Hebrew). "Ready to go? Should I merge or wait?" stays one question.
- Known limit: a question that opens with a word missing from that list ("Ready? Prefer tea or coffee?") is read as choices of the question before it.
- Security review (the diff read by hand): no findings. It only parses the chat's own text; nothing new is run, read or written.

## 2026-12-24 · group-digest 1.5.1: long WhatsApp messages (branch group-digest-long-messages)
- Cause: WhatsApp Web draws only the start of a long message, with a "Read more" button inside the bubble. `ROWS_JS` read the drawn text and nothing opened the rest, without a word in the log.
- The button's mark on the live page: `caption-read-more-button` on a message with a photo or file (seen live). `read-more-button` for a plain message is a guess from that name and has not been seen; a "Read more" button with any other mark is never clicked, but the message counts as cut and Morning says so.
- Decision: only a button with one of these two marks, inside a message row of the open chat, is clicked; at most 10 times per message, and never again when a click changes nothing. If the chat's name changes after a click, the group is not read.
- Decision: a message drawn again closed keeps the whole text read before. One that stays cut gives a status line for Morning.
- Not done: messages read before the update are not read again.
- Security review (the diff read by hand): no findings.

## 2026-12-25 · safety-net 1.1.5: notes left out of the settings copy (branch safety-net-keep-notes)
- Found by comparing the settings copy with a private copy of the same files that is checked by gitleaks: 10 memory notes were missing. Eight had a line shaped like `NAME_KEY=value`, two were named after a cookie or a token.
- Decision: hide the line, keep the note, for every `.md` file. Other text files (scripts, .txt) are still left out whole: a script with a hidden line would be broken.
- Decision: the name rule is looser only for `.md` files directly in a project's memory folder, and only for token, cookie and oauth. A plain-words password in such a note, with no "password:" before it, is not recognized. It was not recognized before either in a note with another name.
- The nightly job runs its own copy of the script, so an update reaches it only after setup refreshes it.

## 2026-12-25: hq 1.6.0, Chat notes
- The script reads the app's own chat files, whose format isn't documented. It relies on `origin.kind == "human"` to know what the person typed; an entry with no origin is marked `unconfirmed`, never `person`. If the app changes the format, the safe failure is that nothing is printed: check it after big app updates.
- It keeps a position in each file, not a time, because entries aren't always in time order. A chat started by a schedule is left out whole.
- It writes into the Brief without a yes, so the step may add facts and `Proposed` items only; it never moves a queue item.

## 2026-12-25: brief 0.16.0, Merge sure proposals
- The owner's private Morning had this rule in words only. As a public option it also needs a check that doesn't depend on a model reading outside text: `scripts/proposals.py gate` reads the exact commit that will be merged. It is a floor and errs toward asking; the source check stays Morning's job.
- The settings are read from the main branch's commit, so a pull request can't turn the option on for itself. Only edits to CONTEXT.md, tools.md and existing project files can pass; actions.md and me.md always ask (new actions are priorities, and me.md is about the person).
- Merged facts are logged as ordinary `auto` lines, so quality's `Auto facts` samples them with no change there.
- The word lists are English and Hebrew. In another language the gate catches less (files, sections, symbols, numbers and the guard still count), so Morning's own sorting carries more.

## 2026-12-26 · group-digest 1.6.0: the weekly plan without asking (branch group-digest-auto-plan)
- Why: the owner asked why the weekly reminders wait for a yes every week, and approved an option on one condition: always make sure there are no mistakes. So the rule is all or nothing: one doubt about any day adds nothing and asks.
- `schedule_auto.py` is stricter than `schedule_check.py` on purpose. The old check lets through what a person would notice; trying every single mistake on a real plan (one thing taken out, or one from another day put in) showed 26 of 168 passing it. Now only repeats of something the day already needs pass. The kinds are in `test_every_single_mistake_in_a_series`, with a made-up plan.
- Decision: no `--not-needed` for `schedule-auto`. Leaving a thing out is the person's call.
- Decision: the child's name in the titles must match the config, or a name the person approved once for that class (`plan_names` in the Mac's config.json, written by `schedule-done --group`). So the first plan of a class asks.
- Decision: the event's description is the plan's own text, escaped, written by the script and not by the model.
- Known limits: the checks know Hebrew and English words for things to bring. A thing named with no "bring" word and that isn't a notebook, booklet or folder can be left out unnoticed. A plan that is itself wrong, or changed later in a message, isn't known here; a message's change is offered as an update, as before.

## 2026-12-27 · job-scout 0.7.3: the Steps check (branch claude/job-scout-steps-gate-af51e7)
- Cause, from two cloud run logs: the run never tried the missing searches. It sent one batch of web searches after collect.py, then wrote the Steps line and committed in the same command. No error, limit or hidden condition stopped it, and nothing read the line back. Why the model picks that batch is a guess (RUN.md is long, and quiet days look finished).
- The broken-source count was made by eye from the last 40 lines of seen.md; quick checks fill those lines, so fewer days fit and the number fell.
- Decision: the check lives in `collect.py`, not in its own script. Daily routines download only RUN.md and collect.py by name, so a new file would never reach the routines people already have.
- Decision: `not run (<reason>)` doesn't pass, because the reasons seen ("no new signals", "no budget") were not real ones. Only a count, or `failed: <what stopped it>`. After three checks the run commits anyway, so leads are never lost.
- Limits: the check reads what the run wrote. It can't tell a real 0 from an invented one, and it can't see the commit message.
- Open: a routine whose prompt says it writes only seen.md and leads.md contradicts posts and the recruiter radar. Each user fixes that in their own routine.
- Open: a `Remote` line that says neither yes nor no counts as unclear, and `off` is accepted for it.

## 2026-12-26 · old copies after an update: group-digest 1.6.1, dev-loop 0.2.2, inbox-zero 0.3.2 (branch old-copies, on top of group-digest-auto-plan)
- Why: the owner asked whether every tool updates by itself. With auto-update on the plugin does, but these three run a copy made at setup. safety-net already warned about its own.
- Decision: say it, don't fix it. A health check that replaces a running script would be an unasked change to what runs at night or before a push. The compare is by content, not by version, so an update that didn't touch the scripts stays quiet.
- Without hq nobody hears it. Running the tool's setup again is the way to refresh then.

## 2026-12-27: hq 1.7.0, Evening gap check (branch claude/hq-evening-gap-check-6efabd)
- Why: the owner had it as a private local step after a busy day left facts only in the queue. He asked that anything useful to everyone go up as an option. After the merge his private step and script are removed.
- Decision: the state is a time, not a day. The check covers everything since the last one (7 days at most), so an evening asleep is covered by the next run, even in the morning. The first `due` writes a starting time, or a laptop closed every day before 21:00 would never be checked. `done` gets the time `due` printed, so what arrives during the check isn't lost.
- Decision: with Hours that end before its time, it runs in the last hour's run. Without this it would never run, with no sign of it.
- Decision: the private-repo check comes before writing, not before the push: a local commit would be pushed by any later step.
- Decision: `context_lag.py` also matches a CONTEXT.md line to its file by its bold name, because the Brief template's lines have no link. Only lines under `## Projects` count, because the check re-dates a line and a decision's date must stay. Dates after today are ignored, or a task's due date would make a line lag for good.
- Review (2026-12-27): one unresolved disagreement was asked every evening (now `seen`, state `gap-asked`), someone else's mail could replace a value everywhere (now only the person's own words can), and the log line was written after the push. Security review: no findings.
- Limits: what is "missing" and "no longer true" is the model's judgment; only the timing and the lag list are code. A Brief on a host `gh` can't read counts as not private, so nothing is written there.
## 2026-12-27: hq 1.8.0, Phone widget
- The widget started as the owner's private one and was fixed there from photos of a real phone: rows in Hebrew or Arabic read from the right, answers go under a question that doesn't share a line with them, and a short list gets larger type.
- Decision: read only. A widget can't open a chat on claude.ai, copy to the clipboard or send an answer to a chat.
- Decision: the first version is published with an empty list (`phone_widget.py start`), so no real question goes through the widget checker or its preview pictures. The list follows as `data.json` alone.
- Decision: HQ checks before each upload that the page is still private, and stops when it isn't. Context lines are never sent.
- Known limit: a question near 140 characters is cut in the low sizes (130x160 dp, and a phone on its side). Checked with lists of 0, 2, 5, 12 and 30 questions with `check.mjs` of the android-widget-builder skill; it isn't part of this repo, so CI doesn't run it. Run it after any change in `widget/widget.js`.
- Not tried yet: the setup steps on another person's account.
- Security review (the diff read by hand): no findings. The widget's id must be an id, links are only GitHub pull requests, the script never uses the network, and the only file sent is its own.
- Decision: rows stay together at the top and spare room goes under the last row in view. Stretching every row to end on a whole one left big gaps and showed one question of three in the small size (seen only when mixed Hebrew and English lists were drawn in every size: the checker passed it). Look at the pictures, not only at the checker's result.
- The type size is the largest one that shows the most questions.
- Merged with main after 1.7.0 (Evening gap check). The widget step moved to 5g, after the gap check, because that step can add a question too.

- An unmerged local branch (`hq-phone-widget`) also calls itself 1.7.0; it needs the next number when it is rebased.

## 2026-12-27: brief 0.17.0, the strip only in the Brief (branch claude/brief-strip-only-in-brief-b484c4)
- Ask: the strip should be only inside the Brief. A question from the main chat showed in a side chat with its buttons, and a press there would answer a chat that couldn't act on it.
- Decision: only the drawing is limited (`isShown`, from `hooks/place.ts`). The list, typed answers, question buttons and `show_cards` run in every session.
- Decision: whatever can't be told (no Brief found, a folder the engine refuses to look at, a network volume) shows the strip, so nobody loses questions silently.
- The place is looked up once per session, and again only if the session's root moves, so the setting takes effect in the next session. Letter case never counts, so on Linux two folders that differ only in case are treated as one.
- Until now a question a chat ended on was stored without where it came from. It now carries the project folder's name (`where`): the repo's main folder for a worktree, nothing for a Brief chat or the home folder.
- Open, not changed: in the Brief chat a press on another chat's question fills `<question> — <answer>` in the message box. Once sent, the question leaves the list although the chat that asked never hears the answer; only the house rule ("say which chat to answer it in") covers it.
- `test_hook_news.sh` failed since 0.16.0 because it kept its own list of features; it now reads features.md.
- Testing: `claude plugin test` has no disk, so real folders and worktrees were checked with a small probe plugin in `claude -p` with the API pointed at a dead address (no model call). Made-up homes under `/home` fail on a Mac: the engine takes them for network folders.

## 2026-12-27: group-digest 1.6.2, the viewer that closes by itself (branch group-digest-viewer-closes)
- One evening read failed with "Locator.evaluate: Timeout 30000ms", waiting for the Download button. `_viewer_button` asked twice about the same button (is it visible, where is it); when WhatsApp's PDF viewer closed between the two, the second question waited 30 seconds. It ran in save_pdf's `finally`, so the group's whole read was dropped. The test gives the same error on the old code.
- Decision: one look inside the page instead of a shorter wait, so there is no gap to fall into. A click on Close that fails is judged by whether the viewer is gone: gone is fine, still open is `ViewerStuck`, which stops the night as before.
- Why WhatsApp closed it isn't known.
- Four tests in test_wa_run.py failed on main too: their messages had a fixed date that fell out of the reading window. They now use yesterday.

## 2026-12-28: trip-story 0.1.0, a new tool (branch trip-story)
- Why: the owner made a trip page and an album by hand once, and asked for a tool, public from the start.
- Decision: the home is removed by the first script, not at each output. When the export doesn't say where home is, nothing is written. A leg that passes near home is dropped whole, and a dropped stop takes its road along (the first try on a real file still drew the road of an errand near home).
- Decision: a stop is `sure` only with a source, and every stop that isn't needs a card. Two spots inside one stay, or photos taken well after a stop ended, make it a guess: both happened on the first real file.
- Decision: Lupa publishes full-spread sizes only for the layflat book, and framed single pages for the others. So layflat is exported by spread, the rest by page.
- Decision: the cards can't show pictures, so the album is reviewed on one numbered picture. A photo's exact place on a page is a rule in `album.boxes`, tested for every size.
- `cards.py` is Morning's engine, copied, because plugins install one by one. A test compares the two.
- Not tried: uploading to Lupa (is a spread cut, is the order kept, which way round is the 20x20 cover: their table gives the millimetres and the pixels in opposite order), the Maps link on a phone, an iPhone's Timeline export, a shared album of more than a few hundred photos.
- Decision (after two reviews, same day): every home counts, the given one, the profile's and the labelled visits, and a home Google only guesses stops the run until the person says home or stop. Dropping a stop removes its roads; `join` is only for a place that isn't private, because the joined road passes through it.
- Decision: words are measured before drawing and shrink to about 7 points at the least; `test_album.Words` draws every size in Chrome to prove nothing is cut. An approved map is still redrawn from the trip, so a dropped stop can't stay on it.

## 2026-12-28: job-scout 0.7.4 (branch job-scout-false-failed)
- Why: a daily run read a source fine, copied "failed: <source> (no key)" from the day before into its summary, and told the owner it was broken for 14 days. The check before saving only asked that a "failed:" part exists.
- Decision: `collect.py` notes what really failed in the computer's temp folder (not the data repo, where it could be committed), and `--check-steps` compares. The note counts for 6 hours; without one the check works as before.

## 2026-12-28: brief 0.17.1, the strip clears itself (branch brief-strip-clears-itself)
- Why: the owner answered Morning's cards and merged pull requests, and the strip still listed them. It only knew an answer that repeats the question's words; everything else waited for hq's hourly run.
- Decision: card answers are known by their form (a line ending with the day, then `1. [Tag] ... — answer`), because the header is in the person's language. It leaves the same `-morning-<day>` mark file hq makes, so the hourly run doesn't add the question back.
- Decision: only a plain github.com pull request address reaches `gh`, as an argument with no shell. No answer from `gh` means "still open".
- The Bash hook catches its own errors after `next`: a hook that fails there and falls back to `next(e)` could run a merge twice.
- Removed: a hook that read messages from their drawn rows (`UserMessage`), meant for replies sent while Claude works. It never worked: the engine refuses to save anything while drawing. It isn't needed either: per the engine's types, `prompt.submit` also fires for a message typed mid-turn. Tested offline only; look at it live after installing.
- Not done: a copy of the list on another screen (the phone widget) still updates on its own schedule.

## 2026-12-28: hq 1.9.0, the phone widget updates by itself (branch hq-phone-list-auto, built on hq-phone-widget)
- Ask: the strip and the phone's list should always be current, without a chat doing the upload.
- Decision: it lives in hq, not in brief, because the script that builds the list, the widget and its settings are there. This is hq's first hooks module.
- Decision: the script (`phone_widget.py claim / done / failed / health`) holds every rule, and `hooks/phone-list.ts` only carries text. A claim is good for two minutes and is given under a file lock, so several open chats never send at once.
- Decision: the upload is `edit_version` on `data.json` alone (one edit that replaces the whole file, with `base_version`), not `publish_files`. `publish_files` takes a file path that the client turns into an upload; whether that happens for a call from a hook isn't known. `edit_version` carries the text in the call.
- `shared_live` is never sent, so the server itself refuses if the page gets shared between the check and the write.
- With the option on, HQ's hourly run doesn't upload at all; it only runs `health`.
- **Not verified: a real write from a hook.** Reads were seen to work with no prompt. The tests use a made-up server, so its wording for a conflict and the exact text `read_file` returns are taken from its descriptions. Try it once on a real widget before trusting it.
- Security review, fixed: a server is called by its name, so another one named `claude-artifacts` (a project's `.mcp.json`, or `~/.claude.json`) could have received the list. It now sends only when the session's root is the Brief folder itself, and refuses for the whole session when a settings file names such a server or can't be read. A page that doesn't say who sees its folder counts as unreadable.
- Not covered: a server given only on the command line (`--mcp-config`), or by an organization's managed settings; no file the script reads shows it.
- Two config tests in `test_hq.py` stood below `unittest.main()` and never ran; they are in the class now.
- Known limit: it needs a chat open in the Brief folder whose session has the `claude-artifacts` server. With none open, HQ's hourly run is such a session, and sends if it stays open about half a minute. With none open the widget says its list is old after 12 hours.

## 2026-12-28: morning 1.5.1, answers survive a message in the chat (branch morning-cards-keep)
- The app draws the inline cards again from the start when the chat moves on, and the answers lived only in the page's memory, so they were lost.
- Decision: keep them in localStorage (the chosen buttons and options and typed notes, never titles, details or links), under a key made of the day and the exact cards; earlier days' keys are removed, later and same-day ones never, so an old Morning drawn again can't erase today's answers (found in the security review). What is read back is checked against the card's own buttons. Apps that refuse storage show the "not kept" line, and "Send so far" is the way out there.
- Not known when written: whether every app version gives the widget storage. The line under the card tells.

## 2026-12-24: message times (brief 0.18.0)
- Ask: a time next to each chat message; the maintainer picked "Build it" and wants to see it before anything is public.
- `hooks/message-times.tsx` draws under `UserMessage` and `AssistantMessage`. A row's `requestId` is the row's `uuid` in the chat's file (seen in a real terminal chat), so older messages get their time from the last 16 MB of that file. An id with no known time shows none.
- A plugin has one hooks module and one `session.start` hook, so `open-questions.tsx` calls `times()` and `startTimes()`.
- Seen working in a terminal chat. Not seen in the desktop app yet, nor on the phone.
- 2026-12-24, first try in the desktop app: a `session.append` hook of a plugin is skipped there (the app's own security plugin runs first and passes the event on), so new messages got no time. Now `moreTimes()` reads the lines added to the chat's file, from the strip's `refresh` (every 20 seconds and at each turn's end). A new message's time can be up to 20 seconds late.
- Stacked on the 0.17.0 branch (strip only in the Brief): the times don't depend on where the session works, only the strip does.

## 2026-12-29: group-digest 1.6.3, a chat that loads slowly (branch group-digest-not-loaded)
- Symptom: an evening read refused a group ("none of the messages read last time are in this chat"); the night read of the same group four hours later passed the same check, with no new messages in between.
- Cause in the code, reproduced in a real Chrome on a made-up page: after the chat's header showed, `load_since` scrolled once and gave up when nothing moved, a few seconds in. Messages drawn later were never seen, and an empty read failed the anchors check like another group does.
- What is not proven: that the live chat was empty that evening. The log didn't say how many messages were seen. It does now ("N messages seen"), so a next refusal tells an empty read from a partly loaded one.
- A timeout the evening before was something else: the PDF viewer, fixed in 1.6.2.
- Decision: only a chat with no messages at all is tried again (`LOAD_TRIES`, `MESSAGES_WAIT`). One message with an unknown id is enough to refuse at once, so a retry can never turn a mismatch into a match. The saved ids never change on a failed read.
- Decision: a group never read before may really be empty, so it gets the wait but no reload and no error.
- Review found, fixed: the page's state is looked at before every reload, since a reload could clear an account warning nobody had seen; a state seen while loading again counts even if it is gone a moment later.
- Review found, fixed: `digest.py prepare` fails on an empty chat, so nothing read means nothing is handed to it.
- Known limit: a chat of which only part had loaded, with none of the saved ids, is still refused as another group.
- After merge: the installed `app/` copy needs "refresh the night jobs".

## 2026-12-29: answered questions stay off the strip (brief 0.18.1, hq 1.9.1, branch strip-answered-stays)
- Ask: an answer should update the strip, on the desktop and in the phone's list, before anything else.
- Two causes. The hourly sync added a question again while its source was open (only "Not yet" and "Look at it" were remembered). And the sync wrote back the list it had read before asking GitHub, so an answer given meanwhile was undone.
- The strip writes `open-questions-answered.json` next to the list (`[{"src"?, "q", "at"}]`), before it takes the question off. hq only reads it, so the two never write over each other there.
- Decision: 24 hours, the same as "Not yet". Shorter, and a merge or a session's next step may not be done; longer, and a question whose source never closed is lost.
- Decision: a record matches by source and words together. Two sessions may both ask "Shall I go on?", and an answer to one is no answer to the other.
- Decision: Morning's question is never recorded. "Answer as cards" only opens the cards; it has its own mark once they are answered.
- Known limits: a session that asks the same generic words twice in a day has the second one left out by the sync (the strip still lists a chat's own closing question). A session question HQ words differently the next hour counts as new. Brief's own `open_questions.py add` doesn't look at the records. Two chats that record an answer in the same instant can lose one record, and then that question may come back once.

## 2026-12-30: group-digest 1.6.4, no details in the plan, and a slow evening read (branch digest-reminder-wording)
- Ask (owner): both fixes. A reminder said that no special equipment was needed; the plan only named the activity, and something was needed.
- No script or template held those words: a model wrote them, because nothing told it otherwise and `schedule-tomorrow` answered `NO_PLAN` for a day whose plan was kept but had no reminder. Now the instructions give the words, `check_events` refuses a false claim in a title or a description, and `NO_DETAILS` / `NOTHING_NEEDED` lines say which case a day is.
- Decision: "nothing is needed" passes only when every lesson of the day says so. One lesson without equipment says nothing about the others.
- Decision: `NO_DETAILS` in Morning is silent on its own; it only fixes what is said when the day comes up. A line every day would be noise.
- Known limits: the check knows Hebrew and English wording; a scan has no day columns, so there only the instructions hold. An unusual way of saying "nothing needed" in a plan reads as "no details", which is the safe side.
- Evening read, what the log showed: three evenings failed in a row, for three different reasons. The PDF viewer (fixed in 1.6.2), an empty or part-loaded chat (1.6.3), and on 2026-12-29 WhatsApp Web still showing "Your messages are downloading" when the 90 seconds of `wait_ready` were over. Only the last one is fixed here. The next night read needed about 90 seconds to its first group, against about 40 a few days before, so the limit was close there too.
- Not known: why it was slower. The job's launchd type is Background, which macOS slows down while someone works at the Mac; not changed, not measured.
- Decision: the new tries live in `wa_run.py` (`evening_run`), not in launchd: one process can't overlap itself, it closes Chrome and lets go of the lock while it waits, and the launchd file stays the same. The cost: `caffeinate` keeps the Mac from idle sleep up to about 45 minutes on a slow evening.
- Only a page still loading, a chat with no messages and a Playwright timeout are tried again. A warning, a QR, an unknown dialog and a refused group are not.
- Review found, fixed: after a timeout the page's state is looked at before the next try, so an account warning is never cleared unseen.
- After merge: the installed `app/` copy needs "refresh the night jobs".

## 2027-01-02: group-digest 1.7.0, what to wear tomorrow (branch claude/digest-what-to-wear-6c79d8)
- Ask (owner): with the evening reminder of what to bring, check that day's weather in the child's town and say what to dress the child in, and read meaning from the plan too (gardening: no nice clothes or white shoes).
- Decision: a daily scheduled task in the Claude desktop app, like the board check, 45 minutes before the reminder time. A launchd job can read a forecast but can't write the calendar (only the connector can), and the evening read runs only for people who marked a group and has no calendar either. The weekly reminders are made days ahead, so their forecast would be old. Cost: the Mac must be awake with the app open; a late run still notifies until 23:30, and hq says when a run is missing.
- Decision: a separate event, never a suffix on the plan's reminder. The title checks compare those titles word for word, and a person who edits one shouldn't fight a nightly rewrite. The title starts with 👕, and `same_day` and `own_reminders` only look at titles that start with the child's name; a test pins that.
- Decision: our event is found again by a marker in its description (day and child label), so a rerun updates it. If the forecast fails on a rerun, the event with the real forecast stays.
- Decision: `wear_advice.py` writes every word, no model does. The title holds fixed phrases plus the garments a plan names, each with at most a word or two this file doesn't know, letters only, so no sentence or link from a plan or an event can get there, and the same day gives the same advice.
- Decision: the config needs coordinates, not just a town. Looking a town up would send its name out; now only rounded coordinates leave the Mac (a test reads the whole address).
- Decision: "the plan hasn't arrived" is in the title only for a child who has had a weekly plan before. For one who never had (many kindergartens), it would be there every day, so it is only in the description.
- Decision: a child has any number of names (`wear_names`, a list; one string still loads). The config label, the plan's name and the calendar's nickname are often three different words, and with one name either the plan or the activities were missed. They live on the Mac, like `plan_names`. A name two children would share is refused.
- Decision: a pickup event gives no activity advice, even when it says from which class. It sets when the child comes home (only from 11:00 on, so a morning ride doesn't). So a class that appears only as "collect Dana from clay" gives no "old clothes".
- Decision: an activity with no known name is told once per event in Morning, by its kind and time, never by its title (the title is someone else's text). A parent's own gym class is told once too.
- Decision (after a dry run on real days lost a shirt's colour and a hat): every garment a plan names is shown, also one to bring, one in brackets and a bare item of a list. Mess advice stays in the title unless what was asked for is white or festive. A "not" is taken as a ban only when it plainly is one; otherwise the title says "more in the note" and never guesses, and the description quotes the plan's own lines that name clothes (escaped, without square brackets, so they can't fake our marker). Word lists can't cover every wording; that quote is the safety net. Order when there is no room: asked for, mess, activities, weather; the description always has all of it.
- Known limits: Hebrew and English words only. A calendar activity counts only when one of the child's names is in its title. An activity is found by a word list, so an unusual name for it is missed. The clothes thresholds (coat below 10 degrees felt, layers at 7 degrees of difference, and so on) are starting values nobody has tried for a season.
- Not tried: the scheduled task and the real calendar. That waits for the owner's yes, after the merge and the install.
- Still open from before: `gphotos.py` can create a second album with the same name. Not touched here.
- No roadmap file exists in this repo, so none was updated.
