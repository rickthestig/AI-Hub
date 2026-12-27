"""More than one hub admin (hub 1.45.0; docs/pending/ai-context-admins.md). On a multi-user hub: co-owners and narrower admin roles, each person
signing in as themselves through team sign-in (hubstore/sso.py), and a sealed break-glass account for when every admin is locked out.

- Roles (hub_admins), one per person: owner (a co-owner), security, people and auditor. ROLE_OPS says which portal operation each role may
  call; anything not listed there is the owners' alone (deny by default). HUB_ACCOUNT_ONLY stays with the hub's own account even for
  co-owners: its own sign-in (password, authenticator, passkeys), turning portal sign-in on or off, the app registration window and the hub mode.
- Admin rights come only through the person's team sign-in browser session (their portal key, ps_...). Their other keys, computers and apps
  never get them. A co-owner's other calls run as the portal; a narrower admin's run through their own portal key, so the member check, their
  role in each project and the guardrails still apply. The stop switch never stops an admin's portal session, so they can turn it off again.
- Owners only (the hub's account or a co-owner) grant, change and remove admin roles, seal break-glass and change the group rules. Nobody
  changes their own role. Removing the last co-owner who can sign in needs confirm (afterwards the hub's account is the only owner). A narrower
  admin never acts on an admin, an admin's keys or the hub account's keys (admin_preflight).
- Records: every grant, change and removal, and an admin losing their way to sign in (disabled, unlinked, provider off, one-person hub), is an
  audit trail entry (admin_change) and an alert every destination gets (notify.NT_ALWAYS), whoever or whatever made it (admins_changed).
- Group rules: a provider rule {"group", "admin"} gives that role on sign-in (ADMIN_SYNC below, called by sso_resolve). A role granted by hand is
  never touched by the rules. Sync never takes the owner role from the last co-owner who can sign in: it keeps it and says so (an alert).
- Break-glass (break_glass): an owner seals a one-time code, shown once, whole or in two parts for two different people to keep. Only an HMAC of
  it is stored (the code is 160 random bits or more, so it cannot be guessed). /oauth/break-glass (hubweb/break_glass_web.py) takes it while
  portal sign-in is on: it signs that browser in as the hub's own account for one hour, so it can enrol new sign-in factors. The code is then
  spent. Every use and every wrong try is recorded; a use, the first wrong try in ten minutes and a lockout raise an alert to every
  destination, and a banner stays in every admin's portal until an owner acknowledges it.
Only on a multi-user hub: on a one-person hub nothing here shows, roles give no rights and the break-glass page refuses. New tables only."""
import hashlib, hmac, secrets, sqlite3, time, base64, json
from hubstore.db import connect
from hubstore.guardrails import key_own_pause
from hubstore.policy import Forbidden
from hubstore.person_passkeys import pk_can
from hubstore.sso import ADMIN_SYNC, sso_session
from hubstore.teamwork import hub_mode
from hubstore.users import ADMIN_ROLES, _audit, _key_person, _key_turned_away, _projects_of
from hubstore.notify_events import alert_admins

ROLE_LABELS=dict(owner='Co-owner',security='Security admin',people='People admin',auditor='Auditor')
ROLE_TEXT=dict(owner='Everything the hub\'s own account does in the portal, except that account\'s own sign-in, portal sign-in on or off and the hub mode',
 security='Access settings, keys, guardrails and the stop switch, approvals, deploy and removal rules, secret checks, and reading the audit trail',
 people='People, their keys, project members, groups, offboarding and sign-in invites (never an admin or the hub account)',
 auditor='Reads the settings, people, keys, approvals and the audit trail; changes nothing')
HUB_ACCOUNT_ONLY=frozenset({'login_passkey_add','login_passkey_options','login_passkey_remove','login_password_set','login_portal_set','login_totp_begin',
 'login_totp_confirm','login_totp_remove','connector_window_open','connector_window_close','hub_mode_set','sso_owner_link_begin','sso_owner_unlink','invites_set'})   # the last two: the hub account's own provider (1.47.0)
_EVERY=frozenset({'portal_whoami','admins_list','break_glass_status','hub_identity','portal_status','portal_look','chat_link_code','release_notes',
 'widgets_get','widget_save','widget_delete','widget_layout_set','widget_layout_reset','widget_page_save','widget_page_tabs','widget_page_remove','undo_restore',
 'account_get','account_set','account_key_rename','account_prefs_get','account_prefs_set','account_prefs_clear'})   # 1.107.0: your own account (hubstore/accounts.py); 1.59.0: linking your own chat account; 1.92.0: your own widgets (hubstore/widgets.py: you build only on what you may read)
_READS=_EVERY|frozenset({'audit_list','audit_trail_list','audit_trail_export','audit_trail_verify','audit_trail_settings','audit_trail_problems','access_list','access_settings',
 'approvals_inbox','approvals_settings','deploys_held','guardrails_settings','people_list','tokens_list','sso_settings','notify_settings','login_status',
 'usage_list','usage_days','agent_status_list','backups_list','removal_guard_get','removal_guard_list','secret_check_project_get','planted_list','device_codes_waiting','inbox_list','routing_get','connectors_list',
 'groups_list','updates_status','key_hygiene_settings','signin_rules_get','review_diff',
 'plan_worth','cost_view','thinking_get','usage_cost','usage_cost_export','usage_cost_settings','data_settings','webhooks_list','chat_settings','chat_links_list','git_links_list','git_link_get',
 'deploy_pipelines','board_needs_preview','board_acceptance_get','board_preview_get','board_previews','board_eval_set_get','board_eval_sets','board_eval_compare','release_rules_get','release_status','install_check_plan','install_rehearsal_get','install_rehearsals','maint_tests_inventory','maint_tests_preview','maint_tests_get','maint_tests_runs','upcoming_runs','week_runs','setting_effective','maint_fix_get','maint_fix_view','run_live_get','run_live_list','cost_ledger','cost_ledger_attempt','task_templates_list','board_figures','decision_inbox','decision_page','control_get','control_dry_run','bisect_estimate','bisect_get','bisect_list','contracts_check','offline_devices','ext_check','ext_runs_list','ext_update_review','ext_settings','peer_jobs_list','peer_jobs_inbound','model_pool_view','model_pool_settings','continuity_status','drift_get','incident_get','incidents_list','release_set_get','release_sets','fixtures_list','fixture_instances','takeover_get','repro_plan','repro_get','repro_list','merge_queue_view','merge_queue_test','support_bundles','route_shadow_get','route_shadow_list','setup_package_imports','queue_view','queue_explain','queue_settings','decisions_list','decision_packet','graph_view','graph_trace','graph_compare','board_settings','board_list','board_stamp','board_pickup_timings','release_parts_list','work_log_task','work_log_search','work_log_export','work_log_filters','work_log_daily','work_log_performance','project_context_tidy','board_lesson_groups','board_preflight','project_health','board_capacity_view','board_replay_plan','board_replays','recipe_flow_get','recipe_flow_preview','recipe_flow_runs','impact_items','impact_trace','impact_portfolio','hub_assistant_ask','project_templates','project_template_export','project_template_preview','project_template_history','board_completed','board_task_get','board_agents','agent_results_list','admin_api_list','tracker_links_list','conversations_list','usage_alerts',
 'approval_link','agent_keys_list','readme_refresh_get','project_tools_get','deps_get','project_deps_get','change_review_get','live_checks_get','live_checks_hub_get','clashes_list','clash_get','project_secrets_get','hub_secrets_get','plugins_list','atrest_status','fips_status','share_links_get','share_link_visits','progress_pages_get','online_get',
 'compliance_report','compliance_reports_list','compliance_report_get','board_lessons','board_shot_read','board_live_get','board_skip_projects','impact_map','impact_check','impact_settings',
 'detection_settings','detection_cases','detection_case_get',
 'flight_settings','flight_list','flight_verify','flight_export','flight_case',
 'provenance_settings','provenance','provenance_verify','provenance_export',
 'policy_export','policy_check','policy_versions','policy_version_get','meaning_status','meaning_try','market_get','market_browse','setup_discovery','event_rules_get','event_rule_try','event_rule_history','event_rule_decisions','event_rules_hub_get','project_event_rules','git_work_get','cloud_agents_get','hub_health','again_list','again_get'})   # 1.142.0: setup discovery and the routing preview (read-only)   # 1.132.0: search by meaning (reading and trying a query; the setting and the model are owners')   # 1.129.0: policy as code (reading and the dry run; loading is owners' and security admins')   # 1.128.0: signed provenance (reading; rotating the hub's key and the setting are owners')   # 1.127.0: the agent flight recorder (reading and exporting; its settings are owners')   # 1.126.0: detection rules and their cases; 1.122.0: watching a board task's work live (steering it is owners'); 1.121.0: a board task's screenshots; 1.119.0: the lessons loop (reading only; keeping, dropping and its settings are owners'); 1.118.0: compliance evidence (making a report only records it, so auditors may); 1.102.0: encryption status (no keys); 1.84.0: a project's README refresh; 1.61.0: the agent board (hubstore/board.py); 1.65.0: admin API keys; 1.66.0: issue tracker links (changing them is owners'); 1.70.0: the conversations each computer carries on next (Start fresh: security)
