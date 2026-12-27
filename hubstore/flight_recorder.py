"""Agent flight recorder (hub 1.127.0, docs/flight-recorder.md): an encrypted, tamper-evident record of what each agent did on the hub, shown as
a timeline per agent, computer, project, board task or session, kept for its own number of days (longer under a legal hold) and exported as
evidence for a legal hold, a detection case or an audit.

What it records, read in the background (hubweb/maintenance._audit, every few seconds), never on the request path, so recording can never slow
or stop an agent's call:
- the audit trail's entries made by a key other than the portal's (an agent's or a computer's calls: saves, patches, memories, handoffs, board
  work, refused and failed calls; reads only where the trail records reads and the recorder's reads setting is on), and the portal's own
  changes that steer agents (board, handoffs, the stop switch, a key revoked). A save is joined with its revision's model, computer and summary.
- the board's own events (a task given to an agent, its result, its review, a failure), with the agent, computer and model it went to.
- each agent's reported state when it changes (Agents now: working on what, asking, stopped) and the result it reported last.
Entries made before this version: the audit trail's and the board's entries the hub still holds are read once, oldest first, as far back as the
kept days; reported states start from the first look.

Encrypted: what was done (the entry's body: the call's details, a save's summary, a board event's text, an agent's task and result) is kept
encrypted. With encryption at rest on (Settings, Security, Encryption) it uses the hub's data key, which the recovery key also opens; with it off,
the key the hub seals its other secrets with (from its web token, hubstore/sealed.py). Who, when, which project and which agent stay plain so the
timeline can be filtered. The body is bound to its own hash, so a body moved to another entry does not open.

Tamper-evident: each entry carries the SHA-256 of the one before it and of its own fields (its body by its plain text's hash, so turning
encryption on or off never breaks the chain). flight_verify checks the whole chain and that every body still opens to its hash; the newest
entry's hash is shown to copy somewhere else.

Kept: keep_days (default 365, 30 to 3650). Pruning goes oldest first and stops at the oldest entry a legal hold covers (its project, its person
or a key of its person), so the chain stays one line and nothing held goes; the newest removed entry becomes the anchor the check starts from.

Who: the portal only (no MCP tools), so an agent can neither read nor change its own record. On a hub for more than one person, owners,
security admins and auditors read and export it; owners change its settings; a person sees their own agents' entries on their own page
(me_flight). New tables only; plain SQL that runs on SQLite and PostgreSQL."""
import csv, hashlib, io, json, threading, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_KEYS, HELD_PROJECTS, HELD_USERS, person_held, project_held

FR_META='flight_recorder'
FR_CURSOR='flight_recorder_cursor'
FR_ANCHOR='flight_recorder_anchor'
FR_DEFAULTS=dict(on=True,keep_days=365,reads=False,results=True)
FR_KEEP=(30,3650)
FR_BUDGET=2000          # audit and board entries read in one tick
FR_SETTLE=2             # seconds: entries newer than this wait for the next look, so one written a moment late is not skipped
FR_BODY_MAX=4000        # characters of a body (a result or summary is cut)
FR_TEXT=200
FR_LIST_MAX=500
FR_EXPORT_MAX=50000
FR_PRUNE_EVERY=3600
FR_CASE_PAD=3600        # a detection case's window is widened this much each side
FR_SOURCES=('audit','board','status','result')
FR_KINDS=('change','read','refused','board','status','result')
FR_PORTAL_OPS=frozenset({'agents_stop','agents_resume','tokens_revoke','agent_key_revoke','guardrail_key_set','handoff_prompt','handoff_to_device',
 'prompt_handoff_create','approval_approve','approval_decline','deploy_approve','deploy_reject','conversation_fresh','talk_send','talk_stop',
 'agent_ask_answer','agent_ask_allow','me_agent_ask_answer','me_agent_ask_allow'})   # plus every board_ change; agent_ask_*: 1.251.0, who answered or allowed what an agent asked, a person on their own page too
