# When there is room, 2026-12-23

Hub 1.274.0. Guide: docs/when-there-is-room.md. Item 84. No client change.

## What changed

- hubstore/plan_room.py (new): `room_marks` (goes with its task), `room_routines`, `room_runs` (what went out this way and what it used, 400 days); the choices are one row in `meta`. `RoomPass`
  reads once per look at the board, and only when something is marked.
- hubweb/room_ops.py (new): `plan_room_get`, `plan_room_set`, `board_room_set`, `routine_room_set` (portal, owners).
- board.py: a marked task is held before the limit of 1.273.0, so it takes no place while it waits; only agents on a plan with room are looked at for it. `room` on `board_add`, `board_task_add`
  and templates. routines.py is unchanged: its hooks carry the wait.
- week.py, upcoming.py: `when_room`, apart from the timed list. weekly_digest.py: one sentence. fair_queue.py, board_places.py: held work is not "the next one".
- static/js/plan-room.js (new): the tick, the pop-up, Settings, several at once, the routine, the seven days.

## Choices

- Nothing goes out this way until an owner ticks a plan. Marked work then waits; it does not fall back to going out at once.
- One at a time for a plan until a newer reading is there, or three measured runs say the next one fits.
- A reading older than 6 hours counts as none.
- An older hub ignores the tables: marked work goes out there like any other.

## Checks

- hub_tests/plan_room_cases.py on SQLite and on a private PostgreSQL 16, with the real page scripts against a local server (portal_tests/plan_room_live.js).

## Untried

A real browser, 390 px, a screen reader, a real plan at its reset.
