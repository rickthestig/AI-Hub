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
from hubweb.help_docs import OPS as HELP_OPS

OPS={f.__name__:f for f in (store.list_projects,store.create_project,store.get_project,store.read_file,store.checkpoint,store.memory_search,store.memory_save,store.memory_delete,store.file_sizes,store.search_files,store.search_context,store.blobs_missing,store.devices_list,store.homes_list,store.task_create,store.tasks_list,store.skill_search,store.skill_get,store.skill_read_file,store.skill_catalog,store.skill_tags_list,
 store.diff_revisions,store.restore_revision,store.project_stats,store.project_rule,store.handoffs_list,store.computers_list,store.blob_parts,
 store.patch_files,store.deploy_status,store.deploy_log,store.memory_find,store.brief_me,store.memory_history,   # memory_history: 1.229.0 (hubstore/memory_history.py); the hub names the caller
 store.project_state,store.project_state_configure,store.project_notes_merge,store.memory_stale,store.start_page,store.start_page_write,   # start_page: 1.123.0 (hubstore/start_page.py)
 store.graph_view,store.graph_trace,store.graph_compare,   # 1.170.0: the project knowledge graph (hubstore/graph.py); the hub names the caller
 store.impact_map,store.impact_check,store.impact_use_set,store.impact_use_remove,store.impact_flag_set,store.impact_flag_board,   # 1.124.0: the impact map (hubstore/impact.py); the hub names the caller (server._rpc_args)
 store.file_history,store.file_versions,store.changes_since,store.teamwork_settings,   # per-file versions and partial sync (hubstore/file_versions.py), teamwork settings
 store.lock_files,store.unlock_files,store.locks_list,   # file and section locks (hubstore/locks.py): the hub names the holder's key (server._rpc_args)
 store.scratchpad_post,store.scratchpad_read,store.check_interference,   # the agent scratchpad and the interference check (hubstore/scratch.py), the same way
 store.project_members,store.project_member_set,store.lock_break)}   # project members and breaking a lock: the portal, and maintainers' keys on a multi-user hub (hubstore/users.py)
OPS['client_files']=client_files; OPS['client_latest']=client_latest
if hasattr(store,'project_activity_summary'): OPS['project_activity_summary']=store.project_activity_summary
OPS['file_lines']=store.file_lines; OPS['line_history']=store.line_history   # hub 1.293.0: who wrote each line of a file, with the rights of read_file (hubstore/file_lines.py)
OPS['project_rename']=store.project_rename   # hub 1.218.0: a project's name and description; the portal's owners, and on a multi-user hub the project's maintainers (hubstore/projects.py). Not an MCP tool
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
def prompt_handoff_send(prompt,to='',agent='',files=None,_actor=None):
 """Admin (portal): hand a task (a prompt alone) to a computer or a connector; recorded as coming from the web portal, which shows the reply."""
 if not files: return store.prompt_handoff_create('web',prompt,to,agent)
 from hubstore import ask_files   # 1.241.0: ids talk_file_put gave; the task goes only to a computer that can take them
 files=ask_files.files_check(files); owner=(_actor or {}).get('user') or ''
 return dict(store.prompt_new('web',prompt,to,agent,files=True,link=lambda c,id: ask_files.files_attach(c,owner,files,'h:'+id)),files=len(files))
def prompt_handoff_read(id):
 """Admin (portal): one prompt handoff with its whole prompt and reply."""
 with store.connect() as c:
  if c.execute('SELECT 1 FROM text_runs WHERE handoff=?',(id,)).fetchone(): raise ValueError('No such prompt handoff')   # 1.252.0: a text run holds what one person may read; its own page shows it to them
 return store.prompt_handoff_get('web',id)
ADMIN.update(prompt_handoff_send=prompt_handoff_send,prompt_handoff_read=prompt_handoff_read)
ADMIN.update(LOGIN_OPS); ADMIN.update(PORTAL_OPS)  # connector sign-in setup (password + TOTP, passkeys): the portal only
ADMIN.update(LOOK_OPS)  # portal look: animated or classic (hubweb/portal_look.py)
ADMIN.update(project_history=store.project_history); UNAUDITED+=('project_history',)   # 1.231.0: older revisions for the portal's History (hubstore/projects.py); keys read a project's history with get_project
ADMIN.update(HELP_OPS); UNAUDITED+=tuple(HELP_OPS)   # 1.225.0: the hub's own guides read in the portal's Help, an allow-list of docs/ (hubweb/help_docs.py)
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
# 1.150.0: automation recipes on routines (hubstore/recipes.py): preview and the runs read only; Send for review and Undo change approvals.
ADMIN.update({f.__name__:f for f in (store.recipe_choices,store.recipe_preview,store.recipe_runs,store.recipe_propose,store.recipe_undo)})
UNAUDITED+=('recipe_choices','recipe_preview','recipe_runs')
# 1.151.0: portable profiles (hubstore/profiles.py, docs/profiles.md, static/js/profiles.js; Settings, General, Profiles). Owners only: export,
# starters and checking read; loading and rolling back need a fresh sign-in (portal_login.STEPUP) and are recorded in the audit trail.
ADMIN.update({f.__name__:f for f in (store.profile_export,store.profile_starters,store.profile_check,store.profile_apply,store.profile_versions,store.profile_rollback)})
UNAUDITED+=('profile_export','profile_starters','profile_check','profile_versions')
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
# 1.281.0: FIPS mode (hubstore/fips.py, docs/fips.md): what module does the cryptography, and getting the password ready for one (fresh sign-in).
from hubstore.fips import fips_prepare, fips_status  # noqa: E402
ADMIN.update(fips_status=fips_status,fips_prepare=fips_prepare); UNAUDITED+=('fips_status',)
def prompt_handoffs_list(limit: int=30,waiting_first: bool=False,_actor=None):
 """Admin: recent prompt handoffs, newest first, with the start of each prompt and reply; one a routine sent names it (routine)."""
 rows=store.prompt_handoffs_list(limit,waiting_first); names=store.routine_names([r['id'] for r in rows])
 for r in rows:
  if r['id'] in names: r['routine']=names[r['id']]
 from hubstore import ask_files, talks   # 1.241.0: the conversation of yours it is in, whether you may go on from it, and its files
 mine=talks.talk_ids((_actor or {}).get('user') or '',[r['id'] for r in rows])
 with store.connect() as c:
  board={r[0] for r in c.execute("SELECT handoff FROM board_tasks WHERE handoff<>''")}; taken={r[0] for r in c.execute('SELECT handoff FROM talk_turns')}
  for r in rows:
   if r['id'] in mine: r['talk']=mine[r['id']]
   elif r['from_device']=='web' and not r['project'] and not r['background'] and r['status'] in ('answered','failed') and r['id'] not in board and r['id'] not in taken: r['goes_on']=True
   files=ask_files.files_view(c,'h:'+r['id'])
   if files: r['files']=files
 return rows
