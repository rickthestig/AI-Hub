# Work in progress

## PLUGINS - Claude Duet, 2026-12-26, base 1530

- Cause: Erek, Dec 26: "add 4 as a plugin, extending plugin functionality to be able to create that, also adding a plugin API or reference so that others can more easily add to it, also make 3 a plugin".
- Hub 1.310.0 ([note](pending/plugins-with-screens-2026-12-26.md), [release page](releases/1.310.0.md), [guide](plugin-api.md)): Plugins with screens of their own, a reference for people who write them, and a starter. Paths: hubstore/plugin_app.py, plugin_store.py, plugin_calls.py, hubweb/plugin_web.py, plugin_ops.py, mcp_plugins.py, static/js/plugin-host.js, plugin-tabs.js, plugin-app.js, static/plugin-sdk.js (new), hubstore/plugins.py, server.py.
- Hub 1.311.0 ([note](pending/research-library-2026-12-26.md), [release page](releases/1.311.0.md), [guide](research-library.md)): The Research library, a plugin that comes with the hub. Paths: builtin/plugins/research-library/ (new).
- Hub 1.312.0 ([note](pending/point-and-fix-2026-12-26.md), [release page](releases/1.312.0.md), [guide](point-and-fix.md)): Point and fix, a plugin that comes with the hub; a preview of a project as it is now. Paths: builtin/plugins/point-and-fix/, hubstore/plugin_previews.py, static/js/plugin-previews.js (new), hubstore/previews.py, preview_open.py, static/preview-shim.js.
- Checks: cases of their own in hub_tests/ and portal_tests/, a pass in portal_tests/layout_check.py, an independent security review, the whole suite in the cloud copy and on the deploy gate.
- Blockers: none.

## CONDENSE - Claude Duet, 2026-12-26, base 1525

- Cause: Erek, Dec 26: "we should add a condense action to the readme updater".
- Hub 1.306.4 ([note](pending/readme-condense-2026-12-26.md), [release page](releases/1.306.4.md), [guide](readme-refresh.md)): After a set number of versions a README refresh also trims the README and keeps its skeleton. Paths: hubstore/readme_condense.py (new), readme_refresh.py, board_verify.py, static/js/readme-refresh.js.
- Hub 1.306.5 ([release page](releases/1.306.5.md)): Guides that only an old version linked stay linked. Paths: hubstore/readme_condense.py, static/js/readme-refresh.js.
- Hub 1.312.4 ([release page](releases/1.312.4.md)): Long paragraphs are trimmed too, and an ordinary refresh no longer adds to them. Paths: hubstore/readme_condense.py, readme_refresh.py, README.md, release/template/README.md, docs/readme-archive.md.
- Checks: hub_tests/readme_condense_cases.py, portal_tests/readme_condense_test.js, the whole suite in the cloud copy and on the deploy gate.
- Blockers: none. First real condense in revision 1529.

## DRIVE - Claude Duet, 2026-12-26, base 1533

- Cause: Erek, Dec 26: "lets start with 2" (use the hub like a person would in Edge and fix what breaks).
- Hub 1.307.0 ([release page](releases/1.307.0.md), notes: [files](pending/test-drive-files-2026-12-26.md), [board](pending/test-drive-board-2026-12-26.md), [around](pending/test-drive-around-2026-12-26.md)): about fifty faults found by hand. Paths: static/js/, static/ui/command-palette.js, static/style.css, static/js/word-match.js and hubstore/real_work.py (new), hubstore/route_rules.py, start_page.py, tasks.py, hub_health.py.
- Hub 1.312.6 ([release page](releases/1.312.6.md), notes: [files and board](pending/test-drive-two-r2board-2026-12-26.md), [settings and search](pending/test-drive-two-r2settings-2026-12-26.md)): what the second look found, about twenty faults. Paths: static/js/newer-revision.js (new), word-match.js, settings-page.js, server.py, hubstore/real_work.py, search_all.py, approvals.py.
- Checks: each fault's own test, the whole suite in the cloud copy and on the deploy gate, then a look at each fix in the live hub.
- Blockers: none.

## DAILY - Claude Duet, 2026-12-25, base 1435

- Cause: Erek, Dec 25: "look for and start adding new features, making sure to keep the hub layout clean still ... and some really big features as well".
- Hub 1.292.0 ([note](pending/quick-notes-2026-12-25.md), [release page](releases/1.292.0.md), [guide](quick-notes.md)): Quick notes. Paths: hubstore/quick_notes.py, hubweb/note_ops.py, static/js/quick-notes.js (new), static/sw.js, server.py.
- Hub 1.293.0 ([note](pending/who-wrote-this-2026-12-25.md), [release page](releases/1.293.0.md), [guide](who-wrote-this.md)): Who wrote each line of a file and why, a change asked for at the lines, boxes ticked in a Markdown preview. Paths: hubstore/file_lines.py, static/js/who-wrote.js, file-notes.js, md-ticks.js (new), hubweb/mcp_versions.py.
- Hub 1.294.0 ([note](pending/canvas-2026-12-25.md), [release page](releases/1.294.0.md), [guide](canvas.md)): Canvas: a board of cards, files and tasks in a project, as an ordinary .canvas file. Paths: static/js/canvas-core.js, canvas-view.js, canvas-edit.js (new).
- Hub 1.295.0 ([note](pending/projects-in-groups-2026-12-25.md), [release page](releases/1.295.0.md), [guide](projects-in-groups.md)): Projects in groups, with a colour and a mark. Paths: hubstore/project_groups.py, hubweb/project_group_ops.py, static/js/project-groups.js (new), static/js/projects.js, file-explorer.js.
- Hub 1.296.0 ([note](pending/day-by-day-2026-12-25.md), [release page](releases/1.296.0.md), [guide](day-by-day.md)): Day by day: what happened across the projects on a day or in a week. Paths: hubstore/day_by_day.py, hubweb/day_ops.py, static/js/day-by-day.js (new).
- Hub 1.297.0 ([note](pending/write-it-up-2026-12-25.md), [release page](releases/1.297.0.md), [guide](write-it-up.md)): Write it up: a project's history as a CV line, a portfolio page, a status update, a handover or answers. Paths: hubstore/write_ups.py, write_ups_store.py, hubweb/write_ops.py, static/js/write-up.js (new).
- Hub 1.298.0 ([note](pending/file-links-2026-12-25.md), [release page](releases/1.298.0.md), [guide](file-editor.md)): A link to one file or canvas; a pin shows in the groups at once. Paths: static/js/file-link.js (new), route.js, files.js, canvas-edit.js, view-link.js, static/ui/project-order.js.
- Second round, base 1473. Cause: Erek, Dec 25: "let's keep on adding useful features and functionality for improving the UX".
- Hub 1.299.0 ([note](pending/file-manage-2026-12-25.md), [release page](releases/1.299.0.md), [guide](file-editor.md)): Files like on your own computer: rename, move, copy, remove, select several. Paths: hubstore/file_moves.py, hubweb/manage_ops.py, static/js/file-manage.js (new), file-explorer.js, files.js, drop-upload.js.
- Hub 1.300.0 ([note](pending/find-and-replace-2026-12-25.md), [release page](releases/1.300.0.md), [guide](find-and-replace.md)): Any file by its name, a search that narrows and is kept, replace in a whole project. Paths: hubstore/find_files.py, hubweb/find_file_ops.py, static/js/find-names.js, search-narrow.js, find-replace.js (new).
- Hub 1.301.0 ([note](pending/one-after-another-2026-12-25.md), [release page](releases/1.301.0.md), [guide](one-after-another.md)): Going through what waits, one after another; a task opens over the page you are on. Paths: static/js/go-through.js (new), route.js, approvals.js, hubstore/review_guide.py.
- Hub 1.302.0 ([note](pending/easier-to-read-2026-12-25.md), [release page](releases/1.302.0.md), [guide](easier-to-read.md)): Easier to read: contents, notes and formulas in Markdown, JSON and logs in parts, print, pictures before and after. Paths: static/js/read-view.js, math-lite.js, file-tree-view.js, long-text.js, print-one.js, picture-pair.js (new), markdown.js.
- Hub 1.303.0 ([note](pending/diagrams-2026-12-25.md), [release page](releases/1.303.0.md), [guide](diagrams.md)): Diagrams in Markdown, drawn by the hub itself. Paths: static/js/diagram-read.js, diagram-lay.js, diagram-draw.js (new).
- Hub 1.304.0 ([note](pending/better-editor-2026-12-25.md), [release page](releases/1.304.0.md), [guide](file-editor.md)): A better editor: find and replace, wrap, preview, pictures, drafts, two people on one line. Paths: static/js/editor-tools.js (new), file-editor.js, hubweb/operations.py.
- Hub 1.305.0 ([note](pending/type-it-once-2026-12-25.md), [release page](releases/1.305.0.md), [guide](my-words.md)): Type it once: My words, drafts that come back, Use again. Paths: hubstore/my_words.py, hubweb/, static/js/my-words.js, use-again.js (new), board.js.
- Hub 1.306.0 ([note](pending/seen-in-a-browser-2026-12-25.md), [release page](releases/1.306.0.md), [guide](easier-to-read.md)): What a look in a real browser showed: HTML in a README, table columns, saves in parts as one line, one next deploy instead of a queue. Paths: static/js/md-html.js (new), markdown.js, history.js, day-by-day.js, state.js, hubstore/tasks.py, hubstore/day_by_day.py.
- Hub 1.306.1 ([note](pending/seen-in-a-browser-2026-12-25.md), [release page](releases/1.306.1.md)): The editor on a tablet, and your own lock after a reload. Paths: static/style.css, static/js/file-editor.js, editor-tools.js, portal_tests/layout_check.py.
- Hub 1.306.2 ([note](pending/seen-in-a-browser-2026-12-25.md), [release page](releases/1.306.2.md)): Messages after a pop-up closes. Paths: static/js/base.js, widgets.js, portal_tests/polish_test.js, widgets_open_test.js, layout_check.py.
- Hub 1.306.3 ([note](pending/seen-in-a-browser-2026-12-25.md), [release page](releases/1.306.3.md)): The first tap after typing on a phone. Paths: static/js/nav-simple.js, portal_tests/look_three_test.js.
- Checks: each feature's own cases in hub_tests/ and portal_tests/, a pass of its own in portal_tests/layout_check.py, an independent review, the whole suite in the cloud copy and on the deploy gate.
- Blockers: none. Not seen by a person in a real browser.

## AGAIN - Claude Duet, 2026-12-25, base 1426

- Cause: Erek, Dec 25, about Keeps coming back on Status: "Also a lot of issues in the keeps coming back area".
- Hub 1.290.0 ([note](pending/deploy-failures-2026-12-25.md), [release page](releases/1.290.0.md), [the list](problems-that-come-back.md), [the gate](test-gate.md)): failed deploys listed by the test that failed, a failure that is over leaves the list sooner, a clean database for each test class. Paths: hubstore/again.py, again_key.py, static/js/again.js, hub_tests/parallel.py, fixtures.py, again_cases.py, gate_cases.py, perf_cases.py, marketplace_cases.py, preview_open_cases.py.
- Checks: hub_tests/again_cases.py and gate_cases.py, the whole suite in the cloud copy and on the deploy gate.
- Blockers: none.

## ONEHOME - Claude Duet, 2026-12-25, base 1403

- Cause: Erek, Dec 25: "a thorough UI and UX review of the new hub as the home page is a mess".
- Hub 1.285.0 ([note](pending/one-home-2026-12-25.md), [release page](releases/1.285.0.md), [guide](widgets.md)): One Home made of widgets with a picker, one notification pane, a new look for the file explorer. Paths: hubstore/widgets.py, static/js/home.js, home-calm.js, widgets.js, widgets-arrange.js, widget-pages.js, catch-up.js, recent-messages.js, whats-new.js, file-explorer.js, static/style.css, static/index.html, portal_tests/, hub_tests/widget_cases.py.
- Checks: the whole suite in the cloud copy and on the deploy gate, with the layout check over Home, the pane, the picker and the explorer.
- Hub 1.285.1 ([release page](releases/1.285.1.md)): small fixes from a look at the live hub, wide and at a phone's width.
- Hub 1.285.2 ([release page](releases/1.285.2.md)): the file explorer goes by its own width, so names are not squeezed on a phone in desktop mode or a small window.
- Hub 1.286.0 ([release page](releases/1.286.0.md), [doc](ui-redesign.md)), on the owner's word (Dec 25, "let's fix that and all three options"): project headers into one menu, one main menu, a calmer Board toolbar and one Settings menu. Paths: static/js/views.js, actions.js, board.js, nav-simple.js, settings-groups.js, settings-page.js, rail.js, project-rename.js, project-copy.js, static/ui/project-order.js, static/style.css, settings-menu.css, portal_tests/layout_check.py.
- Hub 1.287.0 ([release page](releases/1.287.0.md), [doc](ui-redesign.md)), on the owner's word (Dec 25, "Work on the whole status page, it's fairly crowded"): Status decluttered, Keeps coming back in plain words. Paths: static/js/status.js, hub-health.js, again.js, weekly-digest.js, alert-place.js, static/ui/checks.js, static/style.css, portal_tests/.
- Hub 1.289.0 ([release page](releases/1.289.0.md), [doc](ui-redesign.md)): Settings, a project's Settings tab and its Overview as short lists of panels that open. Paths: static/js/part-folds.js (new), settings-page.js, detail.js, project-ready.js, static/settings-menu.css, static/index.html, portal_tests/.
- Hub 1.291.0 ([release page](releases/1.291.0.md), [doc](ui-redesign.md)): Skills, Memories, Board Sub agents and Connect devices. Paths: static/js/skills.js, memories.js, memory-keep.js, connections.js, board.js, task-inbox.js, routines.js, views.js (rowMore), static/ui/newest-skills.js, skill-groups.js, extras.css, static/style.css, static/index.html, portal_tests/.
- Next (Dec 25, "just do a declutter on the whole hub"): every other page by the rules in ui-redesign.md, How a page is laid out, in small releases.
- Blockers: none.

## SECURE - Claude Duet, 2026-12-24, base 1371

- Cause: Erek, Dec 24: "Ok let's start working thru some of the reqs for fedramp compliance".
- Hub 1.282.0 ([note](pending/signin-rules-2026-12-24.md), [release page](releases/1.282.0.md), [guide](signin-rules.md)): Sign-in rules, acr and amr for team sign-in, pinned Actions and a security scan, the page check in a container, the compliance report brought up to date. Paths: hubstore/signin_rules.py (new), sso.py, compliance.py, hubweb/portal_login.py, login_creds.py, oauth_page.py, oidc.py, static/js/signin-rules.js, idle-use.js (new), .github/workflows/, deploy/home-deploy.py, deploy/portal-check/ (new).
- Hub 1.283.0 and client aihub-1.100.0, base 1380 ([note](pending/signed-updates-2026-12-24.md), [release page](releases/1.283.0.md), guides [signed updates](signed-updates.md) and [project settings](project-agent-settings.md)): Client updates that the owner signs; project settings stay out of runs with nobody there. Paths: client/aihub.py, client/aihubclient/update_signing.py and contained.py (new), kit.py, worker_stack.py, receiver.py, switch_handoffs.py, answers_go_on.py, project_worker.py, worker_plans.py, cli.py, cli_parser.py, hubstore/client_signatures.py (new), client_rounds.py, compliance.py, deploy/opencode/.
- Hub 1.284.0, base 1394 ([note](pending/signed-audit-2026-12-24.md), [release page](releases/1.284.0.md), [guide](signed-audit-trail.md)): Signed audit entries, a daily check, alerts when the trail was changed. Paths: hubstore/audit_sign.py (new), audit_trail.py, alerts.py, hub_health.py, compliance.py, start_from.py, hubweb/maintenance.py, server.py, static/js/audit.js, deploy/check_audit_export.py (new), release/build_package.py.
- Checks: hub_tests/audit_sign_cases.py, client/tests/test_update_signing.py, test_contained.py, hub_tests/client_signatures_cases.py, signin_rules_cases.py, supply_chain_cases.py, deploy/test_home_deploy.py, the whole suite in the cloud copy and on the deploy gate.
- Blockers: none. Not tried in a real browser, with a real provider, or on several real computers.

## DASH - Claude Duet, 2026-12-22, base 1034

