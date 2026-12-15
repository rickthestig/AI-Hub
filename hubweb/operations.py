"""What /api/rpc may call. OPS: any key. DEVICE: client keys, acting as themselves (the hub fills in device_id). ADMIN: the portal.
server.py adds hub_status to OPS, because it reports the server version."""
import store
from hubstore import environments
from hubstore.board import board_insights
import skill_import
from device_bundle import create_device_bundle
from hubweb.clients import client_files, client_latest
from hubweb.device_signin import OPS as SIGNIN_OPS
from hubweb.login_creds import OPS as LOGIN_OPS
from hubweb.portal_login import OPS as PORTAL_OPS
from hubweb.portal_look import OPS as LOOK_OPS

OPS={f.__name__:f for f in (store.list_projects,store.create_project,store.get_project,store.read_file,store.checkpoint,store.memory_search,store.memory_save,store.memory_delete,store.file_sizes,store.search_files,store.search_context,store.blobs_missing,store.devices_list,store.homes_list,store.task_create,store.tasks_list,store.skill_search,store.skill_get,store.skill_read_file,store.skill_catalog,store.skill_tags_list,
 store.diff_revisions,store.restore_revision,store.project_stats,store.project_rule,store.handoffs_list,store.computers_list,store.blob_parts,
 store.patch_files,store.deploy_status,store.deploy_log,store.memory_find,store.brief_me,
 store.project_state,store.project_state_configure,store.project_notes_merge,store.memory_stale,
 store.file_history,store.file_versions,store.changes_since,store.teamwork_settings,   # per-file versions and partial sync (hubstore/file_versions.py), teamwork settings
 store.lock_files,store.unlock_files,store.locks_list,   # file and section locks (hubstore/locks.py): the hub names the holder's key (server._rpc_args)
 store.scratchpad_post,store.scratchpad_read,store.check_interference,   # the agent scratchpad and the interference check (hubstore/scratch.py), the same way
 store.project_members,store.project_member_set,store.lock_break)}   # project members and breaking a lock: the portal, and maintainers' keys on a multi-user hub (hubstore/users.py)
OPS['client_files']=client_files; OPS['client_latest']=client_latest
if hasattr(store,'project_activity_summary'): OPS['project_activity_summary']=store.project_activity_summary
# Operations that act as the calling device. The hub fills in device_id from the authenticated key; anything the caller sends for it is ignored.
DEVICE={f.__name__:f for f in (store.blob_finish,store.usage_report,store.agent_status_report,store.device_register,store.device_enroll,store.tasks_claim,store.tasks_report,store.handoff_create,store.handoffs_pending,store.handoff_claim,store.handoff_report,store.handoffs_sent,store.alerts_pending,
 store.prompt_handoff_create,store.prompt_handoffs_poll,store.prompt_handoff_claim,store.prompt_handoff_report,store.prompt_handoff_reply,store.prompt_handoff_get,store.prompt_handoffs_sent,store.prompt_handoff_withdraw,
 store.upload_part,store.skill_sync,store.skill_follow,store.skill_unfollow,store.skill_used,
 store.blob_signature)}   # block fingerprints for sending or fetching only the changed parts of a file (hubstore/blob_delta.py)
ADMIN={f.__name__:f for f in (store.tokens_list,store.tokens_create,store.tokens_revoke,store.gc_blobs,store.device_unbind,store.home_set,store.home_unset,store.skill_delete,skill_import.skill_import_git,skill_import.skill_add,create_device_bundle,
 store.checkpoints_prune,store.project_archive,store.project_delete,store.handoff_cancel,store.project_protect,store.project_limit,store.access_grant,store.device_restrict,store.access_list,store.backup_now,store.backups_list,store.device_mode_set,store.key_policy,store.audit_list,store.usage_list,store.agent_status_list,store.retention_set,store.memory_catalog,store.update_request,
 environments.environment_defaults,environments.environment_defaults_set,environments.project_environment_set,environments.project_egress_set,   # project_egress_set: hub 1.110.0, the internet allow list for Docker workers
 store.prompt_handoffs_list,store.prompt_handoff_cancel,store.related_projects,store.project_link_set,
 store.access_settings,store.access_settings_set,store.key_wake,store.deploy_rule_set,store.deploys_held,store.deploy_approve,store.deploy_reject,store.inbox_set,store.inbox_list,   # Access settings (hubstore/policy.py, inbox.py)
 store.routing_get,store.routing_set,store.routing_receiver_set,store.task_inbox_list,store.task_inbox_assign,store.task_inbox_route,   # Task inbox and routing (hubstore/task_inbox.py)
 store.skill_subscribe,store.skill_unsubscribe,store.skill_subscriptions,store.skill_subscriptions_setting,store.skill_usage,store.memory_review,store.memory_settings,store.project_state_defaults,store.project_state_defaults_get,
 store.teamwork_settings_set,store.lock_break,store.scratchpad_close)}   # skill sync, living project state, teamwork settings (Settings, Teamwork), breaking a lock or closing an intent (audit-logged)
