# worth-it in Morning

Included by the `morning` plugin when worth-it is installed. Interface v2, part 5a.

- **When:** once a week, on the day the person's `config/morning.md` sets for weekly items (default Sunday), or the first Morning after it.
- **Read:** `todo.md` in the worth-it data folder (the `- Data:` line of `config/worth-it.md` in their Brief). Pull it first when the config names a data repo. Read only, except for the answers below.
- **Show:** every open item under `## Focus` and `## Later`, weighed against the current priorities in `CONTEXT.md`. Suggest at most 3 to move forward this week, at least one from Later when one fits, and skip anything blocked on someone else. One line each: the item, why now (the priority it serves), the first step, rough effort, and a link to `todo.md` (its web link when the data repo is on GitHub).
- **Answers:** "go N" starts it (a session or a queue line, the person's call); "focus N" moves a Later item to Focus; "drop N" removes it. Commit and push the data folder on any change.
- **Nothing open:** say nothing.
- Never show the post links' creators, and nothing from the config's "About me" part.
