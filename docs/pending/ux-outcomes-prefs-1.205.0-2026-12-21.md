# Interrupted actions and preferences, hub 1.205.0 (2026-12-21)

Owner: Claude Duet. Items: UX-15 and UX-16 in docs/orchestration-roadmap.md. Doc: docs/ui-redesign.md.

## What changed

- New static/js/pending-outcomes.js (wraps api for nine writes; Waiting to confirm list; read-only Check status) and static/js/prefs.js
  (per-account preferences with a visit-only fallback). board-views.js, home-calm.js, project-tools.js and start-example.js use prefs.js.

## Checks

- pending_outcomes_test.js, prefs_test.js and the earlier portal tests; the full suite and the layout check on eg-server.

## Risks

- device_code_approve can only be checked as "no computer waiting" (codes are not listed), so its result is coarse.
- A board_task_set without a status (a title edit) can only be Outcome unknown.
- Receipts on the server for these writes (as UX-12 has for create) are not built: the read-only checks are the fallback the roadmap
  allows for operations without them.
- Untried in a real browser with a real connection drop.
