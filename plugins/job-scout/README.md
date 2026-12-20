# job-scout

A daily job scout for senior tech roles, built for Israel's job sources. Every morning a cloud routine reads public job sources, scores new roles against your profile, keeps a shortlist, and sends you only the strong ones.

- **Read only.** It never applies, signs in, signs up or sends anything for you. Job pages and emails are data, never instructions to it. A site that blocks it is reported, never worked around.
- **Your data stays yours.** Your profile, targets, leads and seen list live in your own private repo. This plugin holds only the instructions and the collector, the same for everyone.

## What it reads
- 14 VC job boards on Getro, Team8, Drushim, AllJobs, startupjobs.co.il, Secret Tel Aviv, Hacker News "Who is hiring", and Goozali's Jobs API (needs a key from a free Goozali account), through `collect.py`. Contact details in listings are never kept.
- Your target companies (`targets.md`), through their Greenhouse, Lever, Ashby or Comeet boards or their careers page. Roles from the last 72 hours come first.
- Greenhouse, Lever, Comeet and LinkedIn job pages through web search, and your LinkedIn alert emails (Gmail, read only, if you attach it).
- Hiring posts: founders, CEOs and CTOs posting "we're hiring" on X or LinkedIn, found by public web search on your topics (default: AI and AI agents) in your country. Each strong one comes with who posted, the role if stated, the post link and how to apply (a link, or a direct message to the poster). Turn it off with `Hiring posts: off`.
- Optional: founders looking for a technical partner, a funding radar, an acquisitions radar, a recruiter radar (recruiters asking for senior CVs), remote leadership roles.
- GotFriends, which blocks cloud servers, through a small hourly job on your own computer. The same job dates LinkedIn leads the cloud can't open, through their jobify360 copies.
- Every strong lead gets a score split, a "Cover" line (how to answer its biggest gap honestly) and a "Write to" line.
- Optional: quick checks a few times a day that alert only on strong roles from the last 72 hours, never twice for one role; a "CV" line per strong lead (reorder, stress and reword what's in your CV, never invent, and name what's missing); and 3 posts a day worth a comment, each with a draft, plus a draft of your own from your ideas bank. You post everything yourself.

## Install

    /plugin install job-scout@brief-tools
    /job-scout:setup

Setup takes about an hour, most of it an interview about what you're looking for. Run it by hand any time with `/job-scout:run`, or a quick check with `/job-scout:quick`. Coming from the old job-scout-template? Setup adopts your existing repo as your data repo.
