# What's new in inbox-zero

Newest first. The first line under each date is what Morning shows after an update, so keep it to one plain sentence.

## 2026-12-26 (0.3.2)
With hq and the Brief copy on, you now hear when that copy still runs an older script after an update.

## 2026-12-23 (0.3.1)
New: `/inbox-zero:remove` turns inbox-zero off and tells you what stays. It deletes nothing.

## 2026-12-21 (0.3.0)
With the hq plugin, you now hear when inbox-zero stops running or its guard check flags a push.
- Optional: `Gap check: yes` makes Morning look for mail from people that the last run missed. It reads only the sender, subject and date.
- Optional: `Brief copy`, so the cloud run gets a copy of four Brief files instead of your Brief repo. Run `/inbox-zero:update` first (the guard workflow changed), then ask for it in `/inbox-zero:setup`. A change to the copy made by anything but the copy script is put back, and with hq you hear about it once.

## 2026-12-17 (0.2.2)
In Morning, you can see every follow-up, the ones still waiting too, with `- Inbox follow-ups: all` in your Morning settings.
- Nothing to do unless you want them all.

## 2026-12-17
In Morning, follow-ups show whether your memory file's heading is "Follow-up" or "Follow Up", items without a Gmail link get a search link or say they have none, and your Morning's "Leave out" words are honored.
- Nothing to do.

## 2026-12-16
inbox-zero now shows up in your Morning when you have the morning plugin: what needs you and which follow-ups to nudge, from its memory file, read only.
- Nothing to do: install the morning plugin (`/plugin install morning@brief-tools`) and it finds this section by itself.
