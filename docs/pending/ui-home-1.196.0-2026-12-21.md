# A calmer Home (UI-01, UI-07, UX-HOME), hub 1.196.0 - 2026-12-21 (Claude Duet)

What changed: static/js/home-calm.js (new, after home.js): Simpler Home behind a chip on Home (localStorage aihub.home.layout, Classic by
default); static/js/home.js hands homeRefresh to hcRefresh while it is on (one line). Five parts: Continue, Needs attention, In progress,
Recent changes, a folded system line; each source (board_list, decision_inbox or approvals_inbox, board_insights, list_projects,
deploy_pipelines) read on its own with its own Retry; "caught up" only after good reads; held updates while scrolled; one New menu on Home
(CSS hides the two header buttons there). Styles at the end of static/style.css.

How it was checked: portal_tests/home_calm_test.js (hcPlan's attention, continue and recent; first use; caught up only after reads; the
drawn parts; a failed deployments read with a Retry that reads only deploy_pipelines; the switch and New menu; home.js handing over);
home_board_test.js still passes for Classic Home; the full suite; the layout check on eg-server draws Classic Home (the default).

Open: the layout check does not turn Simpler Home on, so it is not measured at 390/980/1400 px in Chromium yet. Risks: none to data; reads
only.

Next action: on a phone and a desktop, tap Try the simpler Home, read it, use Resume and a Retry, then switch back.
