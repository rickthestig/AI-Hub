# Browser look fixes, hub 1.210.2 (2026-12-21)

Owner: Claude Duet. Tracking: QOL. Cause: the owner signed in and the portal was looked at in a real browser for the first time since
1.195.0 (docs/audits/qol-2026-12-21/browser-look.md).

## What changed

- static/style.css: below 761 px `.nav-list{align-items:center}`, `.brand+.nav-list{margin-top:8px}` and
  `.nav-list .nv-switch{flex:none;white-space:nowrap;margin-top:0}`; `.card small.latest` is a block and the two-line cut moved to
  `.card small.latest>span`.
- static/js/projects.js: the card's "Latest:" text sits in a span inside the small.
- docs/audits/qol-2026-12-21/browser-look.md (new), docs/releases/1.210.2.md (new), server.py VERSION.

## Checks

- Every portal node test and the full suite in the cloud copy; the full suite and the layout check on eg-server's deploy gate.

## Risks

- Both fixes were seen live at 500 px after the deploy (revision 946). Not seen: the shorter menu's own strip, a real phone, the dark
  theme.
- The layout check measures overlap and overflow, not shape, so it would not have caught the circle and will not confirm the fix.
