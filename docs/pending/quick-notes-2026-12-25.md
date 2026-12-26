# Quick notes, 2026-12-25

Hub 1.292.0, no client change. Guide: docs/quick-notes.md. Somebody who never uses it sees one more line in Home's New menu, one key in the "?" sheet and one line in Jump to.

## What changed

- New: hubstore/quick_notes.py (table `quick_notes`; files are rows of `ask_files` with place `n:<note>`, or `nu:<undo token>` for the hour of Undo), hubweb/note_ops.py,
  static/js/quick-notes.js, hub_tests/quick_notes_cases.py, portal_tests/quick_notes_test.js and quick_notes_live.js, `notes_pass` in portal_tests/layout_check.py.
- static/sw.js now has a fetch listener. It answers one address, POST share-note, and nothing else. server.py: `share_target` in the manifest, and a 303 to #notes/missed for a share that
  reached the hub because the worker was not there yet (no sign-in needed, the body is not read).
- quick-notes.js registers sw.js when the page runs as an installed app. Until now only alerts did.
- Small hooks: board.js (`given.files`), people-tasks.js (`given.more`, `given.made`), memories.js (says when the memory is saved), request-files.js (`have`, `kept`), home.js, home-calm.js,
  shortcuts.js (q), search-all.js, route.js (#notes is a pop-up over a page), command-palette.js (`window.jumpToLast`, lines that come last), widgets.py (`home-notes`, not on Home by itself).
- The neighbours' lists: data_rules.py, revisions.py, key_moves.py, project_copy.py, admins.py, access.py, operations.py, sso_ops.py, store.py.

## Choices

- Every admin role has its own notes. The project of a note is only named while its person may read that project.
- A legal hold on a person keeps copies of their deleted notes. A hold on a project does not reach into people's notes, and a project's export leaves them out.
- Search across everything does not know of notes. The portal asks for them on their own and shows them in a list of their own.
- Memory, person and project file take no files, so such a note stays open and says why.
- `once`: a second press after a lost answer keeps one note. When the words are different by then, they become a note of their own and nothing is written over.

## Checks

- hub_tests/quick_notes_cases.py: 13 tests, the store and HTTP ones also on a private PostgreSQL 16. The page test plays lost, late and refused answers, a second press, shares and Undo; the
  live test runs the real page scripts against a real local server (board item with its picture, task for a person, two lines in one file, a person's own page).
- portal_tests/route_test.js: #notes with Back, Forward and a link out of it, in the real route.js.
- Whole suite in one process, 4306 tests. That process ran into the 500 people and 5 sign-in providers one hub takes, so the 50 classes with a failure ran again in fresh processes: four
  real ones, fixed (order of a script tag, two lists in tests, where the widget is drawn). Left: the known EndToEnd over_mcp cases.

## Untried

- No real browser: the pop-up's looks, the menus at the end of the list, and the share sheet on a phone. The layout check looks at the first two and plays a share by hand.
- An installed app that learned its manifest before this version.
