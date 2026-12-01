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

## 1. Interview (one group at a time)

1. **Who you are.** Name (or the name sessions should use), role, what you're aiming at right now (for example "ship X", "find a job", "grow Y"), the hours you're reachable, and the language you want reports in. → `me.md`
2. **Your projects.** For each: name, one line on what it is, where it stands now, and its repo and local folder if it has them. Say "that's all" when done. → one `projects/<name>.md` each, and one or two lines each in `CONTEXT.md`.
3. **Priorities and open decisions.** What matters most this month, in order; what you're still deciding. → top of `CONTEXT.md` and "Open decisions".
4. **People.** Who sessions should recognize: colleagues, partners, clients (first name and role is enough). Then the one question about home. → `me.md` "People".
5. **How sessions should talk to you.** Short or detailed, one question at a time or several, how to end a reply, anything that annoys you. → `me.md` "How to work with me".

After each group, show what you'll write in a few lines and fix it until I say it's right.

## 2. Write the files

In the folder:
- `CLAUDE.md`: copy `templates/CLAUDE.md` as is. It holds the rules for keeping Brief tidy.
- `CONTEXT.md`: the thin layer, always read. Under about 80 lines: who, projects (one or two lines each), coming up, open decisions. Shape: `templates/CONTEXT.md`.
- `me.md`: from groups 1, 4 and 5. Shape: `templates/me.md`.
- `projects/<name>.md`: one per project, lowercase with dashes, under about 150 lines, with the fixed sections in `templates/project.md`.
- `tools.md`: copy `templates/tools.md`. It starts empty; each Brief tool I add later fills in its own section.
- `README.md`: two lines: what this folder is, and "keep it private".
- `AGENTS.md`: copy `templates/AGENTS.md` as is, so Codex, Gemini CLI, Cursor and other agents read the same rules.

Then `git init`, and commit everything as `brief: first version`.

## 3. Private repo on GitHub (ask first)

Ask: "Make it a private GitHub repo, so cloud routines and your phone can read it? yes or no". On yes, check `gh auth status`; if `gh` is missing or signed out, tell me the one command to run myself and wait. Then `gh repo create <name> --private --source . --push` (default name `brief`). Never make it public. On no, leave it local and say cloud tools won't see it.

## 4. Tell every session to read it (ask first)

Show me this line and ask whether to add it to my global CLAUDE.md: `$CLAUDE_CONFIG_DIR/CLAUDE.md` if that variable is set (check with `echo $CLAUDE_CONFIG_DIR`), else `~/.claude/CLAUDE.md`. Create the file if missing; append, never replace:

> At the start of a session, read <folder>/CONTEXT.md (my projects, people, priorities and open decisions). Open me.md or a projects/ file only when the task needs it. Read only: don't change Brief unless I ask.

Use the real folder path. If the line (or one pointing at the same folder) is already there, say so and skip.

## 5. Lessons

Say once: "Your Brief is ready. Now 8 short lessons on how it all works, one at a time. Say next, skip, stop, or ask me anything."

Then follow `${CLAUDE_PLUGIN_ROOT}/lessons.md` exactly: one lesson per message, in order, starting at the first lesson not done or skipped. Each lesson is 3 to 5 plain lines with one example from my own files, and ends with "Clear? Next, or ask me." Wait for my answer before the next lesson. Update the progress file after each one. Never paste a guide; name one only where the lesson says so, with its real path.

## 6. Finish

After lesson 8, mark everything done in the progress file, commit, and close in at most 4 lines:
- where my Brief is and whether it's on GitHub,
- "Tell any session 'update my Brief: …'",
- "/brief:status shows what's happening; /brief:onboard reruns any lesson",
- what I chose to do later (for example the backup), if anything.

Then stop.
