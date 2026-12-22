"""Support bundles (hub 1.182.0; P2 SUPPORT of the ranked proposals, docs/orchestration-roadmap.md; docs/support-bundles.md).

For a bug report, an owner makes a redacted incident bundle from what the hub already keeps: the hub's own version and storage, the client
versions and agents of the computers (worker versions), the flight recorder's timeline, the deployment gate (deploy status) and the Work
Log of one board task. The bundle is built in two steps on the hub itself:

- support_bundle_preview gathers every section, redacted, and shows each one with what it holds; nothing leaves the hub.
- support_bundle_export writes only the sections the owner keeps, as one JSON text to download. The hub never sends it anywhere: sharing it
  is always the owner's own act, outside the hub.

Redaction: secrets by the hub's shared patterns (hubstore/redact.py), then private paths (home folders, user folders), email addresses, IP
addresses, and every name that points at this hub's people and machines (computer hostnames and key labels, people, project names and ids)
become placeholders such as "computer 1" and "project A". Sections that can hold prompts, file contents or log text (flight recorder
bodies, deploy log lines, the task's own text and outputs) are off by default, and redacted the same way when an owner turns one on. New
table only; plain SQL."""
import hashlib, json, platform, re, secrets, time
from hubstore.db import connect, PG
from hubstore.formats import _cut
from hubstore.redact import redact