ROLE_OPS=dict(
 auditor=_READS,
 people=_EVERY|frozenset({'people_list','tokens_list','sso_settings','person_add','person_set','project_member_set','sso_invite','sso_identity_remove','tokens_revoke','tokens_create',
  'groups_list','group_add','group_set','group_remove','group_member_set','group_project_set','person_offboard','key_rotate','keys_revoke_all'}),
 security=_READS|frozenset({'access_grant','access_settings_set','agents_stop','agents_resume','approval_approve','approval_decline','approvals_keep_many','approvals_drop_many','decision_request_changes','approval_rule_set',
  'audit_trail_forward_test','deploy_approve','deploy_reject','deploy_rule_set','device_restrict','device_code_deny','guardrail_key_set','guardrail_person_set',
  'guardrails_default_set','key_policy','key_wake','tokens_revoke','project_protect','removal_guard_set','removal_guard_set_many','removal_allow','secret_check_settings_set',
  'secret_check_project_set','sso_provider_check','key_hygiene_set','key_rotate','key_nets_set','keys_revoke_all',
  'legal_hold_place','project_export','person_export','admin_api_revoke','conversation_fresh','approval_link_allow','approval_link_dismiss','change_review_set','live_checks_set','live_checks_hub_set','live_checks_run_now','clash_pick','project_secrets_set','hub_secrets_set','plugin_turn_off','plugins_hub_set','plugin_data_key_remove','share_links_hub_set','share_link_off','share_link_remove','progress_off','progress_remove','online_hub_set','online_down','online_remove',
  'detection_settings_set','detection_case_set','detection_mute_remove','detection_test','provenance_signer_retire','policy_apply','market_hub_set','market_key_remove'}))   # 1.128.0: retiring a computer's signing key   # 1.126.0: detection cases (acknowledge, close, mute) and rules   # 1.72.0: an alert's Allow link (hubstore/allow_links.py)   # 1.55.0: placing a hold and exporting (hubstore/data_rules.py); ending one, retention and deletes are owners'
OWNERS_ONLY=frozenset({'admin_role_set','break_glass_seal','break_glass_unseal','break_glass_ack','scim_settings','scim_settings_set','scim_token_create','scim_token_revoke',
 'data_retention_set','legal_hold_end','legal_hold_copies_clear','project_data_delete','person_data_delete',
 'restore_sources','restore_open','project_restore','person_restore','usage_backfill_request','admin_api_create','admin_api_set','flight_settings_set','provenance_settings_set','provenance_key_rotate','planted_fine','planted_settings_set'})   # also listed nowhere above, so deny by default would do; said here for the reader
ADMIN_ACTOR_OPS=frozenset({'signin_rules_set','decision_request_changes','offline_device_add','offline_device_set','offline_sync','offline_resolve','offline_plan_start','ext_lab_run','ext_settings_set','peer_job_create','peer_job_revoke','peer_job_review','model_pool_host_set','continuity_set','continuity_clear','continuity_rehearse','drift_baseline_set','drift_exception_add','drift_exception_remove','drift_plan','drift_plan_decide','incident_remediation_approve','incident_close','takeover_begin','takeover_claim','takeover_return','takeover_cancel','setup_package_import','setup_package_undo','profile_apply','profile_rollback','project_template_save','project_template_remove','project_template_apply','project_template_rollback','board_steer','portal_whoami','chat_link_code','admin_role_set','break_glass_seal','break_glass_unseal','break_glass_ack','approval_approve','approval_decline','person_offboard','scim_token_create','key_rotate','key_nets_set','keys_revoke_all',
 'data_retention_set','legal_hold_place','legal_hold_end','legal_hold_copies_clear','project_export','person_export','project_data_delete','person_data_delete',
 'project_restore','person_restore','admin_api_create','admin_api_set','admin_api_revoke','approval_link_allow','approval_link_dismiss',
 'widgets_get','widget_save','widget_delete','widget_layout_set','widget_layout_reset','widget_share','widgets_hub_set','undo_restore',
 'plugins_list','plugin_check','plugin_install','plugin_turn_on','plugin_turn_off','plugin_remove','plugin_settings_set','plugin_update_check','plugin_update_apply',
 'plugins_hub_set','plugin_job_run_now','plugin_agent_task','plugin_data_key_new','plugin_data_key_remove','plugin_data_preview',
 'account_get','account_set','account_key_rename','account_prefs_get','account_prefs_set','account_prefs_clear','accounts_settings_set','agent_key_revoke',
 'share_links_get','share_links_hub_set','share_link_create','share_link_set','share_link_off','share_link_remove','share_link_copy','share_link_visits','share_link_preview',
 'compliance_report','detection_case_set','detection_test','policy_check','policy_apply',
 'opencode_config_get','opencode_config_save','opencode_config_use','opencode_config_read','opencode_key_put','opencode_key_use','opencode_key_remove','opencode_setup_start','opencode_setup_get','opencode_config_test',
 'plan_signin_login_start','plan_signin_login_get','plan_signin_login_cancel',
 'market_get','market_hub_set','market_list_add','market_list_remove','market_review_hide','market_key_new','market_key_remove','market_source_add','market_source_remove',
 'market_source_trust','market_browse','market_preview','market_install','market_check','market_update_apply','market_update_skip','market_review_send'})   # server.py passes _actor (1.126.0: detections) (1.100.0: plugins; 1.107.0: accounts)
