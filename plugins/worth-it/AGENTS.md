# worth-it, for coding agents

The tool's instructions are `skills/worth-it/SKILL.md`; setup and remove are in `commands/`. `skills/worth-it/worth_it_data.py` moves old data and upgrades configs; its tests run with `python3 -m unittest discover tests` and `bash tests/test_ingest_host.sh` from this folder. Every change adds one plain sentence at the top of `skills/worth-it/CHANGELOG.md` and bumps `version` in `.claude-plugin/plugin.json`. Nothing personal goes in here: examples use only the made-up persona Dana.
