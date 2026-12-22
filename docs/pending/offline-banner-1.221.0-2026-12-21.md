# Offline banner, hub 1.221.0 (2026-12-21)

Source: docs/audits/qol-2026-12-21/usability.md, Q-11 and feature idea 19. Part of the owner's "Build all 15".

## What changed

- static/js/offline-banner.js (new, after shortcuts.js; names start with ofb): wraps window.api once more (above
  pending-outcomes.js, below the Animated layer's onApi) to hear how every request ends. ofbLost reads an error as offline,
  unreachable or neither: e.unreachable (base.js apiUnreachable), "Request failed (502|503|504)", and pending-outcomes.js's own
  "The connection dropped before the Hub answered" count; AbortError and TimeoutError say nothing either way; any other answer,
  a refusal or a 401 included, means the hub was reached. ofbDown, ofbUp, ofbTry (portal_whoami with portalDeadline; waits
  OFB_STEPS 3, 6, 12, 24, 45, 60 s; skipped while document.hidden), ofbRefreshView (each view's own loader), ofbCheckLost
  (poCheck for records still "waiting"), ofbHeard (a base.js noticeListeners entry that removes a repeat of the three
  unreachable texts in the same task it was drawn, unless something was pressed in the last 6 seconds).
- static/style.css: one block at the end (sticky under the phone's top bar through --topbar).
- static/index.html: the script tag.
- base.js, reauth.js, pending-outcomes.js and offline-reconcile.js are unchanged.

## Design choices

- "Pressed something" is a pointerdown, Enter or Space, or a form submit, outside the banner. Typing letters does not count, or a
  long note typed while offline would let every timer's message through.
- The view is not refreshed under someone typing (an input event while it was down, text in the focused box, or an open pop-up):
  the banner turns into "Back online…" with Refresh this page.
- 502, 503 and 504 without a hub error body count as unreachable. A 500 does not.
- The words follow the neighbours: "Last reached the hub" as in offline-reconcile.js odStatusLine.

## Checks

- node portal_tests/offline_banner_test.js (new): the real base.js and pending-outcomes.js loaded under it, a scripted network and
  clock. Also pending_outcomes_test.js and offline_reconcile_test.js, all through hub_tests/smalls_cases.py.

## Risks, and what was not tried in a real browser

- Nothing was seen in a browser. The repeat is removed in a microtask after base.js draws it; a screen reader might still catch an
  alert that lived for less than a frame.
- A request that fails late, after another succeeded, shows the banner again for one 3-second round and refreshes the view twice.
- Views whose loaders are not in ofbRefreshView's list (a separate page such as Alerts) are not refreshed; they are other pages.
