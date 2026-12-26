# What a look in a real browser showed, 2026-12-25

Hub 1.306.0, no client change. Guides: docs/easier-to-read.md, docs/day-by-day.md. The live hub (1.299.0) was gone through in the owner's Edge at 2515 px.

## What changed

- New: static/js/md-html.js (loaded before markdown.js on the portal and me.html), portal_tests/md_html_test.js, portal_tests/parts_and_notes_test.js.
- markdown.js: the tags of md-html.js as part of the inline pattern and of mdBlocks, `align` on headings, a table without a heading row. md-ticks.js counts boxes inside the new blocks.
- style.css: words in a table's cells break only when they must (`overflow-wrap:anywhere` made a column one letter wide).
- history.js, day-by-day.js, helpers.js, hubstore/day_by_day.py: the parts of one save as one line. Same key, same words, same M; other revisions may lie in between.
- state.js: more than five waiting notes are a sentence and a part that opens.
- hubstore/tasks.py, tasks_claim: a project's next revision is handed out when the one before it is finished, so later saves fold into it. Seven saves made seven deploys of 5 to 20 minutes each. An action or a roll-back asked for after a waiting revision waits with it (it would have run on the older files and been recorded for the newer revision).

## Choices

- Nothing of the file reaches innerHTML. A tag gives an alignment, a width, an address that goes through mdTarget, or whether a part is open; the rest is dropped. A tag that is not known or never closed stays text.
- An action asked for after a waiting revision runs after it, on the newer files; checks still run at once.
- colspan and a table inside a table are not drawn. A table inside a table stays text.
- A computer that dies while it deploys keeps the project's next deploy waiting until its task is handed out again (30 minutes).

## Checks

- hub_tests/easier_to_read_cases.py, deploy_cases.py, day_by_day_cases.py, portal_data_cases.py and the page tests; text made to be slow is read in under a second or so.

## Untried

- No real browser has seen it yet; the look at the live hub after the deploy is the next step.

## 1.306.1: what the deploy's browser found

The first full run of the layout check over 1.300.0 to 1.305.0 (revision 1506, 1192 views, 4 minutes in parts) stopped the release for one thing and told of two true faults.

- An open menu over the buttons behind it was reported as an overlap. PROBE compares a menu's buttons only with each other now.
- style.css: with a finger as the pointer every text field is 16px, the layers under the editor's text were 13px from 641 px on. The size stands on the box now, for both.
- file-editor.js, editor-tools.js: a draft that comes back goes on under the session it was typed in, so its lock is still yours.
- layout_check.py: a pass that stops says what stood in the way of the press (`why`).

## 1.306.2: messages after a pop-up closes

Reported by Erek on 1.299.0. base.js shows messages inside the pop-up in use (since 1.210.1); widgets.js empties its pop-up on close, before base.js could take the message area back, so `#notice` left the page and `notice()` threw on every later message.

- `noticeBox()` keeps hold of the area and brings it back; an observer does so as soon as a pop-up clears itself.
- Error texts that come from a script fault are replaced by one plain sentence (`plainError`).
- Tests: portal_tests/widgets_open_test.js switches a widget nine times over three openings (fails on 1.306.1), polish_test.js, and the widgets pass of the layout check switches one in a real browser with a reload between.
- Risk: low. A hub answer that reads exactly like a script fault would be replaced too.

## 1.306.3: the first tap after typing on a phone

The layout check's search pass at 390 px found it: the press on More filters reached `.toolbar`. nav-simple.js took `nv-typing` off on `focusout`, which comes at the mousedown of the tap, so the menu row was back (and the page lower) before the mouseup. It now goes 300 ms after the press has ended.

- Test: portal_tests/look_three_test.js; in a real browser the search pass at 390 px.
- Risk: low. Not tried on a real phone.
