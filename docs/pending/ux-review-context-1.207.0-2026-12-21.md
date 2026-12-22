# Review a repair in context, hub 1.207.0 (2026-12-21)

Owner: Claude Duet. Item: UX-20 in docs/orchestration-roadmap.md (and the rest of UI-05). Doc: docs/ui-redesign.md.

## What changed

- decision_inbox.py: table cr_feedback and decision_request_changes (portal, owner and security roles, actor recorded); proposals.py:
  proposals_mine adds feedback. operations.py and admins.py wire it.
- review-surface.js: Checks before and after, Changes (Unified/Split, Next changed file), Request changes composer, undo sentence.

## Checks

- hub_tests/request_changes_cases.py (3), review_surface_test.js; the full suite and the layout check on eg-server.

## Risks

- Check ages are not shown: the repair's runs do not carry their finish time in decision_page yet.
- Split view on very long lines wraps; phones use Unified by default.
- Feedback reaches an agent only when it reads proposals_mine; nothing pushes it.
