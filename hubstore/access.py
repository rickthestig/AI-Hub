"""Who may do what: protected projects, restricted keys, grants, and the authorize() gate."""
import json, time
from hubstore.db import connect
from hubstore.lookups import _admin, _device, _granted, _label, _restricted, project
from hubstore.memory import MEMORY_OPS
from hubstore.policy import Forbidden, _policy, _project_created
from hubstore.removal_guard import _rg_rule
from hubstore.secret_checks import _sc_rule
from hubstore.users import _person_created, _person_gate, _person_projects, _person_scoped

# Default (nothing configured): every key reads and writes every project, as before. Two independent limits an admin can set in the portal:
#  - a PROTECTED project can be changed (checkpoint, restore, queue a task) only by the portal and by keys granted to it; everyone can still read it;
#  - a RESTRICTED key sees and uses only the projects granted to it, and cannot create projects.
# Blobs stay addressed by content hash alone: a restricted key that already knows a file's SHA-256 can fetch it.
# On a multi-user hub another person's key also passes the member check (hubstore/users.py): it sees and uses only its person's member projects,
# with what their role allows; the key's own limits still apply on top.
WRITES=('memory_save','memory_delete','checkpoint','patch_files','restore_revision','task_create','home_claim','home_release','project_state_configure','project_notes_merge','lock_files','unlock_files','scratchpad_post')  # what changes a project or makes its home device run something
SENDS=('handoff_create','prompt_handoff_create','task_create')  # what hands work to a computer (the connector_sending setting)
def _readable(c,device_id):
 """The projects a key may see, or None for every project: a restricted key's grants, another person's member projects, or both together."""
 mine=_granted(c,device_id) if device_id and _restricted(c,device_id) else None
 people=_person_projects(c,device_id)
 return people if mine is None else mine if people is None else mine&people
def allowed_hashes(device_id,hashes):
 with connect() as c:
  mine=_readable(c,device_id) if device_id else None
  if mine is None: return set(hashes)
  wanted=set(hashes); found=set()
  for p in mine:
   for row in c.execute('SELECT manifest FROM checkpoints WHERE project=?',(p,)):
    found.update(wanted.intersection(json.loads(row[0]).values()))
  found.update(wanted.intersection(row[0] for row in c.execute('SELECT hash FROM staged_by WHERE device=?',(device_id,))))
  return found