- Cause: Erek, Dec 22: "start with the Git ignore change then keep working on improvements, like draggable and resizable widgets like in service now".
- Hub 1.235.0 and client aihub-1.91.0 ([note](pending/gitignore-without-git-2026-12-22.md), [release page](releases/1.235.0.md)): Folders without git follow their .gitignore. Paths: client/aihubclient/gitignore.py (new), sync_rules.py, projects.py, cli.py, client/SETUP.md, client/tests/, hub_tests/folder_sync_cases.py.
- Hub 1.236.0 ([note](pending/arrange-widgets-2026-12-22.md), [release page](releases/1.236.0.md), [guide](widgets.md)): Arrange: drag and resize widgets with a mouse, a finger or the keys. Paths: hubstore/widgets.py, static/js/widget-grid.js and widgets-arrange.js (new), widgets.js, home.js, home-calm.js, static/style.css, static/index.html, static/me.html, portal_tests/, hub_tests/widget_cases.py.
- Hub 1.237.0 ([note](pending/links-1.237.0-2026-12-22.md), [release page](releases/1.237.0.md)): A restored linked hub pauses the link and asks; replaced keys take their settings along; Git gets the approved revision only. Paths: hubstore/key_moves.py (new), key_hygiene.py, peer_hubs.py, git_link.py, skills.py, pgdb.py, static/js/peer-hubs.js, git-link.js, hub_tests/links_cases.py, portal_tests/peer_rewound_test.js.
- Hub 1.238.0 and client aihub-1.92.0 ([note](pending/alerts-keep-going-2026-12-22.md), [release page](releases/1.238.0.md)): Alerts wait out an outage, routines recover from a power cut, one bad event no longer blocks a webhook. Paths: hubstore/notify_retry.py (new), notify.py, notify_send.py, routines.py, webhooks.py, cost_ledger.py, client/aihubclient/task_claims.py, tasks.py, static/alerts.js, static/js/status.js, me-alerts.js, hub_tests/notify_retry_cases.py, keeps_going_cases.py.
- Hub 1.239.0 ([note](pending/board-by-hand-2026-12-22.md), [release page](releases/1.239.0.md)): The board by hand: edit, order, bulk actions, filter and views, search. Paths: hubstore/board_places.py (new), board.py, board_verify.py, search_all.py, static/js/board-arrange.js, board-edit.js, board-filter.js (new), board.js, board-views.js, hub_tests/board_arrange_cases.py, portal_tests/.
- Hub 1.240.0 ([note](pending/widgets-open-ready-2026-12-22.md), [release page](releases/1.240.0.md)): Widgets that open what is behind them, ready-made widgets, limits, Duplicate, cost and tokens. Paths: static/js/widgets-open.js (new), widgets.js, hubstore/widgets.py, usage_cost.py, hubweb/sso_ops.py, hub_tests/widget_ready_cases.py, portal_tests/.
- Hub 1.241.0 and client aihub-1.93.0 ([note](pending/talk-with-an-agent-2026-12-22.md), [release page](releases/1.241.0.md), [guide](talk-with-an-agent.md)): Talk with an agent from the portal or a phone, and pictures and files with a request. Paths: hubstore/talks.py, ask_files.py (new), prompt_handoffs.py, redact.py, hubweb/talk_ops.py (new), static/js/talk.js, request-files.js (new), client/aihubclient/tasks.py, hub_tests/talk_cases.py, redact_speed_cases.py.
- Hub 1.241.1 ([note](pending/save-still-coming-in-2026-12-22.md), [release page](releases/1.241.1.md)): a save still coming in parts asks nobody for a yes; a held device task says why. Paths: hubstore/release_parts.py, approvals.py, tasks.py, deploy_steps.py, static/js/approvals.js, home.js, status.js.
- Hub 1.242.0 ([note](pending/flows-week-later-2026-12-22.md), [release page](releases/1.242.0.md), [guide](recipes.md)): Flows that start by themselves, a rule tried over the past, send later and "not before", the next seven days. Paths: hubstore/flow_starts.py, rule_tries.py, send_later.py, week.py (new), recipe_flows.py, event_rules.py, static/js/flow-starts.js, rule-tries.js, send-later.js, week.js (new), hub_tests/flows_cases.py.
- Hub 1.243.0 ([note](pending/reviewing-changes-2026-12-22.md), [release page](releases/1.243.0.md), [guide](reviewing-changes.md)): Guided review with notes on a line for the agent, tables and notebooks in the file view, named revisions. Paths: hubstore/review_guide.py, review_notes.py, review_store.py, revision_names.py (new), static/js/guided-review.js, file-views.js (new), hub_tests/guided_review_cases.py.
- Hub 1.244.0 ([note](pending/board-table-pages-blanks-2026-12-22.md), [release page](releases/1.244.0.md), [guide](prompt-blanks.md)): The board as a table, more pages of widgets, widgets on a project, prompts with blanks, task templates. Paths: hubstore/widget_pages.py, prompt_blanks.py, task_templates.py (new), static/js/ (board table, widget pages, prompt-blanks.js, task-templates.js), hub_tests/.
- Hub 1.245.0 ([note](pending/work-from-github-2026-12-22.md), [release page](releases/1.245.0.md), [guide](git-work.md)): Issues, failed builds and pull requests from GitHub or GitLab as work, off until switched on. Paths: hubstore/git_work.py (new), git_link.py, git_remote.py, static/js/git-work.js (new), hub_tests/.
- Hub 1.246.0 and client aihub-1.94.0 ([note](pending/open-previews-2026-12-22.md), [release page](releases/1.246.0.md), [guide](open-previews.md)): A running preview opened from any device behind the sign-in, off until switched on. Paths: hubstore/preview_relay.py, hubweb/preview_web.py, preview_ops.py (new), static/preview.html, client/aihubclient/, hub_tests/.
- Hub 1.247.0 and client aihub-1.95.0 ([note](pending/cloud-agents-2026-12-22.md), [release page](releases/1.247.0.md), [guide](cloud-agents.md)): Board tasks for cloud agents on your own plan, off until switched on. Paths: hubstore/cloud_agents.py (new), board.py, static/js/cloud-agents.js (new), client/aihubclient/, hub_tests/.
- Hub 1.248.0 ([note](pending/hub-health-2026-12-22.md), [release page](releases/1.248.0.md), [guide](hub-health.md)): What is wrong with the hub on Status, in plain words, each line with one button or the steps to fix it. Paths: hubstore/hub_health.py, hubweb/health_ops.py, static/js/hub-health.js, me-health.js (new), hubweb/maintenance.py, computers.py, hub_tests/hub_health_cases.py.
- Hub 1.249.0 ([note](pending/problems-that-come-back-2026-12-22.md), [release page](releases/1.249.0.md), [guide](problems-that-come-back.md)): Failures that keep coming back, as one line each and a task to end them. Paths: hubstore/again_key.py, again.py, static/js/again.js (new), hub_tests/again_cases.py.
- Hub 1.250.0 ([note](pending/bring-in-2026-12-22.md), [release page](releases/1.250.0.md), [guide](bring-in.md)): Rule files and exported chats brought in as memories, picked piece by piece. Paths: hubstore/bring_in.py, hubweb/bring_ops.py, static/js/bring-in.js, bring-in-read.js (new), hub_tests/bring_in_cases.py.
- Hub 1.251.0 and client aihub-1.96.0 ([note](pending/answer-an-agent-2026-12-22.md), [release page](releases/1.251.0.md), [guide](answer-an-agent.md)): A waiting agent answered from any device, off until switched on at the computer. Paths: hubstore/agent_asks.py, hubweb/ask_ops.py, static/js/agent-asks.js, client/aihubclient/answers.py, answers_go_on.py, text_runs.py, session_excerpt.py (new), hub_tests/agent_asks_cases.py.
- Hub 1.252.0 ([note](pending/ask-the-hub-2026-12-22.md), [release page](releases/1.252.0.md), [guide](ask-the-hub.md)): Ask the hub a question: its sources, and an answer written from them on request. Paths: hubstore/text_runs.py, hub_answers.py, answers_store.py, hubweb/answer_ops.py, static/js/hub-answers.js (new), hub_tests/answers_cases.py, text_run_cases.py.
- Hub 1.253.0 ([note](pending/suggestions-from-sessions-2026-12-22.md), [release page](releases/1.253.0.md), [guide](lessons.md)): Suggestions from finished work, kept only by the person they are for. Paths: hubstore/session_lessons.py, hubweb/suggest_ops.py, static/js/suggestions.js (new), hub_tests/session_lessons_cases.py.
- Hub 1.254.0 ([note](pending/ready-for-agents-2026-12-22.md), [release page](releases/1.254.0.md), [guide](ready-for-agents.md)): What would help an agent find its way in a project, with one button for each missing thing. Paths: hubstore/project_ready.py, hubweb/ (operations), static/js/project-ready.js (new), board.py, admins.py, hub_tests/project_ready_cases.py.
- Hub 1.255.0 ([note](pending/copy-a-project-2026-12-22.md), [release page](releases/1.255.0.md), [guide](copy-a-project.md)): A project copied from any revision with every limit, and what runs next as a calendar feed, off until made. Paths: hubstore/project_copy.py, calendar_feed.py, hubweb/calendar_web.py, calendar_ops.py, static/js/project-copy.js, calendar-feed.js (new), hub_tests/project_copy_cases.py, calendar_feed_cases.py; second note pending/calendar-feed-2026-12-22.md.
- Hub 1.256.0 ([note](pending/plan-worth-2026-12-23.md), [release page](releases/1.256.0.md), [guide](does-my-plan-pay-off.md)): What a plan costs beside what the same work would have cost by use. Paths: hubstore/plans.py, static/js/plans.js (new), usage_cost.py, hub_tests/plans_cases.py.
- Hub 1.257.0 and client aihub-1.97.0 ([note](pending/stop-at-a-price-2026-12-23.md), [release page](releases/1.257.0.md), [guide](stop-at-a-price.md)): A price limit on a board task or item: the agent stops at about that price and waits. Paths: hubstore/cost_stops.py, hubweb/price_ops.py, static/js/cost-stop.js, client/aihubclient/run_cost.py, wake.py (new), board.py, board_live.py, route_rules.py, deploy/opencode/gateway.py, hub_tests/cost_stops_cases.py; the client part of waking comes along, off.
- Hub 1.258.0 ([note](pending/wake-2026-12-22.md), [release page](releases/1.258.0.md), [guide](other-computers.md)): A sleeping computer woken when work waits, off until switched on at the computers. Paths: hubstore/wake_up.py, hubweb/wake_ops.py, static/js/wake-up.js (new), maint_tests.py, hub_health.py, hub_tests/wake_up_cases.py.
- Hub 1.258.1 ([release page](releases/1.258.1.md)): 39 faults found by looking through the signed-in portal (1440, 900 and 500 px, light and dark). Paths: static/, hubstore/hub_health.py, week.py, upcoming.py, setup_discovery.py, work_log.py, cost_ledger.py, event_rules.py, hub_tests/look_*_cases.py.
- Hub 1.258.2 ([note](pending/waits-for-a-yes-2026-12-23.md), [release page](releases/1.258.2.md), [guide](git-work.md)): Work that waits for a yes really waits: in a task group, at landing and after a reply; text from GitHub loses every hidden character. Paths: hubstore/board.py, board_places.py, git_work.py, static/js/board.js, board-views.js, hub_tests/waits_yes_cases.py.
- Hub 1.259.0 ([note](pending/tasks-for-people-2026-12-23.md), [release page](releases/1.259.0.md), [guide](tasks-for-people.md)): Tasks for people: given by a day with reminders, ticked off, and agent work that waits until the person is done. Paths: hubstore/people_store.py, people_tasks.py, hubweb/people_ops.py, static/js/people-tasks.js, me-people-tasks.js (new), notify_send.py, data_rules.py, hub_tests/people_tasks_cases.py.
- Hub 1.260.0 ([note](pending/progress-page-2026-12-23.md), [release page](releases/1.260.0.md), [guide](progress-page.md)): A page that shows someone without an account how work stands, in the words an owner wrote; none exists until one is made. Paths: hubstore/progress_store.py, progress_pages.py, hubweb/progress_ops.py, static/js/progress-page.js (new), share_links.py, pgdb.py, data_rules.py, hub_tests/progress_pages_cases.py.
- Hub 1.261.0 ([note](pending/start-from-outside-2026-12-23.md), [release page](releases/1.261.0.md), [guide](start-from-outside.md)): Start from outside: an address an owner makes starts work the owner wrote, each behind a yes; none exists until one is made. Paths: hubstore/outside.py, outside_store.py, hubweb/outside_web.py, outside_ops.py, static/js/ (new page), board.py, data_rules.py, hub_tests/outside_cases.py.
- Hub 1.261.1 ([release page](releases/1.261.1.md)): small things seen on the newest screens. Paths: hubstore/weekly_digest.py, static/js/again.js, progress-page.js, static/style.css.
- Hub 1.261.2 ([release page](releases/1.261.2.md)): one id for two things (project-tools) broke a project opened by its link. Paths: static/js/projects.js, file-explorer.js, home.js, home-calm.js, portal_tests/private_names_test.js.
- Hub 1.262.0 ([note](pending/true-alerts-2026-12-23.md), [release page](releases/1.262.0.md), [guide](phone-alerts.md)): Alerts that are true, come once and open the thing they are about; a computer may come and go. Paths: hubstore/alert_faults.py, computer_use.py, places.py (new), alerts.py, notify_events.py, notify_send.py, prompt_handoffs.py, hubweb/true_ops.py, static/js/alert-place.js, computer-use.js (new), hub_tests/true_alerts_cases.py.
- Hub 1.263.0 ([note](pending/rules-for-agents-2026-12-23.md), [release page](releases/1.263.0.md), [guide](project-decisions.md)): Rules for agents reach every agent, what a person asks for in a review is offered as a rule, small approvals decided together. Paths: hubstore/agent_rules.py, approvals_many.py, review_words.py (new), decision_memory.py, lessons.py, hubweb/rules_ops.py, static/js/agent-rules.js, approvals-many.js (new), hub_tests/agent_rules_cases.py.
- Hub 1.264.0 ([note](pending/plan-first-2026-12-23.md), [release page](releases/1.264.0.md), [guide](agent-board.md)): The leader's plan corrected before work goes out, off until chosen, and what the agent assumed. Paths: hubstore/board_plans.py, board_assumed.py, hubweb/plan_ops.py, static/js/board-plan.js, board-assumed.js (new), board.py, hub_tests/board_plan_cases.py.
- Hub 1.265.0 ([note](pending/updates-by-themselves-2026-12-23.md), [release page](releases/1.265.0.md), [guide](updates-by-themselves.md)): Computers that update their own client, one first, off until switched on; with client aihub-1.98.0, which also carries the client parts of 1.266.0 to 1.268.0. Paths: hubstore/client_rounds.py, hubweb/update_ops.py, static/js/client-updates.js (new), worker_deploy.py, client/aihub.py, client/aihubclient/update_watch.py, undo.py, undo_back.py, circles.py, effort.py (new), receiver.py, tasks.py, task_live.py, hub_tests/client_rounds_cases.py, client/tests/.
- Hub 1.266.0 ([note](pending/undo-on-a-computer-2026-12-23.md), [release page](releases/1.266.0.md), [guide](undo-on-a-computer.md)): Files back as they were before an agent worked in a folder, from the computer or the portal. Paths: hubstore/local_undo.py, hubweb/local_undo_ops.py, static/js/local-undo.js (new), hub_tests/local_undo_cases.py.
- Hub 1.267.0 ([note](pending/going-in-circles-2026-12-23.md), [release page](releases/1.267.0.md), [guide](going-in-circles.md)): A board run that goes in circles is paused and its owner asked. Paths: hubstore/circles.py, hubweb/circle_ops.py, static/js/circles.js (new), board.py, board_live.py, hub_tests/circles_cases.py.
- Hub 1.268.0 ([note](pending/how-hard-agents-think-2026-12-23.md), [release page](releases/1.268.0.md), [guide](how-hard-agents-think.md)): How hard an agent thinks, by kind of work, as set on each computer until chosen. Paths: hubstore/thinking.py, hubweb/thinking_ops.py, static/js/thinking.js (new), board.py, cost_ledger.py, evals.py, hub_tests/thinking_cases.py.
- Hub 1.268.1 ([note](pending/look-seven-2026-12-23.md), [release page](releases/1.268.1.md), [guide](agent-board.md)): 23 small faults on the screens of 1.262.0 to 1.268.0 put right after a look at them signed in. Paths: static/js/ (board, agent-rules, setup-discovery, connections, project-tools, thinking), static/style.css, hub_tests/look_five_cases.py, portal_tests/look_five_test.js.
- Hub 1.268.2 ([note](pending/look-seven-2026-12-23.md), [release page](releases/1.268.2.md), [guide](agent-board.md)): messages name the place where the board's settings are, a sub agent says why it gets no work, a deploy shows the step it is at. Paths: hubstore/board.py, deploy_steps.py, setup_discovery.py, route_rules.py, cloud_agents.py, profiles.py, fair_queue.py, hub_tests/look_five_cases.py, gate_cases.py.
- Hub 1.269.0 ([note](pending/four-design-changes-2026-12-23.md), [release page](releases/1.269.0.md), [guide](how-hard-agents-think.md)): a shorter What's new card, Thinking as a panel of its own, the Tools menu of a project in groups, two explanations. Paths: static/js/ (whats-new, thinking, setup-discovery, project-tools, approvals, circles), static/style.css, hub_tests/four_changes_cases.py, portal_tests/four_changes_test.js.
- Hub 1.270.0 ([note](pending/open-to-the-outside-2026-12-23.md), [release page](releases/1.270.0.md), [guide](open-to-the-outside.md)): What is open to the outside, on one page, with its last use and Close. Paths: hubstore/open_doors.py, hubweb/open_ops.py, static/js/open-doors.js (new), hub_tests/open_doors_cases.py.
- Hub 1.271.0 ([note](pending/take-work-back-out-2026-12-23.md), [release page](releases/1.271.0.md), [guide](take-work-back-out.md)): One task's, item's or revision's work taken back out as a proposed change, and what came later stays. Paths: hubstore/take_out.py, hubweb/take_out_ops.py, static/js/take-out.js (new), textpatch.py, clashes.py, proposals.py, hub_tests/take_out_cases.py.
- Hub 1.272.0 ([note](pending/new-packages-2026-12-23.md), [release page](releases/1.272.0.md), [guide](new-packages.md)): New packages looked at before they come in, off until switched on per project. Paths: hubstore/new_packages.py, package_lists.py, known_packages.py, hubweb/new_packages_ops.py, static/js/new-packages.js (new), dep_remote.py, live_checks.py, hub_tests/new_packages_cases.py.
- Hub 1.273.0 ([note](pending/waiting-for-you-2026-12-23.md), [release page](releases/1.273.0.md), [guide](waiting-for-you.md)): Waiting for you: at most N; while that many things wait for a person, agents start nothing new, off until a number is set. Paths: hubstore/look_limit.py, hubweb/look_ops.py, static/js/look-limit.js, me-look-limit.js (new), board.py, hub_tests/look_limit_cases.py.
- Hub 1.274.0 ([note](pending/when-there-is-room-2026-12-23.md), [release page](releases/1.274.0.md), [guide](when-there-is-room.md)): When there is room: marked work goes out only when a plan would otherwise lose what it has left, off until a plan is ticked. Paths: hubstore/plan_room.py, hubweb/room_ops.py, static/js/plan-room.js (new), board.py, routines.py, hub_tests/plan_room_cases.py.
- Hub 1.275.0 ([note](pending/work-log-fast-2026-12-23.md), [release page](releases/1.275.0.md), [guide](work-log.md)): A Work Log, board and Home that stay fast with thousands of finished tasks. Paths: hubstore/work_sum.py, read_sets.py (new), work_log.py, board.py, hub_tests/work_log_fast_cases.py.
- Hub 1.276.0 ([note](pending/runs-by-itself-2026-12-23.md), [release page](releases/1.276.0.md), [guide](runs-by-itself.md)): Everything that runs by itself on one page, and people as a step in a flow and a rule. Paths: hubstore/self_runs.py, person_steps.py, hubweb/self_ops.py, static/js/self-runs.js (new), recipe_flows.py, event_rules.py, project-tools.js, hub_tests/self_runs_cases.py.
- Hub 1.277.0 ([note](pending/not-saved-yet-2026-12-23.md), [release page](releases/1.277.0.md), [guide](not-saved-yet.md)): What isn't saved yet and on which computer, with Save it now; with client aihub-1.99.0, which also carries the client parts of 1.278.0 to 1.280.0. Paths: hubstore/unsaved.py, hubweb/unsaved_ops.py, static/js/unsaved.js (new), client/aihub.py, client/aihubclient/unsaved.py, app_errors.py, tool_list.py, tool_files.py, tool_check.py, talk_find.py (new), receiver.py, projects.py, hub_tests/unsaved_cases.py, client/tests/.
- Hub 1.278.0 ([note](pending/new-errors-after-a-deploy-2026-12-23.md), [release page](releases/1.278.0.md), [guide](new-errors-after-a-deploy.md)): New errors in an app's log since a deploy, off until switched on per project. Paths: hubstore/app_errors.py, hubweb/app_error_ops.py, static/js/app-errors.js (new), hub_tests/app_errors_cases.py.
- Hub 1.279.0 ([note](pending/tools-and-permissions-2026-12-23.md), [release page](releases/1.279.0.md), [guide](tools-and-permissions.md)): One list of tool servers and permissions for the agents on every computer, applied after a yes there. Paths: hubstore/tool_list.py, hubweb/tool_ops.py, static/js/tool-list.js (new), hub_tests/tool_list_cases.py.
- Hub 1.280.0 ([note](pending/find-a-conversation-2026-12-23.md), [release page](releases/1.280.0.md), [guide](find-a-conversation.md)): An old conversation with an agent found on any computer, off until find on is typed there. Paths: hubstore/talk_find.py, hubweb/find_line.py, find_ops.py, find_web.py, static/js/talk-find.js (new), hub_tests/talk_find_cases.py.
- Hub 1.280.1 ([note](pending/look-eleven-2026-12-24.md), [release page](releases/1.280.1.md), [guide](open-to-the-outside.md)): small faults on the screens of 1.269.0 to 1.280.0 put right after a look at the live hub. Paths: static/js/settings-page.js, project-tools.js, open-doors.js, plan-room.js, talk.js, talk-find.js, tool-list.js, self-runs.js, static/style.css, hubstore/self_runs.py, open_doors.py, tool_list.py, hub_tests/look_six_cases.py, planted_cases.py.
- Hub 1.280.2 ([note](pending/flow-approval-resume-2026-12-24.md), [release page](releases/1.280.2.md), [guide](recipes.md)): Resume on the board no longer lets a flow go on past a step that waits for your approval. Paths: hubstore/person_steps.py, board.py, static/js/board.js, board-views.js, blockers.js, hub_tests/flows_cases.py.
- Checks: Arrange in a real Chromium on the deploy gate (mouse, touch, reload); 16,000 random folders against git itself; the client suite; the whole suite in the cloud copy and on the deploy gate; an independent review.
- Blockers: none.

