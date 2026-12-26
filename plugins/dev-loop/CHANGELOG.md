# What's new in dev-loop

Newest first. The first line under each date is what Morning shows after an update, so keep it to one plain sentence.

## 2026-12-26 (0.2.2)
With hq, you now hear when your pushes are still scanned by an older version of dev-loop after an update.
- The hooks run a copy of the scan script. If the copy is gone, every push stops, and you hear that too. Say "refresh the leak scan" in `/dev-loop:setup`.

## 2026-12-23 (0.2.1)
Setup says how to get Homebrew when a new Mac doesn't have it.

## 2026-12-23 (0.2.0)
Optional: with hq, you hear about an open pull request whose model review never ran or never finished.
- Off until you say "turn on Review check" (or `- Review check: on` in `config/dev-loop.md`). It needs Model review and the hq plugin.
- Once a day per pull request: its number and what's wrong, never what the review found. It only reads; `/dev-loop:review` runs the review.
- It also says when a review found something, couldn't run, or when a `model-review` status wasn't set by this computer.

## 2026-12-22 (0.1.0)
- Before release, from the code review: the push scan counts a commit as published only when the remote being pushed to has it (not a private mirror); scans files added while resolving a merge, file names, authors and tag messages; stops on a binary file other than an image (`binary:` lines allow ones you checked) and reads UTF-16 text. The model review reads binary names with spaces, reviews again after the title or description changes, retries a run that couldn't finish, and runs without your own settings, hooks or plugins. The roadmap keeps subheadings in their lane and reads "in progress" as Now. A second security read closed seven more: the scan reads files in memory in every encoding (a byte-order mark, UTF-32, words inside images), checks that an image is a real one, scans both of two paths that differ only in case, reads every level of a tag and the whole commit object, and asks the remote what it has instead of trusting tracking refs. The model review checks that a binary image on GitHub is a real one, and reviews again when the base branch changes.
dev-loop is new: a leak scan before you push to a public repo, a model review of each pull request, and one page with all your roadmaps.
- Each part is an option, off until you turn it on in `/dev-loop:setup`.
- Your private words and files stay in your own Brief; the plugin carries none.
