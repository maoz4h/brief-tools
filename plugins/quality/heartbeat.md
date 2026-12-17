# Quality health check

Run by the hq heartbeat when it is installed. Interface v2, part 5.

- **Read:** `config/quality.md` in the person's Brief and `last-runs.json` in its Results folder. Run `quality.py due --config <config/quality.md> --state <Results>/last-runs.json` (the helper is `skills/quality/quality.py` in this plugin).
- **Healthy:** no line, or every line says `late 0` or `late 1` (a check due today or yesterday, still waiting for its run).
- **Broken:** a check `late 2` or more: its daily run didn't happen or stopped before the end. Say "quality's <check> is <n> days late" once, and offer to run it now (`run quality`). A config problem from `quality.py check-config`: say it once, with `/quality:setup` as the fix.
- Read only. This file never asks for a check to run on its own.
