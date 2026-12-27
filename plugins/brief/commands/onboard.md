---
description: Set up your Brief (a private repo every Claude Code session reads first), then learn how it all works in short lessons, one at a time. Run it again to resume where you stopped.
argument-hint: "[folder for your Brief, default ~/Dev/brief]"
---

# Set up my Brief

You are setting up **Brief** for me: one private folder (and, if I agree, a private GitHub repo) that every Claude Code session reads first, so I never explain myself twice. Work with me step by step. Ask one short group of questions at a time, wait for my answers, and don't skip the interview.

It has two parts: **setup** (sections 1 to 4: the interview and the files) and **lessons** (section 5: short lessons that teach me how it all works, one per message). I should never have to read a long document; you teach me, slowly, in order.

Folder: `$ARGUMENTS` if I gave one, else `~/Dev/brief`.

**Resume first.** If the folder has `.onboarding.md`, read it:
- setup not done: continue setup where it stopped;
- setup done, lessons left: say "Welcome back. Next: lesson <n>, <title>." and continue at that lesson (section 5);
- everything done: say so, and ask whether to update my Brief or rerun one lesson.
If the folder has a `CONTEXT.md` but no `.onboarding.md`, ask: "Brief already here. Skip setup and go to the lessons, or pick another folder?" Never overwrite my files without a yes.

**Progress file.** Keep `.onboarding.md` in the folder, updated after every step and every lesson, and committed with the rest (it holds nothing private):

> Updated: YYYY-MM-DD
> Setup: done | at step <n>
> Lessons done: 1, 2
> Lessons skipped: 
> Next lesson: 3
> Matches: job-scout
> Notes: backup: later

**Stopping.** I can say "stop" at any point. Save the progress file, commit, and reply in one line: "Saved. Run /brief:onboard to continue at <next step or lesson>." Then stop.

Templates for every file are in this plugin's `templates/` folder (`${CLAUDE_PLUGIN_ROOT}/templates`). Read them before writing.

## Hard rules, now and later

- **No secrets, ever.** No passwords, keys, tokens, account, ID or card numbers in any file or in chat. If I paste one, don't write it down, and tell me to remove it.
- **Family and money stay out** unless I choose otherwise. Ask about family only once, as "anything about home I want sessions to know?", and write only what I say, at the level I say it.
- **Don't guess.** Anything unclear goes under "Open decisions" as a question, not as a fact. Mark a guess as a guess.
- **Date every line.** Each bullet ends with today's date as `(YYYY-MM-DD)`, and each file has `Updated: YYYY-MM-DD` at the top.
- **Nothing outward without my yes.** Creating a GitHub repo and editing my global `~/.claude/CLAUDE.md` each need an explicit yes in chat.
- Write the files in English unless I ask for another language. Talk to me in the language I write in.
- **Plain words.** I may be new to all of this. The first time you use one of these words with me, add a few plain words in brackets, once only: Brief (a few files about you that Claude reads first), session (one Claude Code chat), tool (an add-on that does one job for you, like a daily job scout), routine (a tool that runs by itself on a schedule), repo (a folder with its history, kept by git), GitHub (where a repo can be kept online, private to you), commit (a saved version of the files), CLAUDE.md (the instructions file Claude reads at the start). Don't use any other jargon; if you must, explain it the same way.

## 1. Interview (one group at a time)

Before group 1 (on a fresh start, not on a resume), send this welcome exactly (translated only if I write in another language), as the whole message: nothing before it (no "fresh start" or other status line). Then wait for my answer:

> Welcome to Brief. It's how you get the most out of Claude without repeating yourself.
> Brief is a few private files about you: your work, your projects, your priorities and how you like to work. Every Claude chat reads them first, so answers fit you from the first message, not the fifth.
> On top of it you can add tools that work for you on a schedule, like a job scout that checks the boards every morning.
> They're plain files you own. If you move to another AI tool, they come with you.
> First, five short groups of questions (about 10 minutes), then 8 short lessons. Say stop anytime.
>
> Ready? yes or later

On "later", save the progress file and stop the same way as on "stop".

