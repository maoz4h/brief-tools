# dev-loop

For people who publish code next to their private notes. Four parts, each off until you turn it on in `/dev-loop:setup`:

- **Leak scan before push.** A git pre-push hook in the checkouts you choose. Every commit being pushed is scanned, not only the last one, unless the remote itself says it has it (a private mirror or a stale tracking ref doesn't count): its files, file names, message and author, plus tag messages, for your private words (a list in your own Brief), any line of 40 or more characters copied from your private files, a file named like one of them, and secrets (with gitleaks). Files are read in every encoding they could be in, including words hidden in an image's data; a binary file that isn't a real image stops the push, since it can't be read, unless your list allows it. A hit stops the push and says where. `/dev-loop:scan <folder>` scans a folder on demand.
- **Model review.** `/dev-loop:review` has your own Claude Code read each open pull request of your public repos, with no tools, for hints about a real life that word lists miss (a school, a street, a client). It sets the commit status `model-review`, and reviews again when the title, the description, the base branch or the code changes (on its next run: until then the old verdict stands, so run `/dev-loop:review` after editing a pull request); make it a required check in branch protection and nothing merges unreviewed. A review that can't run fails closed. The findings stay in a log on your computer; the public status only counts them.
- **Review check** (needs Model review and the hq plugin). HQ's hourly run looks at your open pull requests and tells you, once a day each, when a review never ran, never finished within an hour, couldn't run or found something, and when a `model-review` status wasn't set by this computer. You get the pull request's number and the reason, never the finding. It only reads: you run `/dev-loop:review`.
- **One roadmap.** `/dev-loop:roadmap` builds one page in your Brief from each project's own roadmap (Markdown with Now, Next, Later and Done headings, or a roadmap.json). It never changes them.

Your words, files and repos live in `config/dev-loop.md` and `config/dev-loop-words.txt` in your Brief. The plugin carries none of them.

`/dev-loop:remove` takes the hooks out and keeps your settings.
