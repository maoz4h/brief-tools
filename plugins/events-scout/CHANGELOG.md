# What's new in events-scout

Newest first. The first line under each date is what Morning shows after an update, so keep it to one plain sentence.

## 2026-12-23 (0.5.1)
New: `/events-scout:remove` turns events-scout off and tells you what stays. It deletes nothing.

## 2026-12-21 (0.5.0)
events-scout can now also read one local events newsletter you get by email, and adds what fits you to the week's picks.
- Optional: name it on the `Also read:` line of your `config.md`. It needs the morning plugin and an email connector. When it arrives late, it shows on the day it lands.

## 2026-12-20
events-scout now keeps a wishlist: name an artist, a show or a kind of event you'd go further for, with conditions like "noon" or "child friendly", and each week it searches the whole country for it and shows a match once.
- Add one: say "add to wishlist: <what, conditions>" in a chat or in Morning, or run `/events-scout:run wish <text>`. "remove wish 3" takes one off.
- Optional, in your `config.md`: `Wishlist reach:` (default the whole country) and `Wishlist window:` (default 90 days).
- A cloud run fetches the new `wishlist.py` next to `RUN.md` by itself; nothing to change in your routine.

## 2026-12-16
events-scout now shows up in your Morning when you have the morning plugin: the week's picks on your weekly day, each with its link, and you can rate them right there.
- Nothing to do: install the morning plugin (`/plugin install morning@brief-tools`) and it finds this section by itself.
