"""Undo on a computer, the hub's side (hub 1.266.0, client aihub-1.98.0; docs/undo-on-a-computer.md, client/aihubclient/undo.py).

Before an agent works in a project's folder, that computer keeps a copy of the moment, for itself: no file, no name of one and no name of a folder comes to
the hub. A computer says (undo_report) that it does, for which projects, at which times, how many files and how much space; a folder is an id there.

A person may ask it for something (local_undo_asks): switch keeping on or off, delete what was kept, or bring a moment back, beside the project's folder or
in place. A request travels as a task of the kind `undo` whose name is the request's id; the computer asks for the rest (undo_request) and refuses everything
when its own agent.json says "undo_remote": false. In place takes two: `count`, which the computer answers with how many files would change and a mark of
exactly that, and `place` with a yes, which carries the mark. The computer counts again and does nothing when the mark is another one by then.

Who: owners, for any computer; a person for their own (hubweb/local_undo_ops.py). Never an agent's or a computer's key: the only way to ask is a signed-in
person. One request at a time a computer. A computer that is off finds it when it is back, within LU_WAIT; bringing back in place only within LU_YES of the
yes, so nothing is written over days later. Requests are kept LU_KEEP days."""
import json, re, secrets, time
from hubstore.access import _readable
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _key_person, _label, _multi_user
from hubstore.policy import Forbidden
from hubstore.tasks import REPORTED, _queue

