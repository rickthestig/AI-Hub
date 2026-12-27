"""Copy a project (hub 1.255.0; docs/copy-a-project.md): a new project that starts from one revision of another, with its files, its description, what tells
agents how to work there and every limit it has. Nothing goes back by itself, and nothing merges.

- One transaction: the project, its first revision ("Copied from Thesis, revision 41"), the settings, the limits and the row that says where it came from.
  Either all of it is there or nothing is. The revision is an ordinary save (hubstore/revisions.py _commit), so it is checked, searched and signed like one,
  and it is a list of files that the hub holds: no file is stored a second time.
- A copy never loosens a limit. What makes a project stricter goes along (no cloud services, allowed computers, spend caps, automation rules with a pause,
  reviews, the removal guard, protection, deploy and secret rules as strict as the hub's or stricter); when one of them can't, nothing is made. A hub that
  protects new projects protects a copy too. What was GIVEN to the project does not (folders, tools, approvals, grants, cloud agents, previews, no file
  limit): a person gives it to the copy again.
- PC_COPIED and PC_LEFT name every table that has a column for a project. hub_tests/project_copy_cases.py walks the database and fails for one that is
  in neither, so a later feature can't be forgotten: add its table to one of them, with the reason.
- request_id: the receipts of create_project, so a double press or a lost answer makes one copy.
- Undo takes the copy away again for an hour, while nobody has worked on it: no save, nothing in a table where work leaves a row (_PC_WORK), and its name,
  description, memories, decisions and limits as they were made (_pc_mark).
Owners only. Own table; plain SQL (SQLite and PostgreSQL). An older hub ignores it after a rollback, and the copy stays an ordinary project there."""
import hashlib, json, re, secrets, time
from hubstore import hosted_limits
from hubstore.admins import admin_name, admin_reads
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import project_held
from hubstore.lookups import _manifest, project
from hubstore.policy import _policy
from hubstore.projects import CREATE_RECEIPT_DAYS, RESERVED, _RID, _receipt
from hubstore.revisions import _commit, _project_delete_in
from hubstore.blobs import _drop_blobs, _unreferenced
from hubstore.start_page import _hub_own, _work
from hubstore.teamwork import hub_mode
from hubstore.undo import undo_keep, undo_kind, undo_put
from hubstore.usage_cost import SQ_MAX, UB_MAX
from hubstore import secret_checks as _pc_secrets

PC_SHOWN=50   # revisions offered in the box, beside every named one
_PC_DEPLOYS=dict(auto=0,granted=1,approve=2)
with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS project_copies(project TEXT PRIMARY KEY,source TEXT NOT NULL,revision INTEGER NOT NULL,at REAL NOT NULL,by TEXT NOT NULL DEFAULT '')")

# ---- what goes along: table -> (the column that names the project, the row as the copy gets it or None to leave it) ------------------------------------
def _pc_same(c,row,new,now): return row
def _pc_limit(own,hub): return own>0 and own>=hub   # one as strict as the hub's is still that project's own: it holds when the hub's is loosened. A looser one was given to it, and the loosest is no limit
def _pc_deploys(c,row,new,now): return row if _pc_limit(_PC_DEPLOYS.get(row['mode'],0),_PC_DEPLOYS.get(_policy(c)['deploys'],0)) else None
def _pc_secret_mode(c,row,new,now):
 rank=_pc_secrets._RANK; return row if _pc_limit(rank.get(row['mode'],0),rank.get(_pc_secrets._area_mode(_pc_secrets._values(c),'saves'),0)) else None
def _pc_guard(c,row,new,now): return dict(row,since=now,allow_until=None)   # the guard goes along, a time somebody allowed removals for does not
def _pc_page(c,row,new,now): return dict(row,revision=0)   # so the hub knows its own part of the start page again and brings it up to date
def _pc_decision(c,row,new,now):
 if row['state']!='active' or row['expires'] and row['expires']<=now: return None
 return dict(row,id='dec_'+secrets.token_hex(6),revision=1,replaces='',replaced_by='',evidence=json.dumps([e for e in json.loads(row['evidence']) if e.get('kind')!='revision'],ensure_ascii=False))   # revision numbers belong to the other project
