# Where things run, and why

Reference for lesson 3 of `/brief:onboard`. Every Brief tool runs in one of three places.

| Place | Runs when | Good | Bad |
|---|---|---|---|
| A session job (inside an open chat on your computer) | while that chat is open and the computer is awake | your internet, your browser sign-ins, your files | stops when the chat closes; such jobs expire after a while, so restarting them should be one sentence kept in a file |
| A scheduled task on your computer | on schedule, while the computer is awake | survives closing the chat; your internet and sign-ins | misses runs while asleep; set it to run without permission prompts, or it stalls on a question nobody sees |
| A cloud routine | on schedule, always, even while your computer sleeps | reliable timing; nothing to keep awake | runs from a data center that many sites block; sees only the repos and connectors you attach |

## Rule of thumb
- Public sites that don't block, and connectors like Gmail (read-only): **cloud**.
- Sites that block data centers (Instagram, TikTok, LinkedIn, some job boards) or need your sign-in: **your computer**.
- Something that must run every day without fail: **cloud**, plus a fallback for any blocked source.

## Patterns that help
- **Copy from the computer, read in the cloud.** When one source blocks the cloud, a small job on your computer fetches it and pushes a file to the tool's repo; the cloud run uses that file if it's fresh (say, under 36 hours) and says so when it's older.
- **Never work around a block.** No captcha solving, hidden-token tricks or login scraping. The tool reports the block and moves on.
- **Catch up after sleep.** A tool that runs on your computer keeps the date of its last run in a file and covers everything since then, so a sleeping laptop loses nothing.
- **Personal data on public pages isn't kept.** A tool keeps what it needs (a job, an event) and drops contact details it happens to see.

## Examples
| Tool | Runs | Why | If you move it |
|---|---|---|---|
| worth-it | your computer, on demand | Instagram, TikTok and LinkedIn block the cloud; the video is transcribed locally | in the cloud it often gets only the caption, so verdicts are weaker |
| a daily job scout | cloud routine, plus a computer job for any blocked board | most boards are public | all on the computer: no scout on days it sleeps at run time |
| a mail and calendar adviser | cloud routine with read-only connectors | runs while you sleep | on the computer: misses runs while it's asleep |

## Moving a tool
Ask your main chat "move <tool> to the cloud" (or "to my computer"). It should show you the trade-offs above for that tool before changing anything.
