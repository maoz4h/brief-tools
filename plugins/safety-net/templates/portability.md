# Portability: keeping Brief alive without one vendor

Updated: <date>. A template from the safety-net plugin: fill it in your own private Brief. One row per place your setup depends on Anthropic (or any single vendor), with what would replace it. The monthly portability drill walks this page.

## Safe as it is
- **Your Brief:** plain markdown in Git. Any tool, model or person can read it. (<date>)
- **Tool instructions:** plain text in Git (each plugin's SKILL.md, your config files). (<date>)
- <anything else that needs no replacement> (<date>)

## Depends on a vendor, and the replacement

| What | Today | Replacement | Effort | Checked |
|---|---|---|---|---|
| Scheduled runs (Morning, scouts, quality) | Claude scheduled tasks or cloud routines | A scheduled GitHub Actions workflow or a local cron running another agent with the same instruction file | <days> | <date> |
| Mail and calendar reads | Claude connectors | The provider's own API with a read-only token you keep as a secret | <days> | <date> |
| Coding sessions | Claude Code | Any coding agent that reads AGENTS.md | <none to start> | <date> |
| <AI inside a product of yours> | <which model API> | <another provider's adapter> | <effort> | <date> |

## Backup
- Nightly encrypted backup with the safety-net plugin (restic to your own rclone remote); neither tool belongs to Anthropic. (<date>)

## Drill
- Monthly: the safety-net drill walks this page. Twice a year (optional): one tool really runs once without Anthropic, and its row's effort gets updated. (<date>)
