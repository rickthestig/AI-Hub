# A shorter menu and Settings by area, hub 1.210.0 (2026-12-21)

Owner: Claude Duet. Items: UI-03 and UI-04 in docs/orchestration-roadmap.md (as pilots). Doc: docs/ui-redesign.md.

## What changed

- New static/js/nav-simple.js and static/js/settings-groups.js (index.html), CSS at the end of style.css. Nothing else changed.

## Checks

- nav_settings_pilots_test.js; the full suite and the layout check on eg-server (both pilots are off by default, so the layout check sees
  the usual pages plus one small switch).

## Risks

- Review opens Approvals (the decision inbox lives there); a Review page of its own is not built.
- On phones the switch sits at the end of the scrolling menu row.
- Untried with people: the roadmap's START-08 comparison is still to run.
