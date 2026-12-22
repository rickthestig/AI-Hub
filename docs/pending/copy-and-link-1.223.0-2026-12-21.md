# Copy buttons and a link to this page, hub 1.223.0 (2026-12-21)

Source: docs/audits/qol-2026-12-21/usability.md, Q-13, Q-21 and feature idea 12. Part of the owner's "Build all 15".

## What changed

- static/js/copy.js (new; names start with copy; uses nothing from the other portal scripts): copyText (navigator.clipboard, then a
  hidden textarea and execCommand), copyButton, copyAllowed, copyDecorate (elements marked data-copy: a word gets the button after
  it, a <pre> or a <code> alone in a <pre> is wrapped in div.copy-block with the button in its corner), copyKnown (COPY_KNOWN: the
  selectors of the places the portal already has, so no other script changed), a debounced observer on <body>.
- static/js/view-link.js (new; names start with viewLink): the pop-up (address, Copy link, QR through window.aihubQRSvg, which
  static/qr-code.js already exports: that wrapped file is unchanged), the quick tools' link button, a Jump to line, and a Copy link
  button put under the title of the board task pop-up.
- static/js/route.js: routeTask. boardOpen is wrapped: once the pop-up is open the address is #board/task/<id> (only while the Board
  is the page), its close event takes it out; routeGo opens #board/task/<id>. Nothing else in the address changed.
- static/style.css: one block at the end. static/index.html: the two script tags.

## Design choices

- Marking by selector in one list instead of editing fourteen scripts other people are working in. A place whose markup changes
  simply loses its button until the list is updated; portal_tests/copy_link_test.js checks every id in the list still exists.
- No Copy on the revision badge: it sits in the project header's tight side column. No Copy on shortened hashes (16 characters of a
  longer one): the full one is not on the page.
- Q-13's other parts (search text, Show archived, filters) are left: they are plain variables inside projects.js, skills.js and
  memories.js, and putting them in the address means changing how those pages start.
- The setup guide page (static/setup-guide.html) shows no command blocks today, so nothing there is marked; copy.js would work
  there if loaded.

## Checks

- node portal_tests/copy_link_test.js (new) and route_test.js, through hub_tests/smalls_cases.py; SettingsPageTests (runs
  route_test.js too).

## Risks, and what was not tried in a real browser

- Nothing was seen in a browser. Wrapping a <pre> in div.copy-block changes its parent; rules written as "parent > pre" would stop
  matching (none found for the five blocks marked today).
- A board task opened from Home goes to the Board first (home.js), so its address is written; one opened while another page stays
  on screen is not written.
- copyAllowed judges by what is shown; a full secret marked data-copy by a later page would get a button. The rule for authors is
  in the file's header.
