#!/usr/bin/env python3
"""Leak gate before anything leaves this machine. Shared by two callers:

- .githooks/pre-push (git): every branch being pushed is scanned, commits and messages, against origin/main.
- .githooks/claude-guard.py (Claude Code PreToolUse hook, a draft until installed as .claude/settings.json): runs the same scan when a
  session is about to `git push`, so it holds even with --no-verify or without core.hooksPath.

Exit 0 clean, 1 findings. Findings name the rule and the place, never the value.
The personal word list comes from ~/.config/leak-gate/hashes.json (the owner's Mac) or LEAK_GATE_HASHES; without it\nthe push is refused (fail closed).
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(os.path.dirname(HERE), ".github", "leak-gate", "leakgate.py")
ZERO = "0" * 40


def git(repo, *a):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def base_for(repo, head, remote_sha=ZERO):
    """What the remote already has: the remote's old tip if we know it, else where the branch left main."""
    if remote_sha and remote_sha != ZERO and git(repo, "cat-file", "-t", remote_sha) == "commit":
        return remote_sha
    for main in ("origin/main", "main"):
        mb = git(repo, "merge-base", head, main)
        if mb:
            return mb
    return ZERO


def scan(repo, head, base, out=sys.stderr):
    cmd = [sys.executable, GATE, "--require-hashes"]  # no word list: fail closed
    if os.environ.get("LEAK_GATE_HASHES"):
        cmd += ["--hashes", os.environ["LEAK_GATE_HASHES"]]
    cmd += ["diff", "--repo", repo, "--base", base, "--head", head, "--messages"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        out.write(r.stdout + r.stderr)
    return r.returncode


def main():
    repo = git(".", "rev-parse", "--show-toplevel") or "."
    rc = 0
    for line in sys.stdin:  # git pre-push: <local ref> <local sha> <remote ref> <remote sha>
        parts = line.split()
        if len(parts) != 4 or parts[1] == ZERO:  # a branch delete sends nothing
            continue
        rc |= scan(repo, parts[1], base_for(repo, parts[1], parts[3]))
    if rc:
        sys.stderr.write("\nleak-gate pre-push: blocked. Fix the places named above (see .github/leak-gate/README.md).\n")
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main())
