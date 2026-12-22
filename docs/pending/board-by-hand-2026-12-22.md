# The board by hand: edit, bulk actions, your own order, a filter, 2026-12-22

Hub 1.239.0. Cause: the owner, Dec 22: "keep working on improvements, like draggable and resizable widgets like in service now". No client change.
One new operation (`board_task_place`, owners, in the audit trail) and one new table (`board_places`: task ids, a number, a time, the id of the key
that gave the place). What it
does is in docs/agent-board.md ("Change a task where you see it" and the two parts after it), the order in docs/fair-queue.md.

## What changed

- hubstore/board.py: `board_task_set` takes `was` (refuses an edit made from an older copy) and `with_tasks` (an item's priority to its waiting
  tasks), and writes a history line for each edit. `board_list` carries `queue` for the portal's whole board. A place goes when its work ends.
- hubstore/board_places.py (new): an order hook after the fair queue's. With no place it returns the very list it was given.
  A task group stands at its first task (`goes_with`), "last" is kept as such, and before a task moves, gets another priority or leaves the line, the
  places behind it are written anew from the line as it stands (`places_let_go`, called from board.py `_set`), so no change shifts the others. The
  undo carries what the move made of each place, and is refused when that changed since.
- hubstore/board.py, hand-out: the plan carries what each prompt rests on (`_planned`); it is compared before the send and after it, and a task
  that changed goes back in line (the run already sent is withdrawn).
- hubstore/board_verify.py: `bv_caller_label` answers a co-owner's name where it gave the id of their sign-in; `bv_said` words old and new history
  lines for whoever reads them. hubstore/work_log.py uses it too.
- hubstore/fair_queue.py: `queue_view` and `queue_explain` go through every order hook, so they say what the board does; both say `placed`.
- hubstore/board_pickup.py: the stamp counts places; `pickup.computer` is the computer's name. Cards said "Running on" and the id of its key.
- hubstore/search_all.py: group `board`, through the board's own `_scope`.
- static/js: board-edit.js, board-arrange.js, board-filter.js (new); board.js (boardDraw split out of boardRefresh, boardRestart), board-views.js
  (Select, marks), task-panel.js, route.js (#board/find/...), search-all.js, blockers.js, static/ui/command-palette.js, style.css, index.html.

## Checks

- hub_tests/board_arrange_cases.py (new). `test_with_nothing_placed_the_board_hands_out_exactly_as_before` compares the whole plan (who gets what, in
  which order, and why the rest waits) with and without the new hook, on 40 mixed tasks, fair queue on and off, 1, 3 and 10 slots.
- portal_tests/board_edit_test.js, board_arrange_test.js, board_bulk_test.js, board_filter_test.js (new), with the real board scripts.
- portal_tests/layout_check.py `board_drag_pass` (new): one card dragged first with a real mouse at 1400 px and a real finger at 390 px, then Undo and
  a reload; only when both ends of the drag are 60 px clear of the window's edges. It runs on the deploy gate only and is advisory: its notes are printed.
- Once by hand: the page's scripts against a real local server over /api/rpc (order, groups, two quick moves, a held card, an older answer, a long
  press, Undo after another owner, a filter): page and hub agreed after every step.
- BoardOwnersTests asks over /api/rpc as the hub's account, a co-owner and an auditor. The order reached no portal page before that: over HTTP the
  portal's call names no key, and `board_list` looked for "web".
- Whole suite: 2739 tests, the 7 failures known before (EndToEnd over_mcp) and no other. No client file changed, so its tests were not run.

## Untried, and risks

- No real browser has drawn any of this yet: the drag, the menu's place, the look of ⠿ on narrow columns and in both themes are the gate's to show.
- To do is no longer sorted by priority alone: it shows the hub's own order, so a task that waited more than a day shows above a newer First one.
- A place is behind one task. Give that task another priority or place, and yours stays where it was; let the hub's aging move it, and yours follows.
- Work Log, Queue shows each task of a group at its own place in the fair order; only the Board shows them together at the first one.
- A task cancelled by a replay preview or an evaluation that ends does not go through `_set`: a task placed behind it falls back to the one before.
- Two owners placing at once: the last one wins for the same task. A place says who gave it.
- After an edit of work that is out, its reviewer reads the new words beside work done from the old ones. The form says so.
- Not built: Undo after a move to another column (the hub has no way back to Needs you, or to a run it stopped).
