# Routing shadow runs, hub 1.181.0 - 2026-12-21 (Claude Duet)

What changed: P2 SHADOW. hubstore/route_shadow.py (table rs_runs): route_shadow_run replays board_attempts of the last 1 to 90 days (with
each task's role) under the effective current and proposed routing rules (route_rules.effective, judge, prefer_rank; per-day and per-month
counts for caps), and reports changed routes, violations of the proposed rules, a known-cost range from the cost ledger per route (unknown
never zero), quality per route from the newest finished evaluation that ran it (evals.board_eval_compare) or unknown quality, and the changed
tasks as a suggested evaluation set. route_shadow_get, route_shadow_list, route_shadow_adopt (preview, then approve; accept_unknown_quality
when needed; refused when the rules at that level changed since, or already adopted). Portal: Work Log, Routing shadow.

How it was checked: hub_tests/route_shadow_cases.py (5: replay counts, violations, costs and unknown quality with no hand-out and no rule
change; adoption explicit, quality flag, once only, refused after a change; quality from an evaluation; bad input; wiring); the full suite.

Open: not tried on the real board's hand-outs. Risks: readiness at the time is not replayed; at most 2000 hand-outs per run.

Next action: replay two weeks of real hand-outs under a stricter rule and read the changes.