def _pc_budget(c,row,new,now):
 if row['scope']!='project': return None
 if c.execute('SELECT count(*) FROM usage_budgets').fetchone()[0]>=UB_MAX: raise ValueError(f'The copy needs a budget of its own, and this hub has its {UB_MAX} already: delete one first')
 return dict(row,id='ub_'+secrets.token_hex(6),created=now,updated=now)
def _pc_quota(c,row,new,now):
 if row['scope']!='project': return None
 if c.execute('SELECT count(*) FROM storage_quotas').fetchone()[0]>=SQ_MAX: raise ValueError(f'The copy needs a storage quota of its own, and this hub has its {SQ_MAX} already: delete one first')
 return dict(row,id='sq_'+secrets.token_hex(6),created=now,updated=now)
def _pc_grant(c,row,new,now): return row if c.execute('SELECT 1 FROM protected WHERE project=?',(new,)).fetchone() else None   # the computers a protected project is open to; elsewhere a grant only gives
PC_COPIED=dict(dev_projects=('project',_pc_same),dev_checks=('project',_pc_same),dev_egress=('project',_pc_same),live_checks=('project',_pc_same),project_state_settings=('project',_pc_same),
 start_page_marks=('project',_pc_page),dm_decisions=('project',_pc_decision),route_rules=('scope',_pc_same),ac_policies=('project',_pc_same),look_limits=('project',_pc_same),change_review=('project',_pc_same),removal_guard=('project',_pc_guard),
 secret_check_projects=('project',_pc_secret_mode),deploy_rules=('project',_pc_deploys),protected=('project',_pc_same),grants=('project',_pc_grant),usage_budgets=('target',_pc_budget),storage_quotas=('target',_pc_quota),project_looks=('project',_pc_same))   # project_looks: 1.295.0
PC_MEMORIES=dict(memories=('project',_pc_same),memory_writers=('scope',_pc_same))   # only with "Its memories"
PC_MADE=('checkpoints','file_versions','search_files','search_heads','provenance_records','live_check_runs','project_copies','create_receipts','np_looks','np_base')   # what the copy's own first revision and this module write

