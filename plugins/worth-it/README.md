# worth-it

Paste a link to an Instagram reel, a TikTok, a YouTube video, an X post or a LinkedIn post, and Claude tells you in a few lines whether it deserves your time. You get a verdict (**Focus**, **Later** or **Skip**), a check of the idea itself (with the real source, so you never need to "comment X and I'll DM you"), ideas for your own work, and how to do it.

How it works: it downloads the video, transcribes it on your own computer with [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (any language), and pulls up to 16 frames. Claude reads the transcript, looks at the frames, checks the claims against the original source, and relates it to your Brief: your projects, priorities and tools. The video and audio are deleted afterwards.

An X post with no video is read as text: first from X itself, with no sign-in. When X cuts a long post, Claude opens the page in your browser; in a session with no browser (your phone, the cloud) it gets the full text from [FxEmbed](https://github.com/FxEmbed/FxEmbed), a public service X doesn't run. It gets the post's number, nothing about you.

## Install

    /plugin install worth-it@brief-tools
    /worth-it:setup

Setup reads your Brief, asks only what it doesn't already know (one question at a time), picks where your log and to-do live (a private repo of your own, or a folder on this computer), and judges a first link with you. Run it again any time to change your answers. `/worth-it:remove` turns it off and keeps your data.

No Brief? worth-it still works: it asks a few questions about you instead, and its ideas can't name your projects. `/brief:onboard` sets a Brief up.

The first link takes a few minutes: it installs yt-dlp, ffmpeg and whisper.cpp (with brew on a Mac) and downloads a 550 MB speech model, once.

## What it keeps, and where

- **Your settings:** `config/worth-it.md` in your private Brief.
- **Your data:** `log.md` (every link and verdict), `lessons.md` (your corrections, which it reads before every verdict), `todo.md` (the steps from every Focus and Later verdict), `asked.md` (questions it asked you). In your own data folder or private repo, never in this plugin. Updates never touch them.
- **Nothing of yours is uploaded**, except a one-line note to your own Brief inbox when a post touches one of your projects (you approve it there; turn it off in setup).

**Starting a new project?** It looks back through the links you sent, Skips included, and shows up to 3 that fit the new project, once. Say "recall for <project>" any time.

## Use

- Paste a link, with or without "worth it?". Several at once work too.
- Disagree with a verdict ("too harsh", "Focus, not Later") and it saves a rule for next time.
- "What's open?" lists your to-do; "done <name>" ticks one off; "weekly review" any time. Once a week the next verdict also lists open items, unless Morning already shows them.
- Phone: setup can put worth-it in your private data repo, so a Claude Code session on your phone uses the same log.

## Coming from maoz4h/worth-it-skill?

Nothing to do. That marketplace now installs this same plugin, so updates keep coming, and your profile, lessons, log and to-do stay in the same data folder. To switch to brief-tools, install from here; on its first run worth-it finds your old data and copies it over (it never deletes the old copy).

## Limits

- Instagram and others sometimes block downloads from servers or ask for a sign-in. On a Mac the script falls back to your browser's cookies, read locally and offered only to the big social sites. Otherwise Claude reads the page text or asks for a screenshot.
- X text posts: a poll, and a picture in the post, aren't read. FxEmbed can be down or change; then Claude judges from what X gave and says it was cut, or asks for a screenshot.
- Claude reads the transcript and frames; it doesn't watch the video.
- Personal use: it runs yt-dlp on your own computer to look at posts you chose. Downloading from these platforms may be against their terms, so use it only for your own viewing. It never posts, likes, follows or shares anything.
