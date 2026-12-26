# Test drive: projects and files (hub 1.307.0, 2026-12-26)

Faults found by hand in a real browser (F1 to F19), fixed one by one. No new setting, table or client change.

## What changed
- F1: a file opened at a line keeps each line in one block; its number stands beside it (static/style.css `.fd-code`).
- F2: Continue this project, the project cards, brief_me, project_state and the start page's next steps go on from the newest real work (new: hubstore/real_work.py; `work` in
  get_project, `last.revision` in list_projects, `next_revision` in project_state.latest). Own saves are known by device and event id, a README refresh by its board task.
- F3: file_edit_access says `locks_refuse`; the editor, the canvas and rename or move stop only whom the hub refuses. The save rule itself is unchanged.
- F4: the second half of a double-click in the Explorer is left alone when another row stands there by then.
- F6: Go to the latest in the banner; New file is hidden on an older revision. F7: `paneShow` (helpers.js) scrolls the pane, and the page only when the line is still out of sight.
- F8: New file asks the same rule for a name as Rename (`fmNameWhy`). F9: `projectRevisionSaid` after a ticked box. F10: the saved file keeps its mark in the Explorer.
- F11: File, History, View names the revision and date; session ids are gone there. F12: "Policy saved." F13: the title in the pop-up's head.
- F14: the two offers under the search results take the whole row; a hit on a checkpoint opens History. F15: deleted notes leave the lines. F16: only ticked places are struck through.
- F17: a table heading stands over its numbers. F18: the policy in plain words, the same dates as the dry run, the weekdays in one row.
- F19: "1 project" in the graph, "rule" in Copy; Write it up reads the README without Markdown and HTML marks and leaves out undone saves; locks in the review in local time.
- New project: the words under Starter files follow the choice.

F5 (messages over a pop-up's buttons) is fixed with the board.

## Files
hubstore/real_work.py (new), projects.py, briefing.py, project_state.py, start_page.py, file_edit.py, automation_control.py, project_copy.py, write_ups.py, __init__.py, store.py.
static/style.css and static/js: actions, board, canvas-edit, detail, file-editor, file-explorer, file-manage, file-notes, file-tree-view, file-views, files, find-names, find-replace,
helpers, long-text, markdown, md-ticks, projects, search-all, setting-why, views, who-wrote. Guides: start-pages, file-editor, write-it-up, ui-redesign, the copy guide.

## Checks
portal_tests/files_found_test.js (new, run by SmallsPortalTests) and additions to the tests of each part; each new test fails on the code before. layout_check.py find_pass says how many rows
the opened line takes.

## Untried
All of it in a real browser; F2 on a hub that keeps its data in PostgreSQL.

## Risks
- A next step stays until somebody names a newer one, so it can be old: its revision stands beside it.
- Work is looked for in the last 60 revisions.
- An undone save is known for undo in the portal, whole restores and single revisions taken back out; saves of a board task that was taken back out may still be listed (the task is not).
