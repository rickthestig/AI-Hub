"""Data collector plugins (hub 1.113.0; docs/plugins.md, Data collectors): plugins that read what happens on the hub, read-only.

- A plugin asks in its plugin.json: "collect": {"reads": [...], "why": "what it does with them"}. What it may read (PL_READS in
  hubstore/plugins.py), each its own permission (read_<kind>) that an owner approves when turning it on, like every other permission:
    agents     which agents are working: agent name, computer, project, state (working, asking, stopped), what each says it is doing
    board      board items and tasks at each stage: title, status, stage, size, which agent works on it and which reviews it
    responses  what agents and reviewers answered on board tasks (result, review, fix) and what agents reported when they finished
    needs_you  what waits on people: board tasks in Needs you (with the reason), agents asking a question, approvals waiting
    handoffs   hand-offs between computers and agents (project hand-offs and quick tasks): who to whom, the start of each prompt, state
- Still no plugin code runs on the hub. An owner makes the plugin a read key (apd_..., shown once; the hub keeps its SHA-256) and gives it to
  whatever program collects the data: the plugin author's or the owner's own. That program reads with
      GET <hub>/remote/plugin-data?kinds=agents,board&since=<now from the last answer>&limit=100     Authorization: Bearer apd_...
  (hubweb/plugin_data_web.py). The key opens nothing else: not the portal, the MCP tools, files or settings, and it never writes.
- It reads only while the hub-wide plugin switch is on, the plugin is on, and only the kinds whose permission was approved. Only the projects
  the owner picked in the plugin's settings (data_projects; none until picked), or 'all' (every project, now and later, plus what belongs to no
  project). Text an agent wrote passes through redact() and is cut (RESP_MAX, PROMPT_MAX). Turning the plugin off stops the key; removing the
  plugin, or Remove key (owners and security admins), ends it; Make a new key replaces it.
- Records: making and removing a key go in plugin_log and the audit trail (portal operations); each read is counted and the last one dated
  on the plugin's row, not logged one by one (a collector reads often). New table only; plain SQL for SQLite and PostgreSQL."""
import hashlib, re, secrets, time
from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore.formats import _cut
from hubstore.redact import redact
from hubstore.admins import _owner_actor
from hubstore import plugins as _pd_pl

