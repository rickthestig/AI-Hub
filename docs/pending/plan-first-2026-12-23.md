# Look at the plan first, and what the agent assumed, 2026-12-23

Hub 1.264.0, no client change. Guide: docs/agent-board.md (Look at the plan first; What the agent assumed). As installed no plan waits; the lines about assumptions are asked for in every
work prompt.

## What changed

- `hubstore/board.py`: `_broken_down` reads the leader's answer and `_land` puts the tasks on the board; between them `plan_waits` may keep the plan for a person. `plan_first` in `board_task_add`;
  `plan` and `assumed` in a task's view; both review prompts hold the open assumptions.
- `hubstore/board_plans.py` (new): tables `board_plans` (one row an item) and `board_plan_marks` (the tick, and a yes that was given already), the kind `plan` of Approvals, the reminder.
- `hubstore/board_assumed.py` (new): table `board_assumed`, the reading of an answer, the three answers of a person.
- `hubweb/plan_ops.py` (new): seven portal operations. The setting needs a fresh sign-in. Reading is for auditors and security admins too.
- `hubstore/decision_inbox.py`, `approvals.py`, `git_work.py`, `trackers.py`, `task_templates.py`, `work_log.py`, `data_rules.py`, `project_copy.py`, `revisions.py`, `admins.py`: short hooks.
- Pages: `static/js/board-plan.js`, `static/js/board-assumed.js` (new); short hooks in board.js, board-views.js, blockers.js, approvals.js, approvals-widget.js, home.js, home-calm.js,
  waiting-count.js.

## Choices

- Whether a plan waits is worked out, never stored: the item is in Needs you, has no tasks, and a plan is kept. So a restart, Reply, Back to To do and an older hub need nothing special.
- Start goes through the function that puts a plan on the board without a look, in the transaction that closes the plan. A second press makes nothing twice.
- A task of a plan has an id of its own, so an edit names the task and not its place. A dropped task stays in the list and hands down what it waited for.
- Every save names the version it was made on. A press is saved at once and taken back when the hub refuses it; typing is saved after a short pause and when the page closes.
- Work that got a yes already does not ask for a second one, even with Always.
- A plan stands once on Home and in the tab's count, with Approvals, and not again as a task that needs you.
- An assumption is kept only from a finished answer of a worker, outside code blocks and patches, without secret-looking values.

## Checks

`hub_tests/board_plan_cases.py`, `portal_tests/board_plan_test.js`, the classes near them. The whole suite on 2026-12-23, in six parts with one process at a time: 3,723
tests. The seven known failures of `EndToEnd` over MCP; two of this release, put right since (`hubstore/key_moves.py` now names `board_plans.who`, and a question's button got a shorter name); two of
`LookTwoSetupTests` that need a hub with few computers, and the client's own tests, which ran out of their two minutes on a busy machine. Run by themselves those pass (the client's: 942).

## Not tried

A real leader's plan and a real agent's lines; PostgreSQL; a browser at 390 px; a screen reader.

## Risks

- "Who would do it" and the price are what the hub knows now: another agent may take the task later.
- On a hub for more than one person, the plan of a person's own item waits for an owner when the setting asks for it.
- An agent may assume something and not say it. The page says "what it says it took for granted".

## Second look

A review found three faults, put right with tests in `hub_tests/board_plan_cases.py`:

- An event rule for "a board task needs a person" ran again after every correction of a waiting plan. A plan that waits now has its own "Needs you: Plan ready" line in the item's history, which such a rule
  goes by: once for each plan, however often it is corrected.
- An assumption that was called wrong was hidden when the agent made it again. It is shown again, and the reviewer gets the wrong ones with what they should be.
- Wrong pressed on two screens sent the sentence twice. The answer is now written down first; when the task cannot go back, it is taken off again.