# ---- what stays: why -> the tables. A new table with a column for a project goes here or above, or the test of this file fails --------------------------
PC_LEFT={why:tuple(tables.split()) for why,tables in {
 'history: a copy starts with one revision':'pruned revision_names save_sessions memory_versions impact_marks impact_items project_template_applies sp_imports',
 'what was done and seen there, not a setting':'''ac_events again alert_faults audit audit_trail agent_results agent_save_problems agent_status board_settings_changes cn_rehearsals detection_cases detection_evidence event_rule_runs
  flight_records flow_start_log handoffs hold_copies hub_answers lesson_more board_lessons memory_marks opencode_setup_runs plugin_runs recipe_flow_runs release_good release_runs removal_asks rule_misses
  route_counts session_looks storage_measure storage_alerts task_logs text_runs undo_bin usage_tokens webhook_events hh_asked hh_quiet hh_seen review_notes review_reads ready_marks agent_asks outside_calls
  meaning_vectors planted_items sb_bundles write_ups first_plans pl_leads pl_says pl_turns pl_work pl_notes pl_asks pl_helps pl_stuck experiments exp_trials''',   # the hub works out meaning_vectors and planted_items again by itself
 'the board and what is under way: a copy has no work':'''ac_holds board_disk_holds board_folders board_groups board_intent board_previews board_replays board_tasks board_tools change_proposals clashes cl_attempts
  cloud_runs conv_carry conversations git_ci_holds in_incidents in_remedies in_signals live_check_holds locks mp_requests prompt_handoffs release_holds release_part_holds release_parts scratch tasks tk_sessions
  look_told tracker_items worker_receipts od_drafts od_plans di_pages impact_flags peer_holds task_templates people_tasks people_from board_plans board_assumed take_outs np_fine''',
 'computers, deploys and tests that run by themselves start off':'''homes deploy_heads deploy_targets release_rules cn_objectives dr_baselines bs_runs mt_runs mt_schedules mf_repairs mf_settings mq_entries mq_settings mq_tests rl_runs rp_runs rs_runs
  fx_instances live_check_results dep_checks dep_entries dep_projects readme_refresh readme_runs retention''',
 'work that starts by itself starts off':'event_rules recipes routines later_sends outside_doors',
 'links to other places start off':'''git_ci git_conflicts git_link_files git_link_revs git_link_signing git_links git_proposals git_push_offers git_stages git_work git_work_items peer_conflicts peer_gone peer_link_files
  peer_links peer_marks peer_rewinds peer_shares peer_taken pj_inbound pj_jobs share_links online_pages progress_pages progress_steps progress_notes impact_uses related_projects webhooks''',
 'given to that project by a person: the copy asks again':'project_limits project_tools project_tools_off approval_grants approval_decisions allow_links board_skip conv_carry_rules cloud_projects preview_open_projects preview_openings od_devices',
 'people: a copy has no members, and what each of them set for themselves stays theirs':'project_members group_projects sso_members talks usage_alert_rules quick_notes',
 'what a computer keeps for itself of that project\'s own folder':'local_undo_folders local_undo_asks',   # 1.266.0 (hubstore/local_undo.py)
 'what a computer says of its own folder of that project':'unsaved_folders unsaved_asks',   # 1.277.0 (hubstore/unsaved.py)
 'what the log of that project\'s own app said: a copy is not deployed, and asks again':'app_error_watch app_error_looks app_errors',   # 1.278.0 (hubstore/app_errors.py)
 'the break-in test starts off in a copy, and what it found belongs to that project':'bi_projects bi_runs bi_holes',   # 1.325.0 (hubstore/break_in.py)
 'what the app tester found in that project, and its switch, which spends: a copy starts with it off':'at_settings at_runs at_finds',   # 1.322.0 (hubstore/app_tester.py)
 'secrets stay where they are':'secret_names secret_presence',
 'a project in the bin is no project to copy':'project_bin project_bin_rows project_bin_history',   # 1.328.0 (hubstore/project_bin.py)
 'the hold covers that project; the audit line names both':'legal_holds',
 'archived or not is that project\'s own':'project_flags',
 'what plugins keep and asked for in that project: a copy starts empty':'plugin_items plugin_asks',   # 1.310.0 (hubstore/plugin_store.py)
 'not about one project, or a list of projects that the copy joins only by hand':'''board_agents project_templates hub_update_requests notify_desktop_inbox notify_desktop_seen notify_failing notify_waiting oauth_codes oauth_requests offsite_copies
  opencode_config_active opencode_config_tests opencode_configs usage_levels board_uptime''',
}.items()}

# ---- was it worked on since (Undo) ------------------------------------------------------------------------------------------------------------------------
# A copy starts without a row in any of these, and a row comes only from a person or an agent. Left out are tables that the hub fills by itself after a
# save (what it looked at, measured and drew up), what happened there without being work, and those that name no single project.
_PC_LOOKED=frozenset(('pruned','impact_marks','live_check_results','live_check_holds','dep_checks','dep_entries','dep_projects','readme_refresh','readme_runs','deploy_heads','ac_holds','git_ci_holds','release_holds',
 'release_part_holds','peer_holds','board_disk_holds','in_signals','di_pages','worker_receipts'))
_PC_WORK=tuple(t for why,ts in PC_LEFT.items() if not why.startswith(('what was done and seen','not about one project')) for t in ts if t not in _PC_LOOKED)+('review_notes','ready_marks','hub_answers','agent_asks','board_lessons','removal_asks')
_PC_NAMED=dict(secret_names='scope',memory_versions='scope',board_groups='scope',impact_flags='target',legal_holds='target',usage_alert_rules='target',board_skip='id')   # the column that names the project, where it is not called so
def _pc_mark(c,project_id):
 """What a copy holds of its own (name, description, memories, decisions, limits) as one value: another one later means that somebody changed it."""
 p=project(c,project_id); h=hashlib.sha256(json.dumps([p['name'],p['description']]).encode())
 for table,(col,_) in sorted({**PC_COPIED,**PC_MEMORIES}.items()):
  if table!='start_page_marks': h.update(json.dumps([table,sorted(json.dumps(r,sort_keys=True,default=str) for r in _pc_rows(c,table,col,project_id))]).encode())   # the start page the hub keeps by itself
 return h.hexdigest()
