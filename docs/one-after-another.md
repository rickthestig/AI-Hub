# One after another (hub 1.301.0)

Several things wait for you: finished tasks, changes, plans. Go through them without going back to the list in between.

## Go through them

1. On **Home**, in Needs attention, press **Go through them**. It is there when two or more wait. **Jump to** finds it too: type "go through".
2. The first one opens over Home. Decide with the buttons it always had: Mark done, Send back, Approve, Decline, Start.
3. Then press **Next that needs you**. The number says how many are left. Nothing moves on by itself.

Not sure about one? **Skip for now** leaves it as it is and goes to the next. At the end you see what you settled, and what you skipped still waits. You can go through those again.

- On a keyboard, **n** goes on. While a change has files you have not read, **n** goes to the next of those first.
- If somebody else settles one meanwhile, it is left out. If something new comes, it is added at the end.
- Close or Back ends it, and Home is there as you left it.
- Open one task from Home, the bell, a project or the Board and settle it: when others wait, **Next that needs you** is offered there too.
- An approval may ask you to sign in again, as before.

It goes through tasks and decisions. An agent's question in Talk and a task for you as a person stay on Home; the end says how many there are.

## Read a change and decide in one window

**Read what it changed** in a task, and **Show changes** in Settings, Approvals, have the answers at the foot of the window:

- **Mark done** or **Approve**, with the same question as before.
- **Send back**. Notes you wrote on lines are sent. Without notes, you write what should be done next. Where no agent waits for an answer there is **Decline** instead.

Your answer counts for the version you read. If the work changed meanwhile, nothing is decided: the window says so and shows what is there now.

## Tasks open where you are

A task opens over the page you are on, and closing it brings that page back as it was. Its link works as before. On the Board of a wide window it still opens at the side.

## Where the code is

- `static/js/go-through.js` (names start with `nx`). What waits comes from `hcPlan` in `static/js/home-calm.js`, read again at each step. Nothing is stored.
- `static/js/route.js`: a task's address over any page; one round is one step of the history.
- `hubstore/review_guide.py`: `rvg_seen` makes the fingerprint of a change (`seen` in `review_guide`), `rvg_same` refuses another one. `board_task_set` takes it as `was.change`,
  `board_task_reply` and `approval_approve` as `seen`. Without it they work as before.
- Tests: `hub_tests/go_through_cases.py`, `portal_tests/go_through_live.js`, `waits_pass` in `portal_tests/layout_check.py`.