## FIPS - Claude Duet, 2026-12-24, base 1369

- Cause: Erek, Dec 24: "let's work on full fips encryption for the hub".
- Hub 1.281.0 ([note](pending/fips-mode-2026-12-24.md), [release page](releases/1.281.0.md), [guide](fips.md)): An opt-in FIPS image and FIPS mode; the ordinary image is unchanged. Paths: hubstore/fips.py, deploy/fips/, hub_tests/fips_cases.py (new), hubstore/atrest.py, sealed.py, backup_full.py, start_from.py, offsite_crypt.py, webpush.py, notify.py, notify_send.py, pgwire.py, conversation_carry.py, compliance.py, admins.py, settings.py, hubweb/login_creds.py, operations.py, portal_login.py, static/js/encryption.js, deploy/home-deploy.py, release/template/deploy/init.py, release/build_package.py.
- Built with the real module and tested on Dec 24. Blockers: switching eg-server is the owner's.

## SOLID - Claude Duet, 2026-12-22, base 991

- Cause: Erek, Dec 22: "find more major improvements, features to add, fixes etc and start those after the fixes" (the fixes: 1.227.0).
- Hub 1.228.0 ([note](pending/one-bad-thing-2026-12-22.md), [release page](releases/1.228.0.md)): One thing going wrong no longer stops the rest: a bad board answer, a failing background job, a half-written backup, a full disk. Paths: hubstore/board.py, board_pickup.py, faults.py (new), partials.py (new), backups.py, offsite_targets.py, clashes.py, alerts.py, status.py, hubweb/maintenance.py, server.py, store.py, hub_tests/board_safety_cases.py (new).
- Hub 1.229.0 ([note](pending/memory-history-2026-12-22.md), [release page](releases/1.229.0.md)): Memories keep earlier versions, deleted ones can be restored for 30 days, and a save over someone else's change stops. Paths: hubstore/memory*.py, hubweb/, static/js/memory-history.js (new), memories.js, memory-keep.js, me-memories.js, hub_tests/memory_history_cases.py (new).
- Hub 1.230.0 and client aihub-1.90.0 ([note](pending/sync-safety-2026-12-22.md), [release page](releases/1.230.0.md)): Safer syncing and saves on computers: ignored files, conflicts file by file, a restored hub, failed saves tried again, jobs never run twice. Paths: client/, hubstore/formats.py, receiver-reliability-2026-12-22.md and client-review-fixes-2026-12-22.md in docs/pending.
- Hub 1.231.0 ([note](pending/portal-navigation-2026-12-22.md), [release page](releases/1.231.0.md)): The portal keeps your place and the project and task you chose: Back and Forward, one signed-out line, whole history, long lists, a calm board. Paths: static/js/, static/style.css, hubstore/projects.py, access.py, demo.py, prompt_handoffs.py, portal-data-2026-12-22.md in docs/pending.
- Hub 1.232.0 ([note](pending/install-paths-2026-12-22.md), [release page](releases/1.232.0.md)): Setting up, updating and connecting more computers for every kind of install. Paths: updater/, update.py, setup.py, release/, deploy/host/, client/, docs/other-computers.md (new).
- Hub 1.233.0 ([note](pending/event-rules-2026-12-22.md), [release page](releases/1.233.0.md)): When this happens, do that: rules a person makes for a project (a deploy failed, work needs you, a check failed: add work, run a routine or send an alert). Paths: hubstore/event_rules.py (new), static/js/event-rules.js and me-event-rules.js (new), hubstore/board.py, routines.py, revisions.py, hubweb/maintenance.py, docs/event-rules.md (new), hub_tests/event_rules_cases.py (new).
- Hub 1.234.0 ([note](pending/planted-instructions-2026-12-22.md), [release page](releases/1.234.0.md)): Skills, memories, handoffs and plugin texts are checked for hidden or planted instructions: marks only, and a hold that is off until the owner turns it on. Paths: hubstore/planted.py and planted_marks.py (new), static/js/planted.js (new), hubstore/skills.py, memory.py, briefing.py, handoffs.py, plugins.py, marketplace.py, reviews.py, docs/planted-instructions.md (new).
- Checks: each part has its own cases that fail before the change; the whole suite in the cloud copy gives the same result as the revision before it; two
  independent reviews of the first three before anything was saved, and their findings fixed; then the whole suite and the layout check on the deploy gate.
- Blockers: none.

## QOL - Claude Duet, 2026-12-21, base 941

