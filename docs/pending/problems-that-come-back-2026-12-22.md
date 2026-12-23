# Problems that keep coming back, 2026-12-22

Hub 1.249.0, on top of 1.248.0. No client change, no new setting. Guide: docs/problems-that-come-back.md.

## What changed

- hubstore/again_key.py (new, pure): again_line picks the line that tells, again_key takes out what changes from run to run, again_vague knows lines such as
  "exit code 1".
- hubstore/again.py (new): six sources (AG_SOURCES), again_sweep every five minutes in the board's thread (SWEEPS), at most 500 rows a source and round;
  states open, task, watching, fixed, left; again_task goes through board_add and links in its transaction (_also).
- hubweb/health_ops.py: again_list, again_get, again_task, again_set, again_join (ADMIN), again_known (DEVICE), me_again_list, me_again_get, me_again_task.
- static/js/again.js (new): the section on Status, one line on a project's Overview, and the panel on a person's own page.
- static/js/board.js: boardAdd({given}) opens the Add box filled in by another page, which says how it is sent; what was typed before is left alone. The Work
  Log's list for today links to #status/again.
- status.js, handoffs.js, index.html, me.html, style.css, notify.py (event again, opt-in), data_rules.py (export), revisions.py (project delete), access.py,
  admins.py, demo.py, operations.py, server.py (page hash).
- Tables, new only: again, again_runs, again_marks. An older hub ignores them.

## Different from the plan

- Board tries are read from what the agents answered (prompt_handoffs), not from board_failure_causes: that list is emptied when a task succeeds, which can
  be within the five minutes, and keeps 300 characters on one line. Quick tasks and runs of routines come from the same place.
- The kind of cause is worked out from the cleaned line, not from the whole text: a number such as 401 in passing made one failure two.
- A line that only says "exit code 1" counts per check, deploy or routine; from an agent's answer it is left out.
- One task that fails on two computers is still that task's own problem: "different computers" counts for deploys, scheduled tests and saves.
- Tables: again_marks, and the columns listed, past, begun and spot.
- me_again_get was added: the person's page needs the words for the task.

## Who reads the words, and how long they are kept

- Runs of conversations (talk_turns) and of texts for one person (text_runs) are noted as read and never kept.
- again.words_kind, words_source, words_ref and words_at say which run the shown words came from. Security admins and auditors, who may not open quick
  tasks, routines or deploy logs, get those lines without words (again_list and again_get now get _actor); a maintainer's page and an agent's key get no line
  of a quick task or a routine. When a board task fails with the same line, its words are the ones shown. A security admin's project export is the same.
- Words go with the answer or log they came from: its retention time, an answer that was emptied, a person's deletion (data_rules.py). The count stays.
- Problems and runs of a project that an older hub deleted meanwhile go at the next sweep.
- One odd line of 400 spaces, = signs or brackets took 0.17 s in again_vague's pattern, now under a millisecond; the answers are the same.

## Checks

- hub_tests/again_cases.py on SQLite and, all but the page's, on PostgreSQL 16. portal_tests/again_test.js runs the page against a real local hub with the
  board's own Add box.

## Untried, and risks

- No browser has shown it. The layout check looks at Status on the deploy gate.
- Which lines real agents' failures end with is only guessed from samples. When two lines of one failure show up, that is a case for the table in the tests.
- On the first start the last 14 days are read, 500 rows a source every 15 seconds until done.
