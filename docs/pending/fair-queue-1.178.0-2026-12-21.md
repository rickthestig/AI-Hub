# The fair queue, hub 1.178.0 - 2026-12-21 (Claude Duet)

What changed: P1 QUEUE. hubstore/fair_queue.py (table fq_settings): board.ORDER_HOOKS reorders the board's waiting tasks (aged first, interactive
before maintenance, priority, project turns counting running work); board.PLAN_HOLDS keeps reserve_interactive slots and a maintenance share
(counting maintenance let through in the current pass); queue_view, queue_explain (place, limiting resource, estimate from recent task
durations, roster computers with cap_fits reasons, what one more computer changes), queue_settings(_set). hubstore/board.py gained the two
hook lists around the task loop of _plan. Portal: Work Log, Queue.

How it was checked: hub_tests/fair_queue_cases.py (6: a maintenance backlog leaves a person's task free to start; a kept slot takes a person's
task that comes later; projects take turns; an aged low-priority task goes first; the wait names the resource and what another computer
changes; off keeps the old order, settings checked); the board cases and the full suite.

Open: on by default, so the real board's order changes after the deploy; not tried on the real board. Risks: maintenance is recognised by
repeating-job runs and "Repair:" titles only; a person's own prompt hand-outs outside the board are not counted in the board's slots.

Next action: open Work Log, Queue during real board work and press Why on a waiting task.