SB_FORMAT='aihub-support-bundle'; SB_SCHEMA=1
SB_HOURS=(1,24*14); SB_FLIGHT=300; SB_KEEP_HOURS=24; SB_TEXT=600
SECTIONS=(
 ('hub','The hub',True,'Hub version, Python version, storage kind and operating system family.'),
 ('workers','Worker versions',True,'Each computer\'s client version and the agents it reports, named computer 1, 2 and so on.'),
 ('flight','Flight recorder timeline',True,'When, what kind, which operation, its outcome, agent and model: no bodies, keys, people or sessions.'),
 ('flight_bodies','Flight recorder details',False,'What each entry did (its body), redacted. Can hold prompts and file names.'),
 ('deploy','Deployment gate',True,'The project\'s deploy state per home computer: steps, failed step and revisions.'),
 ('deploy_log','Deploy log lines',False,'The end of the last deploy log and its errors, redacted. Can hold paths and command output.'),
 ('work_log','Work Log of the task',True,'Outcome, attempts (stage, agent, model, how long, status) and the kinds of events, with times.'),
 ('work_text','Task text and outputs',False,'The task\'s title, event texts, replies and output tails, redacted. Can hold prompts and file contents.'),
)
SECTION_IDS=tuple(s[0] for s in SECTIONS)
PATHS=re.compile(r'(?i)(?:[a-z]:\\(?:users|documents and settings)\\[^\\\s"\']+|/(?:home|users)/[^/\s"\']+|/root\b|/var/folders/[^\s"\']+|~/)[^\s"\',;)\]]*')
EMAIL=re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
IPV4=re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS sb_bundles(id TEXT PRIMARY KEY,created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',project TEXT NOT NULL DEFAULT '',
  task TEXT NOT NULL DEFAULT '',hours INTEGER NOT NULL,sections TEXT NOT NULL,exported INTEGER NOT NULL DEFAULT 0,last_export REAL,kept TEXT NOT NULL DEFAULT '');
 ''')

class _Scrub:
 """Replaces this hub's names with placeholders, the same name always with the same placeholder."""
 def __init__(self,c):
  self.map={}
  comps=[]
  for r in c.execute('SELECT id,label,info FROM tokens'):
   try: info=json.loads(r['info'] or '{}')
   except ValueError: info={}
   comps.append((r['id'],r['label'] or '',str(info.get('hostname') or '')))
  n=0
  for kid,label,host in comps:
   names=[x for x in (host,label) if x and len(x)>=4]
   if not names: continue
   tag=self.map.get(host) or self.map.get(label)
   if not tag: n+=1; tag=f'computer {n}'
   for x in names+[kid]: self.map.setdefault(x,tag)
  for i,r in enumerate(c.execute('SELECT id,name FROM projects ORDER BY id')):
   tag='project '+_letters(i)
   for x in (r['id'],r['name']):
    if x and len(x)>=4: self.map.setdefault(x,tag)
  for i,r in enumerate(c.execute('SELECT id,name FROM users ORDER BY id')):
   for x in (r['id'],r['name']):
    if x and len(x)>=4: self.map.setdefault(x,f'person {i+1}')
  self.order=sorted(self.map,key=len,reverse=True)
  self.rx=re.compile('|'.join(re.escape(x) for x in self.order)) if self.order else None
 def __call__(self,v,limit=SB_TEXT):
  if v is None: return None
  if isinstance(v,(int,float,bool)): return v
  if isinstance(v,(list,tuple)): return [self(x,limit) for x in v]
  if isinstance(v,dict): return {str(self(k,200)):self(x,limit) for k,x in v.items()}
  t=redact(str(v))
  if self.rx: t=self.rx.sub(lambda m:self.map[m.group(0)],t)
  t=PATHS.sub('<private path>',t); t=EMAIL.sub('<email>',t); t=IPV4.sub('<address>',t)
  return _cut(t,limit)
def _letters(i):
 s=''
 i+=1
 while i: i,r=divmod(i-1,26); s=chr(65+r)+s
 return s

def _hub_version():
 try:
  import server
  return getattr(server,'VERSION','')
 except Exception: return ''

def _gather(project_id,task_id,hours):
 now=time.time(); since=now-hours*3600; out={}
 with connect() as c:
  s=_Scrub(c)
  if project_id and not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('unknown project')
  if task_id:
   t=c.execute('SELECT project FROM board_tasks WHERE id=?',(task_id,)).fetchone()
   if not t: raise ValueError('No such board task')
   project_id=project_id or t['project']
  out['hub']=dict(version=_hub_version(),python=platform.python_version(),storage='PostgreSQL' if PG else 'SQLite',system=platform.system(),
                  window_hours=hours,made=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(now)))
  workers=[]
  for r in c.execute('SELECT id,label,info,last_seen FROM tokens WHERE last_seen IS NOT NULL ORDER BY last_seen DESC LIMIT 50'):
   try: info=json.loads(r['info'] or '{}')
   except ValueError: info={}
   if not info.get('client'): continue
   workers.append(dict(computer=s(r['label'] or r['id'],60),client=s(info.get('client'),40),agents=sorted({a.split(':')[0] for a in str(info.get('agents') or '').split(',') if a}),
                       seen_hours_ago=round((now-(r['last_seen'] or now))/3600,1)))
  out['workers']=workers
  q='SELECT * FROM flight_records WHERE at>=?'; args=[since]
  if task_id: q+=' AND task=?'; args.append(task_id)
  elif project_id: q+=' AND project=?'; args.append(project_id)
  q+=' ORDER BY id DESC LIMIT ?'; args.append(SB_FLIGHT)
  flight=[]; bodies=[]
  try:
   from hubstore.flight_recorder import _fr_open
   for r in c.execute(q,args).fetchall():
    flight.append(dict(at=round(r['at']),source=r['source'],kind=r['kind'],op=r['op'],outcome=s(r['outcome'],120),agent=s(r['agent'],60),model=s(r['model'],60),
                       computer=s(r['computer'],60) if r['computer'] else ''))
    body=_fr_open(c,r['body'],r['body_hash'])
    if body: bodies.append(dict(at=round(r['at']),op=r['op'],detail=s(body,SB_TEXT)))
  except Exception: pass
  out['flight']=flight; out['flight_bodies']=bodies
 deploy=None; dlog=None
 if project_id:
  try:
   from hubstore.deploys import deploy_status
   d=deploy_status(project_id)
   deploy=dict(state=d['state'],revision=d.get('revision'),homes=[dict(home=s(h.get('label'),60),state=h.get('state'),live_revision=h.get('live_revision'),
                pulled_revision=h.get('pulled_revision'),failed_step=s(h.get('failed_step'),200),steps=[dict(step=x.get('step'),state=x.get('state')) for x in h.get('steps') or []])
                for h in d.get('homes') or []])
   dlog=[dict(home=s(h.get('label'),60),errors=s(h.get('errors') or [],300),log_tail=s(h.get('log_tail') or [],300)) for h in d.get('homes') or [] if h.get('log_tail') or h.get('errors')]
  except Exception as e: deploy=dict(state='unknown',why=s(str(e),200))
 out['deploy']=deploy; out['deploy_log']=dlog
 wl=None; wt=None
 if task_id:
  from hubstore.work_log import work_log_task
  w=work_log_task('web',task_id)
  wl=dict(kind=w['kind'],status=w['status'],outcome=dict(state=(w.get('outcome') or {}).get('state'),label=(w.get('outcome') or {}).get('label')),
          attempts=[dict(stage=a.get('stage'),agent=s(a.get('agent'),80),model=s(a.get('model'),60),provider=a.get('provider'),seconds=a.get('seconds'),status=a.get('status'),
                         revisions=[r.get('revision') for r in a.get('revisions') or []]) for a in w.get('attempts') or []],
          events=[dict(at=round(e['at']) if e.get('at') else None,kind=e.get('kind')) for e in w.get('events') or []],
          deploys=[dict(state=d.get('state'),revision=d.get('revision')) for d in w.get('deploys') or []])
  wt=dict(title=s(w.get('title'),200),events=[s(e.get('text'),300) for e in w.get('events') or []],
          replies=[s(a.get('reply'),SB_TEXT) for a in w.get('attempts') or []],output_tails=[s(a.get('output_tail'),SB_TEXT) for a in w.get('attempts') or []])
 out['work_log']=wl; out['work_text']=wt
 return out,project_id

def _describe(sid,val):
 if val is None: return 'nothing for this bundle'
 if isinstance(val,list): return f'{len(val)} entr{"y" if len(val)==1 else "ies"}'
 if sid=='work_log': return f"{len(val['attempts'])} attempt(s), {len(val['events'])} event(s)"
 if sid=='deploy': return f"state {val.get('state')}, {len(val.get('homes') or [])} home computer(s)"
 return 'present'

def support_bundle_preview(project_id: str='',task_id: str='',hours: int=24,by: str='web'):
 """Admin: gather a redacted incident bundle for a bug report (hub, worker versions, flight recorder, deployment gate, a board task's Work
 Log) for the last `hours` (1 to 336), without exporting it. Each section shows what it holds and whether it is in the bundle by default;
 sections that can hold prompts, file contents or log text are off by default. Nothing leaves the hub."""
 if not isinstance(hours,int) or isinstance(hours,bool) or not SB_HOURS[0]<=hours<=SB_HOURS[1]: raise ValueError('hours is 1 to 336')
 data,pid=_gather(project_id,task_id,hours)
 bid='sb_'+secrets.token_hex(6); now=time.time()
 with connect() as c:
  c.execute('DELETE FROM sb_bundles WHERE created<?',(now-SB_KEEP_HOURS*3600,))
  c.execute('INSERT INTO sb_bundles(id,created,by,project,task,hours,sections) VALUES(?,?,?,?,?,?,?)',
            (bid,now,str(by)[:80],pid or '',task_id,hours,json.dumps(data,default=str)))
 secs=[dict(id=sid,title=title,about=about,default=default,holds=_describe(sid,data.get(sid)),empty=not data.get(sid),
            preview=_cut(json.dumps(data.get(sid),default=str,indent=1),3000)) for sid,title,default,about in SECTIONS]
 return dict(id=bid,sections=secs,default=[s['id'] for s in secs if s['default'] and not s['empty']],expires_hours=SB_KEEP_HOURS,
             note='Nothing has left the hub. Remove any section you do not want, then export: the hub gives you the file and never sends it.')

def support_bundle_export(id: str,sections: list | None=None,by: str='web'):
 """Admin: the bundle as one JSON text to download, with only the sections named (default: those on by default). The hub sends it nowhere;
 sharing it is up to you. Each export is recorded with the sections it kept."""
 if sections is None: keep=[s[0] for s in SECTIONS if s[2]]
 else:
  if not isinstance(sections,list) or not all(isinstance(x,str) for x in sections): raise ValueError('sections is a list of section ids')
  bad=[x for x in sections if x not in SECTION_IDS]
  if bad: raise ValueError('Unknown section: '+bad[0]+' (sections are '+', '.join(SECTION_IDS)+')')
  keep=[x for x in SECTION_IDS if x in sections]
 with connect() as c:
  r=c.execute('SELECT * FROM sb_bundles WHERE id=?',(id,)).fetchone()
  if not r or r['created']<time.time()-SB_KEEP_HOURS*3600: raise ValueError('No such bundle preview (they are kept for a day): preview again')
  data=json.loads(r['sections'])
  doc=dict(format=SB_FORMAT,schema=SB_SCHEMA,sections={k:data.get(k) for k in keep if data.get(k) is not None},
           left_out=[k for k in SECTION_IDS if k not in keep],task_given=bool(r['task']),project_given=bool(r['project']))
  doc['sha256']=hashlib.sha256(json.dumps(doc,sort_keys=True,default=str).encode()).hexdigest()
  c.execute('UPDATE sb_bundles SET exported=exported+1,last_export=?,kept=? WHERE id=?',(time.time(),json.dumps(keep),id))
 text=json.dumps(doc,indent=1,default=str)
 return dict(text=text,name='aihub-support-'+time.strftime('%Y%m%d-%H%M%S',time.gmtime())+'.json',sha256=doc['sha256'],sections=keep,size=len(text),
             note='Read it before you share it. The hub has not sent it anywhere.')

def support_bundles():
 """Admin: bundle previews of the last day, newest first, with how often each was exported and which sections it kept."""
 with connect() as c:
  rows=c.execute('SELECT id,created,by,project,task,hours,exported,last_export,kept FROM sb_bundles ORDER BY created DESC LIMIT 50').fetchall()
 return dict(bundles=[dict(r,kept=json.loads(r['kept']) if r['kept'] else []) for r in rows])
