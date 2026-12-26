# Send it later

Hub 1.242.0. Send a quick task or a saved prompt once, at a time you pick or when an agent's usage limit resets. A board task can wait for a time too.

## A quick task or a saved prompt

- **Connect devices, Tasks:** write the task as always and press **Later…** instead of Send task.
- **Routines and saved prompts:** press **Later…** beside Send now. It goes once, with the words the saved prompt has at that moment. Its own schedule does
  not change. A saved prompt [with blanks](prompt-blanks.md) asks for them first, and that finished text goes out, also when the saved prompt changes
  before then.

Then pick when:

- tonight at 22:00, tomorrow at 8:00, or Monday at 8:00;
- a day and time of your own, up to 90 days ahead. Times are in the time zone you read the hub in (Settings, General, Display), and follow the clock
  changes there;
- when the usage limit of that agent resets. This shows when a computer has reported it. If the agent is still out of usage at that time, the task waits
  for the next reset, for up to 8 days in all.

When its time comes it is an ordinary quick task from the portal. The computer there asks its person first, unless it lets that agent run by itself.

## See it, change it, stop it

What waits is listed under the quick tasks form as **Sent later**, behind the bell in **Coming up**, and in [the week](week.md). Each has:

- **Change:** another time, or other words.
- **Send now.**
- **Cancel:** it is not sent. Undo, or Pick a new time, brings it back.

What went out, and what did not and why, stays in the list for a week.

## If the hub was off at that time

- Up to 12 hours late: it goes when the hub is back, and the line says how late.
- Later than that: it is not sent. You get one alert, and the line offers Send now and Pick a new time.

It is the same when every agent was stopped at that time. A task that cannot be sent, for example because its computer was removed, is not tried again by
itself: the line says why.

## Board work: not before a time

A task or item in To do can wait for a time. Set **Goes out** when you add it, or **Not before** in its pop-up. Until then it stays in To do and its card says so.
After that it goes out when its turn comes, and everything else holds as always: what it waits for, pauses, budgets and the project's policy.

- An item's time holds its tasks too, and the leader does not break it into tasks before then.
- Tasks in one task group go together, so they wait for the last of them.
- Pick **As soon as its turn comes** to take the time off.

## Good to know

- Only the hub's owners send later, as only they send quick tasks from the portal. No agent or key can.
- Files cannot be sent later yet.
- For board work and routines that should use up a plan before it resets, see [When there is room](when-there-is-room.md) (hub 1.274.0).
- Up to 100 can wait at once. The words are kept on the hub like those of a routine, and an old line goes after 30 days, or sooner when
  you keep quick task prompts for a shorter time (Settings, Data, Retention).

For scripts and developers: `send_later`, `later_list`, `later_read`, `later_options`, `later_change`, `later_cancel`, `later_now`, `board_not_before_set`, and `not_before` on
`board_task_add` (portal). Code: `hubstore/send_later.py`, `static/js/send-later.js`; tests: `hub_tests/flows_cases.py`.
