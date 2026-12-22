# Drift, hub 1.189.0 - 2026-12-21 (Claude Duet)

What changed: DRIFT (longer-term features, wave 2). hubstore/drift.py (tables dr_baselines, dr_exceptions, dr_findings, dr_plans):
drift_baseline_set records a project's Docker profile choice and internet allow list; drift_check compares them with now, and each computer
seen in 7 days with the hub's client_version and worker_stack_version and its worker_image report; findings open, waiting (computer not
reported since) or verified; drift_exception_add/remove (1 to 30 days, reason); drift_plan and drift_plan_decide (owner, step-up): restore via
project_egress_set / project_environment_set, accept as the new baseline, or queue the computer's 'update' task (not while board work runs).
Portal: Work Log, Drift.

How it was checked: hub_tests/drift_cases.py (3: a changed network rule found, an exception respected and counted again once expired,
restored on approval and verified; an out-of-date worker client and image found with a secret in its stack note left out, update queued,
findings open until the computer reports again, then verified; profile drift accepted as the new desired state, decline, exception limits,
wiring); the full suite.

Open: not tried on a real worker rebuild. Risks: computers are named by hostname, so two with one hostname share a finding.

Next action: record a desired environment for a project with Docker workers and check after the next worker update.
