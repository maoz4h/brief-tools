---
description: Update the pinned inbox-zero instructions in your data repo to a newer brief-tools release, after showing you exactly what changed.
argument-hint: "[release tag, default the latest]"
---

# Update inbox-zero

Your run follows the copy in my data repo's `plugin/` folder, never brief-tools directly, so nothing changes until I say yes here.

1. Find my data repo (config.md and plugin/VERSION; ask if it isn't the current folder) and read `plugin/VERSION`.
2. Pick the release: `$ARGUMENTS` if I named one, else the latest from `gh release list --repo maoz4h/brief-tools --limit 20` whose notes mention inbox-zero.
3. Resolve the tag to its commit: `gh api repos/maoz4h/brief-tools/commits/<tag> --jq .sha`, and show me the SHA (a tag can be moved; a SHA can't). Download only these files from that SHA into a fresh temporary folder: `https://raw.githubusercontent.com/maoz4h/brief-tools/<sha>/plugins/inbox-zero/<file>` for `RUN.md`, `rtl.py`, `guard.py`, `humanizer.md`, `templates/workflows/guard.yml`, plus `.claude-plugin/plugin.json` for the version. Nothing else, and never run them.
4. Show me `diff -u` of each against `plugin/` (and guard.yml against `.github/workflows/guard.yml`), then tell me in plain words what changed, and flag anything that would let the run write, send or fetch more than before. Ask: update, yes or no?
5. On yes: copy the four files into `plugin/` and guard.yml into `.github/workflows/`, write the new version and SHA into `plugin/VERSION`, commit "plugin: update to <version> (<tag>)" and push. Tell me the guard workflow will fail once on this push, on purpose, and that's expected.
6. If RUN.md changed, run `/inbox-zero:test` before the next scheduled run.
