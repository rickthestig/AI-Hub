# One after another (hub 1.301.0)

Going through what waits for you, tasks over the page you are on, and the answers in the window that shows a change. Guide: [one-after-another.md](../one-after-another.md).
No new table, no new operation, no client change.

## Files

- New: `static/js/go-through.js`, `hub_tests/go_through_cases.py`, `portal_tests/go_through_live.js`, `docs/one-after-another.md`.
- `hubstore/review_guide.py` (`seen`, `waits`, `rvg_same`), `hubstore/board.py` (`was.change`, `board_task_reply` seen), `hubstore/admins.py` (`approval_approve` seen),
  `hubstore/decision_inbox.py` (a deploy's item names its revision).
- `static/js/route.js` (a task's address over any page, Back and reload), `approvals.js` (its yes and no can be asked for by the other window; a late page draws nothing), `home-calm.js`, `home.js`,
  `board-views.js`, `shortcuts.js`, `static/index.html`, `static/style.css` (one block at the end).
- No longer going to the Board first: `app-errors.js`, `approvals.js`, `board.js`, `board-plan.js`, `canvas-view.js`, `catch-up.js`, `guided-review.js`, `home.js`, `home-calm.js`, `hub-answers.js`,
  `people-tasks.js`, `search-all.js` (a memory too), `who-wrote.js`, `write-up.js`.

## Decided here

- One button at the foot whose name follows the state (Skip for now, then Next that needs you), not two that nearly do the same.
- A round is one step of the browser's history: Back leaves it.
- In the first 0.4 seconds after a step the button does nothing, and the focus is on the title, so a double tap or a held Enter neither skips nor decides.
- A task whose work is a change that still waits for its own yes has Approve in the reading window, not Mark done.
- Fixed on the way: Approve on a deploy's own page was always refused, because the page did not say which revision it showed.

## Checks

A real local hub with the portal's real scripts on a stand-in page: a round with tasks, decisions and a plan; others settle meanwhile; the hub away, slow; closed while the next one is on its way;
the key; the end; accept and send back from the reading window, refused when the version is another one; Back, Forward, a reload, a cold link. The store's part and who may do it by themselves.

## Not tried

A real browser and a phone: `waits_pass` in the layout check is the first.

## Risks

- An approval's version is checked just before it is approved, not in the same transaction. A proposed change itself never changes, and landing it still refuses conflicts.
- Approve in the decision page itself does not send the version. It works as it did.
- Without a fresh sign-in, Approve still asks for one after the press, and the press has to be made again. That is left for the owner's word.
