# Why a setting wins, hub 1.208.0 (2026-12-21)

Owner: Claude Duet. Item: UX-21 in docs/orchestration-roadmap.md. Doc: docs/ui-redesign.md.

## What changed

- New hubstore/setting_effective.py (portal read, unaudited; store module list, hub admin read roles, demo reads).
- New static/js/setting-why.js (pop-up, Tools entry, stale-save guard wrapping api for control_set and project_egress_set);
  settings-intents.js shows locked entries.

## Checks

- hub_tests/setting_effective_cases.py (3), setting_why_test.js, settings_intents_test.js; the full suite and the layout check on eg-server.

## Risks

- The guard adds one read before each Automation or Internet save, and one when those forms open.
- Budget's reset is a preview only: the routing caps are changed in Setup and routing.
- The version covers the sources this read knows; a change made elsewhere that alters the outcome without touching them (a new spend) is
  not a stale save.