ADMIN['prompt_handoffs_list']=prompt_handoffs_list
# Search across everything (hubstore/search_all.py): the portal's Projects search ("Everything") and Jump to. A read, so not audit-logged.
ADMIN['search_everything']=store.search_everything
UNAUDITED+=('search_everything',)
# 1.169.0: the "Similar results" under the Projects search and the Skills and Memories filters (search by meaning, hubstore/meaning.py).
ADMIN['search_similar']=store.search_similar
UNAUDITED+=('search_similar',)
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
# 1.332.0: invite someone with a link (hubweb/invite_ops.py, docs/invite-links.md). The switch is the hub's own account's, making a link the owners'; people read
# and change their own passkeys as PERSON (sso_ops.py). Looking is not audited; the pages behind a link write to the audit trail themselves (hubweb/invite_web.py).
from hubweb.invite_ops import ADMIN as INVITE_ADMIN, UNAUDITED as INVITE_UNAUDITED
ADMIN.update(INVITE_ADMIN); UNAUDITED+=INVITE_UNAUDITED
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
# 1.282.0: sign-in rules (hubstore/signin_rules.py): the use notice, session times and number, passkeys only, checks on a new password and unused people.
ADMIN.update({f.__name__:f for f in (store.signin_rules_get,store.signin_rules_set)})
UNAUDITED+=('signin_rules_get',)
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
# 1.121.0: screenshots in the board's UI review (hubstore/board_shots.py): a worker's client sends the before and after pictures of the pages
# its claimed work changed, a reviewer's client fetches the ones for the review it claimed, and the task pop-up reads one at a time.
DEVICE.update(board_shot_put=store.board_shot_put,board_shots_for_review=store.board_shots_for_review)
ADMIN.update(board_shot_read=store.board_shot_read)
UNAUDITED+=('board_shot_put','board_shots_for_review','board_shot_read')
# 1.122.0: watch and steer running board work (hubstore/board_live.py, static/js/board_live.js): a worker's client sends what its agent prints
# (cleaned of secrets), the task pop-up shows it live, and the owner nudges, pauses, resumes or takes over the work. Watching and the client's
# reports are not written to the older portal log (they come every few seconds); every steer is.
DEVICE.update(prompt_handoff_live=store.prompt_handoff_live)
ADMIN.update(board_live_get=store.board_live_get,board_steer=store.board_steer)
UNAUDITED+=('prompt_handoff_live','board_live_get')
ADMIN.update(board_stamp=store.board_stamp,board_pickup_timings=store.board_pickup_timings)   # 1.141.0: redraw the board when it changes; step timings
UNAUDITED+=('board_stamp','board_pickup_timings')
# 1.134.0: Move to review and skip review (hubstore/board_fast.py): board_task_set to_review and skip_review cover a task or an item; these two set
# and read skip review for a whole project. A project that requires review (the review- checks preset) still gets it.
ADMIN.update(board_skip_project_set=store.board_skip_project_set,board_skip_projects=store.board_skip_projects)
UNAUDITED+=('board_skip_projects',)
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
# Conversation carrying (hubstore/conversation_carry.py, docs/conversation-carry.md; client aihub-1.86.0): a handoff may take the sending computer's
# conversation along, sealed for the receiving computer, when the project allows it (off by default). The computer's own key publishes its
# public key, sends and fetches (server.py COMPUTER_ONLY); owners turn a project on or off and withdraw one waiting; auditors read the list.
DEVICE.update({f.__name__:f for f in (store.conversation_key_set,store.handoff_conversation_keys,store.handoff_conversation_put,store.handoff_conversation_get)})
ADMIN.update(conversation_carry_get=store.conversation_carry_get,conversation_carry_set=store.conversation_carry_set,conversation_carry_withdraw=store.conversation_carry_withdraw)
UNAUDITED+=('conversation_carry_get',)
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
# 1.114.0: the weekly digest of agent work (hubstore/weekly_digest.py): Status, Weekly digest. Owner only (in no admin role): it reads every
# project's saves, board, hand-offs and approvals. Sending it now and changing its settings are audited; reading it is not.
ADMIN.update(weekly_digest_settings=store.weekly_digest_settings,weekly_digest_settings_set=store.weekly_digest_settings_set,
 weekly_digest_preview=store.weekly_digest_preview,weekly_digest_now=store.weekly_digest_now,weekly_digest_log=store.weekly_digest_log,
 weekly_digest_get=store.weekly_digest_get)
UNAUDITED+=('weekly_digest_settings','weekly_digest_preview','weekly_digest_log','weekly_digest_get')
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
# 1.244.0: pages of widgets people make (hubstore/widget_pages.py, static/js/widget-pages.js): every admin role makes, names, orders and removes its
# own; sharing one is owners' (deny by default). The order of your tabs is a view setting, not written to the older portal log.
ADMIN.update({f.__name__:f for f in (store.widget_page_save,store.widget_page_tabs,store.widget_page_remove,store.widget_page_share)})
UNAUDITED+=('widget_page_tabs',)
# 1.214.0: Undo for deletes (hubstore/undo.py, static/js/undo.js): what the portal's delete of a memory, routine, widget or lesson kept comes
# back with undo_restore. Any admin role may call it (admins._EVERY) and the store decides: a widget only for the person who deleted it,
# the rest only for owners. It changes things, so it is written to the audit log like the delete it takes back.
ADMIN['undo_restore']=store.undo_restore
# 1.328.0: the bin of deleted projects (hubstore/project_bin.py, static/js/project-bin.js, docs/project-bin.md): owners', like the delete. Looking is not audited.
ADMIN.update({f.__name__:f for f in (store.project_bin_list,store.project_bin_back,store.project_bin_remove)})
UNAUDITED+=('project_bin_list',)
# 1.215.0: memory housekeeping (hubstore/memory_keep.py, static/js/memory-keep.js): rename, move, one action on several memories and
# import with a preview. Owners' (deny by default for the narrower admin roles), run as the portal and written to the audit log.
ADMIN.update({f.__name__:f for f in (store.memory_rename,store.memory_move,store.memory_batch,store.memory_import)})
# 1.229.0: memory history (hubstore/memory_history.py, docs/memories.md): recently deleted memories, bringing back an earlier version and removing
# the versions for good. Owners' (deny by default); reading one memory's versions is memory_history, for any key that may read the memory.
ADMIN.update({f.__name__:f for f in (store.memory_deleted,store.memory_version_restore,store.memory_history_clear)})
UNAUDITED+=('memory_deleted',)
# 1.234.0: signs of planted instructions in the texts agents share (hubstore/planted.py, planted_marks.py, docs/planted-instructions.md): the list in
# Settings, Security, Texts to look at (security admins and auditors read it without excerpts), "It's fine" and the hold, both owners' alone.
# Reading the list is not written to the older portal log.
ADMIN.update({f.__name__:f for f in (store.planted_list,store.planted_fine,store.planted_settings_set)})
UNAUDITED+=('planted_list',)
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
# 1.113.0: data collector plugins (hubstore/plugin_data.py): owners make or remove a plugin's read key and look at what it would read (Preview);
# security admins may remove a key. The key itself reads only over GET /remote/plugin-data (hubweb/plugin_data_web.py), never here.
ADMIN.update({f.__name__:f for f in (store.plugin_data_key_new,store.plugin_data_key_remove,store.plugin_data_preview)})
UNAUDITED+=('plugin_data_preview',)
DEVICE.update(plugin_computer_get=store.plugin_computer_get)
# 1.116.0: read-only share links (hubstore/share_links.py, docs/share-links.md, static/js/share-links.js): project Settings, Share links and
# Settings, Security, Share links. Owners turn them on, make, change and copy links (making and changing one asks for a fresh sign-in,
# portal_login.STEPUP); owners and security admins turn them off or remove one; auditors and security admins read the list and the views.
# The page itself opens only with the link's token over GET /remote/share/<token> (hubweb/share_web.py), never here.
ADMIN.update({f.__name__:f for f in (store.share_links_get,store.share_links_hub_set,store.share_link_create,store.share_link_set,store.share_link_off,
 store.share_link_remove,store.share_link_copy,store.share_link_visits,store.share_link_preview)})
UNAUDITED+=('share_links_get','share_link_visits','share_link_preview')
# 1.118.0: compliance evidence (hubstore/compliance.py, docs/compliance-evidence.md, static/js/compliance.js): Settings, Security, Compliance evidence.
# Owners, security admins and auditors make a report of what the hub's own settings and records show for SOC 2 and NIST SP 800-53 (FedRAMP
# High), and read the ones kept. Making one changes no setting and is in the audit log; reading them is not.
ADMIN.update({f.__name__:f for f in (store.compliance_report,store.compliance_reports_list,store.compliance_report_get)})
UNAUDITED+=('compliance_reports_list','compliance_report_get')
# 1.119.0: the lessons loop (hubstore/lessons.py, docs/lessons.md, static/js/lessons.js): Board, Lessons. What board reviews keep asking agents to
# fix is offered back as a memory or a skill change; owners keep (as suggested or edited) or drop each one, and auditors and security admins
# read them. Changing its settings (auto keeps offers by themselves) asks for a fresh sign-in. Approvals (kind lesson) can keep one as suggested.
ADMIN.update({f.__name__:f for f in (store.board_lessons,store.board_lessons_set,store.board_lesson_accept,store.board_lesson_decline)})
UNAUDITED+=('board_lessons',)
# 1.124.0: the impact map's hub-wide settings (hubstore/impact.py, docs/impact-map.md): owners; auditors and security admins may read them.
ADMIN['impact_settings']=store.impact_settings
# 1.126.0: detection rules (hubstore/detections.py, docs/detections.md, static/js/detections.js): Settings, Security, Detections. Rules read the
# audit trail and open a case when an agent does something risky; owners, security admins and auditors read cases, owners and security admins
# acknowledge, close (with a note), mute and change the rules. Portal only: no agent key reads or closes a case. Reading them is not audited.
ADMIN.update({f.__name__:f for f in (store.detection_settings,store.detection_settings_set,store.detection_cases,store.detection_case_get,
 store.detection_case_set,store.detection_mute_remove,store.detection_test)})