def _pc_worked(c,project_id,mark):
 """Whether somebody worked on this copy since it was made."""
 if _work(c,project_id,1)[0]['revision']!=1 or mark and mark!=_pc_mark(c,project_id): return True
 for t in _PC_WORK:
  cols=[r[1] for r in c.execute(f'PRAGMA table_info({t})')]; col=_PC_NAMED.get(t,'project')
  if col in cols and c.execute(f'SELECT 1 FROM {t} WHERE {col}=? LIMIT 1',(project_id,)).fetchone(): return True
 return False
def _pc_key(table,project_id): return 'project:'+project_id if table=='route_rules' else project_id
def _pc_rows(c,table,col,project_id): return [dict(r) for r in c.execute(f'SELECT * FROM {table} WHERE {col}=?',(_pc_key(table,project_id),)).fetchall()]

# ---- the box --------------------------------------------------------------------------------------------------------------------------------------------
def _pc_n(n,one,many=''): return f"{n:,} {one if n==1 else many or one+'s'}"
def _pc_name(c,name):
 """"Thesis (copy)", or the first number that is free."""
 names={' '.join(r[0].split()).casefold() for r in c.execute('SELECT name FROM projects')}; base=' '.join(name.split()); i=1
 while True:
  end=' (copy)' if i==1 else f' (copy {i})'; got=base[:120-len(end)].rstrip()+end
  if got.casefold() not in names: return got
  i+=1
