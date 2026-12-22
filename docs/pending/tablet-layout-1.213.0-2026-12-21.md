# Tablet layout and the task panel, hub 1.213.0 (2026-12-21)

Cause: the layout audit (docs/audits/qol-2026-12-21/layout.md, findings 4, 5, 6 and 15) and the browser look beside it. Tracking: QOL.

## What changed

- static/js/task-panel.js (new, after board-views.js and before access-keys.js; names start with tp). board.js asks it how to open the
  task (boardShow -> tpShow): beside the board with `dialog.show()` when the window is 1280 px or wider, the Board is the page and no
  modal pop-up is open; otherwise `openDialog` as before. Docked, the dialog gets class tp-docked, role complementary, aria-label "Task
  details" and body gets tp-open; all of that is taken off again on close or when it turns into a pop-up. It wraps boardOpen (outside
  board-views.js's wrap): keeps a reply being written per task for the visit (tpDrafts, also on every input event), keeps the body's
  scroll place for the same task, arranges the footer (tpFooter), marks the open card (board-card-open, aria-current) and moves focus.
  It wraps boardRefresh only to mark the redrawn card, and view to close a docked panel when the page leaves the Board. Escape for the
  docked panel is its own keydown listener (a non-modal dialog gets none from the browser). Resizing across 1280 px closes and shows
  the same dialog the other way; that close event is stopped at the document (capture) so access-keys.js and the rest do not treat it
  as a close. This is why the script must load before access-keys.js.
- Footer: tpFooterPlan (pure) picks the main button from TP_MAIN, up to two common ones beside it (three when there is no main one) from
  TP_COMMON, and puts the rest under More (tpMore: a span.tp-more with the button and a div role=menu; the original buttons are moved
  into the menu as menu items and keep their handlers). A footer with few buttons gets no menu; a button the lists do not know is kept
  (under More, or as the main one if board.js marked it primary). The tools list's own footer (Save the list, Back) is left alone.
- static/js/rail.js (new, after nav-simple.js; names start with rail): the label beside the rail on hover and keyboard focus (a fixed
  element on body, aria-hidden, since the entry keeps its clipped words), the pin button #rail-pin at the foot of the sidebar
  (localStorage aihub-sidebar = full, html[data-sidebar=full]), and the place of the shorter menu's More list beside its button.
- static/style.css: one block at the end. The rail (761 to 1100 px unless html[data-sidebar=full]); icons for entries that have no svg
  are CSS masks from data: URIs (the Content-Security-Policy's img-src allows data:); the Settings menu and .nv-more-menu are
  position:fixed beside the rail; a short window turns the sidebar's backdrop-filter off in the rail so those two are not clipped when
  see-through panels are on. .board-cols: four columns, else two, else one. The docked panel, body.tp-open (main's right margin, the
  toasts moved left of the panel), the footer and the More menu. A project's heading stacks from 761 to 1100 px.
- Small edits elsewhere: board.js (boardShow, its two calls, and the reply box is emptied once a reply is sent), board-views.js (the
  fallback opens through boardShow), theme-boot.js (data-sidebar before the page is drawn), prefs-sync.js (aihub-sidebar is synced),
  ui/command-palette.js (Jump to no longer refuses to open while the docked panel is open), index.html (two script tags).
- portal_tests/layout_check.py: tablet_pass (900 px, dark and light: Home, the six views, Settings through the rail's menu, one
  project), advisory_lines and advise. Its notes are printed first with "advisory (tablet): " and written to tablet-advisory.txt; they
  are never added to problems, the count of views in the result line is unchanged, and the exit status is unchanged. Each scheme's pass
  is inside try/except, with a 10 second limit per step; the call in run() is guarded once more.

## Choices made

- No main button when nothing waits on the person (a queued or running task with nothing to approve): no button is green then.
- Focus goes to the task's title when the panel opens or another card is pressed; after a button in the task redraws it, focus goes to
  the same button in the new drawing (More, if it was pressed under More).
- Escape closes the docked panel from anywhere on the page unless another pop-up is open, a menu or a search box took the key, or the
  person is typing in a field outside the panel.
- The panel is min(560px, 36vw) wide (it was min(640px, 44vw) as a docked pop-up), so two columns still fit beside it at 1280 px.
- The dialog element carries role=complementary while docked. ARIA in HTML lists only alertdialog as a role for dialog, so a validator
  will remark on it; browsers follow the explicit role. The alternative was moving the task's parts into another element, which would
  break everything that asks the dialog whether it is open (board_live.js's poll, shut, the focus return).

## Checks

- node portal_tests/tablet_layout_test.js (new): the real board.js and board-views.js with task-panel.js on a stand-in page: docked or
  modal by width, page and other pop-ups; swap; a redraw of the cards leaves the panel, its scroll place and typed text; Check again
  restores them; a sent reply is not restored; Escape, the X and Close; focus to the title and back to the card the board drew last;
  leaving the Board; resizing across the width; the footer holds exactly the buttons a page without the script shows; the More menu's
  attributes and keys; the rail's rule, labels, pin and its synced key; theme-boot; the CSS keeps the words (clipped, not display:none).
- board_open_test.js and board_views_test.js pass unchanged (neither was edited).
- hub_tests/tablet_layout_cases.py: the node tests; script order and the small edits; the layout check's tablet pass against a stand-in
  browser (clean, with problems, with a step that times out, with a browser that fails), and main() with run() replaced: exit status 0
  with forty notes, 1 with a real problem and no notes, the result line last.
- python3 -m py_compile portal_tests/layout_check.py; node portal_tests/private_names_test.js.

## Risks, and what was not tried

- No browser here: none of the CSS was seen. The widths were worked out from the rules (content at 800, 900, 1024 and 1100 px is 676,
  768, 882 and 952 px with the rail). The real layout check opens Home at 980 px, which now has the rail; it looks only at main and at
  sideways scrolling there.
- mask-image with a data: URI inside a custom property is standard, but if a browser refuses it those few rail buttons are blank squares
  (their labels still show on hover and they keep their names).
- The .board-cols rule uses min(), max() and a percentage inside repeat(auto-fit, minmax()). At the widths the layout check uses (inner
  width 992 px and up, and 326 px) it gives the same columns as before by arithmetic.
- position:fixed inside the sidebar relies on the sidebar not being a containing block; with see-through panels it is one (its
  backdrop-filter), which is fine at full height (same place) and is why the short-window rule turns the filter off in the rail.
- A task opened from the Approvals pop-up or from Home in a wide window is a pop-up (docked look, modal), as before.
- Not done: the rail does not show a hint that it can be pinned beyond the button's label; touch has no hover, so on a tablet the labels
  show only with a keyboard. The pin is one press away for that reason.
