"""Not saved yet (hub 1.277.0, client aihub-1.99.0; docs/not-saved-yet.md, client/aihubclient/unsaved.py): how many files of a project's folder on a computer
are not on the hub, and Save it now.

A computer says (unsaved_report) for each of its project folders: the revision it stands at, how many files are changed, new and deleted, since when, how many
wait for a choice, and whether an agent is at work there. No file's name; of the folder only its last name. The report is the whole list, so a folder that is
gone vanishes with the next one. Times come as ages and are counted from the hub's own clock: a computer's clock may be wrong.

- Off for a computer: here (unsaved_switch: the answer to its report says `want` false, and what it said goes) or there ("report_unsaved": false).
- Save it now (unsaved_asks) is a person's request: a task of the kind `save_here` whose name is the request's id, for which the computer asks the rest
  (unsaved_request). It does the save it does at the end of an agent's turn, never by force; "remote_save": false there refuses it. While an agent is in the
  middle of a turn it says so instead, and a second press can say anyway.
- Who: owners, for any computer; a person for their own (hubweb/unsaved_ops.py). Never an agent's or a computer's key.
- An agent hears of unsaved work on another computer in one line: at the end of the prompt its computer takes (uns_claim), at the head of a handoff's note
  (uns_handoff) and in brief_me. On a hub for several people only of computers of the person whose computer it runs on.
Requests are kept UNS_KEEP days. New tables only; plain SQL."""
import json, re, secrets, time
from hubstore.access import _readable
from hubstore.briefing import register_source
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _key_person, _label, _multi_user, project
from hubstore.policy import Forbidden
from hubstore.redact import redact
from hubstore.tasks import REPORTED, _queue

