"""Retention, legal holds and data export (hub 1.55.0): the portal's Settings, Data tab. hubstore/holds.py, loaded early, has the tables, the
retention times the built-in tidies read and the SQL they use to skip what a hold covers. This module, loaded last, adds:

- data_settings and data_retention_set: how long quick-task prompts, replies and agent activity are kept (unset: the built-in times, so
  nothing goes sooner than before), and the audit trail's kept days; the other things the hub keeps for a while are listed with where to change
  them. data_rules_tick (hubweb/maintenance.py) runs the tidies hourly, so a shorter time takes effect without waiting for new work.
- legal_hold_place, legal_hold_end and legal_hold_copies_clear: a hold on a project, or on a multi-user hub on a person. While it is open the
  tidies skip what it covers, history pruning and the deletes are refused, and the triggers below copy anything still removed (a revoked key's
  Agents now rows, a memory saved over) to hold_copies. Ending a hold keeps those copies until an owner clears them.
- project_export and person_export: everything the hub keeps about one project (its history, memories, handoffs, tasks and logs,
  scratchpad, locks, members, token reports, Agents now rows, audit trail entries, holds and kept copies; its files are the project's ZIP
  download), or about one person (their account, keys, memberships, sign-in links, alert destinations, rules, token reports, quick tasks, audit
  trail entries and holds), as one JSON file. Each kind is capped at DR_EXPORT_ROWS rows, newest first, and the file says which were cut.
- project_data_delete and person_data_delete: a preview of what goes, then, with the name typed, the project with its history and leftovers
  (token reports, Agents now rows, its budgets and quotas), or a person who was offboarded first with their account and personal records. What
  they made in projects stays (saves, memories, scratchpad posts, handoffs), as offboarding keeps it. Audit trail entries stay for the trail's
  kept days either way: the chain must stay whole. A legal hold refuses both.

One person or several: person holds, person exports and deletes exist only on a multi-user hub. A person's hold placed while the hub had several
people stays in force if it switches to one (it only keeps things). Who (hubstore/admins.py): auditors read the tab; security admins also
place holds and export (never an admin's data); ending a hold, the retention times, clearing kept copies and the deletes are owners' (the hub
account and co-owners), each after a fresh sign-in. Every change and export is an audit trail entry and the 'data' alert, which names the
project or person and who acted, never the hold's reason. Nothing here names a computer."""
import json, secrets, sqlite3, time
from hubstore.db import connect
from hubstore.admins import admin_name
from hubstore.agent_asks import _ak_tidy
from hubstore.agent_status import _problems_tidy
from hubstore.audit_trail import AT_DEFAULTS, _at_settings, audit_trail_settings_set
from hubstore.blobs import _drop_blobs, _unreferenced
from hubstore.deploys import _forget
from hubstore.handoffs import _handoffs_tidy
from hubstore.holds import (HELD_KEYS, HELD_PROJECTS, HELD_USERS, HOLD_REASON_MAX, HOLD_SCOPES, Held, RT_BUILTIN, RT_KINDS, RT_LIMITS,
 RT_TASKS_BUILTIN, _rt_conf, hold_refuse, person_held, project_held, rt_days, rt_task_days)
from hubstore.lookups import project
from hubstore.memory_versions import MV_DAYS, MV_KEEP, mv_tidy
from hubstore.notify import notify_wanted
from hubstore.notify_send import notify_event
from hubstore.outside_store import od_forget_person
from hubstore.people_store import pt_forget_person, pt_tidy
import hubstore.progress_store   # noqa: F401  (its tables, for the triggers below)
import hubstore.online_store   # noqa: F401  (the same)
from hubstore.prompt_handoffs import _tidy as _prompt_tidy
from hubstore.review_store import review_tidy
from hubstore.quick_notes import qn_forget_person, qn_tidy   # its table too, for the triggers below (1.292.0)
from hubstore.my_words import mw_forget_person   # the same (1.305.0)
from hubstore.experiments_store import experiments_person_gone   # the same (1.324.0)
import hubstore.plugin_store   # noqa: F401  (its table, for the triggers below; 1.310.0)
from hubstore.revisions import _project_delete_in
from hubstore.teamwork import _teamwork_values, hub_mode
from hubstore.usage_cost import _uc_conf
from hubstore.users import _row

DR_EXPORT_ROWS=20000   # rows of one kind in an export, newest first
DR_LOG_CHARS=20000     # the end of each deploy log in an export
DR_ENDED_SHOWN=50      # ended holds listed under the open ones
DR_TICK_EVERY=3600     # seconds between the background tidies
DR_KINDS=dict(prompts='Quick task and handoff prompts, after they finish',
 replies='Replies to quick tasks, and what deploy tasks printed',
 activity='Agents now rows and ended file locks',
 audit='Audit trail entries')
_DR_LAST=[0.0]

# ---- the triggers that keep a copy of what a hold covers --------------------------------------------------------------------------------
# Whatever path removes a covered row (a revoked key's Agents now rows go with the key, a memory is saved over), the row is copied to
# hold_copies first, as JSON with every column. History, the project and the person themselves cannot go at all while held.
_NOW="(julianday('now')-2440587.5)*86400.0"
def _key_user(*refs):
 keys=','.join(refs)
 return (f"COALESCE((SELECT user FROM token_users WHERE token IN ({keys}) AND user IN {HELD_USERS} LIMIT 1),"
  f"(SELECT user FROM hold_keys WHERE key IN ({keys}) AND user IN {HELD_USERS} LIMIT 1),'')")
_KEEP=(   # table, the copy's project, the copy's person, when a hold covers the row
 ('memories','OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}'),
 ('memory_versions',"CASE WHEN OLD.scope='*' THEN '' ELSE OLD.scope END",_key_user('OLD.author','OLD.who'),f'OLD.scope IN {HELD_PROJECTS} OR OLD.author IN {HELD_KEYS} OR OLD.who IN {HELD_KEYS}'),   # 1.229.0
 ('handoffs','OLD.project',_key_user('OLD.from_device','OLD.to_device'),f'OLD.project IN {HELD_PROJECTS} OR OLD.from_device IN {HELD_KEYS} OR OLD.to_device IN {HELD_KEYS}'),
 ('prompt_handoffs',"''",_key_user('OLD.from_device','OLD.to_device','OLD.claimed_by'),f'OLD.from_device IN {HELD_KEYS} OR OLD.to_device IN {HELD_KEYS} OR OLD.claimed_by IN {HELD_KEYS}'),
 ('tasks','OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}'),
 ('task_logs',"COALESCE(OLD.project,'')","''",f'OLD.project IN {HELD_PROJECTS}'),
 ('scratch','OLD.project',_key_user('OLD.key'),f'OLD.project IN {HELD_PROJECTS} OR OLD.key IN {HELD_KEYS}'),
 ('locks','OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}'),
 ('usage_tokens','OLD.project',"COALESCE(OLD.user,'')",f'OLD.project IN {HELD_PROJECTS} OR OLD.user IN {HELD_USERS}'),
 ('audit_trail','OLD.project','OLD.user',f'OLD.project IN {HELD_PROJECTS} OR OLD.user IN {HELD_USERS}'),
 ('agent_status','OLD.project',_key_user('OLD.device'),f'OLD.project IN {HELD_PROJECTS} OR OLD.device IN {HELD_KEYS}'),
 ('agent_save_problems','OLD.project',_key_user('OLD.device'),f'OLD.project IN {HELD_PROJECTS} OR OLD.device IN {HELD_KEYS}'),   # 1.230.0
 ('agent_asks','OLD.project',_key_user('OLD.device'),f'OLD.project IN {HELD_PROJECTS} OR OLD.device IN {HELD_KEYS}'),   # 1.251.0
 ('review_notes','OLD.project',f"CASE WHEN OLD.account IN {HELD_USERS} THEN OLD.account ELSE '' END",f'OLD.project IN {HELD_PROJECTS} OR OLD.account IN {HELD_USERS}'),   # 1.243.0: notes on lines of a change
 ('hub_answers','OLD.project',f"CASE WHEN OLD.owner IN {HELD_USERS} THEN OLD.owner ELSE '' END",f'OLD.project IN {HELD_PROJECTS} OR OLD.owner IN {HELD_USERS}'),   # 1.252.0: questions, their sources and answers
 ('people_tasks','OLD.project',f"CASE WHEN OLD.who IN {HELD_USERS} THEN OLD.who WHEN OLD.by_user IN {HELD_USERS} THEN OLD.by_user ELSE '' END",f'OLD.project IN {HELD_PROJECTS} OR OLD.who IN {HELD_USERS} OR OLD.by_user IN {HELD_USERS}'),   # 1.259.0: tasks for people (hubstore/people_store.py)
 *((t,'OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}') for t in ('progress_pages','progress_steps','progress_notes')))   # 1.260.0: pages for people outside (hubstore/progress_store.py); never with what opens one
_KEEP+=(('quick_notes',"''",'OLD.owner',f'OLD.owner IN {HELD_USERS}'),)   # 1.292.0: a person's own notes: with a hold on the person, not on a project (hubstore/quick_notes.py)
_KEEP+=(('online_pages','OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}'),)   # 1.333.0: which files of which revision were online, where and how long (hubstore/online_store.py); the files are the project's own
_KEEP+=(('outside_calls','OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}'),)   # 1.261.0: what came from outside (hubstore/outside_store.py)
_KEEP+=(('write_ups','OLD.project',f"CASE WHEN OLD.owner IN {HELD_USERS} THEN OLD.owner ELSE '' END",f'OLD.project IN {HELD_PROJECTS} OR OLD.owner IN {HELD_USERS}'),)   # 1.297.0: drafts of Write it up (hubstore/write_ups_store.py)
_KEEP+=(('first_plans','OLD.project',f"CASE WHEN OLD.owner IN {HELD_USERS} THEN OLD.owner ELSE '' END",f'OLD.project IN {HELD_PROJECTS} OR OLD.owner IN {HELD_USERS}'),)   # 1.331.0: what somebody wanted to make (hubstore/first_plans_store.py)
_KEEP+=(('my_words',"''",'OLD.owner',f'OLD.owner IN {HELD_USERS}'),)   # 1.305.0: the texts a person keeps for themselves (hubstore/my_words.py)
_KEEP+=(('plugin_items','OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}'),)   # 1.310.0: what plugins keep in a project (hubstore/plugin_store.py)
_KEEP+=tuple((t,'OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}') for t in ('pl_notes','pl_asks','pl_work','pl_leads'))+(('pl_says','OLD.project',f"CASE WHEN OLD.by_user IN {HELD_USERS} THEN OLD.by_user ELSE '' END",f'OLD.project IN {HELD_PROJECTS} OR OLD.by_user IN {HELD_USERS}'),)   # 1.320.0: a project lead's conversation, decisions and work (hubstore/lead_store.py)
_KEEP+=tuple((t,'OLD.project',"''",f'OLD.project IN {HELD_PROJECTS}') for t in ('experiments','exp_trials'))   # 1.324.0: an experiment and its runs are the project's (hubstore/experiments_store.py)
def _json(c,table,ref):
 return 'json_object('+','.join(f"'{n}',{ref}.\"{n}\"" for n in (r[1] for r in c.execute(f'PRAGMA table_info({table})')))+')'
