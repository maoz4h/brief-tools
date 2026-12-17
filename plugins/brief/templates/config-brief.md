# brief config

Format: 2
Updated: YYYY-MM-DD

Settings for the Brief plugin. This file lives only in your own private Brief, at config/brief.md. /brief:setup writes it; run it again to change an answer. Never put a password, key or token here.

- Channel: stable
- Runs by default: ask
- Brief inbox: none
- Inbox folder: inbox
- Outbox folder: outbox
- Learn: off
- Learn runs: ask
- Learn log: log.md

## What each setting means
- Channel: stable (dated releases) or main (every change the day it lands).
- Runs by default: mac, cloud or ask. Where a tool runs when it can run in either place.
- Brief inbox: the private repo tools send what they learned to (owner/repo, or just the repo's name when it sits next to your Brief), or none.
- Inbox folder: the folder in that repo the update files go in.
- Outbox folder: the folder in your Brief where a cloud chat leaves its one notes file (guides/cloud-outbox.md), or none.
- Learn: when brief-learn runs, as HH:MM times in your own time zone (07:30, 20:30), or off.
- Learn runs: cloud (a routine, runs while your computer sleeps), mac (a scheduled task on this computer), or ask.
- Learn log: the file in your Brief that gets brief-learn's run lines.
