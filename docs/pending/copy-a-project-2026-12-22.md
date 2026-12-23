# Copy a project, 2026-12-22

Hub 1.255.0, on top of 1.254.0. No client change, no new setting. Guide: docs/copy-a-project.md.

## What changed

- hubstore/project_copy.py (new): project_copy_plan (what a copy would be), project_copy (one transaction: project, first revision through _commit, settings,
  limits, where it came from, Undo), project_copy_of. PC_COPIED, PC_MEMORIES, PC_MADE and PC_LEFT name every table with a column for a project.
- hubweb/copy_ops.py (new): the three operations, owners only; project_copy_of also for auditors, security admins and the demo hub's visitors.
- static/js/project-copy.js (new): the button beside Edit name and description and in the Settings tab, the box, Undo, the line under a copy's title.
- Lists every feature adds to: operations.py, admins.py, demo.py, revisions.py (project delete), data_rules.py (export), store.py, detail.js, handoffs.js,
  index.html, style.css, undo_cases.py. projects.py is unchanged: its receipts and its reserved name are used from there.
- Table, new only: project_copies. An older hub ignores it, and a copy is an ordinary project there.

## For the merge: tables of other features

hub_tests/project_copy_cases.py CopyTablesTests walks the database. A new table with a column whose name has "project" in it, or with a column `scope`, has to
be named in hubstore/project_copy.py: in PC_COPIED when it makes a project stricter or says how to work there, else as one more word under a reason in
PC_LEFT. The failure lists the names. As planned, cost_limits, cost_stops, plans, calendar_feeds, wake_cards, wake_rules and wake_tries have no such column, so
nothing has to be done for them.

## Decisions worth a look

- "Stricter goes along, given does not": a deploy rule and a secret check mode are copied when they are as strict as the hub's own or stricter, so that the copy
  stays closed when the hub's is loosened. A project set to `auto` on a hub that waits for approval was given that, so its copy follows the hub.
- A hub that protects new projects protects a copy, whatever the first project had. The box says it.
- Undo compares: the first revision, name, description, memories, decisions and limits as a digest kept in the undo entry (`_pc_mark`), and a row in any table where
  work shows (`_PC_WORK`, made from PC_LEFT without the tables the hub fills by itself, `_PC_LOOKED`). A new table under PC_LEFT counts as work unless it is
  named there: a wrong refusal of Undo costs a press on Delete, the other way round it cost memories.
- `project_copy_of` names the first project only to somebody who may read it. The copy's first revision is called "Copied from ..." with that name, so
  whoever is made a member of the copy reads the name there.
- Cancel while a copy is on its way moves nobody. The copy may be made all the same, and the message then offers Undo.
- Grants are copied only for a protected project, where they say which computers may change it. Elsewhere a grant only gives.
- Release safeguards stay behind although they are a limit: with a stage computer every save of the copy would start a stack there. The box says it.
- The list of sites that Docker workers may reach is copied, as the plan says. It is off or a short list, and the copy's environment needs it.
- The first revision is written before the project's own limits, so a check that refuses saves can't refuse files that are in the first project already.
- Prompt and next steps of the last real save come along with the first revision, as a restore does it.
- start_page_marks is copied, or the hub would take its own part of the start page for one that somebody edited and stop keeping it.
- A paused project stays paused in the copy.

## Checks

- hub_tests/project_copy_cases.py on SQLite and, all but the page's, on PostgreSQL 16. portal_tests/project_copy_test.js runs the page against a real local
  hub, then with answers held back.

## Untried, and risks

- No browser has shown it, at 390 px neither. The box is that of Edit name and description.
- A project of 20,000 files is written and indexed for search like a first save of that size, so it holds the database about as long.
- A table that names a project in a column called otherwise (such as `target`) is not found by the walk. Those there now were looked through by hand:
  usage_budgets and storage_quotas (copied), usage_alert_rules, legal_holds, impact_flags, related_projects and board_skip (left).