# Portal reads that are not written to the admin audit log.
UNAUDITED=('project_state_defaults_get','prompt_handoffs_list','prompt_handoff_read','routing_get','task_inbox_list','audit_list','usage_list','agent_status_list','tokens_list','access_list','backups_list','memory_catalog','connectors_list','portal_status','login_status','device_code_lookup','device_codes_waiting','portal_look','access_settings','deploys_held','inbox_list','skill_subscriptions','skill_usage')
def handoff_send(project_id,to='',note='',agent=''):
 """Admin (portal): hand a project to a device; recorded as coming from the web portal."""
 return store.handoff_create('web',project_id,to,note,agent)
ADMIN['handoff_send']=handoff_send
def prompt_handoff_send(prompt,to='',agent=''):
 """Admin (portal): hand a task (a prompt alone) to a computer or a connector; recorded as coming from the web portal, which shows the reply."""
 return store.prompt_handoff_create('web',prompt,to,agent)
def prompt_handoff_read(id):
 """Admin (portal): one prompt handoff with its whole prompt and reply."""
 return store.prompt_handoff_get('web',id)
ADMIN.update(prompt_handoff_send=prompt_handoff_send,prompt_handoff_read=prompt_handoff_read)
ADMIN.update(LOGIN_OPS); ADMIN.update(PORTAL_OPS)  # connector sign-in setup (password + TOTP, passkeys): the portal only
ADMIN.update(LOOK_OPS)  # portal look: animated or classic (hubweb/portal_look.py)
ADMIN.update(hub_identity=store.hub_identity,hub_identity_set=store.hub_identity_set); UNAUDITED+=('hub_identity',)   # the hub's name and sidebar links (hubstore/identity.py)
ADMIN.update(hub_branding_set=store.hub_branding_set)   # 1.50.0: the owner's own logo and tab icon (hubstore/identity.py); hub_identity reads them
ADMIN.update(SIGNIN_OPS)  # device sign-in: look up, approve (fresh sign-in, portal_login.STEPUP) or deny a computer that asked for its own key
def device_home(device_id,project_id):
 """Device: make this computer the home of a project (its updates are then synced here automatically)."""
 return store.home_set(project_id,device_id)
def device_leave(device_id,project_id):
 """Device: stop being the home of a project."""
 return store.home_unset(project_id,device_id)
def device_skill_publish(device_id,name,files,changelog=''):
 """Device: publish a skill; the author is the authenticated device."""
 return store.skill_publish(name,files,changelog,device_id)
DEVICE.update(home_claim=device_home,home_release=device_leave,skill_publish=device_skill_publish)
# Alerts to the owner's phone, computer or chat (hubstore/notify.py): the portal's Alerts and notifications page. Off until the owner turns them on.
ADMIN.update({f.__name__:f for f in (store.notify_settings,store.notify_configure,store.notify_push_add,store.notify_webhook_add,store.notify_target_set,
 store.notify_target_remove,store.notify_test,store.notify_desktop_add)})   # 1.111.0: the desktop app (hubstore/notify_desktop.py)
