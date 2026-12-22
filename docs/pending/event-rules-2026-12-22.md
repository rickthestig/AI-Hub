# "When this happens, do that": event rules for a project, 2026-12-22 (hub 1.233.0)

## Design (written before the code)

- **What it is.** A rule belongs to one project: one *when*, one *then*. None exist until a person makes one, so nothing changes on a hub that
  has none. `hubstore/event_rules.py`, two new tables (`event_rules`, `event_rule_runs`), the hub's settings in `meta('event_rules')`.
- **How it sees events.** One look every 30 seconds in the routines' background thread (`event_rules_tick`, `loop_step('Event rules')`), which
  reads what other modules already record: `tasks` (failed deploys), `board_tasks` with `board_events`, `live_check_runs`, `checkpoints`,
  `routine_runs` with `prompt_handoffs`. No hook in a save, a deploy report or the board, so a rule can never slow or break those. A rule looks
  back ten minutes further than its last look (a row can be committed after its own time), and every event it looks at gets a row with a unique
  (rule, event) key, taken inside a write transaction before anything is done: once per event, also with two hub processes looking.
- **Then.** Add an item to the board (`board_add`), run a routine now (`routines.routine_run_rule`), or an alert (`notify_event`, event `rules`).
  All three are paths the hub already has, with their own limits; the board holds the item while automation is paused, and a routine is not
  run while automation is paused, outside its window, or while the stop switch is on.
- **No loops.** The mark is on the thing itself, written with it: a board item's `created_by` is `rule:<id>`, a routine run's `how` is `rule`. An
  event is a rule's own work when it is about such an item, a task broken out of it, such a run (or its retry), a revision saved by their
  hand-offs (the save's tag, the landed proposal, or else a save by the key that was running that hand-off at that time), a deploy or a
  check of such a revision, or a board task that key added meanwhile. Those are recorded as "made by a rule" and nothing is done.
- **Limits, always on.** Once per event, a cool-down (30 minutes) and a cap over 24 hours (10) per rule, 20 rules a project. Three failures in
  a row switch a rule off, with why on the rule, an audit trail entry and an alert.
- **Text from events is data.** `{project}` and `{revision}` are filled in where they stand. `{task}` and `{error}` come from agents and programs, so in
  board text they stand as "the task quoted below", and the words themselves go in a quoted block marked as output, each line starting
  with `> `, cleaned of control characters and secrets and cut. Alerts never carry `{error}`: alerts hold names and states only (notify.py).
- **Who.** Owners in the portal; on a hub for several people also the project's maintainers, on their own page (/me), through person-only
  calls. A key may read a project's rules (`project_event_rules`), never make one. A maintainer's rule stops when they stop being one.
  Hub settings (owners): rules on or off for everyone, and whether maintainers' rules may start work.

## What is there

- `hubstore/event_rules.py`: tables, settings, events, the loop guard, limits, running, views, the portal's, a key's and a maintainer's calls. Undo of a
  delete is a new kind in `undo_bin` (whoever deleted a rule brings it back).
- Small additions: `routines.routine_run_rule`; `board._who` names a rule's items; `notify.py` event `rules` (owners' and people's lists);
  `maintenance._routines` calls the look; `revisions._PROJECT_MAYBE` (project deletion); `data_rules` exports; `access.READ_OPS`; `admins` roles
  (auditors and security admins read, owners change); `operations.py` (ADMIN, one DEVICE read); `sso_ops.py` five person-only calls.
- Portal: `static/js/event-rules.js` (the project panel, the form, the hub panel in Settings, Projects), `static/js/me-event-rules.js` and a panel on /me,
  one entry in Find a setting, one glossary word, `routines.js` says "by an event rule", a few styles.
- Docs: `docs/event-rules.md`, README and package README row, `docs/security-overview.md` (what is stored, who may).

## Behaviour to know

- The first alert rule on a hub adds `rules` once to the owner's alert destinations that already take the hub's own alerts (`_alerts_once`), so an
  alert arrives without a visit to Settings, Alerts. Nothing is touched on a hub where nobody makes an alert rule. People's own destinations are
  never changed: they tick it.
- A rule's text is kept as plain as routines, recipes and board tasks are. The hub's encryption at rest covers secrets and backups, not such
  text, so there was no neighbour to follow. The runs' one-line summaries hold names only, never log text; failures of an action keep the hub's message.
- "Restrict add work to the board" became **Whose rules may start work**: maintainers (default) or owners only. The board's own `add_by` is
  checked too.
- Alerts refuse `{error}`: alerts go to other companies' services and hold names and states only.

## Checks

- `hub_tests/event_rules_cases.py`: 30 tests, on SQLite and on a private PostgreSQL 16: each kind of event and action, once per event, two hub processes and six
  threads on one event, cool-down, cap, an action that raises, three failures, a fault in one rule's look, a hub that stopped mid-run,
  the loop guard (item, tasks, saves with and without a tag, deploy, check, routine and its retry, work an agent added, a quiet project), quoting
  of hostile output, roles, keys, undo, export, deletion, legal hold. `portal_tests/event_rules_test.js` for the panel, the form and /me.
- Changed elsewhere: the kinds in `undo_cases.py`, the number of settings slots in `settings_page_cases.py`.

- Whole suite once (2 workers): 2,605 tests, 9 failures: the 7 known here (EndToEnd over_mcp: no MCP library), the settings slot count (fixed
  after, its class passes), and `test_the_stack_files_the_hub_carries_take_a_listed_provider`, which fails without this work too: it expects
  client aihub-1.89.0 and the base has aihub-1.90.0.

## After the review

- A rule about a quiet project ran again about every 32 days: the tidy removed the row that said it had. Such a rule's rows now stay (200 at most). A
  save by a rule's own work is noted while the hub still knows whose it was, so it does not become a new quiet time a month later.
- An old task in Needs you that was edited after a month fired again: the time it went to Needs you must now be within the look.
- The loop guard follows delegation: quick tasks and projects a key hands on while it runs a rule's work, and what comes of those, to any depth.
- Try it takes the newest event on a busy board (it took the 200th of the last 30 days).
- Deleting a rule under a legal hold copies it and its runs to `hold_copies`.
- `policy_code_cases.PolicyCodeDryRunTests` failed now and then: it now looks only at its own keys' entries, in one clock minute.
- `atrest_cases` read the live database file in the test process, which drops SQLite's locks for all of it; the rules' test with two hub processes then
  damaged the shared test database, and hundreds of later tests failed, depending on which worker got both. It is read by another process now.
- Checks: each fault has a test that failed first, in `event_rules_cases.py` (37 tests now).

## Untried, and risks

- An agent whose tools save with another key than the receiver's (an MCP key of its own) and without the task's tag is still not recognised as the
  rule's; the cool-down and the cap limit it. The guide says so.

- No browser here: the panel at 390 px and in both looks needs a look (`portal_tests/layout_check.py`). It uses the rows, form fields and buttons of
  the neighbouring panels, which stack on a phone.
- Untagged saves: while a rule's work runs on a computer, every save by that key counts as the rule's. That can leave a person's own save
  at that moment without its rule; the other way round would allow a loop.
- A task that went to Needs you by the board's own fallback for a broken row writes no event, so a second time like that is not seen.
- Scheduled tests (`maint_tests`) are neither watched nor run by rules yet.
