# newsletter

A weekly personal newsletter. It reads your Brief (your projects, priorities and interests), searches the past week, filters out hype the way worth-it does, and writes 3 to 6 items that would change something for you, each with ideas for your own work and how to use it. It learns from your ratings ("2 good, 4 not interesting").

- **Your data stays yours.** Your issues, ratings and settings live in your own private repo (or folder). This plugin holds only the instructions, the same for everyone. It reads your Brief and never writes to it.
- **Private searches.** It searches with topic words only, never names, family details or anything personal from your Brief.
- **Where it runs:** a weekly cloud routine (web search works fine from the cloud), or by hand on your computer.

## Install

    /plugin install newsletter@brief-tools
    /newsletter:setup

Setup takes about 10 minutes: where your Brief is, when you want it, then a first issue to rate. Write one by hand any time with `/newsletter:run`. Works best with the Brief plugin; without a Brief, you give it a list of topics.
