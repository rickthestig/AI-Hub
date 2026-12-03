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
 store.upload_part,store.skill_sync,store.skill_follow,store.skill_unfollow,store.skill_used)}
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
