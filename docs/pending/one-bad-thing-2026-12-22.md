# One bad thing no longer stops the rest (2026-12-22, builder "board", from revision 981)

Source: the server audit of Dec 22 (reproductions: a leader answer with "depends": 1, half an emoji in a title, a hub killed while an API
leader thinks, a cancelled prerequisite, a note saved while a clash waits, a killed backup, a full disk).

## What changed

- hubstore/board.py: `_each` runs each task's step of _collect and _plan in its own savepoint; one that raises is undone and goes to Needs
  you (`_stuck`), the rest go on. `_hand_out` does the same for sends and for an api or local leader's answer. `_part` for the parts of a
  look that are about no single task. A busy or full database still ends the look. `_sound` replaces lone surrogates and drops NULs where
  answers are read; `_depend_numbers` takes a number, text or a list; `_break_loops` breaks circles at breakdown (a task group counts as
  one). `_unfinished`: deleted prerequisites drop out. `_held_for_ever`/`_go_on`: a cancelled prerequisite, or an older circle, goes to Needs
  you, and Back to To do (or a reply, or a fix) goes on without it. `board_task_set` refuses a circle. `_recover_controllers` no longer
  depends on lease_minutes: at once for work sent before this hub started, else after twice API_TIMEOUT.
- hubstore/board_pickup.py: a deleted prerequisite no longer shows as blocking.
- hubstore/faults.py (new): db_fault, db_answer, loop_step and the record of failing background jobs (in memory).
- hubweb/maintenance.py: every step runs in `with store.loop_step(name)`; backups, off-disk copies, the restore test, pruning and alerts are
  separate steps.
- hubstore/alerts.py, hubstore/status.py: alerts `job-failing:<name>` and `disk-full`; hub_status `background`.
- hubstore/partials.py (new), backups.py, offsite_targets.py: half-written files are locked (flock) while written, and swept.
- hubstore/clashes.py: a file saved again leaves the clash; the clash is replaced when none is left; its signature follows what is left.
- hubstore/recipe_flows.py: rf_tick behind a lock.
- server.py, hubweb/{uploads,admin_api_web,market_web,desktop_web,plugin_data_web,tracker_web,chat_web,share_web,scim_web}.py: 503 busy,
  507 full, 500 anything else (logged). prompt_handoff_report and prompt_handoff_reply always answer 503 for a database fault: clients up to
  aihub-1.89.0 stop a running agent and drop its work when a claim's renewal gets a code they do not try again.
- hubstore/pgsql.py, pgdb.py: SAVEPOINT, ROLLBACK TO and RELEASE run on their own. They were wrapped in the driver's own savepoint, whose
  release would have ended the caller's.
- store.py and hubstore/__init__.py (module list), docs/agent-board.md, docs/clashes.md, docs/full-backups.md, docs/design.md.
- Tests: hub_tests/board_safety_cases.py (new). hub_tests/clashes_cases.py: "redoing it" now saves both files of the clash.

No new table or column, no changed default, no new operation. A rollback starts as before: an older hub does not remove `.partial-w` files.

## After review (branch fix/server)

- An item that has tasks: a fault while its review is planned leaves it underway and puts its finished tasks in Needs you (`_stuck`), and Back
  to To do on it goes on with its tasks (`_resume_item`), instead of breaking it down again. A fault with a reviewer's answer keeps that answer
  as the review; it used to replace the task's own result.
- `partial_file(share=True)` for off-disk folders takes no lock (SMB makes flock a lock on every byte, which stops copyfile); the backup folder
  and the outbox keep it only when a trial write and an fcntl lock through a second descriptor work. Names without a lock carry their start time
  (`.partial-t`), so a share's wrong clock does not make a new file old. partials_tidy no longer looks in off-disk folders.
- A leader's work left more than a day ago (`LEFT_LONG`) goes to Needs you instead of being asked again.
- An item with a cancelled prerequisite is held once, before breakdown; tasks of one item that wait for the same one give one alert (`_hold`).
- `board_task_set` allows `depends` between tasks of one group.
- A send that cannot be written down is withdrawn (`_sent_out`).
- KEEPS_WORK also has tasks_report, propose_change, patch_files and plan_signin_return.

## Older clients and a full disk

507 is not in a client's TRANSIENT_CODES, so `push` fails at once with the plain message, keeps .aihub/pending.json and the files, and the
next push or `retry` sends them; `retry --wait` stops instead of looping. Before, each tried again for 22 seconds and then failed the same way.

## Checks

- hub_tests/board_safety_cases.py, 50 tests; the audit's reproductions rerun: no tick raises, the killed leader's item is broken down.
- Whole suite after the review's fixes: 2490 tests; the 7 known failures and one older test that set a leader's work at 1970 (now an hour ago; it
  passes). Before them: 2462 tests, 7 failures, all the known EndToEnd over_mcp ones of this machine (its MCP library), 1 skipped.
- Client suite (unchanged code): 674 tests, OK, 1 skipped.

## Untried, risks

- No PostgreSQL server here: the savepoint change is checked against a stand-in connection only. Run the suite with AIHUB_TEST_POSTGRES.
- On the first look after the update, waiting tasks whose prerequisite was cancelled come to Needs you together: one alert for each item, and
  one for each task that is on its own.
- A background job that has been failing silently on a live hub will show and alert now.
- No real SMB or NFS share was tried: the tests stand in for one with locks that keep the writer out.
- A failing job's record starts again when the hub restarts; its alert is not called over until the job has worked.
