# One review page, hub 1.201.0 (2026-12-21)

Owner: Claude Duet. Item: UI-05 and UX-REVIEW in docs/orchestration-roadmap.md. Doc: docs/ui-redesign.md.

## What changed

- New static/js/review-surface.js (loaded after project-tools.js in index.html); static/js/approvals.js keeps the decision page it drew in
  approvalsDecisionLast; CSS rv-* at the end of static/style.css.
- The decision page leads with the five facts and the outcome row, names the yes, turns it off while the evidence is out of date, keeps a
  note in the tab, and offers Next decision and Back to list after a decision.

## Checks

- portal_tests/review_surface_test.js (run by hub_tests/portal_cases.py).
- The full suite and the layout check on eg-server's deploy gate.

## Risks

- The arrangement runs after the page draws; if approvals.js changes its button labels ("Approve") or class names (decision-body, actions),
  the page falls back to its old layout rather than breaking.
- Notes stay in the browser tab only; closing the tab loses them.
- Untried in a real browser and on a phone.