UNAUDITED+=('notify_settings',)
# Routines and saved prompts (hubstore/routines.py): the owner's alone, like the rest of the portal.
ADMIN.update({f.__name__:f for f in (store.routines_list,store.routine_save,store.routine_delete,store.routine_run,store.routine_runs)})
UNAUDITED+=('routines_list','routine_runs')
# People on a multi-user hub (hubstore/users.py): the owner adds people and switches the mode; project members are also in OPS for maintainers'
# keys, and in ADMIN so the portal's changes are audit-logged. hub_mode_set writes its own audit line (with the mode and how many keys it turned off).
ADMIN.update({f.__name__:f for f in (store.people_list,store.person_add,store.person_set,store.hub_mode_set,store.project_member_set)})
UNAUDITED+=('people_list','hub_mode_set')
# Off-disk backup copies (hubstore/offsite.py): the owner sets them up; the one computer picked for them fetches each copy.
ADMIN.update({f.__name__:f for f in (store.offsite_get,store.offsite_set,store.offsite_key,store.offsite_copy_now,store.offsite_drill)})
DEVICE.update({f.__name__:f for f in (store.offsite_pending,store.offsite_received)})
UNAUDITED+=('offsite_get',)
# 1.104.0: full backups (hubstore/backup_full.py): each backup's label, the full restore test, and what the computer holding copies keeps.
ADMIN.update({f.__name__:f for f in (store.backup_full_get,store.backup_full_set,store.backup_test)})
DEVICE.update({f.__name__:f for f in (store.offsite_held,)})
UNAUDITED+=('backup_full_get',)
# 1.102.0: encryption at rest and in transit (hubstore/atrest.py, hubweb/transport.py, docs/encryption.md): the owner sees it, turns it on or off
# and reads the recovery key (fresh sign-in for both changes and the key).
ADMIN.update({f.__name__:f for f in (store.atrest_status,store.atrest_set,store.atrest_recovery_key)})
UNAUDITED+=('atrest_status',)
def prompt_handoffs_list(limit: int=30):
 """Admin: recent prompt handoffs, newest first, with the start of each prompt and reply; one a routine sent names it (routine)."""
 rows=store.prompt_handoffs_list(limit); names=store.routine_names([r['id'] for r in rows])
 for r in rows:
  if r['id'] in names: r['routine']=names[r['id']]
 return rows
ADMIN['prompt_handoffs_list']=prompt_handoffs_list
# Search across everything (hubstore/search_all.py): the portal's Projects search ("Everything") and Jump to. A read, so not audit-logged.
ADMIN['search_everything']=store.search_everything
UNAUDITED+=('search_everything',)
# Usage by day (hubstore/usage_days.py): the Status page's panel. usage_days is a read, so not audit-logged; usage_settings changes the flags.
ADMIN.update(usage_days=store.usage_days,usage_settings=store.usage_settings)
UNAUDITED+=('usage_days',)
# Removals need the owner's yes (hubstore/removal_guard.py): the project's Settings tab turns it on and opens windows; reading it is not audited.
ADMIN.update(removal_guard_set=store.removal_guard_set,removal_allow=store.removal_allow,removal_guard_get=store.removal_guard_get)
UNAUDITED+=('removal_guard_get',)
# 1.75.0: the same setting for several projects at once (the Projects page's pop-up, Settings, Projects); server.py records one audit line per project changed.
ADMIN.update(removal_guard_set_many=store.removal_guard_set_many,removal_guard_list=store.removal_guard_list)
UNAUDITED+=('removal_guard_list',)
# Secret checks (hub 1.41.0, hubstore/secret_checks.py): any key reads the settings its saves meet; the owner changes them in Settings, Security,
# and gives a project its own mode in the project's Settings tab.
OPS['secret_check_settings']=store.secret_check_settings
ADMIN.update(secret_check_settings_set=store.secret_check_settings_set,secret_check_project_set=store.secret_check_project_set,secret_check_project_get=store.secret_check_project_get)
UNAUDITED+=('secret_check_project_get',)
# The memory tidy-up queue (hubstore/memory_tidy.py) on the Memories view: Keep, Edit and Delete use memory_review, memory_save and memory_delete.
ADMIN['memory_tidy']=store.memory_tidy
UNAUDITED+=('memory_tidy',)
# The audit trail (hub 1.40.0, hubstore/audit_trail.py; what is recorded: hubweb/audit_web.py): the owner's alone. Reading it is not written to
# the older portal log; exporting it and changing its settings are, and the trail records them too.
def audit_trail_settings():
 """Admin: the audit trail's settings and state, with how many entries could not be written since the hub started (0 when all is well)."""
 from hubweb import audit_web   # here, not at the top: audit_web reads this module's UNAUDITED
 return dict(store.audit_trail_settings(),not_written=audit_web.FAILED[0]+store.AT_PROBLEM_FAILED[0])
def audit_trail_settings_set(reads=None,keep_days=None,max_rows=None,syslog=None,webhook=None):
 """Admin: change the audit trail's settings (hubstore/audit_trail.audit_trail_settings_set)."""
 from hubweb import audit_web
 out=store.audit_trail_settings_set(reads,keep_days,max_rows,syslog,webhook); audit_web.forget()
 return dict(out,not_written=audit_web.FAILED[0]+store.AT_PROBLEM_FAILED[0])
audit_trail_settings.__doc__=store.audit_trail_settings.__doc__; audit_trail_settings_set.__doc__=store.audit_trail_settings_set.__doc__
ADMIN.update(audit_trail_list=store.audit_trail_list,audit_trail_export=store.audit_trail_export,audit_trail_verify=store.audit_trail_verify,
 audit_trail_settings=audit_trail_settings,audit_trail_settings_set=audit_trail_settings_set,audit_trail_forward_test=store.audit_trail_forward_test,
 audit_trail_problems=store.audit_trail_problems)   # 1.83.0: refusals and failures counted by reason, operation, agent, computer and person