UNS_KEEP=30; UNS_WAIT=7*86400   # days a request stays in the list; seconds it waits for a computer that is off
UNS_ON=120; UNS_FOLDERS=60; UNS_ASKS=3
UNS_HOURS=(0,12,24,72,168); UNS_DAY=24   # when Home says so: hours, 0 for never; as installed
UNS_ID=re.compile(r'[0-9a-f]{12}'); UNS_COUNTS=('changed','added','deleted','clash')
UNS_CLIENT=(1,99)
UNS_REFUSES='This computer saves only by itself: its agent.json says "remote_save": false'
UNS_HEAD='--- from the AI Hub, beside the message above ---'
_UNS_ODD=re.compile(r'[\x00-\x1f\x7f-\x9f'+''.join(map(chr,(0x200b,0x200e,0x200f,0x2028,0x2029,0xfeff)))+chr(0x202a)+'-'+chr(0x202e)+chr(0x2060)+'-'+chr(0x2069)+chr(0xd800)+'-'+chr(0xdfff)+']+')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS unsaved_computers(device TEXT PRIMARY KEY,looks INTEGER NOT NULL,saves INTEGER NOT NULL,off INTEGER NOT NULL DEFAULT 0,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS unsaved_folders(device TEXT NOT NULL,folder TEXT NOT NULL,project TEXT NOT NULL,name TEXT NOT NULL,revision INTEGER NOT NULL,changed INTEGER NOT NULL,added INTEGER NOT NULL,
  deleted INTEGER NOT NULL,clash INTEGER NOT NULL,since REAL,busy INTEGER NOT NULL,part INTEGER NOT NULL,at REAL NOT NULL,PRIMARY KEY(device,folder));
 CREATE INDEX IF NOT EXISTS unsaved_folders_project ON unsaved_folders(project);
 CREATE TABLE IF NOT EXISTS unsaved_asks(id TEXT PRIMARY KEY,device TEXT NOT NULL,folder TEXT NOT NULL,project TEXT NOT NULL,anyway INTEGER NOT NULL,task TEXT NOT NULL,state TEXT NOT NULL,
  note TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,by_name TEXT NOT NULL,made REAL NOT NULL,done REAL);
 CREATE INDEX IF NOT EXISTS unsaved_asks_device ON unsaved_asks(device,made);
 ''')

def _uns_line(text,n): return _cut(' '.join(_UNS_ODD.sub(' ',redact(text if isinstance(text,str) else '')).split()),n-1)
def _uns_may(c,device):
 mine=_readable(c,device); return lambda pid: mine is None or pid in mine

# ---- what a computer says -----------------------------------------------------------------------------------------------------------------------
def _uns_number(v,most):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=most: raise ValueError('A number in the report is out of range')
 return v
def _uns_rows(rows,now):
 out={}
 if not isinstance(rows,list): raise ValueError('folders is a list')
 for f in rows[:UNS_FOLDERS]:
  if not isinstance(f,dict) or not isinstance(f.get('id'),str) or not UNS_ID.fullmatch(f['id']) or not isinstance(f.get('project'),str): raise ValueError('A folder is {id, project, name, revision, changed, added, deleted, clash, age, busy, part}')
  n={k:int(_uns_number(f.get(k),10**9)) for k in ('revision',*UNS_COUNTS)}
  age=None if f.get('age') is None else _uns_number(f['age'],10**10)
  waits=n['changed']+n['added']+n['deleted']
  out[f['id']]=dict(n,project=f['project'],name=_uns_line(f.get('name'),120),since=now-(age or 0) if waits else None,busy=int(f.get('busy') is True),part=int(f.get('part') is True))
 return out
def unsaved_report(device_id,data: dict):
 """Device (client aihub-1.99.0): what is not saved yet in the project folders here: {on, save (takes Save it now), folders: [{id, name (the folder's own, no
 path), project, revision, changed, added, deleted, clash, age (seconds since the first of them was seen), busy (an agent is at work there), part (not all
 looked at)}]}, the whole list; only: true changes the folders it names and leaves the rest. Never a file's name. The answer's `want` is false when nobody
 wants to hear it: then nothing is kept."""
 if not device_id or device_id=='web': raise Forbidden('unsaved_report is for a computer key')
 if not isinstance(data,dict): raise ValueError('data is an object')
 now=time.time(); folders=_uns_rows(data.get('folders'),now); on=data.get('on') is True; only=data.get('only') is True
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone(): raise ValueError('Device not found')
  had=c.execute('SELECT off FROM unsaved_computers WHERE device=?',(device_id,)).fetchone(); off=bool(had and had['off'])
  if not only: c.execute('INSERT INTO unsaved_computers(device,looks,saves,off,at) VALUES(?,?,?,0,?) ON CONFLICT(device) DO UPDATE SET looks=excluded.looks,saves=excluded.saves,at=excluded.at',(device_id,int(on),int(data.get('save') is True),now))
  elif not had: raise ValueError('This computer has not said yet which folders it has')
  if not only or off or not on: c.execute('DELETE FROM unsaved_folders WHERE device=?',(device_id,))
  if off or not on: return dict(want=not off)
  here={r[0] for r in c.execute('SELECT id FROM projects').fetchall()}; may=_uns_may(c,device_id)
  for id,f in folders.items():
   if f['project'] not in here or not may(f['project']): continue   # deleted on the hub, or not this key's to read
   c.execute('''INSERT INTO unsaved_folders(device,folder,project,name,revision,changed,added,deleted,clash,since,busy,part,at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
    ON CONFLICT(device,folder) DO UPDATE SET project=excluded.project,name=excluded.name,revision=excluded.revision,changed=excluded.changed,added=excluded.added,deleted=excluded.deleted,
    clash=excluded.clash,since=excluded.since,busy=excluded.busy,part=excluded.part,at=excluded.at''',(device_id,id,f['project'],f['name'],f['revision'],f['changed'],f['added'],f['deleted'],f['clash'],f['since'],f['busy'],f['part'],now))
 return dict(want=True)
def unsaved_request(device_id,id: str):
 """Device: what a person asked in the `save_here` task this computer holds now, for this computer alone."""
 with connect() as c:
  r=c.execute("SELECT a.folder,a.project,a.anyway FROM unsaved_asks a JOIN tasks t ON t.id=a.task WHERE a.id=? AND a.device=? AND a.state='asked' AND t.status='running' AND t.target=?",(id if isinstance(id,str) else '',device_id,device_id)).fetchone()
 if not r: raise ValueError('There is no such request for this computer')
 return dict(folder=r['folder'],project=r['project'],anyway=bool(r['anyway']))
def _uns_reported(c,row,status,output):
 """The computer answered (tasks.tasks_report): a sentence, then a line of numbers."""
 if row['kind']!='save_here': return
 lines=str(output or '').strip().splitlines(); got={}
 if len(lines)>1:
  try: d=json.loads(lines[-1])
  except ValueError: d={}
  got=d if isinstance(d,dict) else {}
 rev=got.get('revision'); rev=rev if isinstance(rev,int) and not isinstance(rev,bool) and 0<=rev<10**9 else 0
 if status=='skipped' and re.search('no local folder|Unknown task kind',lines[0] if lines else ''): lines=['This computer still runs an older AI Hub client: update it, or start its receiver again']
 state='done' if status=='done' else 'working' if got.get('busy') else 'failed'
 c.execute("UPDATE unsaved_asks SET state=?,note=?,revision=?,done=? WHERE task=? AND state='asked'",(state,_uns_line(lines[0] if lines else '',600),rev,time.time(),row['id']))
REPORTED.append(_uns_reported)

# ---- a person's side: who is None for an owner (any computer), else the person whose computers these are ---------------------------------------------
def _uns_mine(c,who,device):
 if not isinstance(device,str) or not c.execute('SELECT 1 FROM tokens WHERE id=?',(device,)).fetchone() or who is not None and _key_person(c,device)!=who: raise ValueError('That computer is not there any more, or is not yours')
def _uns_settle(c,now):
 """A request nobody took in time, or whose task is gone, ends."""
 for r in c.execute("SELECT a.id,a.made,a.task,t.status FROM unsaved_asks a LEFT JOIN tasks t ON t.id=a.task WHERE a.state='asked'").fetchall():
  late=now-r['made']>UNS_WAIT and r['status']!='running'
  if not late and r['status'] in ('pending','running'): continue
  if r['status']=='pending': c.execute("DELETE FROM tasks WHERE id=? AND status='pending'",(r['task'],))
  c.execute("UPDATE unsaved_asks SET state='failed',note=?,done=? WHERE id=?",('The computer did not take it within 7 days' if late else 'The computer never said what became of it',now,r['id']))
def _uns_ask(r): return dict(id=r['id'],state=r['state'],note=r['note'],revision=r['revision'],by=r['by_name'],made=r['made'],done=r['done'])
def _uns_person(c,device):
 u=_key_person(c,device); r=c.execute('SELECT name FROM users WHERE id=?',(u,)).fetchone() if u else None; return r['name'] if r else ''
def uns_hours(c):
 r=c.execute("SELECT value FROM meta WHERE key='unsaved_hours'").fetchone()
 try: h=int(r[0]) if r else UNS_DAY
 except (TypeError,ValueError): h=UNS_DAY
 return h if h in UNS_HOURS else UNS_DAY
def _uns_view(c,r,now,names,latest,hours,person):
 ask=c.execute('SELECT * FROM unsaved_asks WHERE device=? AND folder=? ORDER BY made DESC,id LIMIT 1',(r['device'],r['folder'])).fetchone()
 waits=r['changed']+r['added']+r['deleted']
 return dict(device=r['device'],name=_label(c,r['device']),folder=r['folder'],folder_name=r['name'],project=r['project'],project_name=names.get(r['project'],r['project']),revision=r['revision'],
  behind=max(0,latest.get(r['project'],0)-r['revision']),**{k:r[k] for k in UNS_COUNTS},since=r['since'],busy=bool(r['busy']),part=bool(r['part']),seen=r['last_seen'] or r['at'],awake=now-(r['last_seen'] or 0)<=UNS_ON,
  late=bool(hours and waits and r['since'] and now-r['since']>=hours*3600),saves=bool(r['saves']),ask=_uns_ask(ask) if ask and (ask['state']=='asked' or now-(ask['done'] or 0)<86400) else None,**(dict(person=person(r['device'])) if person else {}))
def _uns_quiet(c,who,pid,person):
 """The computers that have this project, as the hub knows from elsewhere, and say nothing of it: with why."""
 from hubstore.prompt_handoffs import _client_version
 out=[]
 for r in c.execute("""SELECT t.id,t.info,u.looks,u.off FROM tokens t LEFT JOIN unsaved_computers u ON u.device=t.id WHERE t.fingerprint IS NOT NULL AND t.id IN
   (SELECT device FROM homes WHERE project=? UNION SELECT device FROM conversations WHERE project=? UNION SELECT device FROM agent_status WHERE project=?)
   AND t.id NOT IN (SELECT device FROM unsaved_folders WHERE project=?)""",(pid,pid,pid,pid)).fetchall():
  if who is not None and _key_person(c,r['id'])!=who: continue
  try: v=_client_version(str(json.loads(r['info'] or '{}').get('client') or ''))
  except (ValueError,AttributeError): v=None
  why='off' if r['off'] else 'refuses' if r['looks']==0 else 'old' if r['looks'] is None and (v is None or v<UNS_CLIENT) else 'waits' if r['looks'] is None else ''
  if why: out.append(dict(device=r['id'],name=_label(c,r['id']),why=why,**(dict(person=person(r['id'])) if person else {})))
 return sorted(out,key=lambda x:(x['name'].casefold(),x['device']))
def unsaved_of(who,project_id=''):
 """What is not saved, by computer and folder; for a project also the computers that say nothing. Without a project also how each computer stands."""
 now=time.time()
 with connect() as c:
  if project_id: project(c,project_id)
  c.execute('BEGIN IMMEDIATE'); _uns_settle(c,now); hours=uns_hours(c); person=(lambda d: _uns_person(c,d)) if who is None and _multi_user(c) else None
  ps=c.execute('SELECT id,name,revision FROM projects').fetchall(); names={r['id']:r['name'] for r in ps}; latest={r['id']:r['revision'] for r in ps}; may={}; rows=[]
  for r in c.execute("SELECT f.*,t.last_seen,u.saves FROM unsaved_folders f JOIN tokens t ON t.id=f.device JOIN unsaved_computers u ON u.device=f.device WHERE (?='' OR f.project=?)",(project_id,project_id)).fetchall():
   if who is not None and _key_person(c,r['device'])!=who: continue
   if r['device'] not in may: may[r['device']]=_uns_may(c,r['device'])
   if r['project'] in names and may[r['device']](r['project']): rows.append(_uns_view(c,r,now,names,latest,hours,person))
  rows.sort(key=lambda x:(x['project_name'].casefold() if not project_id else '',x['name'].casefold(),x['folder_name'].casefold(),x['folder']))
  out=dict(now=now,hours=hours,choices=list(UNS_HOURS),folders=rows)
  if project_id: out['quiet']=_uns_quiet(c,who,project_id,person)
  else: out['computers']=[dict(device=r['device'],name=_label(c,r['device']),on=bool(r['looks']) and not r['off'],refuses=not r['looks']) for r in c.execute('SELECT u.* FROM unsaved_computers u JOIN tokens t ON t.id=u.device').fetchall() if who is None or _key_person(c,r['device'])==who]
 return out
def unsaved_save_of(who,by,device,folder,anyway=False):
 """Ask a computer to save a folder now."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _uns_mine(c,who,device); _uns_settle(c,now)
  f=c.execute('SELECT f.*,u.saves FROM unsaved_folders f JOIN unsaved_computers u ON u.device=f.device WHERE f.device=? AND f.folder=?',(device,folder if isinstance(folder,str) else '')).fetchone()
  if not f or not _uns_may(c,device)(f['project']): raise ValueError('That computer does not have this folder any more')
  if not f['saves']: raise ValueError(UNS_REFUSES)
  had=c.execute("SELECT * FROM unsaved_asks WHERE device=? AND folder=? AND state='asked'",(device,f['folder'])).fetchone()
  if had: return _uns_ask(had)   # pressed twice
  id='us_'+secrets.token_hex(8); task=_queue(c,'',device,'save_here',id,None,'web')
  c.execute("INSERT INTO unsaved_asks(id,device,folder,project,anyway,task,state,note,by_name,made) VALUES(?,?,?,?,?,?,'asked','',?,?)",(id,device,f['folder'],f['project'],int(anyway is True),task,str(by or '')[:120],now))
  return _uns_ask(c.execute('SELECT * FROM unsaved_asks WHERE id=?',(id,)).fetchone())
def unsaved_cancel_of(who,id):
 """Take back a request the computer did not take yet."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute("SELECT * FROM unsaved_asks WHERE id=? AND state='asked'",(id if isinstance(id,str) else '',)).fetchone()
  if not r: raise ValueError('That request is over')
  _uns_mine(c,who,r['device'])
  if c.execute("DELETE FROM tasks WHERE id=? AND status='pending'",(r['task'],)).rowcount!=1: raise ValueError('The computer is at work on it already')
  c.execute("UPDATE unsaved_asks SET state='failed',note='Taken back',done=? WHERE id=?",(time.time(),r['id']))
 return dict(cancelled=True)
def unsaved_switch_of(who,device,on):
 """Whether the hub wants to hear what is not saved on a computer. Off: what it said goes at once."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _uns_mine(c,who,device)
  if c.execute('UPDATE unsaved_computers SET off=? WHERE device=?',(int(on is not True),device)).rowcount!=1: raise ValueError('That computer has not said anything yet: it needs AI Hub client aihub-1.99.0 or newer')
  if on is not True: c.execute('DELETE FROM unsaved_folders WHERE device=?',(device,))
 return dict(device=device,on=on is True)
def unsaved_hours_put(hours):
 if isinstance(hours,bool) or hours not in UNS_HOURS: raise ValueError('hours is one of: '+', '.join(map(str,UNS_HOURS)))
 with connect() as c: c.execute("INSERT INTO meta(key,value) VALUES('unsaved_hours',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(hours),))
 return dict(hours=hours)

# ---- what an agent hears ------------------------------------------------------------------------------------------------------------------------------
def _uns_said(c,pid,device=''):
 """One line on unsaved work in this project on other computers, or ''. device: the computer the agent runs on; without it nothing is said on a hub for several people."""
 multi=_multi_user(c)
 if multi and not device: return ''
 me=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(device,)).fetchone() if device else None; mine=me['fingerprint'] if me else None
 p=c.execute('SELECT revision FROM projects WHERE id=?',(pid,)).fetchone(); parts=[]
 if not p: return ''
 for r in c.execute('SELECT f.*,t.fingerprint FROM unsaved_folders f JOIN tokens t ON t.id=f.device WHERE f.project=? AND f.changed+f.added+f.deleted>0 ORDER BY f.since,f.device,f.folder',(pid,)).fetchall():
  if r['device']==device or mine and r['fingerprint']==mine or multi and _key_person(c,r['device'])!=_key_person(c,device) or not _uns_may(c,r['device'])(pid): continue
  n=r['changed']+r['added']+r['deleted']; behind=p['revision']-r['revision']
  parts.append(f"{n} file{'' if n==1 else 's'} on {_uns_line(_label(c,r['device']),80)} since {time.strftime('%Y-%m-%d %H:%M',time.gmtime(r['since'] or r['at']))} UTC (it stands at revision {r['revision']}{f', {behind} behind' if behind>0 else ''})")
 if not parts: return ''
 return 'Not saved to the hub yet in this project: '+'; '.join(parts[:3])+(f'; and {len(parts)-3} more' if len(parts)>3 else '')+'. You do not see those changes here. If your work may touch the same files, tell the person first.'
def uns_claim(c,task,device_id):
 """When a computer takes a prompt that is about a project (a board task's work, a quick task, the first message of a conversation): the line, at its end. Never
 raises, and nothing for a cloud agent: it runs at a provider."""
 try:
  from hubstore.agent_rules import _since
  from hubstore.cloud_agents import cloud_handoff
  from hubstore.text_runs import text_whose
  id=task['id']; b=c.execute("SELECT project,stage FROM board_tasks WHERE handoff=? AND kind='task'",(id,)).fetchone()
  if cloud_handoff(c,id) or b and b['stage'] not in ('','work','fix') or not b and _since(c,id)!=0: return
  pid=b['project'] if b else text_whose(c,[id]).get(id)
  if not pid or not _uns_may(c,device_id)(pid): return
  line=_uns_said(c,pid,device_id)
  if line: task['prompt']=task['prompt'].rstrip()+'\n\n'+('' if UNS_HEAD in task['prompt'] else UNS_HEAD+'\n')+line
 except Exception: pass
def uns_handoff(c,d,device_id):
 """The same for a project handed to a computer: before the sender's note, which the pick-up shows whole."""
 try:
  line=_uns_said(c,d['project'],device_id)
  if line: d['note']='(From the AI Hub: '+line+')'+('\n\n'+d['note'] if d['note'] else '')
 except Exception: pass
 return d
def _uns_brief(c,project_id,q,item_max):
 line=_uns_said(c,project_id) if project_id else ''
 return [dict(title='Not saved yet',text=line,ref='the computers themselves',score=1)] if line else []
register_source('unsaved','Work that is not saved yet',0.05,_uns_brief,before='state')

# ---- tidying ---------------------------------------------------------------------------------------------------------------------------------------
def uns_tidy(c,now):
 """Hourly (hubstore/data_rules.py data_rules_tick): old requests go, and what is left of a key or project that is gone (an older hub knows nothing of these tables)."""
 _uns_settle(c,now); c.execute("DELETE FROM unsaved_asks WHERE state<>'asked' AND made<?",(now-UNS_KEEP*86400,)); c.execute('DELETE FROM unsaved_folders WHERE project NOT IN (SELECT id FROM projects)')
 for t in ('unsaved_computers','unsaved_folders','unsaved_asks'): c.execute(f'DELETE FROM {t} WHERE device NOT IN (SELECT id FROM tokens)')
def uns_forget_key(c,key):
 """Inside revoking a key, or taking it off its computer (hubstore/tokens.py)."""
 c.execute("DELETE FROM tasks WHERE target=? AND kind='save_here' AND status='pending'",(key,))
 for t in ('unsaved_computers','unsaved_folders','unsaved_asks'): c.execute(f'DELETE FROM {t} WHERE device=?',(key,))