1. **Who you are.** Name (or the name sessions should use), role, what you're aiming at right now (for example "ship X", "find a job", "grow Y"), the hours you're reachable, and the language. Ask the last one in these words: "What language should Claude use with you: answers here, and the summaries tools send you (like a morning brief or job leads)?" → `me.md`
2. **Your projects.** For each: name, one line on what it is, where it stands now, and its repo and local folder if it has them. Say "that's all" when done. → one `projects/<name>.md` each, and one or two lines each in `CONTEXT.md`.
3. **Priorities and open decisions.** What matters most this month, in order; what you're still deciding. → top of `CONTEXT.md` and "Open decisions".
4. **People.** Who Claude should recognize when you mention them: colleagues, partners, clients (first name and role is enough). Then the one question about home. → `me.md` "People".
5. **How Claude should talk to you.** Short or detailed, one question at a time or several, how to end a reply, anything that annoys you. → `me.md` "How to work with me".

After each group, show what you'll write in a few lines and fix it until I say it's right.

**Goals that match a tool.** Keep `${CLAUDE_PLUGIN_ROOT}/tools-map.md` in mind through the interview. When my goal or a project matches a tool there (for example "find a job" → job-scout), don't ask whether it's a project and don't make one for it. Tell me in one or two plain lines that Brief has a tool for this and what it does, and that a later lesson shows it with the other tools. Note it in `.onboarding.md` as "Matches: <tool>". No question, no setup steps and no long description during the interview.

## 2. Write the files

In the folder:
- `CLAUDE.md`: copy `templates/CLAUDE.md` as is. It holds only my own rules; Brief's shared rules come from the plugin and update with it.
- `brief-rules.md`: copy `${CLAUDE_PLUGIN_ROOT}/rules.md`, for agents that can't load plugins (the plugin refreshes it).
- `CONTEXT.md`: the thin layer, always read. Under about 80 lines: who, projects (one or two lines each), coming up, open decisions. Shape: `templates/CONTEXT.md`.
- `me.md`: from groups 1, 4 and 5. Shape: `templates/me.md`.
- `projects/<name>.md`: one per project, lowercase with dashes, under about 150 lines, with the fixed sections in `templates/project.md`.
- `tools.md`: copy `templates/tools.md`, then run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/tools_md.py update <Brief>/tools.md`. It starts empty; each Brief tool I add later fills in its own section.
- `README.md`: two lines: what this folder is, and "keep it private".
- `AGENTS.md`: copy `templates/AGENTS.md` as is, so Codex, Gemini CLI, Cursor and other agents read the same rules.

Then `git init`, and commit everything as `brief: first version`.

## 3. Private repo on GitHub (ask first)

Ask: "Should I also keep it on GitHub, as a private repo only you can see? Then tools that run online, and Claude on your phone, can read it too. yes or no". On yes, check `gh auth status`; if `gh` is missing or signed out, tell me the one command to run myself and wait. Then pick the name (default `brief`) and check it first: `gh repo view <owner>/<name>` (owner from `gh api user --jq .login`). If that repo already exists, say so plainly ("You already have a repo called <name> on GitHub, so I won't touch it"), suggest `brief-2` or a name I choose, and check the new name the same way. Never push into, add a remote to, or change an existing repo. Then `gh repo create <name> --private --source . --push`. Afterwards confirm with `gh repo view <owner>/<name> --json visibility --jq .visibility`: say "It's on GitHub as <owner>/<name>, private." only if it prints PRIVATE; if it doesn't, tell me at once and don't push anything more. Never make it public. On no, leave it local and say that tools running online won't see it.

## 4. Tell every session to read it (ask first)

Explain in one line first: "CLAUDE.md is the instructions file Claude reads at the start of every chat. One line there makes every chat read your Brief." Then show me this line and ask whether to add it to my global CLAUDE.md: `$CLAUDE_CONFIG_DIR/CLAUDE.md` if that variable is set (check with `echo $CLAUDE_CONFIG_DIR`), else `~/.claude/CLAUDE.md`. Create the file if missing; append, never replace:

> At the start of a session, read <folder>/CONTEXT.md (my projects, people, priorities and open decisions). Open me.md or a projects/ file only when the task needs it. Read only: don't change Brief unless I ask.

Use the real folder path. If the line (or one pointing at the same folder) is already there, say so and skip.

## 4b. Settings

Follow sections 2 to 5 of `${CLAUDE_PLUGIN_ROOT}/commands/setup.md` (where tools run by default, the update channel, the inbox repo, brief-learn and its schedule): one question at a time, as everywhere here. Note "Settings: done" in the progress file.

## 4c. The open-questions strip (recommended)

Only when I'm in the Claude desktop app or a terminal (skip it in a cloud chat, and say nothing). Ask once: "Want a strip of open questions above the message box? In the chats that work in your Brief folder, each question a chat or a tool is waiting on shows there with its answer buttons, until you answer it. It shows in the Claude desktop app (and a terminal), not on your phone: there, questions still come at the end of each chat. Recommended. yes or no". On yes: run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/open_questions.py on`, add `- Open questions: on` to `config/brief.md` in my Brief, and say it starts in my next session. On no: write `- Open questions: off`. Either way note "Open questions: done" in the progress file, and don't ask again.

