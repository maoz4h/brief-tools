# What's new in dev-loop

Newest first. The first line under each date is what Morning shows after an update, so keep it to one plain sentence.

## 2026-12-22 (0.1.0)
- Before release, from the code review: the push scan counts a commit as published only when the remote being pushed to has it (not a private mirror); scans files added while resolving a merge, file names, authors and tag messages; stops on a binary file other than an image (`binary:` lines allow ones you checked) and reads UTF-16 text. The model review reads binary names with spaces, reviews again after the title or description changes, retries a run that couldn't finish, and runs without your own settings, hooks or plugins. The roadmap keeps subheadings in their lane and reads "in progress" as Now.
dev-loop is new: a leak scan before you push to a public repo, a model review of each pull request, and one page with all your roadmaps.
- Each part is an option, off until you turn it on in `/dev-loop:setup`.
- Your private words and files stay in your own Brief; the plugin carries none.