UNAUDITED+=('detection_settings','detection_cases','detection_case_get')
# 1.127.0: the agent flight recorder (hubstore/flight_recorder.py, docs/flight-recorder.md, static/js/flight-recorder.js): Settings, Security, Flight
# recorder. Portal only; owners, security admins and auditors read and export, owners change its settings. An export is a change in the audit trail.
ADMIN.update({f.__name__:f for f in (store.flight_settings,store.flight_settings_set,store.flight_list,store.flight_verify,store.flight_export,store.flight_case)})
UNAUDITED+=('flight_settings','flight_list','flight_case')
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
# 1.115.0: each agent's own key (hubstore/agent_keys.py). The computer's own key issues them (server.py refuses agent_key_issue and
# agent_keys_mine to an agent key); the portal lists them and revokes or allows one again (Connections, Agent keys). Owners only for now:
# a narrower admin role lists them (auditor, security) but does not change them.
DEVICE.update(agent_key_issue=store.agent_key_issue,agent_keys_mine=store.agent_keys_mine)
ADMIN.update({f.__name__:f for f in (store.agent_keys_list,store.agent_key_revoke,store.agent_key_allow)})
UNAUDITED+=('agent_keys_list',)
# 1.128.0: signed provenance (hubstore/provenance.py, docs/provenance.md, static/js/provenance.js): every save's signed record of who made it.
# Any key that may read a project reads and checks its records (also MCP tools); the computer's own key registers the keys it signs its requests
# with (server.py refuses it to an agent key). Settings, Security, Signed provenance: owners rotate the hub's key and set require_signed, owners and
# security admins retire a computer's signing key, auditors read.
OPS.update({f.__name__:f for f in (store.provenance,store.provenance_verify,store.provenance_export)})
DEVICE.update(signing_key_set=store.signing_key_set)
ADMIN.update({f.__name__:f for f in (store.provenance_settings,store.provenance_settings_set,store.provenance_key_rotate,store.provenance_signer_retire)})
UNAUDITED+=('provenance_settings',)
# 1.129.0: policy as code (hubstore/policy_code.py, docs/policy-as-code.md, static/js/policy-code.js): the hub's rules as one JSON file.
# Settings, Security, Policy as code: every admin role that reads settings exports, checks a file (with its dry run over recent activity) and
# lists the loaded versions; owners load any section and security admins the sections their role sets (policy_apply, fresh sign-in,
# portal_login.STEPUP). Loading is recorded in the audit trail (the version and the sections it changed; never the file's text).
ADMIN.update({f.__name__:f for f in (store.policy_export,store.policy_check,store.policy_apply,store.policy_versions,store.policy_version_get)})
UNAUDITED+=('policy_export','policy_check','policy_versions','policy_version_get')
# 1.131.0: the OpenCode config board workers use, and its key files (hubstore/opencode_setup.py, docs/opencode-config.md,
# static/js/opencode-config.js; Settings, Infrastructure, OpenCode for board workers). Owners only (no narrower admin role lists them):
# config versions typed, from a file or built by the AI setup on the free DeepSeek model; key files sealed, never shown again (adding and
# removing one needs a fresh sign-in, portal_login.STEPUP). The computer holding board work fetches its config and keys (DEVICE; refused to
# agent keys, server.COMPUTER_ONLY). No MCP tool: the hub's tools stay out of worker containers.
ADMIN.update({f.__name__:f for f in (store.opencode_config_get,store.opencode_config_check,store.opencode_config_save,store.opencode_config_use,store.opencode_config_read,
 store.opencode_key_put,store.opencode_key_use,store.opencode_key_remove,store.opencode_setup_start,store.opencode_setup_get,store.opencode_config_test)})
DEVICE.update(opencode_worker_config=store.opencode_worker_config,opencode_key_fetch=store.opencode_key_fetch)
UNAUDITED+=('opencode_config_get','opencode_config_check','opencode_config_read','opencode_setup_get','opencode_worker_config','opencode_config_test')
# 1.137.0: Codex and Claude Code in the OpenCode worker container, signed in with the account's own plan (hubstore/plan_signins.py,
# docs/plan-signins.md): the computer holding board work fetches the sign-in (a key file of the account) and sends a renewed Codex sign-in
# back. DEVICE only, refused to agent keys (server.COMPUTER_ONLY). Each fetch is recorded with the key file's uses; a renewal is a new version.
DEVICE.update(plan_signin_fetch=store.plan_signin_fetch,plan_signin_return=store.plan_signin_return,plan_signin_failed=store.plan_signin_failed)   # plan_signin_failed: 1.323.0, that sign-in is over
UNAUDITED+=('plan_signin_fetch',)
# 1.140.0: a Codex sign-in of the worker's own, made on one of the account's Docker worker computers with a device code (hubstore/plan_signins.py,
# docs/plan-signins.md, static/js/opencode-config.js). Owners start it (a fresh sign-in: it ends with a new version of CODEX_AUTH_JSON), see
# the link and one-time code and may stop it; the computer reports the code and the sign-in it wrote (DEVICE, refused to agent keys).
ADMIN.update({f.__name__:f for f in (store.plan_signin_login_start,store.plan_signin_login_get,store.plan_signin_login_cancel)})
DEVICE.update(plan_signin_login_report=store.plan_signin_login_report)
UNAUDITED+=('plan_signin_login_get',)
# 1.132.0: search by meaning (hubstore/meaning.py, docs/meaning-search.md, static/js/meaning.js; Settings, Skills and memories, Search by
# meaning). Every admin role that reads sees the status and may try a query; owners turn it on, take the model (a download from
# huggingface.co, or files put in the model folder) and clear the vectors. The searches themselves are the ones agents already call.
ADMIN.update({f.__name__:f for f in (store.meaning_status,store.meaning_try,store.meaning_settings_set,store.meaning_model_get,store.meaning_reindex)})
UNAUDITED+=('meaning_status','meaning_try')
# 1.133.0: the portal's code editor (hubstore/file_edit.py, docs/file-editor.md, static/js/file-editor.js). file_edit_access tells the editor
# whether the caller may save here (read-only otherwise) and whether a save lands or waits for review; the editor then uses patch_files,
# check_interference, lock_files, unlock_files and propose_change, which every key already has. The hub names the caller (server._rpc_args).
OPS['file_edit_access']=store.file_edit_access
# 1.136.0: Docker workers keep themselves up to date (hubstore/worker_deploy.py, docs/worker-updates.md, client/aihubclient/worker_stack.py).
# A computer's own key fetches the stack files this hub carries (refused to agent keys, server.COMPUTER_ONLY); owners see each worker's
# client and stack and turn the automatic updates off or on in Settings, Infrastructure, Docker worker updates (static/js/opencode-config.js).
DEVICE.update(worker_stack_files=store.worker_stack_files)
ADMIN.update({f.__name__:f for f in (store.worker_updates_get,store.worker_updates_set)})
UNAUDITED+=('worker_updates_get',)
# 1.138.0: the skill and plugin marketplace (hubstore/marketplace.py, docs/marketplace.md, static/js/marketplace.js; Settings, Plugins,
# Marketplace). Off by default. Owners publish (choose what to list, make feed keys, hide reviews), add other hubs' marketplaces, install,
# update and review; security admins may turn publishing and browsing off and remove a feed key; auditors and security admins read it.
# Other hubs read the feed and send reviews only with a feed key over /remote/market/... (hubweb/market_web.py), never here.
ADMIN.update({f.__name__:f for f in (store.market_get,store.market_hub_set,store.market_list_add,store.market_list_remove,store.market_review_hide,
 store.market_key_new,store.market_key_remove,store.market_source_add,store.market_source_remove,store.market_source_trust,store.market_browse,
 store.market_preview,store.market_install,store.market_check,store.market_update_apply,store.market_update_skip,store.market_review_send)})
