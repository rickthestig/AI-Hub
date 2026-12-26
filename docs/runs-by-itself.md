# Everything that runs by itself

Hub 1.276.0. One page lists what starts without anybody pressing something: what starts it, whether it is on, how its last run ended and when it runs next.

- **For one project:** open the project, press **Tools**, **Runs by itself** (it was called Automation). Below the list is what may run by itself at all: see [automation control](automation-control.md). A pin or
  link you had to Automation still works.
- **For the whole hub:** Settings, **Tasks and board**, **Runs by itself**. Or type "runs by itself" in Find a setting.

## What is on it

| Kind | What it is | Its own guide |
| --- | --- | --- |
| Flow | Steps for agents and people, one after another or side by side | [Recipes and flows](recipes.md#flows) |
| Routine | A task the hub sends on a schedule, or a recipe that runs after a save or a failed check | [Recipes](recipes.md) |
| Rule | When this happens, do that | [Rules](event-rules.md) |
| Address from outside | A form, script or service that starts work you prepared | [Start from outside](start-from-outside.md) |
| Scheduled test | Tests on a computer of yours, on a schedule | [Scheduled tests](scheduled-tests.md) |
| Dependency check | Looks for new versions and known issues | [Dependencies](dependencies.md) |
| README refresh | Brings the README up to date when the version rises | [README refresh](readme-refresh.md) |
| Work from Git | Issues, failed checks and pull request comments that become work | [Work from GitHub](git-work.md) |
| Repeating board work | Jobs that a plugin puts on the board | [Plugins](plugins.md) |

What is on comes first, then what only runs when you press **Run now**, then what is off. The whole hub's list leaves out the checks that are off in a project; the project's own list has them.

Not on the list, since they start no work: the check of [new packages](new-packages.md), which looks when a change or a save brings one, and, from hub 1.278.0,
the look for new errors after a deploy (Tools, **New errors**). What waits for [room in a plan](when-there-is-room.md) says so in its row, if it is a routine; a board task says it on the board.

Each row has:

- **On**: the thing's own switch. A flow or routine is turned on again as it was set.
- **Run now**, where the thing can be started by hand.
- **Open**: its form. A flow, a routine and a rule open right there; the rest opens where it is set.
- **Delete**, for a flow. You can undo it for an hour.

"Next" is a time where the thing has a schedule, and "when it happens" where it waits for something. "It would not run now" says what is in the way.

## What holds everything back

If something stops all of it, the page says so at the top, with the reason: every agent is stopped, the project is archived, its automation is paused, nothing may start by itself, it is outside the hours you set, as much
[waits for you](waiting-for-you.md) as you allow, or rules are off for the whole hub.

## New

Press **New** and pick what you want. For the whole hub, pick the project first.

- **Flow.** Give it a name and say what its first step is and who does it. The hub makes what it needs behind the scenes and opens the flow, where you add the other steps. It runs when you press **Run now**, until you say when it
  starts by itself.
- **Routine, rule and address** open the form each of them has, with the project filled in. A routine belongs to the project only with a recipe; without one it is the whole hub's, a pause of the project does not hold it, and the form says so beside the button.

## A person as a step

A step of a flow, or what a rule does, can be a task for a person. See [a person in a flow](recipes.md#a-step-for-a-person) and [give a person a task](event-rules.md#then).

## Who sees it

- Owners see all of it.
- Security admins and auditors see, in the projects they are in, the parts they may read elsewhere. The page names what is left out. They get no switches.
- Members do not have this page. A maintainer finds the project's rules on their own page, as before.
- No key and no agent can read it.

## For developers

`self_runs(project_id='')` reads what each part keeps and stores nothing. Each row carries the operations that switch, run or delete it, and the page calls those, so every right and check stays with its part. `flow_new` makes a flow in
one go; `self_routine_switch` and `self_flow_switch` turn a routine or a flow on or off with everything else as it is now. Code: hubstore/self_runs.py, hubweb/self_ops.py, static/js/self-runs.js. Tests:
hub_tests/self_runs_cases.py, portal_tests/self_runs_test.js.
