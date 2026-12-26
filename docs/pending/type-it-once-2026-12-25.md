# Type it once, 2026-12-25

Hub 1.305.0, no client change. Guide: docs/my-words.md. Somebody who never uses it sees one panel in Settings, General, one line in the "?" sheet, and the words beside Add.

## What changed

- New: hubstore/my_words.py (table `my_words`), hubweb/words_ops.py, static/js/drafts.js, my-words.js, use-again.js, hub_tests/my_words_cases.py, portal_tests/type_once_test.js and
  type_once_live.js, `type_once_pass` in portal_tests/layout_check.py.
- Drafts that lived in memory (task-panel.js, board-edit.js, memory-keep.js, polish.js, the Add box in board.js) now go through wdStore or wdDraftPut into this browser's storage.
  New: a new memory, routine, saved prompt, quick task, Request changes.
- memory-keep.js: when the memory changed on the hub since you typed, your text is offered; before it was dropped.
- board.js: the project a new task starts with, `given.keep` and `given.priority`, Use again, the project and files in the draft. detail.js, route.js: the tab a project opens on.
- talk.js: Edit and send again. prompt-handoffs.js: a row's More. prompt-blanks.js: pbAsk can answer the finished words.
- The neighbours' lists: data_rules.py, key_moves.py, admins.py, access.py, operations.py, sso_ops.py, store.py.

## Choices

- The list opens only when / is typed, in boxes named in one line (WD_BOXES). Nothing is chosen while the word is a usual folder name.
- A draft keeps its own project, also when Add is opened from another project: its line and the words beside Add name it.
- Closing Add, a routine or a quick task keeps the draft; Back in Edit task drops it, as before.
- A press on a failed deploy or on work not saved still opens Overview, whatever tab was used last.

## Checks

- hub_tests/my_words_cases.py: 11 tests, also on a private PostgreSQL 16. The page test plays what must never open the list, blanks, late and refused answers, another account, a full
  browser. The live test types, loads the page anew and sends, over a real local server.
- The classes of about 90 neighbouring test files, each file in a process of its own: all pass. The whole suite in one process was not run here.

## Untried

- No real browser: where the list stands, the on-screen keyboard of a phone, Escape inside a pop-up, Undo after a text went in. `type_once_pass` looks at the first and third.

## Risks

- An on-screen keyboard that sends no input event for / opens no list; everything else works as before.
- Unsent words lie in the browser's storage for up to 30 days. Signing out does not clear them.
