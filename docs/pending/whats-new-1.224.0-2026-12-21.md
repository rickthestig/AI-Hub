# What's new after an update, hub 1.224.0 (2026-12-21)

Source: docs/audits/qol-2026-12-21/usability.md, feature idea 13. Part of the owner's "Build all 15".

## What changed

- hubstore/release_notes.py (new): release_notes(after, limit). Lists docs/releases once, takes regular files named
  <n>.<n>.<n>.md (no links, no folders, the name written the plain way), keeps the versions after `after` and not newer than the
  running one (AI_HUB_VERSION, else server.py's VERSION line, read as hubstore/ha.py reads it), newest first, 12 at most, each cut
  at 12,000 characters and 60,000 together. highlights: up to four lines, every version's first before any version's second, from
  the top-level bullets under New, Added, Changed, Improved, then Fixed (the bold lead and first sentence, 220 characters at most),
  or the opening paragraph. No `after`: no notes. No folder: available false, no notes. No database use.
- store.py (module list), hubweb/operations.py (ADMIN, UNAUDITED), hubstore/admins.py (_EVERY: every admin role), hubstore/demo.py
  (VISITOR_READS).
- static/js/whats-new.js (new; names start with whatsNew): whatsNewCheck 1.5 s after load (waits up to 8 s for prefs-sync.js to
  have the account's choices), the card (#whats-new, before #page-header), the pop-up (#whats-new-dialog; each note through
  mdParse and mdBuild with its "# title" line dropped and its headings one level down), Dismiss, a Jump to line.
- static/js/prefs-sync.js: aihub-seen-version joins SYNCED.
- static/style.css: one block at the end. static/index.html: the script tag.

## Design choices

- The card stays until Dismiss or See all changes: showing it is not counted as seeing it.
- Notes newer than the running version are never answered, so a note saved ahead of its version stamp does not show early.
- hubstore/demo.py VISITOR_READS gains release_notes, so a demo visitor's page does not make a refused request on every load.
- docs/releases is not added to release/build_package.py: whether packages should carry the notes is the owner's call.

## Checks

- hub_tests/smalls_cases.py ReleaseNotesTests (version order, the caps, path safety, the picked lines, the hub's own notes, the
  portal's route, wiring) and portal_tests/whats_new_test.js with the real markdown.js.

## Risks, and what was not tried in a real browser

- Nothing was seen in a browser. The card arrives about two seconds after the page and moves the content under it down once.
- If the account's choices take longer than 8 seconds to arrive in a browser that has none, that browser counts as new and writes
  the running version to the account: the card is then missed for that update.
- SQL: none added. The PostgreSQL path is not touched.
