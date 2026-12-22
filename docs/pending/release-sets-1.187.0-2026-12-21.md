# Coordinated releases, hub 1.187.0 - 2026-12-21 (Claude Duet)

What changed: RELEASE-SET (longer-term features, wave 2). hubstore/release_set.py (tables relset_plans, relset_runs): release_set_plan
(topological order from contracts._consumers, owners from project_members, compatibility from contracts_check, rollback limit from
release_guard._release_info against the revision it replaces, gates from release rules, live checks and the Git link, the step's scheduled
test; versions by name), release_set_rehearse (one at a time per version), rs_sweep (one step at a time with maint_tests runs of kind release;
a failure stops the later steps and keeps the earlier evidence; an irreversible step waits), release_set_decide (go or stop). Run kind release
added to REPAIR_HOWS and the NOT IN lists. Portal: Work Log, Release set.

How it was checked: hub_tests/release_set_cases.py (4: providers first with owners, windows and limits, new versions; the second of three
steps fails, the third never runs, the first's run is kept, nothing is sent again; an irreversible migration waits, stop ends it, go runs all
three in order; bad input and wiring); the full suite.

Open: not tried across real services. Rehearsals run scheduled tests, not staged deploys. Risks: the order comes from contract and graph
links only.

Next action: plan three real projects that use each other and rehearse them.
