# Take one task's work back out (item 79): hub 1.271.0

On a finished task, an item or a revision: what it changed goes, what was saved after it stays. The result is a proposed change.

## What is in it

- New: `hubstore/take_out.py` (table `take_outs`), `hubweb/take_out_ops.py` (`take_out_look`, `take_out_make`, owners), `static/js/take-out.js`, `docs/take-work-back-out.md`,
  `hub_tests/take_out_cases.py`, `portal_tests/take_out_test.js`, `portal_tests/take_out_live.js`.
- `proposals.py`: `propose_here` (a change made in the portal, key `web`, also with `{"hash"}` edits so that binary files come back), `LANDED` (told in the same transaction where a change
  landed, also from the clash screen), `review_diff` lists a binary file that comes by its hash, and a save that lands from a proposed change has the `event_id` `change-<id>`, so the task it
  belongs to is still known when the proposal's row is gone (200 are kept).
- `textpatch.py` merge_regions: a last line without a line break that got lines after it stood on one line with the next one (also on the clash screen). `merge3` had it right.
- `decision_inbox.py`: Request changes on a change made here is refused with what to do instead, since it has no author.
- One line each: `store.py`, `board.py`, `work_log.py`, `projects.py`, `revisions.py`, `project_copy.py`, `data_rules.py`, `admins.py`, `operations.py`, `board.js`, `history.js`, `audit.js`,
  `settings-intents.js`, `index.html`, `style.css`. No column names a computer's key; nothing in the table is a secret.

## Decided here

- An item with tasks whose saves the hub does not know can still be taken out; those tasks are named. Asking for all of them would leave the button away nearly always, since a task that only
  looked at something saves nothing.
- A clash that an agent gets becomes a big task (for the supervisor), because later work needs reading.
- No alert for a change its own maker just made; it stands in Approvals and opens at once.

## Not tried

A real browser at 390 px, a screen reader, a real worker's task, PostgreSQL (see the checks). A project of thousands of files with a task of 500.

## Risks

- Code that still merges can need what went: later tasks and other projects are named, and the project's checks run, but nothing proves it.
- "Moved and changed" is seen in one file only. Lines that went to another file stay there, and the look does not say so.

## Checks

- `hub_tests/take_out_cases.py`: 46 tests, on SQLite and with `AIHUB_TEST_POSTGRES=1`. `portal_tests/take_out_test.js` and `take_out_live.js` (the real page's scripts against a hub on this computer).
- The whole suite was run once, with 1.272.0: see `new-packages-2026-12-23.md`.
