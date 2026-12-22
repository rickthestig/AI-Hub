# Try an example and starter files (first vertical slice), hub 1.197.0 - 2026-12-21 (Claude Duet)

What changed: static/js/start-example.js (new): the in-page practice project (sample files, one-line fix, a link check over the sample
only, Accept in example with Undo, Try again, Finish, Start my project) and Home's welcome card (only after list_projects and board_list
answered empty; Skip kept in localStorage aihub.example.skip). static/js/projects.js: Starter files label; a lost Create answer checks
list_projects for that name since the click; Retry starter files (reads the project, saves on revision 0 only). static/index.html: the
Settings panel heading Project configuration. Styles at the end of static/style.css.

How it was checked: portal_tests/start_example_test.js (the check fails on the broken sample and on a deliberately wrong one, passes after
the fix; the whole example with zero api calls; Undo, Try again, Start my project; the welcome card only after good empty reads, never after a
failed read, and skip kept); the full suite; the layout check on eg-server (the welcome card shows on its sample hub only if it has no
projects, which the seeded hub does have).

Open: no person has tried it; the dialog at 320 px is untested in Chromium. Risks: the lost-answer check matches by name and time, not by
a receipt.

Next action: on a phone, open the New menu (Simpler Home) or a fresh hub's Home, go through Try an example, then Start my project.
