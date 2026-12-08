# Tidier board: Completed work and repeating jobs - 2026-12-08 (Claude Duet)

Hub 1.89.0 (client unchanged, aihub-1.36.0). Erek asked: "The board needs scrolling columns completed tasks going back to projects, and a
completed/hub projects/individual tasks page, also all repetitive tasks like readme recreations and depencancy scans should have a master
"project" that will live in there so they do not clutter the board, a completed row on the board with a show more would be great too".

- Board columns are To do, Underway, Review and Needs you, each scrolling on its own. Done and Cancelled left the columns.
- A Completed row under the columns (items and tasks not part of an item, newest first, Show more up to 100) and a Completed tab on the
  Board: By project, Everything, Individual tasks, Repeating jobs, with a title search and Show more (30 a page).
- "Going back to projects": tasks always kept their project, so nothing moves. Finished work shows by project on the Completed tab, and each
  project's Overview has a Board work panel (open work plus its latest finished tasks, link to the rest).
- Repeating jobs: one folded group above the columns instead of a real hub project, because each run must still save to its own project.
  Runs are tasks created by `readme-refresh` or `dependency-scan`, or added with `board_add(..., repeating="<job>")` (new table
  board_repeating). Needs-you runs still count in the board summary and show a warning on the group.
- New read op `board_completed` (portal, computer keys, MCP; READ_OPS, auditor role); `board_list` adds `repeating` and `completed_total`
  and now filters what a key may see in SQL (so its `done` limit counts only what the key sees).
- Tests: hub_tests/board_completed_cases.py (6). Docs: docs/agent-board.md, "Repeating jobs" and "Completed work".
- Untried for real: the portal pages in a browser (no screenshots taken), and a real dependency-scan run landing in the group (the
  dependency tracker is still being built).