UNAUDITED+=('audit_trail_list','audit_trail_verify','audit_trail_settings','audit_trail_problems')
# Agent guardrails and the stop switch (hub 1.42.0, hubstore/guardrails.py): the owner's, in Settings, Security, Agent guardrails. Every key may
# read its own limits (guardrails_mine; also an MCP tool). Reading the panel is not written to the older portal log; every change, and every
# press of the stop switch, is, and the audit trail records them too.
ADMIN.update({f.__name__:f for f in (store.guardrails_settings,store.guardrails_default_set,store.guardrail_key_set,store.guardrail_person_set,
 store.agents_stop,store.agents_resume)})
UNAUDITED+=('guardrails_settings',)
DEVICE['guardrails_mine']=store.guardrails_mine
# One approvals inbox (hub 1.43.0, hubstore/approvals.py): the owner's, in Settings, Approvals. Reading it is not written to the older portal
# log; every yes, no and rule change is, and the audit trail records them too. A yes and a rule change need a fresh sign-in (portal_login.STEPUP).
ADMIN.update({f.__name__:f for f in (store.approvals_inbox,store.approvals_settings,store.approval_approve,store.approval_decline,store.approval_rule_set)})
# 1.44.0: team sign-in (hubweb/sso_ops.py; people's own page is PERSON there, which server.py offers only to their browser sessions)
from hubweb.sso_ops import ADMIN as SSO_ADMIN, UNAUDITED as SSO_UNAUDITED
ADMIN.update(SSO_ADMIN); UNAUDITED+=SSO_UNAUDITED
UNAUDITED+=('approvals_inbox','approvals_settings')
# 1.45.0: more than one hub admin (hubstore/admins.py). Co-owners and narrower admin roles act through their team sign-in session; server.py
# checks each call against the role (admins.admin_refusal), passes _actor to these, and records who did it. A yes or no in the approvals inbox
# is recorded as the person who decided, so approval_approve and approval_decline are the _as versions under the same names.
ADMIN.update(portal_whoami=store.portal_whoami,admins_list=store.admins_list,admin_role_set=store.admin_role_set,break_glass_status=store.break_glass_status,
 break_glass_seal=store.break_glass_seal,break_glass_unseal=store.break_glass_unseal,break_glass_ack=store.break_glass_ack,
 approval_approve=store.approval_approve_as,approval_decline=store.approval_decline_as)
store.approval_approve_as.__doc__=store.approval_approve.__doc__; store.approval_decline_as.__doc__=store.approval_decline.__doc__
UNAUDITED+=('portal_whoami','admins_list','break_glass_status')
# 1.46.0: groups, one-click offboarding and SCIM provisioning (hubstore/groups.py, offboard.py, scim.py; the provider's side is hubweb/scim_web.py).
# Owners and people admins manage groups and offboard; the provisioning tokens and settings are owners' alone. Reading is not written to the older
# portal log; every change is, and the audit trail records them too.
ADMIN.update({f.__name__:f for f in (store.groups_list,store.group_add,store.group_set,store.group_remove,store.group_member_set,store.group_project_set,
 store.person_offboard,store.scim_settings,store.scim_settings_set,store.scim_token_create,store.scim_token_revoke)})
UNAUDITED+=('groups_list','scim_settings')
# 1.48.0: updates from GitHub (hubstore/updates.py). The updater on the hub's computer does the work and talks to the hub only through
# update_bridge.py; the portal shows what it found, decides (Settings, Updates; on a multi-user hub through the approvals inbox) and answers conflicts.
ADMIN.update({f.__name__:f for f in (store.updates_status,store.updates_settings_set,store.update_check_now,store.update_choose)})
UNAUDITED+=('updates_status',)
# 1.51.0: key hygiene (hubstore/key_hygiene.py): the longest life a key may have with replacement reminders, network limits per key, each key's last
# use, replacing a key with a grace period, and one button that revokes every key and app of a person or of the hub account. The owner's in
# Settings, Security, Key hygiene and Connections; people admins replace and revoke people's keys. A computer replaces its own key (key_rotate_own).
ADMIN.update({f.__name__:f for f in (store.key_hygiene_settings,store.key_hygiene_set,store.key_rotate,store.key_nets_set,store.keys_revoke_all)})
UNAUDITED+=('key_hygiene_settings',)
DEVICE['key_rotate_own']=store.key_rotate_own
# 1.52.0: skill and memory review before sync (hubstore/review_rules.py, reviews.py). Waiting skill versions and hub-wide memory changes are items
# in the approvals inbox above (approval_approve and approval_decline decide them, the rules are approval_rule_set's kinds skills, memories and
# review_trust); review_diff shows what a yes would change. Reading it is not written to the older portal log.
ADMIN['review_diff']=store.review_diff
UNAUDITED+=('review_diff',)
# 1.54.0: usage, cost and budgets (hubstore/usage_cost.py): the tokens and cost agents report, the monthly view and its CSV export on the Status
# page, model prices, soft monthly budgets and storage quotas. Computers and apps report what they used (usage_tokens_report: the client's hooks)
# and read their own (usage_mine). Reading the view is not written to the older portal log; an export is.
ADMIN.update({f.__name__:f for f in (store.usage_cost,store.usage_cost_export,store.usage_cost_settings,store.usage_cost_settings_set,store.usage_price_set,
 store.usage_budget_set,store.usage_budget_remove,store.storage_quota_set,store.storage_quota_remove,store.usage_backfill_request)})
