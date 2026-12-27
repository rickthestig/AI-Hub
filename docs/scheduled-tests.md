# Scheduled tests on a pinned revision (hub 1.167.0, client aihub-1.84.0)

MAINT-TEST, the first of the four requested priorities in the [next delivery sequence](orchestration-roadmap.md#next-delivery-sequence).
A project's test runs on a schedule, also on days with no save, on the newest revision at that time. The revision is pinned when the run is
recorded, so a save during the run changes nothing about what was tested. Results are kept apart from the [checks before going
live](live-checks.md): a scheduled test never holds, releases or changes a deploy.

## What runs, and where

- **The test** is a computer check: commands the computer keeps itself in its own agent.json, under the project, added in the project
  folder there with `aihub.py checks add tests "python3 -m pytest -q"`. The hub only names the check and never sends a command.
- **The computers**: one to three that hold the project, in order: your own enrolled computers whose key may use every project (since hub
  1.329.0), a project's home computers, and any computer granted access in the project's Settings tab. Another person's computer counts only by a grant or as a home. The first that checked in within the last 10 minutes takes the run;
  the others are named in the run's note.
- **The image**: with an image (such as `python:3.12-slim`) each command runs in a fresh container of that image, resolved to its digest
  first (pulled once when missing). The revision's files are mounted at /work. The container gets no network unless allowed, no Docker
  socket, no project secrets, no capabilities and no new privileges, and runs as the computer's own user on Linux. Without an image the
  commands run directly in a temporary folder with a minimal environment; the preview says that this is not isolated.
- The revision is downloaded into a new temporary folder that is removed afterwards. The project's own folder on that computer is never
  touched.

## Consent

Work Log, pick the project, **Scheduled tests**. Pick the check, the computers, the schedule (the routines' words: `daily 02:30`,
`weekdays 06:00`, `mon,thu 18:00` or `every 12h`, at most every 2 hours), the time zone, the image, network access, the time limit (1 to
240 minutes) and what a missed time does. **Preview** shows the next three runs in that time zone, the computers and whether they are
online or lack Docker, and any CI job of the project (GitHub workflows, a GitLab pipeline) or other scheduled test that would run at the
same time. Nothing is saved until **Approve and turn on**.

The approval covers the check's name, the computers, the image, network access and the time limit. The commands themselves are bound at the
first run: the computer reports their fingerprint, and a later run whose commands differ is not run. The schedule pauses with the reason,
and turning it on again accepts the computer's current commands. A computer that no longer holds the project pauses the schedule too.

## Each time

Every time is recorded before anything is sent, keyed by the schedule and its intended time, so a replayed tick, a restart or a second
thread of the hub never makes a second run. A time the hub missed (it was down, or its clock jumped) is recorded as missed. With "Run the
newest missed time once" (the default) the newest one still runs when the hub is back within a day; with "Skip" the schedule waits for its
next time. A clock that moves back adds nothing. While a run is still running, the next time is skipped rather than run alongside it.

| Result | Meaning |
|---|---|
| Passed | Every command ended with exit status 0 |
| Test failed | A command's own exit status was not 0 |
| Timed out | The run passed its time limit; its container is removed by its unique name |
| Infrastructure failure | Docker missing or its daemon down (exit 125 to 127), an image that cannot be pulled, a download that failed, a command not found, a client older than aihub-1.84.0, or a computer that took the run and went silent past the limit and 15 more minutes |
| Skipped | The computer has no check of that name, the commands changed, or the previous run was still running |
| Missed | No computer was online or could be [woken by the hub](other-computers.md#wake-a-computer-when-work-waits), or the computer did not pick it up within 15 minutes or before the next time |
| Cancelled | The schedule was paused or turned off before a computer took the run |

Each result names the revision it tested, the image digest, how long it took and the end of its output (secrets removed by the hub, about
6,000 characters kept). A revision saved during the run is named in the result. When a computer restarts in the middle of a run, the hub
hands the same run out again on the same revision after the task's claim lapses; when the run's task is gone after a restore, the result
says it cannot resume and the next time runs as planned.

## The report

For each scheduled test: the last verified revision (the newest that passed), the last result, its age, its duration, the next run and the
next action. Pause and Turn off keep every result (the newest 200 per schedule are kept).

Admin calls: `maint_tests_inventory`, `maint_tests_preview`, `maint_tests_set` (with `approve: true` to save), `maint_tests_state`,
`maint_tests_run_now`, `maint_tests_get`, `maint_tests_runs`.

## Not done yet

- A real run on eg-server's Docker needs aihub-1.84.0 there and a check added in the project folder.
- Repair proposals from a failing run: [repair proposals](repair-proposals.md) (hub 1.168.0).
