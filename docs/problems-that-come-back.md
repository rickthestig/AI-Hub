# Problems that keep coming back (hub 1.249.0)

A failure that shows up once is the business of the task it happened in. The same failure in three runs is a problem of its own: a tool that is missing in
an image, a test that breaks for everybody, a key that no longer works. **Status** lists those under **Keeps coming back**, below *What is wrong*. The
address is `#status/again`.

## Read a line

*uv: command not found*, 9 times in 6 tasks, first 4 days ago, last today, in Jobsite. The small bars are the last 14 days, today at the right.
The line says what failed in plain words (hub 1.287.0): "The tests failed, so the update did not go live" and not `RuntimeError: Tests failed (exit 1)`. The
message itself is in the fold, whole. What nobody saw today or in the two days before is under **Quiet for three days or more**: it may be over.

- **Message and runs** opens the line: the message as it came last, every run with its time, computer, agent and a link, what usually helps for that
  kind of failure, and what was done about it before.
- **Make a task** opens the board's own Add box, filled in: a title, the message as a quote, up to five runs, and "Find why this keeps happening and fix
  the cause, not one case". Change what you like. Nothing is made until you press **Add**.
- **Leave it** hides the line for a day, a week or 30 days. **Join these**, inside the line, puts two lines together when the hub took one failure for two.
  Both can be undone.

## What happens after

| The line says | It means |
|---|---|
| Task: ... Underway | a board task looks at it. When that task is cancelled or deleted, the line is open again |
| Fixed? Watching | the task is done. A run from before the fix does not count: only one on the revision the task saved or a later one, or one that began after it ended |
| Fixed | 14 days without it after its task; with no task, 8 days without it, or five later deploys of the same computer that went through all their checks (1.290.0) |
| Came back | it was seen again after that. The line is at the top, names the earlier task, and *Make a task* tells the next agent to read what was tried |

A line nobody has seen for 30 days leaves the list.

The alert **The same failure keeps coming back** does not go to a place that was told of the failure itself (1.262.0, [phone-alerts.md](phone-alerts.md#one-alert-for-one-fault-12620)).

## What counts as the same failure

The hub takes the line that tells what went wrong: the last one that names an error. It leaves out what changes from run to run: times, durations,
numbers, ids, addresses, ports, colours, and all of a path but its last part. What is left has to be exactly the same text, in the same project. Nothing is
guessed: two problems wrongly made one would hide a problem, while one problem shown twice is only untidy, and **Join these** settles that. A module's
name, a test's name, an exit code and an HTTP status stay, so `401` and `403` are two problems.

A failure is listed from 3 runs within 14 days, in at least two different tasks, days of a schedule, revisions deployed or sessions. One task that fails
five times is that task's own problem, and the board says so already. These numbers are fixed.

Read every five minutes: tries of board tasks, quick tasks, scheduled tests on their schedule, deploys, routines that could not start, checks at the Git
host, and saves that failed. Left out: an agent out of usage (Usage shows that), what somebody stopped, runs of repairs and bisects, answers that say
nothing but "it failed", and what belongs to one person: conversations with an agent, and the texts a model writes for Ask the hub and for suggestions.

When a deploy or a scheduled test ends with nothing but "Tests failed (exit 1)", the line is the test that failed, by its name (1.290.0), and a run with two
failing tests counts for both. Before that, every failing test of a project was one line. An update of the hub reads the last 14 days anew for this, once and
without an alert; lines with a task, and those you left or joined, stay as they are. HTTP 402, a provider that wants credit, is left out like any other
agent out of usage.

## Who sees it, and agents

- One person: all of it. On a hub for more than one person owners see and do everything, security admins and auditors read. Where they may not open the
  answer of a quick task or a routine, or the log of a deploy, the line says that only an owner reads its words: they still see how often it fails.
- A maintainer sees the lines of the projects they maintain on their own page and can make a task there, under the board's rule on who adds tasks. A
  failure of quick tasks or routines alone is not among them, for their own agents' keys neither.
- An agent's key reads the lines of a project it may read (`again_known`), to know that a failure is an old one and whether it is being looked at. It
  changes nothing.
- "Also in 2 other projects" counts only projects you may see.

A project's Overview says in one line when it has some, and the Work Log's list for today links here.

## Safe by default

- Nothing starts by itself. No task is made without a press, and nothing on the board is closed.
- The messages are output of programs. Secrets are taken out before they are kept, they are shown as text, and in a task they stand in a quote that says it is
  not an instruction, with the hub's mark when they show signs of planted instructions.
- An alert, *The same failure keeps coming back*, is there for the places where you tick it. It names the project and a count, never the message.

## Kept

Runs for the time you keep agent activity, at least 30 days; a problem until 90 days after its last run. The message is kept no longer than what it came
from: it goes with the agent's answer or the deploy's log (Settings, Data), and when the person whose answer it was is deleted. The line then says that its
words are no longer kept, and a new run brings them back. Runs and problems go with the project, are in its export, and
stay while a legal hold covers it.

## For developers

`hubstore/again_key.py` (which line, and what of it stays: pure, tested on a table of samples in `hub_tests/again_cases.py`), `hubstore/again.py`
(sources, sweep, states, tasks), `static/js/again.js`. A new source is one function in `AG_SOURCES`. Operations: `again_list`, `again_get`, `again_task`,
`again_set`, `again_join`, `again_known`, and `me_again_list`, `me_again_get`, `me_again_task`.
