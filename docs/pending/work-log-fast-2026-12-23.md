# A Work Log that stays fast, 2026-12-23

Hub 1.275.0. Guide: docs/work-log.md, "Fast with a long history". Item 83. No client change, nothing new on screen, no switch.

## What changed

- hubstore/read_sets.py (new): `ReadSets` stands in for the connection while a page is read. A question about one id is asked once for all ids of the page, the same question once, and a savepoint is
  made only when something is written under it. A write drops what was read of that table. Used by `board_list`, `board_completed`, both halves of `board_tick`, the day's list, the export and the pages
  of the Work Log.
- hubstore/work_sum.py (new) and the table `wl_sums` (made with the board's tables, goes with its task). `wl_settle` makes the rows, `wl_sweep` in the board's background thread calls it.
  The marks are in `meta` as `wl_sums`.
- work_log.py: search filters by the rows and works out only the page. How work went adds up the rows and takes the newest 3,000 tasks of the period; it took the oldest.
- board.py: repeating jobs are counted by the database and only the last run of each is read. fair_queue.py and board_places.py look at open runs only.
- New indexes: board_tasks_ended, board_tasks_last, board_timings_task, usage_tokens_session, cl_attempts_updated, cl_attempts_task. An older hub works with them.
- task_routing.py: what each computer reported is read at once, not once for each key.
- prompt_handoffs.py (retention), data_rules.py (a deleted person), board_pickup.py (old timings), key_hygiene.py (a computer's new key): the rows made from what is deleted are dropped first.

## How a row is known to be good

It counts only while the task's `updated` is the one it was made from and none of the seven tables it came from has something newer about the task than the mark. A mark moves only to what was seen two
minutes before, so a write that was still open is not missed. Any task without a good row is worked out on the spot. Rows older than a day, or than this start of the hub, are made again, and one
from before this start does not count until then: an older hub in between tidies old quick tasks without a word to the rows (found in review: a search by model gave 62 for 28).

## Checks

- hub_tests/work_log_fast_cases.py: every filter and grouping against the old code (hub_tests/work_log_before.py) on random histories, before, while and after the rows are made, after changes, retention,
  deleted projects, renamed computers, a time on an older hub, and for a key that sees three projects; the board's lists and a whole look at the board with and without ReadSets. SQLite and PostgreSQL 16.
- hub_tests/measure_history.py: queries and time (by hand). A test holds a page under 100 queries.

- A hub of 1.269.0 was started on a database this one had written, wrote and deleted there, and this one gave the right answers afterwards.

## Untried

The live hub's own history, and the time with PostgreSQL over a network.