READ_OPS=set("list_projects get_project read_file file_sizes search_files search_context memory_search diff_revisions blobs_missing devices_list homes_list tasks_list skill_search skill_get skill_read_file skill_catalog skill_tags_list project_stats project_rule handoffs_list computers_list hub_status client_files client_latest handoffs_pending handoffs_sent alerts_pending blob_parts".split())
READ_OPS|={'memory_find','brief_me','deploy_status','deploy_log'}   # 1.21.0: ranked memory search, the one-call brief, deploy status and full task logs
# A read-only key still identifies its computer and receives: it registers, reports usage, takes tasks and handoffs addressed to it.
READ_OPS|={'device_register','device_enroll','usage_report','agent_status_report','tasks_claim','tasks_report','handoff_claim','handoff_report'}
READ_OPS|={'me_info','me_keys','me_approvals','me_device_lookup'}   # 1.44.0: a person's own page (hubweb/sso_ops.py PERSON_READS)
READ_OPS|={'me_alerts'}   # 1.49.0: a person's own alert settings (hubweb/sso_ops.py PERSON_READS)
READ_OPS|={'usage_tokens_report','usage_mine','me_usage'}   # 1.54.0: a read-only key still reports the tokens it used and reads its own and its person's usage
READ_OPS|={'me_chat_links'}   # 1.59.0: a person's own linked chat accounts (hubstore/chat_actions.py)
READ_OPS|={'conversations_report','me_conversations'}   # 1.70.0: a read-only key still reports which conversation its agents carry on next; a person reads their own computers' (hubstore/conversations.py)
READ_OPS|={'me_usage_alerts'}   # 1.71.0: a person reads their own usage alerts (hubstore/usage_alerts.py)
READ_OPS|={'me_approval_link'}   # 1.72.0: a person reads what an alert's Allow link names (hubstore/allow_links.py)
READ_OPS|={'me_review_diff'}   # 1.52.0: what a skill or memory change waiting for a hub maintainer would change
READ_OPS|={'project_secrets_get','secret_names_for','secret_presence_report'}   # 1.99.0: a read-only key still reads a project's secret names and fills them on its computer, never a value (hubstore/project_secrets.py)
READ_OPS|={'me_clash_get'}   # 1.96.0: a clash a project maintainer may settle (hubstore/clashes.py)
READ_OPS|={'me_memory_check'}   # 1.80.0: a person reads their own weekly memory check (hubstore/memory_check.py)
READ_OPS|={'memory_history','me_memory_history','me_memory_deleted'}   # 1.229.0: what a memory said before (hubstore/memory_history.py); bringing one back is a save
READ_OPS|={'me_flight'}   # 1.127.0: a person reads their own agents' flight recorder entries (hubstore/flight_recorder.py)
READ_OPS|={'provenance','provenance_verify','provenance_export','me_provenance','signing_key_set'}   # 1.128.0: signed provenance (hubstore/provenance.py): reading and checking a project's records; a read-only computer still registers the key it signs its requests with
READ_OPS|={'account_mine','me_account_get','me_account_set','me_prefs_get','me_prefs_set'}   # 1.107.0: a key reads its own account; a person reads their account and syncs their look and view choices (hubstore/accounts.py): view settings, never a change to work
READ_OPS|={'me_widgets_get','me_widget_layout_set','me_widget_layout_reset','me_widget_page_tabs'}   # 1.92.0: a person reads and arranges their own page's widgets (hubstore/widgets.py): a view setting, never a change to work
READ_OPS|={'client_signatures'}   # 1.283.0: a read-only key's computer checks who signed the client it takes (hubstore/client_signatures.py)
READ_OPS|={'key_rotate_own'}   # 1.51.0: a read-only key may still replace its own key (hubstore/key_hygiene.py)
READ_OPS|={'offsite_pending','offsite_received','offsite_held'}   # a read-only key may still be the computer that receives off-disk backup copies (hubstore/offsite_pull.py)
# Prompt handoffs: a read-only key takes and answers the ones addressed to it and reads its own; sending one needs a key that may write.
READ_OPS|={'prompt_handoffs_poll','prompt_handoff_claim','prompt_handoff_report','prompt_handoff_reply','prompt_handoff_get','prompt_handoffs_sent'}
def _referenced(op,args):
 """Stored files a save points at by hash (checkpoint `hashes`, patch_files {"hash"} edits, and the same edits given to check_interference, which
 dry-runs them): a restricted key may only use files it uploaded or can already read."""
 if op=='checkpoint' and isinstance(args.get('hashes'),dict): return set(args['hashes'].values())
 if op in ('patch_files','check_interference') and isinstance(args.get('edits'),list): return {e['hash'] for e in args['edits'] if isinstance(e,dict) and isinstance(e.get('hash'),str)}
 return set()
