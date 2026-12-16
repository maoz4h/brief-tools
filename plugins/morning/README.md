# morning

Your daily brief in one chat message: what shipped since yesterday, what each of your Brief tools found, checks that came due, and what is waiting on you.

- **Each tool brings its own section.** A plugin with a `morning` file in its `brief.json` shows up in Morning once installed, with no edit here.
- **Nothing lost when the computer sleeps.** The next Morning covers every day since the last one.
- **Your settings stay yours:** `config/morning.md` in your private Brief (time, where it runs, order, the repos to report, and local sections of your own).

Install: `/plugin install morning@brief-tools`, then `/morning:setup`. Needs the `brief` plugin.
Turn off: `/morning:remove` (keeps your settings).

Tests: `python3 -m unittest discover tests` (made-up persona Dana only).