UNAUDITED+=('usage_cost','usage_cost_settings')
DEVICE.update(usage_tokens_report=store.usage_tokens_report,usage_mine=store.usage_mine)
# 1.55.0: retention, legal holds and data export (hubstore/holds.py, hubstore/data_rules.py): Settings, Data. Reading the tab is not written to
# the older portal log; every change, export and delete is.
ADMIN.update({f.__name__:f for f in (store.data_settings,store.data_retention_set,store.legal_hold_place,store.legal_hold_end,store.legal_hold_copies_clear,
 store.project_export,store.person_export,store.project_data_delete,store.person_data_delete)})
UNAUDITED+=('data_settings',)
# 1.56.0: restore one project or one person from a backup (hubstore/restores.py): Settings, Data, Restore from a backup. Listing the copies is not
# written to the older portal log; opening one, every preview and every restore is (a preview reads a whole project out of a backup).
ADMIN.update({f.__name__:f for f in (store.restore_sources,store.restore_open,store.project_restore,store.person_restore)})
UNAUDITED+=('restore_sources',)
# 1.59.0: event webhooks and chat actions (hubstore/webhooks.py, chat_actions.py; the chat apps' side is hubweb/chat_web.py): Settings, Integrations.
# Owners manage them; every admin may link their own chat account (chat_link_code, as the one signed in). Reading is not written to the older
# portal log; every change is, and the audit trail records them too, never with an address, a secret or a code (audit_web.SECRET_WORDS).
ADMIN.update({f.__name__:f for f in (store.webhooks_list,store.webhook_add,store.webhook_set,store.webhook_secret_rotate,store.webhook_remove,store.webhook_test,
 store.chat_settings,store.chat_settings_set,store.chat_link_code,store.chat_links_list,store.chat_link_remove,store.chat_digest_send_now)})
UNAUDITED+=('webhooks_list','chat_settings','chat_links_list')
# 1.60.0: the two-way Git link (hubstore/git_link.py, git_remote.py): a project's Settings tab, Git link. Owners manage it; the token is sealed and
# never shown. Agents read the link and propose changes (OPS below: git_link_status, git_propose); approving a request is the approvals inbox's.
ADMIN.update({f.__name__:f for f in (store.git_links_list,store.git_link_get,store.git_link_set,store.git_link_remove,store.git_link_pause,store.git_link_sync_now,store.git_link_resolve)})
UNAUDITED+=('git_links_list','git_link_get')
OPS.update(git_link_status=store.git_link_status,git_propose=store.git_propose)   # the hub names the key (server._rpc_args)
# 1.61.0: the agent board (hubstore/board.py): the Board (its own view since 1.62.0). Owners manage the roster, settings and controller (its key is sealed and never
# shown); computers and apps add tasks, read the board and report how much usage their agents have left; the hub hands the work out as quick
# tasks. Agents' last results (agent_status results) and the owner's reply to one (agent_reply: a quick task back to that key).
ADMIN.update({f.__name__:f for f in (board_insights,store.board_settings,store.board_settings_set,store.board_agent_set,store.board_agent_remove,store.board_usage_set,
 store.board_task_add,store.board_list,store.board_task_get,store.board_task_set,store.board_task_fix,store.board_task_remove,store.board_controller_test,
 store.board_run_now,store.board_agents,store.agent_results_list,store.agent_reply,store.board_agent_order,store.board_task_reply,store.board_completed)})   # 1.79.0: board_agent_order; 1.81.0: board_task_reply; 1.89.0: board_completed