FR_SAVE_OPS=('checkpoint','patch_files','restore_revision')
FR_SKIP_OPS=('key_check','request_refused','refused_calls_left_out')   # a key turned away at the door is the audit trail's and the detections', not an agent's work
_FR_LOCK=threading.Lock()
_FR_LAST=[0.0]

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS flight_records(id INTEGER PRIMARY KEY,at REAL NOT NULL,source TEXT NOT NULL,kind TEXT NOT NULL,op TEXT NOT NULL DEFAULT '',
  outcome TEXT NOT NULL DEFAULT '',project TEXT NOT NULL DEFAULT '',task TEXT NOT NULL DEFAULT '',session TEXT NOT NULL DEFAULT '',agent TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '',computer TEXT NOT NULL DEFAULT '',key TEXT NOT NULL DEFAULT '',key_label TEXT NOT NULL DEFAULT '',person TEXT NOT NULL DEFAULT '',
  user TEXT NOT NULL DEFAULT '',ref TEXT NOT NULL DEFAULT '',body TEXT NOT NULL DEFAULT '',body_hash TEXT NOT NULL,prev TEXT NOT NULL,hash TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS flight_records_at ON flight_records(at);
 CREATE INDEX IF NOT EXISTS flight_records_agent ON flight_records(agent,id);
 CREATE INDEX IF NOT EXISTS flight_records_project ON flight_records(project,id);
 CREATE INDEX IF NOT EXISTS flight_records_task ON flight_records(task,id);
 CREATE INDEX IF NOT EXISTS flight_records_session ON flight_records(session,id);
 CREATE INDEX IF NOT EXISTS flight_records_key ON flight_records(key,id);
 CREATE INDEX IF NOT EXISTS flight_records_user ON flight_records(user,id);
 CREATE TABLE IF NOT EXISTS flight_seen(device TEXT NOT NULL,agent TEXT NOT NULL,session TEXT NOT NULL,state TEXT NOT NULL,task_hash TEXT NOT NULL,
  updated REAL NOT NULL,PRIMARY KEY(device,agent,session));
 CREATE TABLE IF NOT EXISTS flight_sessions(session TEXT PRIMARY KEY,task TEXT NOT NULL,at REAL NOT NULL);
 ''')

# ---- small helpers ---------------------------------------------------------------------------------------------------------------------------
def _fr_meta(c,name,default):
 r=c.execute('SELECT value FROM meta WHERE key=?',(name,)).fetchone()
 try: v=json.loads(r[0]) if r else default
 except (TypeError,ValueError): v=default
 return v if isinstance(v,dict) else default
def _fr_meta_set(c,name,value):
 c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(name,json.dumps(value,sort_keys=True)))
def _fr_text(v,limit=FR_TEXT):
 if v is None: return ''
 v=v if isinstance(v,str) else str(v)
 return _cut(' '.join(v.split()),limit-1)
def _fr_int(v,lo,hi,name):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or int(v)!=v: raise ValueError(f'{name} is a whole number')
 v=int(v)
 if not lo<=v<=hi: raise ValueError(f'{name} is from {lo} to {hi}')
 return v
def _fr_settings(c):
 s=dict(FR_DEFAULTS); s.update({k:v for k,v in _fr_meta(c,FR_META,{}).items() if k in FR_DEFAULTS})
 return s
def _fr_multi(c):
 from hubstore.teamwork import hub_mode
 return hub_mode(c)=='multi'

# ---- the body: encrypted with the data key (at rest on) or the seal key (off) -------------------------------------------------------------
def _fr_purpose(body_hash): return 'flight-recorder:'+body_hash
def _fr_seal(c,text,body_hash):
 """What to store for a body. 'plain:' only when neither key can be had (no web token file): recording never stops for want of a key."""
 purpose=_fr_purpose(body_hash)
 try:
  from hubstore.atrest import atrest_on, atrest_put, atrest_sealed
  if atrest_on(c):
   out=atrest_put(text,purpose,c)
   if atrest_sealed(out): return out
 except Exception: pass
 try:
  from hubstore.sealed import seal
  return seal(text,purpose)
 except Exception: return 'plain:'+text
def _fr_open(c,stored,body_hash):
 """The plain body, or None when it does not open (another hub's key, a replaced web token) or does not match its hash."""
 if not stored: return ''
 purpose=_fr_purpose(body_hash)
 try:
  if stored.startswith('plain:'): text=stored[6:]
  elif stored.startswith('enc:v1:'):
   from hubstore.atrest import atrest_get
   text=atrest_get(stored,purpose,c)
  elif stored.startswith('sealed:v1:'):
   from hubstore.sealed import unseal
   text=unseal(stored,purpose)
  else: return None
 except Exception: return None
 return text if hashlib.sha256(text.encode('utf-8')).hexdigest()==body_hash else None
def _fr_how(stored):
 if not stored: return 'empty'
 if stored.startswith('enc:v1:'): return 'data key'
 if stored.startswith('sealed:v1:'): return 'seal key'
 return 'plain'

# ---- the chain -----------------------------------------------------------------------------------------------------------------------------
FR_FIELDS=('at','source','kind','op','outcome','project','task','session','agent','model','computer','key','key_label','person','user','ref')
def _fr_payload(row):
 return json.dumps([row['id']]+[row[k] for k in FR_FIELDS]+[row['body_hash']],separators=(',',':'),ensure_ascii=False)
def _fr_hash(prev,row): return hashlib.sha256((prev+'\n'+_fr_payload(row)).encode('utf-8')).hexdigest()
def _fr_head(c):
 r=c.execute('SELECT id,hash FROM flight_records ORDER BY id DESC LIMIT 1').fetchone()
 if r: return r[0],r[1]
 a=_fr_meta(c,FR_ANCHOR,{})
 return int(a.get('id',0)),str(a.get('hash',''))
def _fr_insert(c,body,**fields):
 """Add one entry inside the caller's write transaction. body: a dict (what was done), kept encrypted."""
 text=json.dumps(body or {},sort_keys=True,ensure_ascii=False,default=str)
 if len(text)>FR_BODY_MAX: text=json.dumps(dict(cut=_cut(text,FR_BODY_MAX-40)),ensure_ascii=False)
 body_hash=hashlib.sha256(text.encode('utf-8')).hexdigest()
 last_id,last_hash=_fr_head(c)
 row={k:'' for k in FR_FIELDS}
 row.update({k:_fr_text(v.replace('\0',chr(0xfffd)) if isinstance(v,str) else v,120 if k in ('key_label','person','computer','session','model') else FR_TEXT) for k,v in fields.items() if k in FR_FIELDS and k!='at'})
 row['at']=round(float(fields.get('at') or time.time()),3); row['id']=last_id+1; row['body_hash']=body_hash
 row['body']=_fr_seal(c,text,body_hash); row['prev']=last_hash; row['hash']=_fr_hash(last_hash,row)
 cols=('id',)+FR_FIELDS+('body','body_hash','prev','hash')
 c.execute(f"INSERT INTO flight_records({','.join(cols)}) VALUES({','.join('?'*len(cols))})",tuple(row[k] for k in cols))
 return row

# ---- reading what happened ----------------------------------------------------------------------------------------------------------------
def _fr_board_task_of(c,cache,target):
 """The board task a call names: a task id, or the handoff a board task went out as."""
 if not target: return ''
 if target in cache: return cache[target]
 t=''
 if target.startswith('bt_'): t=target
 else:
  try:
   r=c.execute('SELECT id FROM board_tasks WHERE handoff=? LIMIT 1',(target,)).fetchone()
   t=r[0] if r else ''
  except Exception: t=''
 cache[target]=t
 return t
def _fr_save_facts(c,project,revision):
 """A revision's model, computer and summary (the checkpoint's own record)."""
 if not project or not isinstance(revision,int) or isinstance(revision,bool): return {}
 r=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project,revision)).fetchone()
 if not r: return {}
 try: m=json.loads(r[0])
 except (TypeError,ValueError): return {}
 return {k:_fr_text(m.get(k),600 if k=='summary' else 120) for k in ('model','device','summary') if m.get(k)}
def _fr_from_audit(c,r,s,cache):
 """One audit trail entry as a recorder entry, or None when the recorder leaves it out."""
 op=r['op']; key=r['key']
 if (op.startswith(('flight_','detection_','me_')) and op not in FR_PORTAL_OPS) or op in FR_SKIP_OPS or r['kind']=='sign-in': return None
 if op=='agent_status' and r['outcome']=='ok': return None   # Agents now changes are recorded from the states themselves
 if key=='web' or not key or key.startswith('ps_'):   # the portal, or a person's own browser: only what steers agents
  if not key or r['kind']!='change' or not (op.startswith('board_') or op in FR_PORTAL_OPS): return None
 if r['kind']=='read' and r['outcome']=='ok' and not s['reads']: return None
 try: detail=json.loads(r['detail']) if r['detail'] else {}
 except (TypeError,ValueError): detail={}
 if not isinstance(detail,dict): detail={'detail':detail}
 body=dict(detail,target=r['target']) if r['target'] else dict(detail)
 if r['via']: body['via']=r['via']
 model=''; computer=r['computer']
 if op in FR_SAVE_OPS and r['outcome']=='ok':
  facts=_fr_save_facts(c,r['project'],detail.get('revision'))
  model=facts.get('model',''); computer=computer or facts.get('device','')
  if facts.get('summary'): body['summary']=facts['summary']
  if facts.get('device'): body['device']=facts['device']
 task=''
 for v in (detail.get('task_id'),r['target']):
  if isinstance(v,str) and v:
   task=_fr_board_task_of(c,cache,v)
   if task: break
 session=r['session']
 if session:
  if task: c.execute('INSERT INTO flight_sessions(session,task,at) VALUES(?,?,?) ON CONFLICT(session) DO UPDATE SET task=excluded.task,at=excluded.at',(session,task,r['at']))
  else:
   x=c.execute('SELECT task FROM flight_sessions WHERE session=?',(session,)).fetchone()
   task=x[0] if x else ''
 kind='refused' if r['outcome']!='ok' else ('read' if r['kind']=='read' else 'change')
 return dict(body=body,at=r['at'],source='audit',kind=kind,op=op,outcome=r['outcome'],project=r['project'],task=task,session=session,agent=r['agent'],
  model=model,computer=computer,key=key,key_label=r['key_label'],person=r['person'],user=r['user'],ref=f"audit:{r['id']}")
def _fr_board_agent(c,assignee):
 if not assignee: return {}
 try: r=c.execute('SELECT target,agent,model FROM board_agents WHERE id=?',(assignee,)).fetchone()
 except Exception: r=None
 if r: return dict(computer=r['target'],agent=r['agent'],model=r['model'])
 a,_,t=assignee.partition('@')   # an "any computer" entry: any:agent@target
 return dict(agent=a.replace('any:',''),computer=t)
def _fr_from_board(c,e,tasks):
 t=tasks.get(e['task'])
 if t is None:
  t=c.execute('SELECT id,project,title,assignee,status FROM board_tasks WHERE id=?',(e['task'],)).fetchone()
  t=dict(t) if t else {}; tasks[e['task']]=t
 who=_fr_board_agent(c,t.get('assignee',''))
 return dict(body=dict(text=e['text'],title=t.get('title',''),status=t.get('status',''),assignee=t.get('assignee','')),at=e['at'],source='board',kind='board',
  op='board_event',outcome='ok',project=t.get('project',''),task=e['task'],agent=who.get('agent',''),model=who.get('model',''),computer=who.get('computer',''),
  ref=f"board:{e['id']}")
def _fr_key_facts(c,device):
 try:
  from hubstore.audit_trail import _at_who
  return _at_who(c,device)
 except Exception: return {}
def _fr_status(c,now,first):
 """Agents now: one entry each time an agent's state or task changes. The first look only notes what is there."""
 out=[]
 for r in c.execute('SELECT device,agent,session,project,folder,state,task,updated FROM agent_status').fetchall():
  th=hashlib.sha256((r['task'] or '').encode('utf-8')).hexdigest()[:16]
  seen=c.execute('SELECT state,task_hash FROM flight_seen WHERE device=? AND agent=? AND session=?',(r['device'],r['agent'],r['session'])).fetchone()
  if seen and seen['state']==r['state'] and seen['task_hash']==th: continue
  c.execute('INSERT INTO flight_seen(device,agent,session,state,task_hash,updated) VALUES(?,?,?,?,?,?) ON CONFLICT(device,agent,session) DO UPDATE SET '
   'state=excluded.state,task_hash=excluded.task_hash,updated=excluded.updated',(r['device'],r['agent'],r['session'],r['state'],th,r['updated']))
  if first: continue
  who=_fr_key_facts(c,r['device'])
  x=c.execute('SELECT task FROM flight_sessions WHERE session=?',(r['session'],)).fetchone() if r['session'] else None
  out.append(dict(body=dict(state=r['state'],task=r['task'],folder=r['folder']),at=r['updated'] or now,source='status',kind='status',op='agent_status',
   outcome='ok',project=r['project'],task=x[0] if x else '',session=r['session'],agent=r['agent'],computer=who.get('computer',''),key=r['device'],
   key_label=who.get('key_label',''),person=who.get('person',''),user=who.get('user',''),ref='status'))
 return out
def _fr_results(c,since,now,s):
 out=[]; newest=since
 for r in c.execute('SELECT device,agent,session,project,text,at FROM agent_results WHERE at>? AND at<=? ORDER BY at LIMIT ?',(since,now,FR_BUDGET)).fetchall():
  newest=max(newest,r['at'])
  if not s['results']: continue
  who=_fr_key_facts(c,r['device'])
  x=c.execute('SELECT task FROM flight_sessions WHERE session=?',(r['session'],)).fetchone() if r['session'] else None
  out.append(dict(body=dict(result=_cut(r['text'] or '',2000)),at=r['at'],source='result',kind='result',op='agent_result',outcome='ok',project=r['project'],
   task=x[0] if x else '',session=r['session'],agent=r['agent'],computer=who.get('computer',''),key=r['device'],key_label=who.get('key_label',''),
   person=who.get('person',''),user=who.get('user',''),ref='result'))
 return out,newest

def flight_recorder_tick(now=None):
 """Background (hubweb/maintenance._audit): record what agents did since the last look, and prune once an hour. Returns how many were added."""
 now=time.time() if now is None else now
 added=0
 with _FR_LOCK, connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_fr_settings(c); cur=_fr_meta(c,FR_CURSOR,{})
  first='audit' not in cur
  settle=now-FR_SETTLE
  if first:   # read the trail and the board as far back as the kept days, oldest first
   since=now-s['keep_days']*86400
   r=c.execute('SELECT MIN(id) FROM audit_trail WHERE at>=?',(since,)).fetchone()
   cur['audit']=(r[0]-1) if r and r[0] else (c.execute('SELECT COALESCE(MAX(id),0) FROM audit_trail').fetchone()[0])
   try:
    r=c.execute('SELECT MIN(id) FROM board_events WHERE at>=?',(since,)).fetchone()
    cur['board']=(r[0]-1) if r and r[0] else (c.execute('SELECT COALESCE(MAX(id),0) FROM board_events').fetchone()[0])
   except Exception: cur['board']=0
   cur['results']=now
  rows=[]
  audit=c.execute('SELECT * FROM audit_trail WHERE id>? AND at<=? ORDER BY id LIMIT ?',(cur['audit'],settle,FR_BUDGET)).fetchall()
  cache={}
  for r in audit:
   cur['audit']=r['id']
   if s['on']:
    x=_fr_from_audit(c,r,s,cache)
    if x: rows.append(x)
  try: board=c.execute('SELECT id,task,at,text FROM board_events WHERE id>? AND at<=? ORDER BY id LIMIT ?',(cur.get('board',0),settle,FR_BUDGET)).fetchall()
  except Exception: board=[]
  tasks={}
  for e in board:
   cur['board']=e['id']
   if s['on']: rows.append(_fr_from_board(c,e,tasks))
  status=_fr_status(c,now,first or not s['on'])
  results,cur['results']=_fr_results(c,float(cur.get('results',now)),settle,s)
  if s['on']: rows+=status+results
  for x in rows:
   body=x.pop('body'); _fr_insert(c,body,**x); added+=1
  _fr_meta_set(c,FR_CURSOR,cur)
 if now-_FR_LAST[0]>=FR_PRUNE_EVERY:
  _FR_LAST[0]=now
  flight_prune(now)
 return added

def flight_prune(now=None):
 """Remove entries older than the kept days, oldest first, stopping at the oldest one a legal hold covers. Returns how many went."""
 now=time.time() if now is None else now
 with _FR_LOCK, connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_fr_settings(c)
  cut=c.execute('SELECT MAX(id) FROM flight_records WHERE at<?',(now-s['keep_days']*86400,)).fetchone()[0] or 0
  if cut and c.execute('SELECT 1 FROM legal_holds WHERE ended IS NULL LIMIT 1').fetchone():
   held=c.execute(f'SELECT MIN(id) FROM flight_records WHERE id<=? AND (project IN {HELD_PROJECTS} OR user IN {HELD_USERS} OR key IN {HELD_KEYS})',(cut,)).fetchone()[0]
   if held: cut=held-1
  if cut<=0: return 0
  last=c.execute('SELECT id,hash FROM flight_records WHERE id<=? ORDER BY id DESC LIMIT 1',(cut,)).fetchone()
  if not last: return 0
  n=c.execute('DELETE FROM flight_records WHERE id<=?',(cut,)).rowcount
  _fr_meta_set(c,FR_ANCHOR,dict(id=last['id'],hash=last['hash'],at=now))
  c.execute('DELETE FROM flight_sessions WHERE at<?',(now-s['keep_days']*86400,))
  return n

# ---- the portal ----------------------------------------------------------------------------------------------------------------------------
def _fr_filters(agent='',project='',task='',session='',computer='',key='',user='',kind='',since=None,until=None,q=''):
 where=[]; args=[]
 for col,v in (('agent',agent),('project',project),('task',task),('session',session),('computer',computer),('key',key),('user',user)):
  if v:
   if not isinstance(v,str) or len(v)>200: raise ValueError(f'{col} is a name or id')
   where.append(f'{col}=?'); args.append(v)
 if kind:
  if kind not in FR_KINDS: raise ValueError('kind is one of '+', '.join(FR_KINDS))
  where.append('kind=?'); args.append(kind)
 for name,v,op in (('since',since,'>='),('until',until,'<=')):
  if v is not None:
   if isinstance(v,bool) or not isinstance(v,(int,float)): raise ValueError(f'{name} is a time')
   where.append(f'at{op}?'); args.append(float(v))
 if q:
  if not isinstance(q,str) or len(q)>100: raise ValueError('q is a few words')
  where.append("(op LIKE ? OR agent LIKE ? OR computer LIKE ? OR key_label LIKE ? OR model LIKE ?)"); args+=[f'%{q}%']*5
 return where,args
def _fr_view(c,r,held):
 body=_fr_open(c,r['body'],r['body_hash'])
 try: b=json.loads(body) if body else {}
 except (TypeError,ValueError): b={}
 return dict(id=r['id'],at=r['at'],source=r['source'],kind=r['kind'],op=r['op'],outcome=r['outcome'],project=r['project'] or None,task=r['task'] or None,
  session=r['session'] or None,agent=r['agent'] or None,model=r['model'] or None,computer=r['computer'] or None,key=r['key'] or None,
  key_label=r['key_label'] or None,person=r['person'] or None,detail=b if body is not None else None,opens=body is not None,
  encrypted=_fr_how(r['body']),held=held(r),hash=r['hash'],prev=r['prev'])
def _fr_held_check(c):
 if not c.execute('SELECT 1 FROM legal_holds WHERE ended IS NULL LIMIT 1').fetchone(): return lambda r: False
 projects={x[0] for x in c.execute(f'SELECT id FROM projects WHERE id IN {HELD_PROJECTS}')}
 users={x[0] for x in c.execute(f'SELECT id FROM users WHERE id IN {HELD_USERS}')}
 keys={x[0] for x in c.execute(f'SELECT * FROM {HELD_KEYS} AS hk')}
 return lambda r: bool((r['project'] and r['project'] in projects) or (r['user'] and r['user'] in users) or (r['key'] and r['key'] in keys))
def _fr_query(c,where,args,before_id=None,limit=100,order='DESC'):
 if before_id is not None:
  if isinstance(before_id,bool) or not isinstance(before_id,int): raise ValueError('before_id is an entry id')
  where=where+['id<?']; args=args+[before_id]
 sql='SELECT * FROM flight_records'+(' WHERE '+' AND '.join(where) if where else '')+f' ORDER BY id {order} LIMIT ?'
 return c.execute(sql,tuple(args)+(limit,)).fetchall()

def flight_settings():
 """Admin (portal): the recorder's settings, how many entries it keeps and from when, how they are encrypted, the newest entry's hash and the
 agents, computers and projects seen in the last 30 days (for the filters)."""
 now=time.time()
 with connect() as c:
  s=_fr_settings(c)
  n=c.execute('SELECT COUNT(*),MIN(at),MAX(at) FROM flight_records').fetchone()
  head=c.execute('SELECT id,hash,at FROM flight_records ORDER BY id DESC LIMIT 1').fetchone()
  how={}
  for (b,) in c.execute('SELECT body FROM flight_records ORDER BY id DESC LIMIT 200'): k=_fr_how(b); how[k]=how.get(k,0)+1
  recent=now-30*86400
  facet=lambda col: [r[0] for r in c.execute(f"SELECT {col},COUNT(*) AS n FROM flight_records WHERE at>=? AND {col}<>'' GROUP BY {col} ORDER BY n DESC LIMIT 50",(recent,))]
  held=0
  if c.execute('SELECT 1 FROM legal_holds WHERE ended IS NULL LIMIT 1').fetchone():
   held=c.execute(f'SELECT COUNT(*) FROM flight_records WHERE project IN {HELD_PROJECTS} OR user IN {HELD_USERS} OR key IN {HELD_KEYS}').fetchone()[0]
  try:
   from hubstore.atrest import atrest_on
   atrest=atrest_on(c)
  except Exception: atrest=False
  return dict(s,count=n[0],oldest=n[1],newest=n[2],head=dict(id=head['id'],hash=head['hash'],at=head['at']) if head else None,
   anchor=_fr_meta(c,FR_ANCHOR,{}) or None,encrypted_recent=how,encryption='data key (encryption at rest)' if atrest else 'seal key (web token)',
   held=held,agents=facet('agent'),computers=facet('computer'),projects=facet('project'),keep_range=list(FR_KEEP),multi=_fr_multi(c))
def flight_settings_set(on: bool | None=None,keep_days: int | None=None,reads: bool | None=None,results: bool | None=None):
 """Owner (portal): turn the recorder on or off, how many days entries are kept (30 to 3650; a legal hold keeps its entries longer), whether
 agents' reads are recorded (only where the audit trail records reads) and whether agents' reported results are kept."""
 with _FR_LOCK, connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_fr_settings(c)
  for name,v in (('on',on),('reads',reads),('results',results)):
   if v is not None:
    if not isinstance(v,bool): raise ValueError(f'{name} is true or false')
    s[name]=v
  if keep_days is not None: s['keep_days']=_fr_int(keep_days,*FR_KEEP,'keep_days')
  _fr_meta_set(c,FR_META,s)
 return flight_settings()
def flight_list(agent: str='',project: str='',task: str='',session: str='',computer: str='',key: str='',kind: str='',since: float | None=None,
                until: float | None=None,q: str='',before_id: int | None=None,limit: int=100):
 """Admin (portal): the timeline, newest first, filtered by agent, project, board task, session, computer, key, kind (change, read, refused,
 board, status, result) and time; q matches the operation, agent, computer, key name or model. Page back with before_id (the last id shown).
 Each entry: who and when, what was done (opened from its encryption), whether a legal hold covers it and its chain hash."""
 limit=_fr_int(limit,1,FR_LIST_MAX,'limit')
 where,args=_fr_filters(agent,project,task,session,computer,key,'',kind,since,until,q)
 with connect() as c:
  held=_fr_held_check(c)
  rows=[_fr_view(c,r,held) for r in _fr_query(c,where,args,before_id,limit)]
  names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
 for r in rows: r['project_name']=names.get(r['project'],r['project']) if r['project'] else None
 return dict(entries=rows,more=len(rows)==limit,before_id=rows[-1]['id'] if rows else None)
def flight_verify():
 """Admin (portal): check the whole chain from the anchor, and that every entry's body still opens to its hash. ok, how many were checked,
 how many bodies do not open (a replaced web token or a key from another hub: the chain still holds), the newest entry's id and hash, and the
 first entry where the chain breaks, if any."""
 with connect() as c:
  anchor=_fr_meta(c,FR_ANCHOR,{})
  prev=str(anchor.get('hash','')); expect=int(anchor.get('id',0))+1
  checked=0; closed=0; last=None; after=0
  while True:
   rows=c.execute('SELECT * FROM flight_records WHERE id>? ORDER BY id LIMIT 5000',(after,)).fetchall()
   if not rows: break
   for r in rows:
    problem=None
    if r['id']!=expect: problem=f'entry {expect} is missing'
    elif r['prev']!=prev: problem='it does not follow the entry before it (an entry was removed or changed)'
    elif _fr_hash(prev,r)!=r['hash']: problem='its own fields were changed after it was recorded'
    if problem: return dict(ok=False,checked=checked,unopened=closed,problem=dict(id=r['id'],why=problem),anchor=anchor or None,
     head=dict(id=last['id'],hash=last['hash'],at=last['at']) if last else None)
    if r['body'] and _fr_open(c,r['body'],r['body_hash']) is None: closed+=1
    prev=r['hash']; expect=r['id']+1; last=r; checked+=1; after=r['id']
  return dict(ok=True,checked=checked,unopened=closed,anchor=anchor or None,head=dict(id=last['id'],hash=last['hash'],at=last['at']) if last else None)
EXPORT_COLS=('id','at','when','source','kind','op','outcome','project','task','session','agent','model','computer','key','key_label','person','held','detail','prev','hash')
def _fr_export_text(rows,fmt,head):
 if fmt=='json': return json.dumps(dict(head,entries=rows),indent=1,ensure_ascii=False,default=str)
 buf=io.StringIO(); w=csv.writer(buf)
 w.writerow(EXPORT_COLS)
 for r in rows: w.writerow([json.dumps(r.get(k),ensure_ascii=False,sort_keys=True) if k=='detail' else ('' if r.get(k) is None else r.get(k)) for k in EXPORT_COLS])
 return buf.getvalue()
def flight_export(fmt: str='json',agent: str='',project: str='',task: str='',session: str='',computer: str='',key: str='',kind: str='',
                  since: float | None=None,until: float | None=None,q: str='',case: str=''):
 """Admin (portal): the entries that match, oldest first, as evidence (json or csv): each entry opened, with its chain hashes, plus the chain
 check, the newest hash and the SHA-256 of the file itself. case: one detection case's entries (its key in its time, widened an hour each side).
 The export itself is recorded in the audit trail."""
 if fmt not in ('json','csv'): raise ValueError('fmt is json or csv')
 if case:
  win=_fr_case_window(case); key=win['key']; since=win['since']; until=win['until']
 where,args=_fr_filters(agent,project,task,session,computer,key,'',kind,since,until,q)
 with connect() as c:
  held=_fr_held_check(c)
  rows=[_fr_view(c,r,held) for r in _fr_query(c,where,args,None,FR_EXPORT_MAX+1,'ASC')]
 cut=len(rows)>FR_EXPORT_MAX; rows=rows[:FR_EXPORT_MAX]
 for r in rows: r['when']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(r['at']))
 check=flight_verify()
 head=dict(made=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),filters={k:v for k,v in dict(agent=agent,project=project,task=task,session=session,
  computer=computer,key=key,kind=kind,since=since,until=until,q=q,case=case).items() if v not in ('',None)},count=len(rows),cut=cut,
  chain=dict(ok=check['ok'],checked=check['checked'],head=check.get('head'),problem=check.get('problem')),
  how='Each entry hash is SHA-256 of the previous hash, a newline and the JSON array [id, at, source, kind, op, outcome, project, task, session, agent, model, computer, key, key_label, person, user, ref, body_hash]; body_hash is SHA-256 of the entry\'s body as stored before encryption.')
 text=_fr_export_text(rows,fmt,head)
 name=f"flight-recorder-{case or 'entries'}-{time.strftime('%Y%m%d-%H%M%S',time.gmtime())}.{fmt}"
 return dict(name=name,format=fmt,count=len(rows),cut=cut,sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),text=text)
def _fr_case_window(case):
 if not isinstance(case,str) or not case: raise ValueError('case is a detection case id')
 with connect() as c:
  try: r=c.execute('SELECT key,first_at,last_at FROM detection_cases WHERE id=?',(case,)).fetchone()
  except Exception: r=None
 if not r: raise KeyError('No such case')
 if not r['key']: raise ValueError('This case names no key (only an address), so the recorder has nothing to match it with')
 return dict(key=r['key'],since=float(r['first_at'])-FR_CASE_PAD,until=float(r['last_at'])+FR_CASE_PAD)
def flight_case(id: str,limit: int=200):
 """Admin (portal): what the agents behind a detection case's key did around it (from an hour before its first match to an hour after its
 last), newest first, so the case can be read next to its record."""
 limit=_fr_int(limit,1,FR_LIST_MAX,'limit')
 win=_fr_case_window(id)
 out=flight_list(key=win['key'],since=win['since'],until=win['until'],limit=limit)
 return dict(out,case=id,key=win['key'],since=win['since'],until=win['until'])

# ---- a person's own page ------------------------------------------------------------------------------------------------------------------
def flight_mine(user,before_id=None,limit=100):
 """A person's own agents' entries (the calls, saves, states and results of their keys), newest first."""
 limit=_fr_int(limit,1,FR_LIST_MAX,'limit')
 with connect() as c:
  held=_fr_held_check(c)
  rows=[_fr_view(c,r,held) for r in _fr_query(c,['user=?'],[user],before_id,limit)]
  names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
 for r in rows: r.pop('key',None); r['project_name']=names.get(r['project'],r['project']) if r['project'] else None
 return dict(entries=rows,more=len(rows)==limit,before_id=rows[-1]['id'] if rows else None)

# ---- exports of a project or a person (hubstore/data_rules.py) ---------------------------------------------------------------------------
def flight_rows_for(c,project='',user=''):
 """Opened entries of one project or one person, newest first, for their data export."""
 col,v=('project',project) if project else ('user',user)
 held=_fr_held_check(c)
 return [_fr_view(c,r,held) for r in c.execute(f'SELECT * FROM flight_records WHERE {col}=? ORDER BY id DESC LIMIT ?',(v,FR_EXPORT_MAX)).fetchall()]
