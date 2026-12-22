# Board and task detail (UI-02, UI-06 part 1), hub 1.195.0 - 2026-12-21 (Claude Duet)

What changed: static/js/board-views.js (new, loaded after board.js) wraps boardPanel, boardCard, boardRefresh and boardOpen: Board or List
over the same cards (narrow windows start on List, choice in localStorage aihub.board.view); a three-line card (title, project and who has
it, one status in words with a mark) with the other lines folded in Card detail Standard and Compact unless they are an alert; a tick box
beside each card for Select (Set task group, Pause, Resume, with a preview of what changes and what is left out); the task pop-up starts
with What happened, What is blocking it and What you can do, shows last check-in and last output apart, folds History, adds Check again,
Previous and Next, docks at the right from 1280 px, and opens with a Retry when board_task_get fails. Styles at the end of static/style.css.

How it was checked: portal_tests/board_views_test.js (status words, card structure with nothing pressable inside the card button, bulk
plan, pop-up summary, folded history, Previous/Next order, the partial-failure pop-up); the existing board_open_test.js and
home_board_test.js; the full suite; the layout check on eg-server (board at 2560, 1400 and 390 px, dark and light).

Open: not tried in a real browser by a person; the docked pop-up and Select only run in a browser. Risks: Standard now hides the
size/priority and phase lines (Detailed keeps them); a project name shows only once the project list is read.

Next action: open the board on a phone and on a wide desktop, switch Board and List, open a card, use Previous and Next.