UNAUDITED+=('board_insights','board_settings','board_list','board_task_get','board_agents','agent_results_list','board_completed')
DEVICE.update(board_add=store.board_add,board_list=store.board_list,board_completed=store.board_completed,board_task_get=store.board_task_get,usage_left_report=store.usage_left_report,
 usage_limit_hit=store.usage_limit_hit)   # device_id: the calling key; 1.81.0: usage_limit_hit
# 1.87.0: the tools board work needs, approved per project (hubstore/board_tools.py). Approving is the approvals inbox's (approval_approve, kind
# tools); the portal edits a waiting list and takes a tool off a project. Any key that may read a project reads its list (the AI Hub client
# gives Claude Code the approved ones in a board task's folder).
ADMIN.update(board_tools_edit=store.board_tools_edit,project_tools_remove=store.project_tools_remove,project_tools_get=store.project_tools_get)
UNAUDITED+=('project_tools_get',)
DEVICE.update(project_tools_get=store.project_tools_get)
ADMIN.update(board_folder_allow=store.board_folder_allow,board_folder_remove=store.board_folder_remove)   # 1.98.0: folders outside a board task's own
DEVICE.update(board_task_access=store.board_task_access)
# 1.64.0: what agents and models each computer has (hubstore/agent_catalog.py): the client reports them; the board picks its leader and workers from them.
DEVICE.update(agent_models_report=store.agent_models_report)
# 1.65.0: admin API keys (hubstore/admin_api.py; the scripts' side and the metrics endpoint are hubweb/admin_api_web.py): Settings, Security, Admin API.
# Owners make and change keys (a fresh sign-in); on a multi-user hub security admins may revoke and auditors read the list. Reading the list is not
# written to the older portal log; every change is, and the audit trail never keeps a key's secret (audit_web.SECRET_WORDS: token).
ADMIN.update({f.__name__:f for f in (store.admin_api_list,store.admin_api_create,store.admin_api_set,store.admin_api_revoke)})
UNAUDITED+=('admin_api_list',)
# 1.66.0: issue tracker links (hubstore/trackers.py; webhooks: hubweb/tracker_web.py): Settings, Integrations, Issue trackers. Work starts from a Jira
# or Linear issue and what came of it is posted back as a comment. Owners add and change links (a fresh sign-in: tokens and signing secrets are
# sealed and never shown, and the audit trail never keeps them: audit_web.SECRET_WORDS); auditors on a multi-user hub read the list.
ADMIN.update({f.__name__:f for f in (store.tracker_links_list,store.tracker_link_set,store.tracker_link_remove,store.tracker_link_check,store.tracker_poll_now,
 store.tracker_start,store.tracker_item_cancel)})
UNAUDITED+=('tracker_links_list',)
# 1.70.0: which conversation each computer's agents carry on next (hubstore/conversations.py; client aihub-1.31.0): the client reports it, the
# Computers page lists it with a Start fresh button. Reading is not written to the older portal log; a Start fresh is. People see and start
# fresh their own computers' on their own page (hubweb/sso_ops.py); auditors read and security admins may start fresh (hubstore/admins.py).
DEVICE.update(conversations_report=store.conversations_report)
ADMIN.update(conversations_list=store.conversations_list,conversation_fresh=store.conversation_fresh)
UNAUDITED+=('conversations_list',)
# 1.71.0: usage alerts (hubstore/usage_alerts.py): Status, Usage alerts. Rules on usage left, tokens or cost over a day, week or month, a computer
# gone quiet and a busy day, each alerting once per crossing ('usage' alert and webhook category). Owners make and change them; auditors read
# them on a multi-user hub (hubstore/admins.py). People make their own, about their own usage, on their own page (hubweb/sso_ops.py).
# Reading is not written to the older portal log; every change is. usage_cost and usage_cost_export also take a person filter.
ADMIN.update(usage_alerts=store.usage_alerts,usage_alert_set=store.usage_alert_set,usage_alert_remove=store.usage_alert_remove)
UNAUDITED+=('usage_alerts',)
# 1.72.0: Allow from the alert (hubstore/allow_links.py): the removal alert carries a one-time Allow link to the portal's #allow/<token>. Reading
# what a link names is not written to the older portal log; a yes or a no through it is, and the audit trail records it (never the token). A
# yes needs a fresh sign-in (portal_login.STEPUP), as approval_approve; the roles that decide approvals decide these (hubstore/admins.py). People
# who decide in projects they maintain use their own page's me_approval_link and me_approval_link_decide (hubweb/sso_ops.py).
ADMIN.update(approval_link=store.approval_link,approval_link_allow=store.approval_link_allow,approval_link_dismiss=store.approval_link_dismiss)
UNAUDITED+=('approval_link',)
# 1.80.0: the weekly memory check (hubstore/memory_check.py): Settings, Skills and memories. Once a week it runs the memory tidy-up queue and sends
# a short summary ('memories' alert and webhook category); it only proposes, people keep, edit or delete. Owners change it and run it now;
# reading it and its past checks is not written to the older portal log. On a multi-user hub people get their own check on their own page.
ADMIN.update(memory_check_settings=store.memory_check_settings,memory_check_settings_set=store.memory_check_settings_set,
 memory_check_now=store.memory_check_now,memory_check_log=store.memory_check_log)
