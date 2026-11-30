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

OPS={f.__name__:f for f in (store.list_projects,store.create_project,store.get_project,store.read_file,store.checkpoint,store.memory_search,store.memory_save,store.memory_delete,store.file_sizes,store.search_files,store.search_context,store.blobs_missing,store.devices_list,store.homes_list,store.task_create,store.tasks_list,store.skill_search,store.skill_get,store.skill_read_file,store.skill_catalog,
 store.diff_revisions,store.restore_revision,store.project_stats,store.project_rule,store.handoffs_list,store.computers_list,store.blob_parts)}
OPS['client_files']=client_files; OPS['client_latest']=client_latest
# Operations that act as the calling device. The hub fills in device_id from the authenticated key; anything the caller sends for it is ignored.
DEVICE={f.__name__:f for f in (store.blob_finish,store.usage_report,store.device_register,store.device_enroll,store.tasks_claim,store.tasks_report,store.handoff_create,store.handoffs_pending,store.handoff_claim,store.handoff_report,store.handoffs_sent,store.alerts_pending)}
ADMIN={f.__name__:f for f in (store.tokens_list,store.tokens_create,store.tokens_revoke,store.gc_blobs,store.device_unbind,store.home_set,store.home_unset,store.skill_delete,skill_import.skill_import_git,skill_import.skill_add,create_device_bundle,
 store.checkpoints_prune,store.project_archive,store.project_delete,store.handoff_cancel,store.project_protect,store.project_limit,store.access_grant,store.device_restrict,store.access_list,store.backup_now,store.backups_list,store.device_mode_set,store.key_policy,store.audit_list,store.usage_list,store.retention_set,store.memory_catalog,store.update_request)}
# Portal reads that are not written to the admin audit log.
UNAUDITED=('audit_list','usage_list','tokens_list','access_list','backups_list','memory_catalog','connectors_list','portal_status','login_status','device_code_lookup','device_codes_waiting','portal_look')
def handoff_send(project_id,to='',note='',agent=''):
 """Admin (portal): hand a project to a device; recorded as coming from the web portal."""
 return store.handoff_create('web',project_id,to,note,agent)
ADMIN['handoff_send']=handoff_send
ADMIN.update(LOGIN_OPS); ADMIN.update(PORTAL_OPS)  # connector sign-in setup (password + TOTP, passkeys): the portal only
ADMIN.update(LOOK_OPS)  # portal look: animated or classic (hubweb/portal_look.py)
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
