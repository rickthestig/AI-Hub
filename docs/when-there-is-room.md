# When there is room

*Hub 1.274.0. No new client needed.*

A plan's allowance starts anew at its reset, and what was left is gone. Mark tasks and routines that are not urgent, and they use up what you would lose: for example the night before the week
resets, while more than 40 percent is left. As installed no plan may be used this way, and then nothing you mark goes out.

## Choose the plan

Settings, Tasks and board, **When there is room**. Tick a plan and press Save. The rest is filled in and can stay as it is:

| Setting | As installed |
| --- | --- |
| Only with more left than | 40 percent |
| How long before the week resets | 24 hours |
| How long before the short window resets (0: not then) | 1 hour |
| Only at these hours | off |
| At most a day | 5 |
| Always keep for me | 10 percent, of the week and of the short window |

The list shows what each plan last said it has left. Plans you wrote down under Usage are there by name; else each agent is one plan, on all your computers.

## Mark the work

- **A new task or item:** tick **When there is room** in Add to the board. A day is optional: from then on it goes out in any case.
- **A task or item in To do:** open it, tick, Save. Several at once: Select on the board, then **When there is room**. An item's mark holds for all its tasks. A task that came back can be
  marked too.
- **A routine with a schedule:** tick it in its form. From its planned time on it waits, and it runs once, however often its time came meanwhile.

**Send it now** in a task's pop-up lets one go all the same.

## When it goes out

All of this has to be true at that moment, and the hub looks again each time:

- the plan resets within the time you set, and has more left than you set
- its agent said so in the last 6 hours
- it is one of your hours, and the day's most is not reached
- the marked work before it is over, and a newer reading is there. So they go one at a time, not all at once.
  After a few measured runs one more may go without a new reading, when what those took says that it fits
- a computer with an agent on that plan is free. Marked work goes to no other agent, and to none whose model is paid for elsewhere

Everything else that can hold a task still does: the order of the board, prerequisites, a pause, a time, limits on spending, and how much may wait for you. Work without the mark goes first, as
always, and it can use up the room.

The short window counts by itself only while the week has as much left too, because what you spend in it comes out of the week.

## Where you see it

A waiting task says why on its card: "Waits for room: Claude Code resets Sat 09:00, 62 percent left, starts Fri 09:00 at the earliest". The next seven days and Coming up (behind the bell) list marked work apart, since it
has no set time. The weekly summary says how many ran this way.

## What it can't do

- **Only Claude Code says by itself what it has left,** and only when you use it in a terminal on a computer with the AI Hub client. Another agent can say it with the tool `usage_left_report`.
  With no reading, or an old one, marked work waits. A last day is a good idea.
- Plans you pay for by use, credits and spending limits never count: nothing is lost there. The hub can't see how an agent is signed in, though. If one of your computers runs the same agent
  with a key you pay for by use, write your plan down under Usage with the computers that use it, and tick that one.
- Cloud agents and OpenCode never get marked work.
- A recipe that starts after a save can't wait for room. Neither can a quick task; use Send later.
- A marked routine is not in your calendar feed, because it has no time.
- Reviews and fixes of marked work go out at once, also after the reset.

Only the hub's owners set this. For scripts: `plan_room_get`, `plan_room_set`, `board_room_set`, `routine_room_set`, `board_task_go`, and `room` on `board_task_add` (portal). Code:
`hubstore/plan_room.py`, `static/js/plan-room.js`; tests: `hub_tests/plan_room_cases.py`.
