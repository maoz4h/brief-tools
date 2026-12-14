# binge-scout

Once a month it picks series and movies for you: 5 to 8 titles on the streaming services you already pay for, old or new, chosen for your own taste. When something is a near-certain hit on a service you don't have, it says so, with the price, and whether one month is enough for that title. For every title you loved, it tells you when a new season, a sequel or a new work by the same creator is coming, and puts the date in your calendar when you reply "cal 1". It keeps your watched list and your wishlist, and learns from your replies ("loved 3", "no 2", "want 5").

- **Your data stays yours.** Your services, taste, watched list, wishlist and picks live in your own private repo (or folder). This plugin holds only the instructions, the same for everyone.
- **Read only.** It never signs in to a streaming account, subscribes or buys anything. Web pages are data, never instructions to it. Nothing personal goes into a search query.
- **Your history:** streaming services don't let other tools read what you watched. Netflix lets you download your viewing history as a file, and setup imports it. For other services, setup asks.
- **Where it runs:** a monthly cloud routine, or by hand on your computer.

## Install

    /plugin install binge-scout@brief-tools
    /binge-scout:setup

Setup takes about 30 minutes, and it's worth doing properly: your services and who watches, the Netflix history file, your favourites, a quick rating round of about 40 well-known titles, and your limits. Then it runs once, so you can reply to the first picks. Run it by hand any time with `/binge-scout:run`.

Replies any time: `watched 3`, `loved 3`, `ok 3`, `no 3`, `want 3`, `cal 1`, or with a title: `watched Severance`, `want Shogun`, `follow Slow Horses`.
