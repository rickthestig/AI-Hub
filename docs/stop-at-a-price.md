# Stop at a price

*Hub 1.257.0. Needs client aihub-1.97.0 on the computers that do the work: run `aihub.py update` there.*

Say how much one piece of board work may use, in US dollars at list prices. When its agent has used about that much it stops, and the task waits for you. On a
plan these dollars are not money, but they still keep one task from using up your week.

## Set a limit

- **For something new:** in **Add to the board**, fill in **Stop at $**. The limit holds for the whole item: planning, all its tasks and their reviews by computers
  together.
- **For something that is there:** open the task or item and fill in **Stop at $** under **Stop at a price**. Empty, there is no limit.

You can set or change a limit while the work runs. The computer hears of it within about 20 seconds, counts what the run used already and goes on counting. Lower than
what is used already, it stops. Raised before the computer was told to stop, the run goes on.

A run can't always be counted from the middle: its computer has an older client, its agent is one that can't keep a limit, or it is Claude Code in Docker. Then the task says **The run that is
out now is not counted** and why, and the limit holds from the next run on. **Start it again** stops that run and sends the task out anew, with its limit.

A task can have its own limit inside its item's. Both hold, and the first one reached stops it. The tasks of a task group are done in one run, so a limit on any
of them holds for the group.

As installed nothing has a limit. Only owners can set one, in the portal. An agent can't set or raise one.

## While it runs

The computer reports what the run has used about every 15 seconds. The card says "About $1.32 of $2.00 used", and the pop-up says when that was counted.

What counted work uses is in Usage and cost, so it counts toward your budgets and spending caps. One exception: its tokens without a price hold no other work back, and the page of the rules says how many there are.

**It is about, never at most.** The agent is stopped between two of its answers, so one long answer can take it over the limit.

## When it stops

The task moves to **Needs you** with the last thing the agent said. Then you choose:

- **Go on.** Say how much more it may use. The same computer and agent go on in the same conversation when they can. If another one takes it, or the
  work ran in Docker, it starts again with its last answer to go by, and the task's history says so. A half finished change the stopped run had staged is taken back
  first, so that it can't clash with the whole one. You can still read it in the task, under **The unfinished change of the run before**. In the folder of a run on the computer
  itself, `hub-changes.patch` becomes `hub-changes.stopped.patch`, and only a new one is saved.
- **Look at the work first.** What it said is under **Result**. A change it had made in Docker is staged for you to read.
- **Leave it.** Cancel the task, or let it wait.

Nothing unfinished goes into the project by itself, no review starts, and it does not count as a failed try. When an item's limit is reached, everything that runs
for it is stopped, and **Go on** on the item, or on any of its stopped tasks, sends all of it on. A task you remove stays in the item's figure.

A run that ended by itself just before the stop reached it is finished work. It moves on as usual, but no review starts until you press **Go on**.

To carry on by hand, take it over as any other run: the commands the portal shows (`aihub.py task takeover` and `aihub.py task save`) find the folder it went on in.

## Which agents can keep a limit

| Agent | Can it be stopped at a price? |
| --- | --- |
| Claude Code and Codex on a computer | Yes |
| Claude Code and Codex in Docker | Yes |
| OpenCode in Docker | Yes, when the provider says how many tokens each answer took |
| OpenCode and other agents on a computer | No |
| Cloud agents | No |
| A leader that works through its API | It works, and its cost is not in the figure |

A task with a limit goes only to an agent that can keep it. When there is none it waits in To do and says why, for example "laptop needs aihub-1.97.0 to keep its price
limit".

A run with a limit that can't be counted after all is ended rather than left to run without one: nothing was written down for 150 seconds after its agent began, its answers don't say
what they took, or its reports have not reached the hub for 3 minutes. The task says which. A slow first answer is waited for.

**Every model needs a price.** The hub knows the list prices of Claude models. For Codex and others press **Set a price** and fill it in once. A run on a model
without a price is stopped, because its limit can't be kept.

## Count all board work

Only work with a limit is counted while it runs. To see all board work in Usage and cost, open **Does my plan pay off?** and press **Count it from now on**, beside
"Not counted: board work". It is off as installed, because it changes two things: your budgets and the spending caps of the routing rules see board work too, so
they are reached sooner, and a cap in dollars holds work back while a model has no price.

## Good to know

- A required review (Docker, with checks) is not stopped halfway. It can end above the limit.
- After a stop in Docker, a project that requires a review keeps the unfinished change on that computer. The answer says where.
- There is no limit for sessions at your keyboard or for quick tasks. For a whole project, use a spending cap in the routing rules.
- With an older hub or an older client nothing changes: there is no limit to keep, and an older client is never given a task that has one.
