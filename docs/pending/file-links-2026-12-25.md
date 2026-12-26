# A link to one file (hub 1.298.0)

A file that is open large, and a canvas, have an address like a board task has. No new table, no new operation, no client change.

## Files

- New: `static/js/file-link.js`, `portal_tests/file_link_test.js`, `hub_tests/file_link_cases.py`.
- A few lines each: `static/js/route.js` (`#file/<project>/<path as one part>` is a pop-up over a page), `files.js` (says what the pop-up shows), `canvas-edit.js` (says when a canvas opens,
  closes and is first saved; Copy link), `view-link.js` (names the file), `static/ui/project-order.js` (a pin draws the groups again), `static/index.html`,
  `portal_tests/layout_check.py` (`file_link_pass`), `test_hub.py`.

## Decided here

- An address opened cold shows the project's Files under the file. Forward opens the file over the page it was opened from.
- Back from a file to the page under it only closes the pop-up. The project is not loaded again, so the folder and the scroll stay.
- No address for an older revision, a file opened from inside another pop-up (a canvas's card, say), a canvas that was never saved, and the code editor.
- A canvas opens from its address to look at. Edit brings back a draft, as always.
- A canvas with changes that are not saved stays open when Back is pressed or another address is opened, and a word says why.

## Checks

The real route, file pop-up and canvas scripts on a stand-in page with a history like a browser's: names with # % ? / spaces, brackets and Japanese; Back, Forward, reload, cold; gone, no access, no
name, a hub that is away, late answers; unsaved changes. The sign-in's way back, with addresses elsewhere still refused.

## Not tried

A real browser and a phone: `file_link_pass` in the layout check is the first.

## Risks

- A sign-in comes back to an address of up to 300 characters, and through a team or own provider 130, as before: after one, a very long file name lands on Home.
- Two things the browser check of 1.296.0 showed: a week's title now reads in the order the language has (it said "Week of 13 to December 19"), and its own passes for the widgets Quick notes and Day by day.
- A name moved in the project breaks its links. The message says so.
