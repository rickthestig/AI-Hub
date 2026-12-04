"""What /api/rpc may call. OPS: any key. DEVICE: client keys, acting as themselves (the hub fills in device_id). ADMIN: the portal.
server.py adds hub_status to OPS, because it reports the server version."""
import store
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
# Operations that act as the calling device. The hub fills in device_id from the authenticated key; anything the caller sends for it is ignored.
DEVICE={f.__name__:f for f in (store.blob_finish,store.usage_report,store.agent_status_report,store.device_register,store.device_enroll,store.tasks_claim,store.tasks_report,store.handoff_create,store.handoffs_pending,store.handoff_claim,store.handoff_report,store.handoffs_sent,store.alerts_pending,
 store.prompt_handoff_create,store.prompt_handoffs_poll,store.prompt_handoff_claim,store.prompt_handoff_report,store.prompt_handoff_reply,store.prompt_handoff_get,store.prompt_handoffs_sent,store.prompt_handoff_withdraw,
 store.upload_part,store.skill_sync,store.skill_follow,store.skill_unfollow,store.skill_used,
 store.blob_signature)}   # block fingerprints for sending or fetching only the changed parts of a file (hubstore/blob_delta.py)
ADMIN={f.__name__:f for f in (store.tokens_list,store.tokens_create,store.tokens_revoke,store.gc_blobs,store.device_unbind,store.home_set,store.home_unset,store.skill_delete,skill_import.skill_import_git,skill_import.skill_add,create_device_bundle,
 store.checkpoints_prune,store.project_archive,store.project_delete,store.handoff_cancel,store.project_protect,store.project_limit,store.access_grant,store.device_restrict,store.access_list,store.backup_now,store.backups_list,store.device_mode_set,store.key_policy,store.audit_list,store.usage_list,store.agent_status_list,store.retention_set,store.memory_catalog,store.update_request,
 store.prompt_handoffs_list,store.prompt_handoff_cancel,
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
 store.notify_target_remove,store.notify_test)})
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
 return dict(store.audit_trail_settings(),not_written=audit_web.FAILED[0])
def audit_trail_settings_set(reads=None,keep_days=None,max_rows=None,syslog=None,webhook=None):
 """Admin: change the audit trail's settings (hubstore/audit_trail.audit_trail_settings_set)."""
 from hubweb import audit_web
 out=store.audit_trail_settings_set(reads,keep_days,max_rows,syslog,webhook); audit_web.forget()
 return dict(out,not_written=audit_web.FAILED[0])
audit_trail_settings.__doc__=store.audit_trail_settings.__doc__; audit_trail_settings_set.__doc__=store.audit_trail_settings_set.__doc__
ADMIN.update(audit_trail_list=store.audit_trail_list,audit_trail_export=store.audit_trail_export,audit_trail_verify=store.audit_trail_verify,
 audit_trail_settings=audit_trail_settings,audit_trail_settings_set=audit_trail_settings_set,audit_trail_forward_test=store.audit_trail_forward_test)
UNAUDITED+=('audit_trail_list','audit_trail_verify','audit_trail_settings')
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
 store.usage_budget_set,store.usage_budget_remove,store.storage_quota_set,store.storage_quota_remove)})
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
