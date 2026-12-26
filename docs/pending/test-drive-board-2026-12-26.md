# Test drive, the board part (hub 1.307.0)

Faults of the Board, reviews, approvals, the clash screen and messages in pop-ups, found by hand in a real browser on hub 1.306.3 (B, F1 to F19; A, F5).

## What changed

- **Messages in pop-ups (A F5, B F1, F2).** One rule in `style.css` for every dialog but the canvas's: the message box is a row under the buttons (`position:sticky`, so it stays in view where the
  dialog itself scrolls); `base.js` `toastClear` scrolls the buttons clear of a new one. A question keeps its own rule. The rule for an open side panel now moves the page's messages only.
- **F3.** `board.py` `_stopped`: open tasks carry `stopped` (pause, policy or hours of the project), asked once per project. Card, Summary, Next step, Home's Waiting or stuck and the
  line over the Board use it; a button opens Runs by itself. The board's plan asks the hold once, so its note says it once. A held task is no longer marked Next.
- **F4.** `board_preflight` asks `board_would`; `held` is its answer and the first of `missing`. Plain words.
- **F5.** `helpers.js` `boardAddedWords` from the hub's answer, in all eight places that said "the leader breaks it into tasks". A tick says that agent tasks no longer wait.
- **F6.** Done lately with Put back; Undo in both messages.
- **F7.** Decline all asks. A single Decline is as it was (below).
- **F8.** The drill opens with Run the drill.
- **F9, F10, F12.** `.sc` is the storage chart's alone, no margin under the clash screen's headings, the table's headers start left and spare width goes to all columns until one is dragged.
- **F11.** Only a note with files says that its files could not go along.
- **F13.** Request changes and the graph's title stand inside the padding; a graph that does not know the file says so and draws nothing.
- **F14.** `asked_changes` on a waiting change (from `cr_feedback`), in Approvals and on the decision page; the yes or no itself is in the page's history; a decided page leaves empty parts out;
  Send back at the foot hides the same button above it.
- **F15.** `portal_whoami` answers `step_up` (told by `server.py`, never by the caller), so Approve and Land it ask for the sign-in before the question. The checks themselves are as they were. Write my
  own starts from the pick. The rest of the save is named.
- **F16.** "3 without news"; "Tick the cards first."; the Approvals tab looks again every 30 seconds, never while you are in it.
- **F17.** Days on one row, the window's fields only while it is on, "Saved.", no kind that repeats the name.
- **F18.** Tick boxes for "Waits for these"; a refused arrow key shows a message; Dependencies follows search and filters; paused cards at full contrast; an opened Work Log tool scrolls to its
  top; Capacity names the computer.
- **F19.** New task is headed New task; one way to write a date in a task; "on the task" and not "in its pop-up"; decision titles start with a capital; the glossary leaves project names alone.

## The hold that ignored errors

True: `route_rules._hooked` and `board._merge_hold` pass over a check that raises, the pause and the policy among them, so held work could go out (or merge) while they could not be read. Passing
over stays right for optional checks, or one broken one would stop the board for good. The pause and policy hold now answers for its own errors (`automation_control._hold`): that project waits for
that look, with the reason on the task, and the next look asks again. A saved policy that cannot be read counts as a pause of its own project until one is saved; the background look skips it instead
of ending for every project. The price limit's check inside `BLOCK_HOOKS` is unchanged: `cost_hold` asks the same before it, and an error there already ends that task's step.

## Left as it is

- F7, a single Decline: Undo would need a decision to be reopened (a pull request is closed, an agent goes on), and a question on each would slow going through many.
- F14: a task's own change sent back by a reply has no mark: the reply is in the task.
- F16: errors stay until closed, by design. F18: Quick notes scrolls a menu into view on purpose; "1 projects." is the project graph's (the files part).

## Files

`static/style.css`, `ui/ui.css`, `clashes.css`, `clashes.js`; `static/js/`: base, helpers, board, board-views, board-edit, board-table, board-arrange, blockers, people-tasks, approvals, review-surface,
graph-focus, guided-review, go-through, quick-notes, agents-now, self-runs, glossary, and one line each in again, app-errors, project-ready, use-again, file-notes, canvas-edit. `server.py`; `hubstore/`:
automation_control, route_rules, board, board_places, board_capacity, work_ops, approvals, decision_inbox, admins. New tests: `hub_tests/test_drive_board_cases.py`,
`portal_tests/test_drive_board_test.js`. No new table, setting or operation; no client change.

## Untried, and risks

- No real browser: the message row, the table's widths and the review's padding were judged from the CSS. `layout_check.py` measures a message in two pop-ups and says so in the deploy log.
- A message makes a short pop-up taller, so its buttons move by about half its height when it comes.
- Approve makes one more read first. A hub admin with a stale team sign-in was not tried in a browser.
- PostgreSQL was not run.
