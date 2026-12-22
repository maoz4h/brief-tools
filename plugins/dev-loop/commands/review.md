---
description: Run the model review now on open pull requests of your public repos (or one, "review 12"), and set the model-review check.
---

# Model review

Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/model_review.py --brief <Brief>` (my Brief found the way the brief skill says). For one pull request: `--repo <owner/repo> --pr <number>`. "check the log" adds `--check-log`.

- Show each line it printed. A finding may name something personal: keep it in this chat, and never paste it into the pull request, a comment or a commit.
- A failure: offer to fix the lines it names on the pull request's branch, then run the review again after the push.
- `PROBLEM`: say what it needs (usually `/dev-loop:setup`, or `gh auth login` in my own terminal).
- An ALARM from `--check-log` means a `model-review` status was set by something other than this computer: tell me first, before anything else.
