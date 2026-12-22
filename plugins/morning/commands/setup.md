---
description: Set up Morning - your daily brief in one chat message. Reads your Brief, asks only what it doesn't know, sets the time and runs a first Morning. Run it again any time to change your answers.
---

# Set up Morning

Work with me one short question per message, and end each with the choices in words. Confirm what my Brief already answers in one line instead of asking it. Never write my answers into the plugin or any public repo. The skill's instructions are `${CLAUDE_PLUGIN_ROOT}/skills/morning/SKILL.md`; the helper is `${CLAUDE_PLUGIN_ROOT}/skills/morning/morning.py`.

## 1. Read what you already know
- Find my Brief the way the brief skill says. No Brief: Morning needs one; offer `/brief:onboard` and stop.
- Read `CONTEXT.md`, `config/brief.md` and, if it exists, `config/morning.md`. If it exists, this is a re-run: show my current settings in a short list, ask which to change, and change only those.
- Run `morning.py sections --config <config/morning.md or an empty file>` and show which installed tools will appear in my Morning.

## 2. Ask only what's missing, one at a time
1. **Time:** when Morning should be ready (default 08:00, my time zone from `config/brief.md`).
2. **Where it runs:** on this computer, or in the cloud. The default comes from `config/brief.md`. On a Mac, Morning also runs the first time I wake it if it slept through the time. In the cloud it runs on time, but a section that needs this Mac can't.
3. **Weekly day:** the day for weekly items and for asking open decisions one at a time (default Sunday).
4. **Order:** show the list of sections and ask whether to reorder. New tools go last on their own.
5. **Shipped from:** which of my GitHub repos to report merged pull requests from. Offer the repos my Brief's project files name.
6. **Phone push:** on or off (default on).
7. **Local sections:** "Anything you want every morning that no tool covers yet?" For each one, write a `### <title>` block saying what to read, what to show, when (daily or a day of the week), and what to say when there's nothing. Ask whether it should go first (`- First: yes`), and whether it changes what a tool's section shows (`- Filters: <tool>`: it runs right after that tool's section and may drop or mark its items).
8. **Leave out:** "Anything Morning should never show, in any section? A few words, comma separated." (optional)
9. **Optional, only when my Brief has them:** a push log file Morning counts shipped lines from (`Push log`), a log file other than `log.md` (`Log`), other files with dated reminders besides `queue.md` and `CONTEXT.md` (`Reminders from`), and a pull request that waits for me (`Waiting PR: <owner/repo> <branch>`, first in Morning after `Waiting PR first after` days, default 3; a local section can then say `- First: late PR`). When inbox-zero is installed, ask whether Morning should show every follow-up or only those marked to nudge or answered (`Inbox follow-ups: all` or `marked`, default marked). Offer what my Brief shows; skip the rest.
10. **Cards:** "When you open Morning in the desktop app, should it come as cards you answer one at a time (auto), or always as one message (off)?" Default auto: cards only where the app can draw them and you're there; the numbered message everywhere else.

## 3. Write it
- Write `config/morning.md` in my Brief in this shape:

      # morning config

      Format: 1
      Updated: <today>

      - Time: <HH:MM>
      - Runs: mac or cloud
      - Weekly day: <day>
      - Order: <plugin or local section names, comma separated>
      - Shipped from: <owner/repo, owner/repo> or none
      - Phone push: on or off
      - Leave out: <words, comma separated>                  (optional)
      - Log: log.md                                          (optional, default log.md)
      - Push log: <file in my Brief>                         (optional)
      - Reminders from: queue.md, CONTEXT.md                 (optional, that default)
      - State: ~/.local/state/brief-morning-date             (optional, that default)
      - Waiting PR: <owner/repo> <branch>                    (optional)
      - Waiting PR first after: 3 days                       (optional, default 3)
      - Inbox follow-ups: all or marked                      (optional, default marked)
      - Cards: auto or off                                   (optional, default auto)
      - Card language: one or source                         (optional, default one)

      ## Local sections

      ### <title>
      - When: daily or <day>
      - First: yes, no or late PR                            (optional, default no)
      - Filters: <tool name>                                 (optional)
      - Read: ...
      - Show: ...
      - Nothing: say nothing

  Write only the optional lines that have an answer, without the "(optional ...)" notes. Format stays 1: every optional line is new in Morning 1.1, and a config without them works as before.

- Run `morning.py check-config` on it and fix it until it prints OK. Show it to me, and fix it until I say it's right. Commit it in my Brief as its own commit ("morning: setup") and push.
- **Schedule:**
  - Mac: a scheduled task that sends "run morning" to my Brief chat at the time I chose, plus "on wake, if Morning hasn't run today, run it".
  - Cloud: a routine on my Brief repo at that time. Say what it can't reach.
  - Never schedule two of them.
- Add a "## morning" section to my Brief's `tools.md` the way the brief skill builds it.

## 4. First run
Run Morning now, as the skill says, with `--force` so it runs even if Morning already ran today, and show the result. If any section said "not set up", tell me which tool to set up next.