# 1.22.0: reading a project's living state, and a key's own skill subscriptions, sync and use reports (they change nothing anyone else sees).
READ_OPS|={'project_state','memory_stale','skill_sync','skill_follow','skill_unfollow','skill_used'}
READ_OPS|={'start_page'}   # 1.123.0: the project's start page, worked out fresh (hubstore/start_page.py)
READ_OPS|={'impact_map','impact_check'}   # 1.124.0: the impact map (hubstore/impact.py)
READ_OPS|={'graph_view','graph_trace','graph_compare','contracts_check','decisions_list','decision_packet'}   # 1.170.0: the project knowledge graph (hubstore/graph.py)
READ_OPS|={'demo_info'}   # 1.125.0: whether this is the try-it demo hub (hubstore/demo.py)
READ_OPS|={'file_history','file_versions','changes_since','teamwork_settings'}   # 1.29.0: per-file versions and partial sync, teamwork settings (docs/design-teamwork.md)
READ_OPS|={'file_lines','line_history'}   # 1.293.0: which revision last wrote each line of a file the key may read (hubstore/file_lines.py)
READ_OPS|={'file_mentions','zip_pick'}   # 1.299.0: which files name a file, and a choice of files to download, with the rights of read_file (hubweb/manage_ops.py)
READ_OPS|={'blob_signature'}   # 1.39.0: block fingerprints of a stored file the key may read (changed parts only, hubstore/blob_delta.py)
READ_OPS|={'secret_check_settings'}   # 1.41.0: any key may read the secret check settings its saves meet (hubstore/secret_checks.py)
READ_OPS|={'locks_list'}   # 1.30.0: a read-only key may see the locks, but taking or releasing one is a write (lock_files and unlock_files are in WRITES)
READ_OPS|={'scratchpad_read','check_interference'}   # 1.31.0: a read-only key may read the scratchpad and check a change; posting is a write (scratchpad_post is in WRITES)
READ_OPS|={'project_members'}   # 1.32.0: who else may use a project; changing members (project_member_set) and breaking a lock (lock_break) are writes
READ_OPS|={'guardrails_mine'}   # 1.42.0: any key may read the guardrails it meets (hubstore/guardrails.py)
READ_OPS|={'project_history'}   # 1.231.0: one page of a project's revisions (hubstore/projects.py)
READ_OPS|={'project_activity_summary'}   # lightweight checkpoint timestamps for portal sparklines (hubstore/projects.py)
WRITES+=('lock_break','project_member_set')
WRITES+=('project_rename',)   # 1.218.0: a project's name and description (hubstore/projects.py): never a read-only key, and a protected project only by a key granted to it
WRITES+=('git_propose',)   # 1.60.0: a pull request from the hub (hubstore/git_link.py)
READ_OPS|={'git_link_status'}   # 1.60.0: whether a project is linked to Git and what this key may do there
READ_OPS|={'board_list','board_completed','board_task_get','usage_left_report','agent_models_report','usage_limit_hit','board_shot_put','board_shots_for_review','board_shot_get'}   # 1.61.0: the agent board (hubstore/board.py); adding a task is a write that sends work
READ_OPS|={'work_log_task','work_log_search','hub_assistant_ask'}   # 1.155.0: the Work Log (hubstore/work_log.py), within the projects the key may read
READ_OPS|={'opencode_worker_config','opencode_key_fetch','worker_stack_files'}   # 1.131.0: a worker's OpenCode config and key files, only for board work it holds (hubstore/opencode_setup.py)
READ_OPS|={'deploy_found_report'}   # 1.153.0: a computer's own report of the Docker stacks it would deploy to (hubstore/deploy_targets.py)
READ_OPS|={'setup_found_report'}   # 1.144.0: a computer's own report of the GPUs and model services it found (hubstore/setup_found.py)
READ_OPS|={'plan_signin_fetch','plan_signin_return','plan_signin_failed','plan_signin_login_report'}   # 1.137.0: the Codex or Claude Code sign-in for board work the computer holds, and a renewed Codex sign-in back (hubstore/plan_signins.py); a read-only receiver key takes board work too
READ_OPS|={'prompt_handoff_file','talk_report'}   # 1.241.0: the files of a task the computer has taken, and what it says about a conversation (hubstore/ask_files.py, talks.py)
READ_OPS|={'me_session_list','me_session_get','me_session_close','talk_save'}   # 1.337.0: a person reads and closes their conversations with agents; a computer says which one its own save was from (hubweb/session_ops.py)
READ_OPS|={'me_talks_list','me_talk_get','me_talk_message','me_talk_places','me_talk_file_read'}   # 1.241.0: a person reads their own conversations
READ_OPS|={'me_ask_sources','me_ask_get','me_ask_source','me_asks_list','me_ask_forget'}   # 1.252.0: a person asks what the hub holds that they may read, and reads and forgets their own questions (hubstore/hub_answers.py)
READ_OPS|={'me_previews','me_preview_page','me_preview_open','me_preview_enter','me_preview_close'}   # 1.246.0: a person looks at a running preview of their projects (hubstore/preview_open.py): it changes no work
READ_OPS|={'prompt_handoff_live'}   # 1.122.0: a worker's live view of its claimed work, and the steers waiting for it (hubstore/board_live.py)
READ_OPS|={'me_health'}   # 1.248.0: what is wrong with a person's own computers and keys (hubstore/hub_health.py)
READ_OPS|={'again_known','me_again_list','me_again_get'}   # 1.249.0: failures that keep coming back (hubstore/again.py)
READ_OPS|={'cloud_agents_report','cloud_report'}   # 1.247.0: what a computer can start in a provider's cloud, and how the cloud task it took is going (hubstore/cloud_agents.py)
READ_OPS|={'agent_ask_open','agent_ask_look','agent_ask_close','me_agent_asks_list','me_agent_ask_get'}   # 1.251.0: a read-only key still asks its person and hears the answer (hubstore/agent_asks.py); a person reads theirs
READ_OPS|={'project_tools_get','board_task_access'}   # 1.87.0: the tools a project's board work may use (hubstore/board_tools.py)
READ_OPS|={'project_deps_get'}   # 1.90.0: a project's dependencies as its tracker lists them (hubstore/deps.py)
READ_OPS|={'me_review_guide','me_review_file','me_review_mark'}   # 1.243.0: a person reads a change waiting for their yes in order and marks files as read (hubstore/review_guide.py): a mark is a view setting, never a change to work
READ_OPS|={'project_event_rules','me_event_rules','me_event_rule_try','me_event_rule_history','me_event_rule_decisions'}   # 1.233.0: a project's event rules (hubstore/event_rules.py): keys read them, people make them
READ_OPS|={'me_git_work','me_git_work_try','me_git_work_list'}   # 1.245.0: what a linked repository's issues, checks and pull requests start (hubstore/git_work.py)
READ_OPS|={'me_bring_in_files','me_bring_in_check'}   # 1.250.0: a person compares rules they have with the memories they may read (hubstore/bring_in.py); saving them is a write
READ_OPS|={'me_suggestions','me_suggestion_ways'}   # 1.253.0: a person reads the suggestions from their finished sessions (hubstore/session_lessons.py)
READ_OPS|={'project_ready'}   # 1.254.0: what is missing in a project for agents (hubstore/project_ready.py)
READ_OPS|={'me_computer_uses'}   # 1.262.0: how their own computers are used (hubstore/computer_use.py)
READ_OPS|={'me_client_updates'}   # 1.265.0: whether their own computers update by themselves (hubstore/client_rounds.py)
READ_OPS|={'me_people_tasks'}   # 1.259.0: a person reads the tasks they were given (hubstore/people_tasks.py)
READ_OPS|={'wake_report','wake_target','me_computer_wakes'}   # 1.258.0: what a computer says about being woken, and what a sender asks for, also with a read-only key (hubstore/wake_up.py)
READ_OPS|={'project_rules'}   # 1.263.0: the rules for agents of a project it may read (hubstore/agent_rules.py)
READ_OPS|={'me_plugin_screens','me_plugin_open','me_plugin_call','plugin_data_search','plugin_data_get'}   # 1.310.0: a person uses a plugin's screen (hubstore/plugin_calls.py asks for the right of each call that changes something); an agent reads what plugins keep
WRITES+=('plugin_item_save','plugin_item_remove')   # 1.310.0: something into what a plugin keeps in a project (hubstore/plugin_store.py); 1.336.0: an agent takes out what agents put there
WRITES+=('board_add',)
WRITES+=('propose_change','proposal_withdraw')   # 1.93.0: a change that waits for review (hubstore/proposals.py): proposing needs a key that may save
WRITES+=('suggest_keep',)   # 1.253.0: a suggestion for the person to keep or drop (hubstore/session_lessons.py): offering one needs a key that may save
READ_OPS|={'proposals_mine'}   # 1.93.0: a key's own proposed changes, and whether its saves in a project must be proposed
READ_OPS|={'tool_list_get','tool_list_report'}   # 1.279.0: the list of tools and permissions, and how it stands on a computer, also with a read-only key (hubstore/tool_list.py)
READ_OPS|={'thinking_report'}   # 1.268.0: what became of the thinking step of a run the computer took (hubstore/thinking.py)
READ_OPS|={'clashes_mine'}   # 1.96.0: a key's own kept clashes (hubstore/clashes.py)
READ_OPS|={'file_edit_access'}   # 1.133.0: whether the caller may save from the portal editor (hubstore/file_edit.py); a read-only key or a viewer is told no
WRITES+=('clash_withdraw',)
WRITES+=('start_page_write',)   # 1.123.0: writing the project's start page into its state page now (hubstore/start_page.py)
WRITES+=('impact_use_set','impact_use_remove','impact_flag_set','impact_flag_board')   # 1.124.0: declared uses and flags of the impact map, on the flagged project (hubstore/impact.py)
SENDS+=('board_add','impact_flag_board')   # 1.124.0: a flag sent to the board as a task
PEER_OPS={'share':frozenset({'get_project','blobs_missing','blob_put','checkpoint','list_projects'}),'job':frozenset({'peer_job_fetch','peer_job_result','list_projects'})}
def _peer_only(c,device_id,op):
 """1.329.0: the key of a share or a job (hubstore/peer_hubs.py, peer_jobs.py) does what the other hub's link or job asks for and nothing else."""
 key=(c.execute('SELECT old FROM key_rotations WHERE new=?',(device_id,)).fetchone() or [device_id])[0]
 for kind,table in (('share','peer_shares'),('job','pj_jobs')):
  if op not in PEER_OPS[kind] and c.execute(f'SELECT 1 FROM {table} WHERE key IN (?,?)',(device_id,key)).fetchone(): raise Forbidden('This key was made for another hub: it does only what sharing the project or the job needs')