UNAUDITED+=('market_get','market_browse','market_preview')
# 1.142.0: setup discovery and the routing preview (hubstore/setup_discovery.py, docs/setup-discovery.md, static/js/setup-discovery.js;
# Settings, General, Setup). Read-only: it reads the hub's records and asks the board who it would pick; it sends nothing and changes nothing.
ADMIN.update(setup_discovery=store.setup_discovery)
UNAUDITED+=('setup_discovery',)
# 1.144.0: computers look for AI on themselves when an owner allows it (hubstore/setup_found.py, client/aihubclient/local_ai.py,
# docs/setup-discovery.md). The computer's report is its own key's; turning looking on, Rescan and Forget are owners' (audited).
DEVICE.update(setup_found_report=store.setup_found_report)
ADMIN.update({f.__name__:f for f in (store.setup_look_set,store.setup_rescan,store.setup_found_forget)})
# 1.145.0: an owner asks one computer to test one model it found (hubstore/setup_found.py); the computer runs it at its next check-in (audited)
ADMIN.update(setup_test_request=store.setup_test_request)
# 1.147.0: models in a computer's own Ollama behind the owner's confirmation, and limits per computer (hubstore/setup_models.py; audited)
ADMIN.update({f.__name__:f for f in (store.setup_model_job,store.setup_limits_set)})
# 1.149.0: roles and routing without code (hubstore/route_rules.py): the rules the board keeps when it hands out work (set: audited) and a
# dry run of where one kind of work would go (read-only, sends nothing)
ADMIN.update({f.__name__:f for f in (store.setup_route_rules,store.setup_route_rules_set,store.setup_route_dry_run)})
UNAUDITED+=('setup_route_rules','setup_route_dry_run')
# 1.153.0: deploy targets (hubstore/deploy_targets.py, client/aihubclient/docker_deploy.py, docs/deploy-targets.md, static/js/deploy-targets.js):
# a computer that allows Docker deploys reports its stacks with its own key; picking a target, Rescan and Forget are owners' (audited)
DEVICE.update(deploy_found_report=store.deploy_found_report)
ADMIN.update({f.__name__:f for f in (store.deploy_targets_list,store.deploy_target_set,store.deploy_target_unset,store.deploy_rescan,store.deploy_found_forget)})
UNAUDITED+=('deploy_targets_list',)
# 1.154.0: Work Log P0, verify what happened (docs/verified-outcomes.md): the saves in parts a project's deploys waited for
ADMIN.update(release_parts_list=store.release_parts_list)
UNAUDITED+=('release_parts_list',)
# 1.155.0: Work Log P1 (docs/work-log.md): one task's timeline, search, saved filters, exports, the daily list and performance; the portal's
# acknowledgement of the board cards it drew (display latency)
ADMIN.update({f.__name__:f for f in (store.work_log_task,store.work_log_search,store.work_log_export,store.work_log_filter_save,store.work_log_filters,
 store.work_log_filter_remove,store.work_log_daily,store.work_log_performance,store.board_shown,store.project_context_tidy,store.board_lesson_groups,
 store.board_preflight,store.project_health)})
UNAUDITED+=('work_log_task','work_log_search','work_log_export','work_log_filters','work_log_daily','work_log_performance','board_shown',
 'project_context_tidy','board_lesson_groups','board_preflight','project_health')
DEVICE.update(work_log_task=store.work_log_task,work_log_search=store.work_log_search)
# 1.156.0: Work Log P2: capacity across computers, and replay, retry, compare and regression tests from a board task (docs/work-log.md)
ADMIN.update({f.__name__:f for f in (store.board_capacity_view,store.board_replay_plan,store.board_replay_start,store.board_replays,store.board_replay_regression)})
UNAUDITED+=('board_capacity_view','board_replay_plan','board_replays')
# 1.157.0: Work Log P2: recipe flows, impact links and the portfolio, and the hub assistant (docs/recipes.md, docs/impact-map.md, docs/work-log.md)
ADMIN.update({f.__name__:f for f in (store.recipe_flow_get,store.recipe_flow_set,store.recipe_flow_preview,store.recipe_flow_run,store.recipe_flow_runs,
 store.recipe_flow_approve,store.impact_item_set,store.impact_item_remove,store.impact_items,store.impact_trace,store.impact_portfolio,store.hub_assistant_ask)})
UNAUDITED+=('recipe_flow_get','recipe_flow_preview','recipe_flow_runs','impact_items','impact_trace','impact_portfolio','hub_assistant_ask')
DEVICE.update(hub_assistant_ask=store.hub_assistant_ask)
# 1.158.0: Work Log P3: project templates (docs/project-templates.md): the project's Settings tab, Template. Owners keep, apply and roll back
# templates (apply and rollback need a fresh sign-in, portal_login.STEPUP); reading the list, a preview, an export and the history is not
# written to the older portal log.
ADMIN.update({f.__name__:f for f in (store.project_templates,store.project_template_export,store.project_template_save,store.project_template_remove,
 store.project_template_preview,store.project_template_apply,store.project_template_history,store.project_template_rollback)})