def _pc_source(c,project_id,revision):
 """(the project, the revision to copy, its row), or why not."""
 p=project(c,project_id)
 if not p['revision']: raise ValueError('There is nothing to copy yet: save some files first')
 rev=p['revision'] if revision is None else revision
 if isinstance(rev,bool) or not isinstance(rev,int) or rev<1: raise ValueError('Name the revision by its number')
 r=c.execute('SELECT * FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
 if not r: raise ValueError(f'Revision {rev} was pruned: only its summary is kept, so it cannot be copied' if c.execute('SELECT 1 FROM pruned WHERE project=? AND revision=?',(project_id,rev)).fetchone() else 'Revision not found')
 return p,rev,r
def project_copy_plan(project_id: str,revision: int | None=None):
 """Admin (portal), owners: what a copy of this project would be, for the box that asks: a free name, the revisions to choose from, how many files and
 memories, what comes along (along), what starts empty or off (starts), and what to know first (notes). Nothing is made."""
 with connect() as c:
  p,rev,r=_pc_source(c,project_id,revision); n=lambda t,col='project': len(_pc_rows(c,t,col,project_id)); now=time.time(); along=[]; notes=[]
  along.append(_pc_n(len(json.loads(r['manifest'])),'file')+f' of revision {rev}')
  if p['description']: along.append('its description')
  if n('project_looks'): along.append('its group, colour and mark')   # 1.295.0
  env=[w for t,w in (('dev_projects','the environment'),('dev_egress','the list of sites it may reach')) if n(t)]; along+=env
  row=c.execute('SELECT settings FROM live_checks WHERE project=?',(project_id,)).fetchone(); checks=len(json.loads(row[0]).get('checks') or []) if row else 0
  if checks: along.append(_pc_n(checks,'check')+' before going live')
  if n('dev_checks'): along.append('how board work is checked')
  if n('project_state_settings'): along.append('how its start page and notes are kept')
  dec=sum(1 for x in _pc_rows(c,'dm_decisions','project',project_id) if _pc_decision(c,x,'',now))
  if dec: along.append(_pc_n(dec,'rule')+' for agents')
  rules=c.execute('SELECT rules FROM route_rules WHERE scope=?',(_pc_key('route_rules',project_id),)).fetchone(); rules=json.loads(rules[0]) if rules else {}; caps=rules.get('caps') or {}
  if rules.get('data')=='no_cloud': along.append('no cloud services')
  if rules.get('computers'): along.append('the computers it may use')
  if rules and not (rules.get('data')=='no_cloud' or rules.get('computers')): along.append('its routing rules')
  budgets=[x for t in ('usage_budgets','storage_quotas') for x in _pc_rows(c,t,'target',project_id) if x['scope']=='project']; paused=c.execute('SELECT state FROM ac_policies WHERE project=?',(project_id,)).fetchone()
  if any(caps.values()) or budgets: along.append('its caps'); notes.append('Caps count for each project, so the copy gets its own, with the same amounts.')
  if paused: along.append('what may happen by itself')
  if n('look_limits'): along.append('how much may wait for you')   # 1.273.0
  if paused and paused['state']=='paused': notes.append('Work is paused there, so it is paused in the copy as well.')
  along+=[w for t,w in (('change_review','changes wait for review'),('removal_guard','removals need your yes')) if n(t)]
  if n('protected') or _policy(c)['protect_new_projects']: along.append('which computers may change it')
  if not n('protected') and _policy(c)['protect_new_projects']: notes.append('This hub protects new projects, so no computer may change the copy until you grant it that.')
  if any(_pc_secret_mode(c,x,'',now) for x in _pc_rows(c,'secret_check_projects','project',project_id)): along.append('its secret checks')
  if any(_pc_deploys(c,x,'',now) for x in _pc_rows(c,'deploy_rules','project',project_id)): along.append('its deploy rule')
  if n('release_rules'): notes.append('Its release safeguards guard a deploy, and a copy deploys nowhere. Set them again before you give the copy a home.')
  if n('project_limits'): notes.append('There is no file size limit there. The copy has the usual one for what is saved later.')
  mem=n('memories'); multi=hub_mode(c)=='multi'
  if multi: notes.append('The copy has no members until you add some.'+(' Whoever you add can read its memories.' if mem else ''))
  if project_held(c,project_id): notes.append('A legal hold covers this project. It does not cover the copy.')
  named={x['revision']:x['name'] for x in c.execute('SELECT revision,name FROM revision_names WHERE project=?',(project_id,))}; revs=[]
  for x in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC',(project_id,)):
   if len(revs)<PC_SHOWN or x['revision'] in named or x['revision']==rev: revs.append(dict(revision=x['revision'],created=x['created'],name=named.get(x['revision'],''),summary=_cut(' '.join(str(json.loads(x['metadata']).get('summary') or '').split()),80)))
  return dict(project=project_id,source=p['name'],name=_pc_name(c,p['name']),revision=rev,latest=p['revision'],revisions=revs,memories=mem,along=along,notes=notes,
   starts=['history','board','computers that hold it','deploys','Git link','routines','schedules','share links','progress pages','people','secrets'])

# ---- the copy --------------------------------------------------------------------------------------------------------------------------------------------
def project_copy(project_id: str,name: str='',revision: int | None=None,memories: bool=True,request_id: str='',_actor=None):
 """Admin (portal), owners: a new project from one revision of this one (the latest unless you name another): its files, description, environment, checks,
 decisions for agents and every limit, and with memories its memories. History, board, homes, deploys, Git link, routines, schedules, share links, people
 and secrets start empty or off, and what was given to the project is not given to the copy. request_id (16 to 80 letters, digits, - or _): the same
 request again answers the same copy. Answers the copy's id, name and `undo`, the value undo_restore takes to remove it again while nobody worked on it."""
 if type(memories) is not bool: raise ValueError('memories is true or false')
 if not isinstance(name,str) or len(name)>120: raise ValueError('A name is up to 120 characters')
 from hubstore.board import _LONE   # here: board is a large module, and this is all that is needed of it
 name=_LONE.sub(chr(0xfffd),name).replace('\x00','')
 if request_id and not _RID.fullmatch(str(request_id)): raise ValueError('request_id is 16 to 80 letters, digits, - or _')
 digest=hashlib.sha256(json.dumps(['copy',project_id,' '.join(name.split()),revision,memories],ensure_ascii=False).encode('utf-8','replace')).hexdigest(); caller='web:'+((_actor or {}).get('user') or '')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if request_id and (got:=_receipt(c,request_id,caller,digest)): return dict(_pc_said(c,got),replayed=True)
  p,rev,r=_pc_source(c,project_id,revision); name=name.strip() or _pc_name(c,p['name'])
  if ' '.join(name.split()).casefold() in {x.casefold() for x in RESERVED} and c.execute('SELECT 1 FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE lower(trim(p.name))=? AND f.archived IS NULL',(' '.join(name.split()).casefold(),)).fetchone():
   raise ValueError(f'{name} already exists: computers install the one project with that name, so pick another name')
  hosted_limits.check(c,'projects')
  new=(re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:60] or 'project')+'-'+secrets.token_hex(3); by=admin_name(_actor) if _actor else 'You (portal)'
  if request_id:
   c.execute('DELETE FROM create_receipts WHERE created<?',(now-CREATE_RECEIPT_DAYS*86400,)); c.execute('INSERT INTO create_receipts(request_id,caller,input,project,created) VALUES(?,?,?,?,?)',(request_id,caller,digest,new,now))
  c.execute('INSERT INTO projects VALUES(?,?,?,0,?)',(new,name,p['description'],now))
  words=dict(prompt='',next_steps='')   # as a restore does: what comes next there comes next here; the hub's own follow-up saves say nothing of it
  for x in c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision<=? ORDER BY revision DESC LIMIT 20',(project_id,rev)).fetchall():
   m=json.loads(x['metadata'])
   if not _hub_own(m): words=dict(prompt=m.get('prompt',''),next_steps=m.get('next_steps','')); break
  _commit(c,new,1,dict(summary=f"Copied from {_cut(p['name'],120)}, revision {rev}",model='',device='',event_id='',**words),json.loads(r['manifest']),'web')
  for table,(col,fn) in {**PC_COPIED,**(PC_MEMORIES if memories else {})}.items():
   for row in _pc_rows(c,table,col,project_id):
    row=fn(c,dict(row,**{col:_pc_key(table,new)}),new,now)
    if row is not None: undo_put(c,table,row)
  if _policy(c)['protect_new_projects']: c.execute('INSERT OR IGNORE INTO protected VALUES(?,?)',(new,now))   # as for any new project (hubstore/policy.py _project_created), whatever the first one had
  c.execute('INSERT INTO project_copies(project,source,revision,at,by) VALUES(?,?,?,?,?)',(new,project_id,rev,now,by[:120]))
  c.execute('INSERT INTO audit(at,actor,operation,target) VALUES(?,?,?,?)',(now,by[:120],'project_copy',f"{project_id} revision {rev} to {new}{' (a legal hold covers the first)' if project_held(c,project_id) else ''}"[:200]))
  token=undo_keep(c,'project_copy',name,dict(copy=new,source=project_id,mark=_pc_mark(c,new)),who='web',now=now)
  return dict(_pc_said(c,new),replayed=False,undo=token)
