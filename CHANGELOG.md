# Changelog

## Unreleased
- morning 1.2.0: Morning as cards, one at a time, in the desktop app. Most urgent first (urgent today, then security and quality risks, then today's and this week's events, then the rest), each card with its source tool, one-line title, context, every link and its answer buttons (several to tick for "which go to the calendar"), a progress bar with Back and Skip, and at the end one "Send answers" button that puts all answers in your chat box, so you send them as your own message. `morning.py cards` checks and orders the day's cards and prints the widget; it shows every text as text and only plain web links. Wherever the app can't draw it (terminal, cloud, scheduled runs, the phone) Morning stays the numbered message, and that's the default when unsure. Optional `Cards: off` keeps it a message (still format 1).
- morning 1.1.2: a reminder written as "<date> ... in that Morning (or on that day), remind me ..." now comes due on that date (before, it only showed as a queue item). A tool's second release on the same day now shows its update line once (before, a Morning between the two releases hid the second; the state file's `shown` lines now carry a count, and old lines are read as before). New optional setting `Inbox follow-ups: all` shows every inbox-zero follow-up in Morning, waiting ones too (default `marked`: only those to nudge or answered). Your `config/morning.md` keeps working as it is (still format 1).
- inbox-zero 0.2.2: its Morning section honours `Inbox follow-ups: all`.
- newsletter 0.4.1: on the weekly Morning, ratings go to the feedback folder the newsletter config names, whatever words that line uses; a "read only" note there is the newsletter run's rule, not Morning's.
- Brief plugin 0.9.1: fixes from brief-learn's first side-by-side run on real notes. A cloud note written one item per line (`- type: ... · subject: ... · statement: ...`) now counts each line as its own item; before, the second item was silently folded into the first. An inbox file's header lines (`Period:`, `Tool:`, `Updated:`) are no longer read as items. The accounting check is stricter: an item marked as written to a Brief file needs a line that changed in this run holding the item's own words (a project's name alone no longer passes), and a pull request item needs its own words in the description, not only an id. The `Last pushed` line in `tools.md` is now replaced with one short line instead of growing each run, and the log's run line is short ("evening run · 5 read · 2 to Brief · 2 to PR · 1 skipped"), with item ids kept in the run's ledger.
- hq 1.1.1: `outbox-list` no longer lists the outbox's README or other files that aren't notes, and `outbox-check` reads one-line items and asks for each item's own words, the same way brief-learn does.
- group-digest 1.0.1: a WhatsApp group whose name ends with a space is now found. Titles are compared after trimming spaces at the ends (and Unicode normalizing), on both sides; it is still a whole-name match, so any other group is still refused.
- Brief plugin 0.9.0: brief-learn, the run that keeps your Brief current on its own. Twice a day (cloud or your computer, your choice in `/brief:setup`) it reads what your tools sent to your inbox and the notes a cloud chat left in your Brief's `outbox/`, writes project facts it checked in that project's repo straight in, and puts everything else in one pull request for your yes. Every item it reads must say where it went (a file, the pull request, or skipped with the reason); a check refuses to finish the run otherwise. `/brief:learn` runs it now. Your `config/brief.md` moves to format 2 (brief-learn's times, where it runs, the inbox and outbox folders, the log), with brief-learn off until you turn it on; your own sections in that file are kept word for word, and an inbox written as just the repo's name is now kept instead of reset.
- hq 1.1.0: notes a cloud chat leaves while your computer is off are picked up: their "For HQ" items done or queued, and each note moved to `outbox/done/` only after every "For Brief" item is checked to be in the file brief-learn named, with any missing one written first.
- safety-net 1.1.1: `Also forget tags` no longer treats an older backup as stopped on safety-net's first run. It now counts as stopped only after safety-net has at least 2 snapshots and the old backup skipped at least 3 nights while safety-net kept running; until then only safety-net's own snapshots are cleaned up and every old snapshot is kept.
- quality 1.1.0: optional settings, each off until you set it, so a setup with more needs loses nothing. A check can read its own repo list (`Blind sample repos`, `Coverage repos`, `Alignment repos`; the rest read `Repos`). A repo check on its own schedule (`Repo check: daily`), quiet on clean days. `Language` for result files (or one check's own, like `Weekly check language`), and `Weekly check notify: push` for the weekly check's result line on your phone. Blind sample: a pull request with no "Ask:" line falls back to the roadmap card it closes, then to a line naming it in the Brief files on `Ask fallback` (a work queue, a push log), before "no ask found". `What's new to inbox: yes` also pushes what's new's suggestions to your Brief inbox. Your `config/quality.md` keeps working as it is (still format 1).
- safety-net 1.1.0: optional settings, each off until you set it. `Remote options` (pack size, requests per second, Google Drive pacer) for remotes with request limits. `Alert after: <n>`: one line on your phone through hq's Telegram notify script after n failed nights in a row, then once a week while it keeps failing; the token stays in your keychain and safety-net never sees it. `Drill` can name months (`monthly 1 in june, december`). `Also forget tags`: an older backup's snapshots in the same repository follow the same Keep policy and age out. Your `config/safety-net.md` keeps working as it is (still format 1); run `/safety-net:setup` again to refresh the nightly script.
- Brief plugin 0.8.4: when a session ends a turn waiting on your answer, it now starts the next piece of work that doesn't need it and suggests one short thing only you can do meanwhile. Approvals still wait for you. Say "just wait for me", or turn it off in your CLAUDE.md, to stop it.
- group-digest plugin 1.0.0, new here: your kids' kindergarten and school WhatsApp groups (an exported chat, or a nightly read in WhatsApp Web on your Mac) as a short list of dates, what to bring, payments and forms; calendar reminders only on your yes, and a newer message for a day that already has a reminder is offered as a quiet update of it, never a second event; your own children's photos found by face matching on your Mac and, if you set it up, uploaded to your own Google Photos album. Your groups and settings live in `config/group-digest.md` in your Brief; faces, state and the WhatsApp link in a data folder on your Mac (default `~/.local/share/brief-group-digest`), never in the plugin. Night jobs are installed only after you see the launchd files and say yes. Mac only. Install with `/plugin install group-digest@brief-tools`, then `/group-digest:setup`.
- morning 1.1.1: the "Brief updated without you" count and the push-log lines start at the last Morning even when the log has no "Morning posted" line yet (before, the first plugin Morning counted every old fact).
- safety-net plugin 1.0.0, new here: a nightly encrypted backup (restic) of the folders you choose to your own cloud drive (any rclone remote), scheduled by launchd only after you see exactly what it installs and say yes. One status line after each run; Morning and the hq heartbeat stay silent when it's fine and tell you when it's old, failed or lost Full Disk Access. Your Claude settings, memory and installed-plugins list go into the backup with anything named like a secret left out. Plus a lost-laptop template and a portability template for your own Brief, and a monthly drill that walks your portability page and restores one file as a test. Mac only. Install with `/plugin install safety-net@brief-tools`, then `/safety-net:setup`.
- morning 1.1.0: Morning now shows dated reminders that came due (from `queue.md`, `CONTEXT.md` or files you name) and your queue's proposed items when hq isn't installed; puts a section you mark `- First: yes`, or a pull request that waited too long, at the top; counts what shipped from the minute of the last Morning (plus your push log, if you keep one) and how many facts were written to your Brief without you; shows each tool's update line once; and lets a local section filter a tool's section (`- Filters: <tool>`). New optional settings: `Leave out`, `Log`, `Push log`, `Reminders from`, `State`, `Waiting PR`. Your `config/morning.md` keeps working as it is (still format 1); old state files are read as before.
- inbox-zero 0.2.1: in Morning, both "Follow-up" and "Follow Up" headings work, and an item without a Gmail link gets a search link or says it has none.
- newsletter 0.4.0: on the weekly Morning, the issue's Focus items go onto your worth-it to-do list (no duplicates), with "add N" and "drop N" replies, and ratings go to your feedback folder when your newsletter config names one.
- quality plugin 1.0.0, new here: scheduled self-checks for your Brief and tools. Weekly: are your tools still running and still used, does a random sample of merged pull requests match its "Ask:" line, what's missing or older than 30 days in your Brief and is every repo read or skipped on purpose, and what's new in Claude for your tools. Monthly: do your rules and CLAUDE.md files contradict each other. Findings show up in your Morning as questions; it never changes anything on its own. Install with `/plugin install quality@brief-tools`, then `/quality:setup`.
- Brief plugin 0.8.3: the "How they cooperate" part of your tools.md is now written from your installed tools' manifests (what each reads and writes, when it runs, whether it's in Morning and the heartbeat), so a tool you install shows up without anyone editing it. Only the text between its two marker lines changes; your own notes stay as they are. It refreshes when you add or remove a tool.
- hq plugin 1.0.0, new here: an hourly heartbeat for your Brief. It checks each installed tool's health, tells you when a session or a scheduled run is waiting on you, moves your work queue (`queue.md`) on your yes, can save each meeting into the right project from its full transcript and send a short note before work meetings, runs steps of your own, and stays silent when nothing changed. Optional Telegram alerts use a bot you make, with its token in your own keychain. Morning lists what HQ left waiting on you. Install with `/plugin install hq@brief-tools`, then `/hq:setup`.
- morning: a file it opens for each tool is now closed right after reading. No change you'd see.
- job-scout 0.5.0, inbox-zero 0.2.0, newsletter 0.3.0, events-scout 0.3.0, binge-scout 0.3.0: each now shows up in your Morning when you have the morning plugin (new leads daily, what needs you in your inbox daily, the newsletter and the week's events on your weekly day, binge picks the morning after they're ready). Nothing to do: Morning finds them by itself.
- worth-it 1.1.0: every log line now gets a short "about" line (the idea, the real source, why that verdict), Skips included. When you start a new project, it looks back through what you sent and shows up to 3 links that fit, once; you pick which go on the to-do list. Say "recall for <project>" any time. Older log lines are titles only, so matches get better as you send new links.
- Brief plugin 0.8.2: when a new project starts and worth-it is in your tools, your main chat runs that recall before the project's own session starts.
- Sales page: clearer English in the intro, the trust points, the Duet note, the install step and the example ("worth-it knows her projects" is now "worth-it checks it against her projects"), with the Hebrew kept in step. No change to the plugins.
- events-scout 0.2.0, binge-scout 0.2.0, newsletter 0.2.0: setup now asks where the tool should run, cloud or this computer, with a recommendation and the reason. Picking the computer sets up a scheduled task in the Claude desktop app. Already set up? Nothing changes until you run setup again.
- worth-it 1.0.1, job-scout 0.4.2, inbox-zero 0.1.1: setup says in one line where the tool runs and why (these don't have a choice).
- Brief plugin 0.8.1: `/brief:setup` recommends where your tools run by default, and onboarding's "How to work" lesson now shows how to talk to your main chat from your phone with Remote Control.
- The sales page deploy now uploads and publishes in two separate jobs, so the publish step no longer fails to find the page.
- The Brief sales page now lives only in this repo (`site/`). Its tool cards come from `site/tools.js`, and a check fails any pull request that adds a plugin without its card. No change to the plugins.
- humanizer plugin 1.0.0, new here: Claude writes and rewrites text people will read (emails, posts, captions, bot replies) so it doesn't read as AI-written, in English and Hebrew. Install with `/plugin install humanizer@brief-tools`; nothing to set up.
- worth-it plugin 1.0.0 now lives here, in brief-tools: it reads your Brief so its ideas name your real projects and tools, has `/worth-it:setup` (asks only what your Brief doesn't say, and can keep your log in a private repo your phone sees too) and `/worth-it:remove` (keeps your data). Its weekly reminder of open to-do items goes into your Morning when you have the morning plugin, and under a verdict (at most 5 items) when you don't; it switches by itself. Already using it? Nothing to do: your profile, lessons, log and to-do are found and kept, and installs from maoz4h/worth-it-skill now get this same plugin.
- binge-scout is listed in the marketplace again (it went missing on 2026-12-10): once a month, series and movies for your taste on the services you pay for. Install with `/plugin install binge-scout@brief-tools`, then `/binge-scout:setup`.
- Brief plugin 0.8.0: house rules for every pull request (an "Ask:" line with your own words, a security review before you're asked to merge, the roadmap kept current, a test with every bug fix, and "What to check yourself" at the end), in every session once you have a Brief; your own CLAUDE.md can turn any off. Done sessions are now archived only on your yes. New: the `brief` skill (how any tool reads your Brief and sends it what it learned), `/brief:setup` with a small settings file in your Brief (`config/brief.md`: channel, where tools run by default, your inbox repo), and `/brief:remove`. Nothing to do: your next session has it, and `/brief:setup` is offered once.
- job-scout plugin 0.4.1: a job from a LinkedIn alert email received in the last day now counts as new in the quick check, even when LinkedIn blocks its page and its date is unknown, so a strong role reaches you the same day instead of waiting for the next morning. config.md can also set a lower alert score for your top titles. Nothing to set up.
- job-scout plugin 0.4.0: the hourly job on your computer now also dates LinkedIn leads the cloud can't open (through their jobify360 copies), and a LinkedIn lead with no date, or one posted more than 30 days ago, is never reported as new. A new recruiter radar (off until you turn it on in config.md) finds recruiters who posted that they want senior CVs and adds them to headhunters.md; the scout never messages anyone. Already set up? Run /job-scout:setup again to add headhunters.md.
- job-scout plugin 0.3.0, more leads: VC job boards are now read by seniority (Head of, VP, CTO), so they return senior roles instead of a random 20; every job in a LinkedIn alert email is picked up, not only the first; every daily step runs each time and the run logs a count per step; more senior titles match (Director of Software Engineering, Head of AI, Chief AI Officer). Nothing to set up: your next run uses it.
- job-scout plugin 0.2.0, three optional extras, all off until you turn them on in config.md: quick checks a few times a day that alert only on strong roles from the last 72 hours, and never twice for one role, even when it shows up on a second board (`/job-scout:quick`, or a second routine); a "CV" line on each strong lead that reorders, stresses and rewords what's in your CV, never invents, and names what's missing; and 3 posts a day worth a comment, each with a draft, plus one draft of your own from an ideas bank. The scout never posts, comments or likes anything. Already set up? Run /job-scout:setup again and pick the extras you want.

## v2026.12.03
- job-scout plugin 0.1.4: when a GotFriends job has closed, its link opens a list of other jobs; job-scout now keeps no description for it instead of showing another job's text.

## v2026.12.02-4
- The README now says how your Brief keeps a file for every subject (read only when a task needs it, never lost when a chat ends), and how the tools you add write themselves into it. No change to the plugins.

## v2026.12.02-3
- The README now explains how you work with Brief: one main chat, separate sessions for real work that report back and get archived, the code loop, notes so nothing is left only in a chat, a weekly tidy-up that keeps chats light, and checks that nothing got worse. No change to the plugins.

## v2026.12.02-2
- Brief plugin 0.7.0, `/brief:remember`: when a piece of work wraps up, or when you say "remember this", Brief offers what it learned about you and your projects as a short list, and shows each change before it writes. Nothing goes in without your yes. You can let it record small facts (like a merged pull request) on its own; that's off until you turn it on.
- Brief plugin 0.7.0 also adds a rule against making things worse: every change to something that runs for you (a tool, a routine, your setup) gets one dated line in `checks.md` in your Brief, saying what to look at. On that date your Brief chat checks it and tells you "worse" or "same or better". Anything that got worse is undone before anything new ships.
- Feature news: once a month, a Brief chat asks whether you want to hear about new Brief features. Say yes and you won't be asked again; it stops asking after two no's.
- Brief plugin 0.6.8: at the end of onboarding, an optional "Installed Brief" note, a GitHub issue opened from your own account so the author knows someone uses it. Skip it and nothing is sent.
- The README opening now says what Brief does for you before how it works.

## v2026.12.02
- Brief plugin 0.6.7: a new rule for code. When you ask for a change in one of your own repos that has tests, Claude works on a branch, runs the tests until they pass, does a code review and a security review, and opens a pull request that starts with your request. Then it asks "Merge? yes or no" and merges only on your yes. To turn it off in a repo, say "no build loop in <repo>".

## v2026.12.01-21
- Brief plugin 0.6.6: after you pick your tools, onboarding offers one optional, recommended step: turn on auto-update for brief-tools (`/plugin`, Marketplaces, brief-tools, auto-update on). It's off by default for marketplaces outside Anthropic's. inbox-zero is the exception: it follows its pinned copy and changes only through `/inbox-zero:update`. The README now says how to update by hand.

## v2026.12.01-20
- worth-it: it now also opens what a post points to (a quoted post, a link card, the author's replies under it), so the verdict names the real tool or link. Update with `/plugin`, Marketplaces, brief-tools, Update marketplace, then a new session (or in a terminal: `claude plugin marketplace update brief-tools`, then `claude plugin update worth-it@brief-tools`). Corrected in -21: `/plugin update` isn't a Claude Code command.

## v2026.12.01-19
- Brief plugin 0.6.5: onboarding and `/brief:add-tool` now offer inbox-zero, after the other tools. The offer says up front that its setup includes a locked cloud environment and a trick-email test, and neither can be skipped.

## v2026.12.01-18
- New tool: inbox-zero, a twice-daily inbox and calendar adviser. It reads your Gmail and all your calendars and tells you what needs you, what to archive (with the exact Gmail search), which filters to add, what to unsubscribe from, and what to prep for. It only recommends. Its routine runs in a cloud environment with no internet, every Gmail and Calendar write tool is blocked, it follows a pinned copy of the instructions in your own private repo, and a guard check watches its memory file. Ten trick emails ship with it, so you can test it on your own inbox. Install with `/plugin install inbox-zero@brief-tools`, then `/inbox-zero:setup`. Early: tried with a few people first.

## v2026.12.01-17
- Security, job-scout 0.1.3: cloud routines don't enforce a connector's "permitted tools" list (tested), so setup now also puts every Gmail tool that writes on the routine's disallowed tools, which routines do enforce. Already set up? Ask Claude to "add the Gmail write tools to my job-scout routine's disallowed tools" as the new setup says.

## v2026.12.01-16
- Safer cloud runs: events-scout 0.1.3, newsletter 0.1.1 and job-scout 0.1.2 setups no longer check out brief-tools in your routine. The run downloads its instructions read only at the start, so nothing a web page or email says can make it write to a public repo. Already set up? Ask Claude to "update my <tool> routine to the read-only fetch" and it rewrites the routine's prompt and sources as the new setup says.

## v2026.12.01-15
- job-scout 0.1.1: the score split moves to its own line under each lead, so notification messages show a clean title.

## v2026.12.01-14
- New tool: job-scout is now a brief-tools plugin. Every morning it reads public job boards, your target companies and your LinkedIn alerts, scores new senior roles against your profile, and sends only the strong ones. Read only; your profile and leads stay in your own private repo. Install with `/plugin install job-scout@brief-tools`, then `/job-scout:setup`. Already using job-scout-template? Setup adopts your repo; the template is archived. Brief plugin 0.6.4: `/brief:add-tool` installs it from here.

## v2026.12.01-13
- New tool: newsletter. Once a week it reads your Brief, searches the past week and writes 3 to 6 items that would change something for you, each with ideas for your own work and how to use it. Your issues and ratings stay in your own private repo. Install with `/plugin install newsletter@brief-tools`, then `/newsletter:setup`. Brief plugin 0.6.3: `/brief:add-tool` lists it.

## v2026.12.01-12
- events-scout 0.1.2: setup now asks which sites, pages or venues you already check for events, and adds the ones that work before it looks for more.

## v2026.12.01-11
- events-scout 0.1.1: add a source any time. Say "add <link> as a source" in a chat, or run `/events-scout:run add <link>`. It opens the page, keeps it if it lists dated events, and tells you if it didn't.

## v2026.12.01-10
- New tool: events-scout. Once a week it finds events near your home for the coming week (things to do with the kids, concerts, stand-up, talks), skips what you've seen and learns your taste from your ratings. Your profile and picks stay in your own private repo. Install with `/plugin install events-scout@brief-tools`, then `/events-scout:setup`.
- Brief plugin 0.6.2: `/brief:add-tool` lists events-scout.

## v2026.12.01-9
- Brief plugin 0.6.1: new rule: a tool you build yourself stays yours. Its code lives in your own repo, its data in your private folder, and it goes in your own tools.md. Claude never pushes to or opens a pull request on brief-tools unless you ask to share it and say yes to the draft.

## v2026.12.01-8
- Brief plugin 0.6.0: Brief's rules now live in the plugin and load at the start of every chat, so when the rules improve, you get them with the next Brief update. Your Brief's CLAUDE.md keeps only your own preferences, and your lines win if they ever conflict.
- Already have a Brief? Your main chat offers once to slim your CLAUDE.md to just your own lines. It shows you the new file first and changes nothing without your yes.
- New rule: when a session's work is done, your main chat archives it without being asked, whether or not it opened a pull request.

## v2026.12.01-7
- Brief plugin 0.5.0: Brief checks for updates itself, so you need no GitHub account. Ask "what's happening?" (or wait for the weekly tidy-up) and it tells you in one line about a Brief update or a new tool, and installs only on your yes. The tools list marks tools that are new since you last looked.

## v2026.12.01-6
- Brief plugin 0.4.2: a new welcome that says what Brief is for: the most out of Claude without repeating yourself, answers that fit you from the first message, tools that work for you on a schedule, and plain files you own that come with you if you move to another AI tool. The READMEs open with the same words.

## v2026.12.01-5
- A short welcome before the first question: what Brief is, what you get day to day, and what's next. Lesson 1 now walks through your own files.
- You just say what you want in plain words ("let's work on <project> again", "what's happening?", "show me the Brief tools"). Your main chat decides whether something needs its own session, and the lessons no longer ask you to memorize commands or show long file paths.
- After setup the onboarding goes straight into the lessons. Lesson 3 shows every Brief tool (what it does, where it runs, how long setup takes), with the one that fits your goals first; pick one, several or none.
- New `/brief:add-tool`: the same list anytime, and it sets up the ones you pick.
- If you already have a GitHub repo called brief, the onboarding won't touch it: it asks for another name. It also confirms your new repo is private.
- Using the Claude desktop app? A two-step start in the README: ask Claude to install Brief and make the folder, then open a new Code session there and type /brief:onboard.
- Brief plugin 0.4.1: the onboarding works the same in the desktop app (installing a tool there, and where to type a secret).

## v2026.12.01-4
- One line to start: paste it into your terminal and land inside the onboarding (no menus).
- Brief plugin 0.4.0: the interview explains each new word the first time (Brief, session, tool, routine, repo, GitHub, commit, CLAUDE.md), and asks plainly which language Claude should use with you.
- When your goal matches a Brief tool (looking for a job → job-scout, social videos → worth-it), the onboarding offers the tool instead of asking whether it's a project, and lesson 3 uses it as the example.
- READMEs list Claude Code's own first-run screens (login, terminal setup, trust this folder) and what to choose.

## v2026.12.01-3
- Brief plugin 0.3.0: `/brief:onboard` is now a guided walkthrough. After setup it teaches 8 short lessons, one message at a time (what Brief is, how to work, where things run while adding your first tool, what happens daily, safety, adding tools and updates, backup, leaving Claude Code). Stop anytime and run it again to resume; skip any lesson.
- New `/brief:status`: each tool, where it runs, its last run and result, and what's waiting on you. Read only.
- Reference guides: how-to-work, where-things-run (plus leaving-claude-code and AGENTS.md from v2026.12.01-2).

## v2026.12.01-2
- Brief plugin 0.2.0: a "Leaving Claude Code" guide (guides/leaving-claude-code.md), and `/brief:onboard` now writes AGENTS.md so other agents read the same rules.

## v2026.12.01
- Brief plugin: `/brief:onboard`, a short interview that writes your own CONTEXT.md, me.md, projects/ and tools.md.
- worth-it listed (code in maoz4h/worth-it-skill).
