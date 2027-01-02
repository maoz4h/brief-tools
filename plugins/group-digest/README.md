# group-digest

Your kids' WhatsApp groups, summed up. Mac only.

- **What matters, in a few lines.** Dates, events, what to bring or wear, payments, forms and schedule changes from the kindergarten and class groups, merged across groups, in your language. Thanks, stickers and chit-chat are skipped, and it learns which notices you find irrelevant.
- **Calendar only on your yes.** Dated items and the evening-before reminders from a teacher's weekly schedule PDF go to the calendar you pick after you say which. When a newer message changes a day that already has a reminder, it offers to update that reminder (quietly, nobody notified), never a second one. One optional exception: with `Weekly plan: add`, the weekly plan's reminders go in without asking, and only when every day passes every check. One doubt and it asks.
- **What to wear tomorrow.** Optional, off until you turn it on. Each evening, one reminder per child: what the plan asks for first, then advice from the day's activities (gardening: no white shoes; PE: sports shoes) and from a fresh forecast for the hours they're out. Only the town's coordinates go to the forecast service (Open-Meteo). No forecast? It says so.
- **Your children's photos.** Face matching runs only on your Mac, against reference photos of your own children that you give it. Sure, in-focus matches can go to your own Google Photos album; a review page in your own browser lets you check them first. Photos never go to any model.
- **Two ways in.** Drop an exported chat (.zip), or let it read up to 10 groups each night in WhatsApp Web on your Mac. The reader can't type or send: it stops and pauses at the first WhatsApp warning, and never relinks on its own.
- **Two kinds of group.** A kids' group is `mode: photos and notices`: its notices are read and its photos matched. A town or events group is `mode: notices`: text only, nothing downloaded. (`mode: photos` is the old name of the first and still works.)
- **The kindergarten's board.** If albums and notices go up on a web board (Padlet boards are supported), `/group-digest:board` reads it as text, never as a screenshot. A daily check is optional.
- **Morning.** New notices and uploads wait on your Mac and show up in your Morning; your Brief only ever gets a count.

Everything about you lives in two private places: `config/group-digest.md` in your Brief (groups, which child, albums, calendar, times) and your data folder on the Mac (default `~/.local/share/brief-group-digest`: reference faces, state, the WhatsApp Web profile). The scripts refuse a data folder inside the plugin, outside your home folder, in a cloud-synced folder, or one that already holds other things. Setup asks where your matched photos should live: uploaded to Google Photos and then deleted from the Mac after 12 hours, kept in a folder on your Mac (default `~/Pictures/group-digest`), or both; without an answer nothing is ever deleted.

The risk to know: WhatsApp may treat a linked WhatsApp Web session that reads on its own as automation. Exports work without it.

Install: `/plugin install group-digest@brief-tools`, then `/group-digest:setup`. Needs the `brief` plugin and `uv` (`brew install uv`). Best with `morning` and `hq`.
Turn off: `/group-digest:remove` (keeps your config and your data folder).

Face models: YuNet and SFace from the OpenCV Zoo (Apache 2.0), downloaded by setup and checked against pinned hashes; they are not stored in this repo.
