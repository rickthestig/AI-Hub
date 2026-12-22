# Yes or no questions in the portal's own pop-up, hub 1.226.0 (2026-12-21)

Step 2 of 2 for Q-05 and Q-10 of docs/audits/qol-2026-12-21/usability.md. Hub 1.211.0 (docs/pending/ask-1.211.0-2026-12-21.md) added
static/js/ask.js and replaced every `prompt(` and `alert(`; this change replaces the standalone `confirm(` calls with `askYesNo`. The work
was split by file between three builders. This note covers the recipe for all of it and the Board's files in detail; the section "Other
files" at the end is for the rest.

## The recipe

`if(!confirm(x))return` becomes `if(!await askYesNo({title,text,yes,no,danger}))return`.

- **title**: a short question that names the act ("Cancel this task?"). It is the pop-up's heading and its accessible name.
- **text**: the explanation the old box had, with the same meaning. A sentence that was "Do X? Y happens." is split: the question goes to
  the title, "Y happens." stays as the text. Where the old box only asked (no explanation), there is no text. Two line breaks in a text
  make two paragraphs. A reason that comes from the hub (`s.reason`, `p.approves`, an error's message) is the text as it is, and the fixed
  question is the title.
- **lines**: a list under the text, where the old box joined lines with `\n` (saving an automation policy).
- **yes**: the act in two or three words ("Cancel task", "Move to review", "Stop and send again"). Never "Yes" or "OK".
- **no**: only where "Cancel" would be confusing, which is where the act itself is called cancel or close ("Keep it", "Keep it open").
- **danger:true**: where a yes deletes, removes, cancels or stops something, cannot be undone, or goes past a safeguard ("Send them
  anyway", "Resume anyway", "Rehearse anyway", "Delete anyway"). The button is red and focus starts on the other button.
- The handler is `async` and the question is awaited. Handlers given to `bButton`, `busyHandler`, `withBusy` or `run` are waited for
  already. A plain function that asks must become async, and then its callers must not use what it returns at once.
- No question was added, dropped or weakened.

What is different from the browser's box, and what to check at each call:

- **The page is not frozen while the question is open.** Timers run, lists are drawn again, the button that was pressed may be gone
  when the answer arrives. Use only what was captured before the question (an id in the closure), never the clicked node. A value read
  from a field after the question is read later than it used to be; the pop-up is modal, so a person cannot change the field meanwhile,
  but where it is the subject of the act it is better read first (board.js, "Take it over", reads the task's number before it asks).
- **The button is busy during the question.** `withBusy` disables it until the handler ends, so focus cannot return to it at once;
  ask.js retries for about four seconds (see "Focus after a question" in the 1.211.0 note).
- **A menu that closes after a press** must close before the action runs, or the question takes focus from an item that is hidden a
  moment later and cannot give it back (the task panel's More menu, below).

## The Board's files

| File | Calls converted | Left native |
| --- | --- | --- |
| static/js/board.js | 32 | 0 |
| static/js/board_live.js | 1 | 0 |
| static/js/board-views.js | 0 (its one question was converted in 1.211.0) | 0 |
| static/js/blockers.js | 0 (it never asked) | 0 |
| static/js/task-panel.js | 0 (two behaviour changes, below) | 0 |

board.js, by place:

- The task's pop-up or panel (`boardOpen` and its parts; 10): approve tools, decline tools, add as one task, restart with current
  settings, review again (an item only, as before), mark done, cancel, remove, allow a folder, take a folder off. Each handler already
  had the task's `id` in its closure and calls `after()` (`boardRefresh`, then `boardOpen(id)`), so the answer acts on the task that
  asked and draws that task again.
- `boardMoveToReview(id,after)` (1): called by the task's button and by the card's own button. The card is drawn again every few seconds;
  the id is an argument, so a card that is gone does not matter.
- The roster and settings (2): remove an agent, test a leader over the API.
- Work Log tools (19): adopt an evaluated route, resume releases, send without a stage, close a repair, turn a scheduled test on again
  and off, approve a scheduled test, clean up a demonstration, save an automation policy, resume past the checks, undo an import the hub
  wants confirmed (inside a `catch`), adopt routing rules, take a task over, rehearse a step that cannot be rolled back, forget this
  desktop's offline drafts, approve a remediation, send a goal to the controller, a recovery draft over a goal being edited, a controller
  draft over the steps being edited.

Three of these were not already async:

- "Forget on this desktop" was a plain function given to `bButton`; it is async now.
- `box.prepareRecovery(text)` (the planner in a recipe flow) was synchronous and is async now. Its one caller is a board button
  (`bButton('Review recovery draft',...,()=>planner.prepareRecovery(brief))`), which returns the promise and so waits.
- The `loadDraft` callback given to `rfPlanner` is async now. Its one caller, `bButton('Load into editor',...,()=>loadDraft(plan.steps))`,
  returns the promise too.

board_live.js: "Take over" in Watch and steer. `steer()` uses `t.id` from the closure.

task-panel.js (hub 1.213.0), two small changes that the conversion needed:

- `tpMore`: each item under More keeps board.js's handler, but the menu is closed and focus is put on More first
  (`show(false,true)`), then the handler runs. Before, the menu closed in its own click handler, after the item's. With the browser's box
  that order did not matter. With a question it does: ask.js opens its pop-up between the two (a promise step), takes focus from the
  item, the menu then hides the item, and after a No the keyboard was nowhere. The menu's own click handler still runs afterwards and
  does nothing more.
- `tpShow`: while a question (`dialog.ask-dialog[open]`) is open over the task, an open task keeps the shape it has. Otherwise a change
  of the window's width across 1280 px, or another draw of the task, saw "another pop-up is open", turned the docked panel into a modal
  pop-up and opened it on top of the question. The next call after the answer follows the width again.

## Tests

- portal_tests/ask_confirms_board_test.js (new): the real board.js (up to its timers), board_live.js, board-views.js and task-panel.js
  on a stand-in page, with a stand-in `askYesNo` that opens a modal `dialog.ask-dialog` and is answered by the test when it likes.
  Yes and no for mark done, move to review, cancel (task and item), restart, take over, remove, review again (no question for one task,
  a count for an item), add as one task, approve and decline tools, allow and take off a folder: what is asked (title, text, button,
  risk), that nothing is sent before the answer or after a No, and the exact request after a Yes. The same task after the board drew its
  cards again and the pressed card was gone, after another task was shown meanwhile, in the docked panel, in the pop-up and without the
  panel script. More closes first and focus is on More before and after. The panel keeps its shape under a question in both directions.
  The Work Log: save policy (the list), resume past the checks, a plan for the controller and a recovery draft (awaited). A scan: no
  `confirm(` call in static/js/board*.js, blockers.js and task-panel.js, every question there awaited, an object, and (the 33 of this
  change) with a title and a named button. Removing either task-panel.js change makes it fail.
- hub_tests/ask_confirms_board_cases.py (new, class `AskConfirmsBoardTests`): runs that test and the four below under node, and scans the
  board scripts. **It is not imported in test_hub.py yet**: add `from hub_tests.ask_confirms_board_cases import *` at its end.
- Stand-ins changed in existing tests: portal_tests/controller_plan_test.js (`confirm:()=>confirm` became `askYesNo:async()=>confirm`,
  and the two `box.prepareRecovery(draft)` calls are awaited); portal_tests/window_state_test.js (`confirm:()=>answer` became
  `askYesNo:async()=>answer`). tablet_layout_test.js and board_views_test.js needed no change (the first never presses a button that
  asks; the second already had an `askYesNo` stand-in).

## Checks run

- `node portal_tests/ask_confirms_board_test.js`, and every other portal node test that loads these files: ask_test.js (every question
  awaited, every script parses, each page's scripts fit together), board_open, board_views, catch_up, controller_plan, display_choices,
  milestone, project_objectives, shortcuts, tablet_layout, window_state, worklog_tools: all pass. `node portal_tests/private_names_test.js`
  passes.
- `python3 -B -m unittest` on `AskConfirmsBoardTests` (2 tests): pass.
- The full Python suite in the cloud copy, compared with the baseline: see the builder's report for this version.

## Risks and what was not tried

- No real browser. The stand-in models focus, modal pop-ups and the order of a press reaching an item and then its menu; it does not run
  ask.js itself together with the board (ask_test.js runs ask.js on its own page). Not seen: focus after a question asked from the docked
  panel, from the modal task pop-up and from More; the red questions at 390 px and in the light theme; a long hub reason as the text.
- The order "the question opens between the item's click handler and the menu's" is how browsers run promise steps between event
  listeners for a real press. The fix does not depend on it: the menu is closed first either way.
- The page is live under a question. On the Board nothing opens a task by a timer, so a task is drawn only by a press (blocked by the
  modal question) or by the address changing (Back, Forward, a link from outside: static/js/route.js). In that case another task can be
  on show when the answer arrives; the request still goes to the task that asked, and `after()` then shows that task again. A task
  opened for the first time while a question is open (only by the address) opens as a modal pop-up over the question, as it would over
  any other pop-up; Escape closes it and the question is there again.
- "Remove" calls `shut(d)` on the task's dialog after the answer. If another task was put on show meanwhile (the address again), that
  one is closed. Not guarded: it needs a deliberate Back or Forward during a question.
- A question waits about 150 ms after its button before the handler goes on (the closing animation), so every confirmed act starts that
  much later than it did.
- While a question is open its button shows as busy (`aria-busy`, disabled) behind the pop-up. That is what 1.211.0's conversions do too.
- Keyboard shortcuts of the page (static/js/shortcuts.js) and anything else that listens on the document were silent under the browser's
  box and are not under a question. Not looked at here; it applies to every question since 1.211.0.
- Three older questions in board.js (hub 1.211.0: end a job between hubs, rehearse losing the host, approve a drift plan) have one
  sentence and no title. They work; a title each would make them match.
- portal_tests/ask_test.js still says "`confirm()` is allowed until its own conversion" (its `NATIVE` pattern covers prompt and alert).
  Once every file is converted, add `confirm` to that pattern so a new call fails the guard. The builders did not edit that test.

## Other files

- Files and counts converted outside the Board: 126 calls in 62 scripts, none left native.
  - alerts.js to meaning.js (67): admins 6, connections 6, groups 5, git-link 4, integrations 4, marketplace 4, me 4, deploy-targets 3,
    key-hygiene 3, clashes 2, actions 2, approvals 2, data-rules 2, file-editor 2, guardrails 2, meaning 2, and one each in alerts,
    admin-api, agent-keys, allow-link, deps, encryption, handoffs, history, lessons, me-alerts, me-allow, me-chat, me-conversations, me-usage.
  - memories.js to worker-providers.js and the two separate pages (59): login-setup 7, plugins 5, peer-hubs 4, setup-discovery 4, people 3,
    usage-cost 3, offsite 2, opencode-config 2, profiles 2, provenance 2, share-links 2, sso 2, setup-guide 2, and one each in memories,
    policy-code, prompt-handoffs, readme-refresh, removal-guard-bulk, restores, routines, scim, setting-why, settings-page, skills,
    start-page, status, task-inbox, trackers, updates, usage-alerts, widgets, worker-providers.
- Calls left native: none. Because a question no longer blocks the page, values a handler read after the question are now read before it
  (project id for archive and prune, the encryption tick box, stop-all mode and reason, webhook hours, break-glass parts, role, group
  member), and allow-link.js, me-allow.js and the per-file Remove in history.js stop with a message if the request on the page changed
  while the question was open. The file editor has a new `edCloseGuard`: Escape with unsaved text asks "Discard your changes?", and if the
  browser closes the editor anyway it reopens with its text (reasoned from the HTML spec; try Escape three times in Chrome, Firefox, Safari).
- Stand-ins changed in existing tests, and new test files: `confirm` became an async `askYesNo` in clashes_page_test.js,
  approvals_widget_test.js, diff_view_test.js, maintenance_test.js, worker_providers_test.js, widgets_test.js, setting_why_test.js;
  undo_test.js pins the awaited question for a shared widget; hub_tests/allow_links_cases.py (two asserts) and restore_file_cases.py (one)
  pin the awaited question in place of `confirm(`. New: portal_tests/ask_confirms_am_test.js and ask_confirms_nz_test.js (both run from
  hub_tests/ask_confirms_board_cases.py). portal_tests/ask_test.js now refuses `confirm(` too, so a native box cannot come back.
- Still to check in a real browser: focus after a question asked from a button that is disabled while its handler runs (busyHandler):
  ask.js may find no opener to return focus to; and Escape pressed twice over a question that sits on another pop-up.
- Seen from here and not converted in this branch, because it is outside the Board's files: static/js/task-inbox.js has one `confirm(`
  call (the task inbox on the Home page). Check that one of the other branches took it.
- Python cases that assert `confirm(` is in a script (hub_tests/allow_links_cases.py for allow-link.js and me-allow.js,
  hub_tests/restore_file_cases.py) and node tests that pass `confirm` as a stand-in (approvals_widget, clashes_page, diff_view,
  frontend_fixes, maintenance, setting_why, undo, widgets, worker_providers) belong to those files' conversions.
