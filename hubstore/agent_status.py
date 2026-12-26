"""Live agent activity: what each agent on each computer is doing now (working, asking, stopped) and on which task.

Clients report from their agent hooks (aihub.py hook ...) and only for folders enrolled as hub projects. One row per (key, agent, session);
a key keeps its newest KEEP rows. `updated` is the hub's clock, never the client's. The list is for the portal only: it holds the first
characters of prompts, so no device key may read it. A row still working or asking after STALE_MINUTES is shown as stale (the agent may
have been closed without a Stop hook).
Results (hub 1.61.0): with a stopped report an agent may send `result`, what it last did (its final answer). The newest result of each session
is kept in agent_results (secret-looking values redacted, RESULT_CHARS at most, the same retention as the rows), shown on Agents now and the
Board, and the owner can answer it (agent_reply: a quick task back to that computer's key with the same agent, so its own rules decide).
Saves that failed (hub 1.230.0, client aihub-1.90.0): a client may add `save_problem`, one line on what went wrong with the save at the end of
the turn. agent_save_problems keeps it per session until the client says that a later save worked (an empty save_problem) or the row it
belongs to goes; Agents now shows it."""
import re, time
from hubstore.db import connect
from hubstore.formats import _cut, _pc
from hubstore.holds import HELD_KEYS, HELD_PROJECTS, rt_days
from hubstore.lookups import _pc_clients, _pc_name
from hubstore.notify_events import alert_asking
from hubstore.redact import redact
from hubstore.settings import NAME_RE