def _pc_said(c,new):
 p=project(c,new); return dict(id=new,name=p['name'],revision=p['revision'],**(_pc_of(c,new) or {}))
def _pc_of(c,project_id):
 r=c.execute('SELECT k.source,k.revision,k.at,k.by,p.name FROM project_copies k LEFT JOIN projects p ON p.id=k.source WHERE k.project=?',(project_id,)).fetchone()
 return dict(source=r['source'] if r['name'] is not None else '',source_name=r['name'] or '',source_revision=r['revision'],copied=r['at'],copied_by=r['by']) if r else None
def project_copy_of(project_id: str,_actor=None):
 """Admin (portal): where this project was copied from: the project (source '' when it was deleted since), its revision and when; copy false when it is
 no copy."""
 with connect() as c:
  if not admin_reads(c,_actor,project_id): raise ValueError('Project not found')
  project(c,project_id); got=_pc_of(c,project_id)
  if got and got['source'] and not admin_reads(c,_actor,got['source']): got.update(source='',source_name='',hidden=True)   # nor is it said to be deleted
 return dict(got or {},copy=bool(got))
def _pc_undo(c,x,ctx,row):
 """Undo of a copy: the project goes again, unless somebody worked on it since (hubstore/undo.py)."""
 new=x['copy']; p=c.execute('SELECT * FROM projects WHERE id=?',(new,)).fetchone()
 if not p: raise ValueError('it was deleted since')
 if _pc_worked(c,new,x.get('mark')): raise ValueError('somebody worked on it since. Delete it on its own page if it should go')
 hashes=_project_delete_in(c,new)
 for table,(col,_) in PC_COPIED.items(): c.execute(f'DELETE FROM {table} WHERE {col}=?',(_pc_key(table,new),))
 _drop_blobs(c,_unreferenced(c,hashes),True)
undo_kind('project_copy',_pc_undo,owner=True,noun=('copy','copies'))
