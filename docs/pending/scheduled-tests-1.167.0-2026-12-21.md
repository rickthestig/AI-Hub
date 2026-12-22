# Scheduled tests on a pinned revision, hub 1.167.0 with client aihub-1.84.0 - 2026-12-21 (Claude Duet)

What changed: MAINT-TEST from the next delivery sequence (Erek, Dec 21: "Start working thru the backlog in the roadmap"). hubstore/maint_tests.py
(new tables mt_schedules and mt_runs): inventory (the project's computer checks, check names already run, its Git CI files with triggers and
cron lines, computers that hold it with online and Docker state), preview (next three runs in the schedule's time zone, overlapping CI crons
and push triggers, other scheduled tests on the same computer, notes), approval-only save, on/pause/off (off keeps history and cancels what
waits), Run now, the sweep in the board thread (occurrences recorded once by schedule and intended time before dispatch, missed times
recorded, the newest missed one run once within a day, a clock moving back adds nothing, a run nobody picked up in 15 minutes missed, a run
claimed and silent past its limit plus 15 minutes an infrastructure failure, a lapsed claim resumes on the same revision, a gone task cannot
resume), the computer's answer read from its "Maintenance test: {json}" line (passed, failed, timed_out, infra, skipped, changed), commands
bound at the first run and a change pausing the schedule. Client aihub-1.84.0: aihubclient/maint_tests.py runs the check's own commands on
the pinned revision in a temporary folder, in a container of the image's digest (no network unless allowed, no socket, no secrets,
--cap-drop ALL, no-new-privileges, own user), removing a timed-out container by its unique name. Portal: Work Log, Scheduled tests.

How it was checked: hub_tests/maint_tests_cases.py (11: preview and CI overlap, pass/fail/time-out with the pinned revision, replayed tick,
offline host and fallback host, never picked up, hub down and clock back, revision saved during the run and a duplicate answer, changed
commands and an old client, off keeps history, silent computer) and client/tests/test_maint_tests.py (7, with a fake Docker); full hub and
client suites in the cloud copy (only the known cloud-only failures).

Open: nothing has run on a real Docker host. Risks: a check whose commands need the project's secrets fails by design (scheduled tests get
none); an image without the test's tools fails as a test failure, not infrastructure; on Windows Docker Desktop the folder mount needs the
drive shared.

Next action: `aihub.py update` (aihub-1.84.0) on eg-server, `aihub.py checks add tests "..."` in a project folder there, approve one schedule
in Work Log, Scheduled tests and watch a pass, a failure and a missed run (turn the computer off for one time).
