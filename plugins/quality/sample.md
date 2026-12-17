# Sample message (made-up persona Dana)

For the "build your day" page. Dana is Head of Product at Kestrel; everything here is invented.

- **When:** Sunday 07:30, inside her Morning. The quality run at 06:30 ran the weekly check, the blind sample and the coverage scan; on weekdays it was quiet and showed nothing.
- **Message (the Quality part of her Morning):**

  **Quality**
  6. Weekly check: one problem. events-scout hasn't run since December 6; its scheduled task stops at a permission prompt. Approve it once in the Claude app, or turn events-scout off?
  7. Blind sample: 5 pull requests, 4 match. PR #48 in kestrel-site asked for "annual price shown per month on the pricing page", and the change also shows it on the checkout page. Keep it, or take it off checkout?
  8. Coverage: 6 items in projects/kestrel.md are more than 30 days old (top: "Lia owns the billing migration", from November 1). Still true?
  9. Coverage: kestrel-docs is a new repo, not read and not skipped. Read it, or skip it and why?

  Approve events-scout's prompt now, or turn it off?
- **Buttons:** Approve it · Turn it off
- **How it talks to other parts:** the results are files in her Brief (docs/quality/), so any later session can read them; her answers are written under each file's Answers; a fix happens only after her yes, through her Brief or her work queue. If a check had found nothing, its line would be only "healthy" or "all 5 match".
