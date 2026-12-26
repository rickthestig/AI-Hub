# Fair queue

Hub 1.178.0. P1 QUEUE of the [ranked proposals](orchestration-roadmap.md#additional-proposals-ranked-by-benefit).

The board tries waiting work in a fair order and keeps room for what a person asked for. It is on by default; Board, Work Log, **Queue**
shows the order and its settings.

## The order

0. A task you gave a place yourself (hub 1.239.0; drag its card on the Board, docs/agent-board.md) goes to that place, before all of the below. It
   stands behind the task you put it behind; the others keep this order, and a move, a new priority or a finished task shifts none of them among
   themselves. One you put last stays last. With no place given, nothing below changes.
1. A task that has waited longer than the aging time (default 24 hours) goes first, oldest first, whatever its priority, project or kind.
2. Work a person asked for goes before maintenance. Maintenance is the runs of a repeating job (README refresh, dependency scans) and
   repair asks.
3. Then by priority.
4. Projects take turns: each project's next task comes after one from every other waiting project, counting what each already has running.

## Kept room

Of the board's parallel slots (Settings, Tasks and board), some stay for work a person asked for (default 1), and maintenance holds at most a share
of them (default half). A large maintenance backlog cannot fill the board; a person's task that comes later starts at once.

## Why it waits

**Why** on a waiting task gives its place, the resource that holds it (the board's slots, the kept room, a computer's capacity, busy
agents, spending or request caps, a pause or the project's automation policy, the tasks it depends on), an estimated wait at the board's
recent pace, each roster computer and what keeps it from taking the task, and how one more eligible computer would change the wait.

Since hub 1.273.0 a task can also wait because as many things as you set wait for your look in its project: [Waiting for you: at most N](waiting-for-you.md).

## Operations

Admin: `queue_view()`, `queue_explain(task_id)`, `queue_settings()`, `queue_settings_set(on, reserve_interactive, maintenance_share,
aging_hours)`. `board_task_place` gives and takes back places (hub 1.239.0; table `board_places`, hubstore/board_places.py): it holds with the fair
queue off too.
