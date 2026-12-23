# Start from outside (for hub 1.261.0, 2026-12-23)

What changed: a project's Settings tab has **Start from outside**: addresses that a script or a service calls to start work an owner wrote. Off until an owner makes
one with a fresh sign-in; each start for an agent waits for a yes. Guide: [docs/start-from-outside.md](../start-from-outside.md). No client change.

The form page and starting flows (the second half of the plan) are not built: the owner has not decided on a form others can open.

## Files

- New: `hubstore/outside.py`, `hubstore/outside_store.py`, `hubweb/outside_web.py`, `hubweb/outside_ops.py`, `static/js/outside.js`, `docs/start-from-outside.md`,
  `hub_tests/outside_cases.py`, `portal_tests/outside_test.js`.
- `server.py`: the routes, and one more path of its own in the Guard. `hubweb/portal_login.py`: four operations that want a fresh sign-in.
- `hubstore/board.py`: the name for `outside:` in a card and a pop-up. For such work the words that came are left out where the board guesses from a task's text: skill hints,
  whether it is about screens, what a reviewer is told to look for; and the leader's choice of a Docker environment for its tasks is not taken. `hubstore/decision_memory.py`: the same.
- `hubweb/maintenance.py`: one step in the board's thread. Listed in `store.py`, `hubstore/admins.py`, `offboard.py`, `scim.py`, `users.py`, `data_rules.py`, `key_moves.py`,
  `project_copy.py` (a copy gets none), `revisions.py`, `hubweb/operations.py`.
- `static/js/`: `board.js`, `detail.js`, `handoffs.js`, `audit.js`, `settings-intents.js`; `static/index.html`, `static/style.css`.

## Tables

`outside_doors` and `outside_calls`, both new. A message and the work it starts are written in one transaction, so it starts once. Kept 30 days.

An older hub ignores both: the addresses answer nothing there, a task that waits for its yes still waits, but what a Docker worker made of such a task may land by itself.

## Differences from the plan

- No salt for the token's hash: it is 256 random bits.
- Letting more through is an operation of its own (`outside_loosen`), so that only this asks for a fresh sign-in.
- Turning off the yes also lets what it makes land by itself. The form says so.
- Every agent stopped, or the project paused, holds back tasks for agents only; a person's task and an alert still go.
- A person's task is due some days after it came, not on a fixed date.
- An AI Hub's own event webhook cannot use the signed kind, since it makes its own secret: it uses an address as the secret, and its retries count as one.
- No entry in the words list of Help: it holds 40, and is full.
- What waits for its owner closes no address: the newest 50 of each are kept, and only what the hub has not looked at yet counts for a 429. There is no number for the whole hub.

## After the second look

- `hubstore/board.py` `GROUP_HOLDS`: work from outside is refused in a task group with other work, such a group does not go out, and `_od_lands` looks at every task of a run's group and its item. Rests on 1.258.2
  (`waits-for-a-yes-2026-12-23.md`): no group before the yes, a reply is not the yes, hidden characters.
- `outside_calls.asked`: the work started behind a yes, so what it makes waits whatever the address says later. That row goes after 30 days: work that lands later than that waits too, also from an address without a yes.
- `outside_set` on an address that is on without a yes: other work, names or Only when belong to `outside_loosen`. Its answer's `changed` puts the names of the parts in the trail, never a word of them.
- `closed` in `outside_get`: why an address that is on answers nothing. A switch to one person turns other people's addresses off (`od_one_person`, `hubstore/users.py`).
- One message whose work cannot be made is `failed`, and the rest go on. Packed bodies, and text with a null in it, are refused with 400.
- `hub_tests/outside_cases.py` has 56 tests now; each new one fails on the code before it, but for two that say what stays as it was. They, the board's, the cloud agents' and
  the people's classes pass (404 tests), and this file's and `waits_yes_cases.py` also on PostgreSQL 16. The changed panel was not seen in a browser.

## Checks run

- The whole suite on two workers: 3210 of 3513 tests in its 540 seconds, the 7 known failures of this machine (tools over MCP) and one that counts the steps of the board's
  thread, now 18. That test was corrected, and it and every class not reached passed in a second run. The layout check needs a browser and was skipped.
- `hub_tests/outside_cases.py` (40 tests) also on PostgreSQL 16.
- The page's scripts against a hub over HTTP: listen, tick, look, turn on, call, yes.
- A hub in a process of its own, called with about 500 hostile messages: broken, deep, huge and odd bodies, a quote that tries to end its block, 25 identical calls at once,
  changed, old and repeated signatures, odd addresses, other tokens, a hub killed between a call and its work. One start for each message, no fault in the log, and neither the
  token nor the secret in the log, the trail or the data folder.

## Not tried

- A real GitHub, Zapier, n8n or phone; a real proxy in front; a real agent on such a task; the panel in a browser.

## Risks

- An agent reads the quote. It is marked, cleaned and looked through, and no marking makes a model immune: the yes is what stands before it.
- An agent on a computer of its own saves by itself unless the project's changes wait for review. The form says so while that is off.
- GitHub signs no time and no number, so the same body counts as new again after two days.
- The counts of calls in a minute and an hour are kept in the hub's process: a restart, or a second process, starts them again. The most a day is kept in the database.