## 5. Lessons

Say once: "Your Brief is ready. Now 8 short lessons on how it all works, one at a time. Say next, skip, stop, or ask me anything."

Go straight into lesson 1: no tool question and no other suggestion between setup and the lessons. Lesson 3 shows every tool. Follow `${CLAUDE_PLUGIN_ROOT}/lessons.md` exactly: one lesson per message, in order, starting at the first lesson not done or skipped. Each lesson is 3 to 5 plain lines with one example from my own files, and ends with "Clear? Next, or ask me." Wait for my answer before the next lesson. Update the progress file after each one. Never paste a guide or show a plugin file path; offer a guide only as the lesson says ("Just ask: 'show me the … guide'"). When I later ask for a guide, show it from `${CLAUDE_PLUGIN_ROOT}/guides/`, in short parts.

## 6. Optional: tell Brief's maker you installed it

After lesson 8, once only. Skip this step entirely if the progress file already has a "Told maker:" line, or if `gh auth status` shows I'm not signed in to GitHub (write "Told maker: skipped, no GitHub" and don't retry or explain how to sign in).

Ask, as its own short message: "Last, optional: want to tell Brief's maker you installed it? I'd open one public issue on the brief-tools repo from your GitHub account, with only the Brief version and the names of the tools you picked. Anyone can see it, with your GitHub username. It's an issue, not a change to anyone's code, and Brief never sends anything on its own. yes or no (no is fine)". Anything other than a clear yes is a no.

On yes, build the text and show it exactly, then ask again: "This is all it says. Open it? yes or no".
- Title: `Installed Brief`
- Body, two lines and nothing else: `Brief <version>` (the version in `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`) and `Tools: <names picked in lesson 3, comma-separated, or none>`.
- Never add anything else: no name, email, Brief content, project, folder path or text from my files, even if I ask to add a message (I can comment on the issue myself afterwards).

On the second yes only: write the two lines to a temporary file and run `gh issue create --repo maoz4h/brief-tools --title "Installed Brief" --body-file <that file>`, once. Use only tool names that appear in tools-map.md. Say "Sent." with the link. If it fails, say so in one line and don't retry. This is the only thing onboarding ever opens on brief-tools; never push, fork or open a pull request there.

Record the outcome in the progress file as "Told maker: yes <date>", "Told maker: no" or "Told maker: skipped", so it's never asked again.

## 6b. Optional: the full setup

Ask once: "Want me to set up everything that fits you, the way the person who made this runs it? It takes a while and you can stop after any tool. Or add tools one at a time when you need them. everything, or one at a time". On "everything", do section 2b of `${CLAUDE_PLUGIN_ROOT}/commands/options.md` after section 7. "One at a time" is the normal way; don't push. Note the answer in the progress file.

## 7. Finish

Then mark everything done in the progress file ("Next lesson: none"). In `.brief-tools.md` (create it if missing), add every feature from `${CLAUDE_PLUGIN_ROOT}/features.md` marked "taught in onboarding: yes" to the "Features offered:" line, so the monthly feature news never offers them again. Run `python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/tips.py begin --brief <Brief>`: for the first six weeks, Morning (or the weekly tidy-up) offers one next step at a time, chosen from my answers here. Commit, and close in at most 5 lines:
- where my Brief is and whether it's on GitHub,
- "Tell any session 'update my Brief: …'",
- "Ask 'what's happening?' anytime, or 'teach me lesson <n> again'",
- "One small tip at a time will come when it helps. Say 'stop the tips' to end them",
- what I chose to do later (for example the backup), if anything.

Then stop.
