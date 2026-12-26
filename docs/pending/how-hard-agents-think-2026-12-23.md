# How hard agents think, 2026-12-23

Hub 1.268.0 with client aihub-1.98.0. Guide: docs/how-hard-agents-think.md. Item 75.

## What changed on the hub

- hubstore/thinking.py (new): `thinking_rules` (a step for each kind of work, and the tick for work that came back), `thinking_picks` (what one task, item or roster entry has of its own),
  `thinking_runs` (what each hand-off was told and what its computer said it ran at), `thinking_ready` (a computer said it can pass a step on). The hub picks the step when a hand-off is made.
- hubweb/thinking_ops.py (new): `thinking_get`, `thinking_rules_set`, `thinking_task_set`, the portal's only. Owners set, auditors read.
- Hooks, one line or a few in each: board.py (`thinking` in `board_agent_set`, `board_add`, `board_task_add`, a task's view, and `_send`), prompt_handoffs.py (the claim carries `effort`, and
  only when somebody said something), routines.py, recipes.py, task_templates.py, evals.py (a variant has a step), work_log.py and cost_ledger.py (sums by step), agent_catalog.py, demo.py.
- static/js/thinking.js (new): the card **Thinking** in Setup and routing, the field in a new item, in a task and in a roster entry, the words on cards and in the Work Log.

## What changed in the client

- aihubclient/effort.py (new): one table with what each agent takes. Claude Code `--effort`, Codex `-c model_reasoning_effort=`, OpenCode `--variant`. A step the agent or model lacks becomes the
  next lower one, never a higher one. An agent that refuses the option within 45 seconds is run once more without it, and the answer is kept for that version.
- tasks.py `_execute_entries`, project_worker.py `_work`, switch_handoffs.py `headless_argv`, worker_plans.py `command`, agent_catalog.py (`thinks`).

## Order

A task's own pick, then its item's, then the roster entry's, then the rule for the kind of work. 'As set on the computer' is a pick too and ends the search. In a task group the highest pick
holds, since it is one run. Work sent back, or whose run failed, goes one step up when that is ticked; planning and reviews do not.

## For whoever copies a project (the walk over the tables)

The four `thinking_` tables name no key and no person. Picks and runs belong to the board and stay out of a copy with it; the rules are the whole hub's.

## Choices

- As installed nothing is set, and then the claim, the command lines and the screens' sums are what they were. **Suggest** fills in small low, big medium, planning and review high, README low.
- A step is never raised to fit a model, since that would use more than was asked for.
- A computer that has not said what a run was at is shown as unknown, not as the step it was told.

## Checks

- hub_tests/thinking_cases.py, 23 tests: the store, the claim, the sums, the rights over /api/rpc on a hub for several people, the page scripts against a real local server, a real client with a
  stand-in agent from the board to the end, and the real Claude Code 2.1.357 with a stand-in for its API (`--effort low` arrives as `output_config.effort` low).
- client/tests/test_effort.py, 17 tests. Client suite: 959 tests, OK (1 skipped). portal_tests/thinking_test.js and thinking_live.js.
- On a private PostgreSQL 16: the 16 tests of the store, the claim, the sums and the live page, OK.
- Whole hub suite: no failure that comes from this change. All 3698 tests ran in one process on a busy machine: 74 failures. Seven are the known EndToEnd over_mcp ones, one is the client suite over the
  120 seconds test_client_suites gives it, and the rest are classes for several people after the process reached 500 people, or other leftovers. Each of those 25 classes passes in a process of
  its own, EndToEnd with its seven. With three workers: 3032 tests in the suite's 540 seconds, only the seven and the client suite's limit; the other 667 are covered by the first run.

## Second look

- The ledger's first look: a task counts in the month its first piece of work began, at that step. A fix in a later month no longer counts as the first piece.
- A hand-off taken a second time starts anew: what the computer before said of its run is not said of the next one. The same take asked for twice keeps it.
- Client: a hub that changed its version is told at once which agents take a step (`device_register` says the hub's version, hub 1.265.0). "best-effort" in an ordinary message is no refusal.
- `ThinkingRealRunTests` and `ThinkingRealClaudeTests` hung now and then: the class's three stand-in computers had an agent too, so the board gave them the work when the real client had not
  asked for any yet. They have none there now. Tried with the first poll three seconds late: hung each time before, passes now.
- Checks: `hub_tests/thinking_cases.py` 26 tests, OK.

## Not tried

- Docker for real, the real Codex and the real OpenCode, Windows, a real browser at 390 px, a screen reader.

## Left out

- Rules for one project. Quick tasks, talks and text runs. Cloud agents and leaders on an API. OpenCode in Docker, whose models have no variants there. Taking over an evaluation's step: it is only
  listed. A Docker worker's look at its own work stays as set.

## Risks

- The client suite took 99 seconds on a quiet machine and 123 to 141 on a busy one, 13 of them in test_effort.py; `test_client_suites` in hub_tests/portal_cases.py allows 120.
- The words of a refusal and the list `opencode models --verbose` prints are from their documents and source, not from a run here. If they differ, OpenCode simply runs as set.
- `CLAUDE_CODE_EFFORT_LEVEL` in the `env` of Claude Code's own settings still wins over what the hub asks for.
- Sums by step show a cost only for runs that were counted, and few runs say little.
