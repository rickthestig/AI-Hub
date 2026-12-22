# Keyboard and focus, hub 1.202.0 (2026-12-21)

Owner: Claude Duet. Item: UX-ACCESS in docs/orchestration-roadmap.md. Doc: docs/ui-redesign.md.

## What changed

- New static/js/access-keys.js (after review-surface.js in index.html): Escape in a search box with text clears it and keeps the pop-up
  open; closing a pop-up returns focus to its opener or that opener's stand-in after a redraw.

## Checks

- portal_tests/access_keys_test.js (run by hub_tests/portal_cases.py).
- The full suite and the layout check on eg-server's deploy gate.

## Risks

- It wraps HTMLDialogElement.prototype.show and showModal (to remember the opener); every pop-up in the portal goes through them.
- Holding back a pop-up's cancel for 300 ms after a cleared query relies on the browser firing cancel right after the keydown; if a browser
  fires it later, the pop-up may close on that first Escape (as before 1.202.0).
- Untried in a real browser, with a screen reader and on a phone.

## Deploy note

- Revision 929's deploy check on eg-server stopped on one test outside this change:
  hub_tests/setup_package_cases.py test_profile_goes_in_only_when_asked_and_is_previewed, where the package guard found a key id in the
  exported profile. It passed on revision 927 and in the cloud copy with 1.202.0; the tests share one database and run in parallel, so
  another test's board or routing settings likely held a key id at that moment. Revision 930 (this note) runs the check again. If it fails
  again, profiles._board_now should map device and key ids the way _rules_to_file does.
