# brief-tools

Brief is a context layer for Claude Code: one private repo that says who you are, what you work on, who matters and what's waiting on you. Every session reads it first, so you stop explaining yourself. The tools here read it too, so their answers fit your work.

## Install

In Claude Code:

    /plugin marketplace add maoz4h/brief-tools
    /plugin install brief@brief-tools
    /brief:onboard

The onboarding is a short interview that writes your Brief into a folder you choose (it asks before it creates a private GitHub repo or touches your global settings). Then it teaches you how everything works in short lessons, one at a time. Stop anytime and run it again to continue.

## Tools

| Tool | What it does | Install |
|---|---|---|
| brief | the base: `/brief:onboard` sets up your Brief and teaches it; `/brief:status` shows what's happening | `/plugin install brief@brief-tools` |
| worth-it | paste a social-media link, get Focus, Later or Skip and what to do with it (code lives in maoz4h/worth-it-skill) | `/plugin install worth-it@brief-tools` |

More tools are added one at a time.

## Getting updates

Watch this repo only: Watch → Custom → Releases. Every new tool and every tool update is announced in this repo's release notes, even when the tool's code lives elsewhere. Then run `/plugin marketplace update brief-tools`.

## Privacy

Nothing personal ships in this repo. Your Brief stays in your own private folder or repo; no tool here sends it anywhere.

## License

MIT
