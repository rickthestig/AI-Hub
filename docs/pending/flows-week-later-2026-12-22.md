# Flows that start by themselves, rules over the past, send later, the week (hub 1.242.0)

Hub only; no client change.

## What changed

- **A. Flows start by themselves** (`hubstore/flow_starts.py`, `static/js/flow-starts.js`): on a schedule, after a save (quiet minutes, optional paths) or as an event
  rule's then (`flow`). Off until turned on per flow. One run at a time, 4 starts in 24 hours by default, one catch-up. A save any flow or rule had a part in starts
  no flow (event_rules._made with the flow runs' board tasks as seeds). `recipe_flows.rf_start` is the old run function with an id, a mark for `created_by`
  (`flow:<routine>` or `rule:<rule>`) and the revision to compare step paths with; `recipe_flow_run(id)` is unchanged for callers.
- **B. A rule over the past, and why** (`hubstore/rule_tries.py`, `static/js/rule-tries.js`): `event_rule_history`, `event_rule_decisions` and the me_ pair.
  `event_rules._events` compares a save's files once instead of on every look for ten minutes.
- **C. Send later** (`hubstore/send_later.py`, `static/js/send-later.js`): quick tasks and saved prompts, at a time or at a usage reset; board "not before"
  (`board_not_before`, checked in `_plan` beside a pause, and in `_planned`).
- **D. The week** (`hubstore/week.py`, `static/js/week.js`); `upcoming_runs` also lists flows, sent later and not before.

- **How they hold:** a save that meets a flow's daily limit waits for it instead of being dropped. A run's board tasks are held until all are added, and go again when
  one cannot be; a recovery or always step that cannot be added is tried again without repeating the others. A save by a key or an app during an agent's work for
  the flow counts as the flow's own (`_fs_own`), also for a rule that starts it. Rules of maintainers start no flow where only the owner adds tasks.
- `week_runs` and `upcoming_runs` take `_actor`: only owners see a quick task's words. `later_sends` follows the prompts retention time. A task with a "not before"
  is not called the next to go, and "why it waits" names the time.

New tables: flow_starts, flow_start_log, rule_misses, later_sends, board_not_before. Project deletion and export cover them; the logs follow legal holds;
`later_sends.target` moves with a replaced key (`key_hygiene.MOVED`). An older hub ignores them; there, a rule with then `flow` would send an empty alert, so turn
such rules off before a rollback.

## Checks

- `hub_tests/flows_cases.py`: 41 tests, also on PostgreSQL. `portal_tests/flow_starts_test.js`, `send_later_test.js`, `week_test.js`.
- By hand: a local server with the real page scripts in the node page (turn a flow on, save, start; make a rule and ask why; keep a task for later, see it in the week,
  sent on time).

## Not tried

- A real browser: how the week looks at 390 px and at 900 px and wider, in both looks, and the date and time boxes on a phone.
- A real agent's usage reset; a hub that was off at the time (tested by moving times).

## Risks

- A person who saves through their own app or computer while an agent works for a flow does not start that flow with that save (the log says so); the next one
  does. For a rule that does something other than start a flow, a save with another key and no hand-off is still not recognised as a rule's own.
- Quick tasks with files (built next door) are not kept for later: the Later button refuses when the form holds a file.
