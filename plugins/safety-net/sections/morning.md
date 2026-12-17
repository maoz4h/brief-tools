# safety-net in Morning

Included by the `morning` plugin when safety-net is installed. Interface v2, part 5a.

- **When:** every day; most days there's nothing to show.
- **Read:** `config/safety-net.md` in the person's Brief. On the Mac: `safety_net.py check --config <config/safety-net.md>` (the helper in this plugin's `skills/safety-net/`). Anywhere: `safety_net.py drill-due --config <config/safety-net.md> --brief <Brief folder>`. Read only.
- **Show,** under one "Safety net" header, one line each:
  1. Each `PROBLEM:` line from `check`, with its fix in a few words (heartbeat.md lists them). A Morning that runs in the cloud can't see the Mac's backup: leave this part out, the heartbeat covers it.
  2. When `drill-due` prints `due <date> late <n>`: "Portability drill is due (about 15 minutes): walk your portability page now?" Once a day at most; at 7 or more days late add "it's <n> days late".
- **Answers:** "yes" runs the drill as the skill says (`run the safety-net drill`). "Later" or "skip" does nothing; the line comes back tomorrow. "Skip this month" records it with `drill-record --result "skipped this month"`.
- **All fine and no drill due:** say nothing.
