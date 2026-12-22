# Portal: Back and Forward, one sign-in banner, panels that speak up, 2026-12-22

Tracking id QOL (N6, N7, Q-04, Q-06, Q-07, Q-15 of the portal audit, plus the Board's plain-looking buttons). Portal only: no operation,
schema, stored data, default or access rule changed. The comments say 1.231.0; the merger stamps the real version.

## What changed and where

- **N6, no pulling back.** memories(), connections(), skills(), statusPage() show the page and call memoriesLoad(), connectionsLoad(),
  skillsLoad(), statusLoad(). Every "reload after a change" calls memoriesAgain(), skillsAgain() (reads again when the list was loaded, wherever
  you are), connectionsAgain(), statusAgain() (only while on screen). Callers changed: memory-keep.js, memory-tidy.js, memory-history.js,
  signin.js, files.js (token form), hub-views.js. Back up now also says "Backup made."
- **Q-04, signed out.** static/js/reauth.js: sessionEnded(target), reauthOk(), reauthHeld(op), state `reauth`. A press in the last 6 seconds
  (a control, Enter in a field, a form, a choice, a drop) opens the window; else one banner `#signed-out`. While signed out api() does not send
  requests nobody pressed for (they fail with e.signedOut and e.held), except portal_whoami once a minute. offline-banner.js brings the view up
  to date after signing in, or offers to when reauthTyped() finds typed text. alerts, clashes, setup-guide and login-setup load reauth.js.
  me.js and prefs-sync.js follow. In the desktop app window.open('about:blank') would have sent its only window to a blank page: it signs in there.
- **N7, timed reads.** base.js API_TIMED: a list of reads, by name, that give up after 20 s with a TimeoutError. A test checks that each is a read.
- **Q-07, shared note.** helpers.js panelNote(box, err, name, retry), panelQuiet, panelAway. Used by agents-now, task-inbox, routines,
  prompt-handoffs, offsite, approvals-widget, lessons and board.js (roster, settings, results, Completed row).
- **Q-06, Back and Forward.** static/js/route.js (its header explains the entry state). openProject takes its history entry when pressed.
  A slow openProject that fails no longer changes the page when you went elsewhere (detail.js).
- **Q-15.** base.js run(fn, again): a second press of the same button in the same view is ignored while the first runs (at most a minute). again=true
  for lists where the last press wins (board cards, files, revisions, skills). No spinner is added by run() itself; busyHandler is unchanged.
- **Buttons.** Look now, Work Log, Refresh, Show more, Check readiness on the Board and Look now on Lessons: `sm` in place of `ghost sm`.

## Checks

- New: portal_tests/portal_nav_test.js, signed_out_test.js; route_test.js has a second part with a history that works like a browser's.
  hub_tests/portal_nav_cases.py runs them (skipped without node) and holds three plain reads. Stand-ins changed in ask, ask_confirms_nz, hub_views,
  memory_history, memory_housekeeping, frontend_fixes tests (new function names; reauth.js is loaded once per page).
- Whole suite in the cloud copy: 2,528 tests, 7 failures, all known here (EndToEnd over_mcp: no MCP library).

## Untried, and risks

- No real browser was available: Back and Forward, the scroll, swipe back on a phone, the desktop app and the installed app need a look.
- A press on something unrelated within 6 seconds before a timer meets the ended sign-in opens the window.
- A hub that always needs more than 20 seconds for a listed read (board_list on a very slow disk) shows the note instead of a late answer.
- An Allow link's token stays in the address while its panel is open, as before, and in the entry if you leave the hub from there.
- The separate pages' step-up banner (a fresh sign-in for a change) still goes to the sign-in page and back, as it did.
- People's page (/me) has no history of its own places; nothing changed there but the sign-in.
- Going back from a repeated place (the skip link pressed on a page) can take one Back that shows nothing.
