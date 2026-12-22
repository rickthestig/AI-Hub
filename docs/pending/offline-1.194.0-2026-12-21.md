# Offline review and planning, hub 1.194.0 - 2026-12-21 (Claude Duet)

What changed: OFFLINE (longer-term features, wave 3, the last of them). hubstore/offline.py (tables od_devices, od_drafts, od_conflicts,
od_plans): opt-in per desktop with projects (owner, step-up); offline_pack of summaries; offline_sync with one record per draft id (a
'sending' record holds the id while a comment or edit is applied), access rechecked per draft, task edits compared with the task's updated
time, conflicts once, refused kinds; offline_resolve once; offline_plan_start adds a plan to the board on the hub. Portal: Work Log, Offline
(pack and queue in localStorage, sent on the browser's online event).

How it was checked: hub_tests/offline_cases.py (5: the pack holds summaries only; an edit against a changed task gives one conflict over two
reconnects, the comment posts once, resolve once, the plan goes to the board on the hub; an unchanged task takes the edit and a status change
is refused; a project off the list and a revoked desktop discard drafts unsent, an approval is refused, the pack is refused after a revoke;
wiring); the full suite.

Open: not tried on the desktop app with the network off; the page itself must already be open (no offline page cache). Risks: drafts live in
the desktop's local storage until sent.

Next action: opt in the desktop app, go offline, queue drafts, reconnect.
