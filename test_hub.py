"""AI Hub test suite. Run: python -m unittest discover -s . -p test_hub.py   (what the deploy gate runs)

The tests live in hub_tests/, one module per area. This file imports every test class into its own namespace, which is
where unittest looks, so the one -p test_hub.py pattern still finds them all. hub_tests.fixtures comes first: it points
AI_DATA, the client config and the web token at a temporary folder before anything imports the store.
"""
import unittest

from hub_tests.fixtures import *  # noqa: F401,F403
from hub_tests.store_cases import *  # noqa: F401,F403
from hub_tests.server_cases import *  # noqa: F401,F403
from hub_tests.end_to_end_cases import *  # noqa: F401,F403
from hub_tests.device_cases import *  # noqa: F401,F403
from hub_tests.skill_fixtures import *  # noqa: F401,F403
from hub_tests.skill_cases import *  # noqa: F401,F403
from hub_tests.skill_tag_cases import *  # noqa: F401,F403
from hub_tests.skill_import_cases import *  # noqa: F401,F403
from hub_tests.history_cases import *  # noqa: F401,F403
from hub_tests.lifecycle_cases import *  # noqa: F401,F403
from hub_tests.handoff_cases import *  # noqa: F401,F403
from hub_tests.server_feature_cases import *  # noqa: F401,F403
from hub_tests.access_cases import *  # noqa: F401,F403
from hub_tests.sync_cases import *  # noqa: F401,F403
from hub_tests.ops_cases import *  # noqa: F401,F403
from hub_tests.storage_cases import *  # noqa: F401,F403
from hub_tests.memory_cases import *  # noqa: F401,F403
from hub_tests.portal_cases import *  # noqa: F401,F403
from hub_tests.oauth_cases import *  # noqa: F401,F403
from hub_tests.first_run_cases import *  # noqa: F401,F403
from hub_tests.look_cases import *  # noqa: F401,F403
from hub_tests.package_cases import *  # noqa: F401,F403
from hub_tests.icon_cases import *  # noqa: F401,F403
from hub_tests.agent_status_cases import *  # noqa: F401,F403
from hub_tests.device_signin_cases import *  # noqa: F401,F403
from hub_tests.device_signin_client_cases import *  # noqa: F401,F403
from hub_tests.host_cases import *  # noqa: F401,F403
from hub_tests.setup_cases import *  # noqa: F401,F403
from hub_tests.prompt_handoff_cases import *  # noqa: F401,F403
from hub_tests.patch_cases import *  # noqa: F401,F403
from hub_tests.deploy_cases import *  # noqa: F401,F403
from hub_tests.brief_cases import *  # noqa: F401,F403
from hub_tests.policy_cases import *  # noqa: F401,F403
from hub_tests.sending_rules_cases import *  # noqa: F401,F403
from hub_tests.task_inbox_cases import *  # noqa: F401,F403
from hub_tests.skill_sync_cases import *  # noqa: F401,F403
from hub_tests.project_state_cases import *  # noqa: F401,F403
from hub_tests.identity_cases import *  # noqa: F401,F403
from hub_tests.branding_cases import *  # noqa: F401,F403
from hub_tests.routine_cases import *  # noqa: F401,F403
from hub_tests.offsite_cases import *  # noqa: F401,F403
from hub_tests.backup_full_cases import *  # noqa: F401,F403   (1.104.0: full backups)
from hub_tests.start_from_cases import *  # noqa: F401,F403   (1.106.0: a new hub starts from a saved backup)
from hub_tests.atrest_cases import *  # noqa: F401,F403
from hub_tests.settings_page_cases import *  # noqa: F401,F403
from hub_tests.notify_cases import *  # noqa: F401,F403
from hub_tests.teamwork_versions_cases import *  # noqa: F401,F403
from hub_tests.teamwork_locks_cases import *  # noqa: F401,F403
from hub_tests.teamwork_scratch_cases import *  # noqa: F401,F403
from hub_tests.teamwork_users_cases import *  # noqa: F401,F403
from hub_tests.teamwork_together_cases import *  # noqa: F401,F403
from hub_tests.search_all_cases import *  # noqa: F401,F403
from hub_tests.usage_days_cases import *  # noqa: F401,F403
from hub_tests.diff_view_cases import *  # noqa: F401,F403
from hub_tests.removal_guard_cases import *  # noqa: F401,F403
from hub_tests.memory_tidy_cases import *  # noqa: F401,F403
from hub_tests.security_audit_cases import *  # noqa: F401,F403
from hub_tests.blob_delta_cases import *  # noqa: F401,F403
from hub_tests.audit_trail_cases import *  # noqa: F401,F403
from hub_tests.audit_problems_cases import *  # noqa: F401,F403
from hub_tests.secret_check_cases import *  # noqa: F401,F403
from hub_tests.planted_cases import *  # noqa: F401,F403
from hub_tests.guardrail_cases import *  # noqa: F401,F403
from hub_tests.approvals_cases import *  # noqa: F401,F403
from hub_tests.sso_cases import *  # noqa: F401,F403
from hub_tests.invite_cases import *  # noqa: F401,F403
from hub_tests.sso_owner_cases import *  # noqa: F401,F403
from hub_tests.admins_cases import *  # noqa: F401,F403
from hub_tests.groups_cases import *  # noqa: F401,F403
from hub_tests.scim_cases import *  # noqa: F401,F403
from hub_tests.updates_cases import *  # noqa: F401,F403
from hub_tests.updater_cases import *  # noqa: F401,F403
from hub_tests.alerts_people_cases import *  # noqa: F401,F403
from hub_tests.key_hygiene_cases import *  # noqa: F401,F403
from hub_tests.signin_rules_cases import *  # noqa: F401,F403
from hub_tests.content_review_cases import *  # noqa: F401,F403
from hub_tests.usage_cost_cases import *  # noqa: F401,F403
from hub_tests.retention_cases import *  # noqa: F401,F403
from hub_tests.restore_cases import *  # noqa: F401,F403
from hub_tests.supply_chain_cases import *  # noqa: F401,F403
from hub_tests.teamwork_trial_cases import *  # noqa: F401,F403
from hub_tests.chat_webhooks_cases import *  # noqa: F401,F403
from hub_tests.p0_auth_cases import *  # noqa: F401,F403
from hub_tests.p0_store_cases import *  # noqa: F401,F403
from hub_tests.p1_auth_cases import *  # noqa: F401,F403
from hub_tests.p1_store_cases import *  # noqa: F401,F403
from hub_tests.perf_cases import *  # noqa: F401,F403
from hub_tests.backfill_cases import *  # noqa: F401,F403
from hub_tests.git_link_cases import *  # noqa: F401,F403
from hub_tests.git_stage_cases import *  # noqa: F401,F403   # 1.86.0: branch mode and signed commits
from hub_tests.review_fixes_cases import *  # noqa: F401,F403
from hub_tests.project_gateway_cases import ProjectGatewayTests
from hub_tests.worker_status_cases import WorkerStatusTests
from hub_tests.context_index_cases import ContextIndexTests
from hub_tests.preflight_cases import PreflightTests
from hub_tests.verify_backup_cases import VerifyBackupTests
from hub_tests.board_cases import *  # noqa: F401,F403
from hub_tests.board_completed_cases import *  # noqa: F401,F403
from hub_tests.board_tools_cases import *  # noqa: F401,F403
from hub_tests.board_folders_cases import *  # noqa: F401,F403
from hub_tests.readme_refresh_cases import *  # noqa: F401,F403
from hub_tests.readme_condense_cases import *  # noqa: F401,F403
from hub_tests.deps_cases import *  # noqa: F401,F403
from hub_tests.admin_api_cases import *  # noqa: F401,F403
from hub_tests.tracker_cases import *  # noqa: F401,F403
from hub_tests.postgres_cases import *  # noqa: F401,F403  (1.67.0: PostgreSQL storage and the standby hub; server cases skip without PostgreSQL)
from hub_tests.team_pg_cases import *  # noqa: F401,F403  (1.329.0: the same calls on both databases, NUL in a text, a sum over a condition)
from hub_tests.restore_file_cases import *  # noqa: F401,F403  (1.68.0: restore one file from the restore preview)
from hub_tests.terminal_teamwork_cases import *  # noqa: F401,F403  (1.69.0: aihub.py lock, unlock, locks and scratchpad)
from hub_tests.conversations_cases import *  # noqa: F401,F403  (1.70.0: which conversation each computer carries on next, Start fresh)
from hub_tests.conversation_carry_cases import *  # noqa: F401,F403  (conversation carrying with handoffs, off by default)
from hub_tests.usage_alerts_cases import *  # noqa: F401,F403  (1.71.0: usage alerts and a person filter)
from hub_tests.allow_links_cases import *  # noqa: F401,F403  (1.72.0: allow from the alert)
from hub_tests.removal_guard_bulk_cases import *  # noqa: F401,F403  (1.75.0: the removal guard for several projects)
from hub_tests.memory_check_cases import *  # noqa: F401,F403  (1.80.0: the weekly memory check)
from hub_tests.weekly_digest_cases import *  # noqa: F401,F403  (1.114.0: the weekly digest of agent work)
from hub_tests.glass_cases import *  # noqa: F401,F403  (1.77.0: see-through panels)
from hub_tests.approvals_widget_cases import *  # noqa: F401,F403  (1.82.0: approvals on the Projects front page)
from hub_tests.neutral_source_cases import *  # noqa: F401,F403  (1.85.0: a new install names no other installation)
from hub_tests.widget_cases import *  # noqa: F401,F403  (1.92.0: the widget section and builder)
from hub_tests.widget_ready_cases import *  # noqa: F401,F403  (hub 1.240.0: ready-made widgets, limits on a number, copies, cost and tokens, and what a press opens)
from hub_tests.board_table_cases import *  # noqa: F401,F403  (hub 1.244.0: the board as a table)
from hub_tests.widget_pages_cases import *  # noqa: F401,F403  (hub 1.244.0: pages of widgets, and widgets on a project)
from hub_tests.prompt_blanks_cases import *  # noqa: F401,F403  (hub 1.244.0: prompts with blanks, and task templates)
from hub_tests.proposals_cases import *  # noqa: F401,F403  (1.93.0: proposed changes wait for review)
from hub_tests.setup_guide_cases import *  # noqa: F401,F403  (1.94.0: the setup guide a fresh hub offers)
from hub_tests.live_checks_cases import *  # noqa: F401,F403  (1.95.0: checks before a save goes live)
from hub_tests.clashes_cases import *  # noqa: F401,F403  (1.96.0: the clash screen)
from hub_tests.project_secrets_cases import *  # noqa: F401,F403  (1.99.0: secrets stay on computers; the hub keeps names only and seals what it must hold)
from hub_tests.plugin_cases import *  # noqa: F401,F403  (1.100.0: plugins)
from hub_tests.plugin_data_cases import *  # noqa: F401,F403  (1.113.0: data collector plugins)
from hub_tests.share_links_cases import *  # noqa: F401,F403  (1.116.0: read-only share links)
from hub_tests.marketplace_cases import *  # noqa: F401,F403  (1.138.0: the skill and plugin marketplace)
from hub_tests.setup_discovery_cases import *  # noqa: F401,F403  (1.142.0: setup discovery and the routing preview)
from hub_tests.deploy_target_cases import *  # noqa: F401,F403  (1.153.0: deploy targets on Docker stacks)
from hub_tests.route_rules_cases import *  # noqa: F401,F403  (1.149.0: rules for where work goes)
from hub_tests.recipe_cases import *  # noqa: F401,F403  (1.150.0: automation recipes on routines)
from hub_tests.profile_cases import *  # noqa: F401,F403  (1.151.0: portable profiles)
from hub_tests.compliance_cases import *  # noqa: F401,F403  (1.118.0: compliance evidence for SOC 2 and FedRAMP High)
from hub_tests.lessons_cases import *  # noqa: F401,F403  (1.119.0: the lessons loop: review fixes offered back as memories and skills)
from hub_tests.board_shots_cases import *  # noqa: F401,F403  (1.121.0: screenshots in the board's UI review)
from hub_tests.board_live_cases import *  # noqa: F401,F403  (1.122.0: watch and steer running board work)
from hub_tests.board_fast_cases import *  # noqa: F401,F403  (1.134.0: Move to review and skip review)
from hub_tests.board_pickup_cases import *  # noqa: F401,F403  (1.141.0: who has the work, finished work moved on at once)
from hub_tests.start_page_cases import *  # noqa: F401,F403  (1.123.0: each project's self-updating start page)
from hub_tests.docs_tidy_cases import *  # noqa: F401,F403  (1.326.0: docs that tidy themselves)
from hub_tests.impact_cases import *  # noqa: F401,F403  (1.124.0: the impact map: changes in one project flag the projects that use it)
from hub_tests.demo_cases import *  # noqa: F401,F403  (1.125.0: the try-it demo hub that resets every night)
from hub_tests.detection_cases import *  # noqa: F401,F403  (1.126.0: detection rules that open reviewable cases from the audit trail)
from hub_tests.flight_recorder_cases import *  # noqa: F401,F403  (1.127.0: agent flight recorder, an encrypted tamper-evident record of agent work)
from hub_tests.provenance_cases import *  # noqa: F401,F403  (hub 1.128.0: signed provenance)
from hub_tests.policy_code_cases import *  # noqa: F401,F403  (hub 1.129.0: policy as code)
from hub_tests.opencode_setup_cases import *  # noqa: F401,F403  (hub 1.131.0: OpenCode for board workers, versioned sealed key files)
from hub_tests.plan_signins_cases import *  # noqa: F401,F403  (hub 1.137.0: Codex and Claude Code on the account's plan in the OpenCode worker)
from hub_tests.plan_login_cases import *  # noqa: F401,F403  (hub 1.140.0: a Codex sign-in of the worker's own, by device code)
from hub_tests.worker_deploy_cases import *  # noqa: F401,F403  (hub 1.136.0: Docker workers update themselves; OpenCode configs tested before use)
from hub_tests.meaning_cases import *  # noqa: F401,F403  (hub 1.132.0: search by meaning)
from hub_tests.file_edit_cases import *  # noqa: F401,F403  (hub 1.133.0: the portal code editor)
from hub_tests.peer_hubs_cases import *  # noqa: F401,F403  (1.101.0: sharing a project between two hubs)
from hub_tests.links_cases import *  # noqa: F401,F403  (1.237.0: a restored other hub, replaced keys, approved pushes, names in Git that differ in capitals)
from hub_tests.account_cases import *  # noqa: F401,F403  (1.107.0: accounts with several keys and synced choices)
from hub_tests.desktop_alerts_cases import *  # noqa: F401,F403  (1.111.0: alerts in the AI Hub desktop app)
from hub_tests.agent_keys_cases import *  # noqa: F401,F403  (1.114.0: each agent's own key under its computer)
from hub_tests.hosted_cases import *  # noqa: F401,F403
from hub_tests.board_stack_plan_cases import *  # noqa: F401,F403  (hub 1.139.1: plan models take board work while the OpenCode worker's providers are out)
from hub_tests.worklog_cases import *  # noqa: F401,F403  (hub 1.154.0: Work Log P0, verify what happened)
from hub_tests.worklog_p1_cases import *  # noqa: F401,F403  (hub 1.155.0: Work Log P1, the Work Log itself)
from hub_tests.worklog_routing_cases import *  # noqa: F401,F403  (hub 1.155.0: Work Log P1, routing and recovery)
from hub_tests.worklog_p2_cases import *  # noqa: F401,F403  (hub 1.156.0: Work Log P2, replay and capacity)
from hub_tests.worklog_p2b_cases import *  # noqa: F401,F403  (hub 1.157.0: Work Log P2, flows, impact links, hub assistant)
from hub_tests.worklog_p3_cases import *  # noqa: F401,F403  (hub 1.158.0: Work Log P3, project templates)
from hub_tests.gate_cases import *  # noqa: F401,F403  (hub 1.159.0: the suite's parallel runner)
from hub_tests.capacity_cases import *  # noqa: F401,F403  (hub 1.160.0: disk reservations and strict resource requests)
from hub_tests.recovery_drill_cases import *  # noqa: F401,F403  (hub 1.162.0: the unattended recovery drill)
from hub_tests.acceptance_cases import *  # noqa: F401,F403  (hub 1.163.0: acceptance criteria for board work)
from hub_tests.previews_cases import *  # noqa: F401,F403  (hub 1.163.0: Docker previews of a candidate)
from hub_tests.evals_cases import *  # noqa: F401,F403  (hub 1.164.0: model and workflow evaluations)
from hub_tests.release_guard_cases import *  # noqa: F401,F403  (hub 1.165.0: release safeguards)
from hub_tests.maint_tests_cases import *  # noqa: F401,F403  (hub 1.167.0: scheduled tests on a pinned revision)
from hub_tests.maint_fix_cases import *  # noqa: F401,F403  (hub 1.168.0: repair proposals verified before approval)
from hub_tests.graph_cases import *  # noqa: F401,F403  (hub 1.170.0: the project knowledge graph)
from hub_tests.run_live_cases import *  # noqa: F401,F403  (1.172.0: the live demonstration)
from hub_tests.cost_ledger_cases import *  # noqa: F401,F403  (1.173.0: the cost ledger)
from hub_tests.decision_inbox_cases import *  # noqa: F401,F403  (1.174.0: the decision inbox)
from hub_tests.automation_control_cases import *  # noqa: F401,F403  (1.175.0: automation control)
from hub_tests.window_safety_cases import *  # noqa: F401,F403  (1.200.0: automation windows that say what they mean)
from hub_tests.create_receipt_cases import *  # noqa: F401,F403  (1.203.0: one project per intent, UX-12)
from hub_tests.upcoming_cases import *  # noqa: F401,F403  (1.206.0: what runs next, UX-18)
from hub_tests.request_changes_cases import *  # noqa: F401,F403  (1.207.0: Request changes, UX-20)
from hub_tests.setting_effective_cases import *  # noqa: F401,F403  (1.208.0: why a setting wins, UX-21)
from hub_tests.offline_fields_cases import *  # noqa: F401,F403  (1.209.0: offline edits field by field, UX-23)
from hub_tests.bisect_cases import *  # noqa: F401,F403  (1.176.0: the breaking revision)
from hub_tests.contracts_cases import *  # noqa: F401,F403  (1.177.0: contract rehearsal)
from hub_tests.fair_queue_cases import *  # noqa: F401,F403  (1.178.0: the fair queue)
from hub_tests.agent_rules_cases import *  # noqa: F401,F403  (1.263.0: Rules for agents, a person's review words, several decided together)
from hub_tests.board_plan_cases import *  # noqa: F401,F403  (1.264.0: look at the plan first, what an agent assumed)
from hub_tests.decision_memory_cases import *  # noqa: F401,F403  (1.179.0: project decisions)
from hub_tests.setup_package_cases import *  # noqa: F401,F403  (1.180.0: setup packages)
from hub_tests.route_shadow_cases import *  # noqa: F401,F403  (1.181.0: routing shadow runs)
from hub_tests.support_bundle_cases import *  # noqa: F401,F403  (1.182.0: support bundles)
from hub_tests.merge_queue_cases import *  # noqa: F401,F403  (1.183.0: the merge queue)
from hub_tests.repro_cases import *  # noqa: F401,F403  (1.184.0: reproducible workspaces)
from hub_tests.takeover_cases import *  # noqa: F401,F403  (1.185.0: human and agent handoff)
from hub_tests.fixtures_cases import *  # noqa: F401,F403  (1.186.0: data environments for tests)
from hub_tests.release_set_cases import *  # noqa: F401,F403  (1.187.0: coordinated releases)
from hub_tests.incidents_cases import *  # noqa: F401,F403  (1.188.0: the service recovery workspace)
from hub_tests.drift_cases import *  # noqa: F401,F403  (1.189.0: desired and actual environments)
from hub_tests.continuity_cases import *  # noqa: F401,F403  (1.190.0: recovery objectives by project)
from hub_tests.model_pool_cases import *  # noqa: F401,F403  (1.191.0: shared local inference)
from hub_tests.peer_jobs_cases import *  # noqa: F401,F403  (1.192.0: delegation between hubs)
from hub_tests.extension_lab_cases import *  # noqa: F401,F403  (1.193.0: plugin development and compatibility)
from hub_tests.offline_cases import *  # noqa: F401,F403  (1.194.0: disconnected review and planning)
from hub_tests.install_check_cases import *  # noqa: F401,F403  (hub 1.166.0: portable installation checks)
from hub_tests.hub_views_cases import *  # noqa: F401,F403  (hub 1.212.0: one-person and team views)
from deploy.test_git_mirror import *  # noqa: F401,F403  (deploy/git_mirror.py; skipped without git)
from hub_tests.ask_cases import *  # noqa: F401,F403  (hub 1.211.0: in-portal questions, static/js/ask.js)
from hub_tests.tablet_layout_cases import *  # noqa: F401,F403  (hub 1.213.0: the tablet layout, the task panel beside the board, the layout check's advisory tablet pass)
from hub_tests.undo_cases import *  # noqa: F401,F403  (hub 1.214.0: Undo instead of "Are you sure?")
from hub_tests.memory_housekeeping_cases import *  # noqa: F401,F403  (hub 1.215.0: memory housekeeping)
from hub_tests.memory_history_cases import *  # noqa: F401,F403  (hub 1.229.0: memory history)
from hub_tests.worker_providers_cases import *  # noqa: F401,F403  (1.216.0: the provider list for Docker workers)
from hub_tests.display_choices_cases import *  # noqa: F401,F403  (1.217.0: display choices for dates, times and money)
from hub_tests.project_rename_cases import *  # noqa: F401,F403  (hub 1.218.0: rename a project and edit its description)
from hub_tests.receiver_cases import *  # noqa: F401,F403  (hub 1.230.0: failed saves on Agents now, long jobs past 30 minutes)
from hub_tests.drop_upload_cases import *  # noqa: F401,F403  (hub 1.219.0: drop or paste files to upload, with a preview)
from hub_tests.smalls_cases import *  # noqa: F401,F403  (1.220.0 to 1.224.0: shortcuts, offline banner, waiting count, copy and link, what's new)
from hub_tests.glossary_help_cases import *  # noqa: F401,F403  (1.225.0: the glossary, help on the hub's words and the guides in the portal)
from hub_tests.ask_confirms_board_cases import *  # noqa: F401,F403   (hub 1.226.0: every yes or no question asked with the portal's own pop-up)
from hub_tests.jump_settings_cases import *  # noqa: F401,F403  (hub 1.227.0: Jump to lists settings before skills and finds every Settings panel)
from hub_tests.browser_look_fixes_cases import *  # noqa: F401,F403  (hub 1.227.0: the dates form, outlined buttons, the provider form, Copy by a computer's id)
from hub_tests.board_safety_cases import *  # noqa: F401,F403  (hub 1.228.0: one bad task, background job, half-written backup or full disk does not stop the rest)
from hub_tests.portal_data_cases import *  # noqa: F401,F403  (hub 1.231.0: late answers, project Settings, redraws, paged history, long lists, role menus)
from hub_tests.folder_sync_cases import *  # noqa: F401,F403   (sync safety: ignored files, a restored hub, conflicts file by file, renames)
from hub_tests.portal_nav_cases import *  # noqa: F401,F403   (Back and Forward, the signed-out banner, panels that say what went wrong)
from hub_tests.install_paths_cases import *  # noqa: F401,F403  (installing: the client download, names on the network, updates of each kind of install, what a package ships)
from hub_tests.event_rules_cases import *  # noqa: F401,F403  (hub 1.233.0: "when this happens, do that" rules for a project)
from hub_tests.flows_cases import *  # noqa: F401,F403  (hub 1.242.0: flows that start by themselves, a rule over the past, sent later, the week)
from hub_tests.git_work_cases import *  # noqa: F401,F403  (hub 1.245.0: issues, failed checks and pull requests as board work)
from hub_tests.notify_retry_cases import *  # noqa: F401,F403  (hub 1.238.0: alerts wait for a place that cannot be reached)
from hub_tests.keeps_going_cases import *  # noqa: F401,F403  (hub 1.238.0: routines skipped again and again, a webhook held up by one event, the cost ledger)
from hub_tests.board_arrange_cases import *  # noqa: F401,F403  (hub 1.239.0: edit a task where you see it, your own order for To do, bulk actions, a filter with views, board tasks in search)
from hub_tests.preview_open_cases import *  # noqa: F401,F403  (hub 1.246.0: a running preview opened on another device)
from hub_tests.talk_cases import *  # noqa: F401,F403  (hub 1.241.0: conversations with an agent, and files with a request)
from hub_tests.redact_speed_cases import *  # noqa: F401,F403  (hub 1.241.0: taking secrets out of text stays quick on any text)
from hub_tests.guided_review_cases import *  # noqa: F401,F403  (hub 1.243.0: a change in the order to read it, marks, notes on a line, named revisions, more kinds of files)
from hub_tests.agent_asks_cases import *  # noqa: F401,F403  (hub 1.251.0: answering a waiting agent from a browser)
from hub_tests.cloud_agents_cases import *  # noqa: F401,F403  (hub 1.247.0: board tasks handed to a provider's cloud)
from hub_tests.hub_health_cases import *  # noqa: F401,F403  (hub 1.248.0: what is wrong, with a fix button)
from hub_tests.again_cases import *  # noqa: F401,F403  (hub 1.249.0: problems that keep coming back)
from hub_tests.bring_in_cases import *  # noqa: F401,F403  (hub 1.250.0: rules and chats a person has, picked and saved as memories)
from hub_tests.text_run_cases import *  # noqa: F401,F403  (hub 1.252.0: a text for a model with no tools, and its answer)
from hub_tests.answers_cases import *  # noqa: F401,F403  (hub 1.252.0: Ask the hub)
from hub_tests.session_lessons_cases import *  # noqa: F401,F403  (hub 1.253.0: suggestions from finished sessions)
from hub_tests.project_ready_cases import *  # noqa: F401,F403  (hub 1.254.0: is this project ready for agents)
from hub_tests.project_copy_cases import *  # noqa: F401,F403  (hub 1.255.0: copy a project)
from hub_tests.project_bin_cases import *  # noqa: F401,F403  (hub 1.328.0: the bin for deleted projects)
from hub_tests.office_files_cases import *  # noqa: F401,F403  (hub 1.334.0: Word, Excel and PowerPoint files)
from hub_tests.calendar_feed_cases import *  # noqa: F401,F403  (hub 1.255.0: a calendar feed of what runs next)
from hub_tests.cost_stops_cases import *  # noqa: F401,F403  (hub 1.257.0: stop at a price)
from hub_tests.plans_cases import *  # noqa: F401,F403  (hub 1.256.0: does my plan pay off)
from hub_tests.wake_up_cases import *  # noqa: F401,F403  (hub 1.258.0: a sleeping computer woken when work waits)
from hub_tests.look_live_cases import *  # noqa: F401,F403  (hub 1.258.1: faults seen on the live hub)
from hub_tests.waits_yes_cases import *  # noqa: F401,F403  (hub 1.258.2: work that waits for a yes, in a group and after a reply)
from hub_tests.look_two_cases import *  # noqa: F401,F403  (hub 1.258.1: faults seen on the live hub, Board to Settings)
from hub_tests.look_three_cases import *  # noqa: F401,F403  (hub 1.258.1: steady times in the week and the calendar, and faults seen on the live hub)
from hub_tests.people_tasks_cases import *  # noqa: F401,F403  (hub 1.259.0: tasks for people)
from hub_tests.progress_pages_cases import *  # noqa: F401,F403  (hub 1.260.0: a page that shows someone without an account how work stands)
from hub_tests.online_pages_cases import *  # noqa: F401,F403  (hub 1.333.0: pages online, at a host of their own)
from hub_tests.outside_cases import *  # noqa: F401,F403  (hub 1.261.0: start from outside)
from hub_tests.true_alerts_cases import *  # noqa: F401,F403  (hub 1.262.0: alerts that are true and open the thing they are about)
from hub_tests.client_rounds_cases import *  # noqa: F401,F403  (hub 1.265.0: computers that update by themselves)
from hub_tests.client_signatures_cases import *  # noqa: F401,F403  (hub 1.283.0: signatures on the client the hub hands out)
from hub_tests.audit_sign_cases import *  # noqa: F401,F403  (hub 1.284.0: signed audit entries)
from hub_tests.local_undo_cases import *  # noqa: F401,F403  (hub 1.266.0: undo on a computer)
from hub_tests.circles_cases import *  # noqa: F401,F403  (hub 1.267.0: a run that goes in circles)
from hub_tests.thinking_cases import *  # noqa: F401,F403  (hub 1.268.0: how hard agents think)
from hub_tests.look_limit_cases import *  # noqa: F401,F403  (hub 1.273.0: at most so many waiting for you)
from hub_tests.plan_room_cases import *  # noqa: F401,F403  (hub 1.274.0: when there is room)
from hub_tests.work_log_fast_cases import *  # noqa: F401,F403  (hub 1.275.0: a Work Log that stays fast)
from hub_tests.tool_list_cases import *  # noqa: F401,F403  (hub 1.279.0: tools and permissions)
from hub_tests.talk_find_cases import *  # noqa: F401,F403  (hub 1.280.0: find a conversation)
from hub_tests.talk_sessions_cases import *  # noqa: F401,F403  (hub 1.337.0: conversations that began at a computer)
from hub_tests.look_five_cases import *  # noqa: F401,F403  (faults seen on the live hub 1.268.0)
from hub_tests.fips_cases import *  # noqa: F401,F403  (hub 1.281.0: FIPS mode)
from hub_tests.look_six_cases import *  # noqa: F401,F403  (faults seen on the live hub 1.280.0)
from hub_tests.four_changes_cases import *  # noqa: F401,F403  (hub 1.269.0: What's new, Thinking, the Tools menu, two explanations)
from hub_tests.open_doors_cases import *  # noqa: F401,F403  (hub 1.270.0: what is open to the outside, on one page)
from hub_tests.take_out_cases import *  # noqa: F401,F403  (hub 1.271.0: take one task's work back out)
from hub_tests.new_packages_cases import *  # noqa: F401,F403  (hub 1.272.0: a new package is looked at before it comes in)
from hub_tests.self_runs_cases import *  # noqa: F401,F403  (hub 1.276.0: what runs by itself, on one page, and people as a step)
from hub_tests.unsaved_cases import *  # noqa: F401,F403  (hub 1.277.0: what is not saved yet)
from hub_tests.app_errors_cases import *  # noqa: F401,F403  (hub 1.278.0: new errors after a deploy)
from hub_tests.break_in_cases import *  # noqa: F401,F403  (hub 1.325.0: the break-in test)
from hub_tests.app_tester_cases import *  # noqa: F401,F403  (hub 1.322.0: the app tester)
from hub_tests.quick_notes_cases import *  # noqa: F401,F403  (hub 1.292.0: quick notes)
from hub_tests.file_lines_cases import *  # noqa: F401,F403  (hub 1.293.0: who wrote each line of a file)
from hub_tests.canvas_cases import *  # noqa: F401,F403  (1.294.0: Canvas, the .canvas files of a project)
from hub_tests.project_groups_cases import *  # noqa: F401,F403  (hub 1.295.0: projects in groups)
from hub_tests.day_by_day_cases import *  # noqa: F401,F403  (hub 1.296.0: day by day)
from hub_tests.write_ups_cases import *  # noqa: F401,F403  (hub 1.297.0: Write it up)
from hub_tests.bring_work_cases import *  # noqa: F401,F403  (hub 1.331.0: Bring your work over)
from hub_tests.first_plan_cases import *  # noqa: F401,F403  (hub 1.331.0: Say what you want to make)
from hub_tests.lead_cases import *  # noqa: F401,F403  (hub 1.320.0: Project lead)
from hub_tests.file_link_cases import *  # noqa: F401,F403  (hub 1.298.0: a link to one file)
from hub_tests.file_manage_cases import *  # noqa: F401,F403  (hub 1.299.0: rename, move, copy and remove files)
from hub_tests.find_files_cases import *  # noqa: F401,F403  (hub 1.300.0: find anything, replace everywhere)
from hub_tests.go_through_cases import *  # noqa: F401,F403  (hub 1.301.0: one after another)
from hub_tests.easier_to_read_cases import *  # noqa: F401,F403  (hub 1.302.0: easier to read)
from hub_tests.diagrams_cases import *  # noqa: F401,F403  (hub 1.303.0: diagrams in Markdown)
from hub_tests.layout_parts_cases import *  # noqa: F401,F403  (hub 1.303.0: the layout check's parts side by side)
from hub_tests.editor_tools_cases import *  # noqa: F401,F403  (hub 1.304.0: a better editor)
from hub_tests.plugin_app_cases import *  # noqa: F401,F403  (hub 1.310.0: plugins with screens, the hub's side)
from hub_tests.plugin_host_cases import *  # noqa: F401,F403  (hub 1.310.0: plugins with screens, the browser's side)
from hub_tests.research_library_cases import *  # noqa: F401,F403  (hub 1.311.0: the Research library plugin)
from hub_tests.plugin_agents_cases import *  # noqa: F401,F403  (hub 1.336.0: agents add to what a plugin keeps)
from hub_tests.plugin_starter_cases import *  # noqa: F401,F403  (hub 1.310.0: the starter plugin, plugin_dev.py and the plugin reference)
from hub_tests.my_words_cases import *  # noqa: F401,F403  (hub 1.305.0: My words, drafts, Use again)
from hub_tests.point_fix_cases import *  # noqa: F401,F403  (hub 1.312.0: Point and fix, and previews beside a plugin's screen)
from hub_tests.test_drive_board_cases import *  # noqa: F401,F403  (hub 1.307.0: faults of the board and reviews from the test drive)
from hub_tests.test_drive_two_board_cases import *  # noqa: F401,F403  (hub 1.312.6: faults in projects, files and the board from the second test drive)
from hub_tests.beside_cases import *  # noqa: F401,F403  (hub 1.321.0: two things side by side)
from hub_tests.agents_board_cases import *  # noqa: F401,F403  (hub 1.323.0: what real agents ran into on the board)
from hub_tests.agents_portal_cases import *  # noqa: F401,F403  (hub 1.323.0: running real agents from the Board, the portal's side)
from hub_tests.experiments_cases import *  # noqa: F401,F403  (hub 1.324.0: Experiments)
from hub_tests.team_peers_cases import *  # noqa: F401,F403  (hub 1.329.0: two and three real hubs side by side)
from hub_tests.team_client_cases import *  # noqa: F401,F403  (hub 1.329.0: the client of several people of one team)
from hub_tests.team_view_cases import *  # noqa: F401,F403  (hub 1.329.0: provisioned people signing in, what another hub may do with its key)
from hub_tests.azure_cases import *  # noqa: F401,F403  (hub 1.330.0: Azure DevOps on the Git link, in the work from it and on the issue tracker link)

