# What's new in worth-it

Newest first. The first line under each date is what the skill shows users after an update, so keep it to one plain sentence.

## 2026-12-23
worth-it now reads X posts that have no video by itself, long posts and articles included, so your phone can judge them too.
- It asks X first, with no sign-in. When X cuts a long post, a session with a browser opens the page as before; one without a browser gets the full text from FxEmbed (api.fxtwitter.com), a public service that X doesn't run. Only the post's number is sent.
- It tells Claude which source it used and whether the text is whole, so a cut post is never judged as if it were all there.

## 2026-12-14
worth-it moved to the brief-tools collection and now reads your Brief, so its ideas name your real projects and tools; your log, lessons and to-do come along untouched.
- Nothing to do: your profile, lessons, log and to-do stay where they are, and old installs keep updating.
- With a Brief, `/worth-it:setup` saves your settings in your Brief (config/worth-it.md) and can keep your data in a private repo, so your phone sees it too. `/worth-it:remove` turns it off and keeps your data.
- Answers can follow your language and length, and skip kinds of posts you never want to see.
- The weekly reminder of open to-do items lists at most 5. It shows in your Morning when you have the morning plugin, and under a verdict once a week when you don't; it moves by itself if you add Morning later.

## 2026-12-06
Nothing changes in how worth-it works: the repo now has an AGENTS.md, so coding agents other than Claude Code can find their way around it.

## 2026-12-01
worth-it now also opens what a post points to (a quoted post, a link card, the author's replies), so it names the real tool or link.

## 2026-11-24
When the same kind of post keeps coming, worth-it may ask you one short question, so its verdicts fit you better. Answers are also shorter now.

## 2026-11-19 (7)
On a Mac without brew (the standard installer), worth-it now explains the one-time install instead of failing quietly.

## 2026-11-19 (6)
Want worth-it on your phone? Say "set up my phone" and it does the setup for you from your computer.

## 2026-11-19 (5)
Phone setup is now one sentence, and phone sessions keep worth-it up to date by themselves.

## 2026-11-19 (4)
New users are told up front that the first link takes a few minutes, and the setup starts while they answer the onboarding questions.

## 2026-11-19 (3)
Safer link handling: worth-it only downloads real web links, uses your browser sign-in only for the big social sites, and checks the speech model download.

## 2026-11-19 (2)
worth-it now reminds you of your open to-do items once a week, so good ideas don't get forgotten. Say "weekly review" any time.

## 2026-11-19
worth-it is now a Claude Code plugin: it updates itself, and tells you here what changed.
- Your profile, lessons, log and to-do now live in the plugin's data folder, so updates never touch them.
- Onboarding offers to turn on automatic updates.