UNAUDITED+=('memory_check_settings','memory_check_log')
# 1.84.0: README refresh on version rises (hubstore/readme_refresh.py, docs/readme-refresh.md): a project's Settings tab, README refresh. When a
# save raises the version, an available agent on the board refreshes the README and the Git link holds its push until it is saved. Owners change
# it, refresh now, let the push go without waiting, and answer a refresh that asks for a rebuild. Reading is not written to the older portal log.
ADMIN.update({f.__name__:f for f in (store.readme_refresh_get,store.readme_refresh_set,store.readme_refresh_now,store.readme_refresh_release,store.readme_refresh_rewrite)})
UNAUDITED+=('readme_refresh_get',)
# 1.90.0: the dependency tracker (hubstore/deps.py, docs/dependencies.md): a project's Settings tab, Dependencies. Owners keep the list (by hand,
# from the project's files, or a scan on the board), choose when it is checked (after a save, on a schedule, both or by hand) and mute an issue.
# Any key that may read a project reads its list (project_deps_get, also an MCP tool). Reading is not written to the older portal log.
ADMIN.update({f.__name__:f for f in (store.deps_get,store.deps_set,store.deps_entry_set,store.deps_entry_remove,store.deps_mute,store.deps_read_files,
 store.deps_find,store.deps_check_now,store.project_deps_get)})
UNAUDITED+=('deps_get','project_deps_get')
DEVICE.update(project_deps_get=store.project_deps_get)
# 1.92.0: widgets (hubstore/widgets.py, docs/widgets.md, static/js/widgets.js): the panels at the top of Projects and Status, which each person
# arranges and builds for themselves. Every admin role reads and arranges its own pages and builds on what it may read (hubstore/admins.py
# _EVERY); sharing a widget and the hub-wide settings are owners' (deny by default). Reading and arranging your own page are not written to the
# older portal log; building, deleting, sharing and the hub-wide settings are. People do the same on their own page (hubweb/sso_ops.py).
ADMIN.update({f.__name__:f for f in (store.widgets_get,store.widget_save,store.widget_delete,store.widget_layout_set,store.widget_layout_reset,
 store.widget_share,store.widgets_hub_set)})
UNAUDITED+=('widgets_get','widget_layout_set','widget_layout_reset')
# 1.93.0: changes that wait for review (hubstore/proposals.py, docs/proposed-changes.md): a project's Settings tab, Changes wait for review.
# Owners (and security admins) turn it on and say which keys, computers, agents, people and groups must propose; any key that may save proposes
# (propose_change), reads its own proposals and withdraws one; approving is the approvals inbox's (approval_approve, kind change), and review_diff
# shows what a yes would change. Reading the rule is not written to the older portal log.
ADMIN.update(change_review_get=store.change_review_get,change_review_set=store.change_review_set)
UNAUDITED+=('change_review_get',)
OPS.update(propose_change=store.propose_change,proposals_mine=store.proposals_mine,proposal_withdraw=store.proposal_withdraw)   # the hub names the key (server._rpc_args)
# 1.94.0: the setup guide (hubweb/setup_guide.py, static/setup-guide.html, docs/setup-guide.md): Settings, General, Setup guide, and the front
# page's offer on a fresh hub. It walks the owner through the choices a new hub starts with; every button calls the setting's own operation, so
# the guide itself only remembers which steps were kept, changed or skipped. Owners only (deny by default). Reading it is not written to the
# older portal log; a mark and finishing it are.
# 1.95.0: checks before a save goes live (hubstore/live_checks.py, docs/live-checks.md): a project's Settings tab, Checks before going live, and
# the hub-wide checks in Settings, Projects. Owners and security admins set them; an auditor reads them. Agents see a revision's checks in
# deploy_status (live_checks). Reading them is not written to the older portal log.
# 1.101.0: sharing a project with another hub (hubstore/peer_hubs.py, docs/peer-hubs.md): the project's Settings tab, Share with another hub. The host
# shares (a key limited to the project, shown once in a code); the other hub links with that code and keeps both sides in step. Owners manage both.
ADMIN.update({f.__name__:f for f in (store.peer_share_create,store.peer_shares_list,store.peer_share_set,store.peer_share_remove,store.peer_link_get,store.peer_links_list,
 store.peer_link_set,store.peer_link_remove,store.peer_link_pause,store.peer_link_sync_now,store.peer_link_resolve)})
