# When this happens, do that

Hub 1.233.0. A project can have rules: when something happens, the hub does one thing about it. For example: when a deploy fails, add an item
to the board; when nothing was saved for two weeks, send an alert. A new hub has no rules, and a hub without rules does nothing different.

## Where to make them

- A project's own rules: the project's **Settings** tab, **When this happens, do that**.
- For the whole hub: **Settings, Projects, When this happens, do that** turns every rule off or on, and lists the projects that have some.
- On a hub for more than one person, a project's maintainers make rules on their own page (/me), for the projects they maintain.

Each rule is one sentence, with a switch, **Edit**, **Try it**, **Delete** (with Undo for ten seconds) and its last 10 runs. Try it shows what the
rule would do with the latest event of its kind, or with a made-up example when there is none, down to the exact item or alert. It starts and
sends nothing.

### Try it over the past

Hub 1.242.0. **Try it over** the last 7 to 60 days lists each time the rule would have run and the exact item or alert, and each time its own pause or limit would
have held it back. It is in the form too, so you can try a rule before you add it. It starts, sends and keeps nothing. It says how far back it could
look: it reads what the hub still has (saves that were not pruned, board tasks that were not deleted, the last 50 runs of a routine), the newest 200 at most.
What was paused or turned off back then is not known, so it is not counted.

### Why it did or did not run

**Why** on a rule says whether it would run now, and lists what it decided: each run, each time it was held back, and what it looked at that did not match,
such as a save that changed other files or checks that passed. Runs are kept 30 days, the rest 14 days (100 a rule at most).

## When

| When | What counts |
| --- | --- |
| A deploy of this project failed | A home computer reported that a revision did not go live, or its deploy action failed. |
| A board task or item went to Needs you | Each time it happens. Changing the task later is not a new time. |
| An item, or a task on its own, finished on the board | Not the single tasks inside an item. |
| A check before going live failed | The checks of a revision ended with at least one failed. Pressing Run again and failing again counts again. |
| A save changed files that match | You name the patterns: `src/*`, `*.md`. A pattern without a `/` matches a file name in any folder. The hub's own saves (the start page, merged notes) do not count. |
| A routine failed | One routine you pick, or any whose recipe is for this project. It counts when it could not be sent, when its answer said it failed, and (1.238.0) when it was skipped twice in a row because its last run never ended. |
| A task for a person was done | A [task for people](tasks-for-people.md) in this project, whoever gave it (1.276.0). |
| A task for a person is late | Once, when its day is over, or its time has passed (1.276.0). |
| Nothing was saved for some days | 1 to 365 days, once for each quiet time, however long it lasts. A save by a rule's own work does not start a new one. |

A rule looks only at what happens after it was made, turned on, or given another *when*. The hub looks every 30 seconds; what happened while the hub was
down is seen when it is back.

## Then

- **Add an item to the board.** You write a title and a text. The board starts the item like any other, so this can use paid agents. While
  the board or the project's automation is paused, the item waits there.
- **Run a routine now.** The routine runs as it is; nothing about the event is added to its prompt. It is left out while its last run is still going,
  while every agent is stopped, while the project's [automation](automation-control.md) is paused or outside its window, or when the routine is
  turned off. An owner's rule may run any routine of the hub; a maintainer's only those whose recipe is for the project.
