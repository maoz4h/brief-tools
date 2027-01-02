# brief-tools

Claude forgets you between chats. Brief fixes that.

The short version, in English and Hebrew: https://maoz4h.github.io/brief-tools/

You set it up once, in a short interview. After that, every Claude Code chat starts out knowing your work, your projects, the people around you and how you like answers. You stop pasting the same background in.

## Start here

Pick the one you use. Either way, Brief installs for you in every folder and the onboarding walks you through the rest.

**In the Claude desktop app:**
1. In the Code tab, start a session in any folder and send: "Please run `claude plugin install brief --marketplace maoz4h/brief-tools`, then create the folder ~/Dev/brief." Allow the command when Claude asks.
2. Start a new Code session in ~/Dev/brief and type `/brief:onboard`.

**In the terminal:** paste this one line.

```bash
claude plugin install brief --marketplace maoz4h/brief-tools && mkdir -p ~/Dev/brief && cd ~/Dev/brief && claude "/brief:onboard $PWD"
```

First-run screens, what we checked, and how to install by hand: [Install notes](#install-notes).

Brief is also a way of working with Claude: one main chat you talk to, separate sessions for real work, and a few habits that keep both from getting heavy.

## How you work with it

**One main chat.** Open Claude Code in your Brief folder and say what you want in plain words. Questions, a look at a file and small edits happen right there. You don't need to remember commands.

**Real work gets its own session.** Say "let's work on <project> again" and the main chat starts a separate session in that project's folder, tells it the goal and what to read first, and reports back what it finished. When the work is done (its pull request merged, or its last report in), the main chat asks whether to archive that session and archives it on your yes. Linked sessions need the Claude desktop app; elsewhere, the main chat tells you which folder to open and what to paste there.

**Changes to code go through a loop.** In your own repos that have tests, Claude works on a branch, runs the tests until they pass, runs a code review and a security review, and opens a pull request that starts with your own words. Then it asks "Merge? yes or no" and merges only on your yes. To turn it off for a repo, say "no build loop in <repo>".

**Every pull request follows house rules.** It starts with "Ask:" and your own words, gets a security review before you're asked to merge, keeps the repo's roadmap current, ships a test with every bug fix, and ends with "What to check yourself": the riskiest change and a few things to look at. Your own CLAUDE.md can turn any of them off.

**Nothing is left only in a chat.** Before a project session ends, it writes a short notes file in that repo (decisions, open questions, where it stopped) so the next session picks up from there. When work wraps up, Claude offers to save what it learned into your Brief and shows each change first. Say "remember this" any time.

**A file for every subject.** Your Brief is a private repo, not a chat history. Each project or subject you work on gets its own file: what it is, where it stands, the decisions made and the ones still open, with a date on every line. When a new subject comes up, Brief offers to start its file. Every chat reads one short summary, and a subject's file is opened only when the task needs it. So the details don't crowd the chat, and they aren't lost when a chat ends.

**Your tools add to it.** Each tool you set up writes into your Brief what it does, when it runs and where its data lives, so every chat knows about it. Some tools also read your Brief: the newsletter picks what to tell you by your projects.

**Context stays light.** Once a week, the main chat moves what matters from the conversation into your Brief, lists what's waiting on you, and asks whether to clear the chat.

**Changes get checked.** When something that runs for you changes (a tool, a routine, your setup), Brief writes down what to look at and a date. On that date your main chat tells you whether it got worse or not, and anything worse is undone before anything new goes in, unless you say to keep it.

## Tools that run for you

| Tool | What it does | Install |
|---|---|---|
| brief | the base: `/brief:onboard` sets up your Brief and teaches it; `/brief:setup` sets or changes its settings (and `/brief:remove` undoes it, keeping your files); `/brief:status` shows what's happening; `/brief:remember` writes what a session learned into your Brief, after you see each change; `/brief:add-tool` lists the tools and adds the ones you pick; `/brief:options` ("what can I turn on?") lists the options of the tools you have | `/plugin install brief@brief-tools` |
| worth-it | paste a social-media link, get Focus, Later or Skip and what to do with it; its ideas name your own projects from your Brief; your log and to-do stay in your own data folder | `/plugin install worth-it@brief-tools`, then `/worth-it:setup` |
| dev-loop | for people who publish code: a leak scan before every push to a public repo (your own private words and files, plus secrets), a model review of each pull request, and one page with all your roadmaps | `/plugin install dev-loop@brief-tools`, then `/dev-loop:setup` |
| humanizer | writes or rewrites text people will read (emails, posts, bot replies) so it doesn't read as AI-written; English and Hebrew; nothing to set up | `/plugin install humanizer@brief-tools` |
| events-scout | once a week, 3 to 8 events near home for the coming week; learns your taste from your ratings; your profile stays in your own private repo | `/plugin install events-scout@brief-tools`, then `/events-scout:setup` |
| binge-scout | once a month, 5 to 8 series and movies for your taste, old or new, on the services you pay for, and when one title is worth a month of a service you don't have; keeps your watched list and wishlist in your own private repo | `/plugin install binge-scout@brief-tools`, then `/binge-scout:setup` |
| newsletter | a weekly personal newsletter picked from your Brief: 3 to 6 new things that would change something for you, with ideas and how to use each; your issues stay in your own private repo | `/plugin install newsletter@brief-tools`, then `/newsletter:setup` |
| job-scout | a daily job scout for senior tech roles (Israel's sources): scores new roles against your profile and sends only the strong ones; read only; your profile and leads stay in your own private repo | `/plugin install job-scout@brief-tools`, then `/job-scout:setup` |
| inbox-zero | a twice-daily inbox and calendar adviser: what needs you, what to archive, filter or unsubscribe, and meeting prep; read only, runs with no internet and no write tools; your mail memory stays in your own private repo | `/plugin install inbox-zero@brief-tools`, then `/inbox-zero:setup` |
| group-digest | your kids' kindergarten and class WhatsApp groups as a short list of what to know and do; calendar reminders only on your yes (or by themselves from the weekly plan, if you turn that on); optionally an evening reminder of what each child should wear tomorrow; finds your own children's photos with face matching that stays on your Mac; Mac only | `/plugin install group-digest@brief-tools`, then `/group-digest:setup` |
| trip-story | after a trip: a page to share, a WhatsApp message, one Google Maps link with every stop, and a photo album in Lupa's print sizes, from your Google Timeline, your photos, or both; your home is cut out first; Mac only | `/plugin install trip-story@brief-tools`, then `/trip-story:setup` |

More tools are added one at a time.

## Your data

- Your Brief is plain text files in a folder you own, in a private GitHub repo if you want one. You can read and edit every line.
- It isn't memory locked inside one app. Your scheduled tools read the same files, and if you move to another AI tool, they come with you.
- Nothing personal ships in this repo.
- Your Brief goes only to Claude (your chats, and the cloud routines you set up in your own Claude account) and to your own private GitHub repo if you keep it there. No tool here sends it to anyone else. What a tool finds for you, like a job lead, reaches you only through channels you set up yourself, such as a phone notification or your own Telegram bot.
- Brief never sends anything on its own. Onboarding offers one optional public note to Brief's maker (an issue titled "Installed Brief" with only the Brief version and the names of the tools you picked), and opens it only after you see the exact text and say yes.

## Install notes

Claude Code may show a few screens of its own before the onboarding starts:
- **Log in:** if you've never signed in, follow its login steps.
- **Terminal setup** (terminal only): if it asks about Option+Enter, choose "No, maybe later". Option 1 changes your Option key everywhere in Terminal.
- **Trust this folder:** say yes. It's the empty folder you just made.

What we checked: the desktop app runs the same Claude Code underneath and reads plugins from the same place (`~/.claude`), so both ways give the same install. We haven't tested a first install on a brand-new desktop app. A plugin only shows up in sessions started after the install, so if `/brief:onboard` isn't found, open another new session or restart the app.

### Install by hand (if neither works)

In Claude Code:

    /plugin marketplace add maoz4h/brief-tools
    /plugin install brief@brief-tools
    /brief:onboard

When `/plugin install` shows a menu, choose the first option, "Install for you (user scope)", so Brief works in every folder. (The other options limit a plugin to one project, which suits tools a team shares in a repo, not your Brief.)

The onboarding is a short interview that writes your Brief into a folder you choose (it asks before it creates a private GitHub repo or touches your global settings). Then it teaches you how everything works in short lessons, one at a time. Stop anytime and run it again to continue.

## Getting updates

Recommended: turn on auto-update. Type `/plugin`, open Marketplaces, pick brief-tools and turn auto-update on; then Claude Code keeps Brief and your tools up to date by itself. inbox-zero is the exception: it follows a pinned copy in your own repo and changes only through `/inbox-zero:update`. To update by hand: `/plugin`, Marketplaces, brief-tools, Update marketplace, then start a new session. In a terminal: `claude plugin marketplace update brief-tools`, then `claude plugin update <tool>@brief-tools` for each tool, then restart Claude Code.

Brief checks for you, so you don't need a GitHub account. When you ask your main chat "what's happening?", and once a week on its own, it looks for a Brief update or a new tool and tells you in one line ("Update: brief adds X. Update now?"). Nothing installs without your yes. Optional: if you have a GitHub account, watch [maoz4h/brief-tools](https://github.com/maoz4h/brief-tools) (Watch → Custom → Releases) to also get an email for each release.

## License

MIT
