# Merge queue, hub 1.183.0 - 2026-12-21 (Claude Duet)

What changed: MERGE-QUEUE (longer-term features, wave 1). hubstore/merge_queue.py (tables mq_settings, mq_entries, mq_tests): plan() (pure:
alone, then prefixes in order, then pairs to find the incompatible change; held states failed, incompatible, conflict, untested), temporary
revisions as overlays (patches._apply of each change in order over the latest revision, new texts stored as blobs readable by the testing
computer only), maint_tests runs of kind merge (added to REPAIR_HOWS and the NOT IN lists in maint_tests and maint_fix), mq_sweep in the
maintenance sweep, results keyed by revision (stale when the project moves on), 40 tests per revision, Approvals shows each queued change's
state (proposals.ITEM_EXTRAS). Ops merge_queue_set, add, remove, order, view, test. Portal: Work Log, Merge queue; Approvals line.

How it was checked: hub_tests/merge_queue_cases.py (6: plan finds the pair and lets the rest through; own and group failures; two changes in
different files that fail only together are held with each other named, an unrelated one passes, nothing is edited, saved or declined, runs
stay out of the schedule's report, Approvals shows the state; results go stale when someone saves and the queue tests again; a declined
change leaves the queue and bad input; wiring); the full suite.

Open: not tried with a real computer running real tests; no Git queue connection (a project linked to Git keeps its own). Risks: one test at
a time per project, so a long queue takes a while.

Next action: queue two real proposed changes on a project with a scheduled test on eg-server and read the result.
