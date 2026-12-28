# What's new in Morning

Newest first. The first line under each date is what users see after an update, so keep it to one plain sentence.

## 2026-12-28 (1.5.1)
Your answers on Morning's cards are no longer lost when you write in the chat before you finish them.
- Nothing to do. Answers are kept in the app's own storage on your computer: the buttons and options you chose and what you typed, never a card's title, details or links. If the app gives no storage, a line under the card says so.
- New: "Send so far" sends only the cards you've answered; the rest keep waiting. Still format 1.

## 2026-12-23 (1.5.0)
If you turned on the Brief plugin's strip of open questions, Morning's cards now open in its panel beside the chat.
- Nothing to do. Without the strip, cards come as before. In the panel, a typed reply takes the place of a button's answer; it isn't added to it. Still format 1.

## 2026-12-22 (1.4.1)
On a card where you tick options, a ticked option now shows a check mark and a highlight, and the Add button counts how many you picked.
- Nothing to do. Still format 1.

## 2026-12-22 (1.4.0)
An item that came in another language, like a group's notice or a town event, can now stay in that language in Morning, with its card running in that language's direction.
- Optional: add `- Card language: source` to `config/morning.md`. Without it nothing changes. Still format 1.

## 2026-12-21 (1.3.2)
Morning's cards no longer come up as an empty frame in the desktop app.
- Nothing to do. Still format 1.

## 2026-12-20 (1.3.1)
A reminder that starts with a weekday and a date ("- Mon 2027-03-08: remind me ...") now comes due on that date.
- Nothing to do. Still format 1.

## 2026-12-20 (1.3.0)
Every Morning card now has a reply box: type your own answer instead of pressing a button, or add a note to the button you press.
- Nothing to do. Still format 1.

## 2026-12-20 (1.2.0)
In the desktop app, Morning can now come as cards you answer one at a time, most urgent first, with links, a progress bar and one "Send answers" button.
- Nothing to do: it's on by default where the app can draw it and you asked for Morning yourself; scheduled runs, the terminal, cloud and the phone keep the numbered message. Add `- Cards: off` to `config/morning.md` to always get the message. Still format 1.

## 2026-12-17 (1.1.2)
A reminder written as "<date> ... in that Morning, remind me" now comes due on that date, a tool's second update on the same day still shows once, and you can choose to see every inbox follow-up in Morning.
- Optional: add `- Inbox follow-ups: all` to `config/morning.md` to see follow-ups marked waiting too (default: only those to nudge or answered). Still format 1.

## 2026-12-17 (1.1.1)
The "Brief updated without you" count now covers only the time since your last Morning, also on your first one.

## 2026-12-17
Morning now shows your dated reminders and queue items, puts urgent things first, counts what shipped since the last Morning to the minute, and shows each update line only once.
- New optional settings in `config/morning.md` (your file still works without them): `Leave out` words no section shows, a `Push log` and `Log` file, `Reminders from` files, a `State` path, and a `Waiting PR` that goes first once it has waited a few days. A local section can say `- First: yes` or `- Filters: <tool>`. Run `/morning:setup` to add any of them.

## 2026-12-16
Morning is now a plugin: one daily message where every installed Brief tool brings its own section.
- Run `/morning:setup` to pick the time, the order and anything of your own to add.