UNAUDITED+=('project_templates','project_template_export','project_template_preview','project_template_history')
# 1.159.0: where each project's latest deploy stands, step by step, for Home (hubstore/deploy_steps.py, docs/test-gate.md)
ADMIN.update(deploy_pipelines=store.deploy_pipelines)
UNAUDITED+=('deploy_pipelines',)
# 1.160.0: what a board task's detail asks for, read the way the board reads it (hubstore/board_capacity.py, docs/capacity.md)
ADMIN.update(board_needs_preview=store.board_needs_preview)
UNAUDITED+=('board_needs_preview',)
# 1.162.0: the unattended recovery drill, in a data folder of its own (hubstore/recovery_drill.py, docs/recovery-drill.md); audited
ADMIN.update(recovery_drill_run=store.recovery_drill_run)
# 1.163.0: acceptance criteria for board work (hubstore/acceptance.py, docs/acceptance.md); setting and marking are audited
ADMIN.update(board_acceptance_set=store.board_acceptance_set,board_acceptance_get=store.board_acceptance_get,board_acceptance_mark=store.board_acceptance_mark)
UNAUDITED+=('board_acceptance_get',)
# 1.163.0: private, expiring Docker previews of a board task's candidate (hubstore/previews.py); starting and stopping are audited
ADMIN.update(board_preview_start=store.board_preview_start,board_preview_stop=store.board_preview_stop,board_preview_get=store.board_preview_get,board_previews=store.board_previews)
UNAUDITED+=('board_preview_get','board_previews')
# 1.164.0: model and workflow evaluations from redacted replays (hubstore/evals.py, docs/evaluations.md); saving, running, stopping and adopting are audited
ADMIN.update({f.__name__:f for f in (store.board_eval_set_save,store.board_eval_set_get,store.board_eval_sets,store.board_eval_run,store.board_eval_compare,store.board_eval_stop,store.board_eval_adopt)})
UNAUDITED+=('board_eval_set_get','board_eval_sets','board_eval_compare')
# 1.165.0: release safeguards (hubstore/release_guard.py, docs/release-safeguards.md); setting rules, resuming and sending anyway are audited
ADMIN.update({f.__name__:f for f in (store.release_rules_get,store.release_rules_set,store.release_status,store.release_resume,store.release_send_anyway)})
UNAUDITED+=('release_rules_get','release_status')
# 1.166.0: portable installation checks (hubstore/install_check.py, docs/install-checks.md); starting a rehearsal is audited
ADMIN.update({f.__name__:f for f in (store.install_check_plan,store.install_rehearsal_start,store.install_rehearsal_get,store.install_rehearsals)})
UNAUDITED+=('install_check_plan','install_rehearsal_get','install_rehearsals')
# 1.167.0: scheduled tests on a pinned revision (hubstore/maint_tests.py, docs/scheduled-tests.md); approving, turning on or off and Run now are audited
ADMIN.update({f.__name__:f for f in (store.maint_tests_inventory,store.maint_tests_preview,store.maint_tests_set,store.maint_tests_state,store.maint_tests_run_now,store.maint_tests_get,store.maint_tests_runs)})
UNAUDITED+=('maint_tests_inventory','maint_tests_preview','maint_tests_get','maint_tests_runs')
# 1.168.0: repair proposals verified before approval (hubstore/maint_fix.py, docs/repair-proposals.md); every change is audited
ADMIN.update({f.__name__:f for f in (store.maint_fix_set,store.maint_fix_get,store.maint_fix_view,store.maint_fix_attach,store.maint_fix_ask_board,store.maint_fix_verify,store.maint_fix_close)})
UNAUDITED+=('maint_fix_get','maint_fix_view')
# 1.172.0: the live demonstration on the always-on host (hubstore/run_live.py, docs/run-live.md); start and clean up are audited
ADMIN.update({f.__name__:f for f in (store.run_live_start,store.run_live_get,store.run_live_list,store.run_live_cleanup)})
UNAUDITED+=('run_live_get','run_live_list')
# 1.173.0: the cost ledger, estimates and holds reconciled with reported usage per attempt (hubstore/cost_ledger.py, docs/cost-ledger.md)
ADMIN.update({f.__name__:f for f in (store.cost_ledger,store.cost_ledger_attempt)})
UNAUDITED+=('cost_ledger','cost_ledger_attempt')
# 1.174.0: the decision inbox, one review page per incident (hubstore/decision_inbox.py, docs/decision-inbox.md); deciding stays approval_approve/decline
ADMIN.update({f.__name__:f for f in (store.decision_inbox,store.decision_page,store.decision_defer,store.decision_reopen,store.decision_looked,store.decision_note)})
UNAUDITED+=('decision_inbox','decision_page','decision_looked')
# 1.175.0: automation control per project, what may happen by itself, when, within which spending, and when it stops (hubstore/automation_control.py, docs/automation-control.md)
ADMIN.update({f.__name__:f for f in (store.control_get,store.control_set,store.control_dry_run,store.control_pause,store.control_resume)})
UNAUDITED+=('control_get','control_dry_run')
# 1.176.0: find the revision that broke a scheduled test (hubstore/regress_bisect.py, docs/bisect.md); start and cancel are audited
ADMIN.update({f.__name__:f for f in (store.bisect_estimate,store.bisect_start,store.bisect_get,store.bisect_list,store.bisect_cancel)})
UNAUDITED+=('bisect_estimate','bisect_get','bisect_list')
# 1.177.0: contract rehearsal before approval (hubstore/contracts.py, docs/contracts.md); the check is a read for keys and the portal, a rehearsal is audited
OPS.update(contracts_check=store.contracts_check)
ADMIN.update(contracts_rehearse=store.contracts_rehearse)
# 1.178.0: a fair queue for board work (hubstore/fair_queue.py, docs/fair-queue.md)
ADMIN.update({f.__name__:f for f in (store.queue_view,store.queue_explain,store.queue_settings,store.queue_settings_set)})
UNAUDITED+=('queue_view','queue_explain','queue_settings')
ADMIN['board_task_place']=store.board_task_place   # 1.239.0: your own order for waiting tasks (hubstore/board_places.py)
# 1.179.0: project decisions for agents and their context packets (hubstore/decision_memory.py, docs/project-decisions.md); the hub names the caller
OPS.update({f.__name__:f for f in (store.decision_add,store.decision_withdraw,store.decisions_list,store.decision_packet)})
# 1.180.0: setup packages, one configured project carried to another hub (hubstore/setup_package.py, docs/setup-packages.md)
ADMIN.update({f.__name__:f for f in (store.setup_package_export,store.setup_package_preview,store.setup_package_import,store.setup_package_imports,store.setup_package_undo)})
UNAUDITED+=('setup_package_preview','setup_package_imports')
# 1.181.0: routing shadow runs, a proposed routing policy replayed on recorded hand-outs before adopting it (hubstore/route_shadow.py, docs/routing-shadow.md)
ADMIN.update({f.__name__:f for f in (store.route_shadow_run,store.route_shadow_get,store.route_shadow_list,store.route_shadow_adopt)})
UNAUDITED+=('route_shadow_get','route_shadow_list')
# 1.182.0: support bundles, a redacted incident bundle for bug reports that the hub never sends (hubstore/support_bundle.py, docs/support-bundles.md)
ADMIN.update({f.__name__:f for f in (store.support_bundle_preview,store.support_bundle_export,store.support_bundles)})
UNAUDITED+=('support_bundles',)
# 1.183.0: the merge queue, queued changes tested together in their intended order on temporary revisions (hubstore/merge_queue.py, docs/merge-queue.md)
ADMIN.update({f.__name__:f for f in (store.merge_queue_set,store.merge_queue_add,store.merge_queue_remove,store.merge_queue_order,store.merge_queue_view,store.merge_queue_test)})
UNAUDITED+=('merge_queue_view','merge_queue_test')
# 1.184.0: reproducible workspaces, a failed attempt's inputs reopened on another computer (hubstore/repro.py, docs/repro.md)
ADMIN.update({f.__name__:f for f in (store.repro_plan,store.repro_start,store.repro_get,store.repro_list)})
UNAUDITED+=('repro_plan','repro_get','repro_list')
# 1.185.0: human and agent handoff, a person takes a board task over and hands it back with a correction (hubstore/takeover.py, docs/takeover.md)
ADMIN.update({f.__name__:f for f in (store.takeover_begin,store.takeover_claim,store.takeover_heartbeat,store.takeover_edit,store.takeover_return,store.takeover_cancel,store.takeover_get)})
UNAUDITED+=('takeover_get','takeover_heartbeat')
# 1.186.0: data environments for tests, private fixture instances with their own volumes (hubstore/fixtures.py, docs/fixtures.md)
ADMIN.update({f.__name__:f for f in (store.fixtures_list,store.fixture_instance_create,store.fixture_instance_write,store.fixture_instance_reset,store.fixture_test,store.fixture_instances)})
UNAUDITED+=('fixtures_list','fixture_instances')
# 1.187.0: coordinated releases, one versioned plan across projects, rehearsed in order (hubstore/release_set.py, docs/release-sets.md)
ADMIN.update({f.__name__:f for f in (store.release_set_plan,store.release_set_get,store.release_sets,store.release_set_rehearse,store.release_set_decide)})
UNAUDITED+=('release_set_get','release_sets')
# 1.188.0: the service recovery workspace, failures and alerts correlated into incidents; remediation only on approval (hubstore/incidents.py, docs/incidents.md)
ADMIN.update({f.__name__:f for f in (store.incident_alert,store.incident_scan,store.incident_get,store.incidents_list,store.incident_remediation_propose,store.incident_remediation_approve,store.incident_close)})
UNAUDITED+=('incident_get','incidents_list')
# 1.189.0: desired and actual environments, drift findings, exceptions and an owner-approved reconciliation (hubstore/drift.py, docs/drift.md)
ADMIN.update({f.__name__:f for f in (store.drift_baseline_set,store.drift_check,store.drift_get,store.drift_exception_add,store.drift_exception_remove,store.drift_plan,store.drift_plan_decide)})
UNAUDITED+=('drift_get',)
# 1.190.0: recovery objectives by project and an isolated rehearsal of losing the hub's host (hubstore/continuity.py, docs/continuity.md)
ADMIN.update({f.__name__:f for f in (store.continuity_set,store.continuity_clear,store.continuity_status,store.continuity_rehearse)})
UNAUDITED+=('continuity_status',)
# 1.191.0: shared local inference across consenting GPU hosts, placement and moves, no cloud fallback (hubstore/model_pool.py, docs/model-pool.md)
ADMIN.update({f.__name__:f for f in (store.model_pool_settings,store.model_pool_settings_set,store.model_pool_host_set,store.model_pool_request,store.model_pool_done,store.model_pool_cancel,store.model_pool_tick,store.model_pool_view)})
UNAUDITED+=('model_pool_view','model_pool_settings')
# 1.192.0: delegation between independent hubs, a time-limited job on approved files with one result to a contract (hubstore/peer_jobs.py, docs/peer-jobs.md)
ADMIN.update({f.__name__:f for f in (store.peer_job_create,store.peer_job_revoke,store.peer_job_review,store.peer_jobs_list,store.peer_job_accept,store.peer_job_submit,store.peer_jobs_inbound)})
DEVICE.update({f.__name__:f for f in (store.peer_job_fetch,store.peer_job_result)})   # the job's own key only (checked inside)
UNAUDITED+=('peer_jobs_list','peer_jobs_inbound')
# 1.193.0: plugin development and compatibility: checks before install, a local test hub, update review (hubstore/extension_lab.py, docs/extension-lab.md)
ADMIN.update({f.__name__:f for f in (store.ext_check,store.ext_lab_run,store.ext_runs_list,store.ext_update_review,store.ext_settings,store.ext_settings_set)})
UNAUDITED+=('ext_check','ext_runs_list','ext_update_review','ext_settings')
# 1.194.0: disconnected review and planning: opted-in desktops, offline packs, draft sync with conflicts and access checks (hubstore/offline.py, docs/offline.md)
ADMIN.update({f.__name__:f for f in (store.offline_device_add,store.offline_device_set,store.offline_devices,store.offline_pack,store.offline_sync,store.offline_resolve,store.offline_plan_start)})
UNAUDITED+=('offline_devices','offline_pack')
# 1.206.0: what runs next, one time-ordered preview with zones, computers, estimates and conflicts (hubstore/upcoming.py, UX-18)
ADMIN.update(upcoming_runs=store.upcoming_runs)
# 1.207.0: Request changes on a waiting proposed change, a message to its author apart from deciding (hubstore/decision_inbox.py, UX-20)
ADMIN.update(decision_request_changes=store.decision_request_changes)
# 1.208.0: why a setting has its value: effective value, sources, who may change it, affected work, reset result (hubstore/setting_effective.py, UX-21)
ADMIN.update(setting_effective=store.setting_effective)
UNAUDITED+=('setting_effective',)
UNAUDITED+=('upcoming_runs',)
# 1.242.0: the same as days of a week (hubstore/week.py, docs/week.md); a quick task or saved prompt sent once, later (hubstore/send_later.py,
# docs/send-later.md), and board work that does not go out before a time. Owners only, like quick tasks, routines and the board.
ADMIN.update({f.__name__:f for f in (store.week_runs,store.send_later,store.later_list,store.later_read,store.later_options,store.later_change,store.later_cancel,store.later_now,store.board_not_before_set)})
UNAUDITED+=('week_runs','later_list','later_read','later_options')
# 1.216.0: the provider list for Docker workers (hubstore/worker_providers.py, docs/worker-providers.md, static/js/worker-providers.js;
# Settings, Infrastructure, Model providers for Docker workers). Owners only (no narrower admin role lists them). A provider names a key
# file, never a key. A worker's computer reads which listed models it may be asked to run (DEVICE; names only, no address, no key).
from hubstore import worker_providers as _worker_providers
ADMIN.update({f.__name__:f for f in (_worker_providers.worker_providers_get,_worker_providers.worker_provider_save,_worker_providers.worker_provider_remove)})
DEVICE.update(worker_provider_models=_worker_providers.worker_provider_models)
UNAUDITED+=('worker_providers_get','worker_provider_models')
# 1.233.0: a project's "When this happens, do that" rules (hubstore/event_rules.py, docs/event-rules.md, static/js/event-rules.js): a project's
# Settings tab, and the hub's settings for them in Settings, Projects. Owners make and change them (auditors and security admins read them, deny
# by default for the rest); on a hub for more than one person a project's maintainers do on their own page (hubweb/sso_ops.py me_event_*). A key
# only reads a project's rules (project_event_rules): a rule can start paid work, so no key makes one. Reading and Try it are not audited.
ADMIN.update({f.__name__:f for f in (store.event_rules_get,store.event_rule_save,store.event_rule_switch,store.event_rule_delete,store.event_rule_try,
 store.event_rules_hub_get,store.event_rules_hub_set,store.project_event_rules)})
