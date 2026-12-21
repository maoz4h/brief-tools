# What's new in quality

Newest first. The first line under each date is what users see after an update, so keep it to one plain sentence.

## 2026-12-21
quality can now tell you when one of your GitHub repos is public and you didn't mean it to be.
- quality 1.2.0. Three new options, off until you turn them on (`/quality:setup`): `Public repos`, `Auto facts` (checks what brief-learn wrote on its own) and `About me checklist` (which parts about you are empty).

## 2026-12-17 (1.1.0)
Quality 1.1.0: options for setups that need more, each off until you set it.
- A check can read its own repos (`Blind sample repos`, `Coverage repos`, `Alignment repos`); the rest read `Repos`.
- An optional repo check on its own schedule (`Repo check: daily`), quiet on clean days.
- `Language` for the result files (or one check's own, like `Weekly check language`), and `Weekly check notify: push` for the weekly check's result line.
- Blind sample: a pull request with no Ask line falls back to the roadmap card it closes, then to a line naming it in the files on `Ask fallback`.
- `What's new to inbox: yes` also pushes what's new's suggestions to your Brief inbox.
- Your config keeps working as it is (still format 1). Run `/quality:setup` to add any of these.

## 2026-12-17
Quality is now a plugin: scheduled self-checks that tell you, through your Morning, when a tool went quiet, merged work missed what you asked, your Brief has gaps or stale items, or your rules disagree.
- Run `/quality:setup` to pick the repos, the schedules and checks of your own.
