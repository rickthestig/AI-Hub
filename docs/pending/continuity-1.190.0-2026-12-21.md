# Recovery targets by project, hub 1.190.0 - 2026-12-21 (Claude Duet)

What changed: CONTINUITY (longer-term features, wave 2). hubstore/continuity.py (tables cn_objectives, cn_rehearsals): continuity_set/clear
(RTO 1 to 10080 minutes, RPO 1 to 43200); continuity_status compares each project's newest revision with the newest at or before the newest
backup (revisions and minutes at risk), the backup schedule with the RPO, the standby hub, and the last rehearsal's time to the first
verified task with the RTO; continuity_rehearse copies or decrypts the newest backup into a temporary folder and runs `python -m
hubstore.continuity` there (restore, integrity, projects, first task, verified read-back, stale save refused). Portal: Work Log, Recovery
targets.

How it was checked: hub_tests/continuity_cases.py (2: a failed rehearsal counts as a miss; a real rehearsal in its own folder passes every
step with the live hub's projects unchanged; a project meets its targets, another misses on the backup schedule; a save after an old backup
puts work at risk and misses; clearing; limits and wiring); the full suite.

Open: not rehearsed on the real hub's backup. Risks: a backup made while the hub's at-rest encryption is on opens without the web token, so
sealed fields stay sealed in the copy (the rehearsal does not read them).

Next action: set targets for a project and press Rehearse losing the host.
