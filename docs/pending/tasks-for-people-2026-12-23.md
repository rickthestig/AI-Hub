# Tasks for people, 2026-12-23

Hub 1.259.0, no client change. Guide: docs/tasks-for-people.md. A hub where nobody gives one behaves as before: one short read every 30 seconds, an empty line on the Board.

## What changed

- hubstore/people_store.py (new, loaded early because of the legal-hold copies): tables `people_tasks`, `people_waits`, `people_told`; tidying after 400 days, deletion of a project or of a
  person's data, and what becomes of the tasks of somebody who leaves.
- hubstore/people_tasks.py (new): the checks, the owners' and a person's operations, reminders (`people_tick`), and the lines the waiting work's agent gets.
- hubweb/people_ops.py (new). Owners: `people_tasks_list`, `people_task_get`, `_add`, `_set`, `_done`, `_back`, `_cancel`, `_let_go`, `_remove`. A person: `me_people_tasks`,
  `me_people_done`, `me_people_cant`. None is an operation of a key, of the admin API or of MCP. (`people_list` was taken: it lists the people of the hub.)
- For other parts of the hub, tag `q-people`: `people_add_in(c, ...)`, `people_state(c, id)`, `people_open(c, project)`.
- Waiting is the board's own pause with `by` 'person' in `board_paused`, written in the same transaction. board.py: two notes and `waits_person` in a task's view.
- New alert event `person_tasks`. Once, at the first start, it is switched on where the board's alert (`board`) was on, and for a person's own places where `asking` was.
- static/js/people-tasks.js, me-people-tasks.js (new). Short hooks in board.js, board-views.js, blockers.js, home.js, home-calm.js, waiting-count.js, search-all.js, base.js; static/me.html,
  index.html, style.css; server.py's list of hashed files.
- Also: search_all.py (a kind `people`, owners only), cloud_agents.py (the answer), data_rules.py, revisions.py, key_moves.py, project_copy.py, admins.py, access.py, users.py, offboard.py,
  scim.py, notify.py, notify_send.py, maintenance.py.

## Choices

- `people_task_let_go` is one more than planned: a cancelled task whose work still waits needs a way to let it go.
- A person's answer goes through the hub's secret rule for people (it may refuse). An owner's own words are only warned about.
- Words in an alert go only to devices the person added themselves. Every alert is for one person: whoever has the task (given, reminders), or whoever gave it (late once, done, can't). `notify_event`
  has `only_for` for that. A place added before 1.251.0 on a hub with co-owners is nobody's by name, so it counts as the hub account's until it is added again.
- "I can't" and cancelling never let work go by themselves. Many cards at once with Resume leaves waiting work out and says so.
- Your pause and a person can hold the same work: the brake has one row, so it is yours (`web`) while `people_waits` still says `waits`. Resume hands it back to the person, a second one lets it go.
- What only owners may read is left out of an export that a security admin makes (`DR_OWNERS_ROWS` in data_rules.py), copies kept for a legal hold and Undo included.
- When a project is deleted, work outside it that waited keeps an ordinary pause.
- An answer is quoted to the agent and looked through for planted instructions; a mark goes with it.

## Checks

- hub_tests/people_tasks_cases.py (the interface, waiting, owners, reminders with a set clock, a team, who can read what over HTTP, both page tests). PeopleLiveTests: the real page scripts of
  an owner and of a person against a real local server, with work that waits and goes on. portal_tests/people_tasks_test.js and people_tasks_live.js.
- The same classes and search pass on a private PostgreSQL 16.
- Whole hub suite with two workers: 3519 tests, only the seven known EndToEnd over_mcp failures. (A first run reached the 540 s budget with 93 tests to go and showed three faults, since
  fixed; the second had a budget of 870 s and took 597 s.)

- After a review (K-A): ten faults fixed, each with a test that fails on the code before. Pause and person on the same work, the answer for the leader and the reviewers, exports, who an alert rings for,
  Undo of a cancel, an edit beside cancelled work, words that come late, the project's name in an alert, who ticked, a reason that reads like the hub's own sentence.

## Not tried

- A real browser (390 px, both looks, the round button under a finger), a screen reader, a real alert on a phone, a hub with real people, and an older hub on the same data.

## Risks

- `person_tasks` joins the presets "Only what needs me" and "What needs me and problems". A hub that gives no task gets no alert of it.
- Reminders go at 9:00 in the zone the task was given in, also when the person lives elsewhere.
- What a person writes when done is read by an agent. It is quoted, marked and named as data, but an agent can still be misled by it.
