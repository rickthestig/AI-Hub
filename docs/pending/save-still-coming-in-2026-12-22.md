# A save still coming in is no approval, 2026-12-22

Hub 1.241.1, client unchanged (aihub-1.93.0). Seen by the owner on Home while 1.241.0 was being saved in seven parts.

## Cause

`release_parts.py` held the deploy as it should, but `approvals.py` listed every held task as waiting for a yes, and `waiting_count`, the decision
inbox, the daily list, webhooks and the weekly digest all counted from there. The approvals alert was not sent for such a hold, except in a project
whose deploys always need a yes: there it went out at the first part.

## What changed

- `approvals.SELF_GOING`: functions naming held deploys that go on by themselves. `release_parts.py` names those whose series is open and had a part
  within `PARTS_QUIET` (one hour). `approvals_inbox` returns them as `by_itself`, outside `waiting` and `count`; `approval_approve` still takes their id.
- `parts.words` says which parts are missing. A series quiet for an hour, incomplete or expired is an approval as before.
- `tasks.ALERT_LATER`: the alert of a deploy the owner's rule holds waits for the last part (`release_part_holds.owner` 2: alert still owed).
- `tasks_list` adds `waits` to a held row. `deploy_pipelines` adds `parts` to a home while a save is coming in.
- Recent device tasks: the heading matches the order (newest first; failed rows are kept when the list is folded).

## Checks

Five new cases in hub_tests/worklog_cases.py (ReleasePartsTests). Not yet seen in a real browser. Holds by the checks before going live and by the Git
checks still count as approvals while the checks run: they can also be sent anyway, and this change leaves them.
