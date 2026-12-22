# Project tools and pins (UX-PROJECT, UX-PERSONAL), hub 1.198.0 - 2026-12-21 (Claude Duet)

What changed: static/js/project-tools.js (new, wraps detail.js projectShortcuts): a Tools menu on the project page opening the Work Log tools
(wlTests, wlMergeQueue, wlGraph, wlControl, wlBisect, wlRelease, wlDecisions, wlFixtures) for this project in a pop-up with the project and
revision; an older revision is named first; per-opening output with a generation check; pins per device (localStorage aihub.project.pins)
shown only for tools the key may read. Styles at the end of static/style.css (menus as a bottom sheet below 600 px).

How it was checked: portal_tests/project_tools_test.js (two actions to Tests; the heading; the older-revision note; a late Graph answer
dropped; pins kept, shown and cleared; a denied tool leaves menu and pins); the full suite; the layout check on eg-server opens every project
tab (the Tools button sits in the shortcuts bar).

Open: the pop-ups have not been opened in a real browser by a person. Risks: none to data; the tools are the existing ones.

Next action: open a project on a phone, Tools, Tests, Back to project; pin Graph.
