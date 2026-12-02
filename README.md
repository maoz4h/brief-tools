# brief-tools

Claude forgets you between chats. Brief fixes that.

You set it up once, in a short interview. After that, every Claude Code chat starts out knowing your work, your projects, the people around you and how you like answers, so you stop pasting the same background in.

It stays current. When a chat turns up something new ("I started a new job"), Brief offers to save it and shows you each change first. No fact about you goes in without your yes, unless you let it record small ones on its own, like a merged pull request.

Add tools that work for you on a schedule, like a job scout that checks the boards every morning. When a tool or routine changes, Brief writes down what to look at and checks back on a set date, so you hear if it got worse.

It's plain files in a folder you own, not memory locked inside one app. You can read and edit them, your scheduled tools read them too, and if you move to another AI tool they come with you.

## Start here

Pick the one you use. Either way, Brief installs for you in every folder and the onboarding walks you through the rest.

**In the Claude desktop app:**
1. In the Code tab, start a session in any folder and send: "Please run `claude plugin install brief --marketplace maoz4h/brief-tools`, then create the folder ~/Dev/brief." Allow the command when Claude asks.
2. Start a new Code session in ~/Dev/brief and type `/brief:onboard`.

**In the terminal:** paste this one line.

    claude plugin install brief --marketplace maoz4h/brief-tools && mkdir -p ~/Dev/brief && cd ~/Dev/brief && claude "/brief:onboard $PWD"

Claude Code may show a few screens of its own before the onboarding starts:
- **Log in:** if you've never signed in, follow its login steps.
- **Terminal setup** (terminal only): if it asks about Option+Enter, choose "No, maybe later". Option 1 changes your Option key everywhere in Terminal.
- **Trust this folder:** say yes. It's the empty folder you just made.

What we checked: the desktop app runs the same Claude Code underneath and reads plugins from the same place (`~/.claude`), so both ways give the same install. We haven't tested a first install on a brand-new desktop app. A plugin only shows up in sessions started after the install, so if `/brief:onboard` isn't found, open another new session or restart the app.

## Install by hand (if neither works)

In Claude Code:

    /plugin marketplace add maoz4h/brief-tools
    /plugin install brief@brief-tools
    /brief:onboard

When `/plugin install` shows a menu, choose the first option, "Install for you (user scope)", so Brief works in every folder. (The other options limit a plugin to one project, which suits tools a team shares in a repo, not your Brief.)

The onboarding is a short interview that writes your Brief into a folder you choose (it asks before it creates a private GitHub repo or touches your global settings). Then it teaches you how everything works in short lessons, one at a time. Stop anytime and run it again to continue.

## Tools

| Tool | What it does | Install |
|---|---|---|
| brief | the base: `/brief:onboard` sets up your Brief and teaches it; `/brief:status` shows what's happening; `/brief:remember` writes what a session learned into your Brief, after you see each change; `/brief:add-tool` lists the tools and adds the ones you pick | `/plugin install brief@brief-tools` |
| worth-it | paste a social-media link, get Focus, Later or Skip and what to do with it (code lives in maoz4h/worth-it-skill) | `/plugin install worth-it@brief-tools` |
| events-scout | once a week, 3 to 8 events near home for the coming week; learns your taste from your ratings; your profile stays in your own private repo | `/plugin install events-scout@brief-tools`, then `/events-scout:setup` |
| newsletter | a weekly personal newsletter picked from your Brief: 3 to 6 new things that would change something for you, with ideas and how to use each; your issues stay in your own private repo | `/plugin install newsletter@brief-tools`, then `/newsletter:setup` |
| job-scout | a daily job scout for senior tech roles (Israel's sources): scores new roles against your profile and sends only the strong ones; read only; your profile and leads stay in your own private repo | `/plugin install job-scout@brief-tools`, then `/job-scout:setup` |
| inbox-zero | a twice-daily inbox and calendar adviser: what needs you, what to archive, filter or unsubscribe, and meeting prep; read only, runs with no internet and no write tools; your mail memory stays in your own private repo | `/plugin install inbox-zero@brief-tools`, then `/inbox-zero:setup` |

More tools are added one at a time.

## Getting updates

Recommended: turn on auto-update. Type `/plugin`, open Marketplaces, pick brief-tools and turn auto-update on; then Claude Code keeps Brief and your tools up to date by itself. inbox-zero is the exception: it follows a pinned copy in your own repo and changes only through `/inbox-zero:update`. To update by hand: `/plugin`, Marketplaces, brief-tools, Update marketplace, then start a new session. In a terminal: `claude plugin marketplace update brief-tools`, then `claude plugin update <tool>@brief-tools` for each tool, then restart Claude Code.

Brief checks for you, so you don't need a GitHub account. When you ask your main chat "what's happening?", and once a week on its own, it looks for a Brief update or a new tool and tells you in one line ("Update: brief adds X. Update now?"). Nothing installs without your yes. Optional: if you have a GitHub account, watch [maoz4h/brief-tools](https://github.com/maoz4h/brief-tools) (Watch → Custom → Releases) to also get an email for each release.

## Privacy

Nothing personal ships in this repo. Your Brief stays in your own private folder or repo; no tool here sends it anywhere. Brief never sends anything on its own; onboarding offers one optional public note to Brief's maker (an issue titled "Installed Brief" with only the Brief version and the names of the tools you picked), and opens it only after you see the exact text and say yes.

## License

MIT
