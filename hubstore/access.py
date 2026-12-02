"""Who may do what: protected projects, restricted keys, grants, and the authorize() gate."""
import json, time
from hubstore.db import connect
from hubstore.lookups import _admin, _device, _granted, _label, _restricted, project
from hubstore.memory import MEMORY_OPS
from hubstore.policy import Forbidden, _policy, _project_created

# Default (nothing configured): every key reads and writes every project, as before. Two independent limits an admin can set in the portal:
#  - a PROTECTED project can be changed (checkpoint, restore, queue a task) only by the portal and by keys granted to it; everyone can still read it;
#  - a RESTRICTED key sees and uses only the projects granted to it, and cannot create projects.
# Blobs stay addressed by content hash alone: a restricted key that already knows a file's SHA-256 can fetch it.
WRITES=('memory_save','memory_delete','checkpoint','patch_files','restore_revision','task_create','project_state_configure','project_notes_merge')  # what changes a project or makes its home device run something
SENDS=('handoff_create','prompt_handoff_create','task_create')  # what hands work to a computer (the connector_sending setting)
def allowed_hashes(device_id,hashes):
 with connect() as c:
  if not device_id or not _restricted(c,device_id): return set(hashes)
  wanted=set(hashes); found=set()
  for row in c.execute('SELECT manifest FROM checkpoints JOIN grants USING(project) WHERE grants.device=?',(device_id,)):
   found.update(wanted.intersection(json.loads(row[0]).values()))
  found.update(wanted.intersection(row[0] for row in c.execute('SELECT hash FROM staged_by WHERE device=?',(device_id,))))
  return found
READ_OPS=set("list_projects get_project read_file file_sizes search_files search_context memory_search diff_revisions blobs_missing devices_list homes_list tasks_list skill_search skill_get skill_read_file skill_catalog skill_tags_list project_stats project_rule handoffs_list computers_list hub_status client_files handoffs_pending handoffs_sent alerts_pending blob_parts".split())
READ_OPS|={'memory_find','brief_me','deploy_status','deploy_log'}   # 1.21.0: ranked memory search, the one-call brief, deploy status and full task logs
# A read-only key still identifies its computer and receives: it registers, reports usage, takes tasks and handoffs addressed to it.
READ_OPS|={'device_register','device_enroll','usage_report','agent_status_report','tasks_claim','tasks_report','handoff_claim','handoff_report'}
READ_OPS|={'offsite_pending','offsite_received'}   # a read-only key may still be the computer that receives off-disk backup copies (hubstore/offsite_pull.py)
# Prompt handoffs: a read-only key takes and answers the ones addressed to it and reads its own; sending one needs a key that may write.
READ_OPS|={'prompt_handoffs_poll','prompt_handoff_claim','prompt_handoff_report','prompt_handoff_reply','prompt_handoff_get','prompt_handoffs_sent'}
def _referenced(op,args):
 """Stored files a save points at by hash (checkpoint `hashes`, patch_files {"hash"} edits): a restricted key may only use files it uploaded or can already read."""
 if op=='checkpoint' and isinstance(args.get('hashes'),dict): return set(args['hashes'].values())
 if op=='patch_files' and isinstance(args.get('edits'),list): return {e['hash'] for e in args['edits'] if isinstance(e,dict) and isinstance(e.get('hash'),str)}
 return set()
# 1.22.0: reading a project's living state, and a key's own skill subscriptions, sync and use reports (they change nothing anyone else sees).
READ_OPS|={'project_state','memory_stale','skill_sync','skill_follow','skill_unfollow','skill_used'}
def authorize(device_id,op,args):
 """Raise Forbidden when the calling key may not run `op` with these arguments. The portal (and local callers without a key) are never limited."""
 if _admin(device_id): return
 pid=args.get('project_id') if isinstance(args,dict) else None
 with connect() as c:
  policy=c.execute('SELECT read_only,no_publish FROM tokens WHERE id=?',(device_id,)).fetchone()
  if policy and policy['read_only'] and op not in READ_OPS: raise Forbidden('This key is read-only')
  if policy and policy['no_publish'] and op=='skill_publish': raise Forbidden('Skill publishing is disabled for this key')
  if op in SENDS and device_id.startswith('oc_') and _policy(c)['connector_sending']=='block': raise Forbidden('Connected apps may not hand work to computers on this hub (Access settings)')
  limited=_restricted(c,device_id)
  # A prompt handoff carries no project, so the project rules below would let a restricted key send one: it may not (it can still answer them).
  if limited and op=='prompt_handoff_create': raise Forbidden('This key is restricted to its granted projects and cannot send prompt handoffs')
  # Hub-wide memories reach every project, like skills: checked here, before the project rules below, which an empty project_id would skip.
  if op in MEMORY_OPS and isinstance(args,dict) and args.get('hub_wide'):
   if policy and policy['no_publish']: raise Forbidden('Publishing (skills and hub-wide memories) is disabled for this key')
   if limited: raise Forbidden('This key is restricted to its granted projects and cannot change hub-wide memories')
   return
  if not limited and not (pid and op in WRITES): return
  mine=_granted(c,device_id)
  if limited:
   if op in ('handoff_claim','handoff_report','tasks_report'):
    table,field=('tasks','task_id') if op=='tasks_report' else ('handoffs','handoff_id')
    row=c.execute(f'SELECT project FROM {table} WHERE id=?',(args.get(field),)).fetchone()
    if row: pid=row[0]
   hashes=_referenced(op,args)
   if hashes and hashes!=allowed_hashes(device_id,hashes): raise Forbidden('Upload the referenced files before saving')
   if op=='deploy_log':
    row=c.execute('SELECT project FROM task_logs WHERE task=? UNION ALL SELECT project FROM tasks WHERE id=?',(args.get('task_id'),args.get('task_id'))).fetchone()
    if row and row[0] not in mine: raise Forbidden('This key has no access to that project')
   if op=='create_project': raise Forbidden('This key is restricted to its granted projects and cannot create projects')
   if pid and pid not in mine: raise Forbidden('This key has no access to that project')
  if pid and op in WRITES and pid not in mine and c.execute('SELECT 1 FROM protected WHERE project=?',(pid,)).fetchone():
   raise Forbidden('This project is protected: only keys granted to it in the portal can change it')
