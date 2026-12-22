# What the portal shows is what the hub holds now (hub 1.231.0), 2026-12-22

From the portal audit of revision 981 (findings N2 to N5, H1, Q-08, Q-09, Q-14, the board redraw and the lists that end silently). Portal
work, with one new read and one optional argument on the hub. No schema, client, default or permission change.

## What changed and where

- **Late answers (N2).** static/js/helpers.js `projectStill()` (taken before a request, asked after it), `projectReload()` (opens a project
  again after a save only while it is on screen) and `projectDraftSent()`. Used in actions.js (figures, prune preview and prune, archive,
  delete), handoffs.js, history.js (a comparison carries its own project, and names it), files.js (sizes), projects.js (checkpoint form),
  people.js (members), state.js and start-page.js. The prune question names the project; if another project is opened while a prune
  question is up, nothing is pruned.
- **Project Settings (N4).** detail.js `PROJECT_PANELS` and `projectPanelsBlank()`: opening another project hides and empties every panel
  that belongs to one project; each panel's own script shows it again. handoffs.js: a refused list of computers no longer keeps the
  access switches away (a line with Retry instead); `renderDetailExtras` uses allSettled and says once what did not load.
- **Task panel (N5).** board.js `boardOpen(id,{again})`: the card pressed last wins, an action's redraw is skipped for a task that is no
  longer wanted, a tools list being edited is left alone. A call that drew nothing answers `false`; board-views.js, task-panel.js and
  view-link.js stop on it. task-panel.js keeps the other typed boxes per task (`tpBoxes*`).
- **Home (N3).** catch-up.js: once a minute, only on Home, open sections stay open, waits while the keyboard is in them, "50 or more".
- **Typed text (Q-08, Q-09).** static/clashes.js keeps text per clash, file and part, blocks Land it while some is not kept, shows text of
  a part that moved to copy it, and asks before leaving the page. lessons.js keeps rows and settings that are being edited.
- **Board redraw.** board.js `boardPut`, `boardSig`, `boardCopy`, `boardKeepFocus`, `boardPressOver`; the 20-second refresh runs only where
  `board_stamp` gives no answer, and a stamp counts as seen only once it was drawn.
- **History (H1).** hubstore/projects.py `project_history(project_id,before,limit)` (ADMIN, READ_OPS, not audited, a demo visitor's read);
  history.js: Show older revisions, Open revision.
- **Roles and access (Q-14).** helpers.js `choiceAsk()`; people.js, groups.js, connections.js. Also connections.js: limiting a key or an app to
  granted projects (and lifting it) asks, and so does declining a held deploy.
- **Lists.** helpers.js `listN`, `listWant`, `listEnd` (Show more, or "Newest N shown"): Quick tasks (`waiting_first`), a project's handoffs,
  Status's device tasks and handoffs; files.js file history. projects.js: filter from nine projects on, sort menu in the default look under
  `aihub-project-sort`. skills.js: 60 cards at a time, filter waits 120 ms.

## Checks

hub_tests/portal_data_cases.py (new): node tests project_race, catch_up_stay, task_panel_last, board_redraw, history_pages, lessons_keep,
role_menus, list_ends and long_lists (portal_tests/, all on portal_data_env.js), and store tests for the paged history and the quick task
order. portal_tests/clashes_page_test.js has the clash screen's new part. Changed on purpose: ask_confirms_am_test.js (a prune is dropped when
another project was opened meanwhile, an archive does not pull you back), ask_confirms_board_test.js (the task opened last stays),
catch_up_test.js, diff_view_test.js. Whole suite in the cloud copy: 2,534 tests, the 7 known over_mcp failures and no other.

## Risks and what no test shows

- Not seen in a real browser: the look of the filter row, Open revision and Show more at 390 px and in both looks; the browser's own focus and
  click behaviour when a card is moved; the leave-page question on the clash screen.
- static/js/route.js must skip an answer of `false` from boardOpen (feat/portalnav's boardOpen wrapper does). Without that, the address can name
  the task whose answer came late.
- A project opened by number that was pruned says so and stays where you were.
- Left out: filters and searches in the page's address (Q-13), which needs route.js.
