# Waiting for you: at most N, 2026-12-23

Hub 1.273.0. Guide: docs/waiting-for-you.md. Item 86. No client change.

## What changed

- hubstore/look_limit.py (new): `look_limits` (the hub's number under project '', and a project's own; 0 is no limit), `look_told` (the alert for a project went out), `board_go` (Send it
  now, goes with the task). `LookPass` reads the counts once per look at the board, in a fixed number of queries, and only when a number is set.
- hubweb/look_ops.py (new): `look_limit_get`, `look_limit_set`, `look_waiting`, `board_task_go` (portal), `me_look_limit`, `me_look_limit_set` (a maintainer's own page).
- board.py `_plan`: asked after a task's prerequisites and before its price limit; `took` only for what is really planned, so a task no agent can take holds nobody up. `board_would`, a task's
  view (`held`), `board_list` (`look`, the portal's whole board only). recipes.py: an AI recipe that starts by itself leaves its run out. fair_queue.py names it as what limits a task.
- Lists: revisions.py (deletion), data_rules.py (export), project_copy.py (a copy keeps the number), admins.py, demo.py, audit.js.
- static/js/look-limit.js, me-look-limit.js (new): the line on the board and on both Homes, the list of what waits, the number in Settings, in Automation and on /me, Send it now.

## Choices

- New work under way takes a place as well as what waits. Otherwise the look 15 seconds later would start another one, and one decision would start several things.
- What was put off with Defer does not count. A person who defers everything has no limit any more; the guide says it does not count.
- Priority First counts only on work added in the portal: an agent could write First on its own task.
- No separate mark for security fixes: there is none on the board. First is that mark.
- The alert goes out only when something is held.

## Checks

- hub_tests/look_limit_cases.py: 17 tests, on SQLite and on a private PostgreSQL 16, with the real page scripts against a local server (portal_tests/look_limit_live.js).

## Untried

A real browser, 390 px, a screen reader.
