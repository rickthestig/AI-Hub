"""People as a step (hub 1.276.0; docs/recipes.md#flows, docs/event-rules.md, docs/tasks-for-people.md): a step of a flow that a person does, and an event rule
that gives a person a task. Both make an ordinary task for a person (hubstore/people_tasks.py); hubstore/recipe_flows.py moves the runs.

- A person's step is kept as kind 'approval' with `ask` {who, who_name, days, otherwise, tz, utc_offset}, and shown and taken as kind 'person'. An older hub
  sees an approval of yours and holds it: it never hands the step to an agent.
- On the board it is a task held by its flow, without a word of what the person is asked. The ask itself is given when the steps before it are done, and
  not while the project's automation is held back.
- Done: the board task is done, and what the person wrote goes to the agents of the steps after it as a quote. "I can't", late, cancelled or gone: the step stops the
  flow (its board task needs you), or lets it go on when it says so (otherwise 'go').
- people_from says where a person's task came from: a flow's run and step, or a rule and the event it saw (unique, so a restart asks nobody twice), and on
  whose word (mark: 'rule:<id>', 'flow:<id>' for a run that started by itself, 'web'). A rule never starts on what a rule made (hubstore/event_rules.py)."""
import datetime, json, re, time
from hubstore import board as _bd, people_tasks as _pt
from hubstore.db import connect

PS_DAYS=(0,365,3)   # days to do it: lowest (0: no date), highest, default
PS_ELSE=('stop','go')
PS_SETTLED=('done','skipped','not_needed')
PS_OF_FLOW=re.compile(r'(?:^|\n)Step [a-z0-9-]+ of the flow of recipe ".*" \(run rf_[0-9a-f]+\)\.')
PS_HELD=dict(person='This step of a flow waits for a person, so no agent gets it. Mark it done and the flow goes on, or cancel it',
 approval="This step of a flow waits for your approval, so no agent gets it. Press Approve in the flow's run and the flow goes on, or cancel it")   # Resume on the board

# ---- the step as written ---------------------------------------------------------------------------------------------------------------------------
def ps_ask(given,what=''):
 """Who does it and by when, checked for its form: {who, who_name, days, otherwise, tz, utc_offset}. what: the start of what is said of a mistake."""
 who=given.get('who') or ''; name=given.get('who_name') or ''; days=given.get('days'); otherwise=given.get('otherwise') or 'stop'
 if not isinstance(who,str) or not isinstance(name,str): raise ValueError(what+'say who does it')
 name=_pt._pt_text(name,_pt.PT_NAME,what+'the name',lines=False) if who=='name' else ''
 if who=='name' and not name: raise ValueError(what+'say who does it')
 days=PS_DAYS[2] if days is None or days=='' else days
 if isinstance(days,bool) or not isinstance(days,int) or not PS_DAYS[0]<=days<=PS_DAYS[1]: raise ValueError(f'{what}days to do it is a whole number from {PS_DAYS[0]} (no date) to {PS_DAYS[1]}')
 if otherwise not in PS_ELSE: raise ValueError(what+"otherwise is 'stop' or 'go'")
 tz,offset=_pt._pt_tz(given.get('tz') or '',given.get('utc_offset'))
 return dict(who=who,who_name=name,days=days,otherwise=otherwise,tz=tz,utc_offset=offset)
def ps_step(s,given,sid):
 """A step of kind person, as it is kept."""
 if len(s['title'])>_pt.PT_WORDS or len(s['detail'])>_pt.PT_MORE: raise ValueError(f'Step {sid}: for a person, up to {_pt.PT_WORDS} characters for what to do and {_pt.PT_MORE} for more')
 return dict(s,kind='approval',ask=ps_ask(given,f'Step {sid}: '))
def ps_shown(s):
 """A kept step as people see and send it."""
 return dict({k:v for k,v in s.items() if k!='ask'},kind='person',**s['ask']) if s.get('ask') else s
def ps_hides(actor):
 """Whether this admin reads no word of what a person is asked, nor who: tasks for people are owners' (hubstore/people_tasks.py)."""
 return bool(actor) and actor.get('role')!='owner'
def ps_hidden(s):
 """A person's step as shown to them."""
 return dict(s,title='For a person',detail='',who='name',who_name='A person') if s.get('kind')=='person' else s
def ps_check(c,steps,project):
 """Whether everybody a flow asks can be asked in this project now."""
 for s in steps:
  if s.get('ask'):
   try: _pt._pt_who(c,s['ask']['who'],s['ask']['who_name'],project)
   except ValueError as e: raise ValueError(f"Step {s['id']}: {e}") from None
def ps_people(c,project):
 """Who can be asked in this project on a hub for several people: [{id, name}]."""
 return [dict(id=r['id'],name=r['name']) for r in c.execute('SELECT * FROM users WHERE disabled IS NULL ORDER BY lower(name),id').fetchall() if _pt._pt_reads(c,dict(r),project)] if _pt._multi_user(c) else []
