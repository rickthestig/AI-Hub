# The graph around a change and offline edits field by field, hub 1.209.0 (2026-12-21)

Owner: Claude Duet. Items: UX-22 and UX-23 (and UX-GRAPH, UX-OFFLINE) in docs/orchestration-roadmap.md. Doc: docs/ui-redesign.md.

## What changed

- New static/js/graph-focus.js and static/js/offline-reconcile.js; board.js wlGraph and wlOffline call them; review-surface.js adds See in
  the graph.
- hubstore/offline.py: od_conflict_base (new table), field rows in offline_devices' conflicts, offline_resolve fields; drafts may carry
  base_fields.

## Checks

- hub_tests/offline_fields_cases.py, offline_cases.py; graph_focus_test.js, offline_reconcile_test.js; the full suite and the layout check
  on eg-server.

## Risks

- Conflicts made before 1.209.0 (no base_fields) show every field as a conflict, as before.
- The focus is computed in the browser from graph_view's whole answer, which is cut at its node limit on very large projects.
- Untried in a real browser, on a real desktop going offline.
