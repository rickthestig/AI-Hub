"""Hub assistant (hub 1.157.0; Work Log P2, "a Hub assistant answers questions with links to permitted task evidence"; docs/work-log.md).

hub_assistant_ask(question) answers questions about the hub's work from its own records, with a link to each piece of evidence (a board
task's Work Log, a revision, a project), and only from what the asker may read: a key sees the projects it may read (the board's own scope),
as everywhere else in the Work Log.

It understands, in plain words: what needs attention or failed today, what is running or waiting, a task's history ("task bt_..." or words
of its title), who changed a file ("who changed src/app.py in <project>"), a project's health, capacity ("why is it waiting"), and work by
an agent or model. Anything else gets the Work Log search for its words.

It can also propose an action (retry, replay or send back a task, run a recipe's flow, approve a flow step, ask for a regression test): the
answer carries the action as a preview (the operation, its arguments and what it would do), and does nothing. The portal shows it with a
button that calls that same operation, so it goes through the same checks, sign-in and approvals as doing it by hand, and is audited the
same way. A key gets the preview only. Nothing here uses a model, so answers stay exact and nothing leaves the hub.
Plain SQL (SQLite and PostgreSQL); no new tables."""
import re, time
from hubstore.db import connect
from hubstore.formats import _cut

HA_MAX=500
TASK_ID=re.compile(r'\b(bt_[0-9a-f]{6,40})\b')
PATH=re.compile(r'(?<![\w/.-])((?:[\w.-]+/)*[\w.-]+\.[A-Za-z0-9]{1,8})\b')

def _ev(kind,ref,label): return dict(kind=kind,ref=ref,label=_cut(label,160))
def _task_ev(t): return _ev('task',t['id'],t['title'])

def _find_task(device_id,q):
 from hubstore import work_log
 m=TASK_ID.search(q)
 if m: return m.group(1)
 words=re.sub(r'(?i)\b(task|the|show|me|history|of|what|happened|to|with|replay|retry|send|back|regression|test|for|ask|a|an)\b','',q)
 words=' '.join(words.split())[:200]
 if len(words)<3: return None
 got=work_log.work_log_search(device_id,{'text':words},0,1)['items']
 return got[0]['id'] if got else None

def _project_of(c,q):
 for r in c.execute('SELECT id,name FROM projects ORDER BY length(name) DESC'):
  if r['name'] and r['name'].lower() in q.lower() or r['id'] in q: return r['id'],r['name']
 return None,None

def _may_read(device_id,pid):
 if device_id in ('web',''): return True
 from hubstore.access import _readable
 with connect() as c: r=_readable(c,device_id)
 return r is None or pid in r

ACTIONS=(
 (re.compile(r'(?i)\b(?:retry|try again)\b'),'board_replay_start','retry','Retry it from its last save in an isolated preview (nothing deploys)'),
 (re.compile(r'(?i)\breplay\b'),'board_replay_start','replay','Replay it from its original revision in an isolated preview (nothing deploys)'),
 (re.compile(r'(?i)\bregression test\b'),'board_replay_regression','','Add a board task that writes a regression test for what went wrong'),
 (re.compile(r'(?i)\bsend (?:it )?back\b|\bback to to do\b'),'board_task_set','todo','Send it back to To do, so an agent takes it again'),
)