# These classes' tests run on EndToEnd's one live server: their methods are copied onto it, in this order.
for _mixin in (AgentTests, SkillMcpTests, NewBackendCompat, AccessMcpTests, SyncMergeTests, MemoryMcpTests, AgentStatusMcpTests, PromptHandoffMcpTests, PatchMcpTests, DeployMcpTests, BriefMcpTests, TaskInboxMcpTests, SkillSyncMcpTests, ProjectStateMcpTests, OffsitePullTests, TeamworkMcpTests, LockMcpTests, ScratchMcpTests, UsersMcpTests, DeltaSyncTests, AuditTrailMcpTests, TeamworkClientTests, BoardMcpTests, TerminalTeamworkTests, ProvenanceMcpTests):  # noqa: F405
    for _n, _f in list(vars(_mixin).items()):
        if callable(_f) and not _n.startswith('__'): setattr(EndToEnd, _n, _f)  # noqa: F405


def load_tests(loader, tests, pattern):
    """Hub 1.159.0: the deploy gate's 600-second limit. The same command now runs the classes above in parallel worker processes, with a
    budget, a progress line and the slowest classes at the end (hub_tests/parallel.py, docs/test-gate.md). Every test still runs.
    AIHUB_TEST_WORKERS=1 runs it in one process as before."""
    import os, sys
    from hub_tests import parallel
    n = parallel.workers_wanted()
    if os.environ.get('AIHUB_TEST_IN_WORKER') or n <= 1: return tests
    return parallel.ParallelSuite(tests, parallel.module_classes(sys.modules[__name__], loader), n)


if __name__ == '__main__': unittest.main()