def authorize(device_id,op,args):
 """Raise Forbidden when the calling key may not run `op` with these arguments. The portal (and local callers without a key) are never limited."""
 if _admin(device_id): return
 pid=args.get('project_id') if isinstance(args,dict) else None
 with connect() as c:
  _peer_only(c,device_id,op)   # 1.329.0: another hub's key does only what a link or a job needs
  from hubstore.guardrails import check as _guardrails   # here, not at the top: guardrails comes after this module (store.py MODULES)
  _guardrails(c,device_id,op,args)   # 1.42.0: the stop switch and the key's allowed actions
  policy=c.execute('SELECT read_only,no_publish FROM tokens WHERE id=?',(device_id,)).fetchone()
  if policy and policy['read_only'] and op not in READ_OPS: raise Forbidden('This key is read-only')
  if policy and policy['no_publish'] and op=='skill_publish': raise Forbidden('Skill publishing is disabled for this key')
  if op in SENDS and device_id.startswith('oc_') and _policy(c)['connector_sending']=='block': raise Forbidden('Connected apps may not hand work to computers on this hub (Access settings)')
  _person_gate(c,device_id,op,args,READ_OPS)   # another person's key on a multi-user hub: their membership and role (hubstore/users.py)
  if _person_projects(c,device_id) is not None and not _restricted(c,device_id):
   hashes=_referenced(op,args)
   if hashes and hashes!=allowed_hashes(device_id,hashes): raise Forbidden('Upload the referenced files before saving')
  limited=_restricted(c,device_id)
  # A prompt handoff carries no project, so the project rules below would let a restricted key send one: it may not (it can still answer them).
  if limited and op=='prompt_handoff_create': raise Forbidden('This key is restricted to its granted projects and cannot send prompt handoffs')
  if limited and op=='board_add' and not pid: raise Forbidden('This key is restricted to its granted projects: name one of them for the board task')
  # Hub-wide memories reach every project, like skills: checked here, before the project rules below, which an empty project_id would skip.
  if op in MEMORY_OPS and isinstance(args,dict) and args.get('hub_wide'):
   if policy and policy['no_publish']: raise Forbidden('Publishing (skills and hub-wide memories) is disabled for this key')
   if limited: raise Forbidden('This key is restricted to its granted projects and cannot change hub-wide memories')
   return
  if not limited and not (pid and op in WRITES+('handoff_create',)): return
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
  if pid and op in WRITES+('handoff_create',) and pid not in mine and c.execute('SELECT 1 FROM protected WHERE project=?',(pid,)).fetchone():   # a handoff hands the project to another computer's agent, like a task
   raise Forbidden('This project is protected: only keys granted to it in the portal can change it')
