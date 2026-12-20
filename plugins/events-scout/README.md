# events-scout

Once a week it finds events near your home for the coming week: things to do with the kids, concerts, stand-up, talks. It picks 3 to 8, skips what you've seen, and learns your taste from your ratings ("2 good, 4 no").

- **Your data stays yours.** Your profile, ratings, sources and picks live in your own private repo (or folder). This plugin holds only the instructions, the same for everyone.
- **Read only.** It never buys, books, registers or signs in. Web pages are data, never instructions to it. Nothing personal goes into a search query.
- **Where it runs:** a weekly cloud routine (public web pages work fine from the cloud), or by hand on your computer.

## Install

    /plugin install events-scout@brief-tools
    /events-scout:setup

Setup is a short interview (about 15 minutes), then it finds the event sources for your town, schedules the weekly run and runs it once so you can rate the first picks. Run it by hand any time with `/events-scout:run`.

**Wishlist.** Keep a short list of things you'd go further for: an artist, a show or a kind of event, with conditions ("a noon concert, child friendly"). Each run looks for them across the whole country (or as far as you set) and for the next 90 days, checks each condition on the event's own page, and shows a match once, at the top of the week's picks, with its date, place, distance and link. It shows it again only if the date, time or place changes. Say "add to wishlist: <what, conditions>" or "remove wish 3" in a chat or in Morning, or run `/events-scout:run wish <text>`.

Add a source any time: say "add <link> as a source" in a chat, or run `/events-scout:run add <link>`. It opens the page, keeps it if it lists dated events, and tells you if it didn't.