UNAUDITED+=('peer_shares_list','peer_link_get','peer_links_list')
ADMIN.update({f.__name__:f for f in (store.live_checks_get,store.live_checks_set,store.live_checks_hub_get,store.live_checks_hub_set,store.live_checks_run_now)})
UNAUDITED+=('live_checks_get','live_checks_hub_get')
# 1.96.0: the clash screen (hubstore/clashes.py, docs/clashes.md, static/clashes.html): merged saves refused on clashing lines are kept; owners and
# security admins read them and pick what to keep (landing and dropping are the approvals inbox's, kind clash); an auditor reads them. A key reads
# and withdraws its own kept clashes. Reading is not written to the older portal log; picks are.
ADMIN.update(clashes_list=store.clashes_list,clash_get=store.clash_get,clash_pick=store.clash_pick)
UNAUDITED+=('clashes_list','clash_get')
OPS.update(clashes_mine=store.clashes_mine,clash_withdraw=store.clash_withdraw)   # the hub names the key (server._rpc_args)
from hubweb import setup_guide as _setup_guide   # noqa: E402 (here, beside the other 1.9x operations)
ADMIN.update(_setup_guide.ADMIN)
UNAUDITED+=_setup_guide.UNAUDITED
# 1.99.0: secrets stay on computers (hubstore/project_secrets.py, docs/secrets.md): a project's Settings tab, Secrets it needs, and the hub-wide
# names in Settings, Security. The hub keeps names only, never a value; each computer fills them from its own store when an agent or a command
# runs there for the project (client aihub-1.39.0, aihub.py secrets). Owners and security admins change the names; an auditor reads them. Any key
# that may open a project reads its names (project_secrets_get, also an MCP tool); a computer asks which it may fill (secret_names_for) and says
# which it has (secret_presence_report), never a value. Reading is not written to the older portal log.
ADMIN.update({f.__name__:f for f in (store.project_secrets_get,store.project_secrets_set,store.hub_secrets_get,store.hub_secrets_set)})
UNAUDITED+=('project_secrets_get','hub_secrets_get')
DEVICE.update(project_secrets_get=store.project_secrets_get,secret_names_for=store.secret_names_for,secret_presence_report=store.secret_presence_report)
# 1.100.0: plugins (hubstore/plugins.py, docs/plugins.md, static/js/plugins.js): Settings, Plugins. Owners install, turn on (approving each
# permission), set up, update and remove; security admins may turn a plugin, or every plugin, off; auditors and security admins read the list
# (hubstore/admins.py). A computer asks what a bundled plugin (the Agent Kit) puts on it with plugin_computer_get (the hub names the key).
# Reading the list is not written to the older portal log.
ADMIN.update({f.__name__:f for f in (store.plugins_list,store.plugin_check,store.plugin_install,store.plugin_turn_on,store.plugin_turn_off,store.plugin_remove,
 store.plugin_settings_set,store.plugin_update_check,store.plugin_update_apply,store.plugins_hub_set,store.plugin_job_run_now,store.plugin_agent_task)})
UNAUDITED+=('plugins_list',)
DEVICE.update(plugin_computer_get=store.plugin_computer_get)
# 1.107.0: accounts (hubstore/accounts.py, docs/accounts.md, static/js/account.js, static/js/prefs-sync.js): every hub is user-based. Settings,
# General, Your account: your account's keys (computers and apps, renamed here), and whether your look and view choices follow you between devices
# (each browser copies them with account_prefs_set and picks up the others' with account_prefs_get). Every admin role does this for its own
# account (hubstore/admins.py _EVERY); the rules for people on a multi-user hub are owners' (accounts_settings_set, deny by default). A person does
# the same on their own page (hubweb/sso_ops.py), and any client or app key reads its own account (account_mine, also an MCP tool). Reading and
# syncing are not written to the older portal log; renaming a key, the sync switch, clearing and the rules are.
ADMIN.update({f.__name__:f for f in (store.account_get,store.account_set,store.account_key_rename,store.account_prefs_get,store.account_prefs_set,
 store.account_prefs_clear,store.accounts_settings_set)})
UNAUDITED+=('account_get','account_prefs_get','account_prefs_set')
DEVICE.update(account_mine=store.account_mine)
