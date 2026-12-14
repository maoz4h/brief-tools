# Notes for the next session (what the code does not show)

Public repo: write nothing personal here, not even about the owner. The leak gate checks this file too.

## 2026-12-14: leak gate (step 0 of the single-source plan)
- Decision: the gate runs on `pull_request_target` so a pull request can't weaken it; it reads the PR's commits as data and never runs them. Fork PRs are refused (no outside contributors; it also stops anyone from probing the hashed word list by trial PRs).
- Decision: the personal word list exists only as salted, truncated hashes in the `LEAK_HASHES_1..12` secrets (GitHub caps a secret at 48 KB; the list needs about 4). The builder lives in the owner's private Brief and runs nightly; never add a term, a builder or a word list here.
- Decision: everything fails closed (no word list, no model key, an API error, a refusal).
- Decision: commit author/committer emails must be GitHub noreply addresses; all commits up to 2026-12-14 carry a real address (reported privately, not rewritten).
- The gate's files (`.github/`, `.githooks/`, `docs/`) exist only here, not in the plugins' source folder, so the publish script must leave them alone (it used to mirror with `--delete`).
- Open: branch protection on main is not on yet; it needs the owner's yes once the workflow is merged and green. The model review needs the `ANTHROPIC_API_KEY` secret, which the owner sets.
- Known limit: a fact that appears nowhere in the private Brief and reads as generic text can still pass; the model review is the net for that.
