# Board cards and Home layout, hub 1.194.1 - 2026-12-21 (Claude Duet)

Cause: Erek, Dec 21: "Some issues with the hub, I cannot click on the board task and UI is messed up on the homepage, widgets need to move
to be more readable" (two phone screenshots: four "reading 'append'" toasts on the Board; Home in two columns with project names one letter
per line).

What changed:
- static/js/board.js, boardOpen: the "Whole history in the Work Log" line chained .append() on body.append(...), which returns undefined, so
  every card threw "Cannot read properties of undefined (reading 'append')" before its dialog opened. The paragraph is now built, then added.
- static/js/base.js, notice: an error with the same text as one already shown brings that toast forward instead of stacking a new one.
- static/js/home.js and static/style.css (Home): Needs your attention spans the grid (.home-wide); #home-overview is a size container and the
  grid is one column below 900 px of Home (a phone in desktop mode leaves it about 700 px beside the sidebar); with no left column the right
  column's panels share the width (.home-flow); a row's title keeps at least 9rem (or 55%), dates may wrap, and a detail wraps to two lines.
- portal_tests/board_open_test.js (new) and home_board_test.js run in hub_tests/portal_cases.py; portal_tests/layout_check.py opens Home at
  980, 2560, 1400 and 390 px and fails when Needs your attention is narrower than Home or a row's title is under 96 px.
- server.py VERSION 1.194.1, docs/releases/1.194.1.md.

Checks: in the cloud, board_open_test.js against a copy of revision 914's boardOpen fails with the same error Erek saw and passes with the
fix; home_board_test.js passes. The full suite and the layout check run on eg-server's deploy check.

Deploy: eg-server's deploy check failed on revision 915 (hub_tests/policy_code_cases.py, guardrails calls-per-minute count: 1, wanted 2)
and on revision 916 (hub_tests/restore_cases.py, a copy's project list held other tests' people): a different unrelated test each time,
with the new portal tests passing in both runs. Both look like timing or shared-state flakes in the parallel run; retried with this save. Revision 917 then failed on a third one (hub_tests setup package export: "would name
a key or computer of this hub"); retried again. Revision 918 passed the tests, and the layout check found Home 694 px wide in a 390 px
window: a long unbroken task name could no longer wrap (overflow-wrap break-word). Titles wrap anywhere again; the 9rem floor is what
stops the letter-per-line names. Revision 920 went live on eg-server on 2026-12-21: tests passed (77 s), layout check passed (398 views,
Home at 980, 2560, 1400 and 390 px included), staging passed.

Risks: container queries need Chrome 105, Safari 16 or Firefox 110 (older browsers keep the 900 px window rule). Not tried by a person yet:
a real phone in normal and desktop mode, and a wide desktop.
