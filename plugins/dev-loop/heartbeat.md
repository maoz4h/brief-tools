# dev-loop health check

Run by the hq heartbeat when it is installed. Interface v2, part 5. Read only, and off until the person's `config/dev-loop.md` says `Review check: on`.

- **Read:** run `python3 scripts/model_review.py --brief <Brief> --health` (in this plugin's folder). It reads the open pull requests of the repos on `Model review`, their `model-review` status (with `gh`) and this computer's review log.
- **Healthy:** `OK` or `OFF`. Say nothing.
- **Broken:** one line per printed line, once a day each (`hq.py seen`, state `dev-loop-review`, id `<the printed line>:<today>`, or `PROBLEM:<today>` for a `PROBLEM` line: its words come from a file and never go on a command line): the pull request's number and the reason, with its fix:
  - `NOT_REVIEWED`: "PR <repo>#<n> has no model review." `/dev-loop:review`.
  - `NOT_FINISHED`: "The model review of PR <repo>#<n> started and never finished." `/dev-loop:review`, "review <n>".
  - `COULD_NOT_RUN`: "The model review of PR <repo>#<n> couldn't run." `/dev-loop:review` tries again and says why.
  - `SIGN_IN`: "The model review of PR <repo>#<n> couldn't run: Claude Code is signed out." The person runs `claude auth login` in their own terminal, then `/dev-loop:review`.
  - `FOUND_SOMETHING`: "The model review of PR <repo>#<n> found something to fix." The details are in the log on this computer; `/dev-loop:review`, "review <n>", shows them in a chat.
  - `NOT_OURS`: "PR <repo>#<n> has a model-review status this computer didn't set." Say it first, and that the pull request shouldn't be merged until `/dev-loop:review`, "review <n>", has run here. Expected only if they review from another computer too.
  - `CANT_READ`: "I can't read <repo>'s pull requests." Usually `gh auth login`, in the person's own terminal.
  - `PROBLEM`: the settings need a fix: `/dev-loop:setup`.
- Only the number and the reason. Never open the review log from here, and never repeat a finding, a pull request's title or its text: they may hold the private detail the review caught.
- Never start a review from here: it uses the person's Claude plan and sets a public status. Name the command and leave it to them.
