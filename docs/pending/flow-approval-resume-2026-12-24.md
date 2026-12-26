# Resume does not pass an approval step, 2026-12-24

Hub 1.280.2, client unchanged (aihub-1.99.0). The owner asked for it.

- An approval step of a flow is a board task that its flow holds paused. Since 1.157.0, Resume took that pause off: the task went to an agent like any other, and once it was done the flow went on. Since 1.276.0 a person's step was already refused; an approval step is now too (`ps_holds` in hubstore/person_steps.py, asked by `board_task_set`).
- Approve in the run, Mark done and Cancel work as before.
- It holds for runs of an older hub, and for a step whose run is no longer kept.
- The board task has a new field `flow_waits`: `approval`, `person` or empty.

## Checks

hub_tests/flows_cases.py (new test), self_runs_cases.py, worklog_p2b_cases.py, portal_tests/board_views_test.js, and the whole suite.

## Risks

A step whose run was removed can only be marked done or cancelled.