ADMIN_WATCH=frozenset({'admin_role_set','person_set','sso_identity_remove','sso_provider_remove','sso_provider_set','hub_mode_set','person_offboard','invites_set','invite_link_make','person_passkey_remove'})   # may change who is an admin or can sign in
ADMIN_ACTOR_OPS|={'event_rule_save','event_rule_switch','event_rule_delete','flow_starts_set','send_later'}   # 1.233.0: a rule names who made it (hubstore/event_rules.py)
ADMIN_ACTOR_OPS|={'week_runs','upcoming_runs'}   # 1.242.0: a quick task's words are the owners' (hubstore/week.py)
ADMIN_ACTOR_OPS|={'routine_blanks_last','routine_run_filled','task_template_save','task_template_last','task_template_use'}   # 1.244.0: the last answers to blanks are each person's
ADMIN_ACTOR_OPS|={'widget_page_save','widget_page_tabs','widget_page_remove','widget_page_share'}   # 1.244.0: a page of widgets is its maker's (hubstore/widget_pages.py); sharing one is owners'
ADMIN_ACTOR_OPS|={'git_work_set','git_work_take','git_work_item_set'}   # 1.245.0: who switched it on, who picked it (hubstore/git_work.py)
ADMIN_ACTOR_OPS|={'cloud_agents_set','cloud_project_set'}   # 1.247.0: who turned cloud agents on, and for which project (hubstore/cloud_agents.py)
ADMIN_ACTOR_OPS|={'again_task','again_list','again_get'}   # 1.249.0: whose files go with the task, and whose words they may read (hubstore/again.py)
ADMIN_ACTOR_OPS|={'hub_health_fix','hub_health_leave'}   # 1.248.0: who pressed it, and whether they may (hubstore/hub_health.py)
ADMIN_ACTOR_OPS|={'planted_list','planted_fine','planted_settings_set'}   # 1.234.0: who said a text is fine (hubstore/planted_marks.py)
ADMIN_ACTOR_OPS|={'lead_get','lead_writers','lead_set','lead_say','lead_answer','lead_work','lead_note_drop','lead_stop','lead_go','lead_now','lead_wipe'}   # 1.320.0: who switched it on, and whose words (hubstore/project_lead.py)
ADMIN_ACTOR_OPS|={'talk_send','talk_from','talks_list','talk_get','talk_message','talk_places','talk_set','talk_stop','talk_file_put','talk_file_drop','talk_file_read','board_task_add','talk_links','prompt_handoff_send','prompt_handoffs_list'}   # 1.241.0: whose conversations and files (hubstore/talks.py)
ADMIN_ACTOR_OPS|={'ask_sources','ask_write','ask_get','ask_source','asks_list','ask_stop','ask_forget'}   # 1.252.0: whose question (hubstore/hub_answers.py)
ADMIN_ACTOR_OPS|={'review_guide','review_file','review_mark','review_note_save','review_note_delete','review_drafts','review_notes_send','revision_name_set'}   # 1.243.0: whose marks and notes on a change, and who sent them (hubstore/review_guide.py, review_notes.py)
ADMIN_ACTOR_OPS|={'board_preview_page','board_preview_open','board_preview_enter','board_preview_close','board_preview_openings'}   # 1.246.0: whose opening of a preview (hubstore/preview_open.py)
ADMIN_ACTOR_OPS|={'bring_in_save'}   # 1.250.0: whose Undo it is (hubstore/bring_in.py)
ADMIN_ACTOR_OPS|={'agent_asks_list','agent_ask_get','agent_ask_answer','agent_ask_allow'}   # 1.251.0: whose agents ask, and who answered (hubstore/agent_asks.py)
ADMIN_ACTOR_OPS|={'suggestions','suggestion_ways','suggestion_look','suggestion_stop','suggestion_keep','suggestion_drop','suggestions_set'}   # 1.253.0: whose finished sessions, and whose suggestions (hubstore/session_lessons.py)
ADMIN_ACTOR_OPS|={'calendar_feed_get','calendar_feed_make','calendar_feed_renew','calendar_feed_names','calendar_feed_off'}   # 1.255.0: whose calendar address (hubweb/calendar_ops.py)
ADMIN_ACTOR_OPS|={'computer_uses','computer_use_set'}   # 1.262.0: owners say how a computer is used (hubweb/true_ops.py)
ADMIN_ACTOR_OPS|={'computer_wakes','computer_wake','computer_wake_set'}   # 1.258.0: whose computers (hubweb/wake_ops.py)
ADMIN_ACTOR_OPS|={'people_tasks_list','people_task_get','people_task_add','people_task_set','people_task_done','people_task_back','people_task_cancel','people_task_let_go','people_task_remove'}   # 1.259.0: who gives it, and who "You" is (hubweb/people_ops.py)
ADMIN_ACTOR_OPS|={'outside_get','outside_make','outside_set','outside_loosen','outside_renew','outside_on','outside_off','outside_remove','outside_look','outside_call_act'}   # 1.261.0: on whose word an address stands, and who may see what came (hubweb/outside_ops.py)
ADMIN_ACTOR_OPS|={'notify_push_add','notify_desktop_add'}   # 1.251.0: whose phone or computer it is, for words meant for one person (hubstore/notify.py nt_private_to)
ADMIN_ACTOR_OPS|={'project_rename'}   # 1.218.0: the audit log names the co-owner who renamed a project (hubstore/projects.py)
ADMIN_ACTOR_OPS|={'project_ready_task','project_ready_set'}   # 1.254.0: whose files go with the task, and who took a line away (hubstore/project_ready.py)
ADMIN_ACTOR_OPS|={'project_ready'}   # 1.254.0: which projects a narrower admin may read (admin_reads)
ROLE_OPS.update({r: ROLE_OPS[r]|{'board_plan_get','board_plan_settings'} for r in ('auditor','security')})   # 1.264.0: they read a plan that waits (hubstore/board_plans.py)
ADMIN_ACTOR_OPS|={'approvals_keep_many','approvals_drop_many'}   # 1.263.0: who decided (hubstore/approvals_many.py)
ADMIN_ACTOR_OPS|={'write_up_look','write_up_text','write_up_write','write_up_get','write_up_edit','write_up_stop','write_up_forget'}   # 1.297.0: whose drafts (hubweb/write_ops.py)
ADMIN_ACTOR_OPS|={'project_delete','project_bin_back','project_bin_remove'}   # 1.328.0: who put a project in the bin (hubstore/project_bin.py); owners only, as the delete always was
ADMIN_ACTOR_OPS|={'bring_work_look','bring_work_check','bring_work_save','bring_work_undo'}   # 1.331.0: owners only, and whose notes (hubweb/bring_work_ops.py)
ADMIN_ACTOR_OPS|={'first_plan_look','first_plan_write','first_plan_plain','first_plan_get','first_plan_stop','first_plan_forget','first_plan_make','first_plan_after'}   # 1.331.0: owners only, and whose ideas (hubweb/first_plan_ops.py)
ADMIN_ACTOR_OPS|={'project_copy'}   # 1.255.0: who made the copy (hubstore/project_copy.py)
ADMIN_ACTOR_OPS|={'project_copy_of'}   # 1.255.0: the same
ADMIN_ACTOR_OPS|={'online_get','online_hub_set','online_look','online_put','online_update','online_set','online_down','online_remove'}   # 1.333.0: who put a page online, and who may take it down (hubweb/online_ops.py)
ADMIN_ACTOR_OPS|={'progress_pages_get','progress_preview','progress_make','progress_set','progress_note','progress_renew','progress_copy','progress_off','progress_remove'}   # 1.260.0: who made a page for people outside, and who may see its words (hubweb/progress_ops.py)
ADMIN_ACTOR_OPS|={'local_undo','local_undo_ask','local_undo_cancel'}   # 1.266.0: owners only, and who asked (hubweb/local_undo_ops.py)
ADMIN_ACTOR_OPS|={'find_computers','find_start','find_look','find_stop'}   # 1.280.0: whose computers (hubweb/find_ops.py)
ADMIN_ACTOR_OPS|={'session_list','session_get','session_close'}   # 1.337.0: whose conversations (hubweb/session_ops.py)
ADMIN_ACTOR_OPS|={'tool_list','tool_list_set','tool_list_back'}   # 1.279.0: owners only, and who saved it (hubweb/tool_ops.py)
ADMIN_ACTOR_OPS|={'circle_answer'}   # 1.267.0: who let a run go on, or stopped it (hubstore/circles.py)
ADMIN_ACTOR_OPS|={'take_out_look','take_out_make'}   # 1.271.0: who took work back out (hubstore/take_out.py)
ADMIN_ACTOR_OPS|={'new_packages_yes'}   # 1.272.0: who said yes to a new package (hubstore/new_packages.py)
ROLE_OPS.update(auditor=ROLE_OPS['auditor']|{'new_packages_get'},security=ROLE_OPS['security']|{'new_packages_get','new_packages_set','new_packages_yes','new_packages_forget'})   # 1.272.0: as for the other checks before going live
ADMIN_ACTOR_OPS|={'unsaved_list','unsaved_save','unsaved_cancel','unsaved_switch','unsaved_hours_set'}   # 1.277.0: owners only, and who asked (hubweb/unsaved_ops.py)
ADMIN_ACTOR_OPS|={'app_errors_list','app_errors_get','app_errors_set','app_errors_task','app_errors_watch'}   # 1.278.0: owners only, and who switched it on (hubweb/app_error_ops.py)
ADMIN_ACTOR_OPS|={'break_in_get','break_in_hole','break_in_set','break_in_start','break_in_check','break_in_stop','break_in_hole_set','break_in_task'}   # 1.325.0: owners only, and who started it (hubweb/break_in_ops.py)
ADMIN_ACTOR_OPS|={'app_tester_get','app_tester_set','app_tester_run','app_tester_stop','app_tester_find'}   # 1.322.0: owners only, and who started a run (hubweb/tester_ops.py)
_QN_OPS=frozenset({'quick_notes_list','quick_note_add','quick_note_set','quick_note_sorted','quick_note_back','quick_note_remove','quick_note_file_put','quick_note_file_drop','quick_note_file','quick_note_files_out'})
ROLE_OPS.update({r:ROLE_OPS[r]|_QN_OPS for r in ('auditor','people','security')}); ADMIN_ACTOR_OPS|=_QN_OPS   # 1.292.0: everybody's own quick notes and nobody else's (hubweb/note_ops.py)
_MW_OPS=frozenset({'my_words_list','my_words_save','my_words_used','my_words_remove'})
ROLE_OPS.update({r:ROLE_OPS[r]|_MW_OPS for r in ('auditor','people','security')}); ADMIN_ACTOR_OPS|=_MW_OPS|{'request_files_again','plugin_screens','plugin_open','plugin_call','plugin_update_put','plugin_parts_get','plugin_part_put','plugin_data_export'}   # 1.305.0: everybody's own words; the files of an earlier request are an owner's (hubweb/words_ops.py). 1.310.0: owners only, and whose name a screen's work carries (hubweb/plugin_ops.py)
ADMIN_ACTOR_OPS|={'experiment_list','experiment_check','experiment_save','experiment_start','experiment_get','experiment_run_get','experiment_stop','experiment_go_on','experiment_more','experiment_copy',
 'experiment_remove','experiment_export'}   # 1.324.0: owners only, on the computers and plans of the one who starts it (hubweb/experiment_ops.py)
