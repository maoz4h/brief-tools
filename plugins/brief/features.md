# Optional Brief features

One line per optional feature that came out after the first onboarding, newest last. The SessionStart hook reads the names; the "what's new in Brief" request and the monthly feature news read the rest. Format, one line each:

`- <name> · <version> · <taught in onboarding: yes|no> · <what it does, one line> · <how to turn it on, or off for a rule that needs no setup>`

Users who finish onboarding get every line marked "yes" added to "Features offered" in their `.brief-tools.md`, so they aren't offered twice.

- build-loop · 0.6.7 · no · In your own repos that have tests, Claude works on a branch, runs the tests, reviews the change including a security review, opens a pull request, and asks "Merge? yes or no" before merging. · It's already on. To turn it off for one repo, say "no build loop in <repo>".
- installed-note · 0.6.8 · yes · An optional public note to Brief's maker that you installed Brief: one issue on the brief-tools repo from your GitHub account with only the Brief version and your tools' names, shown to you first. · Say "tell Brief's maker I installed it". Asked only once, ever: if you were already asked, it isn't offered again.
- remember · 0.7.0 · yes · At the end of real work, Claude offers to write what it learned into your Brief, and shows you each change before writing it. · Say "remember this" at the end of any chat. Optional: "write small facts on your own" lets it write small checked facts (like a merged pull request) without asking.
- no-worse · 0.7.0 · no · Every change to something that runs for you (a tool, a routine, your setup) gets a dated line in checks.md in your Brief. On that date your Brief chat checks it and tells you "worse" or "same or better"; anything worse is undone before anything new ships. · It's already on. Your own CLAUDE.md can turn it off.
- house-rules · 0.8.0 · no · Every pull request a session opens starts with "Ask:" and your own words, gets a security review before you're asked to merge, keeps the repo's roadmap current, ships a test with every bug fix, and ends with "What to check yourself". · It's already on. Your own CLAUDE.md can turn any of them off by name.
- settings · 0.8.0 · yes · A small settings file in your Brief (config/brief.md): where your tools run by default, which updates you get, and the inbox your tools write to. · Say "/brief:setup".
- worth-it-recall · 0.8.2 · no · When you start a new project, your main chat looks back through the links you sent worth-it, Skips included, and shows up to 3 that fit it. Nothing is added without your yes. · It's already on when worth-it is in your tools. Say "recall for <project>" to run it again.
- tools-generated · 0.8.3 · no · The "How they cooperate" part of your tools.md is written from your installed tools' manifests, so a new tool shows up there by itself. Only the text between its two marker lines changes. · It's already on; it refreshes when you add or remove a tool.
- keep-moving · 0.8.4 · no · When Claude waits on your answer, it starts the next piece of work that doesn't need it and suggests one short thing only you can do meanwhile. · It's on; say "just wait for me" or turn it off in your CLAUDE.md.
- brief-learn · 0.10.0 · yes · Twice a day, brief-learn reads what your tools sent to your inbox and what a cloud chat left in your outbox, writes checked project facts into your Brief, and puts everything else in one pull request for your yes. Every item says where it went. · Say "/brief:setup" and answer yes to brief-learn, or "run brief-learn" once.