def scoped(device_id,op,result):
 """Drop what a restricted key, or another person's key on a multi-user hub, may not see from a list answer (projects, search hits, tasks,
 handoffs, homes; for a person also others' computers and keys, and the hub's alerts). A project just created gets the owner's new-project
 setting here, the one place that knows which key created it, and another person who created it becomes its maintainer."""
 if op=='create_project' and isinstance(result,dict) and result.get('state')=='not_found': return result
 if op=='create_project' and isinstance(result,dict) and result.get('replayed'):   # 1.203.0 (UX-12): the same request again, made earlier
  if not _admin(device_id):
   with connect() as c: mine=_readable(c,device_id)
   if mine is not None and result.get('id') not in mine: raise Forbidden('The project this request created is no longer shared with you')
  return result
 if op=='create_project' and isinstance(result,dict):
  _project_created(device_id,result.get('id'))
  if not _admin(device_id):
   with connect() as c: _person_created(c,device_id,result.get('id'))
 if op=='hub_status' and isinstance(result,dict) and not _admin(device_id):
  with connect() as c: mine=_readable(c,device_id)
  if mine is not None:
   out={k:result[k] for k in ('version','client','uptime') if k in result}
   out.update(projects=len(mine),alerts=[],warnings=[])
   return out
 if _admin(device_id) or not isinstance(result,list) or op=='prompt_handoffs_sent': return result   # 1.329.0: only the tasks this very key sent; they name no project, so the filter below dropped every one
 if op=='list_projects' and not str(device_id).startswith('ps_'):   # 1.295.0: a key hears a project's group, not its colour and mark; a person's own page and portal have all three
  from hubstore.project_groups import pl_for_key
  pl_for_key(result)
 with connect() as c:
  mine=_readable(c,device_id)
  if mine is None: return result
  result=_person_scoped(c,device_id,op,result)
 key='id' if op=='list_projects' else 'project'
 if op=='tasks_claim':
  from hubstore.tasks import NO_PROJECT_KINDS
  return [r for r in result if not isinstance(r,dict) or 'project' not in r or r['project'] in mine or (r['project']=='' and r.get('kind') in NO_PROJECT_KINDS)]   # 1.329.0: the same kinds as tasks_claim hands out (hubstore/tasks.py); undo, Save it now, wake and the others were taken for a person's computer and never reached it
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
 """A project's rules: no_file_limit is True when this project is exempt from the file-size limits. The default limits apply unless the portal set the rule.
 removals_need_yes is True when removing files or restoring a revision here needs the owner's yes; removals_allowed_until is when an open window ends.
 secret_checks is what possible secrets in a key's saves here meet: off, warn (saved, with a warning) or refuse (hubstore/secret_checks.py)."""
 with connect() as c:
  project(c,project_id); return {'no_file_limit':bool(c.execute('SELECT 1 FROM project_limits WHERE project=?',(project_id,)).fetchone()),**_rg_rule(c,project_id),**_sc_rule(c,project_id)}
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
READ_OPS|={'undo_report','undo_request','me_local_undo'}   # 1.266.0: what a computer says of the moments it keeps, and what a request it took asks, also with a read-only key (hubstore/local_undo.py)
READ_OPS|={'me_look_limit'}   # 1.273.0: a person reads how much may wait in the projects they keep (hubstore/look_limit.py)
READ_OPS|={'unsaved_report','unsaved_request','me_unsaved'}   # 1.277.0: what a computer says of its project folders, and what a request it took asks, also with a read-only key: the save itself needs the right to save (hubstore/unsaved.py)
READ_OPS|={'app_errors_want','app_errors_report'}   # 1.278.0: check-ins of a computer that deploys, also with a read-only key (hubstore/app_errors.py)
READ_OPS|={'app_test_begin','app_test_step','app_test_fault','app_test_end'}   # 1.322.0: what a computer says of the run its task names, also with a read-only key; for no other run (hubstore/app_tester.py _at_mine)
READ_OPS|={'me_passkeys'}   # 1.332.0: a person sees the passkeys they sign in with (hubweb/invite_ops.py)
READ_OPS|={'me_quick_notes_list','me_quick_note_file'}   # 1.292.0: a person reads their own quick notes (hubstore/quick_notes.py)
READ_OPS|={'me_my_words_list'}   # 1.305.0: a person reads the texts they keep (hubstore/my_words.py)
WRITES+=('project_look_set',)   # 1.295.0: as project_rename (hubstore/project_groups.py)
READ_OPS|={'file_edit_regions'}   # 1.304.0: where an edit in the portal and somebody else's meet, for a file the caller may read (hubweb/edit_ops.py); nothing is changed
