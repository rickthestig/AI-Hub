# Reviewing changes: reading order, marks, notes on a line, named revisions, tables and notebooks, 2026-12-22

Hub 1.243.0. No client change. Guide: docs/reviewing-changes.md.

## What changed

- hubstore/review_guide.py (new): one change (an Approvals item, a board task, or two revisions) in reading order by rules, reading marks per account.
  Files are looked into within 24 MB and about two seconds; the rest are placed by name and fetched when opened. A mark holds a fingerprint of both sides.
- hubstore/review_notes.py (new): notes on lines, found again by their lines and the ones around them. Sending uses decision_request_changes and
  board_task_reply; with start_task, board_task_add. Notes are claimed first (state sending), so two presses send once; cut off sends are drafts again after ten minutes.
- hubstore/review_store.py, hubstore/revision_names.py (new tables review_reads, review_notes, revision_names). Listed for project delete and export,
  person delete and export, hourly tidy, legal hold copies (notes), and the restore of a deleted project (names).
- hubstore/revisions.py: pruning by hand and weekly leaves named revisions whole (named_kept in the answer). hubstore/search_all.py: notes also match a
  revision's name (label). hubstore/projects.py: history rows carry name.
- hubstore/reviews.py: _review_sides taken out of _review_diff, same answers.
- Operations: review_guide, review_file, review_mark, review_note_save, review_note_delete, review_notes_send, revision_name_set (portal), and
  me_review_guide, me_review_file, me_review_mark (a person's own page, only for what waits for their yes).
- static/js/guided-review.js, static/js/file-views.js (new); history.js, approvals.js, review-surface.js, me.js, board.js (one line), files.js,
  search-all.js, actions.js, shortcuts.js, prefs-sync.js, style.css, index.html, me.html.

- Added after the first build: a decided change is read only by who may read its project (a waiting one by every admin role, as in Approvals). Notes not
  sent are named before Approve and Decline (review_drafts, gvBeforeDecide) and show on the author's next change (_rvn_left). A reply that went to a board
  task stays sent when the decision's own history cannot be written. All notes of a file are placed in one pass over it (rvn_lines); of lines that stand
  more than 400 times, the places nearest to the note and beside its old neighbours are looked at. No Change button on a note whose file left the change.

## Good to know

- Board work that waits for a yes: the board gives its agent nothing new until that version is decided, so notes sent then wait with the task. The page says
  so and offers to decline that version; this is how a reply on such a task already behaved.
- The decision page used to cut a change after 40,000 characters. The guided view fetches the files past that when they are opened.
- PDFs are not shown inside the page: the portal's rules allow no plugin (object-src 'none'), the proxy templates forbid framing (X-Frame-Options DENY),
  and browsers do not run their PDF viewer in a sandboxed frame.

## Checks

- hub_tests/guided_review_cases.py: 27 tests (order, marks, notes, board flow, roles over HTTP, names, pages). portal_tests/guided_review_test.js and
  file_views_test.js. One pass over a real local server with the real page scripts: compare, mark, note, start a task, decision page, note to the author, name, table.
- Whole suite after the additions: 2964 tests, one skipped, only the 7 known failures (EndToEnd over MCP).

## Untried

- A real browser and a phone: look, sticky send bar, selecting lines by touch. PostgreSQL (plain SQL, not run). How the question before Approve looks. A change of thousands of files on a live hub.
