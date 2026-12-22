# Find the breaking revision, hub 1.176.0 - 2026-12-21 (Claude Duet)

What changed: P1 BISECT. hubstore/regress_bisect.py (table bs_runs): bisect_estimate, bisect_start, bisect_get, bisect_list, bisect_cancel
and bs_sweep. Runs are maint_tests runs of kind 'bisect' planned with maint_tests._plan on a pinned revision; 'bisect' joined REPAIR_HOWS
(maint_tests.SIDE_HOWS) so they stay out of the schedule's report, never displace its runs and never open a repair (maint_fix's failed-run
query). Phases: check the bad end, the good end, halve over saved revisions (pruned and untestable ones skipped), confirm the bad and good
neighbours again; a range with why for flaky, untestable, pruned or budget. Portal: Work Log, Find the breaking revision.

How it was checked: hub_tests/bisect_cases.py (6: seeded fault at revision 11 of 16 found within budget, no repair opened and kept out of the
report; a flaky second run gives a range; an untestable revision stays in the range; pruned history stays in the range; the budget ends it
with a range; wrong ends and ops); maint_tests, maint_fix and run_live cases; the full suite.

Open: not run on a real computer. Risks: each run downloads its revision's files; a long range on a slow test takes time (the estimate says).

Next action: on a project with a scheduled test that fails, Estimate and Start, then read the answer.