DEVICE.update(project_event_rules=store.project_event_rules)
UNAUDITED+=('event_rules_get','event_rule_try','event_rules_hub_get','project_event_rules')
# 1.241.0: conversations with an agent, and files with a request (hubweb/talk_ops.py, hubstore/talks.py, hubstore/ask_files.py,
# docs/talk-with-an-agent.md). Owners' in the portal, each their own; people have theirs on their own page (hubweb/sso_ops.py). A computer reads
# the files of a task it has taken and says which agent runs a conversation. Reading is not audited, sending is (never the words).
from hubweb import talk_ops as _talk_ops   # noqa: E402
ADMIN.update(_talk_ops.ADMIN); UNAUDITED+=_talk_ops.UNAUDITED
DEVICE.update(_talk_ops.DEVICE)
# 1.246.0: a running preview opened on another device (hubweb/preview_ops.py, hubstore/preview_open.py, docs/open-previews.md): the switches and opening
# are the owners'; people open those of their projects from their own page (hubweb/sso_ops.py). Opening and closing are audited, looking is not.
from hubweb import preview_ops as _preview_ops   # noqa: E402
ADMIN.update(_preview_ops.ADMIN); UNAUDITED+=_preview_ops.UNAUDITED
# 1.242.0: a rule tried over the past and why it did or did not run (hubstore/rule_tries.py; auditors and security admins read them too), and how a
# recipe's flow starts by itself (hubstore/flow_starts.py, docs/recipes.md): owners only, like routines and flows. Reading and trying are not audited.
ADMIN.update({f.__name__:f for f in (store.event_rule_history,store.event_rule_decisions,store.flow_starts_get,store.flow_starts_set,store.flow_starts_log,store.flow_starts_try)})
UNAUDITED+=('event_rule_history','event_rule_decisions','flow_starts_get','flow_starts_log','flow_starts_try')
# 1.224.0: What's new after an update: the hub's own release notes since a version, for the portal's card (hubstore/release_notes.py)
ADMIN.update(release_notes=store.release_notes)
UNAUDITED+=('release_notes',)
# 1.243.0: a change in the order to read it, with reading marks and notes on a line that go to its agent (hubstore/review_guide.py,
# hubstore/review_notes.py, docs/reviewing-changes.md, static/js/guided-review.js), and a name for a revision (hubstore/revision_names.py).
# Auditors and security admins read, mark and keep notes of their own; who may send them follows Request changes and a reply on the board
# (checked inside). A person reads the changes waiting for their yes the same way on their own page (hubweb/sso_ops.py me_review_*).
ADMIN.update({f.__name__:f for f in (store.review_guide,store.review_file,store.review_mark,store.review_note_save,store.review_note_delete,store.review_drafts,store.review_notes_send,store.revision_name_set)})
UNAUDITED+=('review_guide','review_file','review_mark','review_note_save','review_note_delete','review_drafts')
# 1.244.0: the board as a table (hubstore/board_table.py): how often each open task went out, and its reported cost and tokens
ADMIN.update(board_figures=store.board_figures)
UNAUDITED+=('board_figures',)
# 1.244.0: prompts with blanks and task templates (hubstore/prompt_blanks.py, hubstore/task_templates.py): owners', as routines and adding to the
# board are (deny by default); reading the templates is every admin role's. What someone last answered is only told to them.
ADMIN.update({f.__name__:f for f in (store.routine_blanks_save,store.routine_blanks_last,store.routine_run_filled,store.task_templates_list,store.task_template_save,
 store.task_template_delete,store.task_template_last,store.task_template_use)})
