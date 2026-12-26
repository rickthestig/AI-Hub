# Work Log (Work Log P1)

Hub 1.155.0. The second part of the [Work Log plan](orchestration-roadmap.md#work-log-and-verified-outcomes): from one task, a project
member can answer what changed, who verified it, what is running and what needs attention. It builds on
[Verified outcomes](verified-outcomes.md) (P0). Every view keeps project permissions: a key sees only the board work of the projects it may
read, and text is redacted.

Open it from the board: **Work Log** next to Add, or **Whole history in the Work Log** in a task's pop-up.

## One task's whole history

`work_log_task(id)` (portal, and an MCP tool for agents) returns, for a board task or item:

- **Attempts**: every hand-off of its work, review and fixes included, not only the last: the agent, model, computer, how long it ran,
  its status, its answer, the end of its live output, its screenshots, and each revision it saved with what that revision added, removed
  and changed. The board now records each hand-off as it goes out (`board_attempts`).
- **Timeline**: dispatch, pickup, provider switches and take-overs, saves, claim checks, review, fixes, approvals, deployment, recovery and
  the close, in order, each with its kind (the pop-up can hide kinds). Each save names its exact revision.
- **Outcome**, kept apart from **deployment**: waiting, partial, failed, closed by hand, unverified or verified; and none, waiting, live,
  failed or rolled back. A task can pass review and later roll back: both stay, with any findings still unresolved.
- **What the agent assumed** (hub 1.264.0): what it said it took for granted, with your answers ([agent-board.md](agent-board.md#what-the-agent-assumed-hub-12640)). The exports hold them too: a list
  in JSON, the last column in CSV, a part of its own in Markdown.
- For an item, its tasks with their outcomes.

## Search, saved filters and exports

`work_log_search(filters)` finds board work by date (`since`, `until`), `project_id`, `file`, `agent` (or computer), `provider`, `model`,
`outcome`, `failure` words, `text` words and `kind`. Save a set of filters under a name (`work_log_filter_save`; yours alone) and export
the results as Markdown, JSON or CSV (`work_log_export`; a CSV cell never starts as a formula).

## The daily list

`work_log_daily(hours)`: what waits in Approvals, work that went quiet or was not picked up, tasks that need you, the same failure on
several tasks, finished work whose claims did not match, and the actions these suggest. The [weekly digest](weekly-digest.md) carries its
first action as a "Today" line. In the portal the list links to **Keeps coming back** on Status, which follows the same failure over 14 days
(hub 1.249.0, [problems-that-come-back.md](problems-that-come-back.md)).

## Performance

`work_log_performance(days, by)` groups board work by model, provider, agent, computer or task type: tasks (the sample count), first-pass
success, fix rounds, times it needed you, retries, fallbacks, deployments, median wait and run time, and tokens and cost where a tool
reported them (`cost_kind` reported; the Usage page estimates the rest). Groups with fewer than five tasks are marked `low_sample`.
The model is the one asked for or, when any model would do, the one the computer reported using most for that work.
It reads at most 3,000 tasks of the period, the newest ones since hub 1.275.0 (the oldest before that, so on a busy hub the last weeks were missing).
Since hub 1.268.0 `by` also takes `thinking`: the step the first piece of work of each task ran at, with the number of runs (`attempts`) and about what it cost for
`cost_tasks` of the tasks, from the cost ledger ([how-hard-agents-think.md](how-hard-agents-think.md)). What is not known is left empty, never 0.

Display latency (the board's "shown" timing) now counts only when the browser says which cards it drew (`board_shown`, called after each
board refresh), not when the board is merely asked for.

## Readable history

A worker's staged change used to land as "worker_<id> edits". Its title is now the board task's title and what changed ("Fix the login
page: changed app.py; added new.py"), and the worker's id stays in the change's details. Older saves with such titles show the same readable
title in a project's history, with the worker's id under it. The hub's own start page saves are folded in history by default (Show N
automated start page updates); every revision stays reachable and Changes still compares with the previous kept revision.

## Project context, lessons and operations

- `project_context_tidy(project_id, batch)`: a preview only. The state page's size against its target and its biggest sections, the
  pending notes in batches, empty notes, notes that still hold open actions (unchecked boxes, TODO, Blockers or Next lines, kept out of the
  batches), and what the project's merge setting does. Nothing changes; Merge notes still does the merge.
- `board_lesson_groups(state, project_id)`: lessons that say the same thing, grouped across projects, with every occurrence (project and
  the tasks it came from).
- `board_preflight(project_id, size)`: before work goes out, the project's runtime profile, the ready workers that run it (CPUs, memory,
  load, image, models) and why the others cannot, the board's agents that cannot take work now, dependency issues, and what is missing.
- `project_health(project_id)`: each home's running revision and last deploy with its recovery, the checks before going live, stale
  documentation, backups, board work waiting in review, finished work with mismatched claims, and the last verified rollback, with an
  `attention` list.

## Routing and recovery

- **Failure causes.** Each failed try of board work is classified as provider (out of usage, rate limits, the model's service, its key or a sign-in
  that ended: the line then says "its sign-in or key was refused"),
  environment (a missing tool or file, disk, network, the container or image), check (tests or checks failed), code (a syntax error, a
  patch that does not apply, a conflict) or unknown. The task's timeline says "Failure cause: ...", and the Work Log's search finds work by
  cause (`failure=environment`) and exports it.
- **Bounded retries.** A task stops and asks you after 6 provider, 2 environment, 3 check, 3 code or 3 unknown failures, or after the
  board's `retry_budget` (default 8) failures of any cause, with what that cause usually needs. A provider failure still fails over to
  other agents first. A success, or you sending it back to To do, starts the count again.
- **Route recommendations.** The routing dry run (Settings, Setup, Dry run) now shows, from comparable past work in the project (or in
  every project when it has too little), each board agent's first-pass success, median run time, reported cost and sample size, and the
  one it would recommend. It is a preview only: the board routes by your order, pins, permissions, reviewer independence and limits, as
  before.

## Replay, retry and compare (P2, hub 1.156.0)

From a task's Work Log (Replay), or `board_replay_start(id, mode, revision, entries, hours)`:

- **Replay** runs the task again from its original revision with what it ran with (`board_replay_plan` shows it, sending nothing): its
  instructions and the prompt its first agent got, the skill versions that prompt named, the files it referred to, its runtime profile,
  its routing decisions and its checks. Anything that looks like a credential is taken out of the instructions.
- **Retry from a checkpoint** (`mode=retry`) starts from a revision the task saved (default its last), so an agent carries its work on.
- **Compare** (`entries`, 2 or 3 roster entries) runs one preview per agent, each held to its agent; `board_replays` shows them side by
  side: status, outcome, run time, revisions saved and the claim check.
- Every run is an **isolated, expiring preview**: a project of its own made from that revision, with the original's runtime profile, no
  home computer (so nothing is deployed and no deploy step runs), no project secrets, and a note in its prompt that it is a replay. It is
  deleted with its history when it expires (1 to 168 hours, default 24).
- **Regression test** (`board_replay_regression`): adds a board task to the original project to write a test for what went wrong (its
  failure, failure cause, claims that did not match and what review asked for). It goes through the board and review like any task.

## Capacity across computers (P2, hub 1.156.0)

The board now checks a computer's capacity before it hands work there:

- A small task needs 1 CPU and 512 MB of memory, a big one 1 CPU and 2 GB, unless its detail has a line such as
  `Needs: 4 CPUs, 16 GB memory, GPU, 20 GB disk`.
- A computer's capacity is what it reports: its worker's CPUs, memory and load, and what Setup found (GPUs, free disk). Board work handed
  to it and not finished counts against it, and so does work planned in the same look.
- A task that does not fit waits, and its note says why ("needs 2 GB of memory, 1 GB free on eg-server"); other tasks that fit still go,
  so small work keeps moving. A computer at 90% load or more takes only small tasks. GPU work goes only to a computer that reported a GPU,
  one task per GPU. A computer that reports nothing is not limited, except for GPU work.
- Work Log, Capacity (`board_capacity_view`) shows each computer's capacity, what is held and free, and the tasks waiting for room.

## The hub assistant (P2, hub 1.157.0)

**Ask the hub** at the top of the Work Log (and `hub_assistant_ask(question)` for agents) answers questions about the work from the hub's
own records, with a link to each piece of evidence, and only from projects the asker may read: what needs attention or failed today, what
is running or waiting and why, a task's history, who changed a file in a project, whether a project is healthy, and work by an agent or
model. Anything else becomes a Work Log search for its words.

It can propose an action (retry, replay or send back a task, ask for a regression test, run a recipe's flow, approve a flow step). The
answer shows it as a preview with a button; nothing happens until you press it, and the button calls the same operation the portal uses,
with the same sign-in, approvals and audit. A key gets the preview only. No model is used, so answers are exact and nothing leaves the hub.

For any other question, **Ask a real question instead** opens [Ask the hub](ask-the-hub.md) (hub 1.252.0): it finds what the hub holds about it, and
an agent or a model of your own can write the answer. It shows this assistant's answer above when it knows the question.

## Fast with a long history (hub 1.275.0)

Search and Performance read one small kept row for each finished task (`wl_sums`), not its whole history. Nothing changes in what they answer, and there is nothing to set.

- **What a row holds:** the outcome, the models, agents and computers, and the numbers that Performance adds up. No words of a task: titles, answers and failures are read from the task itself.
- **When it counts:** only when it was made since the hub started, and while nothing was written about the task since. Otherwise that task is worked out on the spot. So an answer is right at
  once, also right after an update or after a time on an older version.
- **When rows are made:** in small pieces with each look at the board, newest first. After a start of the hub with 6,000 finished tasks this takes a few minutes. Until then a search with a filter is as
  slow as it was. Each row is made again after a day and after each start of the hub.
- **When rows go:** with their task or project. When old quick tasks are deleted after the time you set, the rows made from them are made again.

The board, Completed and the look at the board ask their small questions for all tasks of a page at once. Measured on SQLite with made-up tasks, 6,000 of them finished and 40 open:

| | Before | Now |
| --- | --- | --- |
| The board | 1,261 queries, 21 ms | 56 queries, 9 ms |
| A look at the board | 368 queries, 13 ms | 94 queries, 12 ms |
| Work Log search, one page | 40,543 queries, 517 ms | 15 queries, 16 ms |
| Work Log search, by outcome | 40,543 queries, 512 ms | 38 queries, 32 ms |
| Performance, 90 days | 21,743 queries, 1,141 ms | 30 queries, 70 ms |

With PostgreSQL each query is a trip to the server, so there it matters more. To measure it yourself: `python3 hub_tests/measure_history.py 6000 0 40` (its own hub in a temporary folder).
Code: `hubstore/work_sum.py`, `hubstore/read_sets.py`; tests: `hub_tests/work_log_fast_cases.py` compares every answer with the old way.

## Not checked yet

- The Work Log page in a real browser on the live hub.
- A real replay and comparison on eg-server, and capacity with real worker reports (only the OpenCode worker reports CPUs and memory today;
  Setup's Look for tools reports GPUs and disk).
- Real board history on eg-server (attempts are recorded from 1.155.0 on; older tasks show their current hand-off only).
