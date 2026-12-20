# What's new in job-scout

Newest first. The first line under each date is what Morning shows after an update, so keep it to one plain sentence.

## 2026-12-20
Goozali jobs are back, through Goozali's new Jobs API: make a free key on your Goozali account and set it as GOOZALI_API_KEY in your routine's environment.
- Goozali closed its public table, so every run said `Goozali: FAILED (HTTP 404)`. job-scout now reads the day's new Executive and Director jobs from its API (goozali.com/developers). The free key covers 20 calls a day on 14 days a month; a run makes 2 to 4. Without a key the run says so.
- A source that fails three daily runs in a row is now called broken on the first line of the daily message and in its commit.
- The daily message lists the leads the quick checks found since the last daily run, so a day the quick checks covered doesn't read as empty.

## 2026-12-16
job-scout now shows up in your Morning when you have the morning plugin: each day's new leads at 7 or more, the just-funded and founder posts, minus what you applied to or skipped.
- Nothing to do: install the morning plugin (`/plugin install morning@brief-tools`) and it finds this section by itself.
