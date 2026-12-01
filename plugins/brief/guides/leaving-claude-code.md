# Leaving Claude Code (if you ever need to)

What if Claude Code goes away, gets too expensive, or you just want another tool? This page lists each piece of a Brief setup, what replaces it, what you lose, and a rough effort. You don't need any of it today. It's here so you know you're not locked in.

## Already portable, nothing to do

- **Your Brief.** CONTEXT.md, me.md, projects/ and tools.md are plain markdown in Git. Any tool, any model or any person can read them.
- **The rules.** Your Brief repo has CLAUDE.md plus AGENTS.md pointing to it, so Codex CLI, Gemini CLI, Cursor and other agents that read AGENTS.md follow the same rules.
- **Skills and commands.** They're markdown instructions. Another agent can follow them if you say "read <file> and do what it says".

## Pieces that move, and how

| Piece | Today | Replacement | What you lose | Rough effort |
|---|---|---|---|---|
| Cloud routines (scheduled tools) | Claude Code routines | A scheduled GitHub Actions workflow per tool that runs a small agent script, or an open-source agent CLI, with the same instruction file and any model's API key (stored as a GitHub secret). Commits and pushes stay the same. | the routines screen and one-click runs; you pay the model API per run | 1 to 2 days per tool |
| Connectors (Gmail, Calendar and others) | claude.ai connectors | The service's own API with an OAuth token stored as a GitHub secret. Ask only for read-only scopes. | easy setup; you own token renewal | 1 to 2 days per service |
| Jobs on your computer (a session's scheduled jobs, scheduled tasks) | Claude Code on your computer | launchd (Mac) or cron (Linux) running the same prompt through another agent CLI | jobs that live inside a chat; you get plain logs instead | half a day to 2 days |
| Pages and dashboards | claude.ai artifacts | Static HTML in a repo, served by GitHub Pages or any static host | live editing from chat | hours |
| Coding sessions | Claude Code | Any coding agent that reads AGENTS.md | built-in features like plan mode and skills discovery; a security review becomes a checklist step | none to start |
| AI inside your own apps | Anthropic API | Another provider behind one adapter; the prompts are in your code | some prompt tuning | about a day per app |

## If it only got expensive

- Run routines on a smaller model through the API, with the same instruction files.
- Keep the expensive tool for building and use cheaper runs for the daily jobs.
- Your Brief keeps working from Git either way.

## Cheap insurance you already have

- Content and instructions live in Git, not in a vendor's store.
- AGENTS.md is in your Brief repo. Add one to each of your project repos too (one line: "Read CLAUDE.md").
- Secrets live in GitHub secrets or your system's keychain, never in files, so moving them is a re-entry, not a search.

## A drill, if you want one

Twice a year, run one tool once without Claude Code (for example, a single routine through GitHub Actions and another model) and write down what broke. Then you'll know the effort numbers for your own setup.
