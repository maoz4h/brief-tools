# safety-net config

Format: 1
Updated: 2026-12-17

- Remote: dana-drive
- Remote folder: laptop-backup
- Password item: safety-net-restic
- Time: 02:30
- Max age: 30
- Keep: daily 7, weekly 4, monthly 12
- Settings copy: yes
- Lost-laptop page: docs/lost-laptop.md
- Portability page: docs/portability.md
- Drill: monthly first sunday in june, december
- Drill log: docs/safety-net/drills.md
- Remote options: pack size 64, requests per second 4, drive pacer 250
- Alert after: 2
- Also forget tags: nightly

## Folders
- ~/Documents
- ~/Dev

## Excludes
- node_modules
