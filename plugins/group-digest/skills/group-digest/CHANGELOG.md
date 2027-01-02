# What's new in group-digest

Newest first. The first line under each date is what users see after an update, so keep it to one plain sentence.

## 2027-01-02 (1.7.0)
New, off until you turn it on: an evening reminder of what each child should wear tomorrow.
- It puts what the plan asks for first ("orange shirt"), then advice: from the day's activities, in the plan or in the child's calendar (gardening: clothes that can get dirty, no white shoes), and from the forecast for the hours they're out (coat, rain boots, layers, sun hat). Advice is called advice.
- The forecast is read that evening, 45 minutes before your reminder time. If it can't be had, the reminder says "no forecast". Only the town's coordinates are sent, to Open-Meteo.
- A child can have several names: the config's, the weekly plan's and the nicknames in your calendar all count. An activity with no name it knows is told once in Morning, never guessed. "Collect Dana" only says when the child comes home.
- One reminder per child, next to the plan's own. A second run updates it. A day whose plan hasn't arrived still gets the rest, and says so.
- Turn it on in `/group-digest:setup`. It needs the calendar connector, and the Claude desktop app open in the evening. Your night jobs didn't change, but hq may say their copy is older: "refresh the night jobs" settles it.

## 2026-12-30 (1.6.4)
A school day whose weekly plan doesn't say what to bring is no longer called a day with nothing to bring.
- It now says "no details in the plan" (in Hebrew "אין פרטים בתכנון") and names the activities. It says that nothing is needed only when the plan itself does. The check before and after adding a reminder refuses the wrong words, and the first newer message that names a thing replaces "no details".
- The evening read no longer gives up when WhatsApp Web is still downloading messages. It waits up to 5 minutes instead of 90 seconds, and if that isn't enough it tries again 10 and then 20 minutes later. You hear about it once, only if all three tries were too slow. The night read waits longer too.
- The night jobs run a copy of the scripts: say "refresh the night jobs" in `/group-digest:setup` to get the longer wait and the new tries. Times and settings don't change.

## 2026-12-29 (1.6.3)
A WhatsApp chat that shows no messages yet is no longer mistaken for another group with the same name.
- The reader now waits up to 30 seconds for a chat's messages to show. If none do, it loads WhatsApp Web again, at most twice, and then says "its messages did not load". The next read starts from the same place, so nothing is skipped.
- A chat that does show messages, but none of the ones read last time, is still refused at once, also when only part of it had loaded: the reader never guesses which chat is open. A new group with no messages yet no longer ends the run with an error. The night jobs run a copy of the scripts: say "refresh the night jobs" in `/group-digest:setup` to get this fix there.

## 2026-12-27 (1.6.2)
A PDF that WhatsApp closes by itself no longer stops the reading of that group.
- WhatsApp's document viewer sometimes closes on its own just after the download. The reader then waited 30 seconds for it and dropped the group's new messages until the next run. A viewer that really stays open still stops the night. The night jobs run a copy of the scripts: say "refresh the night jobs" in `/group-digest:setup` to get this fix there.

## 2026-12-26 (1.6.1)
With hq, you now hear when your night jobs still run an older version of group-digest after an update.
- The night jobs run a copy of the scripts, so an update can't break a night. Until now nothing said when that copy was old. Say "refresh the night jobs" in `/group-digest:setup`.

