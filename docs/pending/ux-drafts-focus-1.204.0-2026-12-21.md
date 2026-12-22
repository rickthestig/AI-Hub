# Review notes and focus, hub 1.204.0 (2026-12-21)

Owner: Claude Duet. Items: UX-13 and UX-14 in docs/orchestration-roadmap.md. Doc: docs/ui-redesign.md.

## What changed

- review-surface.js: note key = hub path + account (portal_whoami) + decision; stores the revision; storage-refused fallback with a
  warning and a leave prompt; Discard note.
- access-keys.js: opener remembered by row identity and position; reorder, removal and hidden ancestors handled; quick double Escape.

## Checks

- review_surface_test.js and access_keys_test.js; the full suite and the layout check on eg-server.

## Risks

- Rows are found by data-id, data-pid, data-key or data-task: lists without one fall back to id and label as before.
- The leave prompt appears only while a note lives in memory because storage was refused.
- Untried in a real browser and with a screen reader.
