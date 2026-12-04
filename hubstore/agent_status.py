"""Live agent activity: what each agent on each computer is doing now (working, asking, stopped) and on which task.

Clients report from their agent hooks (aihub.py hook ...) and only for folders enrolled as hub projects. One row per (key, agent, session);
a key keeps its newest KEEP rows. `updated` is the hub's clock, never the client's. The list is for the portal only: it holds the first
characters of prompts, so no device key may read it. A row still working or asking after STALE_MINUTES is shown as stale (the agent may
have been closed without a Stop hook)."""
import re, time
from hubstore.db import connect
from hubstore.formats import _cut, _pc
from hubstore.holds import HELD_KEYS, HELD_PROJECTS, rt_days
from hubstore.lookups import _pc_clients, _pc_name
from hubstore.notify_events import alert_asking
from hubstore.settings import NAME_RE

STATES=('working','asking','stopped')
KEEP=20; TASK_CHARS=200; STALE_MINUTES=30; FORGET_DAYS=7
FREE=f'project NOT IN {HELD_PROJECTS} AND device NOT IN {HELD_KEYS}'   # rows no legal hold covers (hub 1.55.0)
SESSION_RE=re.compile(r'[\w.:-]{1,128}')
# Modules loaded after this one plug in here (docs/design-teamwork.md): STOPPED fn(device_id, session) runs once a session reports stopped,
# after its row is saved (teamwork locks release that session's locks); LISTED fn(c, rows) adds fields to agent_status_list's rows (a lock count).
STOPPED=[]; LISTED=[]
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS agent_status(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT NOT NULL,session TEXT NOT NULL,
  project TEXT NOT NULL,folder TEXT NOT NULL,state TEXT NOT NULL,task TEXT NOT NULL,updated REAL NOT NULL,PRIMARY KEY(device,agent,session))''')

def _clean(agent,state,session,project_id,folder,task):
 if not isinstance(agent,str) or not NAME_RE.fullmatch(agent): raise ValueError('Invalid agent name')
 if state not in STATES: raise ValueError('state must be one of: '+', '.join(STATES))
 if not isinstance(session,str) or (session and not SESSION_RE.fullmatch(session)): raise ValueError('Invalid session id')
 if not isinstance(project_id,str) or (project_id and not NAME_RE.fullmatch(project_id)): raise ValueError('Invalid project id')
 if not isinstance(folder,str) or not isinstance(task,str): raise ValueError('folder and task must be text')
 folder=re.split(r'[\\/]',folder.strip())[-1][:100]  # a folder name, never a path
 return ' '.join(task.split()), folder
def agent_status_report(device_id,agent: str,state: str,session: str='',project_id: str='',folder: str='',task: str=''):
 """Device: say what an agent here is doing now. state: working (a prompt is running), asking (waiting for the user's answer or approval),
 stopped (the turn ended). task: the prompt being worked on (only the first 200 characters are kept; an empty task keeps the last one)."""
 task,folder=_clean(agent,state,session,project_id,folder,task)
 now=time.time()
 with connect() as c:
  was=c.execute('SELECT state FROM agent_status WHERE device=? AND agent=? AND session=?',(device_id,agent,session)).fetchone()
  c.execute('''INSERT INTO agent_status VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(device,agent,session) DO UPDATE SET state=excluded.state,updated=excluded.updated,
   project=COALESCE(NULLIF(excluded.project,''),project),folder=COALESCE(NULLIF(excluded.folder,''),folder),task=COALESCE(NULLIF(excluded.task,''),task)''',
   (device_id,agent,session,project_id,folder,state,_cut(task,TASK_CHARS),now))
  # 1.55.0: the activity retention time (7 days unless the owner changed it); a legal hold on the project or the key's person keeps a row
  c.execute(f'DELETE FROM agent_status WHERE device=? AND rowid NOT IN (SELECT rowid FROM agent_status WHERE device=? ORDER BY updated DESC LIMIT ?) AND {FREE}',(device_id,device_id,KEEP))
  c.execute(f'DELETE FROM agent_status WHERE updated<? AND {FREE}',(now-rt_days(c,'activity')*86400,))
 if state=='asking' and not (was and was[0]=='asking'): alert_asking(device_id,agent,session,project_id,folder)   # when alerts are on (hubstore/notify.py)
 if state=='stopped':
  for fn in STOPPED: fn(device_id,session)
 return {'saved':True}
def _computer(c,fingerprint,label):
 if not fingerprint: return '',label
 pc=_pc(fingerprint); return pc,_pc_name(_pc_clients(c,pc),pc)
def agent_status_list():
 """Admin (portal): every reported agent, newest first, with its computer (id, name) and client key (id, name), the project and folder,
 state, task, when it last reported, and stale=true for a row still working or asking with no news for 30 minutes. A row from another person's
 key names them (person)."""
 now=time.time(); out=[]; names={}
 with connect() as c:
  rows=c.execute('''SELECT a.*,t.label,t.fingerprint,p.name AS project_name,u.name AS person FROM agent_status a JOIN tokens t ON t.id=a.device
   LEFT JOIN projects p ON p.id=a.project LEFT JOIN token_users k ON k.token=a.device LEFT JOIN users u ON u.id=k.user ORDER BY a.updated DESC''').fetchall()
  for r in rows:
   key=r['fingerprint'] or 'key:'+r['device']
   if key not in names: names[key]=_computer(c,r['fingerprint'],r['label'])
   pc,name=names[key]
   out.append(dict(computer=pc,computer_name=name,client=r['device'],client_label=r['label'],agent=r['agent'],session=r['session'],project=r['project'],
    project_name=r['project_name'] or '',folder=r['folder'],state=r['state'],task=r['task'],updated=r['updated'],
    stale=r['state']!='stopped' and r['updated']<now-STALE_MINUTES*60,**(dict(person=r['person']) if r['person'] else {})))   # another person's key (hubstore/users.py)
  for fn in LISTED: fn(c,out)
 return out