- Cause: Erek, Dec 21: "let's cook up some QoL improvements to the hub": how it looks in a browser, positioning, accessibility, less specific to him, and feature ideas.
- Hub 1.210.1 ([note](pending/qol-pass-1.210.1-2026-12-21.md), [audit](audits/qol-2026-12-21/README.md)). Paths: static/js/base.js, static/js/polish.js (new), static/js/board.js, static/js/hub-identity.js, static/style.css, static/settings-menu.css, static/index.html, static/login-setup.html, wording in eight portal scripts and three server files, portal_tests/polish_test.js (new), portal_tests/palette_contrast.py, hub_tests/portal_cases.py, server.py, docs.
- Checks: polish_test.js, private_names_test.js (new with the fix: revisions 942 and 943 failed the layout check on a helper name private to widgets.js) and every other portal node test; the full suite in the cloud copy matched the revision before it; the full suite and the layout check on eg-server's deploy gate.
- 1.210.2 ([note](pending/qol-browser-look-1.210.2-2026-12-21.md)): two fixes from the first signed-in look in a real browser ([what it found](audits/qol-2026-12-21/browser-look.md)): the phone menu strip and the project cards' Latest box. Paths: static/style.css, static/js/projects.js.
- Feature ideas (Erek, Dec 21: "Build all 15"), one version each, built in parallel work trees and merged in order; checks for each: its own cases in hub_tests/ and portal_tests/, every portal node test, the full suite in the cloud copy against its known baseline, then the full suite and the layout check on the deploy gate.
- 1.213.1 ([note](pending/profile-device-ids-1.213.1-2026-12-22.md), [release page](releases/1.213.1.md)): A settings profile no longer carries a device id (the cause of a test that failed the deploy gate now and then). Not yet seen in a real browser.
- 1.211.0 ([note](pending/ask-1.211.0-2026-12-21.md), [release page](releases/1.211.0.md)): In-portal questions in place of the browser's prompt and alert boxes (static/js/ask.js). Not yet seen in a real browser.
- 1.212.0 ([note](pending/hub-views-1.212.0-2026-12-21.md), [release page](releases/1.212.0.md)): One-person and team views: "For teams and audits" in Settings, Mine and Everyone on Connect devices. Not yet seen in a real browser.
- 1.213.0 ([note](pending/tablet-layout-1.213.0-2026-12-21.md), [release page](releases/1.213.0.md)): Tablet layout (icon rail), the task as a side panel beside the board, a shorter task footer with More. Not yet seen in a real browser.
- 1.213.1 ([note](pending/profile-device-ids-1.213.1-2026-12-22.md), [release page](releases/1.213.1.md)): A settings profile no longer carries a device id (the cause of a test that failed the deploy gate now and then). Not yet seen in a real browser.
- 1.214.0 ([note](pending/undo-1.214.0-2026-12-21.md), [release page](releases/1.214.0.md)): Undo in place of "Are you sure?" for memories, scheduled tasks, widgets and lessons. Not yet seen in a real browser.
- 1.215.0 ([note](pending/memory-housekeeping-1.215.0-2026-12-21.md), [release page](releases/1.215.0.md)): Memory housekeeping: sort, rename, move, select several, export and import. Not yet seen in a real browser.
- 1.216.0 ([note](pending/worker-providers-1.216.0-2026-12-21.md), [release page](releases/1.216.0.md)): A provider list for Docker workers, with client aihub-1.89.0. Not yet seen in a real browser.
- 1.217.0 ([note](pending/display-choices-1.217.0-2026-12-21.md), [release page](releases/1.217.0.md)): Display choices for dates, times and money, kept with the account. Not yet seen in a real browser.
- 1.218.0 ([note](pending/project-rename-1.218.0-2026-12-21.md), [release page](releases/1.218.0.md)): Rename a project and edit its description. Not yet seen in a real browser.
- 1.219.0 ([note](pending/drop-upload-1.219.0-2026-12-21.md), [release page](releases/1.219.0.md)): Drop or paste files to upload, with a preview before anything is sent. Not yet seen in a real browser.
- 1.220.0 ([note](pending/shortcuts-1.220.0-2026-12-21.md), [release page](releases/1.220.0.md)): A shortcut sheet on ?, go-to keys, Jump to in the Classic look and on a phone. Not yet seen in a real browser.
- 1.221.0 ([note](pending/offline-banner-1.221.0-2026-12-21.md), [release page](releases/1.221.0.md)): An offline banner that retries and recovers by itself. Not yet seen in a real browser.
- 1.222.0 ([note](pending/waiting-count-1.222.0-2026-12-21.md), [release page](releases/1.222.0.md)): A count of what waits in the tab title, and recent messages behind a bell. Not yet seen in a real browser.
- 1.223.0 ([note](pending/copy-and-link-1.223.0-2026-12-21.md), [release page](releases/1.223.0.md)): Copy buttons, a link and QR code for this page, board tasks in the address. Not yet seen in a real browser.
- 1.224.0 ([note](pending/whats-new-1.224.0-2026-12-21.md), [release page](releases/1.224.0.md)): A "What's new" card after an update, from the hub's own release notes. Not yet seen in a real browser.
- 1.225.0 ([note](pending/glossary-help-1.225.0-2026-12-21.md), [release page](releases/1.225.0.md)): A glossary with help on the hub's words in place, and the guides read in the portal. Not yet seen in a real browser.
- 1.226.0 ([note](pending/ask-confirms-1.226.0-2026-12-21.md), [release page](releases/1.226.0.md)): Every remaining yes or no question asked with the portal's own pop-up; the browser's own boxes are gone. Not yet seen in a real browser.
- Gate, Dec 22: all of it is live as revision 975 (2428 tests on six workers, layout check 398 views with no problems, the advisory 900 px pass with nothing to report). Three things failed on the way and are fixed: a settings profile wrote device ids, which made SetupPackageTests fail now and then (1.213.1, revision 952); four new portal test classes ran node, which the gate's container does not have (revision 974); the glossary's tip on a menu entry took the click meant for the entry under it, which stopped the layout check (revision 975). Seen once in a cloud run and not explained: RestoreSourceTests.test_a_copy_shows_each_project_against_the_hub_now listing people, as if a class had left the test hub multi-user.
- Browser look, Dec 22 (owner signed in in the agent's browser): 14 of the 15 seen working in light and dark (the offline banner cannot be shown on demand). Two clear defects fixed without a version change: a second scroll bar on the shortcut list, and three tick boxes touching on Settings, Plugins. Eleven things left for the owner's call and what is still unseen: docs/pending/qol-browser-look-1.226.0-2026-12-22.md.
- Hub 1.227.0, Dec 22: the eight items the owner picked from that list ("Fix those eight": 1 to 7 and 9), built on three branches and merged. Files, rules and risks: docs/pending/browser-look-fixes-1.227.0-2026-12-22.md.
- Blockers: none. Left: a look at every new feature in a real browser wide and on a phone, a real worker run on an added provider, and the layout items the audit left.

## UIBOARD - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Let's also work on the new UI and UX improvements in the roadmap". UI redesign order step 1: UI-06 and UI-02.
- Hub 1.195.0 ([note](pending/ui-board-1.195.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/board-views.js (new), static/index.html, static/style.css, portal_tests/board_views_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: board_views_test.js, board_open_test.js, home_board_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UIHOME - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Let's also work on the new UI and UX improvements in the roadmap". UI redesign order step 2: UI-01 and UI-07.
- Hub 1.196.0 ([note](pending/ui-home-1.196.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/home-calm.js (new), static/js/home.js (one line), static/index.html, static/style.css, portal_tests/home_calm_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: home_calm_test.js, home_board_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UIEXAMPLE - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Let's also work on the new UI and UX improvements in the roadmap". Delivery sequence phase 1 (UX-ONBOARD, the first vertical slice).
- Hub 1.197.0 ([note](pending/ui-example-1.197.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/start-example.js (new), static/js/projects.js, static/index.html, static/style.css, portal_tests/start_example_test.js (new), portal_tests/stand_in_dom.js, hub_tests/portal_cases.py, server.py, docs.
- Checks: start_example_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UIPROJECT - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Let's also work on the new UI and UX improvements in the roadmap". Usability P0 UX-PROJECT, P2 UX-PERSONAL.
- Hub 1.198.0 ([note](pending/ui-project-tools-1.198.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/project-tools.js (new), static/index.html, static/style.css, portal_tests/project_tools_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: project_tools_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UISETTINGS - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Let's also work on the new UI and UX improvements in the roadmap". Usability P1 UX-SETTINGS.
- Hub 1.199.0 ([note](pending/ui-settings-1.199.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/settings-intents.js (new), static/index.html, static/style.css, portal_tests/settings_intents_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: settings_intents_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UISAFETY - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Let's also work on the new UI and UX improvements in the roadmap". Usability P0 UX-SAFETY and UX-STATE.
- Hub 1.200.0 ([note](pending/ui-windows-state-1.200.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: hubstore/automation_control.py, static/js/board.js, hub_tests/window_safety_cases.py (new), test_hub.py, portal_tests/window_state_test.js (new), hub_tests/portal_cases.py, docs/automation-control.md, server.py, docs.
- Checks: window_safety_cases.py (4), automation_control_cases.py, window_state_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UIREVIEW - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Let's also work on the new UI and UX improvements in the roadmap". UI-05 and P1 UX-REVIEW.
- Hub 1.201.0 ([note](pending/ui-review-1.201.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/review-surface.js (new), static/js/approvals.js, static/index.html, static/style.css, portal_tests/review_surface_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: review_surface_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UIACCESS - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Let's also work on the new UI and UX improvements in the roadmap". P1 UX-ACCESS.
- Hub 1.202.0 ([note](pending/ui-access-1.202.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/access-keys.js (new), static/index.html, portal_tests/access_keys_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: access_keys_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UXCREATE - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Build the rest too" (the remaining roadmap UI work). P0 UX-12 in Codex's current UI priorities (rev 932).
- Hub 1.203.0 ([note](pending/ux-create-once-1.203.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: hubstore/projects.py, hubstore/access.py, hubstore/admin_api.py, server.py, static/js/projects.js, static/style.css, hub_tests/create_receipt_cases.py (new), test_hub.py, portal_tests/create_once_test.js (new), hub_tests/portal_cases.py, docs.
- Checks: create_receipt_cases.py (7), create_once_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UXDRAFTS - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Build the rest too". P0 UX-13 and UX-14 (rev 932).
- Hub 1.204.0 ([note](pending/ux-drafts-focus-1.204.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/review-surface.js, static/js/access-keys.js, static/style.css, portal_tests/review_surface_test.js, portal_tests/access_keys_test.js, server.py, docs.
- Checks: review_surface_test.js, access_keys_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UXOUTCOME - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Build the rest too". P0 UX-15 and P1 UX-16 (rev 932).
- Hub 1.205.0 ([note](pending/ux-outcomes-prefs-1.205.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/pending-outcomes.js (new), static/js/prefs.js (new), static/js/board-views.js, static/js/home-calm.js, static/js/project-tools.js, static/js/start-example.js, static/index.html, static/style.css, portal_tests/pending_outcomes_test.js (new), portal_tests/prefs_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: pending_outcomes_test.js, prefs_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UXNEXT - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Build the rest too". P1 UX-17, UX-18 and UX-19 (rev 932).
- Hub 1.206.0 ([note](pending/ux-catchup-next-1.206.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: hubstore/upcoming.py (new), store.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/catch-up.js (new), static/js/blockers.js (new), static/js/board-views.js, static/index.html, static/style.css, hub_tests/upcoming_cases.py (new), test_hub.py, portal_tests/catch_up_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: upcoming_cases.py (4), catch_up_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UXREVIEW2 - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Build the rest too". P1 UX-20 (rev 932) and the rest of UI-05.
- Hub 1.207.0 ([note](pending/ux-review-context-1.207.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: hubstore/decision_inbox.py, hubstore/proposals.py, hubstore/admins.py, hubweb/operations.py, static/js/review-surface.js, static/style.css, hub_tests/request_changes_cases.py (new), test_hub.py, portal_tests/review_surface_test.js, server.py, docs.
- Checks: request_changes_cases.py (3), review_surface_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UXSETTING - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Build the rest too". P1 UX-21 (rev 932).
- Hub 1.208.0 ([note](pending/ux-setting-why-1.208.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: hubstore/setting_effective.py (new), store.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/setting-why.js (new), static/js/project-tools.js, static/js/settings-intents.js, static/index.html, hub_tests/setting_effective_cases.py (new), test_hub.py, portal_tests/setting_why_test.js (new), portal_tests/settings_intents_test.js, hub_tests/portal_cases.py, server.py, docs.
- Checks: setting_effective_cases.py (3), setting_why_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UXGRAPH - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Build the rest too". P2 UX-22 and UX-23 (rev 932), carrying UX-GRAPH and UX-OFFLINE.
- Hub 1.209.0 ([note](pending/ux-graph-offline-1.209.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: hubstore/offline.py, static/js/graph-focus.js (new), static/js/offline-reconcile.js (new), static/js/board.js, static/js/review-surface.js, static/index.html, static/style.css, hub_tests/offline_fields_cases.py (new), test_hub.py, portal_tests/graph_focus_test.js (new), portal_tests/offline_reconcile_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: offline_fields_cases.py, offline_cases.py, graph_focus_test.js, offline_reconcile_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## UINAV - Claude Duet, 2026-12-21

- Cause: Erek, Dec 21: "Build the rest too". P1 UI-03 and UI-04, after UX-20 and UX-21 as the roadmap orders.
- Hub 1.210.0 ([note](pending/ui-nav-areas-1.210.0-2026-12-21.md), [doc](ui-redesign.md)). Paths: static/js/nav-simple.js (new), static/js/settings-groups.js (new), static/index.html, static/style.css, portal_tests/nav_settings_pilots_test.js (new), hub_tests/portal_cases.py, server.py, docs.
- Checks: nav_settings_pilots_test.js; the full suite and the layout check on eg-server.
- Blockers: none.

## HOMEFIX - Claude Duet, 2026-12-21, base 914

- Cause: Erek, Dec 21: board cards would not open, and Home was hard to read on his phone.
- Hub 1.194.1 ([note](pending/board-home-fix-1.194.1-2026-12-21.md)). Paths: static/js/board.js, static/js/base.js, static/js/home.js, static/style.css, portal_tests/board_open_test.js (new), portal_tests/layout_check.py, hub_tests/portal_cases.py, server.py, docs.
- Checks: board_open_test.js and home_board_test.js; the full suite and the layout check (Home at 980 px too) on eg-server. Live as revision 920.
- Blockers: none. Left: Erek opens a board card and Home on his phone and a desktop.

## UX-LOG

Codex, 2026-12-21, base 912. Reviewed the new release notes in the roadmap and the portal entry points. Reorganized 34 Work Log actions into five searchable groups, reduced default filters, isolated tool output and corrected cancellation of the project pause prompt. No API changes.

Local checks compared the original actions and API calls, exercised tool filtering and cancellation in Node, and rendered the Work Log in Edge with sample data at 375 and 1130 CSS pixels. The authenticated portal, real providers, screen readers and host drills remain unverified. Next test project shortcuts, partial loading failures and automation windows in the [usability roadmap](orchestration-roadmap.md#usability-and-quality-of-life).

## OFFLINE - Claude Duet, 2026-12-21, base 909

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 3, OFFLINE (the last one).
- Hub 1.194.0 ([note](pending/offline-1.194.0-2026-12-21.md), [doc](offline.md)). Paths: hubstore/offline.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubweb/operations.py, hubweb/portal_login.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/offline_cases.py (5); the full suite.
- Blockers: none.

## EXTLAB - Claude Duet, 2026-12-21, base 907

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 3, EXTENSION-LAB.
- Hub 1.193.0 ([note](pending/extension-lab-1.193.0-2026-12-21.md), [doc](extension-lab.md)). Paths: hubstore/extension_lab.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/extension_lab_cases.py (4); the full suite.
- Blockers: none.

## PEERJOBS - Claude Duet, 2026-12-21, base 905

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 3, PEER-JOBS.
- Hub 1.192.0 ([note](pending/peer-jobs-1.192.0-2026-12-21.md), [doc](peer-jobs.md)). Paths: hubstore/peer_jobs.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubweb/operations.py, hubweb/portal_login.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/peer_jobs_cases.py (3); the full suite.
- Blockers: none.

## MODELPOOL - Claude Duet, 2026-12-21, base 903

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 3, MODEL-POOL.
- Hub 1.191.0 ([note](pending/model-pool-1.191.0-2026-12-21.md), [doc](model-pool.md)). Paths: hubstore/model_pool.py (new), hubstore/route_rules.py (RANK_HOOKS), hubweb/maintenance.py (mp_sweep), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/model_pool_cases.py (3); the full suite.
- Blockers: none.

## CONTINUITY - Claude Duet, 2026-12-21, base 901

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 2, CONTINUITY.
- Hub 1.190.0 ([note](pending/continuity-1.190.0-2026-12-21.md), [doc](continuity.md)). Paths: hubstore/continuity.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/portal_login.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/continuity_cases.py (2); the full suite.
- Blockers: none.

## DRIFT - Claude Duet, 2026-12-21, base 899

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 2, DRIFT.
- Hub 1.189.0 ([note](pending/drift-1.189.0-2026-12-21.md), [doc](drift.md)). Paths: hubstore/drift.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/portal_login.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/drift_cases.py (3); the full suite.
- Blockers: none.

## INCIDENT - Claude Duet, 2026-12-21, base 897

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 2, INCIDENT.
- Hub 1.188.0 ([note](pending/incidents-1.188.0-2026-12-21.md), [doc](incidents.md)). Paths: hubstore/incidents.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/portal_login.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/incidents_cases.py (3); the full suite.
- Blockers: none.

## RELEASESET - Claude Duet, 2026-12-21, base 896

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 2, RELEASE-SET.
- Hub 1.187.0 ([note](pending/release-sets-1.187.0-2026-12-21.md), [doc](release-sets.md)). Paths: hubstore/release_set.py (new), hubstore/maint_tests.py and hubstore/maint_fix.py (run kind release), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/release_set_cases.py (4); the full suite.
- Blockers: none.

## FIXTURES - Claude Duet, 2026-12-21, base 895

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 1, FIXTURES.
- Hub 1.186.0, client aihub-1.88.0 ([note](pending/fixtures-1.186.0-2026-12-21.md), [doc](fixtures.md)). Paths: hubstore/fixtures.py (new), hubstore/maint_tests.py (extra job fields, run kind fixture), hubstore/maint_fix.py, client/aihubclient/maint_tests.py, client/aihubclient/receiver.py, client/aihub.py, client/tests/test_maint_tests.py, store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/fixtures_cases.py (3); client FixtureTests (3); the full suite.
- Blockers: none.

## TAKEOVER - Claude Duet, 2026-12-21, base 894

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 1, TAKEOVER.
- Hub 1.185.0 ([note](pending/takeover-1.185.0-2026-12-21.md), [doc](takeover.md)). Paths: hubstore/takeover.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubweb/operations.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/takeover_cases.py (3); the full suite.
- Blockers: none.

## REPRO - Claude Duet, 2026-12-21, base 893

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 1, REPRO.
- Hub 1.184.0 ([note](pending/repro-1.184.0-2026-12-21.md), [doc](repro.md)). Paths: hubstore/repro.py (new), hubstore/maint_tests.py and hubstore/maint_fix.py (run kind repro), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/repro_cases.py (4); the full suite.
- Blockers: none.

## MERGEQUEUE - Claude Duet, 2026-12-21, base 892

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Longer-term features, wave 1, MERGE-QUEUE.
- Hub 1.183.0 ([note](pending/merge-queue-1.183.0-2026-12-21.md), [doc](merge-queue.md)). Paths: hubstore/merge_queue.py (new), hubstore/maint_tests.py and hubstore/maint_fix.py (run kind merge), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, server.py, static/js/board.js, static/js/approvals.js, tests, docs.
- Checks: hub_tests/merge_queue_cases.py (6); the full suite.
- Blockers: none.

## SUPPORT - Claude Duet, 2026-12-21, base 891

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P2 SUPPORT.
- Hub 1.182.0 ([note](pending/support-bundles-1.182.0-2026-12-21.md), [doc](support-bundles.md)). Paths: hubstore/support_bundle.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/support_bundle_cases.py (4); the full suite.
- Blockers: none.

## SHADOW - Claude Duet, 2026-12-21, base 890

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P2 SHADOW.
- Hub 1.181.0 ([note](pending/routing-shadow-1.181.0-2026-12-21.md), [doc](routing-shadow.md)). Paths: hubstore/route_shadow.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/route_shadow_cases.py (5); the full suite.
- Blockers: none.

## PORTABLE - Claude Duet, 2026-12-21, base 889

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P2 PORTABLE.
- Hub 1.180.0 ([note](pending/setup-packages-1.180.0-2026-12-21.md), [doc](setup-packages.md)). Paths: hubstore/setup_package.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/portal_login.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/setup_package_cases.py (6); the full suite.
- Blockers: none.

## MEMORY - Claude Duet, 2026-12-21, base 888

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P1 MEMORY.
- Hub 1.179.0 ([note](pending/project-decisions-1.179.0-2026-12-21.md), [doc](project-decisions.md)). Paths: hubstore/decision_memory.py (new), hubstore/board.py (WORK_PROMPT_EXTRAS), hubstore/access.py, store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/decision_memory_cases.py (5); the full suite.
- Blockers: none.

## QUEUE - Claude Duet, 2026-12-21, base 887

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P1 QUEUE.
- Hub 1.178.0 ([note](pending/fair-queue-1.178.0-2026-12-21.md), [doc](fair-queue.md)). Paths: hubstore/fair_queue.py (new), hubstore/board.py (two hook lists), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/fair_queue_cases.py (6); board cases; the full suite.
- Blockers: none; on by default, a look on the real board is left.

## CONTRACTS - Claude Duet, 2026-12-21, base 886

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P1 CONTRACTS.
- Hub 1.177.0 ([note](pending/contracts-1.177.0-2026-12-21.md), [doc](contracts.md)). Paths: hubstore/contracts.py (new), hubstore/maint_tests.py, hubstore/maint_fix.py, hubstore/decision_inbox.py, hubstore/access.py, store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/approvals.js, tests, docs.
- Checks: hub_tests/contracts_cases.py (4); the full suite.
- Blockers: none; a try on real projects is left.

## BISECT - Claude Duet, 2026-12-21, base 885

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P1 BISECT.
- Hub 1.176.0 ([note](pending/bisect-1.176.0-2026-12-21.md), [doc](bisect.md)). Paths: hubstore/regress_bisect.py (new), hubstore/maint_tests.py, hubstore/maint_fix.py, store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/bisect_cases.py (6); the full suite.
- Blockers: none; a real run is left.

## CONTROL - Claude Duet, 2026-12-21, base 884

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P0 CONTROL.
- Hub 1.175.0 ([note](pending/automation-control-1.175.0-2026-12-21.md), [doc](automation-control.md)). Paths: hubstore/automation_control.py (new), hubstore/route_rules.py, hubstore/board.py, store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/automation_control_cases.py (5); the full suite.
- Blockers: none; a try on the real board is left.

## DECISIONINBOX - Claude Duet, 2026-12-21, base 880

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P0 DECISION-INBOX.
- Hub 1.174.0 ([note](pending/decision-inbox-1.174.0-2026-12-21.md), [doc](decision-inbox.md)). Paths: hubstore/decision_inbox.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/approvals.js, static/js/home.js, static/js/route.js, tests, docs.
- Checks: hub_tests/decision_inbox_cases.py (4); the full suite.
- Blockers: none; a real phone try is left.

## COSTLEDGER - Claude Duet, 2026-12-21, base 880

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Ranked proposals, P0 COST-LEDGER.
- Hub 1.173.0 ([note](pending/cost-ledger-1.173.0-2026-12-21.md), [doc](cost-ledger.md)). Paths: hubstore/cost_ledger.py (new), hubstore/usage_cost.py, hubweb/mcp_usage.py, store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/cost_ledger_cases.py (5); the full suite.
- Blockers: none; the client does not tag reports with the hand-off yet.

## RUNLIVE - Claude Duet, 2026-12-21, base 880

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Next delivery sequence, priority 4.
- Hub 1.172.0 with client aihub-1.87.0 ([note](pending/run-live-1.172.0-2026-12-21.md), [doc](run-live.md)). Paths: hubstore/run_live.py (new), client/aihubclient/maint_tests.py, client/aihub.py, store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, server.py, static/js/board.js, tests, docs.
- Checks: hub_tests/run_live_cases.py (6), client DrillTests; both full suites.
- Blockers: a real run on eg-server is Erek's (client update and allow_drills).

## CARRY - Claude Duet, 2026-12-21, base 880

- Cause: Erek, Dec 21: "Work on this" on the task "Carry a conversation to another computer" (round-two big feature 8).
- Hub 1.171.0, client aihub-1.86.0 ([note](pending/conversation-carry-1.171.0-2026-12-21.md), [doc](conversation-carry.md)). Paths: hubstore/conversation_carry.py (new), client/aihubclient/conversation_carry.py and carry_redact.py (new), hubstore/handoffs.py, hubstore/admins.py, hubstore/guardrails.py, hubweb/operations.py, server.py, store.py, static/js/handoffs.js, client/modelswitch.py, client/aihubclient/switch_handoffs.py and switch_parser.py.
- Checks: hub_tests/conversation_carry_cases.py (9), client/tests/test_conversation_carry.py (12); the full suites.
- Blockers: none; nothing has run between two real computers or with real agents yet.

## GRAPH - Claude Duet, 2026-12-21, base 877

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Next delivery sequence, priority 3.
- Hub 1.170.0 ([note](pending/project-graph-1.170.0-2026-12-21.md), [doc](project-graph.md)). Paths: hubstore/graph.py (new), store.py, hubstore/__init__.py, hubstore/access.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, server.py, static/js/board.js, static/style.css, tests, docs.
- Checks: hub_tests/graph_cases.py (5); the full suite.
- Blockers: none; a real browser check is left.

## MAINTFIX - Claude Duet, 2026-12-21, base 875

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Next delivery sequence, priority 2.
- Hub 1.168.0, client aihub-1.85.0 ([note](pending/repair-proposals-1.168.0-2026-12-21.md), [doc](repair-proposals.md)). Paths: hubstore/maint_fix.py (new), hubstore/maint_tests.py, hubstore/proposals.py, store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, static/js/board.js, static/js/approvals.js, client/aihubclient/maint_tests.py, client/aihub.py, tests, server.py, docs.
- Checks: hub_tests/maint_fix_cases.py (7); the full suites.
- Blockers: a real repair needs aihub-1.85.0 on a Docker computer.

## MAINTTEST - Claude Duet, 2026-12-21, base 872

- Cause: Erek, Dec 21: "Start working thru the backlog in the roadmap". Next delivery sequence, priority 1.
- Hub 1.167.0, client aihub-1.84.0 ([note](pending/scheduled-tests-1.167.0-2026-12-21.md), [doc](scheduled-tests.md)). Paths: hubstore/maint_tests.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/maintenance.py, static/js/board.js, static/style.css, client/aihubclient/maint_tests.py (new), client/aihubclient/receiver.py, client/aihub.py, tests, server.py, docs.
- Checks: hub_tests/maint_tests_cases.py (11), client/tests/test_maint_tests.py (7); the full suites.
- Blockers: a real run needs aihub-1.84.0 on a Docker computer and a check added there.

## MAINT - Codex, 2026-12-21, revision 869

The read-only report shipped and passed the deployment gate. A signed-in portal preview remains unverified. No schedule or provider call was enabled. The [next delivery sequence](orchestration-roadmap.md#next-delivery-sequence) is planning only. Start MAINT-TEST by mapping existing CI and registered project checks to eligible hosts. Prepare the RUN-LIVE restart fixture alongside it. MAINT-FIX needs pinned test evidence. GRAPH can begin when identifiers are stable. Claim work on the board before implementation. The [longer-term backlog](orchestration-roadmap.md#longer-term-features) stays unassigned. MERGE-QUEUE is the proposed first trial after verified test execution and repair proposals.

## HOLDS - Codex, 2026-12-20, base 866

Optional monthly USD holds cover concurrent board sends and active assignments. Each scope uses a fixed owner estimate. Next reconcile delayed usage against individual attempts. Nine routing unit tests and local SQLite simulations covered exact fits, overlap, duplicate prevention, release, expiry, retries and rollover. Node checks covered held balances and pause reasons. Linux integration and layout checks run at deploy. No provider calls or budget changes. Reports lack a guaranteed task identifier, so holds can overlap early charges or release before late ones.

## BUDGET - Codex, 2026-12-20, base 865

Monthly USD routing limits are opt-in for the hub and individual projects. Fresh checks before board dispatch include retries and reviews. Existing budget alerts remain independent. See HOLDS for concurrent assignments and remaining reconciliation work. Eight pure tests, isolated SQLite checks for late reports, project scope and month rollover, and Node display checks passed. No live provider call or settings change. In-flight costs and missing reports can still exceed the limit. Verify the Linux deployment tests and layout gate.

## RECOVERY - Codex, 2026-12-20, base 862

Recipe flows now finish when recovery depends on a blocked step. Failed runs offer a reviewable controller brief for unresolved tasks. Optional per-flow agent step caps count all branches before dispatch. Next compare outcomes with forecasts and track actual spend across retries. Node and isolated SQLite checks passed. No provider call. The cap covers step definitions, excluding human gates. Retries and dollar spend are still outside the cap.

## PLAN - Codex, 2026-12-20, base 861

The recipe flow editor can request a project plan from the existing board controller. A plan-only board item persists the validated result and creates no child tasks. Up to six milestones with sequential or parallel work and an approval at each boundary. The five latest non-cancelled requests are shared across the project. Owner review, load, save and run stay separate. Isolated SQLite and Node checks passed with simulated responses. No live provider request. Next try a disposable project and compare estimated versus actual cost, then evaluate recovery drafts against actual outcomes.

## FORECAST - Codex, 2026-12-20, base 859

Flow previews estimate per-size duration and cost from recorded attempts, with separate coverage counts and manual overrides. Users can enter changed paths, inspect branch decisions and draft missing approvals before success-path deployments. SQLite and Node cases cover missing reports, retries, project boundaries, parallel branches and milestone drafts. Verify live coverage on projects with actual usage reports. Next compare forecasts against actual runs and extend owner-reviewed milestone planning beyond deployment.

## MILESTONES - Codex, 2026-12-20, base 857

Flow editor supports named approval milestones, manual duration and cost assumptions and a guard against running unsaved edits. New runs snapshot validated step definitions. Existing runs still use the current recipe. Approval tasks start paused in the task creation transaction. The flow approval operation checks prerequisites before releasing success gates. Earlier tests allowed approval after failure. Updated that expectation and added an edit-during-run regression. Local isolated SQLite and Node tests passed. Next run a disposable workflow, then add historical estimates with coverage and confidence. No background work or paid requests initiated by this change.

## OBJECTIVES - Codex, 2026-12-20, base 854

Project board work groups existing persistent objectives with child tasks, highlights intervention and exposes all open entries instead of truncating to twelve. Creating a task from project detail refreshes the project board work. Added a read-only project and size preflight in task creation for authorized users. Node tests cover a 16-task objective, unmatched tasks, permissions and stale results. No new scheduler, spending or automatic replanning. Next verify with a real project and add milestone-level planning across objectives.

## NAVUX - Codex, 2026-12-20, base 853

Navigation opens a browser-local preset and visible-link editor. Home stays pinned and More reveals secondary pages. Simple, Developer and Administrator change presentation only. Project shortcuts reuse existing task creation, board work, deployment status and environment controls. Archived or historical projects do not offer the New task shortcut. An additional project identity check prevents a late board response overwriting a different project. Local Node navigation, route, Home, widget and frontend tests passed. Verify the release layout gate and try personal layouts on mobile. Next extend project continuity and objective tracking.

## DECISIONS - Codex, 2026-12-20, base 850

Home groups waiting approvals, tasks requiring attention, stale checks and failed deploys. Four entries per group are shown initially. Extra rows expand in place. Approval links reuse Settings review and keep its sign-in rules. Recent projects offer New task for eligible projects. Tested permission filtering, focus routing, project selection, large queues and existing approval widgets in Node. Check mobile layout and authenticated navigation next. No change to approval policy or notification delivery.

## HOMEUX - Codex, 2026-12-20, base 849

Home highlights tasks awaiting intervention and prioritizes failed deployments. Initial sections load independently. Background refresh shows partial results after 1.5 seconds. The retry button reloads a failed data source. Workers and orchestration share a disclosure. The board offers three browser-local density settings with alerts retained. Node syntax, frontend_fixes_test.js and home_board_test.js passed locally. Verify deployment, keyboard focus and narrow layouts with a real session. Next unify decisions and project navigation.

## INSTALL - Claude Duet, 2026-12-20, base 844

- Cause: the December 20 review (REVIEW825), larger proposal 4.
- Hub 1.166.0, client aihub-1.83.0 ([note](pending/install-checks-1.166.0-2026-12-20.md), [doc](install-checks.md)). Paths: hubstore/install_check.py (new), hubstore/tasks.py, store.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js, client/aihubclient/rehearsal.py (new), client/aihubclient/receiver.py, client/aihubclient/cli.py, client/aihubclient/cli_parser.py, client/aihub.py, tests, server.py, docs.
- Checks: new hub and client tests; the full suites.
- Saved as revisions 845-848.
- Blockers: a real rehearsal needs aihub-1.83.0 on a computer.

## RELEASE - Claude Duet, 2026-12-20, base 842

- Cause: the December 20 review (REVIEW825), larger proposal 3.
- Hub 1.165.0, client aihub-1.82.0 ([note](pending/release-safeguards-1.165.0-2026-12-20.md), [doc](release-safeguards.md)). Paths: hubstore/release_guard.py (new), hubstore/board.py, hubweb/maintenance.py, hubstore/work_ops.py, store.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js, client/aihubclient/docker_deploy.py, client/aihubclient/receiver.py, client/aihub.py, tests, server.py, docs.
- Checks: new hub and client tests; the full suites.
- Blockers: a real stage needs aihub-1.82.0 on a computer with Docker deploys on.

## EVAL - Claude Duet, 2026-12-20, base 841

- Cause: the December 20 review (REVIEW825), larger proposal 2.
- Hub 1.164.0 ([note](pending/evaluations-1.164.0-2026-12-20.md), [doc](evaluations.md)). Paths: hubstore/evals.py (new), hubstore/acceptance.py, hubstore/board.py, store.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js, hub_tests/evals_cases.py, test_hub.py, server.py, docs.
- Checks: new tests (a cheaper model losing on quality, the spending budget, bad input); the full suite in parallel.
- Blockers: a real run needs two agents that report usage per hand-off.

## ACCEPT - Claude Duet, 2026-12-20, base 839

- Cause: the December 20 review (REVIEW825), larger proposal 1.
- Hub 1.163.0, client aihub-1.81.0 ([note](pending/acceptance-previews-1.163.0-2026-12-20.md), [doc](acceptance.md)). Paths: hubstore/acceptance.py and hubstore/previews.py (new), hubstore/board.py, hubstore/work_log.py, hubstore/proposals.py, store.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js, client/aihubclient/docker_deploy.py, client/aihubclient/receiver.py, client/aihub.py, tests, server.py, docs.
- Checks: new hub and client tests; the full suite in parallel.
- Blockers: a real preview needs aihub-1.81.0 on a computer with Docker deploys on.

## DRILL - Claude Duet, 2026-12-20, base 833

- Cause: the December 20 review (REVIEW825), reliability item 5.
- Hub 1.162.0, client unchanged ([note](history.md), [doc](recovery-drill.md)). Paths: hubstore/recovery_drill.py (new), store.py, hubweb/operations.py, static/js/board.js, hub_tests/recovery_drill_cases.py (new), test_hub.py, server.py, docs.
- Checks: the drill's 18 steps in a fresh folder; the full suite in parallel.
- Blockers: none. After it is live: run it on eg-server and read the live views.

## CONTEXT - Claude Duet, 2026-12-20, base 831

- Cause: the December 20 review (REVIEW825), reliability item 4.
- Hub 1.161.0, client unchanged ([note](history.md), [work items](work-items.md)). Paths: AI_CONTEXT.md, docs/work-items.md (new), hubstore/project_state.py, hubstore/work_ops.py, hubweb/mcp_tools.py, hub_tests/project_state_cases.py, server.py, docs.
- Checks: project state and Work Log P1 tests in the cloud copy; every Work in progress row's "what is left" checked against its full row before the cut; the full suite in parallel.
- Blockers: none. After it is live: merge the notes on the hub (four calls of up to 50).

## CAPACITY - Claude Duet, 2026-12-20, base 829

- Cause: the December 20 review (REVIEW825), reliability items 2 and 3.
- Hub 1.160.0, client unchanged ([note](history.md), [doc](capacity.md)). Paths: hubstore/board_capacity.py, hubstore/deploy_steps.py, hubstore/deploys.py, deploy/test_home_deploy.py, hub_tests/gate_cases.py, static/js/board.js, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, hub_tests/capacity_cases.py, test_hub.py, server.py, docs.
- Checks: new capacity tests and the board, Work Log P2 and setup discovery tests in the cloud copy; full suite in parallel with the baseline's failures only.
- Blockers: none.

## GATE - Claude Duet, 2026-12-20, base 827

- Cause: the December 20 review (REVIEW825), reliability item 1; Erek: "Next set of changes added to hubs roadmap, start working on those".
- Hub 1.159.0, client unchanged ([note](history.md), [doc](test-gate.md)). Paths: test_hub.py, hub_tests/parallel.py, hub_tests/gate_cases.py, hub_tests/prompt_handoff_cases.py, hub_tests/route_rules_cases.py, hub_tests/teamwork_locks_cases.py, hub_tests/teamwork_scratch_cases.py, hub_tests/teamwork_trial_cases.py, hubstore/deploy_steps.py, hubstore/deploys.py, deploy/home-deploy.py, deploy/test_home_deploy.py, static/js/home.js, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, store.py, server.py, docs.
- Checks: full suite in parallel in the cloud copy, 2,117 tests in 44-115 s on 6 to 2 workers, same failures as the serial baseline (environment only); deploy tests 30 OK.
- Live on eg-server at revision 829: the suite took 57.3 s on 6 workers (2,117 tests OK), against 546+ s before.
- Blockers: the gate script's new parts need eg-server's pinned copy replaced by hand (Erek). The parallel suite needs nothing.

## REVIEW825 - Codex, 2026-12-20

Reviewed deployment logs, board state, receiver versions and source. Reproduced disk overcommit and numeric parsing errors with isolated scheduler functions and a synthetic host. See December 20 in [the roadmap](orchestration-roadmap.md). No runtime fixes yet. First isolate deployment timeout behavior, then add scheduler regression tests. Live failover and UI checks remain open.

## WORKLOG - Claude Duet, 2026-12-19, base 794

- Cause: Codex's Work Log and verified outcomes section (r792, review of r609-791); Erek: "Start all of it". Order: P0, P1 Work Log, P1 routing and recovery, P2, P3.
- P0, hub 1.154.0 with client aihub-1.80.0 ([note](history.md), [doc](verified-outcomes.md)). Paths: hubstore/board_verify.py, hubstore/release_parts.py, hubstore/board.py, hubstore/board_pickup.py, hubstore/readme_refresh.py, hubstore/patches.py, hubstore/textpatch.py, hubstore/removal_guard.py, hubstore/deploys.py, hubstore/profiles.py, hubstore/admins.py, hubweb/operations.py, store.py, server.py, client/aihub.py, client/aihubclient/docker_deploy.py, client/aihubclient/worker_wrap.py, static/js/board.js, static/style.css, hub_tests/worklog_cases.py, test_hub.py, client/tests/test_docker_deploy.py, docs.
- Checks: hub_tests/worklog_cases.py 22 OK and client/tests/test_docker_deploy.py 21 OK in the cloud copy on rev 794; full suite 2070 tests and client suite 625 with only the cloud copy's known environment failures. Saved as revs 795-800 (parts 1-6).
- P1 Work Log, hub 1.155.0, client unchanged ([note](history.md), [doc](work-log.md)). Paths: hubstore/work_log.py, hubstore/work_ops.py, hubstore/board_recovery.py, hubstore/route_rules.py, static/js/setup-discovery.js, hubstore/profiles.py, hubstore/board.py, hubstore/board_pickup.py, hubstore/proposals.py, hubstore/projects.py, hubstore/start_page.py, hubstore/weekly_digest.py, hubstore/access.py, hubstore/admins.py, hubstore/demo.py, hubweb/operations.py, hubweb/mcp_board.py, store.py, server.py, static/js/board.js, static/js/history.js, static/style.css, hub_tests/worklog_p1_cases.py, hub_tests/worklog_routing_cases.py, hub_tests/board_pickup_cases.py, test_hub.py, docs.
- P1 checks: the new tests pass in the cloud copy; full suite 2089 tests and client suite 625 with only the cloud copy's known environment failures. Saved as revs 802-807 (parts 1-6).
- P2 replay and capacity, hub 1.156.0, client unchanged ([note](history.md)). Paths: hubstore/board_replay.py, hubstore/board_capacity.py, hubstore/board.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, store.py, server.py, static/js/board.js, hub_tests/worklog_p2_cases.py, test_hub.py, docs. Saved as revs 809-811.
- P2 flows, impact links, assistant, hub 1.157.0, client unchanged ([note](history.md)). Paths: hubstore/recipe_flows.py, hubstore/impact_links.py, hubstore/hub_assistant.py, hubstore/board.py, hubweb/operations.py, hubstore/access.py, hubstore/admins.py, hubstore/demo.py, store.py, server.py, static/js/board.js, static/js/routines.js, static/style.css, hub_tests/worklog_p2b_cases.py, test_hub.py, docs. Saved as revs 812-815.
- P3 project templates, hub 1.158.0, client unchanged ([note](history.md), [doc](project-templates.md)). Paths: hubstore/project_templates.py, hubweb/operations.py, hubweb/portal_login.py, hubstore/admins.py, hubstore/demo.py, store.py, server.py, static/js/project-templates.js, static/js/handoffs.js, static/index.html, hub_tests/worklog_p3_cases.py, test_hub.py, docs.
- Blockers: none. The Jobsite deploy fix (task "Let board deploys use existing Docker stacks") owns check() and the stack choice in docker_deploy.py; this work changed only the recovery after a failed start, built on its rev 794 (1.153.2, aihub-1.79.0).

## DEPLOYREADY - Claude Duet, 2026-12-19, base 793

- Cause: Jobsite's first eg-server deploy (revision 53) stopped at once with Permission denied on its start file (owner-only pulled files kept by COPY), and went into the stack it joined (fleet-monitor). Erek: "a deploy should make the item fully ready on the server when done".
- Hub 1.153.2 with client aihub-1.79.0 ([note](history.md)). Paths: client/aihubclient/docker_deploy.py, client/tests/test_docker_deploy.py, client/aihub.py, server.py, docs/deploy-targets.md, docs/releases/1.153.2.md.
- Checks: client suite 618 OK (1 skipped); a real Docker engine in the cloud copy deployed Jobsite into a shared stack, then moved it to its own, with the readiness check passing both times and the other services untouched.
- Blockers: eg-server needs `aihub.py update`, then Erek picks "A new stack of its own" for Jobsite and presses Deploy now. Proxy setup (SWAG conf, DNS, certificate, login) is not automated.

## WORKERPY - Claude Duet, 2026-12-18, base 785

- Cause: the Jobsite item "Check functionality and deploy to server" backend task could not `uv sync`: the OpenCode worker image had only Debian's Python 3.11 with uv downloads off and only-system preference, and Jobsite asks for >=3.12. The worker fell back to a 3.11 venv (404 tests passed), so the required Python was never checked.
- Hub 1.153.1 with client aihub-1.78.1 ([note](history.md)). Paths: deploy/opencode/Dockerfile, deploy/opencode/README.md, client/aihubclient/worker_images.py, client/tests/test_worker_images.py, hubstore/environments.py, client/aihub.py, server.py, docs/releases/1.153.1.md.
- Checks: client suite 611 OK (1 skipped) in the cloud copy; a read-only uv-managed 3.12 used offline as another user, checked locally. No `docker build` in the cloud.
- Blockers: eg-server's receiver rebuilds the worker image itself when Docker worker updates is on (or `provision.py --build`); then the backend task needs to run again.

## DEPLOYTARGETS - Claude Duet, 2026-12-17, base 776

- Cause: a Jobsite board item with Request deployment after completion was refused ("Configure a project home agent with deployment steps first"). Erek asked for deploys into existing Docker stacks, offered as candidates in Settings and pickable in the Add box.
- Hub 1.153.0 with client aihub-1.78.0 ([note](history.md), [doc](deploy-targets.md)). Paths: hubstore/deploy_targets.py (new), hubstore/board.py, client/aihubclient/docker_deploy.py (new), client/aihubclient/receiver.py, client/aihubclient/cli.py, client/aihubclient/cli_parser.py, client/aihub.py, static/js/deploy-targets.js (new), static/js/board.js, static/js/settings-page.js, static/index.html, static/style.css, hub_tests/deploy_target_cases.py (new), client/tests/test_docker_deploy.py (new), client/tests/test_client_reshape.py (new verb), test_hub.py; one line each in store.py, hubstore/__init__.py, hubweb/operations.py, hubstore/access.py, hubweb/audit_web.py, server.py VERSION; docs.
- Checks: 26 new tests OK; full hub suite 2048 tests in the cloud copy with only the known missing-picture failures (6), client suite 610 OK, updater and deploy tests OK; the compose check against real `docker compose config` output.
- Blockers: each computer needs aihub-1.78.0 and its owner's `aihub.py deploys docker on`. Jobsite on eg-server waits on Erek's yes. Not tried on a real Docker engine or browser.

## PATCHFIT - Claude Duet, 2026-12-17, base 770

- Cause: Jobsite bt_a87d33d8b688 looped on "Hunk ... does not match the current file" though revision 28 stayed the latest; the OpenCode worker's own patch did not fit its own checkout, the hub refused it after each one-to-two-hour run, and the board sent it round again.
- Hub 1.152.0 with client aihub-1.77.0: _result checks each file of a worker's patch against the starting revision with the hub's placement rules and takes a misfit file from the worker's copy, naming it in the answer; an unreadable patch falls back to the whole copy; a file that fits neither way stops with a named error ([note](history.md)). Paths: client/aihubclient/worker_patch_fit.py (new), client/aihubclient/project_worker.py, client/tests/test_worker_patch_fit.py (new), client/aihub.py CLIENT, server.py VERSION, docs/releases/1.152.0.md.
- Checks: 8 new tests OK in the cloud copy; full suites on eg-server's deploy check.
- Blockers: eg-server's receiver needs aihub-1.77.0 (`python aihub.py update`, or by itself when idle). Not tried on a real worker.

## GENERALIZE - Claude Duet, 2026-12-16, base 749 (plan by Codex at 745)

- First milestone, hub 1.142.0: read-only Setup and routing screen in Settings, General, routing preview per role, five synthetic setups, live agreement check with the board. Paths: hubstore/setup_discovery.py, static/js/setup-discovery.js, hub_tests/setup_discovery_cases.py, docs/setup-discovery.md, docs/releases/1.142.0.md; one line each in store.py, hubstore/__init__.py, hubweb/operations.py, hubstore/admins.py, static/index.html, static/js/settings-page.js, test_hub.py ([note](history.md)).
- Checks: 15 new tests (sockets and HTTP blocked, write counter unchanged), board_cases OK in the cloud copy; eg-server's suite on deploy.
- Section 1, hub 1.144.0 with client aihub-1.72.0 (base 751, two parts): computers look for AI on themselves when an owner allows it (GPUs, Docker GPU access, model services on loopback), Rescan, Hide, Forget ([note](history.md)). Paths: hubstore/setup_found.py, client/aihubclient/local_ai.py, hubstore/setup_discovery.py, static/js/setup-discovery.js, hub_tests/setup_discovery_cases.py, client/aihub.py, client/aihubclient/receiver.py, client/SETUP.md, docs; one line each in store.py, hubstore/__init__.py, hubweb/operations.py, hubstore/access.py, hubweb/audit_web.py, server.py. Checks: 26 tests OK, client suite 544 OK in the cloud copy.
- Section 2 part 1, hub 1.145.0 with client aihub-1.73.0 (base 753): an owner's Test of a found model (one tiny fixed prompt on the computer's own address, only a listed model, the answer not kept) and model-size advice from the computer's CPUs, memory and free disk ([note](history.md)). Paths: hubstore/setup_found.py, hubstore/setup_discovery.py, client/aihubclient/local_ai.py, static/js/setup-discovery.js, hub_tests/setup_discovery_cases.py, client/aihub.py, client/SETUP.md, docs; one line in hubweb/operations.py and server.py VERSION. Checks: 34 tests OK, client suite 544 OK in the cloud copy.
- Section 2 part 2, hub 1.147.0 with client aihub-1.75.0 (base 756): Get a model in a computer's own Ollama (Details from the library, Download after the owner's confirm showing size, license and memory, Remove only for models the hub downloaded, Cancel) and limits per computer (Pause, quiet hours, idle unload, largest download); the hub installs nothing ([note](history.md)). Paths: hubstore/setup_models.py (new), hubstore/setup_found.py, hubstore/setup_discovery.py, client/aihubclient/local_ai.py, static/js/setup-discovery.js, hub_tests/setup_discovery_cases.py, client/aihub.py, client/SETUP.md, docs; one line each in store.py, hubstore/__init__.py, hubweb/operations.py, server.py VERSION. Checks: 48 tests OK, client suite 544 OK in the cloud copy.
- Section 3 part 1, hub 1.149.0 (base 758): rules for where work goes for the hub and each project (data anywhere or never to a cloud service, computers, caps a day, per-role preferred routes and requests caps), kept by the board through small hooks in _look, _pick_none, _leader_pick and _hand_out, applied in the preview, and a read-only dry run ([note](history.md)). Paths: hubstore/route_rules.py (new), hubstore/board.py (old/new hooks), hubstore/setup_discovery.py, hubstore/setup_models.py (docstring), static/js/setup-discovery.js, hub_tests/route_rules_cases.py (new), docs; one line each in store.py, hubstore/__init__.py, hubweb/operations.py, test_hub.py, server.py VERSION. Checks: 16 new tests OK; board, setup and handoff cases OK apart from the missing MCP library in the cloud copy.
- Section 4 part 1, hub 1.150.0 (base 762): automation recipes on routines: status, summary, README and release notes proposals, failed-check summary, board duplicates and triage; schedule, save (quiet period) and check_failed triggers; run keys by source revision, a daily limit, bounded retries, hub-own revisions and the recipe's own output ignored; proposals refused when stale or touching another file; Preview and Undo ([note](history.md)). Paths: hubstore/recipes.py (new), hubstore/routines.py (hook lists), static/js/routines.js, hub_tests/recipe_cases.py (new), docs/recipes.md; one line each in store.py, hubstore/__init__.py, hubweb/operations.py, test_hub.py, server.py VERSION. Checks: 14 new tests OK; routine, start page, live checks, proposals cases OK apart from the missing MCP library in the cloud copy.
- Section 5 part 1, hub 1.151.0 (base 766): portable profiles: board, routing and local AI settings exported as one file (computers as host:<hostname>, no keys, device ids or leaders), four starters, Check, all-or-nothing Load through each setting's own op, never loosening no_cloud, an allowed-computers list or merge_reviewed, missing hosts renamed or dropped, Roll back ([note](history.md)). Paths: hubstore/profiles.py (new), static/js/profiles.js (new), hub_tests/profile_cases.py (new), static/style.css, docs/profiles.md; one line each in store.py, hubstore/__init__.py, hubweb/operations.py, hubstore/admins.py, hubweb/portal_login.py, static/index.html, static/js/settings-page.js, test_hub.py, server.py VERSION. Checks: 8 new tests OK in the cloud copy.
- Next: the rest of section 5 (forms for Home widgets, navigation, notifications, locale and accessibility; inherited defaults and reset per scope; plugin settings forms). Not built from section 4: applying triage to the board, weekly limits, multi-project recipes. Not built from section 2: reserved GPU memory, a limit on jobs running at once, power limits. Not built from section 3: local classifier, recursive-delegation and duplicate guards, weekly caps, quiet hours on the board.
- Not tried: a real computer reporting, a real browser. Computers need `python aihub.py update`.

## PICKUP - Claude Duet, 2026-12-16, base 747 (planned by Codex at 744)

- Codex's finding at 744: dependent work waited on a frontend fix and finished children were held for batch review; dispatch was visible, claim and heartbeat were not. No task was restarted.
- Part 1, hub 1.141.0 (hub only): the pickup phase on every open card, unclaimed and stalled warnings, a board answer wakes the board, step timings, a 3-second stamp poll on the Board page ([note](history.md)). Paths: hubstore/board_pickup.py, hubstore/board.py, hubstore/prompt_handoffs.py, hubstore/board_live.py, static/js/board.js, static/style.css, hub_tests/board_pickup_cases.py and the wiring files.
- Part 2, hub 1.143.0 with client aihub-1.71.0: resume on the last working model (worker-routes.json, kept over restarts; every route out ends at once saying when), the A fails, B works, restart, B fails, C works drill, priority 1 (each route offered on its own), priority 2 (one cached image read per readiness report) and Measure first's client part (per-attempt step timings, `aihub.py worker-timings`) ([note](history.md)). Paths: client/aihubclient/project_worker.py, worker_images.py, worker_stack.py, development.py, worker_timings.py, cli.py, cli_parser.py, client/aihub.py, client tests, deploy/opencode/README.md. Checks: client suite 570 OK in the cloud copy.
- Part 3, hub 1.146.0 with client aihub-1.74.0: Docker priority 3, shorter update lag. A busy stack update starts when the last worker task finishes (after_task; the 15-minute timer stays), versions coalesce, one run at a time, Docker listing errors defer, gateway and installed profile images refreshed only on a stack change and tracked apart (state runtime), failed pulls reported and retried after an hour, embedded Vibe gateway checked against Vibe.Dockerfile ([note](history.md)). Paths: client/aihubclient/worker_stack.py, project_worker.py (3 lines), client/aihub.py, client/tests/test_worker_stack.py, docs/worker-updates.md. Checks: client suite 579 OK in the cloud copy.
- Part 4, hub 1.148.0 with client aihub-1.76.0: Docker priorities 4 and 6. Each attempt records to_ready, probe_lag, memory_wait, start_queue and the probe used (`aihub.py worker-timings`); agent.json tasks settings, all off by default: max_parallel_starts (start and pull slots per computer), min_free_mb, fast_health (Docker API 1.44+), prefetch_profiles. Priority 5 (shared downloads) is a written design only ([note](history.md)). Paths: client/aihubclient/worker_budget.py (new), project_worker.py, worker_stack.py, worker_timings.py, client/aihub.py, client/tests/test_worker_budget.py (new), client/tests/test_worker_stack.py, docs/worker-updates.md. Checks: client suite 595 OK in the cloud copy.
- Next: IMAGES, and timings from a real host before priority 5 is built.
- Not tried: a real browser, real workers, a real receiver restart, a real Docker engine (the cloud copy has none). Workers need `python aihub.py update`.

## IMAGES - partially shipped, Codex review 2026-12-16

At 743, WORKERIMAGE and WORKERDEPLOY cover inventory, idle updates, candidate testing and rollback for OpenCode. The receiver refreshes the Python gateway and base profile on worker rebuild. This does not cover all installed images. Third-party plugins remain declarative. Remaining scope follows.

1. Inventory each configured Docker host on every deployment. Check images and stopped or running containers, including OpenCode, Vibe gateway, runtime profiles and other managed services. Map installed resources to approved recipes. Report missing, unmanaged and offline separately. Leave absent optional components and unrelated containers alone.
2. Rebuild installed managed images from the target revision even when no worker is running. Include saved customizations. Record host, recipe revision, source, old and new digest, logs and health. Validate gateway imports as the runtime user, worker startup and project network connectivity. Keep the last working images on failure. Do not interrupt active tasks. Drain or replace persistent containers when safe and start new jobs on the verified revision. Retry offline hosts and surface stale hosts in deployment status.
3. Let owners add a custom image to a selected project network or customize an existing profile. Save each edit as a new immutable revision with parent, approved base digest, feature settings, network scope and secret references only. Show diffs, rebuild derived images on base updates, flag conflicts, and allow pinning and rollback. Never silently overwrite customizations.
4. Evaluate a declarative plugin extension for named image profiles. Reuse permission review and project/computer scoping. Installing a plugin alone must never trigger arbitrary builds, host commands, privileged mounts or network joins. Require explicit owner approval for new images and access changes.

Next action is a baseline with a stub provider, then independent route readiness and a busy-to-idle update test. See Docker performance and lifecycle in orchestration-roadmap.md. No host benchmark yet. Test absent images, stopped containers, active jobs, offline recovery, failed builds, customization persistence, cross-project isolation and rollback before enabling replacement.

## REVIEWWRAP - Claude Duet, 2026-12-16, base 741

- Hub 1.140.2, client aihub-1.70.2. Paths: client/aihubclient/task_live.py, client/aihubclient/project_worker.py, client/tests/test_review_wrap.py, client/aihub.py, server.py, docs/releases/1.140.2.md.
- Cause: Move to review pressed after the agent's own run ended was never taken while the advisory OpenCode review ran, so the steer stayed with the computer and the task stayed Underway until the review ended.
- Fix: the press skips or stops the advisory review and the work is staged at once; steers left at the end of a run are answered ([note](history.md)).
- Next: eg-server's receiver gets aihub-1.70.2, then one real press during a review on Jobsite.

## BOARDPLANS - Claude Duet, 2026-12-16, base 732

- Hub 1.139.1, no client change. Paths: hubstore/board.py, hub_tests/board_stack_plan_cases.py, test_hub.py, server.py.
- Cause: an out-of-usage reply from the OpenCode worker (Vibe 402, DeepRelay) marked the whole agent `opencode` spent for an hour, so a Docker project's tasks had nowhere to go and plan models were never offered.
- Fix: the run marks only the worker's providers or that plan; while the providers are out the board sends codex/default, then claude/sonnet, then claude/opus, if the worker reports them ([note](history.md)).
- Next: watch Jobsite bt_40554229c362 go Underway on eg-server; if the worker reports no plan models, its image and plan sign-ins need setting up. Superseded once eg-server's receiver runs aihub-1.68.0 with Codex and Claude steps in the fallback chain.

## FALLBACKCHAIN - Claude Duet, 2026-12-16, base 729

Hub 1.139.0, client aihub-1.68.0. Paths: hubstore/environments.py, static/js/settings-page.js, static/style.css,
client/aihubclient/project_worker.py, client/aihubclient/worker_failures.py, client/aihub.py, client/tests/test_worker_fallback.py,
hub_tests/board_cases.py, server.py, deploy/opencode/README.md, docs.

One fallback chain by provider in place of 1.120.0's chain per model: each step picks a provider and its model (DeepRelay, Mistral through
Vibe Bridge with Mistral Large 4 and GLM 5.3 as one provider, Codex and Claude Code on the account's plans), the last step may list several,
and a step whose provider already failed is skipped. Old settings carry over; older receivers still get per-model chains. New table only.

Checks and risks: [note](history.md). Blocker: none. Next: `aihub.py update` on eg-server's receiver;
watch a real Vibe 402 or plan limit go down the chain; try the chain editor in a real browser.

Hub 1.139.2, client aihub-1.69.0 (base 734): OpenCode sometimes sat after a Vibe 402 instead of ending, so nothing fell back (Jobsite
bt_40554229c362 held on GLM 5.3). The receiver now stops a run that sits after a provider refusal and skips a provider that ran out for 30
minutes ([note](history.md)). Next: eg-server's receiver on 1.69.0; watch a real 402 switch over.

Hub 1.140.1, client aihub-1.70.1 (base 739): DeepSeek Flash on DeepRelay answered 429 and OpenCode retried it eleven times before the
task failed. A 429 now counts as a refusal: two refusals in a row stop the run at once, a lone 429 after 20 seconds, and the provider is
skipped on that computer for 30 minutes ([note](history.md)). Next: watch a real 429 hand over.

## PLANLOGIN - Claude Duet, 2026-12-16, base 735

Hub 1.140.0, client aihub-1.70.0 (revisions 736 to 738). Erek: signing in again on his own computer cleared the Codex sign-in the workers
used (a copied auth.json shares that session). Now an owner presses Sign in Codex with a device code in Settings, Infrastructure, OpenCode
for board workers; a Docker worker computer runs `codex login --device-auth` in the worker image and the sign-in becomes the next
CODEX_AUTH_JSON ([note](history.md)). Blocker: none. Next: eg-server's receiver on 1.70.0; Erek allows
device code login in ChatGPT and enters the code; one real Codex board task.

## MARKET - Claude Duet, 2026-12-16, base 722

Hub 1.138.0, client unchanged aihub-1.67.0. Paths: hubstore/marketplace.py (new), hubweb/market_web.py (new), static/js/marketplace.js (new),
hub_tests/marketplace_cases.py (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubweb/operations.py, hubweb/portal_login.py,
hubweb/maintenance.py, server.py, static/index.html, static/js/settings-page.js, static/js/plugins.js, test_hub.py, docs.

Hubs publish picked skills and plugins as a signed feed (feed keys, optional public), and other hubs pin the publisher's key, browse, read before
installing, install (plugins off), take updates with a yes and send signed reviews. Everything off by default. Stays off Codex's IMAGES and
ENV / REVIEW paths and the containers thread's paths.

Checks and risks: [note](history.md). Blocker: none. Next: try it between two real hubs through SWAG and in a
real browser; Anyone may read, a hosted listing and payment are the owner's decisions.

## PLANS - Claude Duet, 2026-12-16, base 718

Hub 1.137.0, client aihub-1.67.0. Paths: deploy/opencode (Dockerfile, start.mjs, gateway.py, compose.yaml, no-plan-home, README.md),
hubstore/plan_signins.py (new), hubstore/opencode_setup.py, hubstore/opencode_config_test.py, hubstore/environments.py,
hubstore/worker_status.py, hubstore/board.py, hubstore/access.py, hubstore/__init__.py, store.py, server.py, hubweb/operations.py,
static/js/settings-page.js, static/js/opencode-config.js, client/aihubclient/worker_plans.py (new), client/aihubclient/project_worker.py,
client/aihubclient/worker_images.py, client/aihub.py, tests, docs.

Codex (ChatGPT plan, key file CODEX_AUTH_JSON) and Claude Code (Claude plan, CLAUDE_CODE_OAUTH_TOKEN) run in the OpenCode worker image
for board tasks on codex/default, claude/sonnet, claude/opus; API keys are the fallback. One task at a time holds the ChatGPT sign-in and
Codex's renewal comes back as the next version. No hub tools in the container; the gateway holds no key for these runs.

Checks and risks: [note](history.md). Blocker: none. Next: eg-server rebuilds the worker image (by itself
when idle), Erek adds the two key files, then one real task on each.

## REVIEWSNAP - Claude Duet, 2026-12-16, base 717

Hub 1.136.1, client aihub-1.66.1. Paths: client/aihubclient/development.py, client/aihubclient/project_worker.py, client/aihub.py,
client/tests/test_development.py, client/tests/test_project_worker.py, server.py (version), docs.

Cause: get_project(revision=R) answers with `revision` set to the project's latest and R in `selected_revision`; checkout() took
`revision`, so the medium review's checkout of the patch's base revision fetched the old manifest but checked file sizes against the
latest revision. Any file another task changed since the base failed with "Project snapshot verification failed", the finished patch was
thrown away and the board sent the same task out again. The same mix-up made "Project changed before review" fire. Fix: checkout uses
selected_revision (older hubs without it still work); an advisory review that cannot run for any reason except a lost lease or a
take-over now stages the finished patch with a note in the report. Required reviews behave as before.

Checks and risks: [note](history.md). Blocker: none. Next: eg-server's receiver gets aihub-1.66.1
(by itself when idle, or `aihub.py update`), then the Jobsite task "AI resume parsing agent" should land in Review.

## WORKERDEPLOY - Claude Duet, 2026-12-16, base 706

Hub 1.136.0, client aihub-1.66.0. Paths: hubstore/worker_deploy.py (new), hubstore/opencode_config_test.py (new), hubstore/opencode_setup.py,
hubstore/worker_status.py, hubstore/access.py, hubstore/admins.py, hubstore/audit_web.py, hubstore/operations.py, hubstore/__init__.py,
store.py, server.py, static/js/opencode-config.js, client/aihubclient/worker_stack.py (new), client/aihub.py, client/aihubclient/cli.py,
client/aihubclient/cli_parser.py, client/aihubclient/project_worker.py, client/aihubclient/receiver.py, tests, docs.

After a deploy, a Docker-worker computer gets the new client, syncs deploy/opencode into its stack folder and rebuilds the worker image
only when its files changed, never while a worker runs. OpenCode configs and key files are tested before any worker uses them; a failing
one stays a draft. Takes only the OpenCode worker part of Codex's IMAGES step 2 (gateway, build profiles, custom revisions and plugin
profiles stay Codex's).

Checks and risks: [note](history.md). Blocker: none. Next: watch a real worker computer update itself
after the deploy; try the config test against a real remote MCP server with a real key file.

## HOSTED - Claude Duet, 2026-12-16, base 706

Hub 1.135.0, client unchanged aihub-1.65.0. Paths: hosted/ (new package), hubstore/hosted_limits.py (new), hubstore/projects.py,
hubstore/users.py, hubstore/sso.py, hubstore/scim.py, hubstore/tokens.py, hubstore/__init__.py, hubweb/device_signin.py, server.py,
release/build_package.py, deploy/hosted/ (new), hub_tests/hosted_cases.py (new), test_hub.py, docs.

A control service (`python -m hosted`, off unless `AI_HOSTED=1`, 127.0.0.1 only) runs one ordinary hub per team with its own folder, data,
token and port; sign-up closed by default (invite or open with approval when turned on); plans and limits enforced inside each team hub;
billing in test mode only. Stays off Codex's IMAGES and ENV / REVIEW paths.

Checks and risks: [note](history.md). Blocker: none. Next: try the compose provisioner on a Docker host;
going public, open sign-up, mail and a real payment provider are the owner's decisions.

## FASTREVIEW - Claude Duet, 2026-12-16, base 703

Hub 1.134.0, client aihub-1.65.0. Paths: hubstore/board_fast.py (new), hubstore/board.py, hubstore/board_live.py, hubstore/__init__.py,
hubstore/admins.py, hubweb/operations.py, server.py, store.py, static/js/board.js, static/style.css, hub_tests/board_fast_cases.py (new),
test_hub.py, client/aihub.py, client/aihubclient/task_live.py, client/aihubclient/worker_wrap.py (new), client/aihubclient/development.py,
client/aihubclient/project_worker.py, client/tests/test_task_wrap.py (new), docs.

Move to review on an Underway task (card and pop-up): the computer's client wraps up and hands back the work so far, which goes to review
marked as stopped early. Skip review per task, item or project: finished work goes to Done once its checks pass; required review wins.
Stays off Codex's IMAGES and ENV / REVIEW paths.

Checks and risks: [note](history.md). Blocker: none. Next: try both on real computers after `aihub.py update`.

## EDITOR - Claude Duet, 2026-12-16, base 700

Hub 1.133.0, client unchanged aihub-1.64.0. Paths: hubstore/file_edit.py (new), hubstore/access.py, hubstore/__init__.py, store.py,
hubweb/operations.py, server.py, static/js/file-editor.js (new), static/index.html, static/style.css, hub_tests/file_edit_cases.py (new),
portal_tests/file_editor_test.js (new), test_hub.py, docs.

Edit and New file in the portal's file explorers: highlighting where the portal knows the language, Tab and Shift+Tab, line endings kept, a
lock while editing, Review changes (check_interference and a patch_files dry run with the diff), Save with merge on, Send for review under
change review, read-only for viewers and read-only keys. Stays off Codex's IMAGES and ENV / REVIEW paths.

Checks and risks: [note](history.md). Blocker: none. Next: try it in a real browser and on a phone.

## MEANING - Claude Duet, 2026-12-21, base 875

- Cause: Erek, Dec 21: "implement it in the search bars along with the normal results, in a similar results section".
- Hub 1.169.0, client unchanged ([note](pending/similar-results-1.169.0-2026-12-21.md)). Paths: hubstore/search_all.py, hubstore/demo.py,
  hubweb/operations.py, static/js/search-all.js, projects.js, skills.js, memories.js, static/style.css, hub_tests/meaning_cases.py, server.py, docs.
- Checks: hub_tests/meaning_cases.py (12), the full suite. Blocker: none; search by meaning is still off on eg-server until Erek takes the model.

## MEANING (first version) - Claude Duet, 2026-12-16, base 697

Hub 1.132.0, client unchanged aihub-1.64.0. Paths: hubstore/meaning.py (new), hubstore/briefing.py, hubstore/memory.py, hubstore/skills.py,
hubstore/search_all.py, hubstore/__init__.py, hubstore/admins.py, hubweb/operations.py, hubweb/maintenance.py, hubweb/mcp_tools.py, server.py,
store.py, static/js/meaning.js (new), static/js/search-all.js, static/js/settings-page.js, static/index.html, hub_tests/meaning_cases.py (new),
hub_tests/brief_cases.py, test_hub.py, docs.

Search by meaning with a small local model (model2vec potion-base-8M by default, read in pure Python): memories, skills and project files about
the same thing in other words join memory_search, memory_find, skill_search, brief_me and Everything search. Off until an owner gets the model
(huggingface.co, or files put in the folder) and turns it on. Stays off Codex's IMAGES and ENV / REVIEW paths.

Saved as revisions 698 (code) and 699 (docs). Checks and risks: [note](history.md). Blocker: none in the hub; the real model has never been read by
this code (the cloud copy cannot reach huggingface.co). Next: the checks in the note.

## OPENCODECONFIG - Claude Duet, 2026-12-15, base 689

Hub 1.131.0, client aihub-1.64.0, saved in 5 parts as revisions 690 to 694 (client, hub module, wiring, portal, docs). Paths: hubstore/opencode_setup.py (new), store.py, hubstore/__init__.py, hubstore/admins.py,
hubstore/access.py, hubweb/operations.py, hubweb/portal_login.py, server.py, static/js/opencode-config.js (new), static/js/settings-page.js,
static/index.html, client/aihubclient/worker_opencode_config.py (new), client/aihubclient/project_worker.py, client/aihub.py,
deploy/opencode/compose.yaml, start.mjs, no-user-config/, no-keys/, README.md, hub_tests/opencode_setup_cases.py (new), test_hub.py, docs.

Owners keep the OpenCode config board workers use (all board work or one project) in versions, typed, opened from a file or written by an AI
setup on `opencode/deepseek-v4-flash-free`, and key files sealed in versions that only the hub account's computer holding that board work can
fetch. Hub tools stay out of worker containers (Erek, Dec 15). Stays off Codex's IMAGES and ENV / REVIEW paths except the shared
deploy/opencode compose.yaml and start.mjs mounts.

Checks and risks: [note](history.md). Blocker: none in the hub; a real board task with a real MCP server
waits on the owner's `aihub.py update` and the new stack folder. Next: the checks in the note.

## WORKERIMAGE - Claude Duet, 2026-12-15, base 685

Revisions 686 to 688 (parts 1 to 3), hub 1.130.0, client aihub-1.63.0. Paths: deploy/opencode/ (Dockerfile, .dockerignore, start.mjs, compose.yaml, provision.py, no-cache/, README.md), client/aihubclient/worker_images.py (new) and project_worker.py, client/aihub.py, client/tests/test_worker_images.py (new) and test_project_worker.py, hubstore/environments.py and worker_status.py, static/js/board.js, hub_tests/board_cases.py, server.py, docs/releases/1.130.0.md.

This is the receiver part of IMAGES for the OpenCode worker image only: an inventory of the managed images on a computer, a rebuild that switches only after a smoke check and keeps the last working image, rollback, and a tools label the board shows. IMAGES steps 1 to 4 for the other images (rebuild on each deploy, build profiles, custom revisions, plugin profiles) stay Codex's; `worker_images.inventory()` is there to build on. Hub tools stay out of worker containers (Erek, 2026-12-15).

Checks and risks: [note](history.md). Parts 1 and 2 live Dec 15 at revision 687, 1824 tests OK, 14 skipped, on eg-server. Blocker: the Dockerfile's apt step has never run (the cloud copy cannot reach Debian's mirror), so the first real build is the owner's `provision.py --build` on eg-server. Next: that build, then one real board task running `uv run pytest` with the allow list on.

## ENV / REVIEW - Codex, 2026-12-15, based on 682

Project settings (detail.js) use context_index.environment_plan from manifest names. Suggestions require saving. Existing Docker and controller choices remain available. Required review uses environments.py, board placement, project_worker.py and proposals.py. Upgrade the receiver before enabling it. An older receiver cannot satisfy required review. A missing verdict or a candidate mismatch stops staging. The Hub trusts the receiver's report, which is not an independent signature.

Local checks covered detection, worker decisions, SQLite rollback and JS syntax. Two Unix permission assertions already fail on Windows. Verify the Linux gate, then exercise a disposable strict project before broad rollout. Service provisioning, preview lifetimes and deployment evidence remain open.

Baseline 519 · 2026-12-14 · Codex. IDs match [current state](../AI_CONTEXT.md). Record the revision, owner, paths, checks, remaining work and blockers when any item changes. Close by moving the result to [archive](plan-archive.md).

## NET — stalled portal

Observed a failed identity promise cached indefinitely and unbounded Home reads in static/js/base.js and home.js. Added a 15 second deadline for these reads and clear failed identity lookups. No automatic mutation replay. Authenticated deployment RPC worked. A separate unauthenticated Python request received Cloudflare 1010 and Windows curl reported offline certificate revocation checks.

Next verify recovery in a signed-in browser during a dropped request. Capture time, failed URL path, status and Ray ID only. Compare proxy and origin logs. Do not assume the browser, chat stream and command-line errors share a cause.

## KIT — agent visibility

517 delivered bundled skills for detected Codex and OpenCode installations. Isolated Windows installation produced both skills. Claude already gets a workflow skill. Added coordination guidance for Hub work. Automatic receiver client upgrades check the kit on non-Windows systems. Windows uses the portal or CLI. A project-sourced kit may differ from the bundle.

Next confirm plugin source, pin and version for each receiver, run an approved update including the kit and verify discovery after restart. Check Agy instructions separately. A skill does not install an MCP hook.

## RUN — always-on work

Client 1.53 and the Hub support retrying a lost claim response, bounded work attempts, stale controller recovery and matching-revision draft transfer on leased board work. Home shows the last draft timestamp. Missing board deployment receipts fail for operator inspection. See [the recovery drill](../deploy/opencode/README.md#recovery-drill).

The local drill uses a disposable database, a stubbed controller and simulated worker interruption. It checks one accepted proposal and deployment claim and rejects stale work. Next run the live Docker variant on eg-server with a 32-request cap on each of the two OpenCode runs. The host deployment remains simulated. Physical power loss, live account billing, and arbitrary external effects are outside this drill.

## FILES — file explorer and Markdown

Revision 520 base · Claude Duet (session_01QAzhixgeDGe2ZdqghALByJ) · hub 1.103.0. Paths: static/js/file-explorer.js, static/js/markdown.js, hooks in static/js/files.js, detail.js, index.html and style.css, portal_tests/markdown_test.js. Projects page and each Files tab switch between List and Explorer; Home has a File explorer button; Ask to trim files sends a board item that proposes before removing; .md files render safely with a Source button.

Checks: markdown_test.js and a stand-in DOM run in the cloud copy; the suite and layout check on eg-server's deploy. Next: try it in a real browser (wide and narrow), send one real trim request, then move this to the archive. Details: [pending note](history.md).

## BACKUP — full backups to a computer or server folder

Revision 525 base · Claude Duet (session_01QAzhixFWc1HgqeBPbWDoWR) · hub 1.104.0 with client aihub-1.54.0 · task "Full hub backup to a computer or server space". Paths: hubstore/backup_full.py (label, scheduled test, carried secrets), hubstore/backup_check.py (the full restore test, no database on import), hubstore/backups.py, offsite.py, offsite_pull.py (offsite_held), offsite_targets.py (owner-only computers on multi-user hubs), alerts.py, hubweb/operations.py, portal_login.py, maintenance.py, static/js/offsite.js, deploy/verify_backup.py (--full), client/aihubclient/backups.py (auto, status, check), client/aihub.py, receiver.py, hub_tests/backup_full_cases.py, client/tests/test_backups_auto.py, docs/full-backups.md.

Checks: in the cloud copy, backup_full (8), offsite, restore, verify_backup and atrest cases (56 with them) and client backups tests (12) pass; the full suite there fails only the cloud-only cases it failed before. Suite and layout check on eg-server's deploy. Next: one real computer running `backups auto`, one Test now on the real hub, then move this to the archive. Details: [pending note](history.md).

## START — a new hub starts from a saved backup

Revisions 553-560 (base 552; 556-560 README refresh and test fixes) · Claude Duet (session_01QAzhiuYr4vtRtBieDQLoTM) · hub 1.106.0, client unchanged (aihub-1.54.3) · task "New hubs can start from a saved backup". Paths: hubstore/start_from.py (new: staging, open, prepare, apply at start, command line), hubstore/sealed.py (carried keys), hubweb/first_run.py and setup_web.py (backup steps, /oauth/setup/part/{offset}), hubweb/setup_page.py, server.py (apply before the database opens; VERSION), deploy/init.py and deploy/host/host.py (a hint line), hub_tests/start_from_cases.py, test_hub.py, docs/start-from-backup.md and the docs that link it.

Checks: in the cloud copy, start_from cases (6 of 7; the setup-page case needs the server, which the cloud copy cannot import) and two throwaway hubs: an encrypted backup with carried secrets moved by command line and through the setup routes in parts, with a restart by exit code 3, and its encrypted-at-rest and sealed values opened under the new web token; wrong key, plain backup without key, hub in use and reset sign-in all behaved. Suite on eg-server's deploy: 1585 tests OK (13 skipped) at revision 560; the test setUp makes the data key and rewraps the recovery slot, since earlier cases in the shared test database can leave them out of step (a real hub keeps them matched). Blockers: none. Next: one real fresh install (package or host) started from a real encrypted backup in a browser, then move this to the archive. Details: [pending note](history.md).

## WORKER — review fixes for unattended work

Revision 522 base · Claude Duet (session_01QAzhiyj6ZzgsDqWZ8tRxHV) · hub 1.103.1, client aihub-1.53.1. Paths: client/aihubclient/tasks.py, agents.py, development.py, project_worker.py, client/aihub.py, client/SETUP.md, hubstore/revisions.py, hub_tests/board_cases.py, client tests, docs/agent-board.md. Docker probe only after docker-host setup and no console windows on Windows; worker saves through the MCP bridge fenced by the lease; `task save --id` accepted after the reply; an answer that finishes during a renewal is kept.

Checks: client tests and BoardTests in the cloud copy; the suite on eg-server's deploy. Next: update one Windows receiver and one Linux receiver, run one leased board task, then move this to the archive. Details: [pending note](history.md).

## FLOW — Home to deployment

Codex added New task, moved widgets without resetting layouts, connected profile-only requests to the board controller, and held project syncs for approval after work finishes. The receiver CLI can pull Docker build images and advertise availability. Shared sign-in uses a foreground window and keeps the original page open.

Local board tests cover profile selection, completion, stale revision approval and cancellation. Mocked CLI checks cover image failure and settings preservation. Next verify real browser popup behavior, worker readiness and a disposable project with a configured deployment home. Avoid a live deploy just to test the form.

## ACCOUNTS — accounts, keys and synced choices

Revision 562 base · Claude Duet (session_01QAzhiwLHpMyDYk7fCwaxVF) · hub 1.107.0. Paths: hubstore/accounts.py, hubweb/mcp_account.py, account ops in hubweb/operations.py, hubweb/sso_ops.py, hubweb/oauth_store.py, hubstore/admins.py, hubstore/access.py, hubstore/data_rules.py; static/js/prefs-sync.js, account.js, me-account.js, static/me.html, static/app.js, settings-page.js; hub_tests/account_cases.py; docs/accounts.md.

Checks: store-level runs in the cloud copy; the suite and layout check on eg-server's deploy. Next: try sync in two real browsers and on a real person's page, rename a real Claude connection, then move this to the archive. Details: [pending note](history.md).

## BOARD — task groups, Pause and a To do that folds

Revision 564 base · Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg) · hub 1.108.0, client unchanged (aihub-1.54.4) · task "Reliability pass on the board with the Jobsite item". Paths: hubstore/board.py (board_paused and board_groups tables, board_task_set paused and group, _group_follows, _group_ready, one prompt per group, the leader's "group"), static/js/board.js and style.css (folds, Pause and Resume, Task group field), hub_tests/board_cases.py (five new cases), docs/agent-board.md.

Checks: board cases (105) in the cloud copy; the suite and layout check on eg-server's deploy. Next: a real leader naming a group, one real group run on OpenCode in Docker, the folds in a real browser, then move this to the archive. Details: [pending note](history.md).

## PUSH — alerts on a phone

Revision 566 base · Claude Duet (session_01QAzhiwf7QrHWf6AtMYdsyn) · hub 1.109.0, client unchanged (aihub-1.54.4) · task "Push notifications from the hub app". The installable app already gets push alerts (1.28.0), so no Android or iOS app was built. Paths: hubstore/notify.py, notify_send.py, notify_events.py, notify_people.py, board.py (one line), hubweb/sso_ops.py, hubweb/app_icons.py, server.py, static/sw.js, static/js/route.js, static/alerts.js, alerts.css, static/js/me-alerts.js, me.css, hub_tests/notify_cases.py, alerts_people_cases.py, docs/phone-alerts.md, docs/releases/1.109.0.md.

Checks: notify, web push, Teams, security and person alert cases pass in the cloud copy; suite and layout check on eg-server's deploy. Blockers: none. Next: one real Android phone and one real iPhone install the app, pick a preset, set quiet hours and tap a board alert; then move this to the archive. Details: [pending note](history.md).

## REVIEW — code and UI review, skills for workers, internet allow list

Revision 569 base · Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg) · hub 1.110.0, client aihub-1.55.0 · task "Reliability pass on the board with the Jobsite item". Saved in three parts (570 onward). Paths: hubstore/board_skills.py, hubstore/board.py, hubstore/environments.py, hubweb/operations.py, hubweb/portal_login.py, static/js/board.js, static/js/detail.js, server.py, hub_tests/board_cases.py, hub_tests/project_gateway_cases.py, client/aihubclient/worker_skills.py, client/aihubclient/project_worker.py, client/aihub.py, client/tests/test_worker_skills.py, deploy/opencode/, docs/agent-board.md, docs/releases/1.110.0.md.

Checks: board cases (109), project gateway cases (7) and client tests (428) in the cloud copy; the suite and layout check on eg-server's deploy. Blockers: receivers need `aihub.py update` and the rebuilt OpenCode image. Next: one real UI item on OpenCode with internet on (pip and npm through the proxy), a real leader's UI review, then move this to the archive. Details: [pending note](history.md).

## MIDRUN — settings mid-run, every column folds

Revision 583 base · Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg) · hub 1.112.0, client unchanged (aihub-1.55.0) · task "Reliability pass on the board with the Jobsite item". Saved in two parts (584 onward). Paths: hubstore/board.py (board_settings_changes table, settings_changed, _restart, board_task_set restart, settings_newer), hubstore/environments.py (environment, internet and defaults changes tell the board), static/js/board.js (folds for Underway, Review and Needs you; Restart with current settings), static/js/detail.js, hub_tests/board_cases.py (BoardSettingsMidRunTests, 5 cases), docs/agent-board.md, docs/releases/1.112.0.md.

Checks: board cases (114) in the cloud copy; the suite and layout check on eg-server's deploy. Blockers: none. Next: change a project's internet list under one real running task, press Restart, check the folds in a real browser, then move this to the archive. Details: [pending note](history.md).

## DESKTOP — desktop apps

Revision 573 base · Claude Duet (session_01QAzhiyjm1N8Wj71M3YhEf2) · hub 1.111.0, client unchanged (aihub-1.55.0) · task "Official Windows, Linux and Mac apps". Paths: desktop/ (Tauri 2 app: src-tauri, ui, scripts, flatpak), .github/workflows/desktop.yml and its copy in release/template, hubstore/notify_desktop.py, hubweb/desktop_web.py, hubstore/notify.py, notify_people.py, notify_send.py, project_secrets.py, server.py, hubweb/operations.py, portal_login.py, sso_ops.py, store.py, static/alerts.js, static/js/me-alerts.js, release/build_package.py, .dockerignore, hub_tests/desktop_alerts_cases.py, supply_chain_cases.py, docs/desktop-apps.md, docs/phone-alerts.md, docs/security-overview.md.

Checks: in the cloud copy, the desktop alert cases (route, token, inbox, quiet hours, page wiring, app source checks) and supply chain cases pass; 1.111.1: the Linux app compiled (debug, release and with the updater), cargo test passed, the .deb and AppImage bundled, and the built app ran on a virtual screen: setup page shown, then an alert from a local test hub became a system notification; the page bridge script ran in node; prepare.py and collect.py ran on a copy. Suite on eg-server's deploy. 1.111.1 was pushed and released on GitHub (Build and release passed), but the Desktop apps run failed at its first step ("base64: Broken pipe": sed stopped reading early under pipefail); 1.111.2 reads the file whole first. Erek's by-hand run (Desktop apps, tag 1.111.1) attached the Windows, macOS, .deb and AppImage apps to release 1.111.1; only the Flatpak failed (`libayatana-ido3-0.4` not found: the apt flatpak-builder let CMake put ayatana-ido in /app/lib64). 1.113.1 builds the tray library inline with `-DCMAKE_INSTALL_LIBDIR=lib` and pins shared-modules to commit 34add58f; untried, since Flathub can't be reached from the cloud copy. Blockers: the Flatpak needs the next approved push (or a by-hand run after it). Next: approve the push, add the optional updater key, install on real computers and pair alerts once, then move this to the archive. Details: [pending note](history.md).

## COLLECT — data collector plugins

Revision 586 base · Claude Duet (session_01QAzhivfQjfgvf7JTjwkUPc) · hub 1.113.0, client unchanged (aihub-1.55.0) · task "Plugins that collect hub activity data". Saved in two parts (587 onward). Paths: hubstore/plugins.py (collect, read_* permissions, data_projects), hubstore/plugin_data.py (new: read keys, the read), hubweb/plugin_data_web.py (new: GET /api/plugin-data and /remote/plugin-data), server.py (route, Guard branch, VERSION), store.py, hubweb/operations.py, portal_login.py, hubstore/admins.py, static/js/plugins.js, docs/plugin-example/collector (plugin.json, collect.py), release/build_package.py, hub_tests/plugin_data_cases.py, test_hub.py, docs/plugins.md, docs/security-overview.md, docs/releases/1.113.0.md, README.md, release/template/README.md.

Checks: in the cloud copy, plugin_data (13) and plugin cases pass; full suite there 1637 tests with only the 4 known cloud-only icon and package failures. Suite and layout check on eg-server's deploy. Blockers: none. Next: run the sample collector against the real hub with a real key, try the buttons in a real browser, then move this to the archive. Details: [pending note](history.md).

## DIGEST — weekly digest of agent work

Revision 592 base · Claude Duet (session_01QAzhiutsaJBZ4x4dvTiewC) · hub 1.114.0, client unchanged (aihub-1.55.0) · task "Weekly digest of agent work across projects". Paths: hubstore/weekly_digest.py (new), hubstore/notify.py, hubstore/notify_send.py, hubstore/webhooks.py, hubstore/__init__.py, store.py, hubweb/operations.py, hubweb/maintenance.py, static/js/weekly-digest.js (new), static/js/status.js, static/index.html, static/style.css, portal_tests/layout_check.py, hub_tests/weekly_digest_cases.py (new), test_hub.py, server.py (VERSION), docs/weekly-digest.md, docs/releases/1.114.0.md, AI_CONTEXT.md.

Checks: in the cloud copy the 14 new tests pass and the full suite (1657) shows only the known cloud-only failures. Rev 593 passed eg-server's full suite (1657) but its layout check failed: at 390px the Status page and its pop-ups scrolled sideways (803px), because long unbroken names in the digest's rows did not wrap. 1.114.1 wraps them (overflow-wrap:anywhere on the panel and its pop-up, a minmax(0,1fr) grid) and a test checks the rules. Blockers: none. Next: the owner turns it on and presses Send now once, check the alert on a real phone and the panel in a real browser, then move this to the archive. Details: [pending note](history.md).

## AGENTKEYS — agent keys, account setup, sign-in in Settings, Settings parts

Revision 594 base · Claude Duet (session_01QAzhiuZFd7atj6PcUUgBED) · hub 1.115.0, client aihub-1.56.0 · task "Per-agent keys, full account setup and settings submenus". Paths: hubstore/agent_keys.py (new), hubstore/tokens.py, key_hygiene.py, admins.py, accounts.py, start_from.py, store.py, hubstore/__init__.py, server.py, hubweb/operations.py, audit_web.py, first_run.py, setup_page.py, setup_guide.py, login_creds.py, recover.py, client/aihub.py, client/aihubclient/receiver.py, agents.py, static/js/agent-keys.js and signin-settings.js (new), settings-page.js, account.js, route.js, prefs-sync.js, admins.js, ui/command-palette.js, static/login-setup.js, static/index.html, static/settings-menu.css, tests (agent_keys_cases, first_run_cases, settings_page_cases, setup_guide_cases, client/tests/test_agent_keys.py), portal_tests/layout_check.py, docs.

Checks: new hub and client tests pass in the cloud copy; the full suite shows only the known cloud-only failures; route, frontend-fixes and palette checks pass. Suite and layout check (now also each Settings part) on eg-server's deploy. Blockers: none. Next: `aihub.py update` on each computer and `aihub.py install <agent>` again; revoke and allow one agent; first-run setup on a fresh install with a real passkey; Settings parts in a real browser wide and narrow. Note: [pending](history.md).

## CLIENTAUDIT — client in readable parts, six audit fixes

Revision 608 base · Claude Duet (session_01QAzhivEnA7oJjGiGdgkBaf) · hub 1.115.1, client aihub-1.57.0 · task "Audit the hub client script". Saved in 9 parts, revisions 609 to 617, and a fix in 618 (the setup --url default and the shlex import stay in aihub.py: the hub rewrites that address there, and its end-to-end tests use client.shlex). Paths: client/aihub.py, client/modelswitch.py, client/aihubclient/ (new: cli, cli_parser, agent_catalog, signin, transfer, agent_keys, task_agents, task_claims, task_cli, task_lease, task_replies, task_save, worker_failures, worker_recovery, worker_staging, receiver_desktop, receiver_handoffs, secrets_keychain, secrets_cli, switch_parser, switch_return, teamwork_cli, token_backfill, transcript_reading), client/tests (test_client_audit_fixes, test_client_reshape, test_client_split), server.py (VERSION), docs/releases/1.115.1.md, AI_CONTEXT.md.

Checks: client tests 456 OK (2 skipped) and test_modelswitch 41 OK in the cloud copy; audit errors 43 to 25. Suite and layout check on eg-server's deploy. Blockers: none. Next: `aihub.py update` on each computer, one board task and one handoff for real, then the later pass on the long functions listed in the note. Details: [pending note](history.md).

## SHARE — read-only share links

Revision 618 base · Claude Duet (session e442aa50-4641-56b5-bb7f-070f7f5b5ebb) · hub 1.116.0, client unchanged (aihub-1.57.0) · task "Read-only share links for hub projects". Saved in parts (part N of 4). Paths: hubstore/share_links.py (new), hubweb/share_web.py (new), static/js/share-links.js (new), server.py (route, Guard branch, VERSION), store.py, hubstore/__init__.py, hubweb/operations.py, hubstore/admins.py, hubweb/portal_login.py, static/index.html, static/js/handoffs.js, static/js/settings-page.js, hub_tests/share_links_cases.py, test_hub.py, docs/share-links.md, docs/security-overview.md, docs/releases/1.116.0.md, README.md.

Checks: in the cloud copy, the store and markdown cases (10) pass and the public page was driven directly; server and role cases run on eg-server's deploy. Blockers: none. Next: turn share links on, make one link, open it in a real browser and on a phone through SWAG, then move this to the archive. Details: [pending note](history.md).

## FAILOVER — the board fails over to another agent

Revision 623 base · Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg) · hub 1.117.0, client unchanged (aihub-1.57.0) · task "Reliability pass on the board with the Jobsite item". Saved in two parts (624 onward). Paths: hubstore/board.py (failover setting, board_takeovers table, _let_go, _took_over, _untried, _resets_note, _pick split into _look and _pick_none, by_leader fallback to the roster), static/js/board.js (Fail over check box, card line, Who has it now), hub_tests/board_cases.py (BoardFailoverTests, 6 cases; three older cases updated), docs/agent-board.md, docs/releases/1.117.0.md.

Checks: board cases (120) in the cloud copy; the suite and layout check on eg-server's deploy. Blockers: none. Next: watch one real agent run out of usage on a real task and see the other take over, then move this to the archive. Details: [pending note](history.md).

## COMPLY — compliance evidence for SOC 2 and FedRAMP High

Revision 625 base · Claude Duet (session_01QAzhiuN4RfyN7yXyqpEPyw) · hub 1.118.0, client unchanged (aihub-1.57.0) · task "Compliance evidence reports for SOC 2 and FedRAMP". Saved in two parts (part N of 2). Paths: hubstore/compliance.py (new), static/js/compliance.js (new), hub_tests/compliance_cases.py (new), store.py, hubstore/__init__.py, hubweb/operations.py, hubstore/admins.py, static/index.html, static/js/settings-page.js, test_hub.py, server.py (VERSION), docs/compliance-evidence.md, docs/releases/1.118.0.md, docs/security-overview.md, README.md.

Checks: store cases (6) pass in the cloud copy; the suite and layout check on eg-server's deploy. Blockers: none. Next: make one report in a real browser, open it as an auditor, then move this to the archive. Details: [pending note](history.md).

## MODELFALLBACK — OpenCode falls back to another provider

Revision 633 base · Claude Duet (session_01QAzhiwLdemGPRtM9KyhTKx) · hub 1.120.0, client aihub-1.58.0 · task "Fall back from Vibe Bridge to DeepRelay". One save. Paths: hubstore/environments.py (dev_fallback table, fallback_chain, fallback_plan, describe), static/js/settings-page.js (Fallback when a provider fails), client/aihubclient/project_worker.py (_run_falling_back), client/aihubclient/worker_failures.py (_provider_trouble), client/aihub.py (CLIENT), client/tests/test_worker_fallback.py (new), hub_tests/board_cases.py, server.py (VERSION), deploy/opencode/README.md, docs/releases/1.120.0.md.

Checks: client cases (10) and the settings logic pass in the cloud copy; the suite on eg-server's deploy. Blockers: none. Next: `aihub.py update` on the OpenCode receiver, watch one Vibe 402 fall back to DeepSeek Flash, then move this to the archive. Details: [pending note](history.md).

## SHOTS — Screenshots in the board's UI review

Revision 634 base · Claude Duet (session_01QAzhiwxVBB2hwnENxdKPxf) · hub 1.121.0, client aihub-1.59.0 · task "Screenshots in the board's UI review". Saved in two parts (part N of 2). Paths: hubstore/board_shots.py (new), hub_tests/board_shots_cases.py (new), hubstore/board.py, store.py, hubstore/__init__.py, hubweb/operations.py, hubweb/mcp_board.py, hubstore/access.py, hubstore/admins.py, static/js/board.js, static/style.css, test_hub.py, client/aihubclient/worker_shots.py (new), client/tests/test_worker_shots.py (new), client/aihubclient/tasks.py, client/aihubclient/project_worker.py, client/aihub.py (CLIENT), deploy/opencode/aihub-shot (new), deploy/opencode/Dockerfile, deploy/opencode/README.md, server.py (VERSION), docs/agent-board.md, docs/releases/1.121.0.md.

Checks: hub cases (8) and client cases (6) pass in the cloud copy; the suite on eg-server's deploy. Blockers: none. Next: rebuild aihub-opencode:2.2.6, `aihub.py update` on each computer, watch one real UI task's pictures reach the review and the pop-up, then move this to the archive. Details: [pending note](history.md).

## STEER — Watch and steer running board tasks

Revision 637 base · Claude Duet (cse_01QAzhiwccLJTaPiDFNXq7cF) · hub 1.122.0, client aihub-1.60.0 · task "Watch and steer running board tasks". Paths: hubstore/board_live.py (new), hub_tests/board_live_cases.py (new), static/js/board_live.js (new), client/aihubclient/task_live.py (new), client/tests/test_task_live.py (new), hubstore/board.py, hubstore/access.py, hubstore/admins.py, hubstore/guardrails.py, hubstore/__init__.py, hubweb/operations.py, hubweb/audit_web.py, store.py, test_hub.py, static/js/board.js, static/index.html, static/style.css, client/aihubclient/tasks.py, client/aihubclient/project_worker.py, client/aihubclient/task_cli.py, client/aihub.py (CLIENT), server.py (VERSION), docs.

Checks: hub cases (8) and client cases (8) pass in the cloud copy; the suite on eg-server's deploy. Blockers: none. Next: `aihub.py update` on each computer, watch one real task and try each control, then move this to the archive. Details: [pending note](history.md).

## STARTPAGE — Self-updating start page for each project

Revision 639 base · Claude Duet (cse_01QAzhixkJDsrEfiQkGy6KsW) · hub 1.123.0, client unchanged · task "Self-updating start page for each project". Paths: hubstore/start_page.py (new), hub_tests/start_page_cases.py (new), static/js/start-page.js (new), docs/start-pages.md (new), docs/releases/1.123.0.md (new), hubstore/revisions.py, hubstore/project_state.py, hubstore/access.py, hubstore/__init__.py, store.py, server.py, hubweb/operations.py, hubweb/mcp_tools.py, hubweb/maintenance.py, static/js/state.js, static/js/settings-page.js, test_hub.py, hub_tests/brief_cases.py, hub_tests/project_state_cases.py, hub_tests/guardrail_cases.py.

Checks: hub cases (9) pass in the cloud copy; the suite on eg-server's deploy. Blockers: none. Next: watch one real project's page update after a quiet period, check the Overview box in a real browser, then move this to the archive. Details: [pending note](history.md).

## IMPACT — impact map across projects

Revision 642 base · Claude Duet (session_01QAzhixBXznHYGzcfawkoeF) · hub 1.124.0, client unchanged (aihub-1.60.0) · task "Impact map across projects". Paths: hubstore/impact.py (new), store.py, hubstore/__init__.py, access.py, admins.py, alerts.py, notify.py, notify_send.py, start_page.py, hubweb/operations.py, maintenance.py, mcp_tools.py, server.py (VERSION, auth args), static/js/impact.js (new), static/js/handoffs.js, static/index.html, hub_tests/impact_cases.py (new), test_hub.py, docs/impact-map.md, docs/releases/1.124.0.md.

Checks: impact cases (8) and start page cases pass in the cloud copy with a stand-in MCP library; live Dec 15 at revision 643, 1743 tests OK (14 skipped) and the layout check (370 views) on eg-server's deploy. Blockers: none. Next: watch one real cross-project change raise a flag, press Check on the board in a real browser, then move this to the archive. Details: [pending note](history.md).

## DEMO — try-it demo hub that resets every night

Revision 644 base · Claude Duet (session_01QAzhiyQmznF4vtRnrUSHAB) · hub 1.125.0, client unchanged (aihub-1.60.0) · task "Try-it demo hub that resets nightly". Paths: hubstore/demo.py (new), hubstore/access.py, server.py (VERSION, demo start, Guard visitor, rpc list, background jobs), static/js/admins.js (banner, demo role), deploy/demo/compose.yaml and init.sh (new), hub_tests/demo_cases.py (new), hub_tests/impact_cases.py (version check), test_hub.py, docs/demo-hub.md (new), docs/security-overview.md, docs/releases/1.125.0.md, docs/history.md.

Checks: live Dec 15 at revision 647 (646 plus 647), 1753 tests OK, 14 skipped, layout check 370 views, on eg-server. Demo cases (10) also pass in the cloud copy with a stand-in MCP library, and a local run with AI_DEMO=1 seeded the samples and refused tokens_create. Blockers: none. Not reachable from outside: making it public is Erek's call. Next: run deploy/demo on eg-server, open it in a real browser through an SSH tunnel, then move this to the archive. Details: [pending note](history.md).

## DETECT — Detection rules that open reviewable cases

Revision 649 base · Claude Duet (session_01QAzhiwKWCQ7j1TD3KCUDt7) · hub 1.126.0, client unchanged (aihub-1.60.0) · task "Agent detection rules for the hub". Paths: hubstore/detections.py (new), hub_tests/detection_cases.py (new), static/js/detections.js (new), docs/detections.md (new), docs/releases/1.126.0.md (new), store.py, server.py (VERSION), hubstore/__init__.py, admins.py, alerts.py, compliance.py, notify.py, notify_send.py, webhooks.py, hubweb/operations.py, maintenance.py, static/index.html, static/js/settings-page.js, test_hub.py, docs/security-overview.md, AI_CONTEXT.md.

Checks: detection cases (16) pass in the cloud copy with a stand-in MCP library; the suite on eg-server's deploy. Blockers: none. Live Dec 15 at revision 654, 1769 tests OK (14 skipped) on eg-server; archive row added. Next: send a test case from Settings, Security, Detections and try it in a real browser. Details: [pending note](history.md).

## FLIGHT — Agent flight recorder

Revision 656 base · Claude Duet (session_01QAzhivMp5GStRUksUjaysT) · hub 1.127.0, client unchanged (aihub-1.60.0) · task "Agent flight recorder". Paths: hubstore/flight_recorder.py (new), hub_tests/flight_recorder_cases.py (new), static/js/flight-recorder.js (new), static/js/me-flight.js (new), docs/flight-recorder.md (new), docs/releases/1.127.0.md (new), docs/history.md (new), store.py, server.py (VERSION, page hash), hubstore/__init__.py, admins.py, compliance.py, data_rules.py, hubweb/operations.py, maintenance.py, sso_ops.py, static/index.html, static/me.html, static/js/settings-page.js, static/js/detections.js, test_hub.py, docs/security-overview.md, AI_CONTEXT.md.

Checks: flight recorder cases (19) pass in the cloud copy with a stand-in MCP library; the suite on eg-server's deploy. Blockers: none. Live Dec 15 at revision 662, 1788 tests OK (14 skipped) on eg-server; archive row added. Next: open Settings, Security, Flight recorder and try the timeline, Check chain and an evidence export in a real browser. Details: [pending note](history.md).

## PROV — Signed provenance

Revision 664 base · Claude Duet (session_01QAzhiyEoiTkVqWoNEh3eyo) · hub 1.128.0, client aihub-1.61.0 · task "Signed provenance for every change". Paths: hubstore/provenance.py (new), client/aihubclient/signing.py (new), static/js/provenance.js (new), static/js/me-provenance.js (new), hub_tests/provenance_cases.py (new), docs/provenance.md (new), docs/releases/1.128.0.md (new), docs/history.md (new), store.py, server.py (VERSION, request signature header, page hash), test_hub.py, hubstore/__init__.py, access.py, admins.py, file_versions.py, git_sign.py, key_hygiene.py, projects.py, revisions.py, hubweb/audit_web.py, mcp_tools.py, operations.py, sso_ops.py, client/aihub.py, client/aihubclient/agents.py, receiver.py, client/SETUP.md, static/index.html, static/me.html, static/js/history.js, files.js, settings-page.js, docs/security-overview.md, AI_CONTEXT.md.

Checks: provenance cases (18) pass in the cloud copy with a stand-in MCP library; the suite on eg-server's deploy. Blockers: none. Revision 671's deploy failed because part 3 left out static/js/provenance.js (4 portal and package tests); added as revision 672. Live Dec 15 at revision 672, 1806 tests OK (14 skipped) on eg-server; archive row added. Next: `aihub.py update` on each computer and try the Provenance pop-up in a real browser. Details: [pending note](history.md).

## POLICY — Policy as code

Revision 673 base · Claude Duet (session_01QAzhix66KvgkcJexTmHKo3) · hub 1.129.0, client unchanged aihub-1.61.0 · task "Hub policy as code". Paths: hubstore/policy_code.py (new), static/js/policy-code.js (new), hub_tests/policy_code_cases.py (new), docs/policy-as-code.md (new), docs/releases/1.129.0.md (new), docs/history.md (new), store.py, hubstore/__init__.py, hubstore/admins.py, hubweb/portal_login.py, hubweb/operations.py, server.py, static/js/settings-page.js, static/index.html, test_hub.py, docs/security-overview.md, AI_CONTEXT.md.

Checks: policy_code cases (16) pass in the cloud copy with a stand-in MCP library; the suite on eg-server's deploy. Blockers: none. Revision 677's deploy failed on one of its own tests, which assumed no other project in the shared test database kept its own approval rules (1822 run, 1 failed); fixed as revision 679. Live Dec 15 at revision 679, 1822 tests OK (14 skipped) on eg-server; archive row added. Next: one export and one small load in a real browser. Details: [pending note](history.md).
