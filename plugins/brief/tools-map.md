# Brief tools

The tools available today. Used by `/brief:onboard` (the interview and lesson 3) and by `/brief:add-tool`. List only the tools below; never invent one. This file comes with the plugin and is never edited by a user's Claude: a tool the user builds goes in their own tools.md, not here.

| Tool | Matches when the user wants to | What it does, in plain words | Runs | Setup takes | How to get it |
|---|---|---|---|---|---|
| worth-it | save or judge social-media videos and posts (reels, TikTok, YouTube, LinkedIn) | paste a link and it says Focus, Later or Skip, with the real source and what to do with it | on your computer, when you use it (those sites block the cloud) | about 2 minutes, plus a few minutes on the first link while it installs its helpers | `/plugin install worth-it@brief-tools`, or in the desktop app ask Claude to run `claude plugin install worth-it --marketplace maoz4h/brief-tools`; then open a new session |
| events-scout | find things to do nearby, events, shows, activities for the kids | once a week it finds 3 to 8 events near home for the coming week and learns your taste from your ratings | in the cloud (a weekly routine), or by hand on your computer | about 20 minutes: a short interview, then it finds your town's event sources | `/plugin install events-scout@brief-tools`, then `/events-scout:setup` |
| newsletter | keep up with what matters to you without reading everything, a weekly digest of news for your work and interests | once a week it reads your Brief, searches the past week and sends 3 to 6 items that would change something for you, each with ideas and how to use it | in the cloud (a weekly routine), or by hand on your computer | about 10 minutes, then a first issue to rate | `/plugin install newsletter@brief-tools`, then `/newsletter:setup` |
| job-scout | find a job, follow job openings | every morning it reads public job boards, scores new roles against your profile, and sends you the good ones | in the cloud (a routine), plus your computer for boards that block the cloud | about an hour, most of it an interview about what you're looking for; it adopts a repo made from the old template | `/plugin install job-scout@brief-tools`, then `/job-scout:setup` |
| inbox-zero | get to inbox zero, keep up with email, prep for meetings, stop missing replies | twice a day it reads your Gmail and calendars and tells you what needs you, what to archive, filter or unsubscribe, and how to prep for meetings; it only recommends. Setup includes a locked cloud environment and a trick-email test, and neither can be skipped | in the cloud (a routine twice a day) with no internet and no Gmail or Calendar write tools | about 45 minutes: settings, a private repo, the locked environment, then the trick-email test (you send yourself 10 test mails) | `/plugin install inbox-zero@brief-tools`, then `/inbox-zero:setup` |

## In the interview

When a goal (group 1) or a project (group 2) matches a tool's "Matches when" column, don't ask whether it's a project and don't create one for it. Say in one or two plain lines that Brief has a tool for this, and that a later lesson shows it. Record it in `.onboarding.md` as "Matches: <tool>". Don't describe setup or offer it yet.

A goal can match and still be a real project ("build a job board" is a project, not a job search). If you can't tell, ask once: "Is this something you're building, or something you want help with?"

## In lesson 3 and /brief:add-tool

Show every tool above, one line each: name, what it does, where it runs, setup time. Put the matching one first, marked "matches what you told me". For inbox-zero, always add its warning in the same line: setup includes a locked cloud environment and a trick-email test, and neither can be skipped. The user picks one, several or none. Set up each pick by its "How to get it" (the user types any install command, or in the desktop app asks Claude to run the `claude plugin install` form; Claude runs it only on that ask). On "done", add the tool's section to tools.md (what it does, where it runs and why, schedule if any, repo if any) and commit.