def hub_assistant_ask(device_id='web',question: str=''):
 """Ask the hub about its work in plain words ("what needs attention today", "what failed", "what is running", "show task bt_...",
 "who changed src/app.py in my-project", "is my-project healthy", "why is it waiting", "retry bt_..."). Returns answer (plain text), evidence
 (links: task, revision or project, only ones you may read) and, for an action, proposed: {op, args, does} as a preview: nothing is done.
 A key sees only the projects it may read."""
 if not isinstance(question,str) or not question.strip() or len(question)>HA_MAX: raise ValueError(f'Ask a question of 1 to {HA_MAX} characters')
 q=' '.join(question.split()); low=q.lower()
 from hubstore import board, work_log
 now=time.time()
 for rx,op,mode,does in ACTIONS:
  if rx.search(q):
   tid=_find_task(device_id,q)
   if not tid: return dict(answer='Which board task? Name it (bt_...) or a few words of its title.',evidence=[],proposed=None)
   t=board.board_task_get(device_id,tid)   # the board's own access check
   args=dict(id=tid,mode=mode) if op=='board_replay_start' else dict(id=tid,status='todo') if op=='board_task_set' else dict(id=tid)
   return dict(answer=f"I can do this for \"{t['title']}\": {does}. Nothing happens until you press the button, and it asks for the same approval as doing it yourself.",
    evidence=[_ev('task',tid,t['title'])],proposed=dict(op=op,args=args,does=does,portal_only=True))
 m=re.search(r'(?i)\bapprove\b.*\b(rf_[0-9a-f]{6,})\b.*\bstep\s+([a-z0-9-]+)',q)
 if m:
  return dict(answer=f'I can approve step {m.group(2)} of flow run {m.group(1)}. Nothing happens until you press the button.',evidence=[],
   proposed=dict(op='recipe_flow_approve',args=dict(run=m.group(1),step=m.group(2)),does='Approve that step, so the steps after it can start',portal_only=True))
 m=re.search(r'(?i)\brun (?:the )?flow\b',q)
 if m:
  with connect() as c:
   rows=[r for r in c.execute('SELECT f.routine,r.name FROM recipe_flows f JOIN routines r ON r.id=f.routine').fetchall() if r['name'].lower() in low]
  if not rows: return dict(answer='Which recipe? Name the recipe whose flow should run.',evidence=[],proposed=None)
  return dict(answer=f"I can start a run of the flow of \"{rows[0]['name']}\". Nothing happens until you press the button.",evidence=[],
   proposed=dict(op='recipe_flow_run',args=dict(id=rows[0]['routine']),does='Start a run of that flow',portal_only=True))
 if TASK_ID.search(q) or re.search(r'(?i)\b(history|happened|show task)\b',q):
  tid=_find_task(device_id,q)
  if tid:
   w=work_log.work_log_task(device_id,tid)
   last=[e for e in w['events'] if e['kind'] in ('failure','check','review','fix','deploy','close','save')][-4:]
   text=f"\"{w['title']}\": {w['outcome']['label'].lower()}, deployment {w['outcome']['deployment'].replace('_',' ')}. "+(
    f"{len(w['attempts'])} attempt{'s' if len(w['attempts'])!=1 else ''}"+(f", revisions {', '.join(map(str,w['revisions']))}" if w['revisions'] else '')+'. ')+(
    'Latest: '+'; '.join(_cut(e['text'],120) for e in last) if last else '')
   return dict(answer=text.strip(),evidence=[_ev('task',tid,w['title'])]+[_ev('revision',f"{w['project']}@{r}",f'Revision {r}') for r in w['revisions'][-5:]],proposed=None)
 if re.search(r'(?i)\bwho (?:changed|edited|touched)\b',q):
  path=PATH.search(q)
  with connect() as c: pid,name=_project_of(c,q)
  if not path or not pid: return dict(answer='Name the file and the project, like "who changed src/app.py in my-project".',evidence=[],proposed=None)
  if not _may_read(device_id,pid): return dict(answer='That project is not one you may read.',evidence=[],proposed=None)
  from hubstore.file_versions import file_history
  hist=file_history(pid,path.group(1),limit=5)
  rows=hist.get('versions') or []
  if not rows: return dict(answer=f'Nobody changed {path.group(1)} in {name} that the hub kept.',evidence=[_ev('project',pid,name)],proposed=None)
  who=lambda h:(h['by'].get('label') or h['by'].get('device') or h['by'].get('model')) if isinstance(h.get('by'),dict) else h.get('by')
  bits=[f"revision {h.get('revision')} by {who(h) or 'someone'}: {_cut(str(h.get('summary') or ''),80)}" for h in rows[:5]]
  return dict(answer=f"{path.group(1)} in {name}: "+'; '.join(bits)+'.',evidence=[_ev('revision',f"{pid}@{h.get('revision')}",f"Revision {h.get('revision')}") for h in rows[:5]],proposed=None)
 if re.search(r'(?i)\b(health|healthy)\b',q):
  with connect() as c: pid,name=_project_of(c,q)
  if not pid: return dict(answer='Which project?',evidence=[],proposed=None)
  if not _may_read(device_id,pid): return dict(answer='That project is not one you may read.',evidence=[],proposed=None)
  from hubstore.work_ops import project_health
  h=project_health(pid)
  return dict(answer=(f'{name} looks healthy: nothing needs attention.' if h['ok'] else f'{name} needs attention: '+'; '.join(h['attention'][:5])+'.'),
   evidence=[_ev('project',pid,name)]+[_ev('task',x['id'],x['title']) for x in h['unresolved_claims'][:5]],proposed=None)
 if re.search(r'(?i)\b(wait|waiting|stuck|capacity|room)\b',q):
  from hubstore.board_capacity import CAP_WORDS
  with connect() as c:
   where,args=board._scope(device_id,c,'')
   rows=c.execute(f"SELECT * FROM board_tasks WHERE kind='task' AND status='todo' AND note!=''{where} ORDER BY priority,created LIMIT 20",args).fetchall()
  if not rows: return dict(answer='Nothing on the board is waiting.',evidence=[],proposed=None)
  return dict(answer=f"{len(rows)} task{'s' if len(rows)!=1 else ''} wait"+('s' if len(rows)==1 else '')+': '+'; '.join(f"{t['title']}: {_cut(t['note'],120)}" for t in rows[:5])+'.',
   evidence=[_task_ev(t) for t in rows[:10]],proposed=None)
 if re.search(r'(?i)\b(running|underway|in progress|working on)\b',q):
  with connect() as c:
   where,args=board._scope(device_id,c,'')
   rows=c.execute(f"SELECT * FROM board_tasks WHERE kind='task' AND status='underway'{where} ORDER BY updated DESC LIMIT 20",args).fetchall()
  return dict(answer=(f"{len(rows)} task{'s' if len(rows)!=1 else ''} underway: "+'; '.join(t['title'] for t in rows[:8])+'.') if rows else 'Nothing is underway on the board.',
   evidence=[_task_ev(t) for t in rows[:10]],proposed=None)
 if re.search(r'(?i)\b(attention|need me|needs me|needs you|today|failed|failing|broke)\b',q):
  with connect() as c: day=work_log.wl_daily(c,now-86400,now,board._scope(device_id,c,''))
  ev=[_ev('task',x['id'],x['title']) for x in day['needs_you']+day['mismatched']][:10]
  if re.search(r'(?i)\b(failed|failing|broke)\b',q):
   got=work_log.work_log_search(device_id,{'outcome':'failed','since':now-86400},0,10)['items']
   return dict(answer=(f"{got and len(got)} failed in the last day: "+'; '.join(f"{x['title']}"+(f" ({x['cause']})" if x.get('cause') else '') for x in got)+'.') if got else 'Nothing failed in the last day.',
    evidence=[_ev('task',x['id'],x['title']) for x in got],proposed=None)
  return dict(answer=('; '.join(day['actions'])+'.') if day['actions'] else 'Nothing needs attention from the last day.',evidence=ev,proposed=None)
 m=re.search(r'(?i)\b(?:by|from|with)\s+(?:the\s+)?(?:agent|model)?\s*([\w.:-]{3,40})',q)
 filters={'model':m.group(1)} if m and re.search(r'(?i)\bmodel\b',q) else {'agent':m.group(1)} if m and re.search(r'(?i)\bagent\b',q) else {'text':_cut(q,200)}
 got=work_log.work_log_search(device_id,filters,0,10)
 if not got['items']: return dict(answer='I found no board work for that. Try words of a task title, a task id (bt_...), a file and a project, or "what needs attention".',evidence=[],proposed=None)
 return dict(answer=f"{got['total']} found: "+'; '.join(f"{x['title']} ({x['outcome'].replace('_',' ')})" for x in got['items'][:5])+'.',
  evidence=[_ev('task',x['id'],x['title']) for x in got['items']],proposed=None)