def _copy(c,table,project_expr,user_expr,ref='OLD'):
 return f"INSERT INTO hold_copies(at,tbl,project,user,row) VALUES({_NOW},'{table}',{project_expr},{user_expr},{_json(c,table,ref)});"
def _triggers(c):
 """Made again at every start, so the copies always carry every column a newer hub added."""
 sql=[]
 for table,pexpr,uexpr,when in _KEEP:
  sql.append(f'CREATE TRIGGER hold_keep_{table} BEFORE DELETE ON {table} WHEN {when} BEGIN {_copy(c,table,pexpr,uexpr)} END')
 # A memory saved over (INSERT OR REPLACE does not fire delete triggers) or changed, and a quick task's text replaced.
 old=_json(c,'memories','m')
 sql.append(f"CREATE TRIGGER hold_keep_memories_replace BEFORE INSERT ON memories WHEN NEW.project IN {HELD_PROJECTS} BEGIN INSERT INTO hold_copies(at,tbl,project,user,row) "
  f"SELECT {_NOW},'memories',m.project,'',{old} FROM memories m WHERE m.project=NEW.project AND m.name=NEW.name AND m.body IS NOT NEW.body; END")
 sql.append(f'CREATE TRIGGER hold_keep_memories_update BEFORE UPDATE ON memories WHEN OLD.project IN {HELD_PROJECTS} AND (OLD.body IS NOT NEW.body OR OLD.name IS NOT NEW.name OR OLD.project IS NOT NEW.project) '
  f"BEGIN {_copy(c,'memories','OLD.project',chr(39)*2)} END")
 when=f'(OLD.from_device IN {HELD_KEYS} OR OLD.to_device IN {HELD_KEYS} OR OLD.claimed_by IN {HELD_KEYS})'
 sql.append(f'CREATE TRIGGER hold_keep_prompt_handoffs_text BEFORE UPDATE OF prompt,reply ON prompt_handoffs WHEN {when} AND (OLD.prompt IS NOT NEW.prompt OR (OLD.reply IS NOT NULL AND OLD.reply IS NOT NEW.reply)) '
  f"BEGIN {_copy(c,'prompt_handoffs',chr(39)*2,_key_user('OLD.from_device','OLD.to_device','OLD.claimed_by'))} END")
 # Never at all while held: a held project's history and the project itself, and a held person.
 sql.append(f"CREATE TRIGGER hold_stop_checkpoints BEFORE DELETE ON checkpoints WHEN OLD.project IN {HELD_PROJECTS} BEGIN SELECT RAISE(ABORT,'A legal hold covers this project: its history cannot be pruned or deleted'); END")
 sql.append(f"CREATE TRIGGER hold_stop_projects BEFORE DELETE ON projects WHEN OLD.id IN {HELD_PROJECTS} BEGIN SELECT RAISE(ABORT,'A legal hold covers this project: it cannot be deleted'); END")
 sql.append(f"CREATE TRIGGER hold_stop_users BEFORE DELETE ON users WHEN OLD.id IN {HELD_USERS} BEGIN SELECT RAISE(ABORT,'A legal hold covers this person: they cannot be deleted'); END")
 # A key made for a held person while the hold is open stays covered after it is revoked.
 sql.append(f'CREATE TRIGGER hold_keys_new AFTER INSERT ON token_users WHEN NEW.user IN {HELD_USERS} BEGIN INSERT OR IGNORE INTO hold_keys(user,key) VALUES(NEW.user,NEW.token); END')
 c.execute('BEGIN IMMEDIATE')
 for (name,) in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND (name LIKE 'hold\\_keep\\_%' ESCAPE '\\' OR name LIKE 'hold\\_stop\\_%' ESCAPE '\\' OR name='hold_keys_new')").fetchall():
  c.execute(f'DROP TRIGGER IF EXISTS "{name}"')
 for s in sql: c.execute(s)
 c.execute('COMMIT')
with connect() as c:
 _triggers(c)
 # Once: the 'data' alert reaches every alert destination made before it (as usage_cost.py did for budgets and storage).
 if not c.execute("SELECT 1 FROM meta WHERE key='notify_data'").fetchone():
  for r in c.execute('SELECT id,events FROM notify_targets').fetchall():
   try: had=json.loads(r['events'])
   except ValueError: continue
   if isinstance(had,list) and 'data' not in had: c.execute('UPDATE notify_targets SET events=? WHERE id=?',(json.dumps(had+['data']),r['id']))
  c.execute("INSERT INTO meta(key,value) VALUES('notify_data','[\"data\"]')")

def _alert(title,body):
 try:
  if notify_wanted('data'): notify_event('data',title,body,open='#settings/data')
 except Exception: pass   # an alert never stops what it reports
def _multi(c): return hub_mode(c)=='multi'
def _binned(c,pid):
 """A deleted project that is still in the bin (hubstore/project_bin.py, which comes later), or None."""
 return c.execute('SELECT * FROM project_bin WHERE project=?',(pid,)).fetchone()
def _text(name,value,required=False):
 if value is None: value=''
 if not isinstance(value,str): raise ValueError(f'{name} must be text')
 value=' '.join(value.split())
 if required and not value: raise ValueError(f'Say why in the {name} (a matter, a request or a ticket), up to {HOLD_REASON_MAX} characters')
 if len(value)>HOLD_REASON_MAX: raise ValueError(f'The {name} may have at most {HOLD_REASON_MAX} characters')
 return value

# ---- the Data tab -------------------------------------------------------------------------------------------------------------------------
def _kinds(c):
 conf=_rt_conf(c); at=_at_settings(c)
 out=[dict(kind=k,label=DR_KINDS[k],days=conf.get(k),builtin=RT_BUILTIN[k],keeps=rt_days(c,k)) for k in RT_KINDS]
 out[1]['tasks']=rt_task_days(c)   # deploy tasks: the replies time when set, else their own 14 days
 out[1]['tasks_builtin']=RT_TASKS_BUILTIN
 out.append(dict(kind='audit',label=DR_KINDS['audit'],days=at['keep_days'],builtin=AT_DEFAULTS['keep_days'],keeps=at['keep_days'],max_rows=at['max_rows']))
 return out
def _hold_view(c,r):
 live=c.execute('SELECT name FROM projects WHERE id=?' if r['scope']=='project' else 'SELECT name FROM users WHERE id=?',(r['target'],)).fetchone() or r['scope']=='project' and _binned(c,r['target'])
 kept=c.execute('SELECT COUNT(*) FROM hold_copies WHERE '+('project=?' if r['scope']=='project' else 'user=?'),(r['target'],)).fetchone()[0]
 return dict(id=r['id'],scope=r['scope'],target=r['target'],name=live['name'] if live else r['name'],gone=not live,reason=r['reason'],placed=r['placed'],
  placed_by=r['placed_by'],ended=r['ended'],ended_by=r['ended_by'],end_reason=r['end_reason'],open=r['ended'] is None,kept=kept)
def _view(c):
 multi=_multi(c)
 holds=[_hold_view(c,r) for r in c.execute('SELECT * FROM legal_holds WHERE ended IS NULL ORDER BY placed DESC')]
 ended=[_hold_view(c,r) for r in c.execute('SELECT * FROM legal_holds WHERE ended IS NOT NULL ORDER BY ended DESC LIMIT ?',(DR_ENDED_SHOWN,))]
 total=c.execute('SELECT COUNT(*) FROM hold_copies').fetchone()[0]
 free=c.execute(f'SELECT COUNT(*) FROM hold_copies WHERE project NOT IN {HELD_PROJECTS} AND user NOT IN {HELD_USERS}').fetchone()[0]
 weekly=c.execute('SELECT COUNT(*) FROM retention r JOIN projects p ON p.id=r.project').fetchone()[0]
 also=[dict(what='Token reports',keeps=_uc_conf(c)['keep_days'],where='Status, Usage and cost (Settings there)'),
  dict(what='Scratchpad entries',keeps=_teamwork_values(c)['scratch_days'],where='Settings, Teamwork'),
  dict(what='Project history',keeps=None,where="each project's Settings tab",
   text='Kept in full'+(f'; {weekly} project{"s" if weekly!=1 else ""} thin{"" if weekly!=1 else "s"} out old revisions weekly' if weekly else ''))]
 also.append(dict(what='Earlier versions of memories',keeps=None,where='',
  text=f"The newest {MV_KEEP} of each memory; those of a deleted memory for {MV_DAYS} days"))   # 1.229.0 (hubstore/memory_versions.py)
 also.append(dict(what='Deleted projects, in the bin (Projects, More, Bin)',keeps=30,where=''))   # 1.328.0 (hubstore/project_bin.py PB_DAYS)
 also.append(dict(what='Requests to bring files back on a computer',keeps=30,where=''))   # 1.266.0 (hubstore/local_undo.py LU_KEEP); the files stay on the computer
 also.append(dict(what='Requests to save a project folder on a computer',keeps=30,where=''))   # 1.277.0 (hubstore/unsaved.py UNS_KEEP)
 also.append(dict(what="Errors in the log of an app deployed by a computer, after they were last seen",keeps=90,where=''))   # 1.278.0 (hubstore/app_errors.py AE_KEEP)
 also.append(dict(what='Runs of the break-in test, and holes that are closed or ignored',keeps=180,where=''))   # 1.325.0 (hubstore/break_in.py BI_KEEP)
 also.append(dict(what='Runs of the app tester, and the faults it found after they were last seen',keeps=180,where=''))   # 1.322.0 (hubstore/app_tester.py AT_KEEP)
 also.append(dict(what='How the list of tools stands on each computer',keeps=90,where=''))   # 1.279.0 (hubstore/tool_list.py tl_tidy): since it last said so
 projects=[dict(id=r['id'],name=r['name'],archived=bool(r['archived']),held=bool(r['held'])) for r in
  c.execute(f'SELECT p.id,p.name,f.archived,p.id IN {HELD_PROJECTS} AS held FROM projects p LEFT JOIN project_flags f ON f.project=p.id ORDER BY p.name COLLATE NOCASE')]
 projects+=[dict(id=r['project'],name=r['name'],archived=False,held=bool(project_held(c,r['project'])),bin=True) for r in c.execute('SELECT project,name FROM project_bin ORDER BY name COLLATE NOCASE').fetchall()]   # 1.328.0
 people=[dict(id=r['id'],name=r['name'],disabled=bool(r['disabled']),keys=r['keys'],held=bool(r['held'])) for r in
  c.execute(f"SELECT u.id,u.name,u.disabled,(SELECT COUNT(*) FROM token_users k JOIN tokens t ON t.id=k.token WHERE k.user=u.id) AS keys,u.id IN {HELD_USERS} AS held FROM users u ORDER BY u.name COLLATE NOCASE")] if multi else []
 return dict(mode='multi' if multi else 'single',retention=_kinds(c),limits=list(RT_LIMITS),also=also,holds=holds,ended=ended,
  copies=dict(total=total,clearable=free),projects=projects,people=people,scopes=[s for s in HOLD_SCOPES if multi or s!='person'])
