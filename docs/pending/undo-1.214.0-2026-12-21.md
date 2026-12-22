# Undo instead of "Are you sure?", hub 1.214.0 (2026-12-21)

From the quality-of-life audit (docs/audits/qol-2026-12-21/usability.md: Q-31 and feature idea 2). Slug: undo.

## The choice: a delete on the hub that keeps a copy, not a delete held in the browser

The task offered (a) a server-side soft delete and (b) holding the delete in the browser until the message leaves. This is (a), in the form
of a bin table rather than a "deleted" mark on each row:

- The delete runs at once, in the same transaction and after the same checks as before. With `undo=true` it first copies every row it is
  about to remove into `undo_bin` (JSON, every column) and answers with a token. `undo_restore(token)` puts the rows back in one
  transaction.
- Why not a `deleted` column: memories alone are read by about fifteen modules (search, brief_me, the meaning index, the tidy-up queue,
  the weekly check, project state, exports, restores, counts, lessons in prompts). A mark would need every one of them, and every
  future reader, to remember to skip it; one that forgot would show an agent a deleted memory. With the bin nothing reads the deleted
  rows, so every reader agrees by construction, on SQLite and PostgreSQL alike.
- Why not (b): agents and other browsers would still see the item for ten seconds, and a delete that lives in a tab can be lost with
  the tab (keepalive requests are best effort) or sent twice.
- The same mechanism serves all four kinds. A lesson is "dropped", not deleted (its row stays, state declined), so its bin row holds
  only the state it had; Undo sets it back.

## Files

- hubstore/undo.py (new; in store.MODULES before memory): table undo_bin(n, token, kind, label, project, person, who, at, payload);
  undo_kind (each area registers how its items come back), undo_keep, undo_rows, undo_put, undo_purge, undo_tick, undo_forget,
  undo_restore (portal) and me_undo_restore_of (a person's own page). UNDO_KEEP is 3600 seconds.
- hubstore/memory.py: memory_delete(undo=False). Kept only for the portal's own deletes (author web); a key's delete, and so the MCP
  tool, is as before. _memory_snapshot/_memory_keep/_memory_put keep and restore the row and its memory_marks row (used, uses, reviewed).
- hubstore/routines.py: routine_delete(undo=False); UNDO_TABLES lists the tables whose rows go with a routine; hubstore/recipes.py adds
  recipes and recipe_runs. TICKS gets undo_tick, so the bin is cleared by the background look that already runs every 30 seconds.
- hubstore/widgets.py: _wg_delete(undo), widget_delete(undo), me_widget_delete_of(undo); _wg_snapshot keeps the row, whether it was
  locked, and its place and size in the hub-wide layouts and in each person's stored layout; _wg_restore puts them back where the
  layout no longer has it.
- hubstore/lessons.py: board_lesson_decline(undo), _decline(undo), _undrop.
- hubstore/revisions.py, hubstore/data_rules.py: a deleted project or person takes its bin rows.
- hubweb/operations.py: ADMIN undo_restore. hubstore/admins.py: undo_restore in _EVERY (any admin role may call it; the store refuses
  what is not theirs) and ADMIN_ACTOR_OPS. hubweb/sso_ops.py: me_undo_restore, me_widget_delete(undo). hubweb/audit_web.py: `restored`
  and `undo` are kept from an answer, so the trail names what came back and ties a delete to its undo.
- static/js/undo.js (new, before memories.js): undoText, undoDone, undoOffer. static/js/memories.js (memoryDeleted, the Delete button),
  memory-tidy.js, routines.js, lessons.js, widgets.js (its own deleted(), since a person's page has no shared message helper),
  audit.js (the words for undo_restore).

## Rules it keeps

- Legal holds: `hold_refuse` runs before anything is kept, so a held project's memory still cannot be deleted. A hold placed after a
  delete: when the bin row is cleared it is first copied to hold_copies (tbl undo_bin). A restore only adds rows.
- Who may undo: owner=True kinds (memory, routine, lesson) need the hub's own account or a co-owner; a widget needs the same person.
- The memory review rule: a hub-wide delete that waits for approval deletes nothing and keeps nothing; the portal says it waits.
- The removal guard is about files and revisions and is not involved. Exports, backups and counts read the live tables, so a deleted
  item is in none of them; the bin itself is in the database file, so a backup taken within the hour carries it and clears it later.
- Encryption at rest: none of these rows is one of the encrypted fields; the bin holds the stored values unchanged.

## Checks

- hub_tests/undo_cases.py: UndoStoreTests (10), UndoPeopleTests (3, over HTTP with team sign-in), UndoPageTests (2). Also run once on
  PostgreSQL here (AIHUB_TEST_POSTGRES=1, UndoStoreTests): passed.
- portal_tests/undo_test.js, private_names_test.js, widgets_test.js, polish_test.js: passed.
- The neighbours (memory, memory tidy, routines, recipes, widgets, lessons, legal holds, data deletes): passed.

## Risks and what was not tried

- No real browser: the message inside a closing pop-up (the memory pop-up shuts while the message is raised; base.js moves the message
  area back to the page on close), three messages stacked on a phone, the Undo button's focus ring.
- A restored routine whose time passed while it was deleted runs once at the next look, like a time missed while the hub was down.
- A hub-wide layout an owner rearranged between the delete and the Undo gets the widget back at its old position in the new order.
- recipe_flows rows are not removed by a routine delete (before or now), so they are still there when it comes back.
- An older hub version after a rollback ignores undo_bin; rows left in it are simply never cleared until the newer version runs again.