def scoped(device_id,op,result):
 """Drop what a restricted key may not see from a list answer (projects, search hits, tasks, handoffs, homes). A project just created gets the
 owner's new-project setting here, the one place that knows which key created it."""
 if op=='create_project' and isinstance(result,dict): _project_created(device_id,result.get('id'))
 if _admin(device_id) or not isinstance(result,list): return result
 with connect() as c:
  if not _restricted(c,device_id): return result
  mine=_granted(c,device_id)
 key='id' if op=='list_projects' else 'project'
 return [r for r in result if not isinstance(r,dict) or key not in r or r[key] in mine]
def project_protect(project_id: str,protected: bool=True):
 """Admin: protect a project (only the portal and keys granted to it can change it) or lift the protection. Reading is not affected."""
 with connect() as c:
  project(c,project_id)
  if protected: c.execute('INSERT OR IGNORE INTO protected VALUES(?,?)',(project_id,time.time()))
  else: c.execute('DELETE FROM protected WHERE project=?',(project_id,))
 return {'protected':bool(protected)}
def project_limit(project_id: str,no_file_limit: bool=True):
 """Admin: exempt one project from the file-size limits (per file and per checkpoint), or restore the default limits for it. A per-project rule set
 in the portal; every other project keeps the default limits."""
 with connect() as c:
  project(c,project_id)
  if no_file_limit: c.execute('INSERT OR REPLACE INTO project_limits VALUES(?,?)',(project_id,time.time()))
  else: c.execute('DELETE FROM project_limits WHERE project=?',(project_id,))
 return {'no_file_limit':bool(no_file_limit)}
def project_rule(project_id: str):
 """A project's rules: no_file_limit is True when this project is exempt from the file-size limits. The default limits apply unless the portal set the rule."""
 with connect() as c:
  project(c,project_id); return {'no_file_limit':bool(c.execute('SELECT 1 FROM project_limits WHERE project=?',(project_id,)).fetchone())}
def access_grant(project_id: str,device_id: str,granted: bool=True):
 """Admin: let a key write a protected project / use it while restricted, or take that away."""
 with connect() as c:
  project(c,project_id); _device(c,device_id)
  if granted: c.execute('INSERT OR IGNORE INTO grants VALUES(?,?)',(project_id,device_id))
  else: c.execute('DELETE FROM grants WHERE project=? AND device=?',(project_id,device_id))
 return {'granted':bool(granted)}
def device_restrict(id: str,restricted: bool=True):
 """Admin: limit a key to the projects granted to it (it then sees no others and cannot create any), or lift the limit."""
 with connect() as c:
  if c.execute('UPDATE tokens SET restricted=? WHERE id=?',(time.time() if restricted else None,id)).rowcount!=1: raise ValueError('Device not found')
 return {'restricted':bool(restricted)}
def access_list(project_id: str=''):
 """Admin: protected projects, restricted keys and every grant (optionally for one project)."""
 with connect() as c:
  return dict(retention=bool(c.execute("SELECT 1 FROM retention WHERE project=?",(project_id,)).fetchone()),protected=[r[0] for r in c.execute('SELECT project FROM protected ORDER BY project')],
   restricted=[r[0] for r in c.execute('SELECT id FROM tokens WHERE restricted IS NOT NULL ORDER BY label')],
   grants=[dict(project=r['project'],device=r['device'],label=_label(c,r['device'])) for r in c.execute("SELECT project,device FROM grants WHERE ?='' OR project=? ORDER BY project,device",(project_id,project_id)).fetchall()])