def ps_who(c,ask): return _pt._pt_called(ask['who'],'',_pt._pt_names(c),ask['who_name'])

# ---- giving it ---------------------------------------------------------------------------------------------------------------------------------------
def ps_holds(c,work):
 """What a board task held by its flow waits for: 'person' (their step), 'approval' (yours, since 1.280.2) or '' (neither: work an agent does)."""
 for r in c.execute('SELECT * FROM recipe_flow_runs WHERE steps LIKE ?',('%'+work+'%',)).fetchall():
  for sid,x in json.loads(r['steps']).items():
   if x.get('task')!=work: continue
   plan=x.get('plan')
   if not plan:   # a run of an older hub: its steps are the recipe's
    from hubstore.recipe_flows import _run_plan
    plan=next((s for s in _run_plan(c,r) if s['id']==sid),None)
   if plan: return 'person' if plan.get('ask') else 'approval' if plan['kind']=='approval' else ''
 t=c.execute('SELECT title,detail FROM board_tasks WHERE id=?',(work,)).fetchone()   # its run is no longer kept, or its recipe has other steps now: by what the flow wrote on it (recipe_flows.py, _add)
 if not t or not PS_OF_FLOW.search(t['detail']): return ''
 return 'person' if t['title'].startswith('For a person: step ') else 'approval' if t['title'].startswith('Approve: ') else ''
def ps_due(ask,now):
 """The day it has to be done, as people_add_in takes it, or None: that many days from today where whoever wrote it is."""
 return (datetime.datetime.fromtimestamp(now,_pt._pt_zone(ask)).date()+datetime.timedelta(days=ask['days'])).isoformat() if ask['days'] else None
def ps_give(c,run,step,project,work,mark,words,more,ask,now):
 """In the caller's transaction: give the task, once for this run and step. Returns its id, or '' when it was given before."""
 if c.execute('SELECT 1 FROM people_from WHERE run=? AND step=?',(run,step)).fetchone(): return ''
 id=_pt.people_add_in(c,'',words,more,ask['who'],ask['who_name'],ps_due(ask,now),ask['tz'],project,utc_offset=ask['utc_offset'],now=now)
 c.execute('INSERT INTO people_from(task,project,run,step,work,mark,at) VALUES(?,?,?,?,?,?,?)',(id,project,run,step,work,mark,now)); return id

# ---- moving a run ------------------------------------------------------------------------------------------------------------------------------------
def _ps_take_back(c,id,now):
 if c.execute("SELECT 1 FROM people_tasks WHERE id=? AND state IN ('open','back')",(id,)).fetchone(): _pt._pt_put(c,id,now,state='cancelled',finished=now)
def _ps_end(c,x,work,how,why,now):
 """This step is over: how 'done', 'go' (on without it) or 'stop'. Its board task says so without the person's words."""
 t=c.execute('SELECT * FROM board_tasks WHERE id=?',(work,)).fetchone(); x.update(over=how,why=why,state='failed' if how=='stop' else 'done'); x.pop('held',None)
 if not t: return
 if how=='stop': _bd._needs_you(c,t,why+', so its flow stopped here. Mark this done and the flow goes on, or cancel it',now); return
 c.execute('DELETE FROM board_paused WHERE task=?',(work,)); _bd._set(c,work,now,status='done',finished=now,note='')
 _bd._event(c,work,'A person did this step' if how=='done' else why+': the flow goes on without it',now)
def ps_move(run,steps,state,mark,now=None):
 """Bring the person's steps of one run forward; changes `state` in place. Returns whether anything did."""
 now=now or time.time(); moved=False
 for s in steps:
  x=state.get(s['id'])
  if not s.get('ask') or not x or not x.get('task') or x.get('over'): continue
  with connect() as c:
   c.execute('BEGIN IMMEDIATE'); row=c.execute('SELECT f.task,p.state,p.due,p.due_time,p.tz,p.utc_offset FROM people_from f LEFT JOIN people_tasks p ON p.id=f.task WHERE f.run=? AND f.step=?',(run['id'],s['id'])).fetchone()
   if x['state']!='started':   # somebody settled it on the board
    if row: _ps_take_back(c,row['task'],now)
    x.update(over='board',why=''); x.pop('held',None); moved=True; continue
   if s['when']=='success' and not all(state.get(a,{}).get('state') in PS_SETTLED for a in s['after']): continue
   go=lambda why: _ps_end(c,x,x['task'],'go' if s['ask']['otherwise']=='go' else 'stop',why,now)
   if not row:
    if x.get('ask'): go('The task for the person is gone'); moved=True; continue   # deleted with their data
    from hubstore.flow_starts import _fs_wait
    if held:=_fs_wait(c,dict(project=run['project'],enabled=True),now): x['held']=held; continue
    try: x['ask']=ps_give(c,run['id'],s['id'],run['project'],x['task'],mark,s['title'],s['detail'],s['ask'],now); x.pop('held',None)
    except ValueError as e: go('The task could not be given: '+str(e))
    moved=True; continue
   x['ask']=row['task']; st=row['state']
   if st=='done': _ps_end(c,x,x['task'],'done','',now); moved=True
   elif st=='open' and _pt._pt_when(row,now)['late']: go('The person is late'); moved=True
   elif st!='open':
    if st=='back': why='The person left the hub' if 'gone' in _pt._pt_told(c,row['task']) else "The person can't do it"
    else: why='The task for the person was cancelled' if st else 'The task for the person is gone'
    go(why); moved=True
 if moved: _pt._pt_soon(); _bd.BOARD_WAKE.set()
 return moved