def data_settings():
 """Admin (portal): Settings, Data. The retention times (days: the owner's setting or null; builtin; keeps: what applies now), the other
 things the hub keeps for a while and where to change them, the open legal holds and the last ended ones, the kept copies (clearable: those no
 open hold covers any more), and the projects and (multi-user) people to choose from."""
 with connect() as c: return _view(c)
def _days(name,v,builtin):
 if not isinstance(v,int) or isinstance(v,bool) or not (v==0 or RT_LIMITS[0]<=v<=RT_LIMITS[1]):
  raise ValueError(f'{name} must be a whole number of days from {RT_LIMITS[0]} to {RT_LIMITS[1]}, or 0 for the built-in {builtin}')
 return v
def data_retention_set(prompts: int | None=None,replies: int | None=None,activity: int | None=None,audit: int | None=None,_actor=None):
 """Admin (portal), owners: how many days the hub keeps quick-task and handoff prompts, replies (and deploy task output), agent activity
 (Agents now, ended locks) and audit trail entries. 0 puts a kind back to its built-in time (30, 30, 7 and 365 days). A shorter time takes
 effect within the hour (data_rules_tick); a legal hold still keeps what it covers. Returns the Data tab's settings."""
 given={k:v for k,v in dict(prompts=prompts,replies=replies,activity=activity).items() if v is not None}
 for k,v in given.items(): _days(k,v,RT_BUILTIN[k])
 if audit is not None: _days('audit',audit,AT_DEFAULTS['keep_days'])
 if not given and audit is None: raise ValueError('Nothing to change: give prompts, replies, activity or audit')
 if audit is not None: audit_trail_settings_set(keep_days=audit or AT_DEFAULTS['keep_days'])
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  conf=_rt_conf(c)
  for k,v in given.items():
   if v: conf[k]=v
   else: conf.pop(k,None)
  c.execute("INSERT INTO meta VALUES('retention',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(conf,sort_keys=True),))
  kinds=_kinds(c)
 _DR_LAST[0]=0.0   # the next maintenance pass tidies with the new times
 words=', '.join(f"{k['label'].split(',')[0].lower()} {k['keeps']} days" for k in kinds if k['kind'] in given or (k['kind']=='audit' and audit is not None))
 _alert('Retention times changed',f'{admin_name(_actor)} changed how long the hub keeps records: {words}.')
 with connect() as c: return _view(c)

# ---- legal holds --------------------------------------------------------------------------------------------------------------------------
def legal_hold_place(scope: str,target: str,reason: str='',_actor=None):
 """Admin (portal), owners and security admins: place a legal hold on a project (target: its id) or, on a multi-user hub, a person (target:
 their id). reason (1 to 300 characters) says why: a matter, a request or a ticket. Until the hold ends nothing it covers is pruned or
 deleted: the tidies skip it, history pruning and deleting the project or person are refused, and anything still removed is copied first.
 A second hold on the same project or person returns the open one (already: true)."""
 if scope not in HOLD_SCOPES: raise ValueError("scope must be 'project' or 'person'")
 if not isinstance(target,str) or not target: raise ValueError('Choose the project or person the hold covers')
 reason=_text('reason',reason,True); by=admin_name(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if scope=='project': name=(_binned(c,target) or project(c,target))['name']   # 1.328.0: also one in the bin, which then stays there
  else:
   if not _multi(c): raise ValueError('A hold on a person is for a hub for more than one person (Settings, Teamwork, Hub mode): on this hub, hold the project')
   name=_row(c,target)['name']
  r=c.execute('SELECT * FROM legal_holds WHERE scope=? AND target=? AND ended IS NULL',(scope,target)).fetchone()
  if r: return dict(_hold_view(c,r),already=True)
  hold=secrets.token_hex(8)
  c.execute('INSERT INTO legal_holds(id,scope,target,name,reason,placed,placed_by) VALUES(?,?,?,?,?,?,?)',(hold,scope,target,name,reason,time.time(),by))
  if scope=='person': c.execute('INSERT OR IGNORE INTO hold_keys(user,key) SELECT user,token FROM token_users WHERE user=?',(target,))
  view=_hold_view(c,c.execute('SELECT * FROM legal_holds WHERE id=?',(hold,)).fetchone())
 _alert('Legal hold placed',f"{by} placed a legal hold on {'the project' if scope=='project' else 'the person'} {name}. Nothing it covers is pruned or deleted until it ends (Settings, Data).")
 return view
def legal_hold_end(id: str,reason: str='',_actor=None):
 """Admin (portal), owners: end a legal hold. reason (1 to 300 characters) says why. What it covered goes back to the retention times; the
 copies it kept stay until an owner clears them (legal_hold_copies_clear)."""
 reason=_text('reason',reason,True); by=admin_name(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM legal_holds WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
  if not r: raise ValueError('No such legal hold')
  if r['ended'] is not None: raise ValueError('That legal hold has already ended')
  c.execute('UPDATE legal_holds SET ended=?,ended_by=?,end_reason=? WHERE id=?',(time.time(),by,reason,id))
  if r['scope']=='person' and not person_held(c,r['target']): c.execute('DELETE FROM hold_keys WHERE user=?',(r['target'],))
  view=_hold_view(c,c.execute('SELECT * FROM legal_holds WHERE id=?',(id,)).fetchone())
 _alert('Legal hold ended',f"{by} ended the legal hold on {'the project' if r['scope']=='project' else 'the person'} {view['name']}. What it covered follows the retention times again.")
 return view
def legal_hold_copies_clear(_actor=None):
 """Admin (portal), owners: delete the copies kept for holds that have ended. Copies an open hold still covers stay."""
 with connect() as c:
  n=c.execute(f'DELETE FROM hold_copies WHERE project NOT IN {HELD_PROJECTS} AND user NOT IN {HELD_USERS}').rowcount
  left=c.execute('SELECT COUNT(*) FROM hold_copies').fetchone()[0]
 if n: _alert('Kept copies cleared',f'{admin_name(_actor)} deleted {n} cop{"ies" if n!=1 else "y"} kept for ended legal holds.')
 return dict(id='hold_copies',cleared=n,left=left)

# ---- exports ------------------------------------------------------------------------------------------------------------------------------
DR_OWNERS_ROWS={'people_tasks':'tasks_for_people','progress_pages':'progress_pages','progress_steps':'progress_steps','progress_notes':'progress_notes','outside_calls':'outside_calls','quick_notes':'quick_notes','my_words':'my_words','bi_projects':'break_in_projects','bi_runs':'break_in_runs','bi_holes':'break_in_holes','pl_leads':'project_lead','pl_says':'project_lead_chat','pl_notes':'project_lead_decisions','pl_asks':'project_lead_questions','pl_work':'project_lead_work','experiments':'experiments','exp_trials':'experiment_runs'}   # 1.259.0 to 1.261.0: tables whose words are for owners alone: their kinds in an export
class _Export:
 """What an export holds. An owner's is whole; anybody else's (a security admin's) leaves out the rows only owners may read, kept copies of them too, and says how many."""
 def __init__(self,actor=None): self.data={}; self.cut=[]; self.count=0; self.whole=((actor or {}).get('role') or 'owner')=='owner'; self.left={}
 def rows(self,c,name,sql,args=(),fix=None):
  if not self.whole and name in DR_OWNERS_ROWS.values():
   self.data[name]=[]; n=c.execute(f'SELECT count(*) FROM ({sql}) x',args).fetchone()[0]
   if n: self.left[name]=n
   return []
  got=[dict(r) for r in c.execute(sql+' LIMIT ?',(*args,DR_EXPORT_ROWS+1))]
  if len(got)>DR_EXPORT_ROWS: got=got[:DR_EXPORT_ROWS]; self.cut.append(name)
  if name=='kept_copies' and not self.whole:
   keep=[r for r in got if not _owners_copy(r)]
   if len(keep)<len(got): self.left[name]=len(got)-len(keep); got=keep
  if fix: got=[fix(r) for r in got]
  self.data[name]=got; self.count+=len(got)
  return got
def _owners_copy(r):
 """Whether a copy kept for a legal hold is of a row only owners may read, or of one that waited in the bin of Undo (hubstore/undo.py)."""
 if r['tbl']!='undo_bin': return r['tbl'] in DR_OWNERS_ROWS
 try: return json.loads(r['row']).get('kind') in ('person_task','quick_note','my_words')
 except (TypeError,ValueError,AttributeError): return True
def _in(values): return ','.join('?'*len(values)) or "''"
def _dump(head,ex,filename,what):
 left={} if ex.whole else dict(left_out=ex.left,left_out_note='Only owners may read '+', '.join(DR_OWNERS_ROWS.values()).replace('_',' ')+'. This file was made by somebody who is not an owner, so it holds none of them; left_out says how many there are. An export that an owner makes is whole.')
 head.update(ex.data,cut=ex.cut,**left,note=f'Each kind of record holds at most {DR_EXPORT_ROWS:,} rows, newest first; cut names those that had more. {what}')
 return dict(filename=filename,mime='application/json',content=json.dumps(head,ensure_ascii=False,indent=1,default=str),count=ex.count,truncated=ex.cut)
def _stamp(): return time.strftime('%Y%m%d-%H%M%S',time.gmtime())
def _log(r):
 if isinstance(r.get('log'),str) and len(r['log'])>DR_LOG_CHARS: r['log']='…'+r['log'][-DR_LOG_CHARS:]
 return r
def _meta(r):
 for k in ('metadata','manifest'):
  if k in r:
   try: r[k]=json.loads(r[k])
   except (TypeError,ValueError): pass
 if 'manifest' in r and isinstance(r['manifest'],dict): r['files']=len(r.pop('manifest'))
 return r
def _row_json(r):
 try: r['row']=json.loads(r['row'])
 except (TypeError,ValueError): pass
 return r
def project_export(project_id: str,_actor=None):
 """Admin (portal), owners and security admins: everything the hub keeps about one project as one JSON file (filename, mime, content,
 count, truncated): its history (each revision's details and file count), the files of its newest revision (path and hash; the files
 themselves are its ZIP download), memories and their kept earlier versions, handoffs with their reports, deploy tasks and logs, scratchpad, locks, members and groups,
 token reports, Agents now rows, audit trail entries, legal holds and kept copies. A legal hold does not stop an export. For a security admin
 what only owners may read is left out, and the file says so (left_out)."""
 with connect() as c:
  if _binned(c,project_id): raise ValueError('This project is in the bin. Bring it back (Projects, More, Bin), then export it')   # 1.328.0
  p=project(c,project_id); ex=_Export(_actor)
  flags=c.execute('SELECT archived FROM project_flags WHERE project=?',(project_id,)).fetchone()
  latest=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,p['revision'])).fetchone()
  head=dict(export='AI Hub project data',made=time.time(),made_by=admin_name(_actor),
   project=dict(id=p['id'],name=p['name'],description=p['description'],revision=p['revision'],updated=p['updated'],archived=flags['archived'] if flags else None,
    held=project_held(c,project_id),weekly_pruning=bool(c.execute('SELECT 1 FROM retention WHERE project=?',(project_id,)).fetchone())),
   files=dict(revision=p['revision'],manifest=json.loads(latest['manifest']) if latest else {}))
  ex.rows(c,'history','SELECT revision,created,metadata,manifest FROM checkpoints WHERE project=? ORDER BY revision DESC',(project_id,),_meta)
  ex.rows(c,'pruned_history','SELECT revision,created,summary,model,device FROM pruned WHERE project=? ORDER BY revision DESC',(project_id,))
  ex.rows(c,'memories','SELECT name,body,updated FROM memories WHERE project=? ORDER BY updated DESC',(project_id,))
  ex.rows(c,'memory_versions','SELECT id,name,body,saved,author,at,who,how FROM memory_versions WHERE scope=? ORDER BY n DESC',(project_id,))   # 1.229.0: earlier and deleted ones
  handoffs=ex.rows(c,'handoffs','SELECT * FROM handoffs WHERE project=? ORDER BY created DESC',(project_id,))
  ids=[h['id'] for h in handoffs]
  ex.rows(c,'handoff_reports',f'SELECT * FROM handoff_reports WHERE handoff IN ({_in(ids)}) ORDER BY at DESC',tuple(ids))
  ex.rows(c,'tasks','SELECT * FROM tasks WHERE project=? ORDER BY created DESC',(project_id,))
  ex.rows(c,'task_logs','SELECT * FROM task_logs WHERE project=? ORDER BY finished DESC',(project_id,),_log)
  ex.rows(c,'scratchpad','SELECT * FROM scratch WHERE project=? ORDER BY created DESC',(project_id,))
  ex.rows(c,'locks','SELECT * FROM locks WHERE project=? ORDER BY acquired DESC',(project_id,))
  ex.rows(c,'members','SELECT m.user,u.name,m.role,m.added FROM project_members m LEFT JOIN users u ON u.id=m.user WHERE m.project=? ORDER BY m.added DESC',(project_id,))
  ex.rows(c,'groups','SELECT g.grp,h.name,g.role,g.added FROM group_projects g LEFT JOIN hub_groups h ON h.id=g.grp WHERE g.project=? ORDER BY g.added DESC',(project_id,))
  ex.rows(c,'token_reports','SELECT * FROM usage_tokens WHERE project=? ORDER BY at DESC',(project_id,))
  ex.rows(c,'agents_now','SELECT agent,session,folder,state,task,updated FROM agent_status WHERE project=? ORDER BY updated DESC',(project_id,))
  ex.rows(c,'failed_saves','SELECT agent,session,text,at FROM agent_save_problems WHERE project=? ORDER BY at DESC',(project_id,))   # 1.230.0
  _maybe(ex,c,'event_rules','SELECT * FROM event_rules WHERE project=? ORDER BY created DESC',(project_id,))   # 1.233.0 (hubstore/event_rules.py)
  _maybe(ex,c,'event_rule_runs','SELECT * FROM event_rule_runs WHERE project=? ORDER BY id DESC',(project_id,))
  from hubstore.again import again_exported
  _maybe(ex,c,'failures_again','SELECT * FROM again WHERE project=? ORDER BY last DESC',(project_id,),again_exported(_actor))   # 1.249.0 (hubstore/again.py)
  _maybe(ex,c,'alert_faults','SELECT * FROM alert_faults WHERE project=? ORDER BY last DESC',(project_id,))   # 1.262.0: what fails now, without a word of it (hubstore/alert_faults.py)
  _maybe(ex,c,'failures_again_runs','SELECT * FROM again_runs WHERE problem IN (SELECT id FROM again WHERE project=?) ORDER BY at DESC',(project_id,))
  _maybe(ex,c,'event_rule_misses','SELECT * FROM rule_misses WHERE project=? ORDER BY id DESC',(project_id,))   # 1.242.0 (hubstore/rule_tries.py)
  _maybe(ex,c,'flow_starts','SELECT s.* FROM flow_starts s JOIN recipes x ON x.routine=s.routine WHERE x.project=?',(project_id,))   # 1.242.0 (hubstore/flow_starts.py)
  _maybe(ex,c,'flow_start_log','SELECT * FROM flow_start_log WHERE project=? ORDER BY id DESC',(project_id,))
  _maybe(ex,c,'revision_names','SELECT revision,name,by_whom,at FROM revision_names WHERE project=? ORDER BY revision DESC',(project_id,))   # 1.243.0 (hubstore/revision_names.py)
  _maybe(ex,c,'plugin_items','SELECT * FROM plugin_items WHERE project=? ORDER BY plugin,coll,id',(project_id,))   # 1.310.0: what plugins keep in it (hubstore/plugin_store.py), and what they asked the board for
  _maybe(ex,c,'plugin_asks','SELECT * FROM plugin_asks WHERE project=? ORDER BY at DESC',(project_id,))
  _maybe(ex,c,'review_notes','SELECT * FROM review_notes WHERE project=? ORDER BY created DESC',(project_id,))   # 1.243.0 (hubstore/review_notes.py)
  _maybe(ex,c,'suggestions',"SELECT * FROM lesson_more WHERE project=? AND person='' ORDER BY at DESC",(project_id,))   # 1.253.0: the hub account's own (hubstore/session_lessons.py); another person's are in their own export
  _maybe(ex,c,'previews_opened','SELECT * FROM preview_openings WHERE project=? ORDER BY created DESC',(project_id,))   # 1.246.0 (hubstore/preview_open.py)
  _maybe(ex,c,'task_templates','SELECT * FROM task_templates WHERE project=? ORDER BY created DESC',(project_id,))   # 1.244.0 (hubstore/task_templates.py)
  _maybe(ex,c,'git_work','SELECT * FROM git_work WHERE project=?',(project_id,))   # 1.245.0 (hubstore/git_work.py)
  _maybe(ex,c,'git_work_items','SELECT * FROM git_work_items WHERE project=? ORDER BY created DESC',(project_id,))
  _maybe(ex,c,'cloud_agents','SELECT * FROM cloud_projects WHERE project=?',(project_id,))   # 1.247.0 (hubstore/cloud_agents.py)
  _maybe(ex,c,'cloud_runs','SELECT * FROM cloud_runs WHERE project=? ORDER BY created DESC',(project_id,))
  _maybe(ex,c,'agent_questions','SELECT id,agent,session,kind,title,body,state,how,answer,by_who,created,decided,why FROM agent_asks WHERE project=? ORDER BY created DESC',(project_id,))   # 1.251.0 (hubstore/agent_asks.py)
  _maybe(ex,c,'ready_marks','SELECT * FROM ready_marks WHERE project=? ORDER BY item',(project_id,))   # 1.254.0 (hubstore/project_ready.py)
  _maybe(ex,c,'copied_from','SELECT * FROM project_copies WHERE project=?',(project_id,))   # 1.255.0 (hubstore/project_copy.py)
  _maybe(ex,c,'undo_on_computers','SELECT device,folder,moments FROM local_undo_folders WHERE project=?',(project_id,))   # 1.266.0 (hubstore/local_undo.py): times and counts, never a file
  _maybe(ex,c,'undo_requests','SELECT * FROM local_undo_asks WHERE project=? ORDER BY made DESC',(project_id,))
  _maybe(ex,c,'tasks_for_people_from','SELECT * FROM people_from WHERE project=? ORDER BY at DESC',(project_id,))   # 1.276.0: which flow or rule gave one (hubstore/person_steps.py)
  _maybe(ex,c,'not_saved_yet','SELECT * FROM unsaved_folders WHERE project=?',(project_id,))   # 1.277.0 (hubstore/unsaved.py): counts and times, never a file
  _maybe(ex,c,'save_requests','SELECT * FROM unsaved_asks WHERE project=? ORDER BY made DESC',(project_id,))
  _maybe(ex,c,'new_errors','SELECT * FROM app_errors WHERE project=? ORDER BY last DESC',(project_id,))   # 1.278.0 (hubstore/app_errors.py)
  _maybe(ex,c,'new_errors_watch','SELECT * FROM app_error_watch WHERE project=?',(project_id,))
  for name in ('bi_projects','bi_runs','bi_holes'): _maybe(ex,c,'break_in_'+name[3:],f'SELECT * FROM {name} WHERE project=?',(project_id,))   # 1.325.0 (hubstore/break_in.py)
  _maybe(ex,c,'app_tester','SELECT * FROM at_settings WHERE project=?',(project_id,))   # 1.322.0 (hubstore/app_tester.py)
  _maybe(ex,c,'app_tester_runs','SELECT * FROM at_runs WHERE project=? ORDER BY created DESC',(project_id,))
  _maybe(ex,c,'app_tester_faults','SELECT * FROM at_finds WHERE project=? ORDER BY last DESC',(project_id,))
  _maybe(ex,c,'tasks_for_people','SELECT * FROM people_tasks WHERE project=? ORDER BY made DESC',(project_id,))   # 1.259.0 (hubstore/people_tasks.py)
  _maybe(ex,c,'progress_pages','SELECT id,title,about,label,made,by,expires,off,off_by,views,last_view,updated FROM progress_pages WHERE project=? ORDER BY made DESC',(project_id,))   # 1.260.0: never what opens one (hubstore/progress_store.py)
  _maybe(ex,c,'progress_steps','SELECT * FROM progress_steps WHERE project=? ORDER BY page,n',(project_id,))
  _maybe(ex,c,'progress_notes','SELECT * FROM progress_notes WHERE project=? ORDER BY at DESC',(project_id,))
  _maybe(ex,c,'pages_online','SELECT id,name,start,revision,files,hosts,size,first,put,by,expires,off,off_by,views,last_view FROM online_pages WHERE project=? ORDER BY first DESC',(project_id,))   # 1.333.0 (hubstore/online_store.py)
  _maybe(ex,c,'outside_addresses','SELECT id,name,by_name,proof,then_,work,fields,only_,ask,tools,max_day,state,off_why,last_at,made,updated FROM outside_doors WHERE project=? ORDER BY made DESC',(project_id,))   # 1.261.0: never what opens one (hubstore/outside.py)
  _maybe(ex,c,'outside_calls','SELECT * FROM outside_calls WHERE project=? ORDER BY at DESC',(project_id,))
  _maybe(ex,c,'rules_for_agents','SELECT * FROM dm_decisions WHERE project=? ORDER BY created DESC',(project_id,))   # 1.263.0 (hubstore/decision_memory.py)
  _maybe(ex,c,'lessons','SELECT * FROM board_lessons WHERE project=? ORDER BY last DESC',(project_id,))   # 1.263.0 (hubstore/lessons.py)
  _maybe(ex,c,'board_plans','SELECT * FROM board_plans WHERE project=? ORDER BY since DESC',(project_id,))   # 1.264.0 (hubstore/board_plans.py)
  _maybe(ex,c,'agents_assumed','SELECT * FROM board_assumed WHERE project=? ORDER BY at DESC',(project_id,))   # 1.264.0 (hubstore/board_assumed.py)
  _maybe(ex,c,'work_taken_back_out','SELECT * FROM take_outs WHERE project=? ORDER BY made DESC',(project_id,))   # 1.271.0 (hubstore/take_out.py)
  _maybe(ex,c,'new_packages_said_yes_to','SELECT ecosystem,name,what,said_by,at FROM np_fine WHERE project=? ORDER BY at DESC',(project_id,))   # 1.272.0 (hubstore/new_packages.py)
  _maybe(ex,c,'new_packages_looked_at','SELECT ref,rev,state,found,made,looked,said_by FROM np_looks WHERE project=? ORDER BY made DESC',(project_id,))   # 1.272.0
  _maybe(ex,c,'group_colour_mark','SELECT grp,colour,mark,updated,by_whom FROM project_looks WHERE project=?',(project_id,))   # 1.295.0 (hubstore/project_groups.py)
  _maybe(ex,c,'waiting_for_you_at_most','SELECT * FROM look_limits WHERE project=?',(project_id,))   # 1.273.0 (hubstore/look_limit.py)
  _maybe(ex,c,'first_plans',"SELECT id,answers,plan,created,updated FROM first_plans WHERE project=? AND owner='' ORDER BY created DESC",(project_id,))   # 1.331.0: what the hub account asked for when it was made
  _maybe(ex,c,'write_ups',"SELECT id,kind,ask,facts,text,created,updated FROM write_ups WHERE project=? AND owner='' ORDER BY created DESC",(project_id,))   # 1.297.0: the hub account's own drafts; another person's are in their own export
  for t in ('pl_leads','pl_says','pl_notes','pl_asks','pl_work'): _maybe(ex,c,DR_OWNERS_ROWS[t],f'SELECT * FROM {t} WHERE project=?',(project_id,))   # 1.320.0 (hubstore/lead_store.py)
  _maybe(ex,c,'experiments','SELECT * FROM experiments WHERE project=? ORDER BY created DESC',(project_id,))   # 1.324.0 (hubstore/experiments_store.py)
  _maybe(ex,c,'experiment_runs','SELECT * FROM exp_trials WHERE project=? ORDER BY finished DESC',(project_id,))
  ex.rows(c,'audit_trail','SELECT * FROM audit_trail WHERE project=? ORDER BY id DESC',(project_id,))
  _flight(ex,c,project=project_id)   # 1.127.0: the agent flight recorder's entries, opened (hubstore/flight_recorder.py)
  ex.rows(c,'legal_holds',"SELECT * FROM legal_holds WHERE scope='project' AND target=? ORDER BY placed DESC",(project_id,))
  ex.rows(c,'kept_copies','SELECT * FROM hold_copies WHERE project=? ORDER BY id DESC',(project_id,),_row_json)
 _alert('Project data exported',f"{admin_name(_actor)} exported the data of the project {p['name']}.")
 return dict(_dump(head,ex,f"{project_id}-data-{_stamp()}.json",'The files themselves are the project\'s ZIP download (its Files tab).'),id=project_id)
def _keys_now(c,user):
 return [dict(r) for r in c.execute('SELECT t.id,t.label,t.created FROM tokens t JOIN token_users k ON k.token=t.id WHERE k.user=? ORDER BY t.created',(user,))]
def _keys_ever(c,user):
 """Every key the hub can tie to a person: the ones they hold, and the ones their audit trail entries, token reports and holds name."""
 keys={k['id'] for k in _keys_now(c,user)}
 for sql in ("SELECT DISTINCT key FROM audit_trail WHERE user=? AND key<>''","SELECT DISTINCT key FROM usage_tokens WHERE user=? AND key<>''",'SELECT key FROM hold_keys WHERE user=?'):
  keys.update(r[0] for r in c.execute(sql,(user,)))
 keys.discard('web')
 return sorted(keys)
def _flight(ex,c,project='',user=''):
 try:
  from hubstore.flight_recorder import flight_rows_for
  ex.data['flight_recorder']=flight_rows_for(c,project=project,user=user)
 except Exception: ex.data['flight_recorder']=[]   # an older database without the recorder's table
def _maybe(ex,c,name,sql,args,*more):
 try: ex.rows(c,name,sql,args,*more)
 except sqlite3.OperationalError: ex.data[name]=[]   # a table a hubweb module makes, not there without it
def person_export(user: str,_actor=None):
 """Admin (portal), multi-user hubs, owners and security admins (never an admin's data unless you are an owner): everything the hub keeps
 about one person as one JSON file (filename, mime, content, count, truncated): their account and admin role, keys (never a secret), the keys
 the hub can tie to them, memberships and groups, sign-in links and invites, their own alert destinations (no addresses), their guardrail rule,
 budgets and quotas, token reports, quick tasks and handoffs their keys sent or got, Agents now rows, audit trail entries, offboarding records,
 legal holds and kept copies, their own widgets and page layouts, and their synced look and view choices. For a security admin the tasks for
 people are left out, and the file says so (left_out)."""
 with connect() as c:
  if not _multi(c): raise ValueError('Exporting a person is for a hub for more than one person (Settings, Teamwork, Hub mode)')
  u=_row(c,user); ex=_Export(_actor); keys=_keys_ever(c,user); marks=_in(keys)
  admin=c.execute('SELECT role,source,granted_by,since FROM hub_admins WHERE user=?',(user,)).fetchone()
  head=dict(export='AI Hub person data',made=time.time(),made_by=admin_name(_actor),
   person=dict(id=u['id'],name=u['name'],role=u['role'],disabled=u['disabled'],created=u['created'],note=u['note'],admin=dict(admin) if admin else None,held=person_held(c,user)),
   keys=_keys_now(c,user),keys_tied=keys)
  ex.rows(c,'memberships','SELECT m.project,p.name,m.role,m.added FROM project_members m LEFT JOIN projects p ON p.id=m.project WHERE m.user=? ORDER BY m.added DESC',(user,))
  ex.rows(c,'groups','SELECT g.grp,h.name,g.source,g.added FROM group_members g LEFT JOIN hub_groups h ON h.id=g.grp WHERE g.user=? ORDER BY g.added DESC',(user,))
  _maybe(ex,c,'sign_in_links','SELECT provider,email,created FROM sso_identities WHERE user=?',(user,))
  _maybe(ex,c,'passkeys','SELECT label,created,last_used FROM person_passkeys WHERE user=?',(user,)); _maybe(ex,c,'invite_links','SELECT kind,created,expires,state,opened,ended,used_from FROM invite_links WHERE user=?',(user,))   # 1.332.0: never a key or an address
  _maybe(ex,c,'sign_in_invites','SELECT provider,email,created FROM sso_invites WHERE user=?',(user,))
  _maybe(ex,c,'sign_in_projects','SELECT project,provider,since FROM sso_members WHERE user=?',(user,))
  _maybe(ex,c,'alert_destinations','SELECT kind,name,events,enabled,created FROM notify_person_targets WHERE user=?',(user,))
  ex.rows(c,'guardrail','SELECT actions,per_minute,per_hour,paused,updated FROM guardrail_rules WHERE subject=?',('person:'+user,))
  ex.rows(c,'budgets',"SELECT * FROM usage_budgets WHERE scope='person' AND target=?",(user,))
  ex.rows(c,'storage_quotas',"SELECT * FROM storage_quotas WHERE scope='person' AND target=?",(user,))
  ex.rows(c,'token_reports','SELECT * FROM usage_tokens WHERE user=? ORDER BY at DESC',(user,))
  ex.rows(c,'usage_alerts',"SELECT id,kind,scope,target,settings,enabled,created,updated,owner=? AS their_own FROM usage_alert_rules WHERE owner=? OR (scope='person' AND target=?)",(user,user,user))   # 1.71.0
  ex.rows(c,'usage_alerts_sent','SELECT rule,at,title,body FROM usage_alert_log WHERE owner=? OR person=? ORDER BY at DESC',(user,user))
  _maybe(ex,c,'event_rules','SELECT * FROM event_rules WHERE by_user=? ORDER BY created DESC',(user,))   # 1.233.0: the rules they made
  _maybe(ex,c,'git_work','SELECT project,settings,by_name,created,updated FROM git_work WHERE by_user=? ORDER BY created DESC',(user,))   # 1.245.0: where they switched on work from GitHub or GitLab
  _maybe(ex,c,'memory_checks','SELECT at,total,counts,names,title,body,sent FROM memory_check_log WHERE person=? ORDER BY at DESC',(user,))   # 1.80.0
  _maybe(ex,c,'widgets','SELECT id,spec,shared,created,updated FROM widget_defs WHERE owner=? ORDER BY created',(user,))   # 1.92.0: their own widgets and page layouts (hubstore/widgets.py)
  _maybe(ex,c,'widget_layouts','SELECT page,layout,updated FROM widget_layouts WHERE person=?',(user,))
  _maybe(ex,c,'widget_pages','SELECT id,name,icon,everyone,grps,created,updated FROM widget_pages WHERE owner=? ORDER BY created',(user,))   # 1.244.0: the pages of widgets they made, and their tabs
  _maybe(ex,c,'widget_page_tabs','SELECT data,updated FROM widget_page_tabs WHERE person=?',(user,))
  _maybe(ex,c,'blank_answers','SELECT what,answers,at FROM blank_answers WHERE person=?',(user,))   # 1.244.0: their last answers to blanks (hubstore/prompt_blanks.py)
  _maybe(ex,c,'account','SELECT data,seq,updated FROM account_profiles WHERE account=?',(user,))   # 1.107.0: their account's sync switch and synced look and view choices (hubstore/accounts.py)
  _maybe(ex,c,'review_notes','SELECT * FROM review_notes WHERE account=? ORDER BY created DESC',(user,))   # 1.243.0: their notes on changes, and the files they marked as read
  _maybe(ex,c,'files_read','SELECT project,scope,path,at FROM review_reads WHERE account=? ORDER BY at DESC',(user,))
  _maybe(ex,c,'synced_choices','SELECT name,value,updated FROM account_prefs WHERE account=? AND value IS NOT NULL ORDER BY name',(user,))
  _maybe(ex,c,'agent_conversations','SELECT id,title,target,agent,model,device,created,updated,archived FROM talks WHERE owner=? ORDER BY updated DESC',(user,))   # 1.241.0 (hubstore/talks.py); their messages are quick tasks, below
  _maybe(ex,c,'agent_conversations_closed','SELECT place,mark,at FROM talk_closed WHERE owner=? ORDER BY at DESC',(user,))   # 1.337.0 (hubstore/talk_sessions.py)
  _maybe(ex,c,'agent_conversation_messages','SELECT x.* FROM talk_turns x JOIN talks t ON t.id=x.talk WHERE t.owner=? ORDER BY x.talk,x.n DESC',(user,))
  _maybe(ex,c,'questions_asked','SELECT id,thread,question,project,sources,text,created FROM hub_answers WHERE owner=? ORDER BY created DESC',(user,))   # 1.252.0 (hubstore/hub_answers.py)
  _maybe(ex,c,'brought','SELECT id,name,source,at FROM brought WHERE owner=? ORDER BY at DESC',(user,))   # 1.331.0: what they brought in; the notes stand with their notes
  _maybe(ex,c,'first_plans','SELECT id,answers,plan,project,created,updated FROM first_plans WHERE owner=? ORDER BY created DESC',(user,))   # 1.331.0 (hubstore/first_plans_store.py)
  _maybe(ex,c,'write_ups','SELECT id,project,kind,ask,facts,text,created,updated FROM write_ups WHERE owner=? ORDER BY created DESC',(user,))   # 1.297.0 (hubstore/write_ups_store.py)
  _maybe(ex,c,DR_OWNERS_ROWS['pl_says'],'SELECT project,text,at FROM pl_says WHERE by_user=? ORDER BY id DESC',(user,))   # 1.320.0: what they wrote to project leads
  _maybe(ex,c,'experiments_started','SELECT id,project,name,state,plan,limits,log,created,started,finished FROM experiments WHERE owner=? ORDER BY created DESC',(user,))   # 1.324.0: the runs are the project's (hubstore/experiments_store.py)
  _maybe(ex,c,'previews_opened','SELECT * FROM preview_openings WHERE person=? ORDER BY created DESC',(user,))   # 1.246.0 (hubstore/preview_open.py)
  _maybe(ex,c,'suggestions','SELECT * FROM lesson_more WHERE person=? ORDER BY at DESC',(user,))   # 1.253.0: from their finished sessions, and their switch (hubstore/session_lessons.py)
  _maybe(ex,c,'session_looks','SELECT * FROM session_looks WHERE person=? ORDER BY looked DESC',(user,))
  _maybe(ex,c,'session_look_settings','SELECT settings,updated FROM session_look_people WHERE person=?',(user,))
  _maybe(ex,c,'computers_to_wake',f'SELECT device,pc,data,at FROM wake_cards WHERE device IN ({marks})',tuple(keys))   # 1.258.0: their own computers' network cards (hubstore/wake_up.py)
  _maybe(ex,c,'computers_to_wake_rules',f'SELECT * FROM wake_rules WHERE pc IN (SELECT pc FROM wake_cards WHERE device IN ({marks}))',tuple(keys))
  _maybe(ex,c,'computers_how_used',f"SELECT * FROM computer_use WHERE pc IN (SELECT 'pc-'||substr(fingerprint,1,12) FROM tokens WHERE id IN ({marks})) OR pc IN ({marks})",(*keys,*keys))   # 1.262.0 (hubstore/computer_use.py)
  _maybe(ex,c,'computers_update_by_themselves','SELECT * FROM client_follow WHERE who=?',(user,))   # 1.265.0 (hubstore/client_rounds.py)
  _maybe(ex,c,'computers_client_signatures','SELECT fingerprint,made,device,key,version,at FROM client_signatures WHERE who=? ORDER BY made DESC',(user,))   # 1.283.0 (hubstore/client_signatures.py)
  _maybe(ex,c,'computers_update_rounds','SELECT * FROM client_rounds WHERE who=? ORDER BY moved DESC',(user,))
  _maybe(ex,c,'computers_woken',f'SELECT pc,by_itself,by_name,at,sent_at,woke_at,state,note FROM wake_tries WHERE pc IN (SELECT pc FROM wake_cards WHERE device IN ({marks})) ORDER BY at DESC',tuple(keys))
  _maybe(ex,c,'undo_on_computers',f'SELECT device,folder,project,moments FROM local_undo_folders WHERE device IN ({marks})',tuple(keys))   # 1.266.0: times and counts of the moments their own computers keep (hubstore/local_undo.py)
  _maybe(ex,c,'undo_requests',f'SELECT * FROM local_undo_asks WHERE device IN ({marks}) ORDER BY made DESC',tuple(keys))
  _maybe(ex,c,'not_saved_yet',f'SELECT * FROM unsaved_folders WHERE device IN ({marks})',tuple(keys))   # 1.277.0: on their own computers (hubstore/unsaved.py)
  _maybe(ex,c,'save_requests',f'SELECT * FROM unsaved_asks WHERE device IN ({marks}) ORDER BY made DESC',tuple(keys))
  _maybe(ex,c,'outside_addresses','SELECT id,project,name,proof,state,made,updated FROM outside_doors WHERE owner=? ORDER BY made DESC',(user,))   # 1.261.0
  _maybe(ex,c,'calendar_feed','SELECT names,tz,made,read_at FROM calendar_feeds WHERE owner=?',(user,))   # 1.255.0: never what opens it (hubstore/calendar_feed.py)
  _maybe(ex,c,'plans','SELECT * FROM plans WHERE person=? ORDER BY at',(user,))   # 1.256.0: what an owner wrote down of their plan (hubstore/plans.py)
  _maybe(ex,c,'tasks_for_people','SELECT * FROM people_tasks WHERE who=? OR by_user=? ORDER BY made DESC',(user,user))   # 1.259.0: given to them, and by them (hubstore/people_tasks.py)
  _maybe(ex,c,'quick_notes','SELECT id,text,project,pinned,state,to_kind,to_ref,to_name,to_project,made,updated,sorted_at FROM quick_notes WHERE owner=? ORDER BY made DESC',(user,))   # 1.292.0 (hubstore/quick_notes.py)
  _maybe(ex,c,'my_words','SELECT id,name,text,used,made,updated FROM my_words WHERE owner=? ORDER BY made DESC',(user,))   # 1.305.0 (hubstore/my_words.py)
  _maybe(ex,c,'files_sent','SELECT id,place,name,mime,size,sha,created FROM ask_files WHERE owner=? ORDER BY created DESC',(user,))
  ex.rows(c,'quick_tasks',f"SELECT * FROM prompt_handoffs WHERE from_device IN ({marks}) OR to_device IN ({marks}) OR COALESCE(claimed_by,'') IN ({marks}) ORDER BY created DESC",(*keys,*keys,*keys))
  ex.rows(c,'handoffs',f'SELECT * FROM handoffs WHERE from_device IN ({marks}) OR to_device IN ({marks}) ORDER BY created DESC',(*keys,*keys))
  ex.rows(c,'agents_now',f'SELECT device,agent,session,project,folder,state,task,updated FROM agent_status WHERE device IN ({marks}) ORDER BY updated DESC',tuple(keys))
  ex.rows(c,'failed_saves',f'SELECT device,agent,session,project,text,at FROM agent_save_problems WHERE device IN ({marks}) ORDER BY at DESC',tuple(keys))   # 1.230.0
  _maybe(ex,c,'agent_questions',f'SELECT id,device,agent,session,project,kind,title,body,state,how,answer,created,decided,why FROM agent_asks WHERE device IN ({marks}) ORDER BY created DESC',tuple(keys))   # 1.251.0
  ex.rows(c,'audit_trail','SELECT * FROM audit_trail WHERE user=? ORDER BY id DESC',(user,))
  _flight(ex,c,user=user)   # 1.127.0
  ex.rows(c,'offboarding','SELECT at,by,detail FROM person_offboards WHERE user=? ORDER BY at DESC',(user,))
  ex.rows(c,'legal_holds',"SELECT * FROM legal_holds WHERE scope='person' AND target=? ORDER BY placed DESC",(user,))
  ex.rows(c,'kept_copies','SELECT * FROM hold_copies WHERE user=? ORDER BY id DESC',(user,),_row_json)
 _alert('Person data exported',f"{admin_name(_actor)} exported the data of {u['name']}.")
 return dict(_dump(head,ex,f"person-{user}-data-{_stamp()}.json",'What they made in projects (saves, memories, scratchpad posts) is in each project\'s own export.'),id=user)

# ---- deletes ------------------------------------------------------------------------------------------------------------------------------
def _count(c,sql,args):
 try: return c.execute(sql,args).fetchone()[0]
 except sqlite3.OperationalError: return 0
def _project_counts(c,pid):
 q=lambda sql: _count(c,sql,(pid,))
 return dict(revisions=q('SELECT COUNT(*) FROM checkpoints WHERE project=?'),memories=q('SELECT COUNT(*) FROM memories WHERE project=?'),
  handoffs=q('SELECT COUNT(*) FROM handoffs WHERE project=?'),tasks=q('SELECT COUNT(*) FROM tasks WHERE project=?'),
  scratchpad=q('SELECT COUNT(*) FROM scratch WHERE project=?'),locks=q('SELECT COUNT(*) FROM locks WHERE project=?'),
  members=q('SELECT COUNT(*) FROM project_members WHERE project=?')+q('SELECT COUNT(*) FROM group_projects WHERE project=?'),
  token_reports=q('SELECT COUNT(*) FROM usage_tokens WHERE project=?'),agents_now=q('SELECT COUNT(*) FROM agent_status WHERE project=?'))
def project_data_delete(project_id: str,confirm: str='',_actor=None):
 """Admin (portal), owners: delete a project and the data the hub keeps about it. Without confirm it changes nothing and says what would go
 (state preview). With confirm set to the project's name (or id) it deletes the project, its history, memories, handoffs, tasks and logs,
 scratchpad, locks, members, stored files nothing else uses, its token reports, Agents now rows, budgets and quotas. Its audit trail entries
 stay for the trail's kept days. Refused while a legal hold covers it."""
 by=admin_name(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  b=_binned(c,project_id); p=dict(b) if b else project(c,project_id); held=project_held(c,project_id); counts=_project_counts(c,project_id)
  if b: counts.update({k:v for k,v in json.loads(b['counts']).items() if k!='tasks'})   # 1.328.0: out of the bin, for good
  audit=_count(c,'SELECT COUNT(*) FROM audit_trail WHERE project=?',(project_id,))
  if not confirm:
   return dict(state='preview',id=project_id,name=p['name'],held=held,counts=counts,audit_kept=audit,
    warnings=['A legal hold covers this project: it cannot be deleted until an owner ends the hold.'] if held else [])
  if not isinstance(confirm,str) or confirm not in (project_id,p['name']): raise ValueError("To delete it, type the project's name exactly")
  hold_refuse(c,project_id,'deleted'); hashes=set(); out=0
  if b:
   from hubstore.project_bin import bin_remove
   out=bin_remove(c,project_id)
  else: hashes=_project_delete_in(c,project_id)   # refuses a held project (Held)
  c.execute('DELETE FROM usage_tokens WHERE project=?',(project_id,)); c.execute('DELETE FROM agent_status WHERE project=?',(project_id,))
  c.execute('DELETE FROM agent_save_problems WHERE project=?',(project_id,))   # 1.230.0
  c.execute('DELETE FROM agent_asks WHERE project=?',(project_id,))   # 1.251.0
  c.execute('DELETE FROM memory_marks WHERE scope=?',(project_id,))
  budgets=[r[0] for r in c.execute("SELECT id FROM usage_budgets WHERE scope='project' AND target=?",(project_id,))]
  c.executemany('DELETE FROM usage_budget_alerts WHERE budget=?',[(b,) for b in budgets]); c.execute("DELETE FROM usage_budgets WHERE scope='project' AND target=?",(project_id,))
  quotas=[r[0] for r in c.execute("SELECT id FROM storage_quotas WHERE scope='project' AND target=?",(project_id,))]
  c.executemany('DELETE FROM storage_alerts WHERE quota=?',[(q,) for q in quotas]); c.execute("DELETE FROM storage_quotas WHERE scope='project' AND target=?",(project_id,))
  c.execute("DELETE FROM storage_measure WHERE scope='project' AND target=?",(project_id,)); c.execute('DELETE FROM storage_alerts WHERE target=?',(project_id,))
  c.execute(f'DELETE FROM hold_copies WHERE project=? AND user NOT IN {HELD_USERS}',(project_id,))   # a person's open hold keeps its copies
  freed=out+_drop_blobs(c,_unreferenced(c,hashes),True)
 _alert('Project and its data deleted',f"{by} deleted the project {p['name']} and its data ({counts['revisions']} revision{'s' if counts['revisions']!=1 else ''}). Its audit trail entries stay for the trail's kept days.")
 return dict(state='deleted',id=project_id,name=p['name'],counts=counts,audit_kept=audit,bytes=freed)
_PERSON_TABLES=('project_members','group_members','token_users','hub_admins','person_offboards','scim_users','hold_keys')
_PERSON_MAYBE=('person_passkeys','person_ceremonies','invite_links','sso_identities','sso_invites','sso_members','sso_sessions','notify_person_targets','oauth_person_codes','memory_check_people')   # made by modules that may not be loaded (1.80.0: a person's own weekly memory check switch)
def _person_counts(c,user,keys):
 marks=_in(keys)
 return dict(memberships=_count(c,'SELECT COUNT(*) FROM project_members WHERE user=?',(user,)),groups=_count(c,'SELECT COUNT(*) FROM group_members WHERE user=?',(user,)),
  sign_in_links=_count(c,'SELECT COUNT(*) FROM sso_identities WHERE user=?',(user,)),alert_destinations=_count(c,'SELECT COUNT(*) FROM notify_person_targets WHERE user=?',(user,)),
  token_reports=_count(c,'SELECT COUNT(*) FROM usage_tokens WHERE user=?',(user,)),
  quick_tasks=_count(c,f"SELECT COUNT(*) FROM prompt_handoffs WHERE from_device IN ({marks}) OR to_device IN ({marks}) OR COALESCE(claimed_by,'') IN ({marks})",(*keys,*keys,*keys)),
  budgets_and_quotas=_count(c,"SELECT COUNT(*) FROM usage_budgets WHERE scope='person' AND target=?",(user,))+_count(c,"SELECT COUNT(*) FROM storage_quotas WHERE scope='person' AND target=?",(user,)),
  usage_alerts=_count(c,"SELECT COUNT(*) FROM usage_alert_rules WHERE owner=? OR (scope='person' AND target=?)",(user,user)))   # 1.71.0
def person_data_delete(user: str,confirm: str='',_actor=None):
 """Admin (portal), multi-user hubs, owners: delete a person and their personal records. They must be offboarded first (Settings, People),
 so they hold no key and no admin role. Without confirm it changes nothing and says what would go and what stops it (state preview). With
 confirm set to their name it deletes their account, memberships and groups, sign-in links, invites and sessions, their own alert
 destinations, guardrail rule, budgets and quotas, usage alerts (their own and the ones about them), token reports and the quick
 tasks their keys sent or got, and their own widgets and page layouts. What they made in projects stays
 (saves, memories, scratchpad posts, handoffs), labelled with their keys' names, and their audit trail entries stay for the trail's kept
 days. Refused while a legal hold covers them."""
 by=admin_name(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _multi(c): raise ValueError('Deleting a person is for a hub for more than one person (Settings, Teamwork, Hub mode)')
  u=_row(c,user); keys=_keys_ever(c,user); now_keys=_keys_now(c,user); held=person_held(c,user)
  counts=_person_counts(c,user,keys); audit=_count(c,'SELECT COUNT(*) FROM audit_trail WHERE user=?',(user,))
  blocked=[]
  if held: blocked.append(f"A legal hold covers {u['name']}: they cannot be deleted until an owner ends the hold.")
  if not u['disabled'] or now_keys: blocked.append(f"Offboard {u['name']} first (Settings, People): that revokes their {len(now_keys)} key{'s' if len(now_keys)!=1 else ''} and apps and their sign-in.")
  if c.execute('SELECT 1 FROM hub_admins WHERE user=?',(user,)).fetchone(): blocked.append(f"{u['name']} is a hub admin: offboarding them takes the role away.")
  if not confirm: return dict(state='preview',id=user,name=u['name'],held=held,counts=counts,audit_kept=audit,blocked=blocked)
  if held: raise Held(blocked[0])
  if blocked: raise ValueError(blocked[0])
  if not isinstance(confirm,str) or confirm!=u['name']: raise ValueError("To delete their data, type the person's name exactly")
  marks=_in(keys)
  theirs=f"from_device IN ({marks}) OR to_device IN ({marks}) OR COALESCE(claimed_by,'') IN ({marks})"
  from hubstore.work_sum import ws_forget
  ws_forget(c,theirs,(*keys,*keys,*keys)); c.execute(f'DELETE FROM prompt_handoffs WHERE {theirs}',(*keys,*keys,*keys))
  from hubstore.again import again_forget_person
  again_forget_person(c,keys)
  c.execute('DELETE FROM usage_tokens WHERE user=?',(user,))
  for scope_table,alerts,col in (('usage_budgets','usage_budget_alerts','budget'),('storage_quotas','storage_alerts','quota')):
   ids=[r[0] for r in c.execute(f"SELECT id FROM {scope_table} WHERE scope='person' AND target=?",(user,))]
   c.executemany(f'DELETE FROM {alerts} WHERE {col}=?',[(i,) for i in ids]); c.execute(f"DELETE FROM {scope_table} WHERE scope='person' AND target=?",(user,))
  c.execute("DELETE FROM storage_measure WHERE scope='person' AND target=?",(user,))
  c.execute('DELETE FROM usage_budget_alerts WHERE who=?',(user,))
  mine=[r[0] for r in c.execute("SELECT id FROM usage_alert_rules WHERE owner=? OR (scope='person' AND target=?)",(user,user))]   # 1.71.0: their own usage alerts and the ones about them (hubstore/usage_alerts.py)
  c.executemany('DELETE FROM usage_alert_state WHERE rule=?',[(i,) for i in mine]); c.execute('DELETE FROM usage_alert_state WHERE who=?',(user,))
  c.execute("DELETE FROM usage_alert_rules WHERE owner=? OR (scope='person' AND target=?)",(user,user)); c.execute('DELETE FROM usage_alert_log WHERE owner=? OR person=?',(user,user))
  c.execute('DELETE FROM guardrail_rules WHERE subject=?',('person:'+user,))
  for t in _PERSON_TABLES: c.execute(f'DELETE FROM {t} WHERE user=?',(user,))
  from hubstore.person_passkeys import person_codes_gone
  person_codes_gone(c,user)   # 1.332.0: with the codes, or one would become a key of the hub's own account
  for t in _PERSON_MAYBE:
   try: c.execute(f'DELETE FROM {t} WHERE user=?',(user,))
   except sqlite3.OperationalError: pass
  try: c.execute('DELETE FROM memory_check_log WHERE person=?',(user,))   # 1.80.0: their own weekly memory checks (hubstore/memory_check.py)
  except sqlite3.OperationalError: pass
  try:   # 1.92.0: their own widgets (a shared one leaves everyone's pages) and page layouts (hubstore/widgets.py)
   mine=[r[0] for r in c.execute('SELECT id FROM widget_defs WHERE owner=?',(user,))]
   c.execute('DELETE FROM widget_defs WHERE owner=?',(user,)); c.execute('DELETE FROM widget_layouts WHERE person=?',(user,))
   from hubstore.widgets import _wg_forget
   for wid in mine: _wg_forget(c,wid)
   from hubstore.widget_pages import wp_forget_person   # 1.244.0: and the pages they made
   wp_forget_person(c,user)
   from hubstore.prompt_blanks import pb_forget_person   # 1.244.0: and what they last answered to blanks
   pb_forget_person(c,user)
  except sqlite3.OperationalError: pass
  try:   # 1.241.0: their conversations with agents and the files they sent (hubstore/talks.py, ask_files.py)
   c.execute('DELETE FROM talk_on WHERE talk IN (SELECT id FROM talks WHERE owner=?)',(user,)); c.execute('DELETE FROM talk_closed WHERE owner=?',(user,))   # 1.337.0
   c.execute('DELETE FROM talk_turns WHERE talk IN (SELECT id FROM talks WHERE owner=?)',(user,)); c.execute('DELETE FROM talks WHERE owner=?',(user,)); c.execute('DELETE FROM ask_files WHERE owner=?',(user,))
  except sqlite3.OperationalError: pass
  from hubstore.bring_work import bring_work_forget_person
  bring_work_forget_person(c,user)   # 1.331.0
  for t in ('hub_answers','write_ups','first_plans','text_runs'): c.execute(f'DELETE FROM {t} WHERE owner=?',(user,))   # 1.252.0: their questions (hubstore/hub_answers.py)
  try: c.execute('DELETE FROM preview_openings WHERE person=?',(user,))   # 1.246.0: the previews they opened (hubstore/preview_open.py)
  except sqlite3.OperationalError: pass
  from hubstore.lead_store import lead_person_gone
  lead_person_gone(c,user)   # 1.320.0: a project's conversation stays, without their name
  qn_forget_person(c,user)   # 1.292.0: their own notes
  from hubstore.project_bin import bin_forget_person
  bin_forget_person(c,user)   # 1.328.0: what is theirs in a deleted project that is still in the bin
  mw_forget_person(c,user)   # 1.305.0: and their own words
  experiments_person_gone(c,user)   # 1.324.0: experiments are the project's and stay, without their name
  try:   # 1.253.0: the suggestions from their finished sessions, and their switch
   from hubstore.session_lessons import sug_forget_person
   sug_forget_person(c,user)
  except sqlite3.OperationalError: pass
  c.execute('DELETE FROM calendar_feeds WHERE owner=?',(user,))   # 1.255.0 (hubstore/calendar_feed.py); offboarding removed it already
  od_forget_person(c,user,time.time())   # 1.261.0: their name on addresses for work from outside, which are off until somebody else turns them on
  from hubstore.client_rounds import cr_forget_person
  cr_forget_person(c,user)   # 1.265.0: whether their computers update by themselves
  pt_forget_person(c,user)   # 1.259.0: their name and what they wrote on tasks for people (hubstore/people_store.py)
  try: c.execute('DELETE FROM plans WHERE person=?',(user,))   # 1.256.0 (hubstore/plans.py)
  except sqlite3.OperationalError: pass
  try: c.execute('DELETE FROM undo_bin WHERE person=?',(user,))   # 1.214.0: a widget they deleted, kept for Undo (hubstore/undo.py)
  except sqlite3.OperationalError: pass
  for t in ('review_reads','review_notes'): c.execute(f'DELETE FROM {t} WHERE account=?',(user,))   # 1.243.0 (hubstore/review_store.py)
  try:   # 1.107.0: their synced look and view choices (hubstore/accounts.py)
   c.execute('DELETE FROM account_prefs WHERE account=?',(user,)); c.execute('DELETE FROM account_profiles WHERE account=?',(user,))
  except sqlite3.OperationalError: pass
  c.execute(f'DELETE FROM hold_copies WHERE user=? AND project NOT IN {HELD_PROJECTS}',(user,))   # a project's open hold keeps its copies
  c.execute('DELETE FROM users WHERE id=?',(user,))
 _alert('Person and their data deleted',f"{by} deleted {u['name']} and their personal records. What they made in projects stays; their audit trail entries stay for the trail's kept days.")
 return dict(state='deleted',id=user,name=u['name'],counts=counts,audit_kept=audit)

# ---- background ---------------------------------------------------------------------------------------------------------------------------
def data_rules_tick(now=None,force=False):
 """Background (hubweb/maintenance.py): once an hour, run the retention tidies that otherwise wait for the next quick task, handoff or task
 poll, so a shorter time takes effect without new work. What a legal hold covers stays. Returns whether it ran."""
 now=time.time() if now is None else now
 if not force and now-_DR_LAST[0]<DR_TICK_EVERY: return False
 _DR_LAST[0]=now
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _prompt_tidy(c,now); _handoffs_tidy(c,now)
  if c.execute(f"DELETE FROM tasks WHERE status IN ('done','failed','skipped') AND finished<? AND project NOT IN {HELD_PROJECTS}",(now-rt_task_days(c)*86400,)).rowcount: _forget(c)
  c.execute(f'DELETE FROM agent_status WHERE updated<? AND project NOT IN {HELD_PROJECTS} AND device NOT IN {HELD_KEYS}',(now-rt_days(c,'activity')*86400,))
  mv_tidy(c,now)   # 1.229.0: the versions of memories deleted a month ago (hubstore/memory_versions.py)
  review_tidy(c,now)   # 1.243.0: marks and notes on changes nobody looks at any more (hubstore/review_store.py)
  _problems_tidy(c)   # 1.230.0: what went wrong with a save goes with its agent's row
  _ak_tidy(c,now)   # 1.251.0: what agents asked their person (hubstore/agent_asks.py)
  pt_tidy(c,now)   # 1.259.0: tasks for people that are done or cancelled (hubstore/people_store.py)
  from hubstore.local_undo import lu_tidy   # here, not at the top: local_undo comes later (store.py MODULES)
  lu_tidy(c,now)   # 1.266.0: requests to bring files back on a computer
  from hubstore.unsaved import uns_tidy
  uns_tidy(c,now)   # 1.277.0: requests to save a folder
  from hubstore.app_errors import ae_tidy
  ae_tidy(c,now)   # 1.278.0: errors in the log of a deployed app
  from hubstore.break_in import bi_tidy
  bi_tidy(c,now)   # 1.325.0: old runs and closed holes of the break-in test
  from hubstore.app_tester import at_tidy
  at_tidy(c,now)   # 1.322.0: runs of the app tester, and what it found
  from hubstore.tool_list import tl_tidy
  tl_tidy(c,now)   # 1.279.0: how the list of tools stands on a computer that has not said so for long
  qn_tidy(c,now)   # 1.292.0: sorted quick notes after a month
 from hubstore.project_bin import bin_tidy
 bin_tidy(now)   # 1.328.0: deleted projects whose time in the bin is over; each in a transaction of its own
 return True