PD_TOKEN='apd_'
PD_TOKEN_RE=re.compile(r'apd_[A-Za-z0-9_-]{32,64}')
PD_LIMIT=100; PD_LIMIT_MAX=500     # rows per list in one read
RESP_MAX=4000                      # characters of one agent or reviewer answer
PROMPT_MAX=500                     # characters of a hand-off's prompt, note or reply
TASK_MAX=300                       # characters of what an agent says it is doing
PD_USED_EVERY=60                   # seconds between updates of a key's last use (the count goes up every read)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS plugin_data_keys(plugin TEXT PRIMARY KEY,hash TEXT NOT NULL UNIQUE,made REAL NOT NULL,by TEXT NOT NULL DEFAULT '',
  used REAL,reads INTEGER NOT NULL DEFAULT 0);
 ''')

def _pd_hash(token): return 'plugin-data:'+hashlib.sha256(token.encode()).hexdigest()
def _pd_view(c,pid):
 """For the plugin's row in Settings, Plugins: whether it has a read key, when it was made and last used, and how often it read."""
 r=c.execute('SELECT made,by,used,reads FROM plugin_data_keys WHERE plugin=?',(pid,)).fetchone()
 return dict(key=dict(made=r['made'],by=r['by'],used=r['used'],reads=r['reads']) if r else None)
def _pd_forget(c,pid): c.execute('DELETE FROM plugin_data_keys WHERE plugin=?',(pid,))

# ---- what a plugin may read ------------------------------------------------------------------------------------------------------------
def _pd_scope(s):
 """None: every project and what belongs to none; else the set of project ids it may read."""
 v=s.get('data_projects')
 return None if v=='all' else set(v if isinstance(v,list) else [])
def _pd_in(scope,project): return scope is None or (bool(project) and project in scope)
def _pd_sql(scope,col='project'):
 """(SQL condition, its values) for rows in scope."""
 if scope is None: return '1=1',()
 if not scope: return '1=0',()
 ids=sorted(scope); return f"{col} IN ({','.join('?'*len(ids))})",tuple(ids)
def _pd_text(text,most): return _cut(redact(text or ''),most)
def _pd_names(c):
 return {r[0]:r[1] for r in c.execute('SELECT id,name FROM projects')}

def _pd_agents(c,scope):
 from hubstore.agent_status import agent_status_list
 out=[]
 for a in agent_status_list():
  if not _pd_in(scope,a.get('project') or ''): continue
  out.append(dict(agent=a['agent'],session=a['session'],computer=a['computer'],computer_name=a['computer_name'],project=a['project'] or '',
   project_name=a.get('project_name') or '',state=a['state'],task=_pd_text(a['task'],TASK_MAX),updated=a['updated'],stale=bool(a.get('stale')),
   **(dict(person=a['person']) if a.get('person') else {})))
 return out
def _pd_labels(c,r,cache):
 """(who works on it, who reviews it) as the board names them."""
 from hubstore import board
 out=[]
 for f in ('assignee','reviewer'):
  v=r[f] or ''
  if v not in cache:
   if not v: cache[v]=''
   elif v.startswith('leader:'): cache[v]=board.LEADER_NAMES.get(v[7:],'The leader')
   else:
    row=c.execute('SELECT * FROM board_agents WHERE id=?',(v,)).fetchone(); a=dict(row) if row else board._entry_of(c,{},v)
    cache[v]=board._entry_label(c,a) if a else 'a removed agent'
  out.append(cache[v])
 return out
def _pd_task(c,r,names,cache):
 who,rev=_pd_labels(c,r,cache)
 return dict(id=r['id'],kind='item' if r['kind']=='product' else 'task',item=r['product'] or '',project=r['project'] or '',project_name=names.get(r['project'],''),
  title=r['title'],status=r['status'],stage=r['stage'] or '',size=r['size'],assignee=who,reviewer=rev,created=r['created'],updated=r['updated'],finished=r['finished'])
def _pd_board(c,scope,since,limit,names,cache):
 cond,vals=_pd_sql(scope)
 rows=c.execute(f'SELECT * FROM board_tasks WHERE {cond} AND updated>? ORDER BY updated DESC LIMIT ?',(*vals,since,limit)).fetchall()
 return [_pd_task(c,r,names,cache) for r in rows]
def _pd_responses(c,scope,since,limit,names,cache):
 cond,vals=_pd_sql(scope)
 rows=c.execute(f"SELECT * FROM board_tasks WHERE {cond} AND updated>? AND (result!='' OR review!='' OR fix!='') ORDER BY updated DESC LIMIT ?",(*vals,since,limit)).fetchall()
 tasks=[]
 for r in rows:
  d=_pd_task(c,r,names,cache)
  d.update(result=_pd_text(r['result'],RESP_MAX),review=_pd_text(r['review'],RESP_MAX),fix=_pd_text(r['fix'],RESP_MAX))
  tasks.append(d)
 from hubstore.agent_status import agent_results_list
 agents=[dict(agent=x['agent'],session=x['session'],computer=x['computer'],computer_name=x['computer_name'],project=x['project'] or '',project_name=x['project_name'],
  task=_pd_text(x['task'],TASK_MAX),result=_pd_text(x['result'],RESP_MAX),at=x['at']) for x in agent_results_list(200)
  if x['at']>since and _pd_in(scope,x['project'] or '')][:limit]
 return dict(tasks=tasks,agents=agents)
def _pd_needs_you(c,scope,limit,names,cache,agents=None):
 cond,vals=_pd_sql(scope)
 tasks=[]
 for r in c.execute(f"SELECT * FROM board_tasks WHERE {cond} AND status='needs_you' ORDER BY updated DESC LIMIT ?",(*vals,limit)).fetchall():
  d=_pd_task(c,r,names,cache); d['why']=_pd_text(r['note'],600); tasks.append(d)
 asking=[a for a in (agents if agents is not None else _pd_agents(c,scope)) if a['state']=='asking' and not a['stale']][:limit]
 from hubstore.approvals import approvals_inbox
 approvals=[dict(id=x.get('id',''),kind=x.get('kind',''),project=x.get('project') or '',project_name=names.get(x.get('project') or '',''),what=_cut(str(x.get('what') or ''),300),
  asked_by=_cut(str(x.get('asked_by') or ''),120),at=x.get('at')) for x in approvals_inbox()['waiting'] if _pd_in(scope,x.get('project') or '')][:limit]
 return dict(tasks=tasks,agents=asking,approvals=approvals)
def _pd_handoffs(c,scope,since,limit,names,replies):
 from hubstore.handoffs import _handoff
 from hubstore import prompt_handoffs as ph
 cond,vals=_pd_sql(scope)
 projects=[]
 for r in c.execute(f'SELECT * FROM handoffs WHERE {cond} AND (created>? OR COALESCE(claimed,0)>?) ORDER BY created DESC LIMIT ?',(*vals,since,since,limit)).fetchall():
  d=_handoff(c,r)
  projects.append(dict(id=d['id'],project=d['project'],project_name=d.get('project_name',''),from_=d['from_label'],to=d['to_label'],agent=d['agent'],status=d['status'],
   progress=d.get('progress',''),note=_pd_text(d['note'],PROMPT_MAX),created=d['created'],claimed=d['claimed']))
 quick=[]
 for r in c.execute(f'SELECT * FROM prompt_handoffs WHERE {cond} AND id NOT IN (SELECT handoff FROM text_runs) AND (created>? OR COALESCE(finished,0)>? OR COALESCE(claimed,0)>?) ORDER BY created DESC LIMIT ?',(*vals,since,since,since,limit)).fetchall():
  d=ph._view(c,r,full=True)
  q=dict(id=d['id'],project=d.get('project') or '',project_name=names.get(d.get('project') or '',''),from_=d['from_label'],to=d.get('to_label',''),agent=d['agent'],
   status=d['status'],progress=_pd_text(d.get('progress'),PROMPT_MAX),prompt=_pd_text(d['prompt'],PROMPT_MAX),prompt_length=len(d['prompt'] or ''),created=d['created'],
   claimed=d['claimed'],finished=d.get('finished'))
  if replies: q['reply']=_pd_text(d.get('reply') or '',RESP_MAX)
  quick.append(q)
 for lst in (projects,quick):
  for d in lst: d['from']=d.pop('from_')
 return dict(projects=projects,quick=quick)

def _pd_collect(c,p,kinds,since,limit):
 """What plugin p reads now: each kind asked for, in the projects its settings allow. The caller checked the permissions."""
 s=_pd_pl._pl_settings(p); scope=_pd_scope(s); names=_pd_names(c); cache={}; now=time.time()
 out=dict(plugin=p['id'],name=p['m'].get('name',p['id']),version=p['m'].get('version',''),now=now,since=since,kinds=kinds,
  projects='all' if scope is None else sorted(scope))
 if scope is not None and not scope: out['note']='No projects are picked for this plugin yet (its Settings, Projects it reads): only an empty answer until then'
 agents=_pd_agents(c,scope) if ('agents' in kinds or 'needs_you' in kinds) else None
 if 'agents' in kinds: out['agents']=agents
 if 'board' in kinds: out['board']=_pd_board(c,scope,since,limit,names,cache)
 if 'responses' in kinds: out['responses']=_pd_responses(c,scope,since,limit,names,cache)
 if 'needs_you' in kinds: out['needs_you']=_pd_needs_you(c,scope,limit,names,cache,agents)
 if 'handoffs' in kinds: out['handoffs']=_pd_handoffs(c,scope,since,limit,names,'responses' in kinds)
 return out
def _pd_args(kinds,since,limit,may):
 if kinds in (None,'',[]): want=list(may)
 else:
  if isinstance(kinds,str): kinds=[x.strip() for x in kinds.split(',') if x.strip()]
  if not isinstance(kinds,list) or not all(isinstance(x,str) for x in kinds): raise ValueError('kinds is a list, or names separated by commas: '+', '.join(_pd_pl.PL_READS))
  bad=[x for x in kinds if x not in _pd_pl.PL_READS]
  if bad: raise ValueError(f'kinds: {bad[0][:24]} is not one of '+', '.join(_pd_pl.PL_READS))
  no=[x for x in kinds if x not in may]
  if no: raise Forbidden(f'This plugin may not read {no[0]}: an owner has not approved it, or the plugin does not ask for it')
  want=[x for x in _pd_pl.PL_READS if x in kinds]
 try: since=float(since or 0)
 except (TypeError,ValueError): raise ValueError('since is a time: the now of the last answer') from None
 if since!=since or since<0: since=0.0
 if limit in (None,''): limit=PD_LIMIT
 try: limit=int(limit)
 except (TypeError,ValueError): raise ValueError(f'limit is 1 to {PD_LIMIT_MAX}') from None
 if not 1<=limit<=PD_LIMIT_MAX: raise ValueError(f'limit is 1 to {PD_LIMIT_MAX}')
 return want,since,limit

def plugin_data_read(token,kinds=None,since=None,limit=None):
 """What a data collector reads with its plugin's read key (GET /api/plugin-data, hubweb/plugin_data_web.py). kinds: some of agents, board,
 responses, needs_you, handoffs (default: every one it may read). since: the now of the last answer (board, responses and hand-offs then
 hold only what changed after it; agents and needs_you are always the whole current list). limit: rows per list (1 to 500, default 100).
 None for a token that is no plugin's read key. Forbidden while plugins are off on the hub, the plugin is off, or a kind is not approved."""
 if not (isinstance(token,str) and PD_TOKEN_RE.fullmatch(token)): return None
 h=_pd_hash(token)
 with connect() as c:
  k=c.execute('SELECT plugin,used FROM plugin_data_keys WHERE hash=?',(h,)).fetchone()
  if not k: return None
  r=c.execute('SELECT * FROM plugins WHERE id=?',(k['plugin'],)).fetchone()
  if not r: return None
  p=_pd_pl._pl_load(r); hub=_pd_pl._pl_hub(c)
  if not hub['on']: raise Forbidden("Plugins are off on this hub (Settings, Plugins)")
  if p['state']!='on': raise Forbidden(f"{p['m'].get('name',p['id'])} is off: an owner turns it on in Settings, Plugins")
  may=[x for x in _pd_pl.PL_READS if _pd_pl._pl_active(c,p,'read_'+x,hub)]
  if not may: raise Forbidden(f"{p['m'].get('name',p['id'])} may read nothing yet: an owner approves what it reads in Settings, Plugins")
  want,since,limit=_pd_args(kinds,since,limit,may)
  out=_pd_collect(c,p,want,since,limit)
  now=time.time()
  if not k['used'] or now-k['used']>=PD_USED_EVERY: c.execute('UPDATE plugin_data_keys SET used=?,reads=reads+1 WHERE plugin=?',(now,p['id']))
  else: c.execute('UPDATE plugin_data_keys SET reads=reads+1 WHERE plugin=?',(p['id'],))
  return out

# ---- the portal's operations (server.py passes _actor) -------------------------------------------------------------------------------------
def _pd_plugin(c,id):
 p=_pd_pl._pl_load(_pd_pl._pl_row(c,id))
 if not p['m'].get('collect'): raise ValueError(f"{p['m'].get('name',id)} collects no data")
 return p
def plugin_data_key_new(id: str,_actor=None):
 """Admin (portal), owners: make a data collector plugin a read key (apd_...), shown once in this answer; the hub keeps only its SHA-256.
 Give it to the program that collects the data. A key made before for this plugin stops working. The key reads only while the plugin is
 on, only what was approved and only in the projects picked in its settings."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=_pd_plugin(c,id)
  token=PD_TOKEN+secrets.token_urlsafe(32); by=_pd_pl._pl_by(_actor); had=c.execute('SELECT 1 FROM plugin_data_keys WHERE plugin=?',(id,)).fetchone()
  _pd_forget(c,id)
  c.execute('INSERT INTO plugin_data_keys(plugin,hash,made,by,used,reads) VALUES(?,?,?,?,NULL,0)',(id,_pd_hash(token),time.time(),by[:120]))
  _pd_pl._pl_log(c,id,'read key made','the earlier key stopped working' if had else 'for collecting its data',by)
  return dict(_pd_pl._pl_answer(c,_actor),id=id,key=token,
   key_note='Copy this key now: it is shown once. The plugin reads with it at /remote/plugin-data (Authorization: Bearer <key>).')
def plugin_data_key_remove(id: str,_actor=None):
 """Admin (portal), owners and security admins: end a data collector plugin's read key at once. Its settings stay; make a new key to read again."""
 if _actor and (_actor.get('role') or '') not in ('owner','security'): raise Forbidden('Owners and security admins remove a plugin\'s read key')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _pd_plugin(c,id)
  if c.execute('SELECT 1 FROM plugin_data_keys WHERE plugin=?',(id,)).fetchone():
   _pd_forget(c,id); _pd_pl._pl_log(c,id,'read key removed','',_pd_pl._pl_by(_actor))
  return _pd_pl._pl_answer(c,_actor)
def plugin_data_preview(id: str,kinds: list | str | None=None,limit: int=10,_actor=None):
 """Admin (portal), owners: what this data collector would read now, in the projects picked in its settings, as its key would get it (up to
 `limit` rows per list, default 10). Shows every kind it asks for, approved or not, so you can look before you approve; `approved` says which
 its key may read today."""
 _owner_actor(_actor)
 with connect() as c:
  p=_pd_plugin(c,id); hub=_pd_pl._pl_hub(c)
  asks=list(p['m']['collect']['reads'])
  want,_since,limit=_pd_args(kinds,0,limit,asks)
  out=_pd_collect(c,p,want,0.0,min(limit,50))
  out['approved']=[x for x in asks if _pd_pl._pl_active(c,p,'read_'+x,hub)]
  return out
