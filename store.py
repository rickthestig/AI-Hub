"""AI Hub storage API. The code lives in the hubstore package, one module per area (map: hubstore/__init__.py).

This file re-exports every hubstore name, so `import store` keeps working for server.py, the tools and the tests.
Assigning a name here (the tests do `store.MAX_FILE = 1` or `patch.object(store, 'health', ...)`) rebinds it in
every hubstore module that uses it, so the change takes effect exactly as it did when the store was one file.
"""
import importlib
import sys
import types

# Loaded by name so no module object lands here: hubstore.alerts must not hide the alerts() function.
MODULES=tuple(importlib.import_module('hubstore.'+_area) for _area in (
    'settings', 'db', 'formats', 'lookups', 'holds', 'identity', 'policy', 'inbox', 'search', 'blobs', 'parts', 'revision_names', 'review_store', 'answers_store', 'people_store', 'outside_store', 'progress_store', 'projects', 'redact', 'faults', 'deploys', 'tasks', 'holders', 'save_hooks', 'teamwork', 'secret_checks', 'planted_marks', 'sync_names', 'revisions',
    'textpatch', 'patches', 'chunks', 'file_versions', 'review_rules', 'undo', 'memory_versions', 'memory', 'memory_keep', 'users', 'access', 'memory_history', 'guardrails', 'blob_delta', 'atrest', 'partials', 'backups', 'backup_full', 'offsite_targets', 'offsite', 'offsite_pull', 'alerts', 'status', 'modes', 'key_life', 'tokens', 'agent_keys', 'activity', 'audit_trail', 'computers', 'agent_status', 'agent_asks',
    'conversation_carry',
    'handoffs', 'ask_files', 'prompt_handoffs', 'talks', 'task_routing', 'task_inbox', 'routines', 'skill_tags', 'skills', 'briefing', 'skill_subs',
    'project_state', 'webpush', 'notify_retry', 'notify', 'notify_send', 'notify_events', 'locks', 'scratch', 'search_all', 'usage_days', 'removal_guard', 'memory_tidy', 'approvals', 'sso', 'admins', 'groups', 'offboard', 'scim', 'updates', 'notify_people', 'notify_desktop', 'key_networks', 'key_moves', 'key_hygiene', 'reviews', 'usage_cost', 'data_rules', 'restores', 'sealed', 'webhooks', 'chat_actions', 'git_remote', 'git_link', 'agent_catalog', 'board', 'board_tools', 'board_folders', 'board_shots', 'board_live', 'board_fast', 'board_pickup', 'board_verify', 'board_recovery', 'work_log', 'board_capacity', 'board_replay', 'lessons', 'admin_api', 'tracker_remote', 'trackers', 'conversations', 'usage_alerts', 'allow_links', 'memory_check', 'weekly_digest', 'readme_refresh', 'dep_remote', 'deps', 'widgets', 'widget_pages', 'proposals', 'live_checks', 'release_parts', 'clashes', 'project_secrets', 'plugins', 'plugin_data', 'peer_hubs', 'accounts', 'share_links', 'compliance', 'start_page', 'impact', 'detections', 'flight_recorder', 'provenance', 'policy_code', 'opencode_setup', 'meaning', 'file_edit', 'worker_deploy', 'opencode_config_test', 'plan_signins', 'marketplace', 'setup_discovery', 'setup_found', 'setup_models', 'route_rules', 'recipes', 'recipe_flows', 'profiles', 'deploy_targets', 'work_ops', 'impact_links', 'hub_assistant', 'project_templates', 'deploy_steps', 'acceptance', 'previews', 'preview_open', 'evals', 'release_guard', 'install_check', 'recovery_drill', 'maint_tests', 'maint_fix', 'graph', 'run_live', 'cost_ledger', 'decision_inbox', 'review_guide', 'review_notes', 'automation_control', 'regress_bisect', 'contracts', 'fair_queue', 'board_places', 'decision_memory', 'setup_package', 'route_shadow', 'support_bundle', 'merge_queue', 'repro', 'takeover', 'bring_in', 'fixtures', 'release_set', 'incidents','drift','continuity','model_pool','peer_jobs','extension_lab','offline','upcoming','send_later','week','setting_effective','release_notes','flow_starts','rule_tries','event_rules','board_table','prompt_blanks','task_templates','git_work_remote','git_work','cloud_agents',
    'text_runs', 'hub_answers','hub_health','again',
    'session_lessons',
    'plans','cost_stops',
    'calendar_feed','wake_up',
    'project_ready', 'project_copy',
    'people_tasks',
    'outside',
    'progress_pages'))

for _module in MODULES:
    for _name, _value in vars(_module).items():
        if not _name.startswith('__') and not isinstance(_value, types.ModuleType):
            globals().setdefault(_name, _value)


class _Store(types.ModuleType):
    def __setattr__(self, name, value):
        for module in MODULES:
            if name in vars(module):
                setattr(module, name, value)
        super().__setattr__(name, value)


sys.modules[__name__].__class__ = _Store
