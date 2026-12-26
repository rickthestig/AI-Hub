# How hard agents think

*Hub 1.268.0. Needs client aihub-1.98.0 on the computers that do the work: run `aihub.py update` there.*

An agent can think little or much before it answers. Much helps with hard work and uses more of your plan. Say once which kind of work gets how much, and small tasks run with
little thinking and hard ones with much. As installed nothing is chosen, and every run goes as it is set on its computer.

## Choose it by kind of work

**Settings, General, Thinking**, right after Setup and routing. Each kind of work has one choice: **As set on the computer**, **Low**, **Medium**, **High** or **Highest**.

| Kind of work | What it is |
| --- | --- |
| Planning | Breaking an item into tasks |
| Small tasks, Big tasks | By the size the leader or you gave it |
| Fixes | Work that a review or you sent back. As installed it follows the size of the task |
| Reviews | Of one task, or of an item's tasks together |
| README refreshes | The hub's own README work |
| Routines | A routine's run, automation recipes included |

**Suggest** fills in low for small tasks and READMEs, medium for big tasks, and high for planning and reviews. It saves nothing: look at it, change what you like, then press **Save**.

**One step higher after a failed try** gives work that was sent back, or that an agent could not do, one step more than its first try had. It is off as installed, and it does not
hold for planning and reviews.

What you save holds from the next work the board hands out. What is out now goes on as it is.

## Choose it for one agent or one task

- **An agent on the board:** Board, Sub agents, **Edit**, **Thinking**. It holds for the work that agent gets.
- **Something new:** **Thinking** in **Add to the board**. It holds for the whole item: planning, all its tasks and their reviews.
- **Something that is there:** open the task or item, **Thinking**.

The most exact choice wins: the task's own, then its item's, then the agent's, then the rule for the kind of work. **As set on the computer** is a choice too, so one task can be
left out of a rule. The tasks of a task group are done in one run, which gets the highest step any of them has.

Only owners can choose. An agent can't: nothing it writes changes a step. It may say how big a task is, as before, and your rule goes by that.

## Which agents can

| Agent | What it is told |
| --- | --- |
| Claude Code | `--effort` low, medium, high or xhigh |
| Codex | `model_reasoning_effort` low, medium, high or xhigh |
| OpenCode on a computer | The variant of its model, when the entry names a model that has variants |
| Claude Code and Codex in Docker | The same as on a computer |
| OpenCode in Docker | Nothing: the models it runs there have no variants. It runs as set |
| Other agents, cloud agents, a leader through its API | Nothing. They run as set |

A choice that no computer can keep is grey, and beside it you read why, such as "needs aihub-1.98.0 there".

If a model does not have a step, it runs at the next lower one it has, never at a higher one. If an agent says it does not know the option, the same run starts once more without
it. The task does not fail because of it, its history says so, and the hub does not offer it again for that agent there until its next version, or a week later.

When a Docker worker has its own work reviewed before it hands it in, that review stays as it is set, a required one too.

## See what it did

- **The card** says "Thinking: high". The task's pop-up says at which step its last run thought, by which rule, and why when it was another one.
- **How work went** (Work Log, **By thinking**): for each step the tasks, runs, how many passed at the first look, and about what they cost.
- **The cost ledger** (Work Log, Agents and costs): the step of each attempt, and the month by step.
- **An evaluation** can run the same agent and model at two steps, on the same tasks.

A cost is only known for runs that were counted: those with a price limit, or all of them with **Count it from now on**
([stop at a price](stop-at-a-price.md#count-all-board-work)). For the others it says **Not known**, never $0. **Passed at first look** means done without a fix and without a failed try.
In the ledger a task counts for that in the month its work began, at the step it began with.
Small numbers say little: compare steps once each has at least five tasks.

## When it does not do what you chose

- **"that computer needs aihub-1.98.0":** run `aihub.py update` there.
- **"has no such setting":** the agent there is too old, or its model has no steps (Claude Haiku and Sonnet up to 4.5 have none).
- **"the command that computer runs the agent with says itself how hard":** its `switch.json` names the option in that agent's command. That holds.
- Claude Code's own settings file can set `CLAUDE_CODE_EFFORT_LEVEL` under `env`. That wins over the hub, and the hub can't see it.

## For the hub's owner

A hub put back to an older version leaves the choices where they are and runs everything as set on its computer. The same happens with a newer hub and an older client. A run's step
is kept for 400 days.

*Built in `hubstore/thinking.py` (tables `thinking_rules`, `thinking_picks`, `thinking_runs`, `thinking_ready`), `hubweb/thinking_ops.py`, `static/js/thinking.js` and
`client/aihubclient/effort.py`, which has the one table of what each agent calls a step.*