# A narrower admin never acts on an admin or on the hub account: the argument naming the key, or the person, each of these touches.
_KEY_ARGS=dict(tokens_revoke='id',key_policy='id',key_wake='id',device_restrict='id',guardrail_key_set='id',access_grant='device_id',key_rotate='id',key_nets_set='id',approval_rule_set='key')
_PERSON_ARGS=dict(person_set='id',guardrail_person_set='user',sso_identity_remove='user',sso_invite='user',project_member_set='user',tokens_create='user',
 person_offboard='id',group_member_set='user',keys_revoke_all='user',person_export='user',approval_rule_set='person',person_passkey_remove='user')
BG_WINDOW,BG_PER_ADDRESS,BG_ALL=600,5,20   # wrong codes: five from one address or twenty in all in ten minutes lock the page for ten minutes
BG_SESSION=3600
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS hub_admins(user TEXT PRIMARY KEY,role TEXT NOT NULL,source TEXT NOT NULL,granted_by TEXT NOT NULL DEFAULT '',since REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS break_glass(id INTEGER PRIMARY KEY CHECK(id=1),salt TEXT NOT NULL,hash TEXT NOT NULL,parts INTEGER NOT NULL,sealed_at REAL NOT NULL,
  sealed_by TEXT NOT NULL,used_at REAL,used_from TEXT NOT NULL DEFAULT '',acked_at REAL,acked_by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS break_glass_tries(address TEXT NOT NULL,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS break_glass_sessions(hash TEXT PRIMARY KEY,until REAL NOT NULL);
 ''')
class BreakGlassRefused(Exception):
 """The break-glass page turns a try away: the message is for the page, `why` for the audit trail."""
 def __init__(self,message,why=''): super().__init__(message); self.why=why or message

# ---- who is an admin ------------------------------------------------------------------------------------------------------------------------
def _role(c,user):
 if not user or hub_mode(c)!='multi': return ''
 r=c.execute('SELECT a.role,u.disabled FROM hub_admins a JOIN users u ON u.id=a.user WHERE a.user=?',(user,)).fetchone()
 return r['role'] if r and not r['disabled'] and r['role'] in ADMIN_ROLES else ''
def admin_role_of(user):
 """A person's admin role ('' for none, a disabled person, or any person on a one-person hub)."""
 with connect() as c: return _role(c,user)
def admin_person(token,away=0):
 """For the Guard (hubweb/sso_web.person_auth): sso_session plus admin, the person's admin role or ''. An admin's session is never refused for
 the stop switch (only for a pause of their own portal key, or being disabled), so they can always reach the switch."""
 p=sso_session(token,away)
 if not p: return None
 with connect() as c:
  p['admin']=_role(c,p['user'])
  if p['admin']: p['refused']=_key_turned_away(c,p['key']) or key_own_pause(c,p['key'])
 return p
def _actor_view(actor):
 return None if not actor else dict(user=actor.get('user',''),name=actor.get('name',''),role=actor.get('admin') or actor.get('role',''),key=actor.get('key',''))
def admin_actor(person):
 """What server.py passes as _actor for a person's call: {user, name, role, key}."""
 return _actor_view(person)
def _who(actor): return 'the hub account' if not actor else f"{actor['name']} ({ROLE_LABELS.get(actor['role'],'admin').lower()})"
ROLE_OPS.update({r:ROLE_OPS[r]|{'review_guide','review_file','review_mark','review_note_save','review_note_delete','review_drafts'} for r in ('auditor','security')})   # 1.243.0: reading a change, with marks and notes of their own
ROLE_OPS.update(security=ROLE_OPS['security']|{'review_notes_send'})   # as Request changes, which they may; a reply on the board stays the owners' (checked in review_notes.py)
ROLE_OPS.update(auditor=ROLE_OPS['auditor']|{'conversation_carry_get'},security=ROLE_OPS['security']|{'conversation_carry_get'})   # conversation carrying: reading the list (docs/conversation-carry.md); the setting is owners'
ROLE_OPS.update({r:ROLE_OPS[r]|{'project_ready'} for r in ('auditor','security')})   # 1.254.0: what is missing in a project for agents (hubstore/project_ready.py); tasks and marks are owners'
ROLE_OPS.update({r:ROLE_OPS[r]|{'project_copy_of'} for r in ('auditor','security')})   # 1.255.0: where a project was copied from (hubstore/project_copy.py); copying is owners'
ROLE_OPS.update(auditor=ROLE_OPS['auditor']|{'outside_get'},security=ROLE_OPS['security']|{'outside_get','outside_off','outside_remove'})   # 1.261.0: seeing and closing an address for work from outside (hubstore/outside.py); opening one is owners'
ROLE_OPS.update({r:ROLE_OPS[r]|{'open_doors'} for r in ('auditor','security')}); ADMIN_ACTOR_OPS|={'open_doors','peer_share_create'}   # 1.270.0: every way in from outside (hubstore/open_doors.py), and who shared a project with another hub
ROLE_OPS.update({r:ROLE_OPS[r]|{'look_limit_get','look_waiting'} for r in ('auditor','security')})   # 1.273.0: how much waits for a person (hubstore/look_limit.py); setting it and Send it now are owners'
ROLE_OPS.update({r:ROLE_OPS[r]|{'plan_room_get'} for r in ('auditor','security')})   # 1.274.0: When there is room (hubstore/plan_room.py)
ROLE_OPS.update({r:ROLE_OPS[r]|{'self_runs'} for r in ('auditor','security')}); ADMIN_ACTOR_OPS|={'self_runs','self_flow_switch','recipe_flow_get','recipe_flow_runs','recipe_flow_preview'}   # 1.276.0: what runs by itself (hubstore/self_runs.py shows each role the parts it reads elsewhere); what a flow asks a person is the owners' to read (hubstore/person_steps.py)
ADMIN_ACTOR_OPS|={'project_look_set','project_sort_set'}   # 1.295.0: who sorted the projects (hubstore/project_groups.py)
ROLE_OPS.update({r:ROLE_OPS[r]|{'days_counts','days_look'} for r in ('auditor','security')}); ADMIN_ACTOR_OPS|={'days_counts','days_look'}   # 1.296.0: which projects they may read (hubstore/day_by_day.py)
_FF_OPS=frozenset({'file_names','text_find','text_replace_plan','recent_check'})
ROLE_OPS.update({r:ROLE_OPS[r]|_FF_OPS for r in ('auditor','people','security')}); ADMIN_ACTOR_OPS|=_FF_OPS   # 1.300.0: files by name and text, in the projects they may read (hubstore/find_files.py)
ROLE_OPS.update(auditor=ROLE_OPS['auditor']|{'invites_get'},people=ROLE_OPS['people']|{'invites_get','invite_link_withdraw','person_passkey_remove'},security=ROLE_OPS['security']|{'invites_get','invite_link_withdraw'})
ADMIN_ACTOR_OPS|={'invite_link_make','person_passkey_remove'}   # 1.332.0: seeing and closing an invite link (hubstore/invites.py); making one is owners', and the hub names who
def admin_name(actor):
 """How the audit trail, the older log and alerts name a hub admin: 'Ann (security admin)'."""
 return _who(actor)
def admin_reads(c,actor,project_id):
 """Whether this portal session may read what stands in this project: an owner any, a narrower admin those they are a member of, as get_project has it. For
 an operation of ADMIN that names a project's files, folders or name (1.254.0: project_ready, project_copy_of)."""
 if not actor or actor.get('role')=='owner': return True
 r=c.execute('SELECT * FROM users WHERE id=?',(actor.get('user') or '',)).fetchone()
 return bool(r) and project_id in _projects_of(c,dict(r))
def admin_may(role,op):
 return role=='owner' and op not in HUB_ACCOUNT_ONLY or op in ROLE_OPS.get(role,())
def admin_refusal(role,op):
 """'' when an admin with this role may call this portal operation, else why not (for the 403 and the audit trail)."""
 if admin_may(role,op): return ''
 if op in HUB_ACCOUNT_ONLY: return "Only the hub's own account does this (its own sign-in, portal sign-in, the app window and the hub mode): sign in with it"
 return f"Not allowed for a {ROLE_LABELS.get(role,'hub admin').lower()}: ask an owner (Settings, People, Admins)"
def _owner_actor(actor):
 if actor and actor.get('role')!='owner': raise Forbidden(f"Only an owner does this: you are a {ROLE_LABELS.get(actor.get('role'),'hub admin').lower()}")
def admin_preflight(actor,op,args):
 """Before a narrower admin's call runs (server.py): refuse one that acts on an admin, an admin's keys or the hub account's keys."""
 if not actor or actor.get('role')=='owner': return
 with connect() as c:
  if op in _KEY_ARGS:
   key=args.get(_KEY_ARGS[op])
   if isinstance(key,str) and key:
    user=_key_person(c,key)
    if not user and c.execute('SELECT 1 FROM tokens WHERE id=?',(key,)).fetchone(): raise Forbidden("That is one of the hub account's own keys: only an owner changes it")
    if user and _stored_role(c,user): raise Forbidden("That key belongs to a hub admin: only an owner changes an admin's keys")
  if op in _PERSON_ARGS:
   user=args.get(_PERSON_ARGS[op])
   if op=='tokens_create' and not user: raise Forbidden("A people admin makes keys for people only: choose whose key it is")
   if isinstance(user,str) and user and _stored_role(c,user): raise Forbidden('That person is a hub admin: only an owner changes an admin')
  if op=='invite_link_withdraw':   # 1.332.0
   from hubstore.invites import inv_person_of
   user=inv_person_of(args.get('id'))
   if user and _stored_role(c,user): raise Forbidden("That link is for a hub admin: only an owner takes it back")
  if op=='conversation_fresh' and isinstance(args.get('computer'),str) and args.get('computer'):   # 1.70.0: the keys of that computer that reported conversations
   computer=args['computer']
   for (key,) in c.execute("SELECT DISTINCT v.device FROM conversations v JOIN tokens t ON t.id=v.device WHERE v.device=? OR (t.fingerprint IS NOT NULL AND 'pc-'||substr(t.fingerprint,1,12)=?)",(computer,computer)).fetchall():
    user=_key_person(c,key)
    if not user: raise Forbidden("That is one of the hub account's own computers: only an owner starts it fresh")
    if _stored_role(c,user): raise Forbidden("That computer belongs to a hub admin: only an owner starts it fresh")
  if op=='legal_hold_place' and args.get('scope')=='person':
   target=args.get('target')
   if isinstance(target,str) and target and _stored_role(c,target): raise Forbidden('That person is a hub admin: only an owner changes an admin')
def _stored_role(c,user):
 r=c.execute('SELECT role FROM hub_admins WHERE user=?',(user,)).fetchone()
 return r['role'] if r else ''

# ---- who can still sign in ----------------------------------------------------------------------------------------------------------------
def _providers_on(c):
 on=set()
 for r in c.execute('SELECT id,data FROM sso_providers'):
  try:
   if json.loads(r['data']).get('enabled'): on.add(r['id'])
  except ValueError: pass
 return on
def _can(c,user,on=None):
 on=_providers_on(c) if on is None else on
 return any(r['provider'] in on for r in c.execute('SELECT provider FROM sso_identities WHERE user=?',(user,))) or pk_can(c,user)   # 1.332.0: or with a passkey from an invite link
def _hub_account_can(c):
 """Whether the hub's own account has a way to sign in (a passkey, or a password with a confirmed authenticator app)."""
 try:
  if c.execute('SELECT 1 FROM login_passkeys LIMIT 1').fetchone(): return True
  rows={r['kind']:r['data'] for r in c.execute("SELECT kind,data FROM login_secrets WHERE kind IN ('password','totp')")}
  return bool(rows.get('password') and json.loads(rows.get('totp') or '{}').get('active'))
 except (sqlite3.OperationalError,ValueError): return False   # the sign-in tables are made by hubweb/login_creds.py
def admins_snapshot():
 """{user: {name, role, can}} for every admin (can: may sign in now). Empty on a one-person hub, where admins have no rights."""
 with connect() as c:
  if hub_mode(c)!='multi': return {}
  on=_providers_on(c)
  return {r['user']:dict(name=r['name'],role=r['role'],can=not r['disabled'] and _can(c,r['user'],on))
          for r in c.execute('SELECT a.user,a.role,u.name,u.disabled FROM hub_admins a JOIN users u ON u.id=a.user')}
def _owners_who_can(c,without=''):
 on=_providers_on(c)
 return [r['user'] for r in c.execute("SELECT a.user,u.disabled FROM hub_admins a JOIN users u ON u.id=a.user WHERE a.role='owner'") if r['user']!=without and not r['disabled'] and _can(c,r['user'],on)]
def admins_changed(before,by='',key='',address='',changes=(),label=''):
 """After something that may change who is an admin or who can sign in: record each change (audit trail, admin_change) and raise an alert
 every destination gets. `by`: who made it (a name, or 'Team sign-in (Provider)'); `changes`: sign-in sync notes (kept co-owners)."""
 from hubstore.audit_trail import audit_trail_record   # loaded after this module in store.MODULES' order only by name; imported here to be safe
 after=admins_snapshot(); events=[]
 for user in sorted(set(before)|set(after)):
  a,b=before.get(user),after.get(user)
  name=(b or a)['name']
  if not a: events.append((f'{name} is now a {ROLE_LABELS[b["role"]].lower()}',user,dict(role=b['role'])))
  elif not b: events.append((f'{name} is no longer a {ROLE_LABELS.get(a["role"],"hub admin").lower()}',user,dict(was=a['role'])))
  elif a['role']!=b['role']: events.append((f'{name} changed from {ROLE_LABELS.get(a["role"],"admin").lower()} to {ROLE_LABELS[b["role"]].lower()}',user,dict(was=a['role'],role=b['role'])))
  elif a['can'] and not b['can']: events.append((f'{ROLE_LABELS.get(b["role"],"Admin")} {name} can no longer sign in',user,dict(role=b['role'],signin='lost')))
 for text in changes:
  if isinstance(text,str) and text.startswith('kept co-owner'): events.append((text[0].upper()+text[1:],'',dict(kept=True)))
 for text,user,detail in events:
  try: audit_trail_record('admin_change',key=key,key_label=label or ('' if key else (by or 'Hub')),target=text,address=address,via='admins',detail=dict(detail,user=user,by=by or 'the hub account'))
  except Exception: pass
  alert_admins('Hub admins changed',f'{text}'+(f', by {by}.' if by else '.')+' See the audit trail.')
 return [e[0] for e in events]

# ---- the portal's operations --------------------------------------------------------------------------------------------------------------
def _multi(c):
 if hub_mode(c)!='multi': raise ValueError('Admin roles are for a hub for more than one person: switch the hub to multi-user first (Settings, Teamwork, Hub mode)')
def _bg_view(c):
 r=c.execute('SELECT * FROM break_glass WHERE id=1').fetchone()
 if not r: return dict(state='none')
 state='used' if r['used_at'] and not r['acked_at'] else 'spent' if r['used_at'] else 'sealed'
 return dict(state=state,parts=r['parts'],sealed_at=r['sealed_at'],sealed_by=r['sealed_by'],used_at=r['used_at'],used_from=r['used_from'],acked_at=r['acked_at'],acked_by=r['acked_by'])
def break_glass_status():
 """Admin (portal): the break-glass account: none, sealed (with when and by whom, and in how many parts), used (when and from which address:
 an owner must check the audit trail and acknowledge it) or spent (acknowledged; seal a new one)."""
 with connect() as c: return dict(_bg_view(c),mode=hub_mode(c),session_minutes=BG_SESSION//60)
def admins_list():
 """Admin (portal): the hub admins on a multi-user hub (each with their role, how it was given, and whether they can sign in now), the roles
 there are, whether the hub's own account can sign in, how many co-owners can, a warning when only one way in is left, and break-glass."""
 with connect() as c:
  mode=hub_mode(c); on=_providers_on(c)
  rows=c.execute('SELECT a.*,u.name,u.disabled FROM hub_admins a JOIN users u ON u.id=a.user ORDER BY u.name COLLATE NOCASE').fetchall()
  admins=[dict(user=r['user'],name=r['name'],role=r['role'],label=ROLE_LABELS.get(r['role'],r['role']),source='rules' if r['source'].startswith('sso:') else 'hand',
   provider=r['source'][4:] if r['source'].startswith('sso:') else '',granted_by=r['granted_by'],since=r['since'],disabled=bool(r['disabled']),can_sign_in=not r['disabled'] and _can(c,r['user'],on)) for r in rows]
  account=_hub_account_can(c); owners=sum(1 for a in admins if a['role']=='owner' and a['can_sign_in']); bg=_bg_view(c)
 warning=''
 if mode=='multi' and owners+account<=1 and bg['state']!='sealed':
  warning=('Only one owner can sign in' if owners+account==1 else 'No owner can sign in')+': add a co-owner, or seal a break-glass code, so one lost passkey or one person away does not lock the hub.'
 return dict(mode=mode,roles=[dict(id=k,label=ROLE_LABELS[k],text=ROLE_TEXT[k]) for k in ADMIN_ROLES],admins=admins,hub_account_can_sign_in=account,
  owners_can_sign_in=owners,warning=warning,break_glass=bg)
def portal_whoami(_actor=None,_break_glass=False,_step_up=None):
 """Admin (portal): who this portal session is: the hub's own account (hub_account, perhaps through break-glass) or a hub admin (name, role,
 and the operations their role may call), the hub mode, and the break-glass banner when it was used and nobody acknowledged it yet. step_up (1.307.0): {url} when a
 yes from this session needs a fresh sign-in first, else null; the hub decides that itself at each call."""
 with connect() as c: mode=hub_mode(c); bg=_bg_view(c)
 banner=dict(used_at=bg['used_at'],used_from=bg['used_from']) if bg['state']=='used' else None
 if not _actor: return dict(hub_account=True,name='Hub account',role='owner',label='Owner',mode=mode,break_glass=bool(_break_glass),banner=banner,ops=None,step_up=_step_up)
 role=_actor['role']
 ops=None if role=='owner' else sorted(ROLE_OPS.get(role,()))
 return dict(hub_account=False,user=_actor['user'],name=_actor['name'],role=role,label=ROLE_LABELS.get(role,role),mode=mode,break_glass=False,banner=banner,ops=ops,
  hub_account_only=sorted(HUB_ACCOUNT_ONLY),step_up=_step_up)
def admin_role_set(user: str,role: str='',confirm: bool=False,_actor=None):
 """Admin (portal), owners only, fresh sign-in: give a person a hub admin role (owner, security, people or auditor), change it, or take it away
 (role ''). A role given here is never changed by the sign-in group rules. Nobody changes their own role. Taking the owner role from the last
 co-owner who can sign in needs confirm true (afterwards only the hub's own account is an owner). Every change goes to the audit trail and
 raises an alert to every destination."""
 _owner_actor(_actor)
 if role not in ('',)+ADMIN_ROLES: raise ValueError('role must be owner, security, people, auditor, or empty to remove it')
 if not isinstance(user,str) or not user: raise ValueError('user is the id of a person on this hub')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _multi(c)
  person=c.execute('SELECT id,name,disabled FROM users WHERE id=?',(user,)).fetchone()
  if not person: raise ValueError('No such person on this hub')
  if _actor and _actor['user']==user: raise Forbidden('You cannot change your own admin role: ask another owner')
  old=c.execute('SELECT role FROM hub_admins WHERE user=?',(user,)).fetchone()
  old=old['role'] if old else ''
  if role and person['disabled']: raise ValueError(f"{person['name']} is disabled: enable them first (Settings, People)")
  if old=='owner' and role!='owner' and user in _owners_who_can(c) and not _owners_who_can(c,without=user) and not confirm:
   raise ValueError(f"{person['name']} is the last co-owner who can sign in: afterwards only the hub's own account is an owner. Send confirm true to go ahead")
  if role: c.execute('INSERT OR REPLACE INTO hub_admins(user,role,source,granted_by,since) VALUES(?,?,?,?,?)',(user,role,'hand',_who(_actor)[:120],time.time()))
  else: c.execute('DELETE FROM hub_admins WHERE user=?',(user,))
  if role!='owner': _no_owner(c,user)
  if old!=role: _audit(c,'admin_role_set',f"{person['name']}: {old or 'none'} to {role or 'none'}",'web' if not _actor else _actor['name'])
 return admins_list()
def _no_owner(c,user):
 """Hub 1.255.0, in the transaction in which somebody stops being an owner: what stood open for them as one closes for good. Being made an owner again
 brings none of it back, whether or not anything asked for it in between."""
 from hubstore.calendar_feed import cf_forget_person
 cf_forget_person(c,user)
 from hubstore.outside_store import od_person_gone
 od_person_gone(c,user,time.time())   # 1.261.0: the addresses for work from outside that stood on their word
 from hubstore.invites import inv_end
 inv_end(c,by=user,why='whoever made it is no owner any more')   # 1.332.0
def approval_approve_as(id: str,revision: int=0,seen: str='',_actor=None):
 """Admin (portal), fresh sign-in only: say yes to one waiting item (hubstore/approvals.approval_approve), as the one who decided. seen (1.301.0): the
 change as review_guide gave it to you: another one now is refused."""
 from hubstore.approvals import _approve
 if seen:
  from hubstore.review_guide import rvg_same
  with connect() as c: rvg_same(c,seen,item=id,actor=_actor)
 return _approve(id,revision,'You (portal)' if not _actor else f"{_actor['name']} ({ROLE_LABELS.get(_actor['role'],'admin').lower()})",_actor)
def approval_decline_as(id: str,_actor=None):
 """Admin (portal): say no to one waiting item (hubstore/approvals.approval_decline), as the one who decided."""
 from hubstore.approvals import _decline
 return _decline(id,'You (portal)' if not _actor else f"{_actor['name']} ({ROLE_LABELS.get(_actor['role'],'admin').lower()})",_actor)

# ---- group rules (called by sso_resolve inside its transaction) ---------------------------------------------------------------------------
def _sso_sync(c,provider_id,user,name,wanted,sync):
 row=c.execute('SELECT role,source FROM hub_admins WHERE user=?',(user,)).fetchone(); src='sso:'+provider_id; who=f'Team sign-in ({provider_id})'
 if row and row['source']=='hand': return []   # given by hand: the rules leave it alone
 if wanted:
  if row and (row['role']==wanted or not sync): return []   # without sync, a role the rules once gave stays as it is
  if row and row['role']=='owner' and user in _owners_who_can(c) and not _owners_who_can(c,without=user):
   return [f'kept co-owner {name}: sign-in groups would make them {ROLE_LABELS[wanted].lower()}, but they are the last co-owner who can sign in']
  c.execute('INSERT OR REPLACE INTO hub_admins(user,role,source,granted_by,since) VALUES(?,?,?,?,?)',(user,wanted,src,who,time.time()))
  if wanted!='owner': _no_owner(c,user)
  _audit(c,'sso_admin_sync',f"{name}: {row['role'] if row else 'none'} to {wanted}",who)
  return [f"admin role {row['role'] if row else 'none'} to {wanted}"]
 if row and sync and row['source']==src:
  if row['role']=='owner' and user in _owners_who_can(c) and not _owners_who_can(c,without=user):
   return [f'kept co-owner {name}: their sign-in groups no longer make them an owner, but they are the last co-owner who can sign in']
  c.execute('DELETE FROM hub_admins WHERE user=?',(user,)); _no_owner(c,user); _audit(c,'sso_admin_sync',f"{name}: {row['role']} to none",who)
  return [f"admin role {row['role']} removed"]
 return []
ADMIN_SYNC[0]=_sso_sync

# ---- break-glass ----------------------------------------------------------------------------------------------------------------------------
def _bg_code():
 raw=base64.b32encode(secrets.token_bytes(20)).decode()   # 32 characters, 160 bits
 return '-'.join(raw[i:i+4] for i in range(0,32,4))
def _bg_norm(parts):
 if isinstance(parts,str): parts=[parts]
 if not isinstance(parts,(list,tuple)) or not 1<=len(parts)<=2 or not all(isinstance(p,str) and len(p)<=200 for p in parts): return ''
 return '|'.join(''.join(ch for ch in p.upper() if ch.isalnum()) for p in parts)
def _bg_hash(salt,norm): return hmac.new(bytes.fromhex(salt),norm.encode(),hashlib.sha256).hexdigest()
def break_glass_seal(split: bool=False,confirm: bool=False,_actor=None):
 """Admin (portal), owners only, fresh sign-in, multi-user hubs: make the break-glass code and show it once. split: in two parts, for two
 people to keep apart, so that neither alone can use it. A code still sealed is voided by a new one (confirm true). Only an HMAC is kept."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _multi(c); bg=_bg_view(c)
  if bg['state']=='used': raise ValueError('The break-glass account was used and nobody acknowledged it yet: check the audit trail, then acknowledge it first')
  if bg['state']=='sealed' and not confirm: raise ValueError('A break-glass code is already sealed: a new one voids it. Send confirm true to go ahead')
  parts=[_bg_code() for _ in range(2 if split else 1)]; salt=secrets.token_hex(16)
  c.execute('INSERT OR REPLACE INTO break_glass(id,salt,hash,parts,sealed_at,sealed_by,used_at,used_from,acked_at,acked_by) VALUES(1,?,?,?,?,?,NULL,\'\',NULL,\'\')',
   (salt,_bg_hash(salt,_bg_norm(parts)),len(parts),time.time(),_who(_actor)[:120]))
  c.execute('DELETE FROM break_glass_tries'); _audit(c,'break_glass_seal',f'{len(parts)} part'+('s' if split else ''),'web' if not _actor else _actor['name'])
 return dict(break_glass_status(),code=parts[0] if not split else '',parts=parts if split else [],
  note='Shown once. Keep it offline (printed, in a safe or a password manager the hub does not depend on).'+(' Give each part to a different person.' if split else ''))
def break_glass_unseal(_actor=None):
 """Admin (portal), owners only: void the sealed break-glass code (nothing replaces it until an owner seals a new one)."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _bg_view(c)['state']=='used': raise ValueError('The break-glass account was used: acknowledge it instead')
  if not c.execute('DELETE FROM break_glass WHERE id=1').rowcount: raise ValueError('No break-glass code is sealed')
  _audit(c,'break_glass_unseal','voided','web' if not _actor else _actor['name'])
 return break_glass_status()
def break_glass_ack(_actor=None):
 """Admin (portal), owners only: say you checked a use of the break-glass account (the audit trail shows what was done in its hour). The banner
 goes away; seal a new code afterwards."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _bg_view(c)['state']!='used': raise ValueError('The break-glass account was not used since it was sealed')
  c.execute('UPDATE break_glass SET acked_at=?,acked_by=? WHERE id=1',(time.time(),_who(_actor)[:120])); _audit(c,'break_glass_ack','acknowledged','web' if not _actor else _actor['name'])
 return break_glass_status()
def break_glass_offered():
 """Whether the sign-in page links the break-glass page: a sealed, unused code on a multi-user hub."""
 with connect() as c: return hub_mode(c)=='multi' and _bg_view(c)['state']=='sealed'
def _bg_locked(c,address,now):
 since=now-BG_WINDOW
 mine=c.execute('SELECT COUNT(*) FROM break_glass_tries WHERE address=? AND at>?',(address,since)).fetchone()[0]
 every=c.execute('SELECT COUNT(*) FROM break_glass_tries WHERE at>?',(since,)).fetchone()[0]
 return mine>=BG_PER_ADDRESS or every>=BG_ALL,every
def break_glass_use(parts,address=''):
 """The break-glass page (hubweb/break_glass_web.py): check the code. Right: the code is spent and {sealed_by, sealed_at} comes back (the page
 then signs the browser in as the hub's account for BG_SESSION seconds). Wrong, spent, locked or none sealed: BreakGlassRefused. Alerts here."""
 now=time.time(); address=str(address or 'unknown')[:80]; norm=_bg_norm(parts)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if hub_mode(c)!='multi': raise BreakGlassRefused('Break-glass is for a hub for more than one person.','one-person hub')
  r=c.execute('SELECT * FROM break_glass WHERE id=1').fetchone()
  if not r: raise BreakGlassRefused('No break-glass code is sealed on this hub.','none sealed')
  if r['used_at']: raise BreakGlassRefused('This break-glass code was already used. An owner must acknowledge it and seal a new one.','code already used')
  locked,every=_bg_locked(c,address,now)
  if locked: raise BreakGlassRefused('Too many wrong codes. Wait ten minutes, then try again.','locked: too many wrong codes')
  if not norm or len(norm.split('|'))!=r['parts'] or not hmac.compare_digest(_bg_hash(r['salt'],norm),r['hash']):
   c.execute('DELETE FROM break_glass_tries WHERE at<?',(now-BG_WINDOW,)); c.execute('INSERT INTO break_glass_tries VALUES(?,?)',(address,now))
   first,(now_locked,_)=every==0,_bg_locked(c,address,now)
   wrong=True
  else:
   c.execute('UPDATE break_glass SET used_at=?,used_from=? WHERE id=1',(now,address)); c.execute('DELETE FROM break_glass_tries')
   _audit(c,'break_glass_used',address,'break-glass'); wrong=False
   sealed=dict(sealed_by=r['sealed_by'],sealed_at=r['sealed_at'])
 if wrong:
  if first or now_locked: alert_admins('Break-glass code tried','A wrong break-glass code was entered'+(f' from {address}' if address!='unknown' else '')+('; the page is locked for ten minutes.' if now_locked else '.')+' See the audit trail.')
  raise BreakGlassRefused('That is not the break-glass code.'+(' Too many wrong codes: wait ten minutes.' if now_locked else ''),'wrong code')
 alert_admins('Break-glass account used',f'Someone signed in with the break-glass account from {address}. It acts as the hub account for one hour. Check the audit trail, then acknowledge it in Settings, People.')
 return sealed
def break_glass_session_add(token):
 """The page signed a browser in with break-glass: remember its session (a hash) so the audit trail names it, until it ends."""
 with connect() as c:
  c.execute('DELETE FROM break_glass_sessions WHERE until<?',(time.time(),))
  c.execute('INSERT OR REPLACE INTO break_glass_sessions VALUES(?,?)',(hashlib.sha256(token.encode()).hexdigest(),time.time()+BG_SESSION))
def break_glass_session(token):
 """For the Guard: whether this portal cookie is a break-glass session still in its hour."""
 if not token or not isinstance(token,str): return False
 with connect() as c: return bool(c.execute('SELECT 1 FROM break_glass_sessions WHERE hash=? AND until>?',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone())
