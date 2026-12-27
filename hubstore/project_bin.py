"""A bin for deleted projects (hub 1.328.0; docs/project-bin.md): the portal's Delete project puts it here for PB_DAYS days, and an owner brings it back or
removes it for good. What deletes a throwaway project inside the hub (a preview, a stage) and "delete a project and its data" (Settings, Data) are final as before.

- As with hubstore/undo.py nothing learns a "deleted" mark: the delete is the one that was always there, in one transaction, and what it took is kept beside
  the live tables first. So the project is gone at once for people, agents, computers, searches, links and everything that starts by itself.
- What is kept is found out, not listed: every row that names the project (_pb_look) is read before and after, and what is missing afterwards is kept. A table
  that a later feature adds is in it without a word here. The history has a table of its own with the columns of `checkpoints`, and hubstore/blobs.py counts
  it as use, so its files stay stored.
- A few tables are cleared only later, by a sweep that finds no project (PB_SWEPT), and open board tasks used to stay behind and could still go to an agent:
  both go into the bin at once. What is a record of what happened stays where it is, as it always did: audit trail, usage, cost, finished work.
- Back within the hour (PB_SOON) it is as it was. Later it is paused, and what starts by itself is off, so that nothing begins behind your back.
- A legal hold on a project goes on in the bin, and one can be placed there. Emptying waits for it, and for a hold on a person whose work is in it.
Own tables only; plain SQL for SQLite and PostgreSQL. An older hub ignores the bin after a rollback; a file it cleared meanwhile is said when bringing back."""
import base64, json, time
from collections import Counter
from hubstore import hosted_limits
from hubstore.admins import admin_name
from hubstore.audit_trail import audit_trail_record
from hubstore.blobs import _drop_blobs, _sizes, _unreferenced
from hubstore.db import connect
from hubstore.file_versions import _marks, _marks_set
from hubstore.formats import _cut
from hubstore.holds import HELD_KEYS, Held, hold_refuse, project_held
from hubstore.restores import _rs_free_name, _rs_insert
from hubstore.revisions import _project_delete_in
from hubstore.search import _index_files

PB_DAYS=30
PB_SOON=3600        # brought back within the hour, like every other Undo: as it was
PB_CHUNK=200        # rows kept in one line of project_bin_rows
PB_WHY='The project was in the bin'
# Never looked at: records of what happened, which outlive a project; what a person has for themselves; and what is worked out again.
PB_STAYS=frozenset('''audit audit_trail usage_tokens flight_records flight_seen hold_copies webhook_events detection_cases detection_evidence create_receipts prompt_handoffs route_counts
 undo_bin quick_notes checkpoints blobs big_blobs big_parts big_upload_parts search_heads meaning_vectors project_bin project_bin_rows project_bin_history'''.split())
PB_ENDS=frozenset('locks agent_status agent_save_problems agent_asks preview_openings'.split())   # ends with the delete: who held or did something at that moment
PB_SWEPT=('dep_projects','dep_entries','dep_checks','readme_refresh','readme_runs','live_checks')   # and all of git_* and peer_*: a link without its project
_OPEN="project=? AND status NOT IN ('done','cancelled')"
# What hangs on a row that names the project, without naming it: table, column, where its values come from.
PB_HANGS=(('handoff_reports','handoff','SELECT id FROM handoffs WHERE project=?'),('again_runs','problem','SELECT id FROM again WHERE project=?'),
 ('blank_answers','what',"SELECT 'template:'||id FROM task_templates WHERE project=?"),('people_waits','task','SELECT id FROM people_tasks WHERE project=?'),
 ('people_told','task','SELECT id FROM people_tasks WHERE project=?'),*((t,'proposal','SELECT id FROM git_proposals WHERE project=?') for t in ('git_proposal_files','git_proposal_saves')),('online_files','page','SELECT id FROM online_pages WHERE project=?'),('ask_files','place',"SELECT 'b:'||id FROM board_tasks WHERE project=?"),
 ('usage_budget_alerts','budget',"SELECT id FROM usage_budgets WHERE scope='project' AND target=?"),('thinking_picks','id',f'SELECT id FROM board_tasks WHERE {_OPEN}'),
 ('related_projects','first_id','SELECT id FROM projects WHERE id=?'),('related_projects','second_id','SELECT id FROM projects WHERE id=?'),
 *((t,'scope','SELECT id FROM projects WHERE id=?') for t in ('memory_versions','memory_writers','memory_marks')),
 *((t,'target','SELECT id FROM projects WHERE id=?') for t in ('usage_budgets','storage_quotas')))