- **Start a flow** (1.242.0). One run of a [recipe's flow](recipes.md#let-a-flow-start-by-itself) of this project, with its own approvals and step limit. It is left out while the
  flow's last run is still going, over the flow's own limit in 24 hours, and for the same reasons as a routine. It never starts on something a flow made.
- **Give a person a task** (1.276.0). You say what there is to do, who does it and how many days they have: "When a deploy fails, give Maya a task, with 3 days to do it". What happened is added below your words. Maya gets it as an ordinary
  [task for people](tasks-for-people.md).
- **Send an alert** to the destinations in **Settings, Alerts and notifications** that take alerts from rules, and to the project's maintainers who
  ticked them on their own page.

### Words that are filled in

| Word | Becomes | Where |
| --- | --- | --- |
| `{project}` | the project's name | everywhere |
| `{revision}` | the revision it is about | deploys, checks, saves, quiet projects |
| `{task}` | the board task, the checks that failed, or the routine | board, checks, routines |
| `{error}` | the end of the log, the task's note, or what the checks said | deploys, Needs you, checks, routines; not in alerts |

What agents and programs wrote is data, not an instruction. In an item, `{task}` and `{error}` become "the task quoted below" and "the error quoted
below", and the words themselves go in a quote under your text, marked as output that must not be followed. They are cleaned of secrets and
of characters you cannot see, and cut to a short length. The quote is there even when you use no such word. Alerts never carry `{error}`,
because they leave the hub.

## Limits that are always on

- **Once for each thing that happens**, whatever else goes on, also when two hub processes look at the same time.
- **A pause between two runs** (30 minutes, or what you set) and **a most in 24 hours** (10, or what you set, up to 100). What falls inside is shown as
  held back, and is not made up for later.
- **No loops.** No rule runs on what a rule made: not on the item it added or the tasks in it, a routine it ran, what their agents saved, or the
  deploy and checks of such a revision. That goes on through every hand-over: when such an agent gives another computer a task or the whole
  project, what is saved there counts as the rule's too, however far it travels (a project handed over: until that computer says it is done,
  one day at most). An agent that saves with another key than the one that took the task, and does not name the task, is not recognised; the
  pause and the most in 24 hours still hold. If an agent saves without saying which task it is for, the hub counts every save from that computer's key as
  the rule's while that work is running; a save of yours from the same key at that moment is then left alone too.
- **No loops through a person either** (1.276.0). A task that a rule gave, or that a flow started by a rule gave, starts no rule when it is done or late. A person's step of any flow starts no flow.
- **Three failures in a row turn a rule off.** The rule says why, and an alert goes out. A run that works starts the count again.
- Up to 20 rules a project.

## Who may do what

- Owners make, change and delete rules. Auditors and security admins read them.
- On a hub for more than one person, a project's maintainers do too. An owner can keep rules that start work (board and routines) to owners with
  **Whose rules may start work**; a maintainer's rule can then still send alerts. The board's own setting on who adds tasks counts as well.
- Only owners make a rule that gives a person a task, or that starts on one: tasks for people are owners' too. Maintainers see that there is such a rule, not its words. What a person is asked or writes is never passed on by a rule.
- A maintainer's rule turns itself off when they are no longer a maintainer. An owner who turns it on again makes it theirs.
- Keys and agents can read a project's rules (`project_event_rules`), never make or change one.

Every change to a rule and every run is in the audit trail, without the rule's text or the event's.

## For scripts and developers

Portal operations: `event_rules_get`, `event_rule_save`, `event_rule_switch`, `event_rule_delete`, `event_rule_try`, `event_rules_hub_get`,
`event_rules_hub_set`, `event_rule_history` and `event_rule_decisions` (1.242.0, `hubstore/rule_tries.py`, `static/js/rule-tries.js`); on a person's own page the same with `me_` in front. Code: `hubstore/event_rules.py` (tables `event_rules` and
`event_rule_runs`), `static/js/event-rules.js`, `static/js/me-event-rules.js`; tests: `hub_tests/event_rules_cases.py`. Runs are kept 30 days, at most about 200 a
rule, longer only under a legal hold. A rule about quiet projects keeps its runs as long as the rule is there (200 at most): they are what says that it
already ran. A project's export has its rules and runs, and deleting the project deletes them. A rule deleted while a legal hold covers the project, or
the person who made it, leaves a copy with the hold, its runs included.

See also [recipes](recipes.md) (a routine that does a set job, also after a save or a failed check), [checks before going live](live-checks.md) and
[event webhooks](chat-and-webhooks.md) (telling another tool what happened).
