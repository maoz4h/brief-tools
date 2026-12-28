# What's new in job-scout

Newest first. The first line under each date is what Morning shows after an update, so keep it to one plain sentence.

## 2026-12-28 (0.7.4)
The daily run no longer tells you a job source is broken when it was read fine that morning.
- `collect.py` now notes which sources failed in this run, and the check before saving compares the day's `Steps` and `Collect` lines with it. A failure copied from the day before is named and taken out, and one that was left out is added.
- The "broken for <n> days" text waits until those lines are right.

## 2026-12-27 (0.7.3)
The daily run can no longer skip a search you turned on without saying why: a check before it saves names what's missing, and the run goes back and does it.
- `collect.py --check-steps <date>` reads `config.md` and the day's `Steps` line in `seen.md`. A step that is on needs a count or what stopped it; "not run", "no budget" and "no new signals" don't pass.
- The same check counts how many daily runs in a row a source has failed, so "broken: <source> <n> days" goes up each day. Before, the run counted by eye and the number could go down.
- Application confirmations and posts worth a comment are now in the `Steps` line too, so a day without them shows.
- If your daily routine's prompt lists the files it may write, check that it names `posts.md` and `ideas.md` (posts on) and `headhunters.md` (recruiter radar on). Without them the run can't save those.

## 2026-12-23 (0.7.2)
New: `/job-scout:remove` turns job-scout off and tells you what stays. It deletes nothing.

## 2026-12-22 (0.7.1)
The fetch from your computer no longer commits when your data repo is on another branch, where the morning run would never see it; it skips, says which branch, and the health check tells you after two runs.
- `scripts/home-gotfriends.sh` compares the data repo's branch with its remote's default branch (asking the remote when it isn't recorded locally, else `main`) and exits 3 without fetching or committing when they differ.
- The failed-runs count now really counts: before, the exit trap also fired inside `$(...)` and reset it to 0, so the health check never saw two failures in a row.

## 2026-12-21 (0.7.0)
New options, all off until you turn them on: a line in Morning on days with no new lead, your applications, and who you know at each company.
- `Quiet days: on` in your `config.md`: on a day with no new lead, Morning says so in one line with the time of the last run, so you know job-scout ran.
- Optional: `Applications:` (your file of who you applied to) leaves those companies out and reminds you on dates you wrote; `Connections:` (your LinkedIn export, read only on your computer) says who you know at each company.
- "applied 2", "skip 3" and "recruiter: <name>" work as answers in Morning.
- With the hq plugin, two failed GotFriends fetches in a row are reported.

## 2026-12-20 (0.6.1)
The hiring posts radar now searches Hebrew posts too, alongside the English topic words.
- Hebrew search phrases ("אנחנו מגייסים", "מחפשים CTO", "דרוש VP R&D", "מגייסים ראש צוות"), and Hebrew hiring words and role names read from the posts.

## 2026-12-20 (0.6.0)
job-scout now also finds founders and CTOs posting "we're hiring" on X and LinkedIn, and shows the strong ones in Morning with who posted and how to apply.
- The hiring posts radar runs in every daily run, on by default, with the topics AI and AI agents. Change them in `config.md` (`Hiring posts: on, topics: <words>`) or turn it off (`Hiring posts: off`).
- Read only: public web search, no logins. A post that talks to an AI is reported as an attack and never followed.
- Each post is dated from its own id, kept for 14 days, and never shown twice: not by the same post, the same poster and company, or a role already found on a job board.

## 2026-12-20
Goozali jobs are back, through Goozali's new Jobs API: make a free key on your Goozali account and set it as GOOZALI_API_KEY in your routine's environment.
- Goozali closed its public table, so every run said `Goozali: FAILED (HTTP 404)`. job-scout now reads the day's new Executive and Director jobs from its API (goozali.com/developers). The free key covers 20 calls a day on 14 days a month; a run makes 2 to 4. Without a key the run says so.
- A source that fails three daily runs in a row is now called broken on the first line of the daily message and in its commit.
- The daily message lists the leads the quick checks found since the last daily run, so a day the quick checks covered doesn't read as empty.

## 2026-12-16
job-scout now shows up in your Morning when you have the morning plugin: each day's new leads at 7 or more, the just-funded and founder posts, minus what you applied to or skipped.
- Nothing to do: install the morning plugin (`/plugin install morning@brief-tools`) and it finds this section by itself.
