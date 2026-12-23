# Stop at a price, 2026-12-23

Hub 1.257.0 with client aihub-1.97.0. Guide: docs/stop-at-a-price.md. Second half of item 62; the first is plan-worth-2026-12-23.md.

## What changed on the hub

- hubstore/cost_stops.py (new): `cost_limits` (task, usd) and `cost_stops` (one row for each run with a limit: run, out, over, stopped, on). The hub adds up and decides, in the
  ledger's hook after each report. `cost_limit_set`, `cost_go_on`, `cost_view`, `cost_count_set`: the portal's only, owners; auditors read `cost_view`.
- Hooks: route_rules `ENTRY_HOOKS` (who can keep a limit; now also asked for a leader on a computer) and `BLOCK_HOOKS` (reached already), cost_ledger `CL_HOOKS` (new). No rule of routing changed.
- board.py: `stop_at` in board_add, board_task_add and board_task_set; cost_collect before the staged-change branch; cost_hold before a review; `cost` in a task's view.
- prompt_handoffs.py: the claim's answer has `count`, `count_must` and `carry_on`; an older client neither sees nor takes such work. board_live.py: the steer `wrap` with the text
  `price`, only to a client that says `can: price`.
- cost_ledger.py and usage_cost.py: an entry may carry `before` (what the conversation had used in an earlier hand-off). A backfill keeps the project of an event that was counted already.
- static/js/cost-stop.js (new); board.js five short hooks; board_live.js names the steer; plans.js **Count it from now on**.
- deploy/opencode/gateway.py: one line `HUB_GATEWAY used <in> <cached> <out>` after an answer that says so. Requests and answers pass on unchanged. No image rebuild.

## What changed in the client

- aihubclient/run_cost.py (new): `Meter` reads the run's own transcript every 15 seconds with the functions of token_usage.py, so a later backfill replaces the same events.
- task_live.py (the price steer, `halt`), tasks.py (the meter around a run, `carry_on`), project_worker.py (a stopped worker's change is only staged; no check, repair or review),
  worker_plans.py (CLAUDE_CONFIG_DIR in the sign-in folder, only when counted).

## For whoever copies a project (the walk over the tables)

`cost_limits`, `cost_stops`, `cost_gone` and `cost_apart` belong to board tasks and name no key and no person: leave them out with the board. `plans` (1.256.0) belongs to no project. The two cost tables go with
`board_task_remove`; when a whole project is deleted, limits stay with its tasks as those stay.

## Changed after the review of 2026-12-23

- A limit set while a run is out is kept: the hub answers `count` and `count_must` to the live call of a client that says it can (`count` in `can`), and the run's `Meter`, asleep until
  then, reports all of the run. What cannot be counted from the middle is said on the card, in the pop-up, in the notice and in the history, with **Start it again**.
- Go on: finished work whose review was held (`held` rows in `cost_stops`), an item with both kinds, work not begun, and a task put back by hand all have it. The staged change of the
  stopped run is withdrawn with its edits kept (`_take_back`), when it goes on or when the task goes out again by hand. A raised limit takes back a stop the computer has not heard yet.
- Caps: tokens without a price of runs that are counted only because of a limit (`cost_apart`) hold nothing back; `usage_today` gives their number (`month_unpriced_apart`). With
  **Count it from now on** they do, as the question says.
- A removed task stays in its item's figure (`cost_gone`). A time ahead of the hub's counts as now for a report that names a hand-off.
- Client: the gateway is never given up for being slow, a container's clock starts with its agent, a transcript that grew is enough, and a run with a limit ends when no report got through for
  180 seconds. A run that goes on has a note in its own folder (`.aihub-folder.json`), so take over, save and a refused answer work. The old patch is renamed. A stop during a repair
  hands back the first change.

## Choices

- A stop at a model without a price is a stop, not a warning: a limit nobody keeps is worse than a task that waits.
- A limit on any task of a task group holds for the group, since it is one run.
- `cost_go_on` makes the limit what was used plus the new amount, so the second stretch is as long as the person said, whatever the first one overshot.
- The stop is a steer like Move to review, so a hub put back to 1.256.0 ignores the limits and leaves a stopped task in Needs you.
- A run that can't be counted (its transcript is a link, nothing was written down for 150 seconds after its agent began, its answers name no tokens, or nothing reached the hub for 180 seconds) is ended when it has a limit.

## Checks

- hub_tests/cost_stops_cases.py: the store, the gateway in front of a stand-in provider, the real page scripts against a real local server, and the real Claude Code with a stand-in for
  its API: stopped in the middle, then on in the same conversation, with nothing counted twice. client/tests/test_run_cost.py. portal_tests/cost_stop_test.js and cost_stop_live.js.
- Whole hub suite with three workers: 3351 tests, only the seven known EndToEnd over_mcp failures. Client suite: 909 tests, OK. With one worker the suite puts everything in one process and some
  classes then trip over what others left (more than 500 people, for one). Those failures were read, and the same classes pass with three workers.

- After the review: 64 tests of the two features (two with the real Claude Code and one with the real page scripts among them), 241 of the board, routing, usage and approvals next to them, the client's 936, OK.
  On a private PostgreSQL 16 the cost and plan classes pass but for the two that stage a change: there staging a worker's change fails in `propose_change` itself, as in 1.253.0
  (`lease_until>?` gets a time with decimals), and one test writes '' into number columns.

## Not tried

- Docker for real, a real provider behind the gateway, the real Codex, Windows, a real browser at 390 px, a screen reader.

## Risks

- OpenCode must ask its provider for usage in streamed answers. Whether the version in the worker image does was not checked here. If not, a task with a limit is ended after five
  answers and says why; without a limit nothing changes.
- A run that goes on in Docker starts from the project again: the half change is there to read, but its agent does not get it.
- What a limited run uses with a price does count toward caps it was not in before; the guide says so.
- A required review is not stopped; a review by an API leader is not counted.
- **Count it from now on** makes existing budgets and caps see tokens they did not see before.
