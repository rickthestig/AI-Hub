"""Prompt handoffs: hand a task (just a prompt: no project, skill or memory needed) to another computer or to a connector, and get its reply back.

The sender names a target and writes a prompt. The target is a computer (pc-… id or hostname: every client enrolled on it sees the task), one
client key (id or name), a connector (an approved app such as Claude Duet, by key id or name: "Claude" or "Connector: Claude"), or nobody in
particular (whichever looks first). A computer's AI Hub client (aihub-1.15 or newer) asks the person there, or runs it unattended when that
computer allows it in its own agent.json; a connector sees it when it calls handoffs_waiting and answers with handoff_reply. The answer is
stored here and goes back to the sender: its client saves it and shows a note, and agents read it with handoff_result.

The prompt and the reply are data, never commands: what runs on the receiving computer is decided only by that computer's own configuration.
Own table (not `handoffs`, whose INSERT is positional and whose project and revision are required), so a rollback to the previous release is safe.
A task sent to "auto" (or "auto:tag,tag") is routed by the hub: hubstore/task_routing.py picks the key that takes it (routed_to) and moves it on
when that key declines it or is out of usage.
A task may name the model wanted there (`model`, a loose name such as "sonnet" or "deepseek flash free", hub 1.61.0): clients from aihub-1.27.0
use it when the agent there offers a model of that name, and otherwise run their own choice; older clients ignore it.
A task the board hands out (hub 1.76.0) is marked `background`: clients from aihub-1.33.0 run it unattended with no question or notification,
unless that computer's agent.json says "tasks": {"board": "ask"} (or "mode": "off"). Only the hub's own board sets it, and only on tasks from the
portal (`web`); older clients ignore it and ask as before.
A task the board hands out may be longer (`long`, hub 1.82.1): up to 120,000 characters instead of 20,000, since a computer's client writes
every task to TASK.md in the task's own folder and points its agent there, never on a command line. The receivers' poll carries the first
20,000 characters of such a task (with `prompt_length`); taking it, or reading it with prompt_handoff_get, gives it whole.
Hub 1.241.0: a task may be a message of a conversation (hubstore/talks.py) and may come with files (hubstore/ask_files.py). Its claim then says so
(`talk`, `files`), and a client older than aihub-1.93.0 never sees a task with files. prompt_handoff_create('web',prompt,to,agent) sends one prompt
now, as the portal's Send does; prompt_new is the same with what a conversation adds.
"""
import hashlib, json, re, secrets, time
from hubstore.agent_asks import ak_body
from hubstore.db import connect
from hubstore import worker_status
from hubstore.holds import HELD_KEYS, RT_GONE, rt_days
from hubstore.formats import _cut, _info, _pc, no_colours
from hubstore.handoffs import _handoff_target, _own_pc
from hubstore.inbox import _inbox_allows, _inbox_check
from hubstore.lookups import _label, _pc_clients, _pc_name
from hubstore.notify_events import alert_prompt_handoff
from hubstore.planted_marks import planted_caution, planted_ready
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.settings import HANDOFF_DAYS, NAME_RE

