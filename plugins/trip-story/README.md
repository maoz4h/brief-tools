# trip-story

Back from a trip? Give Claude the dates and what your phone already has. You get something to send to friends and something to print.

**In:** a Google Timeline export, a shared Google Photos album (or a folder of photos), or both. One is enough. With both it knows where you were and what you did there.

**Out:**
- a page with the trip by day, a route map, and a link for every stop
- a WhatsApp message in your words
- one Google Maps link that opens all the stops, to save or share
- a photo album in the exact sizes [Lupa](https://www.lupa.co.il) prints (Israel)

## How it goes
1. It cuts your dates out of the Timeline, on your computer.
2. It checks each stop: the place's own site, opening hours, what's next door, what was on that day, when your photos were taken.
3. It asks about the rest, one card at a time, 12 at most.
4. It makes what you picked. Change anything in words: "less text", "one big photo on 3", "drop 9".

## Your privacy
- Your home, the roads to and from it, and everything outside your dates are removed before anything else reads the file. If it can't tell where home is, it stops and asks.
- Every photo it saves is a clean copy with no location in it.
- Trips stay in a folder on your computer. It refuses to keep one inside a git repository.
- What Claude looks at (stops, and photos you allow) goes to Claude, like any chat. It asks about children in the photos before opening any.
- It never sends, posts, orders or pays.

## What it needs
A Mac, and Google Chrome for the album. Timeline has no automatic export, so you make one on the phone each time; an Android phone's file works, an iPhone's doesn't yet. A very long shared album may come in only partly; then download it and give the folder.

The album's files have the sizes Lupa publishes, but uploading them hasn't been tried yet. Look at Lupa's preview before you order.

## Install
`/plugin install trip-story@brief-tools`, then `/trip-story:setup`. Start with `/trip-story:new`. To stop: `/trip-story:remove`.
