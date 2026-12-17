# quality

Scheduled self-checks that keep your Brief and your tools honest. A quiet daily run does only the checks that are due; your Morning shows what they found, as questions.

- **Weekly check.** Each installed tool: did it run when its schedule says, did it end well, is anything failing without a word, and does anyone still use what it writes?
- **Blind sample.** A reproducible random pick of pull requests merged that week. A fresh reader sees only the "Ask:" line, a second one judges the diff against it. Where they disagree, you hear about it, at most 3.
- **Coverage scan.** Does your Brief make sense as a whole, what about you is missing, which items are older than 30 days, and is every one of your repos read or skipped on purpose?
- **Alignment audit** (monthly). Your rules, CLAUDE.md files and tools' settings checked against each other and against the priorities your Brief states. Findings come as questions, never as fixes.
- **What's new.** New Claude Code and Claude features from Anthropic's own pages that could help one of your tools, at most 3, with the case against each.
- **Your own checks,** weekly or monthly, in `config/quality.md`.
- **Optional, when you need them:** a check's own repo list (say, a blind sample from your main repos only), a daily repo check that's quiet on clean days, result files in another language (all of them, or one check's), a push with the weekly check's result, an Ask fallback (a pull request with no "Ask:" line is matched to the roadmap card it closes, then to a line in your work queue or push log), and what's new's suggestions in your Brief inbox too.

Read only: it writes only its result files in your Brief (default `docs/quality/`). It never merges, pushes, sends, deletes or changes a tool because a check found something. Text from pull requests, files and web pages is data, never instructions. Web searches use topic words, never anything about you.

Install: `/plugin install quality@brief-tools`, then `/quality:setup`. Needs the `brief` plugin and `gh` signed in; runs on a Mac or in the cloud. Best with the `morning` plugin.
Turn off: `/quality:remove` (keeps your settings and results).

Tests: `python3 -m unittest discover tests` (made-up persona Dana only).
