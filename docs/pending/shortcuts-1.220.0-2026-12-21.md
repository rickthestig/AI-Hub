# Shortcut sheet, go-to keys and Jump to everywhere, hub 1.220.0 (2026-12-21)

Source: docs/audits/qol-2026-12-21/usability.md, Q-25 and feature idea 1. Part of the owner's "Build all 15".

## What changed

- static/js/shortcuts.js (new, after polish.js): the sheet (shortcutsOpen, shortcutsGroups: one list, with the file that handles each
  line named beside it), the page's key handler (shortcutsKey: Ctrl or ⌘ and Enter, ?, g then a key), single keys on or off
  (localStorage aihub-single-keys; shortcutsQuiet keeps "/" from projects.js while they are off), Jump to for the Classic look
  (shortcutsJumpClassic adds static/ui/command-palette.js by script and the class jump-classic on <html>), and the quick tools
  (hubTools, hubToolButton, hubToolIcon): a row of icon buttons kept first in <main>. 1.220.0 puts two phone-only buttons in it;
  1.222.0 and 1.223.0 add theirs.
- static/ui/command-palette.js: runs without core.js (its own $, el, a plain read in place of the shared cache, projects from the
  page), starts once however often it is asked, lists Home first, and takes extra lines from window.jumpToExtras (functions returning
  [{label, hint, run, group}]).
- static/js/look.js: calls shortcutsJumpClassic in the three places where it does not add the layers. The /classic page has no look.js,
  so shortcuts.js calls it there itself (no #look-toggle on that page).
- static/style.css: one block at the end. The Jump to rules are a copy of the ones in static/ui/extras.css, under html.jump-classic,
  because the Classic look does not load that file and loading all of it would restyle the Skills tags there.
- static/index.html: the script tag. The page still names no file under static/ui (hub_tests/look_cases.py checks that).

## Design choices

- The quick tools sit in the empty top padding of <main> (a row pulled up by a negative margin, kept first by an observer) because the
  page heading is hidden on a project page; on a phone the row is fixed in the top bar beside the hub's name, so the one-line menu
  strip of 1.210.2 is untouched. The hub's name gets max-width: calc(100% - 172px) there, room for four buttons.
- Jump to is still loaded with the layer in the Animated look (same list in look.js and server.py UI_JS_BUNDLE_FILES).
- "New task" in Jump to uses Home's own flow (homeContinueProject), so it asks for a project the same way.

## Checks

- node portal_tests/shortcuts_test.js (new; hub_tests/smalls_cases.py runs it with private_names_test.js and frontend_fixes_test.js).
- test_hub.SmallsPortalTests, PortalSyntaxTests, PortalLook, SettingsPageTests, SeeThroughPanels, SearchEverythingServerTests: pass.

## Risks, and what was not tried in a real browser

- Nothing was seen in a browser. The phone's fixed buttons over the sticky top bar (z-index 25) and the brand's max-width with a long
  name or an own logo; the negative-margin row at desktop widths when the "who is signed in" bar or "Waiting to confirm" is shown.
- form.requestSubmit(button) runs the browser's own validation first, so an empty required field shows its message instead of sending.
- A person who relies on "/" and turns single keys off loses "/" too; that is the point of the switch, and the sheet says so.
