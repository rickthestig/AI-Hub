# Memory housekeeping, hub 1.215.0 (2026-12-21)

From the quality-of-life audit (docs/audits/qol-2026-12-21/usability.md: Q-03, Q-19 and feature idea 8). Slug: memory-housekeeping.
Builds on 1.214.0 (hubstore/undo.py): a batch delete is kept under one undo value.

## Files

- hubstore/memory_keep.py (new; in store.MODULES right after memory): memory_rename, memory_move, memory_batch, memory_import. No new
  table. A rename is an UPDATE of the name (the date, the author and the text stay) plus the memory_marks row; a move is an INSERT in
  the new scope with the old values and a DELETE in the old one, plus the marks row. _mk_lessons_follow keeps board_lessons rows (state
  accepted) pointing at the memory. Checks come before the first write in every path, so a refused item leaves nothing half done inside
  a batch's single transaction.
- hubweb/operations.py: the four as ADMIN (not in OPS or DEVICE, so no key reaches them; not in admins.ROLE_OPS, so owners only).
  hubweb/audit_web.py already keeps `changed` and `undo` from an answer; each operation answers a short `changed` line for the trail.
- static/js/memory-keep.js (new, after memory-tidy.js): sort, the first 60 and Show more, tick boxes and the selection bar, export,
  import with its preview, the Name and Where it lives fields, Save, and unsaved changes kept on close. Every name starts with memoryKeep.
- static/js/memories.js: three hooks in renderMemories (memoryKeepPage, memoryKeepCard, memoryKeepAfter), one in showMemory
  (memoryKeepOpen), Save through busyHandler and memoryKeepSave, memoryKeepForget before a delete closes the pop-up. Each hook is called
  only when the function exists, so the page still works without the new script.
- static/js/prefs-sync.js: aihub-memory-sort joins the synced keys. static/js/audit.js: words for the four operations.
- static/style.css: one block at the end, "Memory housekeeping (hub 1.215.0)". static/index.html: the script tag.

## Choices

- A card stays a button, so its tick box is beside it in a wrapper (div.memory-pick), not inside it.
- "Select all shown" ticks the cards drawn, not every match further down; the count says how many selected memories are not shown.
- A batch decides each memory by itself (done and failed lists) rather than all or nothing, so one held project does not block the rest.
- Import writes through memory_save, one memory at a time: the secret checks, the hold triggers and the limits are exactly a save's.
  `replace` must name each memory to overwrite; the preview (dry_run) is recorded as a read. The portal is warned by the secret checks
  and never refused, as for memory_save from the portal.
- Moving out of a project under a legal hold is refused like a delete; renaming inside one is allowed like saving over (the hold's
  trigger keeps the row as it was); moving into one only adds.
- Project memories have no author column, so a memory moved to hub-wide gets author web, and one moved to a project drops its author.
- The pop-up never asks "Discard?": unsaved changes are kept per memory for the visit and offered back (Keep editing, and on reopen),
  unless the memory's text changed on the hub meanwhile.
- Markdown export puts each text in a fenced block longer than any run of backticks in it, so any text reads back unchanged.

## Checks

- hub_tests/memory_housekeeping_cases.py: MemoryKeepStoreTests (9), MemoryKeepPeopleTests (1, over HTTP with team sign-in),
  MemoryKeepPageTests (2). MemoryKeepStoreTests and UndoStoreTests also ran once on PostgreSQL here (AIHUB_TEST_POSTGRES=1): passed.
- portal_tests/memory_housekeeping_test.js (new), undo_test.js, private_names_test.js and the other portal node tests: passed.

## Risks and what was not tried

- No real browser. To look at first: the tick box in a card's top right corner beside the scope badge (the card's top row has 28px kept
  free for it), the row above the list at 390px, the selection bar when it wraps, the Name and Where it lives pair in the pop-up on a
  phone, the import preview's two columns in a narrow window, the reveal animation on the card wrappers.
- The "Similar memories" cards under the list (search by meaning) have no tick box.
- A waiting review of a hub-wide memory (content_reviews) names the memory by its old name after a rename: approving it then makes the
  old name again.
- A file made by another hub is matched to projects by id, then by a single project with the same name; anything else is refused in the
  preview with "This hub has no such project".