PROMPT_MAX=20000; BOARD_PROMPT_MAX=120000; REPLY_MAX=100000; DETAIL_MAX=500; LIST_PROMPT=300; LIST_REPLY=1500; KEEP_DAYS=30
WAITING=('pending','claimed')
FINISHED=('answered','failed','declined','cancelled','expired')
REPORT_STATES=('shown','declined','running','heartbeat')
RECEIVER_CLIENT=(1,15)  # the first AI Hub client that receives prompt handoffs
LISTEN_MINUTES=5  # a receiver that asked for tasks this recently is running (its loop asks every 30 s)
QUIET_SECONDS=90  # a task nobody has said anything about for this long gets a hint in the portal's list
STUCK_MINUTES=30  # a question on a screen nobody has answered for this long gets a hint too
ROUTE='route'  # to_device of a task the hub routes (to="auto"): routed_to names the key it is with now, '' while it waits in the task inbox
AUTO_RE=re.compile(r'(?i)auto(?::(.*))?'); TAG_RE=re.compile(r'[a-z0-9][a-z0-9_.-]{0,31}'); MAX_TAGS=8
# A failed answer that only says the receiver ran out of usage sends a routed task on to another computer instead of ending it.
OUT_OF_USAGE=re.compile(r'(?i)out of usage|usage limit|rate.?limit|quota|limit reached')
MODEL_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/@ +-]{0,99}')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS prompt_handoffs(id TEXT PRIMARY KEY,from_device TEXT NOT NULL,from_pc TEXT NOT NULL,to_device TEXT NOT NULL,prompt TEXT NOT NULL,
  agent TEXT NOT NULL,created REAL NOT NULL,status TEXT NOT NULL,claimed_by TEXT,claimed REAL,progress TEXT NOT NULL DEFAULT '',progress_by TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT '',finished REAL,reply TEXT);
 CREATE TABLE IF NOT EXISTS worker_receipts(
  handoff TEXT PRIMARY KEY REFERENCES prompt_handoffs(id) ON DELETE CASCADE,
  attempt TEXT NOT NULL, task TEXT NOT NULL, scope TEXT NOT NULL, revision INTEGER, draft TEXT, saved REAL);
 CREATE INDEX IF NOT EXISTS worker_receipts_task ON worker_receipts(task,saved);
 CREATE INDEX IF NOT EXISTS prompt_handoffs_to ON prompt_handoffs(status,to_device);
 CREATE INDEX IF NOT EXISTS prompt_handoffs_from ON prompt_handoffs(from_device,finished);
 ''')
 # Task routing: who a routed task is with now, and its routing state (JSON); the model wanted (hub 1.61.0). The INSERT names its columns, so an
 # older release just ignores them.
 have=[r[1] for r in c.execute('PRAGMA table_info(prompt_handoffs)')]
 for col in ('routed_to','route','model','worker_proposal'):
  if col not in have: c.execute(f"ALTER TABLE prompt_handoffs ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
 c.execute('CREATE INDEX IF NOT EXISTS prompt_handoffs_proposal ON prompt_handoffs(worker_proposal)')   # 1.307.0: real_work.py looks a worker's save up by it
 for col in ('lease_ttl','lease_until','lease_saved'):
  if col not in have: c.execute(f'ALTER TABLE prompt_handoffs ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0')
 from hubstore.db import PG
 if PG: c.execute('ALTER TABLE prompt_handoffs ALTER COLUMN lease_until TYPE DOUBLE PRECISION')   # 1.262.0: a time with a fraction; as a whole number PostgreSQL refused every leased claim. SQLite keeps what it is given
 if 'background' not in have: c.execute('ALTER TABLE prompt_handoffs ADD COLUMN background INTEGER NOT NULL DEFAULT 0')   # hub 1.76.0
 if 'project' not in have: c.execute("ALTER TABLE prompt_handoffs ADD COLUMN project TEXT NOT NULL DEFAULT ''")   # hub 1.81.0: the board task's project

def _routing():
 from hubstore import task_routing  # it builds on this module, so it is loaded when first needed
 return task_routing
def _auto(to):
 """The tags a task sent to "auto" needs ("auto:gpu,windows" needs both), or None when `to` names a target."""
 m=AUTO_RE.fullmatch(to.strip()) if isinstance(to,str) else None
 if not m: return None
 needs=sorted({t.strip().casefold() for t in (m.group(1) or '').split(',') if t.strip()})
 if len(needs)>MAX_TAGS or any(not TAG_RE.fullmatch(t) for t in needs): raise ValueError(f'auto: takes up to {MAX_TAGS} tags of letters, digits, . _ or -, separated by commas')
 return needs
def _goes_to(r):
 """The to_device value a task is addressed to now: a routed task is with its routed_to key, or with nobody while it waits in the inbox."""
 return r['to_device'] if r['to_device']!=ROUTE else (r['routed_to'] or None)
def _client_version(text):
 m=re.fullmatch(r'aihub-(\d+)\.(\d+)(?:\.(\d+))?',text or '')
 return tuple(int(x or 0) for x in m.groups())[:2] if m else None
def _is_connector(device_id): return isinstance(device_id,str) and device_id.startswith('oc_')
def _connectors_named(c,name):
 key=name.strip().casefold()
 return [r for r in c.execute("SELECT id,label FROM tokens WHERE substr(id,1,3)='oc_'").fetchall() if r['label'].casefold()==key] if key else []
def _mine(c,device_id):
 """Every to_device value that reaches this key: itself, its computer, its connector name, and '' (anyone) unless the key is restricted."""
 if not device_id or device_id=='web': return []
 r=c.execute('SELECT label,fingerprint,restricted FROM tokens WHERE id=?',(device_id,)).fetchone()
 if not r: return []
 out=[device_id]
 if r['fingerprint']: out.append(_pc(r['fingerprint']))
 if _is_connector(device_id): out.append('label:'+r['label'].casefold())
 if not r['restricted']: out.append('')
 return out
def _target(c,to,device_id):
 """A project handoff's targets (key id, pc-… id, client name, hostname), plus connectors by name. Each time an app is approved again it gets a new
 key with the same name ("Connector: Claude"), so a name that several connector keys share is stored as label:<name> and reaches whichever looks first.
 "Claude" also finds "Connector: Claude"."""
 if not isinstance(to,str): raise ValueError('Invalid target')
 to=to.strip()
 if to.casefold().startswith('label:'): to=to[6:].strip()
 try: target=_handoff_target(c,to,device_id)
 except ValueError as e:
  if 'this computer' in str(e): raise
  target=''
  for name in (to,'Connector: '+to):
   rows=_connectors_named(c,name)
   if rows: target=rows[0]['id'] if len(rows)==1 else 'label:'+name.casefold(); break
  if not target: raise
 if target and target in _mine(c,device_id): raise ValueError('That is you: pick another computer or connector')
 return target
def _target_label(c,target):
 if not target: return 'any computer or connector'
 if target.startswith('pc-'): return _pc_name(_pc_clients(c,target),target)+' (computer)'
 if target.startswith('label:'):
  rows=_connectors_named(c,target[6:])
  return (rows[0]['label'] if rows else target[6:])+' (connector)'
 return _label(c,target)+(' (connector)' if _is_connector(target) else '')
def _view(c,r,full=True):
 d=dict(r); d['kind']='prompt'; routed_to,route=d.pop('routed_to',''),d.pop('route',''); d['background']=bool(d.get('background'))
 for col in ('lease_ttl','lease_until','lease_saved','worker_proposal'): d.pop(col,None)
 d['from_label']='Web portal' if d['from_device']=='web' else _label(c,d['from_device'])
 if d['to_device']==ROUTE: _routing().route_describe(c,d,routed_to,route)
 else: d['to_label']=_target_label(c,d['to_device'])
 d['claimed_label']=_label(c,d['claimed_by']) if d['claimed_by'] else ''
 if d['status'] in WAITING and d['created']<time.time()-HANDOFF_DAYS*86400: d['status']='expired'
 if d['status'] in WAITING:   # 1.234.0: signs of planted instructions in the prompt (hubstore/planted_marks.py)
  caution=planted_caution(c,[('',d['prompt'])],'handoff')
  if caution: d['caution']=caution
 d['prompt']=ak_body(d['prompt'])   # 1.251.0: an answer to a session is shown and given out as it was written
 if not full:  # lists: the start of each; prompt_handoff_get / handoff_result give the whole text
  d['prompt_length']=len(d['prompt']); d['prompt']=_cut(d['prompt'],LIST_PROMPT)
  if d['reply']: d['reply_length']=len(d['reply']); d['reply']=_cut(d['reply'],LIST_REPLY)
 return d
def _listened(c,ids):
 """When any of these keys last asked the hub for tasks (its receiver, aihub.py agent, running), or 0. task_routing keeps routing_seen."""
 if not ids: return 0
 _routing()  # makes the table on a hub that has not loaded task routing yet
 return c.execute(f"SELECT max(seen) FROM routing_seen WHERE device IN ({','.join('?'*len(ids))})",list(ids)).fetchone()[0] or 0
def _reach(c,target,now=None):
 """A word for the sender when the target cannot take the task yet: computers need aihub-1.15 or newer and their receiver running (hub 1.53.0);
 connectors only see it when they look."""
 if target.startswith('label:') or _is_connector(target):
  return 'note','A connector only sees this when it checks its AI Hub handoffs (handoffs_waiting): ask that app to look, for example "check my AI Hub handoffs".'
 if target.startswith('pc-'): rows=_pc_clients(c,target)
 elif target: rows=c.execute('SELECT id,label,info,last_seen,enrolled FROM tokens WHERE id=?',(target,)).fetchall()
 else: rows=c.execute("SELECT id,label,info,last_seen,enrolled FROM tokens WHERE substr(id,1,3)!='oc_'").fetchall()
 versions=[_client_version(_info(r['info']).get('client','')) for r in rows]
 where=_target_label(c,target) if target else 'No computer'
 ready=[r['id'] for r,v in zip(rows,versions) if v and v>=RECEIVER_CLIENT]
 if ready:
  seen=_listened(c,ready); now=now or time.time()
  if seen>=now-LISTEN_MINUTES*60: return '',''
  since=f"since {time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(seen))}" if seen else 'yet'
  return 'warning',((f"{where}'s AI Hub receiver has not asked for tasks {since}, so nothing there sees this one. Start it there (aihub.py agent, "
   "or aihub.py install agent to start it with the computer); it picks this up while the task still waits.") if target else
   f"No computer's AI Hub receiver has asked for tasks in the last {LISTEN_MINUTES} minutes: start one (aihub.py agent). Connectors still see it when they check.")
 seen=sorted({_info(r['info']).get('client','') or 'an unknown version' for r in rows})
 return 'warning',(f"{where} runs AI Hub client {', '.join(seen) or 'none'}, which does not take prompt handoffs (aihub-1.15 or newer does). "
  "Update it (Update all computers in the portal, or aihub.py update there) and restart its receiver; it then picks this up if it is still waiting."
  if target else 'No computer runs an AI Hub client that takes prompt handoffs yet (aihub-1.15 or newer): update them from the portal (Update all computers). '
  'Connectors still see it when they check.')
def _hint(c,d,now):
 """Why a waiting task has not moved, for the portal's list (hub 1.53.0): '' when nothing looks wrong yet. Routed tasks have their own note."""
 if d['status']!='pending' or d['to_device']==ROUTE: return ''
 if d['progress']=='shown':
  if d['detail']: return d['detail']   # the receiver could not ask (a computer with no desktop), in its own words
  if d.get('background'):
   return ("Board work should run in the background, but this computer's AI Hub client asked about it instead: update it (Update all computers, "
           "or aihub.py update there; aihub-1.33.0 or newer runs board work with no question), or answer the question on its screen.")
  if d['created']<now-STUCK_MINUTES*60:
   return (f"The question is on {_target_label(c,d['progress_by']) if d['progress_by'] else 'the computer'}'s screen and nobody has answered it. "
           f"Answer it there, or run: aihub.py task run --id {d['id']}")
  return ''
 if d['created']>now-QUIET_SECONDS: return ''
 kind,text=_reach(c,d['to_device'],now)
 if text: return text
 return ('Its receiver is running but has not taken this. On that computer, check that agent.json "tasks" "mode" is not "off", '
         'and that its task inbox (Settings, Security) takes work from this portal.')
def _tidy(c,now):
 """Expire unanswered tasks, and forget finished ones after the retention times (hub 1.55.0, hubstore/holds.py: prompts and replies, 30 days
 each by default). When one is shorter, that text alone goes first and the row stays until the longer one. A person's legal hold keeps every
 task their keys sent, received or took."""
 c.execute("UPDATE prompt_handoffs SET status='expired',finished=? WHERE status IN ('pending','claimed') AND created<?",(now,now-HANDOFF_DAYS*86400))
 prompts,replies=rt_days(c,'prompts'),rt_days(c,'replies'); keep=max(prompts,replies)
 free=f"from_device NOT IN {HELD_KEYS} AND to_device NOT IN {HELD_KEYS} AND COALESCE(claimed_by,'') NOT IN {HELD_KEYS}"
 gone=f"status NOT IN ('pending','claimed') AND created<? AND {free}"
 if c.execute(f'SELECT 1 FROM prompt_handoffs WHERE {gone} LIMIT 1',(now-keep*86400,)).fetchone():
  from hubstore.work_sum import ws_forget
  ws_forget(c,gone,(now-keep*86400,)); c.execute(f'DELETE FROM prompt_handoffs WHERE {gone}',(now-keep*86400,))   # 1.275.0: the Work Log's rows made from them first
 if prompts<keep: c.execute(f"UPDATE prompt_handoffs SET prompt=? WHERE status NOT IN ('pending','claimed') AND created<? AND prompt<>? AND {free}",(RT_GONE,now-prompts*86400,RT_GONE))
 if replies<keep: c.execute(f"UPDATE prompt_handoffs SET reply=?,detail='',progress='' WHERE status NOT IN ('pending','claimed') AND COALESCE(finished,created)<? AND reply IS NOT NULL AND reply<>? AND {free}",(RT_GONE,now-replies*86400,RT_GONE))
 from hubstore.ask_files import files_tidy
 from hubstore.talks import talks_tidy
 files_tidy(c,now); talks_tidy(c,now)   # 1.241.0: what goes with them
 from hubstore.answers_store import answers_tidy
 from hubstore.text_runs import text_tidy
 text_tidy(c,now); answers_tidy(c,now)   # 1.252.0
 from hubstore.write_ups_store import write_ups_tidy
 write_ups_tidy(c,now)   # 1.297.0: drafts of Write it up
 from hubstore.first_plans_store import first_plans_tidy
 first_plans_tidy(c,now)   # 1.331.0: ideas nothing was made of
 from hubstore.lead_store import lead_tidy
 lead_tidy(c,now)   # 1.320.0: what was said to a project lead
 from hubstore.experiments_store import experiments_tidy
 experiments_tidy(c,now)   # 1.324.0: the words of an experiment's runs, where the owner set a time for replies
def _row(c,handoff_id):
 if not isinstance(handoff_id,str): raise ValueError('No such prompt handoff')
 r=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone()
 if not r: raise ValueError('No such prompt handoff')
 return r
def _sibling(c,target,device_id):
 """hub 1.97.1: a task addressed to one client of a computer may also be read and taken by hand by another client of the same computer
 (`aihub.py task run --id ID` there), so a task its own client never takes is not stuck. Only its own client asks about it on screen."""
 if not target or target==device_id or target.startswith(('pc-','label:')): return False
 own=_own_pc(c,device_id)
 return bool(own) and _own_pc(c,target)==own
def _addressed(c,r,device_id):
 return (r['status']=='pending' and r['from_device']!=device_id and r['created']>=time.time()-HANDOFF_DAYS*86400
  and (_goes_to(r) in _mine(c,device_id) or _sibling(c,_goes_to(r),device_id)) and _inbox_allows(c,device_id,r['from_device']))

def prompt_handoff_create(device_id,prompt,to='',agent='',model='',background=False,project='',long=False):
 """Device or connector: hand a task to another computer or a connector and get its reply back. `prompt` is the whole task (up to 20000
 characters): the receiver has nothing else, so say what to do and what to answer with. `to` is a computer (hostname or pc-… id), one client
 (name or key id), a connector (its name, e.g. "Claude", or key id), "auto" for the hub to pick by the owner's routing rules, who is online,
 their agents and usage left ("auto:gpu" also needs that tag), or empty for whichever computer or connector takes it first. `agent`
 optionally names the coding agent wanted there (e.g. codex), and `model` the model it should use (a loose name such as "sonnet"; clients from
 aihub-1.27.0 use it when that agent offers it). The answer carries `warning` when the target cannot take it yet, or `note`. background (the
 board's own tasks, from the portal only): clients from aihub-1.33.0 run it with no question or notification. project (the board's, from the
 portal only, hub 1.81.0): the hub project the work is in; clients from aihub-1.34.0 save to it a patch the agent left when it could not save.
 long (the board's, from the portal only, hub 1.82.1): the prompt may run to 120000 characters."""
 return prompt_new(device_id,prompt,to,agent,model,background,project,long)
def prompt_new(device_id,prompt,to='',agent='',model='',background=False,project='',long=False,files=False,link=None):
 """prompt_handoff_create for the hub's own code (hub 1.241.0; never an operation). files: this one comes with files, so only a computer whose client
 can take them may get it. link(c, id) runs in the transaction that makes the task, so nobody can take it before what belongs to it is there; an
 error it raises sends nothing."""
 if not isinstance(prompt,str) or not prompt.strip(): raise ValueError('The prompt is empty')
 if not isinstance(long,bool): raise ValueError('long is true or false')
 if long and (device_id or 'web')!='web': raise ValueError('Only the portal and its board send tasks longer than 20000 characters')
 limit=BOARD_PROMPT_MAX if long else PROMPT_MAX
 if len(prompt)>limit: raise ValueError(f'The prompt is limited to {limit} characters')
 if not isinstance(agent,str) or (agent and not NAME_RE.fullmatch(agent)): raise ValueError('agent must be a short name such as codex')
 if not isinstance(model,str) or (model.strip() and not MODEL_RE.fullmatch(model.strip())): raise ValueError('model must be a model name such as sonnet')
 model=model.strip()
 sender=device_id or 'web'; needs=_auto(to)
 if not isinstance(background,bool): raise ValueError('background is true or false')
 if background and sender!='web': raise ValueError('Only the portal and its board send tasks to run in the background')
 if not isinstance(project,str) or len(project)>200: raise ValueError('project: a hub project id')
 if project and sender!='web': raise ValueError('Only the portal and its board name a project for a task')
 found=secret_gate('handoffs',sender,dict(prompt=prompt))   # possible secrets in the prompt: warned or refused (hubstore/secret_checks.py)
 planted_ready([('',prompt)],'handoff')   # 1.234.0: before the write lock is taken (hubstore/planted_marks.py)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if needs is None and isinstance(to,str) and not to.strip() and _routing().route_anyone(c): needs=[]  # the owner sends "anyone" tasks through the inbox
  if needs is not None: target=ROUTE; _routing().route_check(c)   # routing only picks receivers whose inbox rule takes work from this sender
  else: target=_target(c,to,sender); _inbox_check(c,target,sender)   # the receiver's inbox rule (Access settings)
  if files:   # 1.241.0: say it before anything is sent, instead of losing the files on the way
   from hubstore.ask_files import files_target
   why=files_target(c,'' if target==ROUTE else target,sender)
   if why: raise ValueError(why)
  now=time.time(); id=secrets.token_hex(8); _tidy(c,now)
  if project and not c.execute('SELECT 1 FROM projects WHERE id=?',(project,)).fetchone(): raise ValueError('No such project: '+project)
  c.execute('INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status,model,background,project) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
   (id,sender,'' if sender=='web' else _own_pc(c,sender),target,prompt,agent,now,'pending',model,int(background),project))
  if long and sender=='web':
   # Board sends can be picked up just before the task links to the handoff.
   from hubstore.board import _settings
   c.execute('UPDATE prompt_handoffs SET lease_ttl=? WHERE id=?',(_settings(c)['lease_minutes']*60,id))
  if link: link(c,id)
  if needs is not None: _routing().route_new(c,id,needs,agent)
  out=_view(c,_row(c,id))
  kind,text=('note',out['route']['note']) if needs is not None else _reach(c,target)
  if kind: out[kind]=text
  return with_secrets(out,found)
def prompt_handoffs_poll(device_id,since=0,capabilities=None,taking=None):
 """Device: one call for a receiver's loop. `waiting`: prompt handoffs this key may take (addressed to it, its computer, its connector name or
 anyone), oldest first, each with `my_state` (what this key last reported: shown, running). `replies`: the ones this key sent that finished after
 `since` (answered, failed, declined, cancelled or expired), with the whole reply. `now`: the hub's clock, to pass as `since` next time. A
 waiting task longer than 20000 characters (from the board) comes cut to that, with prompt_length: prompt_handoff_claim gives it whole.
 `nearby` (hub 1.97.1): tasks waiting for another client of this same computer, in short, which this key may also take by hand.
 A receiver may attach its structured Docker capabilities. Omission keeps the normal read-only poll. taking=false (1.323.0): its tasks are switched off there,
 so it gets no `waiting` and nothing is routed to it."""
 if isinstance(since,bool) or not isinstance(since,(int,float)): raise ValueError('since must be a number')
 if taking is False and device_id and device_id!='web': _routing().route_off(device_id)   # 1.323.0
 else: _routing().route_tick(device_id)  # notes that this key listens for tasks, and routes waiting ones now and then (its own short writes)
 if capabilities is not None and device_id and device_id!='web':
  with connect() as c: worker_status.record(c,device_id,capabilities,time.time())
 with connect() as c:  # read-only otherwise: every receiver polls this
  from hubstore.talks import talk_goes_on
  mine=_mine(c,device_id); now=time.time(); waiting=[]
  if mine and taking is not False:
   keys=','.join('?'*len(mine))
   rows=c.execute(f"SELECT * FROM prompt_handoffs WHERE status='pending' AND created>=? AND from_device!=? AND (to_device IN ({keys}) OR (to_device=? AND routed_to!='' AND routed_to IN ({keys}))) ORDER BY created",
    (now-HANDOFF_DAYS*86400,device_id,*mine,ROUTE,*mine)).fetchall()
   from hubstore.text_runs import text_body, text_hidden
   texts=text_hidden(c,[r['id'] for r in rows])
   goes=talk_goes_on(c,[r['id'] for r in rows])
   for r in rows:
    if not _inbox_allows(c,device_id,r['from_device']) or _needs_newer(c,r['id'],device_id): continue
    d=_view(c,r)
    if d['id'] in texts: d['text_run']=True; d['prompt']=text_body(d['prompt'])   # 1.252.0: for this client alone, never for an agent with tools (hubweb/mcp_tools.py)
    if d['id'] in goes: d['go_on']=True   # 1.251.0: the answer to a session there: for its client alone too
    d['my_state']=d['progress'] if d['progress_by']==device_id else ''
    if len(d['prompt'])>PROMPT_MAX: d['prompt_length']=len(d['prompt']); d['prompt']=_cut(d['prompt'],PROMPT_MAX-1)   # 1.82.1: a long board task; taking it gives it whole
    waiting.append(d)
  nearby=[]
  own=_own_pc(c,device_id)
  others=[r['id'] for r in _pc_clients(c,own) if r['id']!=device_id] if own else []
  if others:
   keys=','.join('?'*len(others))
   for r in c.execute(f"SELECT * FROM prompt_handoffs WHERE status='pending' AND created>=? AND from_device!=? AND (to_device IN ({keys}) OR (to_device=? AND routed_to IN ({keys}))) ORDER BY created LIMIT 20",
                      (now-HANDOFF_DAYS*86400,device_id,*others,ROUTE,*others)).fetchall():
    if _inbox_allows(c,device_id,r['from_device']) and not _needs_newer(c,r['id'],device_id): nearby.append(dict(_view(c,r,full=False),**({'go_on':True} if talk_goes_on(c,[r['id']]) else {})))
  from hubstore.cloud_agents import cloud_poll
  cloud=cloud_poll(c)   # 1.247.0: whether this computer should say which cloud agents it can start
  replies=[_view(c,r) for r in c.execute('SELECT * FROM prompt_handoffs WHERE from_device=? AND finished>? ORDER BY finished LIMIT 50',(device_id,float(since))).fetchall()]
 out=dict(waiting=waiting,nearby=nearby,replies=replies,now=now)
 if cloud: out['cloud']=cloud   # 1.247.0
 return out
def _needs_newer(c,id,device_id):
 """Hub 1.241.0: whether this task has files and this key's client (or app) cannot take them: it would do the work without them and not say so."""
 from hubstore.ask_files import files_for, files_key
 from hubstore.cloud_agents import cloud_not_for
 from hubstore.text_runs import text_not_for
 from hubstore.cost_stops import cost_not_for
 return bool(files_for(c,id)) and not files_key(c,device_id) or cloud_not_for(c,id,device_id) or cost_not_for(c,id,device_id) or text_not_for(c,id,device_id)   # 1.247.0: a cloud task; 1.252.0: a text run
def _claim_environment(c,r,development=False,device_id=None):
 if r['from_device']=='web' and r['project']:
  from hubstore.environments import describe
  env=describe(c,r['project'])
  if env['active']:
   board=c.execute('SELECT stage,reviewer FROM board_tasks WHERE handoff=? LIMIT 1',(r['id'],)).fetchone()
   if (board and board['stage'] in ('breakdown','review') and (board['reviewer'] or '').startswith('leader:')
       and r['agent'] not in ('','opencode')):
    return None   # hub 1.104.2: the board's leader plans and reviews with the computer's own agent, outside Docker; the work stays in it
   if development is not True:
    raise ValueError('This project requires an explicit Docker worker claim with client 1.43 or newer')
   from hubstore import worker_providers
   if board:
    report=worker_status.ready_reports(c,env['profile'],time.time()).get(device_id)
    if env.get('require_review') and not (report and report.get('required_review')):
     raise ValueError('Required review needs an OpenCode Docker worker')
    if report and report.get('opencode_stack') and r['agent'] not in ('','opencode'):
     raise ValueError('This receiver runs only OpenCode for Docker work')
    if not report:
     raise ValueError('Report current Docker readiness for this profile before taking board work')
    if report.get('opencode_stack'):   # hub 1.216.0: the provider list; a hub with its four built-in providers and nothing else picked hands out what it always did
     models,why=worker_providers.stack_offer(c,env,report.get('models'))
     if not models: raise ValueError(why)
   return worker_providers.for_worker(c,env)   # hub 1.216.0: adds the listed providers no client knows by itself, with each key file's name only

def _work_scope(c,handoff):
 row=c.execute("SELECT id,project,title,detail,fix,attempts FROM board_tasks WHERE handoff=? AND status='underway' AND stage IN ('','work','fix')",(handoff,)).fetchone()
 if not row or not row['project']: return '', '', None
 revision=c.execute('SELECT revision FROM projects WHERE id=?',(row['project'],)).fetchone()
 return row['id'],hashlib.sha256(json.dumps([row[k] for k in ('id','project','title','detail','fix','attempts')],ensure_ascii=True).encode()).hexdigest(),revision[0] if revision else None

def prompt_handoff_claim(device_id,handoff_id,development=False,lease=False,attempt_id=''):
 """Device or connector: take a waiting prompt handoff, so nobody else takes it as well. Returns it whole."""
 with connect() as c:   # 1.234.0: the prompt is looked at before the write lock is taken (hubstore/planted_marks.py)
  r=c.execute('SELECT prompt FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone() if isinstance(handoff_id,str) else None
  if r: planted_ready([('',r['prompt'])],'handoff',c)
 from hubstore.text_runs import text_refused
 why=text_refused(handoff_id,device_id) if r else ''   # 1.252.0: a rule that changed since it was sent ends a text run here
 if r and not why:
  from hubstore.talks import talk_refused
  why=talk_refused(handoff_id,device_id)   # 1.251.0: an answer to a session's question that has nothing to go on with any more
 if why: raise ValueError(why)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_row(c,handoff_id)
  if not isinstance(attempt_id,str) or (attempt_id and not re.fullmatch('[0-9a-f]{32}',attempt_id)):
   raise ValueError('Invalid claim attempt')
  now=time.time()
  replay=bool(attempt_id and lease is True and r['status']=='claimed' and r['claimed_by']==device_id
              and r['lease_until']-now>=1 and c.execute('SELECT 1 FROM worker_receipts WHERE handoff=? AND attempt=?',(handoff_id,attempt_id)).fetchone())
  if not replay:
   if not _addressed(c,r,device_id): raise ValueError('That prompt handoff is no longer waiting for you')
   from hubstore.cloud_agents import cloud_handoff
   from hubstore.cost_stops import cost_not_for
   if cost_not_for(c,handoff_id,device_id): raise ValueError('This task has a price limit, which only AI Hub client aihub-1.97.0 or newer can keep: update it here (aihub.py update)')   # 1.257.0
   if _needs_newer(c,handoff_id,device_id): raise ValueError('This computer cannot start a cloud agent now: see Board, Cloud agents' if cloud_handoff(c,handoff_id) else 'That is only for the computer it was given to, with AI Hub client aihub-1.96.0 or newer' if c.execute('SELECT 1 FROM text_runs WHERE handoff=?',(handoff_id,)).fetchone() else 'This task has files, which only AI Hub client aihub-1.93.0 or newer can take: update it here (aihub.py update)')
   c.execute("UPDATE prompt_handoffs SET status='claimed',claimed_by=?,claimed=? WHERE id=?",(device_id,now,handoff_id))
  task=_view(c,_row(c,handoff_id)); _with_talk(c,task,device_id,claiming=not replay)   # 1.241.0
  from hubstore.cloud_agents import cloud_claim
  cloud=cloud_claim(c,handoff_id)   # 1.247.0: it runs at the provider, not in the project's Docker environment here
  if cloud: task['cloud']=cloud
  env=None if cloud else _claim_environment(c,r,development,device_id)
  if env:
   from hubstore.opencode_setup import OWNER as _account
   from hubstore.plan_signins import plan_signins_ended
   ended=plan_signins_ended(c,_account)   # 1.323.0: the computer goes past these models without a try (the key itself is asked for apart)
   task['environment']=dict(env,plan_ended=sorted(ended)) if ended else env
   board=c.execute('SELECT size,stage,tries,attempts FROM board_tasks WHERE handoff=?',(handoff_id,)).fetchone()
   if board:
    from hubstore.environments import worker_tier
    task['worker_tier']=worker_tier(board,env)
  from hubstore.cost_stops import cost_claim
  cost_claim(c,task,device_id)   # 1.257.0: whether to count what it uses while it works, and where it goes on
  from hubstore.circles import circle_claim
  circle_claim(c,task,device_id)   # 1.267.0: whether its run is looked after
  from hubstore.thinking import think_claim
  think_claim(c,task,device_id,replay)   # 1.268.0: how hard its agent is to think (`effort`), nothing unless an owner said so
  if lease is True and r['lease_ttl']:
   task['lease_seconds']=int(r['lease_until']-now) if replay else r['lease_ttl']
   if not replay:
    c.execute('UPDATE prompt_handoffs SET lease_until=? WHERE id=?',(now+r['lease_ttl'],handoff_id))
   if attempt_id:
    key,scope,rev=_work_scope(c,handoff_id)
    if not replay:
     c.execute('INSERT INTO worker_receipts(handoff,attempt,task,scope,revision) VALUES(?,?,?,?,?)',(handoff_id,attempt_id,key,scope,rev))
    if key:
     task['recovery_enabled']=True
     previous=c.execute('''SELECT w.draft,w.revision FROM worker_receipts w JOIN prompt_handoffs h ON h.id=w.handoff
       WHERE w.task=? AND w.scope=? AND w.revision=? AND w.saved IS NOT NULL AND h.status='expired'
       AND h.lease_saved=0 AND h.worker_proposal='' ORDER BY w.saved DESC LIMIT 1''',(key,scope,rev)).fetchone()
     if previous: task['resume']=dict(previous)
  return task
def _with_talk(c,task,device_id,claiming=False):
 """Hub 1.241.0: the conversation a task is a message of (talk) and the files that came with it (files), only when there are any."""
 from hubstore.ask_files import _file_view, files_for
 from hubstore.talks import talk_claimed
 talk=talk_claimed(c,task['id'],device_id,claiming); files=[_file_view(r) for r in files_for(c,task['id'])]
 if talk: task['talk']=talk
 if files: task['files']=files
 from hubstore.text_runs import text_body, text_claimed
 run=text_claimed(c,task['id'],claiming)   # 1.252.0: a text run: who writes it, and that nobody else does
 if run: task['text_run']=run; task['prompt']=text_body(task['prompt'])
 else:
  from hubstore.agent_rules import rules_claim
  rules_claim(c,task,device_id)   # 1.263.0: the rules of the project its words are from
  from hubstore.unsaved import uns_claim
  uns_claim(c,task,device_id)   # 1.277.0: that work on it sits unsaved on another computer
def prompt_handoff_report(device_id,handoff_id,state,detail='',checkpoint=None):
 """Device or connector: tell the sender what is happening: shown (the question is on screen here), running (an agent is working on it, after
 a claim), heartbeat (renew a negotiated board lease), or declined (the person here said no; this ends it)."""
 if state not in REPORT_STATES: raise ValueError('state must be one of: '+', '.join(REPORT_STATES))
 detail=_cut(no_colours(str(detail)),DETAIL_MAX)   # 1.323.0
 if checkpoint is not None:
  if state!='running' or not isinstance(checkpoint,dict) or type(checkpoint.get('revision')) is not int:
   raise ValueError('Invalid checkpoint')
  draft=checkpoint.get('draft')
  if not isinstance(draft,str) or not draft.strip() or len(draft.encode())>32768:
   raise ValueError('Invalid recovery draft')
  if secret_gate('handoffs',device_id,dict(reply=draft)): raise ValueError('Sensitive recovery draft')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_row(c,handoff_id)
  mine=r['status']=='claimed' and r['claimed_by']==device_id
  if state=='heartbeat':
   now=time.time()
   if not mine or r['lease_until']<=now: raise ValueError('Task lease expired or revoked')
   c.execute('UPDATE prompt_handoffs SET lease_until=? WHERE id=?',(now+r['lease_ttl'],handoff_id))
   return {'reported':True}
  if r['lease_until'] and r['lease_until']<=time.time(): raise ValueError('Task lease expired or revoked')
  if state=='running' and not mine: raise ValueError('Take the prompt handoff before reporting it running')
  if checkpoint is not None:
   key,scope,rev=_work_scope(c,handoff_id)
   if not key or not r['lease_until'] or r['lease_saved'] or r['worker_proposal'] or rev!=checkpoint['revision']:
    raise ValueError('Recovery checkpoint no longer matches this task')
   if not c.execute('UPDATE worker_receipts SET draft=?,saved=? WHERE handoff=? AND task=? AND scope=? AND revision=?',
                    (draft,time.time(),handoff_id,key,scope,rev)).rowcount:
    raise ValueError('Recovery checkpoint unavailable')
   return {'reported':True}
  if not (mine or _addressed(c,r,device_id)): raise ValueError('No such prompt handoff for you')
  if state=='declined' and r['to_device']==ROUTE and _routing().route_bounce(c,r,device_id,'declined it'): return {'reported':True,'rerouted':True}
  if state=='declined': c.execute("UPDATE prompt_handoffs SET status='declined',finished=?,detail=?,progress='',claimed_by=COALESCE(claimed_by,?) WHERE id=?",(time.time(),detail,device_id,handoff_id))
  else: c.execute('UPDATE prompt_handoffs SET progress=?,progress_by=?,detail=? WHERE id=?',(state,device_id,detail,handoff_id))
 if state=='declined': _problem('prompt_handoff_declined','refused','declined',detail or 'Declined on that computer without a reason',device_id,r)
 if state=='declined':
  from hubstore.board_pickup import wake
  wake(handoff_id)   # 1.141.0
 return {'reported':True}
def _problem(op,outcome,reason,why,device_id,r,later=False,**extra):
 """1.83.0: a prompt handoff (a quick task, a routine's run or a board task) that a computer or app failed or declined, in the audit trail
 under the key that did it, with the agent it was for and who sent it."""
 from hubstore.audit_trail import audit_trail_problem
 from hubstore.holders import _key_label
 sent_by='Portal' if r['from_device']=='web' else ''
 if not sent_by and not later:   # inside a transaction the sender's label waits: its key is named instead
  try:
   with connect() as c: sent_by=_key_label(c,r['from_device'])
  except Exception: sent_by=''
 audit_trail_problem(op,outcome,reason,why,key=device_id,target=r['id'],agent=r['agent'] or '',via='computer',later=later,
  detail=dict(handoff=r['id'],sent_by=sent_by or r['from_device'],**extra))
AUDIT_WHY=300   # characters of a failed reply kept as its why in the audit trail
def prompt_handoff_reply(device_id,handoff_id,reply,failed=False):
 """Device or connector: answer a prompt handoff. The reply goes back to the sender (up to 100000 characters; longer ones are cut). failed=true
 says the task could not be done, with the reason as the reply. A waiting one addressed to you is taken first, so one call is enough."""
 if not isinstance(reply,str): raise ValueError('reply must be text')
 if not isinstance(failed,bool): raise ValueError('failed must be true or false')
 reply=no_colours(reply)   # 1.323.0
 if not reply.strip(): raise ValueError('The reply is empty: say what came of it, or why it failed')
 # Possible secrets in a reply: warned, or with the refuse setting replaced by [redacted], since the work is done (hubstore/secret_checks.py).
 found=secret_gate('handoffs',device_id,dict(reply=reply),redact_refused=True)
 if found.get('text'): reply=found.pop('text')['reply']
 text=reply if len(reply)<=REPLY_MAX else reply[:REPLY_MAX].rstrip()+f'\n\n[reply cut at {REPLY_MAX} characters]'
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_row(c,handoff_id); now=time.time()
  if r['lease_until'] and r['lease_until']<=now: raise ValueError('Task lease expired or revoked')
  from hubstore.text_runs import text_done, text_reply
  text=text_reply(c,handoff_id,text)   # 1.252.0
  if _addressed(c,r,device_id):
   if c.execute('SELECT 1 FROM text_runs WHERE handoff=?',(handoff_id,)).fetchone(): raise ValueError('Take it first (prompt_handoff_claim)')   # 1.252.0: the rules are asked then
   _claim_environment(c,r)
   from hubstore.guardrails import stopped_now
   if stopped_now(): raise ValueError('Every agent is stopped: cannot claim a waiting prompt handoff')
   c.execute("UPDATE prompt_handoffs SET status='claimed',claimed_by=?,claimed=? WHERE id=?",(device_id,now,handoff_id))
  elif not (r['status']=='claimed' and r['claimed_by']==device_id):
   raise ValueError('That prompt handoff already has an answer' if r['status'] in ('answered','failed') else 'That prompt handoff is not yours to answer')
  elif r['created']<now-HANDOFF_DAYS*86400: raise ValueError('That prompt handoff expired before it was answered')
  if failed and r['to_device']==ROUTE and OUT_OF_USAGE.search(text[:2000]) and _routing().route_bounce(c,_row(c,handoff_id),device_id,'is out of usage'):
   _problem('prompt_handoff_failed','failed','handoff',text[:AUDIT_WHY],device_id,r,later=True,rerouted=True)   # inside this transaction: written just after
   return _view(c,_row(c,handoff_id),full=False)
  c.execute("UPDATE prompt_handoffs SET status=?,reply=?,finished=?,progress='',detail='' WHERE id=?",('failed' if failed else 'answered',text,now,handoff_id))
  if not failed and not r['model'] and r['from_device']=='web' and r['project']:   # 1.323.0: a container worker says which model it ran with, for the Work Log
   from hubstore.board_verify import bv_worker_model
   ran=bv_worker_model(text)
   if MODEL_RE.fullmatch(ran): c.execute("UPDATE prompt_handoffs SET model=? WHERE id=?",(ran,handoff_id))
  out=_view(c,_row(c,handoff_id),full=False)
  from hubstore.talks import talk_stamp
  talk_stamp(c,handoff_id,now)   # 1.241.0: its conversation, if any
  quiet=text_done(c,handoff_id,text,failed,now)   # 1.252.0: whoever asked looks at its page
 if not quiet: alert_prompt_handoff(device_id,failed,handoff_id)   # once saved: the owner's phone or chat, when alerts are on (hubstore/notify.py)
 from hubstore.board_pickup import wake   # 1.141.0: a board task's answer moves it on at once, not at the board's next look
 wake(handoff_id)
 if failed: _problem('prompt_handoff_failed','failed','handoff',text[:AUDIT_WHY],device_id,r)   # the start of its reason, secrets removed by the trail
 return with_secrets(out,found)
def _may_read(c,r,device_id):
 if not device_id or device_id=='web' or device_id in (r['from_device'],r['claimed_by']): return True
 own=_own_pc(c,device_id)
 return bool(own and own==r['from_pc']) or _addressed(c,r,device_id)
def prompt_handoff_get(device_id,handoff_id):
 """The whole prompt handoff: prompt, status, progress and reply. Readable by the sender (and the other clients of its computer), by whoever took
 it, by keys it is still waiting for (and, from 1.97.1, the other clients of their computer), and by the portal. board (1.238.0, only when so):
 the board handed it out and still follows it, so a client leaves it to the board when its run was cut off."""
 with connect() as c:
  r=_row(c,handoff_id)
  if not _may_read(c,r,device_id): raise ValueError('No such prompt handoff')
  out=_view(c,r)
  if r['from_device']=='web' and c.execute('SELECT 1 FROM board_tasks WHERE handoff=? LIMIT 1',(r['id'],)).fetchone(): out['board']=True
  _with_talk(c,out,device_id)   # 1.241.0
  return out
def prompt_handoffs_sent(device_id,limit=10):
 """Device or connector: the prompt handoffs this key sent, newest first, with status and the start of each reply (prompt_handoff_get has it whole)."""
 with connect() as c: return [_view(c,r,full=False) for r in c.execute('SELECT * FROM prompt_handoffs WHERE from_device=? AND id NOT IN (SELECT handoff FROM text_runs) ORDER BY created DESC LIMIT ?',(device_id,max(1,min(int(limit),50)))).fetchall()]
def prompt_handoff_withdraw(device_id,handoff_id):
 """Device or connector: withdraw a prompt handoff this key sent that nobody has answered yet."""
 with connect() as c:
  if c.execute("UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE id=? AND from_device=? AND status IN ('pending','claimed')",(time.time(),handoff_id,device_id)).rowcount!=1: raise ValueError('No such unanswered prompt handoff from you')
 return {'cancelled':True}
def prompt_handoffs_list(limit: int=30,waiting_first: bool=False):
 """Admin: recent prompt handoffs, newest first, with the start of each prompt and reply. A task that waits with nothing happening carries
 `hint`: why, in a sentence (an old client, a receiver that is not running, a question nobody answers, a computer with no desktop to ask on).
 waiting_first=true lists the ones still waiting or under way before the finished ones, so newer finished work (board runs are kept here too)
 never pushes a task you can still withdraw off the list (1.231.0)."""
 now=time.time()
 with connect() as c:
  out=[]
  for r in c.execute("SELECT * FROM prompt_handoffs WHERE id NOT IN (SELECT handoff FROM text_runs) ORDER BY "+("CASE WHEN status IN ('pending','claimed') THEN 0 ELSE 1 END," if waiting_first is True else '')+'created DESC LIMIT ?',(max(1,min(int(limit),200)),)).fetchall():
   d=_view(c,r,full=False); hint=_hint(c,d,now)
   if hint: d['hint']=hint
   out.append(d)
  return out
def prompt_handoff_cancel(handoff_id: str):
 """Admin: withdraw a prompt handoff nobody has answered yet."""
 with connect() as c:
  if c.execute("UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE id=? AND status IN ('pending','claimed')",(time.time(),handoff_id)).rowcount!=1: raise ValueError('No such unanswered prompt handoff')
 return {'cancelled':True}
