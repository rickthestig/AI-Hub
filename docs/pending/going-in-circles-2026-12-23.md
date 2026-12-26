# Stop a run that goes in circles, 2026-12-23

Hub 1.267.0, with the client's part in aihub-1.98.0 (which goes out with hub 1.265.0). Guide: docs/going-in-circles.md. Item 74.

## What changed in the client

- aihubclient/circles.py (new): `Tracker` (steps in, a sign out; no clock, no files), readers for the transcripts of Claude Code and Codex and for the tool lines OpenCode prints, `newest_change` (whether a
  file of the project was written since) and `Watch`, which looks every 5 seconds while the claim says `circles`.
- task_live.py: `circle` in the live call, `circles` in `can`. A pause with the text `circle` ends by stopping the run when nobody answers. A wrap with that text does what the price stop does, in other words.
- tasks.py, project_worker.py (around the agent's work, never a review), worker_plans.py (Claude Code in Docker writes its transcript where the computer can read it, as when it is counted), run_cost.py (the note).

## What changed on the hub

- hubstore/circles.py (new), table `circle_runs`: one row for each run that was seen to repeat itself. hubweb/circle_ops.py: `circle_answer`, the portal's and an owner's only.
- board_live.py: `prompt_handoff_live` takes `circle` and answers that very call with the pause; `steer_note` out of `board_steer`; every steer passes `circle_added` and `circle_steered`.
- board.py: the setting `circles`; `circle_collect` after `cost_collect`; `circle` in a task's view, which says `needs_you` while the question is open. board_list sorts by that view.
- prompt_handoffs.py (`circles` in the claim), proposals.py (a stopped half change stays out of other tasks' checks), board_pickup.py (no quiet alert for a paused run), admins.py.
- static/js/circles.js (new), short hooks in board.js, board_live.js, board-arrange.js, board-views.js, home-calm.js, audit.js.

## Choices

- While a run is paused, its task stays `underway` in the database. Caps, groups, flows and evaluations then still see a run that is out: with `needs_you` a flow would have failed and an item would have been
  reviewed without it. Digests, plugin data and event rules read the database, so they hear of it only when the run is stopped.
- An answer counts only once the computer said that it did it. A Go on that came after the pause had ended does not turn half work into finished work.
- An edit in between clears all three signs, the same error too. The brief names a test after an edit as no sign. So an agent that edits and fails for ever is left to price limits and the limit of tries.
- A step that waits (sleep, BashOutput, "still running", "pending") counts only when it fails.
- Numbers in an answer are compared, except times, line numbers and ids: a job at 10% and at 20% says something new.

## For the lists of tables

`circle_runs` names no project, no key and no person, as `cost_stops` beside it. Its rows go with `board_task_remove`; rows that led to nothing go after 30 days. The board is in no export, so neither is this.

## Checks

- hub_tests/circles_cases.py: the store, the rights, the real page scripts against a real local server, a second process that answers while a run is paused, and the real Claude Code with a stand-in for its API: paused,
  on without being asked again, and stopped. client/tests/test_circles.py: transcripts of both agents, 17 kinds of no sign, whole tasks with stand-in agents. portal_tests/circles_test.js and circles_live.js.
- Whole hub suite in one process: 3705 tests. Outside the seven known EndToEnd over_mcp failures only one was this change's (key_moves.py, put right since). The others are classes that trip over what earlier ones
  left in the same process, on every branch of this round; run apart, they pass. Client suite: 986 tests, OK, and the classes near this change again after the last edits.
- On a private PostgreSQL 16 the store's classes pass.
- A hub put back to 1.261.2 starts on the same data, refuses `circle` and lets the paused run go on or be steered.

## Not tried

- The real Codex and the real OpenCode: neither is installed here. Codex's lines are those the client's other readers know. OpenCode's two ways of printing a tool are from its source as remembered: if a version
  prints another way, its runs are not looked after, and nothing else changes.
- A pause of a real Docker worker for this reason (the pause itself is the one of hub 1.122.0). Windows. The layout in a real browser.

## Second look

A review found four faults, put right with tests in `client/tests/test_circles.py`, `client/tests/test_task_live.py` and `hub_tests/circles_cases.py`:

- A secret that stood at the place where the line is cut was no longer known as one, so most of it could leave the computer. The whole text is cleaned first now, then cut.
- Keys and buttons pressed in a browser counted as the same step with the same answer, nine Tabs were a pause. They are left out unless they fail. Two pictures are the same only when their contents are.
- When the computer's last word was lost, finished work counted as stopped and its change was taken back later. The hub now goes by the answer itself: only one that says that the run was stopped is half work.
- A paused run that was cancelled or started again kept its process and its place for the rest of the 2 hours. It ends with the next call, and no reply goes back.

Not tried here either: a real browser tool, a real Docker worker.