STATES=('working','asking','stopped')
KEEP=20; TASK_CHARS=200; STALE_MINUTES=30; FORGET_DAYS=7; RESULT_CHARS=4000; RESULT_LIST=300; REPLY_MAX=4000; SAVE_CHARS=300
FREE=f'project NOT IN {HELD_PROJECTS} AND device NOT IN {HELD_KEYS}'   # rows no legal hold covers (hub 1.55.0)
SESSION_RE=re.compile(r'[\w.:-]{1,128}')
# Modules loaded after this one plug in here (docs/design-teamwork.md): STOPPED fn(device_id, session) runs once a session reports stopped,
# after its row is saved (teamwork locks release that session's locks); LISTED fn(c, rows) adds fields to agent_status_list's rows (a lock count).
STOPPED=[]; LISTED=[]
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS agent_status(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT NOT NULL,session TEXT NOT NULL,
  project TEXT NOT NULL,folder TEXT NOT NULL,state TEXT NOT NULL,task TEXT NOT NULL,updated REAL NOT NULL,PRIMARY KEY(device,agent,session))''')
 c.execute('''CREATE TABLE IF NOT EXISTS agent_results(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT NOT NULL,session TEXT NOT NULL,
  project TEXT NOT NULL,text TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(device,agent,session))''')
 c.execute('''CREATE TABLE IF NOT EXISTS agent_save_problems(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT NOT NULL,session TEXT NOT NULL,
  project TEXT NOT NULL,text TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(device,agent,session))''')

def _clean(agent,state,session,project_id,folder,task):
 if not isinstance(agent,str) or not NAME_RE.fullmatch(agent): raise ValueError('Invalid agent name')
 if state not in STATES: raise ValueError('state must be one of: '+', '.join(STATES))
 if not isinstance(session,str) or (session and not SESSION_RE.fullmatch(session)): raise ValueError('Invalid session id')
 if not isinstance(project_id,str) or (project_id and not NAME_RE.fullmatch(project_id)): raise ValueError('Invalid project id')
 if not isinstance(folder,str) or not isinstance(task,str): raise ValueError('folder and task must be text')
 folder=re.split(r'[\\/]',folder.strip())[-1][:100]  # a folder name, never a path
 return ' '.join(task.split()), folder
def agent_status_report(device_id,agent: str,state: str,session: str='',project_id: str='',folder: str='',task: str='',result: str='',save_problem: str | None=None,turns: int | None=None):
 """Device: say what an agent here is doing now. state: working (a prompt is running), asking (waiting for the user's answer or approval),
 stopped (the turn ended). task: the prompt being worked on (only the first 200 characters are kept; an empty task keeps the last one).
 result: with stopped, what the agent last did (its final answer, up to 4000 characters are kept, secret-looking values redacted): the owner
 sees it on Agents now and the Board and can send a fix back. save_problem: one line on a save that did not work at the end of a turn (cut to
 300 characters, secret-looking values redacted), shown until a report with an empty one says that a later save worked; left out, nothing changes. turns: with stopped, how many prompts this session has
 had, from clients that count them (hub 1.253.0, hubstore/session_lessons.py)."""
 task,folder=_clean(agent,state,session,project_id,folder,task)
 if not isinstance(result,str): raise ValueError('result must be text')
 result=redact(result.strip())
 if save_problem is not None and not isinstance(save_problem,str): raise ValueError('save_problem must be text')
 now=time.time()
 with connect() as c:
  was=c.execute('SELECT state FROM agent_status WHERE device=? AND agent=? AND session=?',(device_id,agent,session)).fetchone()
  c.execute('''INSERT INTO agent_status VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(device,agent,session) DO UPDATE SET state=excluded.state,updated=excluded.updated,
   project=COALESCE(NULLIF(excluded.project,''),project),folder=COALESCE(NULLIF(excluded.folder,''),folder),task=COALESCE(NULLIF(excluded.task,''),task)''',
   (device_id,agent,session,project_id,folder,state,_cut(task,TASK_CHARS),now))
  # 1.55.0: the activity retention time (7 days unless the owner changed it); a legal hold on the project or the key's person keeps a row
  c.execute(f'DELETE FROM agent_status WHERE device=? AND rowid NOT IN (SELECT rowid FROM agent_status WHERE device=? ORDER BY updated DESC LIMIT ?) AND {FREE}',(device_id,device_id,KEEP))
  c.execute(f'DELETE FROM agent_status WHERE updated<? AND {FREE}',(now-rt_days(c,'activity')*86400,))
  if result:
   c.execute('INSERT OR REPLACE INTO agent_results VALUES(?,?,?,?,?,?)',(device_id,agent,session,project_id,_cut(result,RESULT_CHARS),now))
  if save_problem is not None:
   problem=redact(' '.join(save_problem.split()))
   if problem: c.execute('''INSERT INTO agent_save_problems VALUES(?,?,?,?,?,?) ON CONFLICT(device,agent,session) DO UPDATE SET text=excluded.text,at=excluded.at,
    project=COALESCE(NULLIF(excluded.project,''),project)''',(device_id,agent,session,project_id,_cut(problem,SAVE_CHARS),now))
   else: c.execute('DELETE FROM agent_save_problems WHERE device=? AND agent=? AND session=?',(device_id,agent,session))
  if turns is not None:
   from hubstore.session_lessons import sug_turns
   sug_turns(c,device_id,agent,session,project_id,turns,now)
  _problems_tidy(c,f' AND device=? AND {FREE}',(device_id,))
  c.execute(f'DELETE FROM agent_results WHERE device=? AND NOT EXISTS (SELECT 1 FROM agent_status s WHERE s.device=agent_results.device AND s.agent=agent_results.agent '
   f'AND s.session=agent_results.session) AND {FREE}',(device_id,))
  c.execute(f'DELETE FROM agent_results WHERE at<? AND {FREE}',(now-rt_days(c,'activity')*86400,))
 if state=='asking' and not (was and was[0]=='asking'): alert_asking(device_id,agent,session,project_id,folder)   # when alerts are on (hubstore/notify.py)
 if state=='stopped':
  for fn in STOPPED: fn(device_id,session)
 return {'saved':True}
def _problems_tidy(c,where='',args=()):
 """A save problem goes with the row it belongs to (retention, the newest-KEEP limit, a deleted project)."""
 c.execute('DELETE FROM agent_save_problems WHERE NOT EXISTS (SELECT 1 FROM agent_status s WHERE s.device=agent_save_problems.device '
  'AND s.agent=agent_save_problems.agent AND s.session=agent_save_problems.session)'+where,args)
def _computer(c,fingerprint,label):
 if not fingerprint: return '',label
 pc=_pc(fingerprint); return pc,_pc_name(_pc_clients(c,pc),pc)
def agent_status_list():
 """Admin (portal): every reported agent, newest first, with its computer (id, name) and client key (id, name), the project and folder,
 state, task, when it last reported, and stale=true for a row still working or asking with no news for 30 minutes. A row from another person's
 key names them (person). Hub 1.323.0: also the runs the hub has out on a computer that do not report themselves (run true; board: its task's id;
 hubstore/agent_runs.py). save_problem and save_problem_at (1.230.0): the save at the end of a turn that did not work, until a later one does."""
 now=time.time(); out=[]; names={}
 with connect() as c:
  rows=c.execute('''SELECT a.*,t.label,t.fingerprint,p.name AS project_name,u.name AS person,r.text AS result,r.at AS result_at,
   b.text AS save_problem,b.at AS save_problem_at FROM agent_status a
   JOIN tokens t ON t.id=a.device LEFT JOIN projects p ON p.id=a.project LEFT JOIN token_users k ON k.token=a.device LEFT JOIN users u ON u.id=k.user
   LEFT JOIN agent_results r ON r.device=a.device AND r.agent=a.agent AND r.session=a.session
   LEFT JOIN agent_save_problems b ON b.device=a.device AND b.agent=a.agent AND b.session=a.session ORDER BY a.updated DESC''').fetchall()
  for r in rows:
   key=r['fingerprint'] or 'key:'+r['device']
   if key not in names: names[key]=_computer(c,r['fingerprint'],r['label'])
   pc,name=names[key]
   out.append(dict(computer=pc,computer_name=name,client=r['device'],client_label=r['label'],agent=r['agent'],session=r['session'],project=r['project'],
    project_name=r['project_name'] or '',folder=r['folder'],state=r['state'],task=r['task'],updated=r['updated'],
    stale=r['state']!='stopped' and r['updated']<now-STALE_MINUTES*60,**(dict(person=r['person']) if r['person'] else {}),   # another person's key (hubstore/users.py)
    **(dict(result=_cut(r['result'],RESULT_LIST),result_at=r['result_at']) if r['result'] else {}),
    **(dict(save_problem=r['save_problem'],save_problem_at=r['save_problem_at']) if r['save_problem'] else {})))
  from hubstore.agent_runs import runs_add
  runs_add(c,out,now)   # 1.323.0: what the hub itself has out on a computer
  for fn in LISTED: fn(c,out)
 return out

def agent_results_list(limit: int=30):
 """Admin (portal): what each agent last did, newest first: its computer and client, agent, session, project, when, and the whole result it
 sent with its last stopped report (up to 4000 characters)."""
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=200: raise ValueError('limit is 1 to 200')
 with connect() as c:
  rows=c.execute('''SELECT r.*,t.label,t.fingerprint,p.name AS project_name,s.state,s.folder,s.task FROM agent_results r JOIN tokens t ON t.id=r.device
   LEFT JOIN projects p ON p.id=r.project LEFT JOIN agent_status s ON s.device=r.device AND s.agent=r.agent AND s.session=r.session
   ORDER BY r.at DESC LIMIT ?''',(limit,)).fetchall()
  out=[]
  for r in rows:
   pc,name=_computer(c,r['fingerprint'],r['label'])
   out.append(dict(computer=pc,computer_name=name,client=r['device'],client_label=r['label'],agent=r['agent'],session=r['session'],project=r['project'],
    project_name=r['project_name'] or '',folder=r['folder'] or '',task=r['task'] or '',state=r['state'] or '',result=r['text'],at=r['at']))
 return out
def _reply_prompt(r,message):
 where=f"the AI Hub project {r['project_name'] or r['project']} (id {r['project']})" if r['project'] else (f"the folder {r['folder']}" if r['folder'] else 'this computer')
 return '\n'.join(['# A message from the owner, about your last work','',
  f"Earlier, {r['agent']} on this computer worked in {where}"+(f" on: {r['task']}" if r['task'] else '')+f" (session {r['session'] or 'unknown'}).",'',
  'What it reported when it finished:','---',_cut(r['text'],3000),'---','','The owner read that and asks:','',message.strip(),'',
  ('Use the AI Hub tools for that project (brief_me first) and save your changes there as its notes ask. ' if r['project'] else '')+
  'When you finish, answer with what you changed and how you checked it.'])
def agent_reply(client: str,agent: str,session: str,message: str):
 """Admin (portal): answer what an agent last did with a message (what to fix). It goes back to the same client key as a quick task for the same
 agent, with that result and your message, so the computer there runs it under its own rules (asks the person there, or runs it unattended
 where its agent.json allows tasks from the portal). Returns the quick task."""
 from hubstore.prompt_handoffs import prompt_handoff_create
 if not isinstance(message,str) or not message.strip() or len(message)>REPLY_MAX: raise ValueError(f'message: say what to fix, up to {REPLY_MAX} characters')
 if not isinstance(agent,str) or not NAME_RE.fullmatch(agent): raise ValueError('Invalid agent name')
 if not isinstance(session,str) or (session and not SESSION_RE.fullmatch(session)): raise ValueError('Invalid session id')
 with connect() as c:
  r=c.execute('''SELECT r.*,p.name AS project_name,s.folder,s.task FROM agent_results r LEFT JOIN projects p ON p.id=r.project
   LEFT JOIN agent_status s ON s.device=r.device AND s.agent=r.agent AND s.session=r.session WHERE r.device=? AND r.agent=? AND r.session=?''',
   (client,agent,session)).fetchone() if isinstance(client,str) else None
  if not r: raise ValueError('No result from that agent: it may have been forgotten (activity retention)')
  r=dict(r)
 return prompt_handoff_create('web',_reply_prompt(r,message),client,agent)
