# Work from GitHub and GitLab (for hub 1.245.0, 2026-12-22)

What changed: a project's Git link panel has a part "Work from GitHub" with three switches, all off: issues, failed checks, and comments and conflicts on pull
requests the hub opened. Guide: [docs/git-work.md](../git-work.md). No client change.

## Files

- New: `hubstore/git_work.py`, `hubstore/git_work_remote.py`, `static/js/git-work.js`, `static/js/me-git-work.js`, `docs/git-work.md`,
  `hub_tests/git_work_cases.py`, `portal_tests/git_work_test.js`.
- `hubstore/git_link.py`: "Fixes #n" in the message of a commit that holds finished work, and which issues a push offer closes; `git_propose` takes `update`
  (another change into an open pull request), `git_link_status` takes `request` (what it changes now); the new tables go with the link.
- `hubstore/git_remote.py`: an answer "moved" has its own kind and words, and an error says from when a rate limit ends. `hubweb/mcp_git.py`: the two new
  arguments, and `git_link_status` runs off the event loop.
- `hubstore/board.py`: the name for `git-work:` and `git_work` in a task's pop-up. `hubweb/maintenance.py`: one step in the Git thread.
- Listed in `store.py`, `hubstore/access.py`, `admins.py`, `revisions.py`, `data_rules.py`, `hubweb/operations.py`, `hubweb/sso_ops.py`, `server.py`.
- `hub_tests/fake_forge.py`: issues, comments, jobs, logs behind a redirect, missing permissions, a renamed repository, rate limits.

## Changed on the same day, before release

- A yes merges only the commit that was shown. An item of Approvals for a request that changed is `git:<id>.<commit>`, whichever way it is answered; an old id is
  refused with the reason. The first proposer stays, and everyone who changed a request is kept from deciding it (new table `git_proposal_saves`, listed in
  `hubstore/key_moves.py`). A request opened by an older hub has no recorded version: a yes by its old id says so and asks to look again, and its first change
  here records the version it showed until then, so that a yes given before the change is not taken for the changed one.
- A picked issue asks again when it is edited and work here waits for a yes. The second try at failed checks waits for a yes too.
- At most 5 starts of one item without a yes (`GW_RUNS`); a yes, a person sending it back or picking it starts the count again. Comments of bots start nothing.
- Words that close issues (`fixes #7`) in titles, summaries of keys and requests lose their reference in a project that takes work from its repository. The
  questions in Approvals name every issue a yes closes, in any linked project.
- An issue closed and opened again there while its work goes on, or waits for a person, keeps its task: no second one is added.
- The prompts name such a task without its outside title (`hubstore/board.py`, `_to_agent`). All line separators count as new lines. Outside text is cut before
  it is read for secrets.
- An answer that breaks off is a network fault (`hubstore/git_remote.py`). Two processes of the hub take one comment once.
- With issues switched off, `Fixes #n` is sent only for issues picked by hand.
- The Git link reads GitHub Actions and commit statuses when the token cannot read checks. If it can read neither, the staged commit and waiting deploys say
  which permission is missing, with one alert, and changes made in Git still come in.

## Tables

`git_work` (one row for a project: choices, who, the repository's id, what the last look found) and `git_work_items` (one row for an issue, branch or pull
request). An older hub ignores them. No secret in them.

## Checks run

- The whole suite: 2925 tests, the 7 known failures of this machine (tools over MCP) and one more, which asked for a line in
  `hubstore/key_moves.py`. With that line its class passes; the whole suite was not run a second time.
- `hub_tests/git_work_cases.py` (54 tests) also on PostgreSQL 16; the page scripts against this hub over HTTP, up to the commit that closes the issue.

- After the changes above: 132 tests of this part and the Git link, on SQLite and on PostgreSQL 16; 323 tests of the board, approvals, moved keys and talks;
  `git_work_test.js`, `ask_test.js` and `private_names_test.js`. The 22 new tests fail on the code before, but one that only guards declining.

## Not tried

A real GitHub or GitLab, their tokens and permissions, real job logs, GitHub Enterprise; the panel in a browser.

## Risks

- Whether GitHub offers *Checks: read* for fine-grained tokens was not checked. The new part works without it, through Actions. The Git link's own checks
  (a pull request that waits for its checks, branch mode, deploys that wait) now do the same. With such a token a failed check of another app is not seen, so
  branch mode can merge past it. A branch protection rule at GitHub that requires the check stops that.
- Which task broke a check is told by the hand-off a save names, or by the one task the saving key had out at the time. Where that is not clear it is a new task.
- "Fixes #n" closes an issue only on the repository's default branch.
