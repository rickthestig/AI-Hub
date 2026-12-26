# Projects in groups, 2026-12-25

Hub 1.295.0, client unchanged. The owner has 32 projects of very different kinds in one flat list. Guide: docs/projects-in-groups.md.

- New: hubstore/project_groups.py (table `project_looks`), hubweb/project_group_ops.py, static/js/project-groups.js, hub_tests/project_groups_cases.py,
  portal_tests/project_groups_test.js, `groups_pass` in portal_tests/layout_check.py.
- list_projects carries group, colour and mark where they are set. hubstore/access.py takes colour and mark out for every key but a person's own portal session.
- project_look_set has the rights of project_rename. project_sort_set and project_sort_ideas are the owners'. No MCP tool.
- The table is in project_copy (goes along), revisions (goes with the project), restores (comes back), data_rules (export).
- Hooks: projects.js, project-rename.js, file-explorer.js, home.js, home-calm.js, board-views.js, board-table.js, ui/project-order.js, ui/spark-cards.js, ui/command-palette.js.
- The order of groups, the closed ones and the offer sent away are one synced choice, `aihub-project-groups`.

## Checks

Store, people and admin cases; the page on a stand-in and against a real local hub (suggestion, Undo, group, mark refused, mark set); names shared between scripts.

## Not tried for real

- A real browser before the layout check, a phone, a screen reader. PostgreSQL: only through the translation.

## Risks

- A person's own page (static/me.html) can set nothing yet: a maintainer without the portal needs an owner for it. The operation lets them already.
- Giving a fresh copy of a project another group counts as work on it, so Undo of the copy is refused then.
- An older hub ignores the table after a rollback.

## After the review

- Only the tests: the page test waits for a slow hub, and the layout pass opens the parts again before each width.