UNAUDITED+=('routine_blanks_last','task_templates_list','task_template_last')
# 1.245.0: work from GitHub and GitLab (hubstore/git_work.py, docs/git-work.md, static/js/git-work.js): a project's Settings tab, under its Git link.
# Owners' in the portal (auditors and security admins read it, deny by default for the rest); on a hub for more than one person a project's maintainers
# on their own page (hubweb/sso_ops.py me_git_work_*). No key switches it on or picks: it starts paid work. Reading and trying are not audited.
ADMIN.update({f.__name__:f for f in (store.git_work_get,store.git_work_set,store.git_work_try,store.git_work_list,store.git_work_take,store.git_work_item_set,store.git_work_look)})
UNAUDITED+=('git_work_get','git_work_try','git_work_list')
# 1.247.0: cloud agents (hubstore/cloud_agents.py, docs/cloud-agents.md, static/js/cloud-agents.js): owners' (they use a plan and send words to a
# provider); auditors and security admins read the settings. A computer says what it can start and how the cloud task it took is going.
ADMIN.update({f.__name__:f for f in (store.cloud_agents_get,store.cloud_agents_set,store.cloud_project_set,store.cloud_look_again,store.cloud_give,store.cloud_result,store.cloud_stop)})
DEVICE.update({f.__name__:f for f in (store.cloud_agents_report,store.cloud_report)})
UNAUDITED+=('cloud_agents_get','cloud_agents_report','cloud_report')
# 1.248.0: what is wrong with this hub, with one button that fixes it (hubweb/health_ops.py, hubstore/hub_health.py, docs/hub-health.md): owners,
# security admins and auditors read it, owners press the buttons. A fix is audited as the operation behind it (server.py); reading is not audited.
from hubweb import health_ops as _health_ops   # noqa: E402
ADMIN.update(_health_ops.ADMIN); UNAUDITED+=_health_ops.UNAUDITED
DEVICE.update(_health_ops.DEVICE)   # 1.249.0: the failures that keep coming back in a project, for an agent that met one (hubstore/again.py); the rest of them is in ADMIN
# 1.250.0: Bring in (hubweb/bring_ops.py, hubstore/bring_in.py, docs/bring-in.md): rules and chats a person has, picked and saved as memories. Owners',
# as the import on Memories is; people have theirs on their own page (hubweb/sso_ops.py). Saving is audited, looking is not.
from hubweb import bring_ops as _bring_ops   # noqa: E402
ADMIN.update(_bring_ops.ADMIN); UNAUDITED+=_bring_ops.UNAUDITED
# 1.251.0: answering an agent that waits on a computer, from the portal or a phone (hubweb/ask_ops.py, hubstore/agent_asks.py, docs/answer-an-agent.md):
# each owner their own computers' agents; people have theirs on their own page. Every answer is audited, looking is not. A computer asks and hears.
from hubweb import ask_ops as _ask_ops   # noqa: E402
ADMIN.update(_ask_ops.ADMIN); UNAUDITED+=_ask_ops.UNAUDITED
DEVICE.update(_ask_ops.DEVICE)
# 1.252.0: Ask the hub (hubweb/answer_ops.py, hubstore/hub_answers.py, docs/ask-the-hub.md): owners' in the portal, each their own; people have theirs on
# their own page (hubweb/sso_ops.py). No operation for a key: an agent has brief_me and memory_find.
from hubweb import answer_ops as _answer_ops   # noqa: E402
ADMIN.update(_answer_ops.ADMIN); UNAUDITED+=_answer_ops.UNAUDITED
# 1.253.0: suggestions from finished work (hubweb/suggest_ops.py, hubstore/session_lessons.py, docs/lessons.md): owners', each their own; people have
# theirs on their own page. Switching on that the hub looks by itself needs a fresh sign-in (portal_login.STEPUP), since it uses a plan.
from hubweb import suggest_ops as _suggest_ops   # noqa: E402
ADMIN.update(_suggest_ops.ADMIN); UNAUDITED+=_suggest_ops.UNAUDITED
# 1.254.0: is this project ready for agents (hubweb/ready_ops.py, hubstore/project_ready.py, docs/ready-for-agents.md): owners', auditors and security
# admins read it, and so does a key for a project it may read. Making a task and taking a line away are audited, looking is not.
from hubweb import ready_ops as _ready_ops   # noqa: E402
ADMIN.update(_ready_ops.ADMIN); UNAUDITED+=_ready_ops.UNAUDITED
DEVICE.update(_ready_ops.DEVICE)
# 1.255.0: copy a project (hubweb/copy_ops.py, hubstore/project_copy.py, docs/copy-a-project.md): owners only. project_copy writes its own audit line, with
# both projects in it.
from hubweb import copy_ops as _copy_ops   # noqa: E402
ADMIN.update(_copy_ops.ADMIN); UNAUDITED+=_copy_ops.UNAUDITED
# 1.255.0: the calendar feed of what runs next (hubweb/calendar_ops.py, hubstore/calendar_feed.py, docs/week.md): owners', each their own. The feed itself
# opens only with its own token over GET /remote/calendar/<token>.ics (hubweb/calendar_web.py), never here.
from hubweb import calendar_ops as _calendar_ops   # noqa: E402
ADMIN.update(_calendar_ops.ADMIN); UNAUDITED+=_calendar_ops.UNAUDITED
# 1.256.0: what a plan costs a month beside what the same work would have cost by use (hubweb/price_ops.py, hubstore/plans.py,
# docs/does-my-plan-pay-off.md): owners write their plans down, every admin role that reads Usage and cost reads them. Reading is not audited.
from hubweb import price_ops as _price_ops   # noqa: E402
ADMIN.update(_price_ops.ADMIN); UNAUDITED+=_price_ops.UNAUDITED
# 1.258.0: waking a sleeping computer when work waits (hubweb/wake_ops.py, hubstore/wake_up.py, docs/other-computers.md): owners in the portal, people on
# their own page, each their own computers, and only those whose owner switched it on there.
from hubweb import wake_ops as _wake_ops   # noqa: E402
ADMIN.update(_wake_ops.ADMIN); DEVICE.update(_wake_ops.DEVICE); UNAUDITED+=_wake_ops.UNAUDITED
# 1.259.0: tasks for people (hubweb/people_ops.py, hubstore/people_tasks.py, docs/tasks-for-people.md): owners give them, and a person has theirs on their own
# page. No key, no MCP tool and not the admin API: they are personal words. Reading is not audited; the rest is, without a word of them.
from hubweb import people_ops as _people_ops   # noqa: E402
ADMIN.update(_people_ops.ADMIN); UNAUDITED+=_people_ops.UNAUDITED
# 1.260.0: a page that shows someone without an account how work stands (hubweb/progress_ops.py, hubstore/progress_pages.py, docs/progress-page.md): owners make
# them, security admins may close them, auditors see that they exist. The page itself opens only with its own token (hubweb/progress_web.py), never here.
from hubweb import progress_ops as _progress_ops   # noqa: E402
ADMIN.update(_progress_ops.ADMIN); UNAUDITED+=_progress_ops.UNAUDITED
# 1.333.0: pages online (hubweb/online_ops.py, hubstore/online_pages.py, docs/put-it-online.md): owners put them there, security admins may take them down, auditors
# see them. The pages themselves answer under a host of their own (hubweb/online_site.py), never here. No key and no MCP tool.
from hubweb import online_ops as _online_ops   # noqa: E402
ADMIN.update(_online_ops.ADMIN); UNAUDITED+=_online_ops.UNAUDITED
# 1.261.0: Start from outside (hubweb/outside_ops.py, hubstore/outside.py, docs/start-from-outside.md): owners make a project's addresses, security admins may
# close them, auditors see that they exist. An address itself is called at POST /remote/in (hubweb/outside_web.py), never here. No key and no MCP tool.
from hubweb import outside_ops as _outside_ops   # noqa: E402
ADMIN.update(_outside_ops.ADMIN); UNAUDITED+=_outside_ops.UNAUDITED
# 1.262.0: whether a computer is always on or comes and goes (hubweb/true_ops.py, hubstore/computer_use.py): owners in the portal, people their own computers.
from hubweb import true_ops as _true_ops   # noqa: E402
ADMIN.update(_true_ops.ADMIN); UNAUDITED+=_true_ops.UNAUDITED
# 1.263.0: Rules for agents, read by keys at the start of their work, and several lessons, suggestions and memory changes decided at once (hubweb/rules_ops.py)
from hubweb import rules_ops as _rules_ops   # noqa: E402
OPS.update(_rules_ops.OPS); ADMIN.update(_rules_ops.ADMIN)
# 1.264.0: Look at the plan first, and what an agent assumed (hubweb/plan_ops.py, hubstore/board_plans.py, hubstore/board_assumed.py, docs/agent-board.md)
from hubweb import plan_ops as _plan_ops   # noqa: E402
ADMIN.update(_plan_ops.ADMIN); UNAUDITED+=_plan_ops.UNAUDITED
# 1.265.0: computers that update their client by themselves (hubweb/update_ops.py, hubstore/client_rounds.py).
from hubweb import update_ops as _update_ops   # noqa: E402
ADMIN.update(_update_ops.ADMIN); UNAUDITED+=_update_ops.UNAUDITED
# 1.283.0: signatures on the client that this hub hands out (hubstore/client_signatures.py, docs/signed-updates.md): a computer's own key brings and reads them.
DEVICE.update(client_signature_put=store.client_signature_put,client_signatures=store.client_signatures)
# 1.266.0: Undo on a computer (hubweb/local_undo_ops.py, hubstore/local_undo.py, docs/undo-on-a-computer.md): owners ask any computer, people their own on
# their page. No MCP tool: an agent cannot have files written over. A computer's report and its reading of a request are check-ins; what a person asks is audited.
from hubweb import local_undo_ops as _local_undo_ops   # noqa: E402
ADMIN.update(_local_undo_ops.ADMIN); DEVICE.update(_local_undo_ops.DEVICE); UNAUDITED+=_local_undo_ops.UNAUDITED
# 1.267.0: a run that goes in circles (hubweb/circle_ops.py, hubstore/circles.py, docs/going-in-circles.md): how a paused one goes on is an owner's, as every steer
# is. No key: an agent never answers for itself. What a computer saw comes with prompt_handoff_live.
from hubweb import circle_ops as _circle_ops   # noqa: E402
ADMIN.update(_circle_ops.ADMIN)
# 1.268.0: how hard agents think, by kind of work (hubweb/thinking_ops.py, hubstore/thinking.py, docs/how-hard-agents-think.md): owners set it, a computer only
# says what became of it. Reading is not audited.
from hubweb import thinking_ops as _thinking_ops   # noqa: E402
ADMIN.update(_thinking_ops.ADMIN); DEVICE.update(_thinking_ops.DEVICE); UNAUDITED+=_thinking_ops.UNAUDITED
# 1.270.0: what is open to the outside, on one page (hubweb/open_ops.py, hubstore/open_doors.py, docs/open-to-the-outside.md): owners, security admins and auditors
# read it. No key and no MCP tool. Closing a door is that door's own operation.
from hubweb import open_ops as _open_ops   # noqa: E402
ADMIN.update(_open_ops.ADMIN); UNAUDITED+=_open_ops.UNAUDITED
# 1.271.0: take one task's, item's or revision's work back out (hubweb/take_out_ops.py, hubstore/take_out.py): owners, and the result is a proposed change.
from hubweb import take_out_ops as _take_out_ops   # noqa: E402
ADMIN.update(_take_out_ops.ADMIN); UNAUDITED+=_take_out_ops.UNAUDITED
# 1.272.0: a new package is looked at before it comes in (hubweb/new_packages_ops.py, hubstore/new_packages.py): switched and said yes to by people, never by a key.
from hubweb import new_packages_ops as _new_packages_ops   # noqa: E402
ADMIN.update(_new_packages_ops.ADMIN); UNAUDITED+=_new_packages_ops.UNAUDITED
# 1.273.0: Waiting for you: at most N, and Send it now for a task that waits for a place (hubweb/look_ops.py, hubstore/look_limit.py, docs/waiting-for-you.md)
from hubweb import look_ops as _look_ops   # noqa: E402
ADMIN.update(_look_ops.ADMIN); UNAUDITED+=_look_ops.UNAUDITED
# 1.274.0: work that goes out when a plan would otherwise lose its allowance (hubweb/room_ops.py, hubstore/plan_room.py, docs/when-there-is-room.md)
from hubweb import room_ops as _room_ops   # noqa: E402
ADMIN.update(_room_ops.ADMIN); UNAUDITED+=_room_ops.UNAUDITED
# 1.276.0: everything that runs by itself, on one page (hubweb/self_ops.py, hubstore/self_runs.py, docs/runs-by-itself.md): owners, security admins and auditors read
# it, each the parts their role reads elsewhere. No key and no MCP tool. What it switches or runs goes through each part's own operation.
from hubweb import self_ops as _self_ops   # noqa: E402
ADMIN.update(_self_ops.ADMIN); UNAUDITED+=_self_ops.UNAUDITED
# 1.277.0: Not saved yet (hubweb/unsaved_ops.py, hubstore/unsaved.py, docs/not-saved-yet.md): owners ask any computer to save, people their own on their page.
# No MCP tool. A computer's report and its reading of a request are check-ins; what a person asks is audited.
from hubweb import unsaved_ops as _unsaved_ops   # noqa: E402
ADMIN.update(_unsaved_ops.ADMIN); DEVICE.update(_unsaved_ops.DEVICE); UNAUDITED+=_unsaved_ops.UNAUDITED
# 1.278.0: New errors after a deploy (hubweb/app_error_ops.py, hubstore/app_errors.py, docs/new-errors-after-a-deploy.md): owners only, no MCP tool. What a
# computer asks and tells are check-ins; switching it on, ignoring and handing over are audited.
from hubweb import app_error_ops as _app_error_ops   # noqa: E402
ADMIN.update(_app_error_ops.ADMIN); DEVICE.update(_app_error_ops.DEVICE); UNAUDITED+=_app_error_ops.UNAUDITED
# 1.325.0: Break-in test (hubweb/break_in_ops.py, hubstore/break_in.py, docs/break-in-test.md): owners only, no MCP tool, so no agent reads how to break in or starts
# one. What the computer that runs it asks and hands in are check-ins; everything a person does is audited, by ids.
from hubweb import break_in_ops as _break_in_ops   # noqa: E402
ADMIN.update(_break_in_ops.ADMIN); DEVICE.update(_break_in_ops.DEVICE); UNAUDITED+=_break_in_ops.UNAUDITED
# 1.322.0: The app tester (hubweb/tester_ops.py, hubstore/app_tester.py, docs/app-tester.md): owners only, no MCP tool. What a computer says of its run are
# check-ins; switching it on, starting and stopping a run, and what becomes of a fault are audited.
from hubweb import tester_ops as _tester_ops   # noqa: E402
ADMIN.update(_tester_ops.ADMIN); DEVICE.update(_tester_ops.DEVICE); UNAUDITED+=_tester_ops.UNAUDITED
# 1.279.0: Tools and permissions (hubweb/tool_ops.py, hubstore/tool_list.py, docs/tools-and-permissions.md): owners write one list of tool servers and rules, and a
# computer applies it only after a yes typed there. No MCP tool. A computer's reading and report are check-ins; saving is audited.
from hubweb import tool_ops as _tool_ops   # noqa: E402
ADMIN.update(_tool_ops.ADMIN); DEVICE.update(_tool_ops.DEVICE); UNAUDITED+=_tool_ops.UNAUDITED
# 1.280.0: Find a conversation (hubweb/find_ops.py, hubweb/find_line.py, docs/find-a-conversation.md): owners search their own computers. A computer's two calls
# are routes of their own (/api/find-line/). No key and no MCP tool; the audit trail has that somebody searched, never the words.
from hubweb import find_ops as _find_ops   # noqa: E402
ADMIN.update(_find_ops.ADMIN); UNAUDITED+=_find_ops.UNAUDITED
# 1.337.0: conversations that began at a computer, in Talk (hubweb/session_ops.py, hubstore/talk_sessions.py, docs/talk-with-an-agent.md): each person's own, read and
# answered by somebody who is signed in, never by a key or an agent. A computer says which conversation a save of its own was from.
from hubweb import session_ops as _session_ops   # noqa: E402
ADMIN.update(_session_ops.ADMIN); DEVICE.update(_session_ops.DEVICE); UNAUDITED+=_session_ops.UNAUDITED
# 1.292.0: Quick notes (hubweb/note_ops.py, hubstore/quick_notes.py, docs/quick-notes.md): each account its own, whatever its admin role, and a person on their own page.
# No key and no MCP tool. Reading is not audited; the rest is, without a word of a note.
from hubweb import note_ops as _note_ops   # noqa: E402
ADMIN.update(_note_ops.ADMIN); UNAUDITED+=_note_ops.UNAUDITED
# 1.295.0: Projects in groups (hubweb/project_group_ops.py, hubstore/project_groups.py, docs/projects-in-groups.md): who may rename a project sets its group, colour and mark;
# several at once, and the suggestions, are the owners'. No MCP tool.
from hubweb import project_group_ops as _project_group_ops   # noqa: E402
OPS.update(_project_group_ops.OPS); ADMIN.update(_project_group_ops.ADMIN); UNAUDITED+=_project_group_ops.UNAUDITED
# 1.296.0: Day by day (hubweb/day_ops.py, hubstore/day_by_day.py, docs/day-by-day.md): owners, security admins and auditors read it, each the projects they may read. No key.
from hubweb import day_ops as _day_ops   # noqa: E402
ADMIN.update(_day_ops.ADMIN); UNAUDITED+=_day_ops.UNAUDITED
# 1.297.0: Write it up (hubweb/write_ops.py, hubstore/write_ups.py, docs/write-it-up.md): owners only, each with drafts of their own; no key may call it.
from hubweb import write_ops as _write_ops   # noqa: E402
ADMIN.update(_write_ops.ADMIN); UNAUDITED+=_write_ops.UNAUDITED
# 1.299.0: Rename, move, copy and remove files (hubweb/manage_ops.py, hubstore/file_moves.py, docs/file-editor.md): two reads with the rights of read_file; the changes are saves.
from hubweb import manage_ops as _manage_ops   # noqa: E402
OPS.update(_manage_ops.OPS)
# 1.300.0: Find anything, replace everywhere (hubweb/find_file_ops.py, hubstore/find_files.py, docs/find-and-replace.md): reads for the portal, each account the projects it may read. No key.
from hubweb import find_file_ops as _find_file_ops   # noqa: E402
ADMIN.update(_find_file_ops.ADMIN); UNAUDITED+=_find_file_ops.UNAUDITED
# 1.304.0: A better editor (hubweb/edit_ops.py, static/js/editor-tools.js, docs/file-editor.md): the places where a person's edit and somebody else's meet, with the rights of read_file.
from hubweb import edit_ops as _edit_ops   # noqa: E402
OPS.update(_edit_ops.OPS)
# 1.305.0: My words (hubweb/words_ops.py, hubstore/my_words.py, docs/my-words.md): each account its own, and a person on their own page; Use again asks for copies of a
# request's files. No key and no MCP tool; the trail has that a text was kept or deleted, never a word of it.
from hubweb import words_ops as _words_ops   # noqa: E402
ADMIN.update(_words_ops.ADMIN); UNAUDITED+=_words_ops.UNAUDITED
# 1.310.0: Plugins with screens (hubweb/plugin_ops.py, hubstore/plugin_app.py, plugin_calls.py, docs/plugin-api.md): what an owner sets, and the one way in of a screen, for
# the hub's own account and co-owners here and for a person on their own page. No key and no app; agents have tools of their own (hubweb/mcp_plugins.py).
from hubweb import plugin_ops as _plugin_ops   # noqa: E402
ADMIN.update({f.__name__:f for f in (store.plugin_update_put,store.plugin_parts_get,store.plugin_part_put,store.plugin_data_export)})
ADMIN.update(_plugin_ops.ADMIN); UNAUDITED+=_plugin_ops.UNAUDITED
# 1.320.0: Project lead (hubweb/lead_ops.py, hubstore/project_lead.py, docs/project-lead.md): owners only; no key may call it and it has no MCP tool. Reading is not
# audited; what a person says to it, and every switch, is (that it happened, not the words).
from hubweb import lead_ops as _lead_ops   # noqa: E402
ADMIN.update(_lead_ops.ADMIN); UNAUDITED+=_lead_ops.UNAUDITED
from hubweb import bring_work_ops as _bring_work_ops   # 1.331.0: Bring your work over (hubstore/bring_work.py), owners only
ADMIN.update(_bring_work_ops.ADMIN); UNAUDITED+=_bring_work_ops.UNAUDITED
# 1.331.0: Say what you want to make (hubweb/first_plan_ops.py, hubstore/first_plans.py, docs/say-what-you-want.md): owners only, each with ideas of their own; no key may
# call it and it has no MCP tool. Only Make makes something.
from hubweb import first_plan_ops as _first_plan_ops   # noqa: E402
ADMIN.update(_first_plan_ops.ADMIN); UNAUDITED+=_first_plan_ops.UNAUDITED
# 1.324.0: Experiments (hubweb/experiment_ops.py, hubstore/experiments.py, docs/experiments.md): owners only, on the computers and plans of the one who starts. No key and no
# MCP tool: an agent can't start one.
from hubweb import experiment_ops as _experiment_ops   # noqa: E402
ADMIN.update(_experiment_ops.ADMIN); UNAUDITED+=_experiment_ops.UNAUDITED
