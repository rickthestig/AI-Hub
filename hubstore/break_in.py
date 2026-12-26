"""Break-in test (hub 1.325.0, client aihub-1.104.0; docs/break-in-test.md): an agent attacks a sealed copy of a project's own app on one of the owner's computers,
proves each hole with web requests that can be sent again, and says how to fix it. client/aihubclient/break_in.py runs it, break_in_box.py is the sealed box.

- Off until an owner switches it on for a project (bi_projects), with who thinks for it, about how many dollars one test may use, and how many minutes. What it
  attacks is only the copy that the computer starts from the project's files at one revision: nothing here takes an address, a host or a command.
- One run at a time in a project. A run is a task of kind break_in to a computer that allows Docker deploys. The computer takes it (break_in_take), asks before each
  turn whether to go on (break_in_step: the hub prices what the turn used, and says no when the next one would pass the limit, when somebody pressed Stop, or when
  every agent is stopped) and hands in what it found (break_in_done). A model whose price nobody knows ends the run after one turn: its limit can't be kept.
- A revision whose files hold what looks like a real key or password is not started: the copy would hold it too.
- A hole: new; handed (a board task fixes it); fixed (its proof, sent to a later revision, shows nothing, while the way there still works); ignored. The same one is
  kept once: the same kind at the same address, or at the same line of code. What is fixed and holds again is new again: "back".
- When the task of a hole is done and the project was saved since, its proof is sent again by itself (a run of kind check): no model, no money.
- What a run found is shown to owners only, in the portal. No alert, audit line, task output or MCP tool says it. A hole goes to the board when an owner presses.
- What comes from a computer is hostile until shown otherwise: a model wrote it, after reading an app that strangers may have written. Text only, cut, cleaned.
New tables only; plain SQL (SQLite and PostgreSQL)."""
import fnmatch, json, re, secrets, time
from hubstore import board as _bi_board, git_work as _bi_git, planted as _bi_planted, task_templates as _bi_templates
from hubstore.access import _readable
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_PROJECTS
from hubstore.lookups import _label, _manifest, project
from hubstore.policy import Forbidden
from hubstore.redact import redact

