# Catch up, what runs next, why a task is stuck, hub 1.206.0 (2026-12-21)

Owner: Claude Duet. Items: UX-17, UX-18 and UX-19 in docs/orchestration-roadmap.md. Doc: docs/ui-redesign.md.

## What changed

- New hubstore/upcoming.py (upcoming_runs, portal admin read, unaudited; store module list, hub admin read roles, demo reads).
- New static/js/catch-up.js (Home's two folded sections, wraps homeRefresh) and static/js/blockers.js (uxBlocker, used by board-views.js
  bvSummary's Next step).

## Checks

- hub_tests/upcoming_cases.py (4), portal_tests/catch_up_test.js; the full suite and the layout check on eg-server.

## Risks

- Home makes six more reads each time it opens (cost_ledger up to 500 rows); fine for one person, to watch on a large hub.
- "New blockers" means tasks needing someone that changed since the point; a task that was already blocked before stays out of the count.
- Deploy windows are not in What runs next: deploys follow saves, not a schedule.
- Untried in a real browser and through a real clock change.
