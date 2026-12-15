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
from hub_tests.guardrail_cases import *  # noqa: F401,F403
from hub_tests.approvals_cases import *  # noqa: F401,F403
from hub_tests.sso_cases import *  # noqa: F401,F403
from hub_tests.sso_owner_cases import *  # noqa: F401,F403
from hub_tests.admins_cases import *  # noqa: F401,F403
from hub_tests.groups_cases import *  # noqa: F401,F403
from hub_tests.scim_cases import *  # noqa: F401,F403
from hub_tests.updates_cases import *  # noqa: F401,F403
from hub_tests.updater_cases import *  # noqa: F401,F403
from hub_tests.alerts_people_cases import *  # noqa: F401,F403
from hub_tests.key_hygiene_cases import *  # noqa: F401,F403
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
from hub_tests.deps_cases import *  # noqa: F401,F403
from hub_tests.admin_api_cases import *  # noqa: F401,F403
from hub_tests.tracker_cases import *  # noqa: F401,F403
from hub_tests.postgres_cases import *  # noqa: F401,F403  (1.67.0: PostgreSQL storage and the standby hub; server cases skip without PostgreSQL)
from hub_tests.restore_file_cases import *  # noqa: F401,F403  (1.68.0: restore one file from the restore preview)
from hub_tests.terminal_teamwork_cases import *  # noqa: F401,F403  (1.69.0: aihub.py lock, unlock, locks and scratchpad)
from hub_tests.conversations_cases import *  # noqa: F401,F403  (1.70.0: which conversation each computer carries on next, Start fresh)
from hub_tests.usage_alerts_cases import *  # noqa: F401,F403  (1.71.0: usage alerts and a person filter)
from hub_tests.allow_links_cases import *  # noqa: F401,F403  (1.72.0: allow from the alert)
from hub_tests.removal_guard_bulk_cases import *  # noqa: F401,F403  (1.75.0: the removal guard for several projects)
from hub_tests.memory_check_cases import *  # noqa: F401,F403  (1.80.0: the weekly memory check)
from hub_tests.glass_cases import *  # noqa: F401,F403  (1.77.0: see-through panels)
from hub_tests.approvals_widget_cases import *  # noqa: F401,F403  (1.82.0: approvals on the Projects front page)
from hub_tests.neutral_source_cases import *  # noqa: F401,F403  (1.85.0: a new install names no other installation)
from hub_tests.widget_cases import *  # noqa: F401,F403  (1.92.0: the widget section and builder)
from hub_tests.proposals_cases import *  # noqa: F401,F403  (1.93.0: proposed changes wait for review)
from hub_tests.setup_guide_cases import *  # noqa: F401,F403  (1.94.0: the setup guide a fresh hub offers)
from hub_tests.live_checks_cases import *  # noqa: F401,F403  (1.95.0: checks before a save goes live)
from hub_tests.clashes_cases import *  # noqa: F401,F403  (1.96.0: the clash screen)
from hub_tests.project_secrets_cases import *  # noqa: F401,F403  (1.99.0: secrets stay on computers; the hub keeps names only and seals what it must hold)
from hub_tests.plugin_cases import *  # noqa: F401,F403  (1.100.0: plugins)
from hub_tests.peer_hubs_cases import *  # noqa: F401,F403  (1.101.0: sharing a project between two hubs)
from hub_tests.account_cases import *  # noqa: F401,F403  (1.107.0: accounts with several keys and synced choices)
from hub_tests.desktop_alerts_cases import *  # noqa: F401,F403  (1.111.0: alerts in the AI Hub desktop app)
from deploy.test_git_mirror import *  # noqa: F401,F403  (deploy/git_mirror.py; skipped without git)

# These classes' tests run on EndToEnd's one live server: their methods are copied onto it, in this order.
for _mixin in (AgentTests, SkillMcpTests, NewBackendCompat, AccessMcpTests, SyncMergeTests, MemoryMcpTests, AgentStatusMcpTests, PromptHandoffMcpTests, PatchMcpTests, DeployMcpTests, BriefMcpTests, TaskInboxMcpTests, SkillSyncMcpTests, ProjectStateMcpTests, OffsitePullTests, TeamworkMcpTests, LockMcpTests, ScratchMcpTests, UsersMcpTests, DeltaSyncTests, AuditTrailMcpTests, TeamworkClientTests, BoardMcpTests, TerminalTeamworkTests):  # noqa: F405
    for _n, _f in list(vars(_mixin).items()):
        if callable(_f) and not _n.startswith('__'): setattr(EndToEnd, _n, _f)  # noqa: F405

if __name__ == '__main__': unittest.main()