with connect() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS project_bin(project TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',revision INTEGER NOT NULL,updated REAL NOT NULL,
  deleted REAL NOT NULL,until REAL NOT NULL,by_name TEXT NOT NULL DEFAULT '',size INTEGER NOT NULL DEFAULT 0,counts TEXT NOT NULL DEFAULT '{}',was TEXT NOT NULL DEFAULT '{}');
 CREATE TABLE IF NOT EXISTS project_bin_rows(n INTEGER PRIMARY KEY,project TEXT NOT NULL,tbl TEXT NOT NULL,data TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS project_bin_rows_project ON project_bin_rows(project);''')

# ---- what belongs to a project ------------------------------------------------------------------------------------------------------------------------
def _pb_marks(n): return ','.join('?'*n)
def _pb_look(c,pid):
 """[(table, column, values)] of every row that names this project or hangs on one that does. The values are read now, so the same rows are asked for again
 when what they hung on is gone."""
 tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]; out=[]
 cols={t:{r[1] for r in c.execute(f'PRAGMA table_info({t})')} for t in tables if t not in PB_STAYS and not t.startswith(('sqlite_','search_files'))}
 work=[r[0] for r in c.execute(f'SELECT id FROM board_tasks WHERE {_OPEN}',(pid,))]
 for t,have in sorted(cols.items()):
  if 'project' in have: out.append((t,'project',[pid]))
  elif 'task' in have and work: out.append((t,'task',work))   # its id is made up and long, so another feature's `task` never holds one by chance
 for t,col,sql in PB_HANGS:
  if t in cols and col in cols[t] and (got:=[r[0] for r in c.execute(sql,(pid,))]): out.append((t,col,got))
 return out
def _pb_read(c,look):
 """{table: [rows]}. A row that is found twice is one row."""
 got={}
 for t,col,values in look:
  rows=got.setdefault(t,{})
  for i in range(0,len(values),400):
   part=values[i:i+400]
   for r in c.execute(f'SELECT * FROM {t} WHERE {col} IN ({_pb_marks(len(part))})',part):
    d=dict(r)
    if t in ('usage_budgets','storage_quotas') and d['scope']!='project': continue
    rows[tuple(d.values())]=d
 return {t:list(r.values()) for t,r in got.items() if r}
def _pb_clear(c,pid):
 """What the ordinary delete leaves for a sweep, or leaves behind although it could still start."""
 for t in [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]:
  if t in PB_SWEPT or t.startswith(('git_','peer_')) and 'project' in {r[1] for r in c.execute(f'PRAGMA table_info({t})')}: c.execute(f'DELETE FROM {t} WHERE project=?',(pid,))
 work=[r[0] for r in c.execute(f'SELECT id FROM board_tasks WHERE {_OPEN}',(pid,))]
 for i in range(0,len(work),400):
  part=work[i:i+400]; q=_pb_marks(len(part))
  c.execute(f"UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE status='pending' AND id IN (SELECT handoff FROM board_tasks WHERE id IN ({q}))",(time.time(),*part))   # not taken yet, so no agent begins
  for t,col,_ in _pb_look(c,pid):
   if col=='task' and t!='board_tasks': c.execute(f'DELETE FROM {t} WHERE task IN ({q})',part)
  c.execute(f'DELETE FROM board_tasks WHERE id IN ({q})',part)
def _pb_out(v): return {'b64':base64.b64encode(bytes(v)).decode()} if isinstance(v,(bytes,bytearray,memoryview)) else v
def _pb_in(v): return base64.b64decode(v['b64']) if isinstance(v,dict) else v
def _pb_keep(c,pid,t,rows):
 cols=list(rows[0])
 for i in range(0,len(rows),PB_CHUNK):
  c.execute('INSERT INTO project_bin_rows(project,tbl,data) VALUES(?,?,?)',(pid,t,json.dumps(dict(cols=cols,rows=[[_pb_out(r[k]) for k in cols] for r in rows[i:i+PB_CHUNK]]),ensure_ascii=False)))
def _pb_rows(c,pid):
 """(n, table, [rows]) of what is kept."""
 for r in c.execute('SELECT n,tbl,data FROM project_bin_rows WHERE project=? ORDER BY n',(pid,)).fetchall():
  d=json.loads(r['data']); yield r['n'],r['tbl'],[{k:_pb_in(v) for k,v in zip(d['cols'],row)} for row in d['rows']]

# ---- into the bin -------------------------------------------------------------------------------------------------------------------------------------
def bin_put(c,p,by):
 """Inside the caller's transaction: move a project into the bin. A legal hold refuses it, as it refuses the delete."""
 pid=p['id']; now=time.time(); hold_refuse(c,pid,'deleted')
 _pb_drop(c,pid)   # nothing can be here under this id; if something is, it is older than what goes in now
 look=_pb_look(c,pid); before=_pb_read(c,look); sizes=set()
 for (m,) in c.execute('SELECT manifest FROM checkpoints WHERE project=?',(pid,)): sizes.update(json.loads(m).values())
 was=dict(schedules=[r[0] for r in c.execute("SELECT id FROM mt_schedules WHERE project=? AND state='on'",(pid,))],
  routines=[[r[0],r[1]] for r in c.execute('SELECT r.id,r.next_run FROM routines r JOIN recipes x ON x.routine=r.id WHERE x.project=? AND r.enabled=1',(pid,))])
 c.execute('INSERT INTO project_bin_history(project,revision,created,metadata,manifest) SELECT project,revision,created,metadata,manifest FROM checkpoints WHERE project=?',(pid,))
 _project_delete_in(c,pid); _pb_clear(c,pid)
 left=_pb_read(c,look); kept={}
 for t,rows in before.items():
  if t in PB_ENDS: continue
  stay=Counter(tuple(r.values()) for r in left.get(t,())); gone=[r for r in rows if not stay[tuple(r.values())]]
  if gone: kept[t]=gone; _pb_keep(c,pid,t,gone)
 n=lambda t: len(kept.get(t,())); counts=dict(revisions=c.execute('SELECT count(*) FROM project_bin_history WHERE project=?',(pid,)).fetchone()[0],memories=n('memories'),tasks=n('board_tasks'))
 until=now+PB_DAYS*86400
 c.execute('INSERT INTO project_bin(project,name,description,revision,updated,deleted,until,by_name,size,counts,was) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
  (pid,p['name'],p['description'] or '',p['revision'],p['updated'],now,until,_cut(by,120),sum(_sizes(c,sizes).values()),json.dumps(counts),json.dumps(was)))
 return dict(deleted=True,bin=True,id=pid,name=p['name'],until=until,days=PB_DAYS)
def _pb_row(c,project_id):
 r=c.execute('SELECT * FROM project_bin WHERE project=?',(project_id,)).fetchone() if isinstance(project_id,str) else None
 if not r: raise ValueError('That project is not in the bin')
 return dict(r)
def _pb_held(c,pid):
 """Why a legal hold keeps this in the bin, or ''."""
 if project_held(c,pid): return 'A legal hold covers this project'
 for (who,) in c.execute("SELECT target FROM legal_holds WHERE scope='person' AND ended IS NULL").fetchall()+c.execute(f'SELECT key FROM hold_keys WHERE key IN {HELD_KEYS}').fetchall():
  if c.execute('SELECT 1 FROM project_bin_rows WHERE project=? AND instr(data,?)>0 LIMIT 1',(pid,who)).fetchone() or c.execute('SELECT 1 FROM project_bin_history WHERE project=? AND instr(metadata,?)>0 LIMIT 1',(pid,who)).fetchone(): return 'A legal hold covers somebody whose work is in it'
 return ''

# ---- back ---------------------------------------------------------------------------------------------------------------------------------------------
def _pb_key(c,key):
 """The key a computer has now, when its key was replaced while the project was in the bin; '' when it has none any more."""
 for _ in range(20):
  if c.execute('SELECT 1 FROM tokens WHERE id=?',(key,)).fetchone(): return key
  r=c.execute('SELECT new FROM key_rotations WHERE old=?',(key,)).fetchone() or c.execute("SELECT new FROM key_moved WHERE old=? AND what='moved'",(key,)).fetchone()
  if not r: return ''
  key=r[0]
 return ''
def _pb_device(c,r,soon): return (k:=_pb_key(c,r['device'])) and dict(r,device=k)
def _pb_person(c,r,soon): return r if c.execute('SELECT 1 FROM users WHERE id=? AND coalesce(disabled,0)=0',(r['user'],)).fetchone() else None   # who left or was turned off meanwhile is no member again
def _pb_unasked(c,r,soon): return r if soon or r['state']!='asked' else None   # a computer would do it now, long after it was asked
def _pb_online(c,r,soon):
 """1.333.0: a page that was online comes back taken down, since nothing goes online but by somebody's press; under another name when its own was taken meanwhile."""
 name=r['name']
 if c.execute('SELECT 1 FROM online_pages WHERE name=?',(name,)).fetchone(): name=name[:41].rstrip('-')+'-'+r['id'][-6:]
 return dict(r,name=name,off=r['off'] or time.time())
# What does not simply come back: a row as it returns, or None to leave it out.
PB_BACK=dict(online_pages=_pb_online,homes=_pb_device,grants=_pb_device,deploy_targets=_pb_device,project_members=_pb_person,sso_members=_pb_person,local_undo_asks=_pb_unasked,unsaved_asks=_pb_unasked,
 group_projects=lambda c,r,soon: r if c.execute('SELECT 1 FROM hub_groups WHERE id=?',(r['grp'],)).fetchone() else None,
 tasks=lambda c,r,soon: r if soon or r['status'] in ('done','failed','skipped') else None,   # a deploy or a sync that nobody waits for any more
 handoffs=lambda c,r,soon: r if soon or r['status']!='pending' else dict(r,status='cancelled'))
def _pb_order(c,tables):
 """Tables with what they point at first."""
 needs={t:{r[2] for r in c.execute(f'PRAGMA foreign_key_list({t})')}&tables-{t} for t in tables}; out=[]
 while needs:
  go=sorted(t for t,n in needs.items() if not n&needs.keys()) or sorted(needs)
  out+=go; needs={t:n for t,n in needs.items() if t not in go}
 return out
def _pb_quiet(c,pid,name,now):
 """Back after more than an hour: what starts by itself is off until somebody switches it on. Returns what, for the message."""
 off=[]; has=lambda sql: c.execute(sql,(pid,)).fetchone()
 if has('SELECT 1 FROM homes WHERE project=?') or has('SELECT 1 FROM board_tasks WHERE project=?') or has('SELECT 1 FROM ac_policies WHERE project=?'): off.append('board work, merges and deploys')
 if c.execute('UPDATE pl_leads SET is_on=0,wake_at=NULL,why=? WHERE project=? AND is_on=1',(PB_WHY,pid)).rowcount: off.append('its project lead')
 if c.execute("UPDATE at_settings SET state='off',said=? WHERE project=? AND state='on'",(PB_WHY,pid)).rowcount: off.append('the app tester')
 if c.execute('UPDATE event_rules SET enabled=0,off_why=? WHERE project=? AND enabled=1',(PB_WHY,pid)).rowcount: off.append('its event rules')
 if c.execute("UPDATE outside_doors SET state='off',off_why=? WHERE project=? AND state<>'off'",(PB_WHY,pid)).rowcount: off.append('its addresses for work from outside')
 for t in ('mt_schedules','recipes'):
  if has(f'SELECT 1 FROM {t} WHERE project=?'): off.append(dict(mt_schedules='its scheduled tests',recipes='its routines')[t])
 return off
def project_bin_back(project_id: str,_actor=None):
 """Admin (portal), owners: bring a deleted project back out of the bin: its files and history, memories, board, settings, members and links. Within an hour of
 the delete it is as it was. Later it comes back paused, and what starts by itself is off: `paused` names it, and the project's Runs by itself switches it on
 again. A computer or a person that is gone meanwhile is left out. Its name gets "(restored)" when another project has it now."""
 now=time.time(); by=admin_name(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); b=_pb_row(c,project_id); soon=now-b['deleted']<PB_SOON
  if c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('This project is here again already')
  hosted_limits.check(c,'projects')
  want=set()
  for (m,) in c.execute('SELECT manifest FROM project_bin_history WHERE project=?',(project_id,)): want.update(json.loads(m).values())
  lost=len(want)-len(_sizes(c,want))
  if lost: raise ValueError(f"The hub no longer has {lost} of its files, so it cannot come back from the bin. Restore it from a backup (Settings, Data): remove it from the bin first")
  name=_rs_free_name(c,b['name']); rows={}; left=0
  c.execute('INSERT INTO projects(id,name,description,revision,updated) VALUES(?,?,?,?,?)',(project_id,name,b['description'],b['revision'],b['updated']))
  c.execute('INSERT INTO checkpoints(project,revision,created,metadata,manifest) SELECT project,revision,created,metadata,manifest FROM project_bin_history WHERE project=?',(project_id,))
  for _,t,got in _pb_rows(c,project_id): rows.setdefault(t,[]).extend(got)
  for t in _pb_order(c,set(rows)):
   got=[PB_BACK[t](c,r,soon) for r in rows[t]] if t in PB_BACK else rows[t]; got=[r for r in got if r]
   left+=len(rows[t])-_rs_insert(c,t,got)
  marks=_marks(c); marks.pop(project_id,None); _marks_set(c,marks)   # the backfill looks once whether a revision has no versions
  head=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,b['revision'])).fetchone(); _index_files(c,project_id,b['revision'],json.loads(head[0]) if head else {})
  paused=[]
  if soon:   # the sweeps may have looked in between
   was=json.loads(b['was'])
   for x in was['schedules']: c.execute("UPDATE mt_schedules SET state='on',reason='' WHERE id=? AND state='paused' AND reason='The project is gone'",(x,))
   for x,at in was['routines']:
    if c.execute("UPDATE recipes SET paused_why='' WHERE routine=? AND paused_why LIKE 'Its project was deleted%'",(x,)).rowcount: c.execute('UPDATE routines SET enabled=1,next_run=? WHERE id=?',(at,x))
  else: paused=_pb_quiet(c,project_id,name,now)
  _pb_drop(c,project_id)
 if paused and paused[0].startswith('board'):
  from hubstore.automation_control import control_pause
  control_pause(project_id,PB_WHY,by)
 return dict(id=project_id,name=name,renamed=name!=b['name'],soon=soon,paused=paused,left_out=left,revision=b['revision'])

# ---- the list, and for good ---------------------------------------------------------------------------------------------------------------------------
def project_bin_list():
 """Admin (portal), owners: the deleted projects that can still come back, the newest first: when and by whom each was deleted, until when it is kept, how much
 it holds, and why it cannot be removed (a legal hold). days: how long the bin keeps a project."""
 with connect() as c:
  rows=[dict(id=r['project'],name=r['name'],description=_cut(r['description'],300),deleted=r['deleted'],until=r['until'],by=r['by_name'],bytes=r['size'],revision=r['revision'],**json.loads(r['counts']),held=_pb_held(c,r['project']))
   for r in c.execute('SELECT * FROM project_bin ORDER BY deleted DESC').fetchall()]
 return dict(projects=rows,days=PB_DAYS)
def _pb_drop(c,pid):
 for t in ('project_bin_history','project_bin_rows','project_bin'): c.execute(f'DELETE FROM {t} WHERE project=?',(pid,))
def bin_remove(c,pid):
 """Inside the caller's transaction: remove one for good, with the stored files nothing else uses. Returns the bytes that were freed."""
 why=_pb_held(c,pid)
 if why: raise Held(why+': it cannot be removed from the bin')
 hashes=set()
 for (m,) in c.execute('SELECT manifest FROM project_bin_history WHERE project=?',(pid,)): hashes.update(json.loads(m).values())
 _pb_drop(c,pid); return _drop_blobs(c,_unreferenced(c,hashes),True)
def project_bin_remove(project_ids: list,_actor=None):
 """Admin (portal), owners: remove deleted projects from the bin for good, with their history and the stored files nothing else uses. This cannot be undone.
 project_ids: the ones to remove, as project_bin_list names them. One that a legal hold covers stays and is named in `left`."""
 if not isinstance(project_ids,list) or not project_ids or len(project_ids)>500 or not all(isinstance(x,str) for x in project_ids): raise ValueError('Say which projects to remove from the bin')
 gone=[]; left=[]; freed=0
 for pid in dict.fromkeys(project_ids):
  with connect() as c:
   c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT name FROM project_bin WHERE project=?',(pid,)).fetchone()
   if not r: continue   # brought back or cleared meanwhile
   try: freed+=bin_remove(c,pid); gone.append(r[0])
   except Held as e: left.append(dict(name=r[0],why=str(e)))
 return dict(removed=gone,left=left,bytes=freed)
def bin_tidy(now=None):
 """Hourly (hubstore/data_rules.py data_rules_tick): what was in the bin for PB_DAYS days goes for good, unless a legal hold covers it."""
 now=now or time.time(); done=0
 with connect() as c: due=[(r[0],r[1]) for r in c.execute('SELECT project,name FROM project_bin WHERE until<?',(now,))]
 for pid,name in due:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   if _pb_held(c,pid) or not c.execute('SELECT 1 FROM project_bin WHERE project=? AND until<?',(pid,now)).fetchone(): continue
   bin_remove(c,pid); done+=1
  audit_trail_record('project_bin_cleared','ok','change',key='',key_label='The hub',target=pid,project=pid,detail=dict(name=name,days=PB_DAYS))
 return done
def bin_forget_person(c,user):
 """A person's data is deleted (hubstore/data_rules.py): what is theirs goes from the bin too, and their name from what is the project's."""
 mine={'user','owner','person','account','who'}; theirs={'project_members','sso_members','hub_answers','write_ups','ask_files','review_reads','review_notes','lesson_more','session_looks','blank_answers'}
 for r in c.execute('SELECT n,tbl,data FROM project_bin_rows WHERE instr(data,?)>0',(user,)).fetchall():
  d=json.loads(r['data']); at=[i for i,k in enumerate(d['cols']) if k in mine or k=='by_user']
  rows=[x for x in d['rows'] if r['tbl'] not in theirs or not any(x[i]==user for i in at)]
  d['rows']=[['' if i in at and v==user else v for i,v in enumerate(x)] for x in rows]
  c.execute('UPDATE project_bin_rows SET data=? WHERE n=?',(json.dumps(d,ensure_ascii=False),r['n']))
