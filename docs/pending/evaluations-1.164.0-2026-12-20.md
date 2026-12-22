# Model and workflow evaluations, hub 1.164.0 (2026-12-20, Claude Duet)

December 20 review, larger proposal 2 (docs/orchestration-roadmap.md, docs/evaluations.md). Base revision 841.

- Changed: hubstore/evals.py (new: versioned sets from redacted replay records and hub-checked criteria, runs per variant in replay
  previews held to a roster entry, budget of runs, spend and hours, scoring, comparison, adoption into Setup and routing after a preview),
  hubstore/acceptance.py (a finished task's criteria read its last work hand-off), hubstore/board.py (sweep in the board tick), store.py,
  hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js (Work Log: Evaluations, and Add to an evaluation set);
  tests hub_tests/evals_cases.py (3); server.py VERSION; docs.
- Checked in the cloud copy: the new tests, including a cheaper model losing on quality and refused for adoption; the full suite.
- Not tried: a real run with real agents and real usage reports, the Work Log view in a real browser.
- Risks: cost is only as good as the usage the agents report for each hand-off (the hub shows coverage); a claims criterion needs the
  hub's claims check to have run on the run's candidate, so it may read waiting for a while.
