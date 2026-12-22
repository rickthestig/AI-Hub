# Memory history (2026-12-22, built on revision 981)

An agent that saved a memory under a name already in use erased what was there, with no copy and no word about it; a save in the portal's pop-up
did the same to what an agent had written since the page loaded (audit N1). Page for users: docs/memories.md.

## What changed

- hubstore/memory_versions.py (new, before memory): tables `memory_versions` (the text a memory had, when saved and by which key, when, how and by
  which key it went) and `memory_writers` (which key saved a project's memory last; the table memories never had an author). Newest 20 of each
  memory, a deleted one's for 30 days.
- hubstore/memory.py: `_memory_write` and `_memory_drop` are the only two ways a memory's text is replaced or removed; memory_save, memory_delete,
  memory_batch, an approved change (reviews.py) and a restore from a backup (restores.py) go through them. memory_save answers replaced and
  previous, and takes `base` (portal only, not in the MCP tool). memory_catalog rows have base, and a project memory's author when known.
- hubstore/memory_history.py (new, after access): memory_history (OPS and an MCP tool, read), memory_deleted, memory_version_restore,
  memory_history_clear (ADMIN, owners), and me_memory_history, me_memory_deleted, me_memory_restore for a person's own page.
- memory_keep.py: a rename takes the versions along, a move leaves them (marked moved), an import passes base.
- data_rules.py: the hold trigger on memory_versions, the hourly tidy, `memory_versions` in a project's export, a line on Settings, Data. revisions.py:
  deleted with the project. restores.py: a project brought back gets the versions its backup had.
- static/js/memory-history.js (new): History in the pop-up, Recently deleted, the question when a memory changed meanwhile. Hooks in memories.js,
  memory-keep.js; me-memories.js and me.html for a person's own page.

## Choices

- Undo and Recently deleted: an Undo removes the version its delete made, so nothing is offered twice. Restored from the list first, the Undo says the
  memory was saved again.
- An agent's key reads versions only of a memory that is still there, and only those since its last deletion or move, so a name used again does
  not open a deleted text. The same for a person who may read but not save there. Deleted ones are for people. A memory an owner brought back
  starts with no earlier versions for them.
- A move leaves the history behind: the new place may have other readers, and only the present text went through its secret checks.
- A restore does not bring back how often a memory was found or when it was confirmed (Undo within the hour does).
- "Remove for good" exists because a secret saved in a memory would otherwise stay readable in its history. Owners only, asks first, in the audit trail.

## Checks

- New: hub_tests/memory_history_cases.py (19 tests: store, base, holds and tidy, export and deletion, backup restore, people over HTTP) and
  portal_tests/memory_history_test.js (node, a stand-in page). audit/server/mem.py and audit/portal/mem.py: the old text is now kept; with base, as the portal
  sends it, the stale save is refused.
- Whole suite (2448 tests, 2 workers): the 7 known EndToEnd over_mcp failures, and two in tests that this change then corrected and that pass
  since (a check that read every deleted memory instead of its own project's; the weekly check's "no delete here" text match).
- The memory, undo, retention, restore and review tests also on PostgreSQL 16 (private server): all pass.
- An older hub (revision 981) started on the new database and back again.

## Untried

A real browser (none here): the pop-up's History, the two-texts question and Recently deleted, wide and at 390 px, in both looks.

## Risks

- A text saved over or deleted to get rid of it now stays: up to 20 versions, or 30 days. docs/memories.md and docs/security-overview.md say so.
- Rolling back: an older version starts and ignores the two tables; what it replaces is not kept, and a deleted project's versions stay until the
  newer version runs again. Tried both ways on SQLite.
- The project memory save now takes the write lock before it reads (BEGIN IMMEDIATE), as hub-wide saves did.