BI_CLIENT=(1,104); BI_KEEP=180; BI_RUNS=40; BI_HOLES=300   # days a run, and a hole that is closed, are kept; rows of a project
BI_LIMIT=(0.25,25.0,2.0); BI_MINUTES=(5,120,30); BI_TURNS=40
BI_KINDS=('runs','file','script','reads_other','changes_other','reaches','open_door'); BI_STATES=('new','handed','fixed','ignored'); BI_SEVERITY=('high','medium','low')
BI_LIVE=('waiting','running'); BI_WAIT=3600; BI_SILENT=1500   # seconds a run waits for its computer; seconds without a word of a run that was taken
BI_COMPOSE=('deploy/compose.yaml','deploy/compose.yml','deploy/docker-compose.yaml','deploy/docker-compose.yml','compose.yaml','compose.yml','docker-compose.yaml','docker-compose.yml','Dockerfile')
_BI_ODD=re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f'+''.join(map(chr,(0x200b,0x200c,0x200e,0x200f,0x2028,0x2029,0xfeff)))+chr(0x202a)+'-'+chr(0x202e)+chr(0x2060)+'-'+chr(0x2069)+chr(0xd800)+'-'+chr(0xdfff)+']')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS bi_projects(project TEXT PRIMARY KEY,computer TEXT NOT NULL,agent TEXT NOT NULL,model TEXT NOT NULL DEFAULT '',usd REAL NOT NULL,minutes INTEGER NOT NULL,by_name TEXT NOT NULL,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS bi_runs(id TEXT PRIMARY KEY,project TEXT NOT NULL,revision INTEGER NOT NULL,kind TEXT NOT NULL,device TEXT NOT NULL,task TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,why TEXT NOT NULL DEFAULT '',
  doing TEXT NOT NULL DEFAULT '',writer TEXT NOT NULL,usd REAL NOT NULL,used REAL NOT NULL DEFAULT 0,most REAL NOT NULL DEFAULT 0,minutes INTEGER NOT NULL,turns INTEGER NOT NULL DEFAULT 0,requests INTEGER NOT NULL DEFAULT 0,
  found INTEGER NOT NULL DEFAULT 0,stop TEXT NOT NULL DEFAULT '',data TEXT NOT NULL DEFAULT '{}',by_name TEXT NOT NULL,created REAL NOT NULL,started REAL,heard REAL,finished REAL);
 CREATE INDEX IF NOT EXISTS bi_runs_project ON bi_runs(project,created);
 CREATE TABLE IF NOT EXISTS bi_holes(id TEXT PRIMARY KEY,project TEXT NOT NULL,kind TEXT NOT NULL,route TEXT NOT NULL,file TEXT NOT NULL,line INTEGER NOT NULL DEFAULT 0,code TEXT NOT NULL DEFAULT '',severity TEXT NOT NULL,
  title TEXT NOT NULL,what TEXT NOT NULL,fix TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',answer TEXT NOT NULL DEFAULT '',proof TEXT NOT NULL,state TEXT NOT NULL,first_rev INTEGER NOT NULL,last_rev INTEGER NOT NULL,
  checked_rev INTEGER NOT NULL DEFAULT 0,unclear_rev INTEGER NOT NULL DEFAULT 0,gone_rev INTEGER NOT NULL DEFAULT 0,back_rev INTEGER NOT NULL DEFAULT 0,task TEXT NOT NULL DEFAULT '',created REAL NOT NULL,last REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS bi_holes_project ON bi_holes(project,state);
 CREATE INDEX IF NOT EXISTS bi_holes_task ON bi_holes(task);
 ''')

def _bi_text(x,n): return _cut(_BI_ODD.sub('',redact(_bi_planted._UNSEEN.sub('',x if isinstance(x,str) else ''))).strip(),n-1)
def _bi_line(x,n): return _cut(' '.join(_bi_text(x,n*2).split()),n-1)
def _bi_num(x,most): return x if isinstance(x,int) and not isinstance(x,bool) and 0<=x<=most else 0
def _bi_conf(c,pid):
 r=c.execute('SELECT * FROM bi_projects WHERE project=?',(pid,)).fetchone(); return dict(r) if r else None
def _bi_live(c,pid): return c.execute("SELECT * FROM bi_runs WHERE project=? AND state IN ('waiting','running') ORDER BY created DESC LIMIT 1",(pid,)).fetchone()

# ---- who can ----------------------------------------------------------------------------------------------------------------------------------------
def _bi_writers(c,pid,now):
 """[(writer of hubstore/text_runs.py, why not)]: agents and models on the hub's own computers that allow Docker deploys. Only what can be priced, or costs nothing."""
 from hubstore.access import _granted, _restricted
 from hubstore.deploy_targets import _report
 from hubstore.formats import _info, _pc
 from hubstore.prompt_handoffs import _client_version
 from hubstore.text_runs import _why, _writers
 out=[]; docker={}
 for r in c.execute('SELECT device FROM deploy_found').fetchall():
  rep=_report(c,r['device'],now); t=c.execute('SELECT fingerprint,info FROM tokens WHERE id=?',(r['device'],)).fetchone()
  if rep and rep.get('allowed') and not rep['stale'] and not rep.get('hidden') and t: docker[_pc(t['fingerprint']) if t['fingerprint'] else r['device']]=(r['device'],_client_version(_info(t['info']).get('client','')))
 for w in _writers(c,'','web',now):
  if w['computer'] not in docker: continue
  device,v=docker[w['computer']]; why=''
  if not v or v<BI_CLIENT: why=f"needs aihub-{'.'.join(map(str,BI_CLIENT))}.0 there: run aihub.py update"
  elif _restricted(c,device) and pid not in _granted(c,device): why='the key of that computer may not read this project'
  elif not w['local'] and w['agent']!='claude': why='it does not say what an answer used, so a limit in dollars can\'t be kept'
  else: why=_why(c,w,pid,now)
  out.append((dict(w,device=device),why))
 return out
def _bi_pick(c,pid,writer,now):
 for w,why in _bi_writers(c,pid,now):
  if (w['computer'],w['agent'],w['model'])==(writer.get('computer'),writer.get('agent'),writer.get('model') or ''):
   if why: raise ValueError(f"{w['label']}: {why}")
   return w
 raise ValueError('Who thinks for it is not there now: the computer is off, does not allow Docker deploys, or no longer has that agent. Choose another one')
def _bi_app(c,pid,rev):
 """Why this revision can't be tested, or ''."""
 from hubstore.live_checks import _run_hub
 from hubstore.secret_checks import _values
 if c.execute('SELECT 1 FROM board_previews WHERE preview=?',(pid,)).fetchone(): return 'This project is a preview itself'
 files=dict(_manifest(c,pid,rev))
 if not any(f in files for f in BI_COMPOSE): return 'This project has no Docker compose file and no Dockerfile, so no computer knows how to start its app. Add one, such as compose.yaml'
 skip=_values(c).get('skip_paths') or []; read={f:h for f,h in files.items() if not any(fnmatch.fnmatch(f,p) for p in skip)}
 state,detail=_run_hub(c,pid,dict(kind='no_secrets',name='break-in'),read)
 if state=='failed': return 'The copy would hold real keys, because the files do. '+detail+'. Take them out, or end the line with aihub:allow-secret where it is made up'
 return ''

# ---- what a person sees --------------------------------------------------------------------------------------------------------------------------------
def _bi_run_view(c,r,full=False):
 d=json.loads(r['data']); w=json.loads(r['writer'])
 return dict({k:r[k] for k in ('id','project','revision','kind','state','why','doing','usd','used','minutes','turns','requests','found','by_name','created','started','finished')},stopping=bool(r['stop']) and r['state'] in BI_LIVE,computer=_label(c,r['device']),
  writer=w.get('label') or w.get('agent') or '',local=bool(w.get('local')),**{k:d.get(k) for k in ('out','sealed','left_out','addresses','doubts','still_there','checked','full')})
def _bi_hole_view(c,r):
 t=c.execute('SELECT id,title,status FROM board_tasks WHERE id=?',(r['task'],)).fetchone() if r['task'] else None
 return dict({k:r[k] for k in ('id','project','kind','route','file','line','severity','title','note','state','first_rev','last_rev','checked_rev','unclear_rev','gone_rev','back_rev','created','last')},task=dict(t) if t else None)
_BI_ORDER="CASE state WHEN 'new' THEN 0 WHEN 'handed' THEN 1 WHEN 'fixed' THEN 2 ELSE 3 END,CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,created DESC,id"
def break_in_get(project_id: str):
 """Admin (portal), owners: a project's break-in test: whether it is on, its settings, who could think for it, the run that is out, the last ones, and the holes."""
 now=time.time()
 with connect() as c:
  p=project(c,project_id); c.execute('BEGIN IMMEDIATE'); _bi_settle(c,project_id,now); conf=_bi_conf(c,project_id); live=_bi_live(c,project_id)
  writers=[dict({k:w[k] for k in ('id','computer','name','agent','model','local','label')},why=why) for w,why in _bi_writers(c,project_id,now)]
  runs=[_bi_run_view(c,r) for r in c.execute("SELECT * FROM bi_runs WHERE project=? AND state NOT IN ('waiting','running') ORDER BY created DESC LIMIT 10",(project_id,)).fetchall()]
  holes=[_bi_hole_view(c,r) for r in c.execute(f'SELECT * FROM bi_holes WHERE project=? ORDER BY {_BI_ORDER} LIMIT {BI_HOLES}',(project_id,)).fetchall()]
  return dict(now=now,revision=p['revision'],on=bool(conf),settings={k:conf[k] for k in ('computer','agent','model','usd','minutes','by_name','at')} if conf else None,writers=writers,run=_bi_run_view(c,live) if live else None,runs=runs,holes=holes,
   limits=dict(usd=BI_LIMIT,minutes=BI_MINUTES,turns=BI_TURNS),app=_bi_app(c,project_id,p['revision']) if not live and p['revision'] else '' if live else 'Nothing is saved in this project yet')
def _bi_row(c,id,table='bi_holes'):
 r=c.execute(f'SELECT * FROM {table} WHERE id=?',(id if isinstance(id,str) else '',)).fetchone()
 if not r: raise ValueError('That is not in the list any more')
 return r
def _bi_steps(p):
 """The rows of a proof in words a person can read and send by hand."""
 out=[]
 for i,s in enumerate(p.get('steps') or [],1):
  if s.get('make'): out.append(f"{i}. make a signed token ({s.get('alg') or 'HS256'}) and call it {s.get('save') if isinstance(s.get('save'),str) else 'token'}"); continue
  body=next((f'{k} '+(json.dumps(s[k],ensure_ascii=False) if not isinstance(s[k],str) else s[k]) for k in ('json','form','multipart','body') if s.get(k) is not None),'')
  out.append(f"{i}. "+(f"as {s['as']}: " if s.get('as') else '')+f"{s.get('method') or 'GET'} {s.get('to')}{s.get('path') or '/'}"+(' '+json.dumps(s['headers'],ensure_ascii=False) if s.get('headers') else '')+(f'\n   {body}' if body else ''))
 return '\n'.join(_bi_text(x,1500) for x in out)
BI_SAID=dict(runs='The app worked out a sum that was hidden in the request, so what was sent to it was run',file='The answer held a made-up file from inside the container that no page links to',
 script='Markup that was sent came back as real markup of a page, so a script would run in the browser of whoever opens it',reads_other='What one signed-in person wrote was read by somebody else',
 changes_other='What one person owns was changed by somebody else',reaches='The app itself fetched an address that was given to it from outside',open_door='The page answered without any sign-in, while another page of the app refused that')
def break_in_hole(id: str):
 """Admin (portal), owners: one hole: what is wrong, where, how it was shown and how to fix it, with the words for a board task about it (draft)."""
 with connect() as c:
  r=_bi_row(c,id); p=json.loads(r['proof'])
  return dict(_bi_hole_view(c,r),what=r['what'],fix=r['fix'],code=r['code'],answer=r['answer'],shown=BI_SAID[r['kind']],step=p.get('step'),steps=_bi_steps(p),draft=_bi_draft(c,r,p))
def _bi_draft(c,r,p):
 text='\n'.join([r['what'],'','Suggested fix:',r['fix'],'',f"How it was shown (request {p.get('step')} says it):",_bi_steps(p)])
 lines=[f"A break-in test of revision {r['last_rev']} found a hole in this app and proved it on a throwaway copy. {BI_SAID[r['kind']]}."+(f" {r['note']}" if r['note'] else ''),
  f"Where: {r['file']}"+(f", line {r['line']}" if r['line'] else '')+f", reached by {r['route']}." if r['file'] else f"Reached by {r['route']}.",
  'Fix the cause and look for the same mistake elsewhere in the project. Add a test that fails without the fix where the project has tests. Do not write in the change or its message how to use the hole. '
  'Judge the suggested fix yourself: a model wrote it.',_bi_git._marked(c,[('the finding',text)])]
 return dict(title=_cut('Close a hole: '+r['title'],_bi_board.TITLE_MAX-1),detail=_bi_git._whole(lines,(lambda n: _bi_git._quote('What the test wrote down',_cut(text,n)),6000)),project=r['project'])

# ---- what a person does -----------------------------------------------------------------------------------------------------------------------------------
def _bi_dollars(v):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not BI_LIMIT[0]<=v<=BI_LIMIT[1]: raise ValueError(f'The limit is ${BI_LIMIT[0]:.2f} to ${BI_LIMIT[1]:.0f} for one test')
 return round(float(v),2)
def _bi_who(actor):
 from hubstore.admins import admin_name
 return str(admin_name(actor) if actor else '')[:120]
def break_in_set(project_id: str,on: bool,writer: dict | None=None,usd: float | None=None,minutes: int | None=None,_actor=None):
 """Admin (portal), owners: switch a project's break-in test on or off, or change it. writer: {computer, agent, model} from break_in_get's writers. usd: about how many
 US dollars one test may use at list prices. minutes: how long one may attack. Off keeps the holes and stops the run that is out."""
 now=time.time()
 with connect() as c:
  project(c,project_id); c.execute('BEGIN IMMEDIATE'); had=_bi_conf(c,project_id)
  if on is not True:
   c.execute('DELETE FROM bi_projects WHERE project=?',(project_id,)); live=_bi_live(c,project_id)
   if live: _bi_stop(c,live,'It was switched off',now)
  else:
   w=writer or (dict(computer=had['computer'],agent=had['agent'],model=had['model']) if had else None)
   if not isinstance(w,dict): raise ValueError('Choose who thinks for it')
   if writer is not None or not had: _bi_pick(c,project_id,w,now)
   usd=_bi_dollars(usd if usd is not None else had['usd'] if had else BI_LIMIT[2]); m=minutes if minutes is not None else had['minutes'] if had else BI_MINUTES[2]
   if isinstance(m,bool) or not isinstance(m,int) or not BI_MINUTES[0]<=m<=BI_MINUTES[1]: raise ValueError(f'minutes is {BI_MINUTES[0]} to {BI_MINUTES[1]}')
   c.execute('INSERT INTO bi_projects(project,computer,agent,model,usd,minutes,by_name,at) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(project) DO UPDATE SET computer=excluded.computer,agent=excluded.agent,model=excluded.model,usd=excluded.usd,minutes=excluded.minutes,by_name=excluded.by_name,at=excluded.at',
             (project_id,str(w.get('computer')),str(w.get('agent')),str(w.get('model') or ''),usd,m,_bi_who(_actor),now))
 return break_in_get(project_id)
def _bi_start(c,pid,kind,by,now):
 """A new run on the newest revision, as a task to the computer. Inside the caller's transaction."""
 from hubstore.guardrails import stopped_now
 from hubstore.tasks import _queue
 conf=_bi_conf(c,pid)
 if not conf: raise ValueError('Switch the break-in test on for this project first')
 if _bi_live(c,pid): raise ValueError('A test of this project is under way already')
 if stopped_now(): raise ValueError('Every agent is stopped (Settings, Security): nothing starts now')
 rev=project(c,pid)['revision']; why=_bi_app(c,pid,rev) if rev else 'Nothing is saved in this project yet'
 if why: raise ValueError(why)
 w=_bi_pick(c,pid,conf,now); id='bir_'+secrets.token_hex(8)
 c.execute('INSERT INTO bi_runs(id,project,revision,kind,device,state,writer,usd,minutes,by_name,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
  (id,pid,rev,kind,w['device'],'waiting',json.dumps({k:w[k] for k in ('computer','agent','model','local','label')}),conf['usd'],conf['minutes'],by,now))
 tid=_queue(c,pid,w['device'],'break_in',id,rev,'AI Hub')
 c.execute('UPDATE bi_runs SET task=? WHERE id=?',(tid,id)); return id
def break_in_start(project_id: str,_actor=None):
 """Admin (portal), owners: start one test on the project's newest revision."""
 with connect() as c: c.execute('BEGIN IMMEDIATE'); _bi_settle(c,project_id,time.time()); _bi_start(c,project_id,'test',_bi_who(_actor),time.time())
 return break_in_get(project_id)
def break_in_check(project_id: str,_actor=None):
 """Admin (portal), owners: send the proofs of the known holes to the project's newest revision again. No model takes part and it costs nothing."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _bi_settle(c,project_id,time.time())
  if not _bi_open(c,project_id): raise ValueError('There is no open hole to try again')
  _bi_start(c,project_id,'check',_bi_who(_actor),time.time())
 return break_in_get(project_id)
def _bi_stop(c,r,why,now):
 if r['state']=='waiting':
  c.execute("DELETE FROM tasks WHERE id=? AND status IN ('pending','held')",(r['task'],))
  if not c.execute('SELECT 1 FROM tasks WHERE id=?',(r['task'],)).fetchone(): c.execute("UPDATE bi_runs SET state='stopped',why=?,finished=? WHERE id=?",(why,now,r['id'])); return
 c.execute("UPDATE bi_runs SET stop=? WHERE id=? AND stop=''",(why,r['id']))
def break_in_stop(project_id: str,_actor=None):
 """Admin (portal), owners: stop the run that is out. Its computer hears of it within seconds, throws the copy away and hands in what it had proved."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_bi_live(c,project_id)
  if r: _bi_stop(c,r,'Stopped by '+(_bi_who(_actor) or 'you'),time.time())
 return break_in_get(project_id)
def break_in_hole_set(id: str,state: str):
 """Admin (portal), owners: ignored: it is meant that way, so it counts nowhere and no test hands it in again; new: put it back."""
 if state not in ('ignored','new'): raise ValueError('state is ignored or new')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_bi_row(c,id)
  if r['state']=='handed': raise ValueError('A board task is about it, so it stays in the list')
  c.execute('UPDATE bi_holes SET state=? WHERE id=?',(state,id)); return _bi_hole_view(c,_bi_row(c,id))
class _BiTaken(Exception): pass
def break_in_task(id: str,words: dict,_actor=None):
 """Admin (portal), owners: put a task on the board that closes a hole. words: {title, detail, and what board_task_add also takes}, from break_in_hole's draft, changed as you like.
 It goes the project's usual way: review, your yes, the merge. When a task is about it already, that one is answered with already true."""
 if not isinstance(words,dict) or not isinstance(words.get('title'),str): raise ValueError('words is {title, detail, ...}')
 add={k:v for k,v in words.items() if k not in ('title','detail')}
 if any(k not in _bi_templates.TT_ADD for k in add): raise ValueError('words takes title, detail, '+', '.join(_bi_templates.TT_ADD))
 with connect() as c: r=_bi_row(c,id)
 def link(c,task,now):
  q=_bi_row(c,id)
  if q['state']=='handed' and c.execute("SELECT 1 FROM board_tasks WHERE id=? AND status NOT IN ('done','cancelled')",(q['task'],)).fetchone(): raise _BiTaken(q['task'])
  c.execute("UPDATE bi_holes SET state='handed',task=? WHERE id=?",(task,id)); _bi_board._event(c,task,"For a hole that the break-in test proved (the project's Tools, Break-in test)",now)
 try: t=_bi_board.board_add('web',words['title'],words.get('detail') or '',add.get('project_id',r['project']),'small',add.get('priority',1),_files=add.get('files') or (),_owner=(_actor or {}).get('user') or '',_also=link,**{k:v for k,v in add.items() if k not in ('project_id','priority','files')})
 except _BiTaken as e:
  with connect() as c: return dict(_bi_board._view(c,_bi_board._row(c,str(e)),True),already=True)
 return dict(t,already=False)

# ---- what the computer says ------------------------------------------------------------------------------------------------------------------------------------
def _bi_open(c,pid): return c.execute("SELECT * FROM bi_holes WHERE project=? AND state IN ('new','handed') ORDER BY created",(pid,)).fetchall()
def _bi_mine(c,device_id,run):
 if not device_id or device_id=='web': raise Forbidden('That is for a computer key')
 r=c.execute('SELECT * FROM bi_runs WHERE id=?',(run if isinstance(run,str) else '',)).fetchone()
 if not r or r['device']!=device_id: raise ValueError('No such run for this computer')
 return r
def break_in_take(device_id,run: str):
 """Device (client aihub-1.104.0): begin a run whose task it took: {run, kind, name, minutes, turns, writer, limits, known, holes, secret_names}. Once: a run that was begun and
 is offered again was cut off, and ends here."""
 from hubstore.setup_models import limits_for_device
 from hubstore.text_runs import _why
 now=time.time(); say=None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_bi_mine(c,device_id,run); w=json.loads(r['writer']); pid=r['project']; mine=_readable(c,device_id)
  why='It was stopped' if r['state'] in BI_LIVE and r['stop'] else 'Its computer stopped in the middle of it' if r['state']=='running' else 'That run is over' if r['state']!='waiting' else ''
  if not why and not (mine is None or pid in mine): why='The key of that computer may no longer read this project'
  if not why and not _bi_conf(c,pid): why='It was switched off'
  if not why and r['kind']=='test': why=_why(c,w,pid,now)
  if why:
   if r['state'] in BI_LIVE: say=_bi_over(c,r,'stopped' if r['stop'] else 'failed',r['stop'] or why,now)
  else:
   c.execute("UPDATE bi_runs SET state='running',started=?,heard=? WHERE id=?",(now,now,run)); every=c.execute("SELECT * FROM bi_holes WHERE project=? AND state<>'fixed'",(pid,)).fetchall()
   out=dict(run=run,kind=r['kind'],name=project(c,pid)['name'],minutes=r['minutes'],turns=BI_TURNS,writer={k:w.get(k) for k in ('agent','model','local')},limits=limits_for_device(c,device_id) if w.get('local') else {},
    known=[dict(title=h['title'],file=h['file'],route=h['route']) for h in every],holes=[dict(id=h['id'],proof=json.loads(h['proof'])) for h in _bi_open(c,pid)],
    secret_names=[x[0] for x in c.execute("SELECT DISTINCT name FROM secret_names WHERE scope='' OR scope=?",(pid,)).fetchall()])
 if say: say()
 if why: raise ValueError(why)
 return out
def _bi_price(c,usage):
 """Dollars at list prices of one answer, or None when nobody knows its model's price."""
 from hubstore.usage_cost import _price_for, _prices
 if not isinstance(usage,dict): return None
 best=_price_for(_prices(c),str(usage.get('model') or ''),{})
 if not best: return None
 return sum(_bi_num(usage.get(k),10**9)*p for k,p in zip(('input','output','cache_read','cache_write'),best[1]))/1e6
def break_in_step(device_id,run: str,doing: str='',turn: int=0,holes: int=0,requests: int=0,usage: dict | None=None):
 """Device: whether to go on: {go, why, room}. Asked every few seconds with what it is doing, and after each turn with the tokens of that answer."""
 from hubstore.guardrails import stopped_now
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  try: r=_bi_mine(c,device_id,run)
  except ValueError: return dict(go=False,why='The run is gone from the hub')
  if r['state']!='running': return dict(go=False,why=r['why'] or 'The run is over')
  w=json.loads(r['writer']); used,most,why=r['used'],r['most'],r['stop']
  if _bi_num(turn,10**4)>r['turns']:
   cost=0.0 if w.get('local') else _bi_price(c,usage)
   if cost is None: why=why or f"The hub knows no price for {_bi_line(usage.get('model') if isinstance(usage,dict) else '',80) or 'what answered'}, so the limit can't be kept. Set one in Usage and cost, Prices"
   else: used+=cost; most=max(most,cost)
   if cost and used+most>r['usd'] and not why: why=f"The next turn could pass the limit of ${r['usd']:.2f}. About ${used:.2f} is used"
   c.execute('UPDATE bi_runs SET turns=?,used=?,most=?,requests=?,found=? WHERE id=?',(turn,used,most,_bi_num(requests,10**6),_bi_num(holes,1000),run))
  if not why and stopped_now(): why='Every agent was stopped (Settings, Security)'
  c.execute('UPDATE bi_runs SET heard=?,doing=? WHERE id=?',(now,_bi_line(doing,120),run))
 return dict(go=not why,why=why,room='this model costs nothing' if w.get('local') else f"about ${used:.2f} of ${r['usd']:.2f} is used")
def _bi_proof(p):
 if not isinstance(p,dict) or p.get('kind') not in BI_KINDS or not isinstance(p.get('steps'),list) or not 0<len(p['steps'])<=14 or any(not isinstance(s,dict) for s in p['steps']): return None
 text=json.dumps({k:p[k] for k in ('kind','step','steps','refused','text','shape') if k in p},ensure_ascii=False)
 return text if len(text)<=120000 and isinstance(p.get('step'),int) and '\x00' not in text and not re.search('['+chr(0xd800)+'-'+chr(0xdfff)+']',text) else None
class _BiFull(Exception): pass
def _bi_hole_in(c,r,h,now):
 """Write one proved hole down. True when it is new, or back."""
 proof=_bi_proof(h.get('proof')) if isinstance(h,dict) else None
 title=_bi_line(h.get('title'),160) if proof else ''
 if not title: return False
 kind=json.loads(proof)['kind']; route=re.sub(r'\d+','#',_bi_line(h.get('route'),200)); file=_bi_line(h.get('file'),300); code=_bi_line(h.get('code'),200); rev=r['revision']
 vals=dict(severity=h['severity'] if h.get('severity') in BI_SEVERITY else 'medium',title=title,what=_bi_text(h.get('what'),3000),fix=_bi_text(h.get('fix'),6000),note=_bi_line(h.get('note'),300),answer=_bi_text(h.get('answer'),800),proof=proof,line=_bi_num(h.get('line'),10**7))
 # the same mistake: the same line of code, or the same address when one of the two names no line. Another line behind the same address is another hole
 old=c.execute("SELECT * FROM bi_holes WHERE project=? AND kind=? AND ((code<>'' AND file=? AND code=?) OR (route=? AND (code='' OR ?=''))) ORDER BY CASE state WHEN 'ignored' THEN 1 ELSE 0 END,created LIMIT 1",(r['project'],kind,file,code,route,code)).fetchone()
 if old and old['state']=='ignored': return False   # its owner said that it is meant so: it stays as it was
 if not old:
  if c.execute("SELECT count(*) FROM bi_holes WHERE project=? AND state IN ('new','handed')",(r['project'],)).fetchone()[0]>=BI_HOLES: raise _BiFull
  c.execute('INSERT INTO bi_holes(id,project,kind,route,file,line,code,severity,title,what,fix,note,answer,proof,state,first_rev,last_rev,checked_rev,created,last) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
   ('bih_'+secrets.token_hex(8),r['project'],kind,route,file,vals['line'],code,vals['severity'],title,vals['what'],vals['fix'],vals['note'],vals['answer'],proof,'new',rev,rev,rev,now,now)); return True
 c.execute('UPDATE bi_holes SET proof=?,answer=?,line=?,code=?,file=?,route=?,title=?,what=?,fix=?,note=?,severity=? WHERE id=?',(proof,vals['answer'],vals['line'],code,file,route,title,vals['what'],vals['fix'],vals['note'],vals['severity'],old['id']))   # words and proof together
 return _bi_there(c,old,rev,now)
def _bi_there(c,h,rev,now):
 """A hole holds in this revision. True when it had been closed: it is back."""
 t=c.execute('SELECT status FROM board_tasks WHERE id=?',(h['task'],)).fetchone() if h['task'] else None
 back=h['state']=='fixed' and rev>=h['gone_rev'] or h['state']=='handed' and bool(t) and t['status']=='done' and rev>h['last_rev']
 c.execute('UPDATE bi_holes SET last_rev=CASE WHEN last_rev<? THEN ? ELSE last_rev END,checked_rev=?,unclear_rev=0,last=? WHERE id=?',(rev,rev,rev,now,h['id']))
 if back: c.execute("UPDATE bi_holes SET state='new',back_rev=?,gone_rev=0,task='' WHERE id=?",(rev,h['id']))
 return back
def _bi_checked(c,r,rows,now):
 """What came of the proofs that were sent again."""
 n=dict(there=0,gone=0,unclear=0)
 for x in rows if isinstance(rows,list) else ():
  h=c.execute("SELECT * FROM bi_holes WHERE id=? AND project=? AND state IN ('new','handed')",(str(x.get('id')),r['project'])).fetchone() if isinstance(x,dict) and x.get('now') in n else None
  if not h or r['revision']<h['last_rev']: continue
  now_is='unclear' if x['now']=='gone' and r['revision']==h['last_rev'] else x['now']; n[now_is]+=1   # it was shown in this very revision: then something else is the matter
  if now_is=='there': _bi_there(c,h,r['revision'],now)
  elif now_is=='gone': c.execute("UPDATE bi_holes SET state='fixed',gone_rev=?,checked_rev=?,unclear_rev=0,last=? WHERE id=?",(r['revision'],r['revision'],now,h['id']))
  else: c.execute('UPDATE bi_holes SET checked_rev=?,unclear_rev=?,last=? WHERE id=?',(r['revision'],r['revision'],now,h['id']))
 return n
def _bi_over(c,r,state,why,now,data=None):
 """End a run. Returns what tells the owner, without a word of what was found."""
 c.execute("UPDATE bi_runs SET state=?,why=?,finished=?,doing='',data=? WHERE id=?",(state,_bi_text(why,3000),now,json.dumps(data or {}),r['id']))
 c.execute("DELETE FROM bi_runs WHERE project=? AND state NOT IN ('waiting','running') AND id NOT IN (SELECT id FROM bi_runs WHERE project=? ORDER BY created DESC LIMIT ?)",(r['project'],r['project'],BI_RUNS))
 p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone()
 if not p or r['kind']=='check' and state=='done': return None
 def say():
  from hubstore.notify_send import notify_event
  from hubstore.places import place_project
  notify_event('deploys',_cut(f"Break-in test {'done' if state=='done' else 'ended early'}: {p['name']}",120),"What it found is in the project's Tools, Break-in test.",also=('alerts',),open=place_project(r['project']))
 return say
def break_in_done(device_id,run: str,state: str,why: str='',report: dict | None=None):
 """Device: a run is over: state done, stopped or failed, why, and report {holes, checked, doubts, turns, requests, out, sealed, left_out, addresses, still_there}."""
 if state not in ('done','stopped','failed'): raise ValueError('state is done, stopped or failed')
 rep=report if isinstance(report,dict) else {}; now=time.time()
 words=lambda k,n,m: [x for x in (_bi_line(v,m) for v in (rep.get(k) if isinstance(rep.get(k),list) else [])[:n]) if x]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_bi_mine(c,device_id,run)
  if r['state']!='running': return dict(kept=False)
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): return dict(kept=False)
  fresh,full=0,False
  for h in (rep['holes'] if r['kind']!='check' and isinstance(rep.get('holes'),list) else [])[:40]:   # a check looks at what is known and finds nothing new
   try: fresh+=_bi_hole_in(c,r,h,now)
   except _BiFull: full=True
  checked=_bi_checked(c,r,rep.get('checked'),now) if rep.get('checked') is not None else None
  out=rep.get('out') if isinstance(rep.get('out'),dict) else None; sealed=rep.get('sealed') if isinstance(rep.get('sealed'),dict) else None
  data=dict(doubts=words('doubts',20,300),left_out=words('left_out',40,200),addresses=words('addresses',10,100),still_there=words('still_there',6,60),checked=checked,full=full,
   out=dict(names=[[_bi_line(x[0],200),_bi_num(x[1],10**9)] for x in (out.get('names') if isinstance(out.get('names'),list) else [])[:40] if isinstance(x,list) and len(x)==2],blocked=_bi_num(out.get('blocked'),10**12)) if out else None,
   sealed=dict({k:_bi_num(sealed.get(k),1000) for k in ('containers','places')},network=_bi_line(sealed.get('network'),20)) if sealed else None)
  c.execute('UPDATE bi_runs SET found=?,turns=?,requests=? WHERE id=?',(fresh,max(r['turns'],_bi_num(rep.get('turns'),10**4)),_bi_num(rep.get('requests'),10**6),run))
  say=_bi_over(c,r,state,r['stop'] or why if state=='stopped' else why,now,data)
  n=c.execute('SELECT count(*) FROM bi_holes WHERE project=?',(r['project'],)).fetchone()[0]
  if n>BI_HOLES: c.execute("DELETE FROM bi_holes WHERE id IN (SELECT id FROM bi_holes WHERE project=? AND state IN ('fixed','ignored') ORDER BY CASE state WHEN 'fixed' THEN 0 ELSE 1 END,last LIMIT ?)",(r['project'],n-BI_HOLES))
 if say: say()
 return dict(kept=True)

# ---- by itself ------------------------------------------------------------------------------------------------------------------------------------------------------
def _bi_settle(c,pid,now):
 """End runs that nobody hears of any more, and let go of tasks that were cancelled. Returns what tells the owner."""
 out=[]
 for r in c.execute("SELECT * FROM bi_runs WHERE state IN ('waiting','running') AND (?='' OR project=?)",(pid,pid)).fetchall():
  t=c.execute('SELECT status,result FROM tasks WHERE id=?',(r['task'],)).fetchone()
  why=''
  if t and t['status'] in ('failed','skipped','done'): why=(t['result'] or '')[:600] or 'The computer did not do it'
  elif r['state']=='waiting' and r['created']<now-BI_WAIT: why='The computer did not take it within an hour. Is it on, and its AI Hub client running?'
  elif r['state']=='running' and (r['heard'] or 0)<now-BI_SILENT: why='Nothing was heard of it for 25 minutes. The computer throws the copy away when it is back'
  elif not t and r['task']: why='Its task is gone'
  if why:
   c.execute("DELETE FROM tasks WHERE id=? AND status IN ('pending','held')",(r['task'],)); out.append(_bi_over(c,r,'stopped' if r['stop'] else 'failed',r['stop'] or why,now))
 for h in c.execute("SELECT h.id,t.status FROM bi_holes h LEFT JOIN board_tasks t ON t.id=h.task WHERE h.state='handed' AND (?='' OR h.project=?)",(pid,pid)).fetchall():
  if h['status'] in (None,'cancelled'): c.execute("UPDATE bi_holes SET state='new',task='' WHERE id=?",(h['id'],))
 return [x for x in out if x]
def bi_sweep(now=None):
 """The board's thread: end what is lost, and send the proof of a hole again once its task is done and the project was saved since. Returns how many it moved."""
 now=now or time.time(); n=0
 with connect() as c:
  if not c.execute("SELECT 1 FROM bi_runs WHERE state IN ('waiting','running')").fetchone() and not c.execute("SELECT 1 FROM bi_holes WHERE state='handed'").fetchone(): return 0
  c.execute('BEGIN IMMEDIATE'); says=_bi_settle(c,'',now); n+=len(says)
  due=[r[0] for r in c.execute("SELECT DISTINCT h.project FROM bi_holes h JOIN board_tasks t ON t.id=h.task JOIN projects p ON p.id=h.project JOIN bi_projects b ON b.project=h.project WHERE h.state='handed' AND t.status='done' AND p.revision>h.checked_rev AND NOT EXISTS (SELECT 1 FROM bi_runs x WHERE x.project=h.project AND x.revision=p.revision AND x.kind='check')").fetchall()]   # once for a revision: one that can't be built is not tried for ever
 for pid in due:
  try:
   with connect() as c: c.execute('BEGIN IMMEDIATE'); _bi_start(c,pid,'check','AI Hub',now); n+=1
  except ValueError: pass   # the computer is off, or a test is out: the next look
 for say in says: say()
 return n
def bi_tidy(c,now):
 """Hourly (hubstore/data_rules.py data_rules_tick)."""
 old=now-BI_KEEP*86400
 c.execute(f"DELETE FROM bi_runs WHERE finished<? AND project NOT IN {HELD_PROJECTS}",(old,))
 c.execute(f"DELETE FROM bi_holes WHERE state IN ('fixed','ignored') AND last<? AND project NOT IN {HELD_PROJECTS}",(old,))
 for t in ('bi_projects','bi_runs','bi_holes'): c.execute(f'DELETE FROM {t} WHERE project NOT IN (SELECT id FROM projects)')
