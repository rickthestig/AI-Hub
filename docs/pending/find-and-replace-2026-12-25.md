# Find anything, replace everywhere, 2026-12-25

Hub 1.300.0, client unchanged. Files by name in Jump to, Recently opened, a search that narrows and remembers, and find and replace in one project. Guide: docs/find-and-replace.md.

- New: hubstore/find_files.py (five reads, no table), hubweb/find_file_ops.py, static/js/find-names.js, search-narrow.js, find-replace.js, hub_tests/find_files_cases.py,
  portal_tests/find_test.js, `find_pass` in portal_tests/layout_check.py.
- Hooks: static/ui/command-palette.js (files among the lines, the recent ones, `AIHubUI.jumpAgain`), route.js (`#projects/find/...`, what was opened), projects.js (runSearch asks `fdAsk`),
  search-all.js (line numbers, how far a search came), file-explorer.js (`fdFiles`), index.html, style.css (one block at the end), admins.py, operations.py, store.py, hubstore/__init__.py, test_hub.py.
- A replacement is saved by `patch_files` without merge, after a dry run and `check_interference`, or sent with `propose_change`. Undo is the reverse edits with merge.

## Checks

Store: names, exact text, 150 made-up texts with odd line ends there and back, a project that moved on, locks, the hub's part, filters, roles, keys. Page: Jump to, address, reload, kept and
earlier searches, ticks, two presses at once, a lost answer, a stale revision, a refusal, review, Undo once; and the main flow against a real local hub over /api/rpc.
Speed on a made-up hub of 200 projects and 50,000 files (SQLite): a name 5 to 50 ms, the first one 32 ms; exact words in all 50,000 files 0.8 to 1.2 s; one project of 250 files 21 ms.

## Not tried for real

- A real browser before the layout check, a phone, a screen reader. PostgreSQL: only by the way the SQL is written.

## Risks

- A browser keeps the names of what was opened (30) and the last five searches, under the account. On a shared account they are shared.
- An exact search over every project reads the files each time. It stops after six seconds and says so; on a hub with encryption at rest it gets less far.
- With a filter on, notes are looked for among the 2,000 newest checkpoints of the whole hub, as before.
- The file lists kept in memory end at 400,000 paths.
- Ctrl K and then Enter with nothing typed opened Home before; it opens the last thing now, once something was opened.