def ps_revive(c):
 """A run that a person's step stopped goes on once you marked that step done on the board, as its note says: also its later steps for people and approvals."""
 for run in c.execute("SELECT id,steps FROM recipe_flow_runs WHERE state='failed' AND steps LIKE ?",('%"over": "stop"%',)).fetchall():
  state=json.loads(run['steps']); mine=[x for x in state.values() if x.get('over')=='stop' and _bd_done(c,x.get('task'))]
  if not mine: continue
  for x in mine: x.update(over='board',state='done')
  for x in state.values():
   if x['state']=='blocked': x['state']='started' if x.get('task') else 'later'   # the next look says again what another step still blocks
  c.execute("UPDATE recipe_flow_runs SET state='running',steps=? WHERE id=? AND state='failed'",(json.dumps(state),run['id']))
def _bd_done(c,task): r=c.execute('SELECT status FROM board_tasks WHERE id=?',(task or '',)).fetchone(); return bool(r) and r['status']=='done'
def ps_stopped(c,run,now):
 """In the transaction in which a run stops because its routine or recipe went: nobody is asked any more, and its held step leaves the board."""
 for f in c.execute('SELECT task,work FROM people_from WHERE run=?',(run,)).fetchall():
  if not c.execute("SELECT 1 FROM people_tasks WHERE id=? AND state IN ('open','back')",(f['task'],)).fetchone(): continue
  _ps_take_back(c,f['task'],now)
  if c.execute("SELECT 1 FROM board_tasks WHERE id=? AND status='todo'",(f['work'],)).fetchone():
   _bd._set(c,f['work'],now,status='cancelled',finished=now); _bd._event(c,f['work'],'Its flow was deleted: the person is not asked any more',now)

# ---- what people and agents see of it --------------------------------------------------------------------------------------------------------------
def ps_run_view(c,s,x,now):
 """What a run shows of a person's step."""
 p=c.execute('SELECT * FROM people_tasks WHERE id=?',(x.get('ask') or '',)).fetchone()
 return dict(who_label=ps_who(c,s['ask']),otherwise=s['ask']['otherwise'],ask=p['id'] if p else '',asked=bool(p),day=_pt._pt_when(p,now)['day'] if p else '',held=x.get('held',''),why=x.get('why',''))
def ps_waits_for(c,ids):
 """{task for a person: the name of the flow that waits for it now}."""
 out={}
 for at in range(0,len(ids),400):
  part=ids[at:at+400]
  for r in c.execute(f"SELECT f.task,f.step,x.steps,r.name FROM people_from f JOIN recipe_flow_runs x ON x.id=f.run JOIN routines r ON r.id=x.routine WHERE x.state='running' AND f.task IN ({','.join('?'*len(part))})",part).fetchall():
   if not json.loads(r['steps']).get(r['step'],{}).get('over'): out[r['task']]=r['name']
 return out
def _ps_before(state,sid):
 """The person's steps whose answer this step gets: the ones it waits for, also through an approval or a step that was left out."""
 out=set(); seen=set(); look=list((state.get(sid,{}).get('plan') or {}).get('after') or [])
 while look:
  a=look.pop()
  if a in seen: continue
  seen.add(a); x=state.get(a,{}); plan=x.get('plan') or {}
  if plan.get('ask'): out.add(a)
  if plan.get('kind')=='approval' or x.get('state') in ('skipped','not_needed'): look+=plan.get('after') or []
 return out
def ps_answer_lines(c,t):
 """What the people of the steps before this one wrote, as a quoted block (people_tasks.people_answer_lines does the same for work that waits for a person)."""
 if not t['project']: return []
 ids={t['id'],*(m['id'] for m in _bd._group_members(c,t))}; found=[]
 for r in c.execute("SELECT f.step,p.words,p.answer,p.finished,x.steps FROM people_from f JOIN people_tasks p ON p.id=f.task JOIN recipe_flow_runs x ON x.id=f.run WHERE f.project=? AND p.state='done' AND p.answer<>'' ORDER BY p.finished DESC LIMIT 200",(t['project'],)).fetchall():
  state=json.loads(r['steps'])
  if any(x.get('task') in ids and r['step'] in _ps_before(state,sid) for sid,x in state.items()): found.append(r)
 return _pt.people_quote(c,found[:5])
if ps_answer_lines not in _bd.WORK_PROMPT_EXTRAS: _bd.WORK_PROMPT_EXTRAS.append(ps_answer_lines)
