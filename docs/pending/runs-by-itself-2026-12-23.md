# Everything that runs by itself, and people as a step, 2026-12-23

Hub 1.276.0, client unchanged.

## What changed

- `hubstore/self_runs.py`, `hubweb/self_ops.py` (new): one read, `self_runs`, for a project or the hub; `flow_new` (a flow by its name and steps, the routine behind it made for it); `self_routine_switch` and `self_flow_switch`.
  The page's other buttons call each part's own operation.
- `hubstore/person_steps.py` (new): a flow's step of kind person, kept as kind approval with `ask`. `recipe_flows.py`: takes, shows and moves it; a run that such a step stopped goes on once the step is marked done.
  `flow_starts.py`: "waits for a person".
- `hubstore/event_rules.py`, `rule_tries.py`: then `person`; when `person_done` and `person_late`; owners' rules only.
- New table `people_from` (`people_store.py`): which flow step or rule a person's task came from. Goes with the task and the project, is in a project's export, stays behind in a copy.
- `people_tasks.py`: a row says which flow waits; the quote of an answer is one function for both uses.
- `static/js/self-runs.js` (new): under a project's Tools in place of Automation (key and pins stay), above `wlControl`; first in Settings, Tasks and board. `board.js` (flow editor), `event-rules.js`, `routines.js` (a new routine for a given project),
  `people-tasks.js`, `settings-page.js`, `settings-intents.js`.
- Guides: `runs-by-itself.md` (new), `recipes.md`, `event-rules.md`, `tasks-for-people.md`, `automation-control.md`, `security-overview.md`.

## Checks

- `hub_tests/self_runs_cases.py` (21 tests, SQLite and PostgreSQL 16), over the hub's own HTTP: a flow with a person in the middle from end to end, late, refused, cancelled, person gone, routine deleted while it waits, another process on the
  same data while it waits, paused project; loops through a person (rule to person, rule to flow to person); every kind listed with its last and next run, every switch, roles.
- `portal_tests/self_runs_test.js`; once against a real server: a flow and a rule made with the page's own scripts.
- Data of this version opened with hub 1.269.0: it starts, shows a person's step as an approval, holds it, and its rules do nothing wrong.

## Untried

- A real browser at 390 px and a screen reader.

## Risks

- A flow with a person's step, run on an older hub, waits for a yes there and its title stands on the board.
- "Turn on again" for a scheduled test that was off goes through its own operation and may ask for its computers to be set again.
- The list reads each project's rows one by one for the whole hub; no cache.
