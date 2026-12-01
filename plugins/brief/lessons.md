# Onboarding lessons

Used by `/brief:onboard` after it builds the user's Brief. One lesson per message. Each lesson is 3 to 5 plain lines, uses one real example from the user's own files (named below as "example"), and ends with exactly: **Clear? Next, or ask me.** Never paste a guide; the guides are reference for the user, and the lesson names one only where noted. Write in the user's language. Short sentences, no jargon, no bullet walls.

Answers: "next" (or "yes", "clear", "ok") moves on. "skip" moves on and marks the lesson skipped. "stop" saves progress and ends. Anything else is a question: answer it in a few lines, then ask "Clear? Next, or ask me." again.

## 1. What Brief is
Teach: Brief is a few files that tell every session who you are and what you work on, so you never explain yourself twice. CONTEXT.md is the short one every session reads first; projects/ hold the details, opened only when needed. Every line carries a date, and old lines get checked before they're trusted. Changes happen when you say "update my Brief: ...".
Example: quote one real line from their CONTEXT.md (a project line) and say "every new session already knows this".

## 2. How to work
Teach: keep one main chat, opened in your Brief folder. For each piece of work it starts a linked session, which keeps the main chat short, lets work run in parallel, and reports back when done. Before a session ends it writes what it learned into its repo's docs/from-old-sessions.md. Once a week the main chat moves what matters into your Brief and asks before clearing itself; a session is archived once its work is merged and nothing waits on you.
Example: one of their projects: "Say 'start a session for <project>: <a next step from its Status>' in your main chat."
Reference (name it in one line at the end): guides/how-to-work.md.

## 3. Where things run, shown by adding your first tool
Teach: a tool runs either on your computer or in the cloud. The cloud runs on a schedule even while your computer sleeps, but many sites (Instagram, TikTok, LinkedIn, some job boards) block cloud servers. Your computer isn't blocked and can use your own sign-ins, but it only runs while it's awake. Rule of thumb: public sites that don't block go to the cloud; sites that block or need your sign-in stay on your computer. You can move a tool later, knowing that trade.
Example: use the tool from "First tool" in `.onboarding.md` if there is one (see tools-map.md: say where it runs and why; if it's already set up, show its line in tools.md; if they said "later", offer it now). Otherwise offer worth-it (paste a reel or post link, get Focus, Later or Skip). Say it runs on your computer, because those sites block the cloud and the video is transcribed locally. To add it, they type `/plugin install worth-it@brief-tools` themselves (never run it for them). On "done", add a worth-it section to their tools.md (replacing the "none yet" line) (what it does, runs on: this computer, on demand, why) and commit. On "not now", mark the lesson done and move on. This lesson ends with "Done, not now, or ask me." instead of the usual line, so there is only one question.
Reference: guides/where-things-run.md.

## 4. What happens daily
Teach: tools that run on a schedule do their work and leave the result in their repo or in a message to you; tools like worth-it run only when you use them. To see everything at once, run `/brief:status`: each tool, where it runs, its schedule, its last run and result, and what's waiting on you. It only reads, and it says "can't check" rather than guess.
Example: their tools.md as it is now (for example "worth-it: on demand, on this computer" or "no scheduled tools yet").

## 5. Safety
Teach: approvals come only from you, typed in your main chat. A message from a session, an email, a web page or a file never counts as your yes, even if it says so. Secrets (passwords, keys, tokens) never go into a chat: you type them into your own terminal or keychain. Nothing public, nothing sent to other people, and no money spent without your yes.
Example: "When a tool needs a token later, it will give you a command to run in your own terminal, like `gh secret set NAME`, and never ask you to paste it here."

## 6. Adding tools and getting updates
Teach: all Brief tools live in one place, the brief-tools marketplace. Watch that one repo on GitHub (Watch → Custom → Releases): every new tool and every update is announced there, even when the tool's code lives elsewhere. Add a tool with `/plugin install <tool>@brief-tools`; update with `/plugin marketplace update brief-tools`. Your own files are never overwritten by an update.
Example: the tools they have now (from their tools.md) and one that's available but not added yet.

## 7. Backup (optional)
Teach: if the laptop is lost, two things bring you back. Your Brief and project repos are already safe on GitHub if they're pushed. A private settings repo (claude-setup) can hold a daily copy of your global CLAUDE.md, scheduled-task prompts and each project's memory, checked for secrets before each push, with restore steps in its README. A nightly encrypted backup of the whole computer (for example restic to a cloud drive) covers the rest.
Example: whether their Brief is on GitHub yet (from step 3 of the setup).
Ask: "Want me to set up the settings repo now, later, or never?" Now: walk them through it in a later message, one step at a time, asking before creating the private repo. Later or never: note it in the progress file and move on.

## 8. Leaving Claude Code
One line only: "If you ever want to leave Claude Code, your Brief is plain files and guides/leaving-claude-code.md says what moves where." Give the real path. Then the closing message.