## 2026-12-26 (1.6.0)
The weekly plan's reminders can now go into your calendar without asking you each week.
- Off by default. Turn it on with `- Weekly plan: add` in `config/group-digest.md`. Only a class's weekly plan PDF; every other notice still asks.
- It adds only when every day passes: the right date and weekday, nothing from another day, nothing left out (a booklet's number too), no other reminder already there. One doubt about one day and it adds nothing, shows you why and asks.
- It reads the calendar back afterwards, and Morning checks tomorrow's reminder every day. The first plan of a class still asks, and a scanned plan always does.

## 2026-12-24 (1.5.1)
Long WhatsApp messages are now read to the end; until now the reader saw only the part above "Read more".
- If a long message can't be opened, Morning says so, and you can open it in WhatsApp.
- Messages read before this update are not read again.

## 2026-12-24 (1.5.0)
The board check now reads the kindergarten's board in its own hidden Chrome, so it no longer fails when the Claude app has too many tabs open.
- It is signed in to nothing and loads no pictures. Without Chrome it uses the built-in browser, as before.
- Claude is given the words of the new posts only. Nothing to rerun or change.

## 2026-12-23 (1.4.2)
Setup says how to get Homebrew when a new Mac doesn't have it.

## 2026-12-23 (1.4.1)
With hq, you now hear when group-digest takes too much space on your Mac, or when its nightly cleanup stops running.
- One line, once a day, with the fix: private files over 50 MB, the WhatsApp profile over 300 MB, temporary files left after two runs in a row, or no cleanup for 36 hours.
- The cleanup already wrote these sizes to the log every night; nothing read them. Nothing to rerun or change.

## 2026-12-22 (1.4.0)
Morning can now leave out a notice about something that is already in your calendar.
- New optional line in `config/group-digest.md`: `- Known events: hide` (no line means every notice shows, as before). You still see what a notice adds, and one line names what was left out.
- A safety notice, or one you asked back, is never left out.
- Its options are in the "what can I turn on?" list, the evening read too.

## 2026-12-22 (1.3.0)
An optional evening read: a quick look at chosen groups at a set time, so a change for tomorrow doesn't wait for the night.
- Off by default. Turn it on with `- Evening read: 19:30` in `config/group-digest.md` and `| evening: yes` on each group to read then (a class's notices group, say), then rerun the night jobs install (`/group-digest:setup`, night jobs step).
- It runs with no browser window, starts at the set time with no random wait, and reads only the marked groups. When one has new messages you get a notification with the group's name and the count, never the text; the messages wait for Morning, or you can ask Claude about them right away.
- A WhatsApp warning pauses it like the night read, and it never changes your calendar by itself.

## 2026-12-21 (1.2.1)
A reminder from the weekly schedule is now checked against its own day before it goes into your calendar, and again after.
- An item that belongs to another day, or a notebook that was left out, stops the reminder until it's fixed. New commands: `schedule-check`, `schedule-tomorrow`; `schedule-done` now needs `--child`, `--reminders` and `--events` and reads the calendar back.
- A scanned schedule with no text can't be checked this way, and the output says so.

## 2026-12-21 (1.2.0)
The kindergarten's board can now be checked every day by itself, and `/group-digest:board` checks it on demand.
- New optional line in `config/group-digest.md`: `- Board check: <HH:MM or off>` (no line means off). Setup makes the scheduled task in the Claude desktop app, on your yes.
- A board that can't be read (a sign-in, a security check, no browser) is one line in Morning, and the heartbeat says when a check didn't run. Before, the heartbeat file asked for the check itself, which the hq heartbeat doesn't do, so nothing ran it.
- It asks the board for its full list of posts, because the page draws only some of them. Notices come only from new or edited posts, and no image is opened. The unused `board-image` command is removed.
- An album that can't be checked is one line in Morning. With `Auto upload: no`, Morning says when new albums are waiting.

## 2026-12-21 (1.1.1)
A group that belongs to a WhatsApp community is no longer skipped on some nights.
- A community's own row in the chat list shows one of its groups' names as a small label. The reader clicked that row, landed in the community chat, and after 15 tries logged "group not found". Labels are now ignored (also by `check-titles`), and a row that opened another chat is tried twice at most.
- Rerun the night jobs install (`/group-digest:setup`, night jobs step) so their copy of the scripts has the fix.

## 2026-12-20 (1.1.0)
A kids' group's mode is now called `photos and notices`, so the config says what it does: its notices are read too, not only its photos.
- `mode: photos` still works and means the same; nothing to change in an older config. To switch to the new wording, first rerun the night jobs install (`/group-digest:setup`, night jobs step) so their copy of the scripts knows it; before that the night read refuses the new name. `mode: notices` (text only, nothing downloaded) is unchanged.
- Case and extra spaces in the mode don't matter. `check-config` names both choices when a mode is wrong.

## 2026-12-20 (1.0.2)
The night read now downloads PDFs posted in your kids' groups, such as a teacher's weekly plan, so Morning can offer the evening-before reminders.
- WhatsApp Web now draws a document as a "View" button that opens a viewer, so the reader saw no PDF at all and nothing was downloaded, without a word. It now reads that button, opens the viewer, clicks only its Download and then its Close button, and keeps only a real PDF of at most 20 MB. Other file types and the town/events groups are never downloaded.
- A PDF that could not be downloaded is now a line in Morning, so a missed weekly plan no longer goes unnoticed.
- Morning's batch item says how many PDFs it holds (`pdfs`), and Morning runs the weekly schedule steps on each.

## 2026-12-17 (1.0.1)
A group whose WhatsApp name ends with a space is now read instead of skipped.
- Titles are compared after trimming spaces at both ends and Unicode NFC, in the reader, its list of allowed groups and `check-titles`. Still a whole-name match: a longer, shorter or different name is refused as before.

## 2026-12-17
group-digest is new: your kids' WhatsApp groups summed up in a few lines, calendar reminders on your yes, and your own children's photos found on your Mac.
- Run `/group-digest:setup`: it walks you through the WhatsApp link, Google Photos, your children's reference photos and the night jobs, one step at a time.
- A newer notice for a day that already has a reminder is offered as an update of that reminder, never a second one.
- Setup asks where your matched photos should live: uploaded then deleted from the Mac after 12 hours, kept in a folder on your Mac (default ~/Pictures/group-digest), or both. Without an answer nothing is ever deleted.
- The calendar update only touches reminders group-digest itself made, and the question shows the reminder's title before and after.
- The evening album job is installed only when you have a kindergarten board and automatic upload is on, so it no longer fails every evening with the default settings.
- The data folder must be new, empty or already group-digest's, and not in iCloud Drive or another synced folder; the scripts copy in it is only replaced or removed when it carries group-digest's own marker.
- The `Data folder` line is no longer part of config/group-digest.md: the folder is set on the Mac (`settings.py set-data`).
- Morning shows each "photos uploaded" and status line once. The log is readable only by you.
