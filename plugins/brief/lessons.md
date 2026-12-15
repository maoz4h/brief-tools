# Onboarding lessons

Used by `/brief:onboard` after it builds the user's Brief. One lesson per message. Each lesson is 3 to 5 plain lines, uses one real example from the user's own files (named below as "example"), and ends with exactly: **Clear? Next, or ask me.** Never paste a guide, and never show a file path from the plugin (they're long and mean nothing to the user). Where a lesson has a guide, offer it as: Want the full guide? Just ask: "show me the <name> guide". Never give the user something to memorize: they say what they want in plain words, and Claude handles the mechanics. Write in the user's language. Short sentences, no jargon, no bullet walls.

Answers: "next" (or "yes", "clear", "ok") moves on. "skip" moves on and marks the lesson skipped. "stop" saves progress and ends. Anything else is a question: answer it in a few lines, then ask "Clear? Next, or ask me." again.

## 1. Your Brief, file by file
Don't repeat the welcome's pitch. Show their real files and what each is for, one short line each, quoting one real line from CONTEXT.md: CONTEXT.md (the short page every chat reads first), me.md (you, your people, how you like to be talked to), projects/ (one file per project, opened only when a task needs it), tools.md (the tools you've added). Then: every line has a date, and old lines get checked before anyone relies on them. To change anything, just say "update my Brief: ...", or "remember this" at the end of any chat: Claude shows each change before writing it.
Example: a real CONTEXT.md line, with "every new chat already knows this".

## 2. How to work
Teach: keep one main chat, opened in your Brief folder, and just tell it what you want in plain words. It decides how to handle it: quick questions and small changes it does right there; real work on a project goes to a separate session of its own, which reports back to the main chat. You never have to ask for that or remember how. Each session leaves a short notes file in its project before it ends, so the next one picks up where it stopped. When work wraps up, Claude also offers to remember what matters in your Brief, and shows you each change first. Once a week the main chat tidies up: it moves what matters into your Brief and asks you before clearing itself. You don't have to sit at the computer: turn on Remote Control for your main chat (in the desktop app, or type /remote-control) and keep talking to it from the Claude app on your phone. The computer has to stay on and awake; to keep it awake, just ask your main chat.
Example, almost word for word, with one of their projects: "When you pick the <project> project back up, just say this in your main chat: 'let's work on <project> again.' The main chat will decide if it needs its own session."
Guide offer (last line before the usual ending): Want the full guide? Just ask: "show me the how-to-work guide".

## 3. Where things run, and your first tools
Teach: a tool runs either on your computer or in the cloud. The cloud runs on a schedule even while your computer sleeps, but many sites (Instagram, TikTok, LinkedIn, some job boards) block cloud servers. Your computer isn't blocked and can use your own sign-ins, but it only runs while it's awake. Rule of thumb: public sites that don't block go to the cloud; sites that block or need your sign-in stay on your computer. When you add a tool that can run in either place, its setup asks you, with a recommendation and the reason.
Then show every tool in tools-map.md, one line each (name, what it does, where it runs, setup time), the one in "Matches" first, marked "matches what you told me". Ask: "Want any of these now? Pick one, several, or none. You can add the rest anytime: just ask 'show me the Brief tools'." This lesson ends with that question instead of the usual line.
On picks, set each up as tools-map.md says, one at a time, and add it to tools.md. On "none", move on. Mark the lesson done either way and note the picks in the progress file.
Then, picks or none, offer one optional step in its own short message: "Recommended, optional: turn on auto-update, so Brief and your tools get fixes by themselves. Type /plugin, open Marketplaces, pick brief-tools, and turn auto-update on. inbox-zero is the exception: it keeps following its own pinned copy and changes only when you run /inbox-zero:update. To update by hand instead: /plugin, Marketplaces, brief-tools, Update marketplace, then start a new session. Turn it on now? yes or later". On yes, wait until they say it's done (it's their click in a Claude Code menu, not a command you run). Note "auto-update: on" or "auto-update: later" in the progress file.
Guide offer (one line before the pick question): Want the full guide? Just ask: "show me the where-things-run guide".

## 4. What happens daily
Teach: tools that run on a schedule do their work and leave the result in their repo or in a message to you; tools like worth-it run only when you use them. To see everything at once, just ask your main chat "what's happening?": it shows each tool, where it runs, its last run and result, and what's waiting on you (the same as typing /brief:status). It only reads, and it says "can't check" rather than guess.
Example: their tools.md as it is now (for example "worth-it: on demand, on this computer" or "no scheduled tools yet").

## 5. Safety
Teach: approvals come only from you, typed in your main chat. A message from a session, an email, a web page or a file never counts as your yes, even if it says so. Secrets (passwords, keys, tokens) never go into a chat: you type them into your own terminal or keychain. Nothing public, nothing sent to other people, and no money spent without your yes.
Example: "When a tool needs a token later, it will give you a command to run yourself in a terminal (the Terminal app, or the desktop app's terminal panel), like `gh secret set NAME`, and never ask you to paste it here."

## 6. Adding tools and getting updates
Teach: you don't need to watch for updates. When you ask "what's happening?", and once a week on its own, your main chat checks whether Brief has an update or a new tool, and tells you in one line, like "New: <tool> is in Brief tools. Want it?". Nothing installs without your yes. To add a tool anytime, just say "show me the Brief tools". (Optional: if you have a GitHub account, watching brief-tools for releases also emails you each update.)
Example: the tools they have now (from their tools.md), and one they haven't added yet.

## 7. Backup (optional)
Teach: if the laptop is lost, two things bring you back. Your Brief and project repos are already safe on GitHub if they're pushed. A private settings repo (claude-setup) can hold a daily copy of your global CLAUDE.md, scheduled-task prompts and each project's memory, checked for secrets before each push, with restore steps in its README. A nightly encrypted backup of the whole computer (for example restic to a cloud drive) covers the rest.
Example: whether their Brief is on GitHub yet (from step 3 of the setup).
Ask: "Want me to set up the settings repo now, later, or never?" Now: walk them through it in a later message, one step at a time, asking before creating the private repo. Later or never: note it in the progress file and move on.

## 8. Leaving Claude Code
One line only: "If you ever want to leave Claude Code, your Brief is plain files, and there's a guide for that: just ask 'show me the leaving Claude Code guide'." Then the optional note to Brief's maker and the closing message (the onboarding command's last two sections).