LU_KEEP=30          # days a request stays in the list
LU_WAIT=7*86400     # seconds a request waits for a computer that is off
LU_YES=3600         # seconds a count, and a yes to it, count
LU_ON=120           # seconds since a computer's last request in which it counts as on
LU_FOLDERS=40; LU_MOMENTS=60; LU_ASKS=10
LU_HOW=('on','off','clear','count','beside','place'); LU_ID=re.compile(r'[0-9a-f]{12}'); LU_MARK=re.compile(r'[0-9a-f]{16}')
LU_NUMBERS=('change','back','way','new','extra','cannot','before')
LU_REFUSES='This computer takes no undo requests: its agent.json says "undo_remote": false'

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS local_undo(device TEXT PRIMARY KEY,data TEXT NOT NULL,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS local_undo_folders(device TEXT NOT NULL,folder TEXT NOT NULL,project TEXT NOT NULL,moments TEXT NOT NULL,PRIMARY KEY(device,folder));
 CREATE INDEX IF NOT EXISTS local_undo_folders_project ON local_undo_folders(project);
 CREATE TABLE IF NOT EXISTS local_undo_asks(id TEXT PRIMARY KEY,device TEXT NOT NULL,folder TEXT NOT NULL,project TEXT NOT NULL,moment INTEGER NOT NULL,moment_at REAL NOT NULL,how TEXT NOT NULL,
  mark TEXT NOT NULL,task TEXT NOT NULL,state TEXT NOT NULL,note TEXT NOT NULL,result TEXT NOT NULL,by_name TEXT NOT NULL,made REAL NOT NULL,done REAL);
 CREATE INDEX IF NOT EXISTS local_undo_asks_device ON local_undo_asks(device,made);
 ''')

def _lu_may(c,device):
 """Which projects a computer's key may read, asked of each: what it says of another one is not written down, nor shown any more, by name least of all."""
 mine=_readable(c,device)
 return lambda project: mine is None or project in mine

# ---- what a computer says -----------------------------------------------------------------------------------------------------------------------
def _lu_number(v,most,least=0):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not least<=v<=most: raise ValueError('A number in the report is out of range')
 return v
def _lu_folders(rows):
 out={}
 if not isinstance(rows,list): raise ValueError('folders is a list')
 for f in rows[:LU_FOLDERS]:
  if not isinstance(f,dict) or not isinstance(f.get('id'),str) or not LU_ID.fullmatch(f['id']) or not isinstance(f.get('project'),str) or not isinstance(f.get('moments'),list): raise ValueError('A folder is {id, project, moments}')
  ms=[]
  for m in f['moments'][:LU_MOMENTS]:
   if not isinstance(m,dict): raise ValueError('A moment is {n, at, seen, files, bytes, whole}')
   ms.append(dict(n=int(_lu_number(m.get('n'),1e12,1)),at=_lu_number(m.get('at'),1e11),seen=_lu_number(m.get('seen'),1e11),files=int(_lu_number(m.get('files'),1e9)),bytes=int(_lu_number(m.get('bytes'),1e16)),whole=m.get('whole') is True))
  if ms: out[f['id']]=(f['project'],sorted(ms,key=lambda m:-m['n']))
 return out
def undo_report(device_id,data: dict):
 """Device (client aihub-1.98.0): how undo stands on this computer: {on, days, gb, remote (takes requests), stopped ('' or 'disk', 'python'), bytes, folders:
 [{id, project, moments:[{n, at, seen, files, bytes, whole}]}]}. Never a name of a file or a folder; anything else in it is dropped."""
 if not device_id or device_id=='web': raise Forbidden('undo_report is for a computer key')
 if not isinstance(data,dict): raise ValueError('data is an object')
 got=dict(on=data.get('on') is True,days=_lu_number(data.get('days'),365),gb=_lu_number(data.get('gb'),10000),remote=data.get('remote') is True,stopped=data.get('stopped') if data.get('stopped') in ('disk','python') else '',bytes=int(_lu_number(data.get('bytes'),1e16)))
 folders=_lu_folders(data.get('folders'))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone(): raise ValueError('Device not found')
  here={r[0] for r in c.execute('SELECT id FROM projects').fetchall()}; may=_lu_may(c,device_id)   # one that was deleted on the hub is not written down again
  c.execute('INSERT INTO local_undo(device,data,at) VALUES(?,?,?) ON CONFLICT(device) DO UPDATE SET data=excluded.data,at=excluded.at',(device_id,json.dumps(got),time.time()))
  c.execute('DELETE FROM local_undo_folders WHERE device=?',(device_id,))
  for id,(project,ms) in folders.items():
   if project in here and may(project): c.execute('INSERT INTO local_undo_folders(device,folder,project,moments) VALUES(?,?,?,?)',(device_id,id,project,json.dumps(ms)))
 return dict(kept=True)
def undo_request(device_id,id: str):
 """Device: what a person asked in the `undo` task this computer holds now, for this computer alone. A yes to write over files is good for an hour."""
 now=time.time()
 with connect() as c:
  r=c.execute("SELECT a.* FROM local_undo_asks a JOIN tasks t ON t.id=a.task WHERE a.id=? AND a.device=? AND a.state='asked' AND t.status='running' AND t.target=?",(id if isinstance(id,str) else '',device_id,device_id)).fetchone()
  if not r: raise ValueError('There is no such undo request for this computer')
  if r['how']=='place' and now-r['made']>LU_YES: raise ValueError('That yes is more than an hour old, so nothing was changed. Ask again')
 return dict(how=r['how'],folder=r['folder'],moment=r['moment'],at=r['moment_at'],expect=r['mark'])
def _lu_reported(c,row,status,output):
 """The computer answered (tasks.tasks_report): a sentence, then a line of numbers."""
 if row['kind']!='undo': return
 text=str(output or '').strip(); lines=text.splitlines(); got={}
 if status=='done' and len(lines)>1:
  try: d=json.loads(lines[-1])
  except ValueError: d={}
  if isinstance(d,dict):
   got={k:d[k] for k in LU_NUMBERS if isinstance(d.get(k),int) and not isinstance(d[k],bool) and 0<=d[k]<10**12}
   if isinstance(d.get('mark'),str) and LU_MARK.fullmatch(d['mark']): got['mark']=d['mark']
 if status=='skipped' and re.search('no local folder|Unknown task kind',text): lines=['This computer still runs an older AI Hub client: update it, or start its receiver again']
 c.execute("UPDATE local_undo_asks SET state=?,note=?,result=?,done=? WHERE task=? AND state='asked'",('done' if status=='done' else 'failed',_cut(lines[0] if lines else '',400),json.dumps(got),time.time(),row['id']))
REPORTED.append(_lu_reported)

# ---- a person's side: who is None for an owner (any computer), else the person whose computers these are ---------------------------------------------
def _lu_mine(c,who,device):
 if not isinstance(device,str) or not c.execute('SELECT 1 FROM local_undo u JOIN tokens t ON t.id=u.device WHERE u.device=?',(device,)).fetchone() or (who is not None and _key_person(c,device)!=who):
  raise ValueError('That computer keeps no moments, or is not yours')
def _lu_settle(c,now):
 """A request nobody took in time, or whose task is gone, ends."""
 for r in c.execute("SELECT a.id,a.how,a.made,a.task,t.status FROM local_undo_asks a LEFT JOIN tasks t ON t.id=a.task WHERE a.state='asked'").fetchall():
  waits=LU_YES if r['how'] in ('count','place') else LU_WAIT; late=now-r['made']>waits and r['status']!='running'
  if not late and r['status'] in ('pending','running'): continue
  if r['status']=='pending': c.execute("DELETE FROM tasks WHERE id=? AND status='pending'",(r['task'],))
  c.execute("UPDATE local_undo_asks SET state='failed',note=?,done=? WHERE id=?",('The computer did not take it within '+('an hour' if waits==LU_YES else '7 days') if late else 'The computer never said what became of it',now,r['id']))
def _lu_ask(r): return dict(id=r['id'],how=r['how'],folder=r['folder'],project=r['project'],moment=r['moment'],moment_at=r['moment_at'],state=r['state'],note=r['note'],result=json.loads(r['result']),by=r['by_name'],made=r['made'],done=r['done'])
def local_undo_of(who,project_id=''):
 """The computers that keep moments (of this project), and what was asked of each lately. For an owner without a project: how many moments a folder has and
 since when, not each of them."""
 now=time.time(); out=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _lu_settle(c,now); multi=_multi_user(c); names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects').fetchall()}
  for r in c.execute('SELECT u.*,t.last_seen FROM local_undo u JOIN tokens t ON t.id=u.device').fetchall():
   if who is not None and _key_person(c,r['device'])!=who: continue
   may=_lu_may(c,r['device'])
   folders=[dict(id=f['folder'],project=f['project'],name=names.get(f['project'],f['project']),moments=json.loads(f['moments'])) for f in
    c.execute("SELECT * FROM local_undo_folders WHERE device=? AND (?='' OR project=?)",(r['device'],project_id,project_id)).fetchall() if may(f['project'])]
   if project_id and not folders: continue
   if who is None and not project_id: folders=[dict({k:v for k,v in f.items() if k!='moments'},count=len(f['moments']),first=f['moments'][-1]['at'],seen=f['moments'][0]['seen']) for f in folders]
   asks=c.execute("SELECT * FROM local_undo_asks WHERE device=? AND (?='' OR project IN ('',?)) ORDER BY made DESC,id LIMIT ?",(r['device'],project_id,project_id,LU_ASKS)).fetchall()
   out.append(dict(json.loads(r['data']),device=r['device'],name=_label(c,r['device']),said=r['at'],seen=r['last_seen'],awake=now-(r['last_seen'] or 0)<=LU_ON,
    folders=sorted(folders,key=lambda f:(f['name'].casefold(),f['id'])),asks=[_lu_ask(a) for a in asks],**(dict(person=_lu_person(c,r['device'])) if multi and who is None else {})))
 return dict(now=now,yes=LU_YES,computers=sorted(out,key=lambda x:(x['name'].casefold(),x['device'])))
def _lu_person(c,device):
 u=_key_person(c,device); r=c.execute('SELECT name FROM users WHERE id=?',(u,)).fetchone() if u else None
 return r['name'] if r else ''
def local_undo_ask_of(who,by,device,how,folder='',moment=0,count=''):
 """Ask a computer for something. count: for how='place' the id of the count its yes was given to."""
 now=time.time()
 if how not in LU_HOW: raise ValueError('how is one of: '+', '.join(LU_HOW))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _lu_mine(c,who,device); _lu_settle(c,now)
  if not json.loads(c.execute('SELECT data FROM local_undo WHERE device=?',(device,)).fetchone()['data'])['remote']: raise ValueError(LU_REFUSES)
  project,at,mark='',0,''
  if how in ('count','beside','place'):
   f=c.execute('SELECT * FROM local_undo_folders WHERE device=? AND folder=?',(device,folder if isinstance(folder,str) else '')).fetchone()
   m=next((m for m in json.loads(f['moments']) if m['n']==moment),None) if f and _lu_may(c,device)(f['project']) else None
   if not m: raise ValueError('That moment is not there any more')
   project,at=f['project'],m['at']
  else: folder,moment='',0
  if how=='place':
   r=c.execute("SELECT * FROM local_undo_asks WHERE id=? AND device=? AND how='count' AND state='done'",(count if isinstance(count,str) else '',device)).fetchone()
   if not r or (r['folder'],r['moment'],r['moment_at'])!=(folder,moment,at) or now-(r['done'] or 0)>LU_YES: raise ValueError('First let the computer count what would change. Its answer is good for an hour')
   mark=json.loads(r['result']).get('mark','')
   if not mark: raise ValueError('The computer did not say what would change. Let it count again')
  open_=c.execute("SELECT * FROM local_undo_asks WHERE device=? AND state='asked' ORDER BY made LIMIT 1",(device,)).fetchone()
  if open_:
   if (open_['how'],open_['folder'],open_['moment'],open_['mark'])==(how,folder,moment,mark): return _lu_ask(open_)   # pressed twice
   raise ValueError('This computer has another undo request to answer first. Wait for it, or take it back')
  id='ur_'+secrets.token_hex(8); task=_queue(c,'',device,'undo',id,None,'web')
  c.execute('INSERT INTO local_undo_asks(id,device,folder,project,moment,moment_at,how,mark,task,state,note,result,by_name,made,done) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)',(id,device,folder,project,moment,at,how,mark,task,'asked','','{}',str(by or '')[:120],now))
  return _lu_ask(c.execute('SELECT * FROM local_undo_asks WHERE id=?',(id,)).fetchone())
def local_undo_cancel_of(who,id):
 """Take back a request the computer did not take yet."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute("SELECT * FROM local_undo_asks WHERE id=? AND state='asked'",(id if isinstance(id,str) else '',)).fetchone()
  if not r: raise ValueError('That request is over')
  _lu_mine(c,who,r['device'])
  if c.execute("DELETE FROM tasks WHERE id=? AND status='pending'",(r['task'],)).rowcount!=1: raise ValueError('The computer is at work on it already')
  c.execute("UPDATE local_undo_asks SET state='failed',note='Taken back',done=? WHERE id=?",(time.time(),r['id']))
 return dict(cancelled=True)

# ---- tidying ---------------------------------------------------------------------------------------------------------------------------------------
def lu_tidy(c,now):
 """Hourly (hubstore/data_rules.py data_rules_tick): old requests go, and what is left of a key that is gone."""
 _lu_settle(c,now); c.execute("DELETE FROM local_undo_asks WHERE state<>'asked' AND made<?",(now-LU_KEEP*86400,))
 for t in ('local_undo','local_undo_folders','local_undo_asks'): c.execute(f'DELETE FROM {t} WHERE device NOT IN (SELECT id FROM tokens)')
def lu_forget_key(c,key):
 """Inside revoking a key, or taking it off its computer (hubstore/tokens.py)."""
 c.execute("DELETE FROM tasks WHERE target=? AND kind='undo' AND status='pending'",(key,))
 for t in ('local_undo','local_undo_folders','local_undo_asks'): c.execute(f'DELETE FROM {t} WHERE device=?',(key,))
