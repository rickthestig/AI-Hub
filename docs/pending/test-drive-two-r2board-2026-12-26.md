# Second test drive, projects, files and the Board (hub 1.312.6)

Faults N1 to N12 of the second look in a real browser, and what the first look left partly (next steps after an Undo, pages that jump, a list that needs Ctrl).

## What changed

- **N1.** `board.js` `workLogTask`: the way back is put in its own paragraph; `append()` answers nothing. A test looks through every script in static/ for something asked of such an answer.
- **N2.** `server.py` `_own_pages`: every html file in static/ (found by looking) gets `?v=` on its own scripts and styles, and those files count for the version. A caller that is no browser
  still gets the file as it is.
- **N3.** `static/js/newer-revision.js` (new): "Revision N is there. Show it". Reads one row of `project_history` every 30 s while the tab and the newest revision show. No redraw by itself.
- **N4.** `helpers.js` `paneShow` knows `start`, `paneOf` finds what scrolls; Contents, footnotes and links to a heading use it. Contents marks the last heading that reached the top, follows
  whichever part scrolls, and decides open or folded once it has a width. A link to a missing heading says so.
- **N5.** `file-editor.js` `edWarned`: a save over a lock is an ordinary message, local time, no session id; also in the canvas, Rename and Move, Find and replace.
- **N6.** `search_all.py`: a hand-off's title is its first line; a word under four letters counts as a word of its own; the exact words count more the more there are. What is found is unchanged,
  only the order, the snippet's place and the marks (`files.js` `markWords`).
- **N7.** `people_tasks.py`: only work that is with an agent counts as gone out.
- **N8, project Settings.** `style.css`: buttons inside a pop-up's form get the same padding; a fold or box keeps clear of buttons above it.
- **N9.** `real_work.py` `rw_undone`: a portal Undo and what it undid are passed over (known by its event id). Write it up uses the same function.
- **N10.** Changes and Fixtures say what to do when there is nothing to choose; Fixtures' boxes have names. A queue that is on can still be turned off.
- **N11.** The routine form in a project says whose the routine will be, on the button too.
- **N12.** A form's error leaves with its form (`base.js`); a finished or cancelled task has no blockers; the Board's line; deploy time and doubled words in the task log (`work_log.py`,
  `wlSaid`); "Settings, Security" once; days in Write it up are the reader's (`tz`, `utc_offset`, optional); `get_project` gives `selected_created` for an older revision; no red message
  beside the sign-in window (`reauth.js`).
- Give someone a task: boxes to tick for the work that waits, as in Add to the board.

## Checks run

`hub_tests/test_drive_two_board_cases.py`, `portal_tests/test_drive_two_board_test.js`, `StaticBundleAndCacheTests`; all portal tests (same failures as the tree before, all of them for want of an
argument or a file) and the whole suite once: 4555 tests, two of them failed for these changes and are put right (run again with their classes), the other seven are the known
`..._over_mcp` cases.

## Untried

Nothing was seen in a real browser. `layout_check.py` opens a task's page in the Work Log and looks at the mark in Contents, in advisory lines.

## Risks

- N3 adds a small read every 30 s per open project page.
- The order of search results changes for searches with short words or several words.
- The other lists that need Ctrl (projects of an agent, of a cloud agent and of a webhook, preferred routes) are as they were.
