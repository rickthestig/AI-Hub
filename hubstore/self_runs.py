"""Everything that runs by itself, on one page (hub 1.276.0; docs/runs-by-itself.md): flows, routines, rules, addresses from outside, scheduled tests, dependency
checks, the README refresh, work from GitHub or GitLab and repeating board work, each with on or off, what starts it, its last run and how that ended, and the next one.

It keeps nothing of its own: it reads what each of these keeps, and every switch, Run now and form is that part's own operation, with its own rights and checks.
- A reader sees a part when their role may call that part's own read (SR_PARTS), and a narrower admin only the projects they are in, as elsewhere.
- last: {at, state, detail}; state is ok, bad, going, held or none. next: seconds since 1970, or None with next_says.
- held: why it would not run now though it is on. holds: what holds back everything in this project or hub.
- flow_new makes a flow in one go: the routine behind it is off the clock and does nothing else (a flow has belonged to a routine since 1.157.0, and still does)."""
import json, logging, time
from hubstore.admins import admin_may, admin_reads
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _label, project as _sr_project
from hubstore.redact import redact

SR_KINDS=dict(flow='Flow',routine='Routine',rule='Rule',address='Address from outside',test='Scheduled test',tester='App tester',deps='Dependency check',readme='README refresh',git='Work from Git',job='Repeating board work')
SR_PARTS=dict(flow='routines_list',routine='routines_list',rule='event_rules_get',address='outside_get',test='maint_tests_get',tester='app_tester_get',deps='deps_get',readme='readme_refresh_get',git='git_work_get',job='plugins_list')   # kind: the read that part has
_LOG=logging.getLogger('aihub.self_runs')

class _Sr:
 """One look: who reads, the projects they may see, and the rows found."""
 def __init__(self,c,project,actor,now):
  self.now=now; self.actor=actor; self.one=project; self.rows=[]; self.why={}
  self.names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects').fetchall() if (not project or r['id']==project) and admin_reads(c,actor,r['id'])}
  self.mine=bool(actor) and actor.get('role')!='owner'   # sees only their projects
  self.archived={r[0] for r in c.execute('SELECT project FROM project_flags').fetchall()}
 def may(self,op): return not self.actor or admin_may(self.actor.get('role'),op)
 def held(self,c,pid):
  """Why nothing starts by itself in this project now (hubstore/flow_starts.py asks the same)."""
  if pid not in self.why:
   from hubstore.flow_starts import _fs_wait
   self.why[pid]=_fs_wait(c,dict(project=pid,enabled=True),self.now)
  return self.why[pid]
 def add(self,kind,id,name,pid,on,starts,last=None,next=None,next_says='',held='',yes=None,no=None,run=None,drop=None,off_why='',more=None):
  """yes, no: (operation, arguments) that turn it on and off; run: starts it now; drop: deletes it. Each only for a reader who may call it."""
  op=lambda x: dict(op=x[0],args=x[1]) if x and self.may(x[0]) else None
  a=last or {}
  self.rows.append(dict(kind=kind,id=id,name=_cut(redact(' '.join(str(name or '').split())),300) or SR_KINDS[kind],project=pid,project_name=self.names.get(pid,''),on=bool(on),off_why=_cut(redact(off_why or ''),300),starts=starts,
   last=dict(at=a.get('at'),state=a.get('state') or 'none',detail=_cut(redact(a.get('detail') or ''),300)),next=next if on and not (pid and pid in self.archived) else None,next_says=next_says if on else '',held=_cut(redact(held or ''),300) if on else '',
   switch=op(no if on else yes),run=op(run),drop=op(drop),**(more or {})))
def _state(word,ok=('done','passed','answered','proposed','no_change'),bad=('failed','timed_out','infra','expired','stopped','unknown')):
 return 'ok' if word in ok else 'bad' if word in bad else 'held' if word in ('skipped','missed','held','cancelled') else 'next' if word=='pending' else 'going'

# ---- each part -----------------------------------------------------------------------------------------------------------------------------------------
def _flows(c,x):
 from hubstore.flow_starts import _fs_view
 for r in c.execute('SELECT r.id,r.name,r.schedule,x.project,x.kind,x.trigger FROM recipe_flows f JOIN routines r ON r.id=f.routine JOIN recipes x ON x.routine=r.id ORDER BY lower(r.name),r.id').fetchall():
  if r['project'] not in x.names: continue
  v=_fs_view(c,r['id'],x.now); rules=[g for g in v['rules'] if g['on']]; n=len(rules)
  ways=[w for w in (v['when'],'after a save, once the project is quiet' if v['on_save'] else '') if w] if v['on'] else []
  if n: ways.append('a rule' if n==1 else f'{n} rules')
  run=c.execute('SELECT * FROM recipe_flow_runs WHERE routine=? ORDER BY started DESC LIMIT 1',(r['id'],)).fetchone(); left=v['log'][0] if v['log'] and v['log'][0]['state'] in ('skipped','failed') else None
  last=dict(at=run['started'],state=_state(run['state']),detail=_flow_said(c,run)) if run else None
  if left and (not run or left['at']>run['started']): last=dict(at=left['at'],state='bad' if left['state']=='failed' else 'held',detail='It did not start: '+left['detail'])
  wait=v['waiting']; own=bool(r['schedule']) or r['trigger']!='schedule'   # its routine does something of its own as well: that one is a row among the routines
  can=bool(v['schedule'] or v['on_save'])
  x.add('flow',r['id'],r['name'],r['project'],v['on'] or n>0,_first(', and '.join(ways)) if ways else 'Only when you press Run now',last,wait['at'] if wait else v['next_run'],
   'When its rule sees something' if n and not v['next_run'] else '',v['held'] or (x.held(c,r['project']) if n else ''),('self_flow_switch',dict(id=r['id'],on=True)) if can else None,
   ('self_flow_switch',dict(id=r['id'],on=False)) if v['on'] else None,('recipe_flow_run',dict(id=r['id'])),None if own else ('routine_delete',dict(id=r['id'],undo=True)),v['off_why'],dict(by_hand=not v['on'] and not n))
def _first(t): return t[:1].upper()+t[1:]
def _flow_said(c,run):
 """How a run stands, in words for a reader of the flow."""
 from hubstore.recipe_flows import _can_approve, _run_plan
 state=json.loads(run['steps']); bad=[k for k,v in state.items() if v['state']=='failed']
 if run['state']=='done': return 'Every step ended well'
 if run['state']=='stopped': return 'It stopped: its recipe went or changed'
 if run['state']=='failed': return 'It stopped at '+', '.join(bad[:3]) if bad else 'It did not finish'
 gates=[k for k in state if _can_approve(c,run,k)]
 if gates: return 'Waits for your approval of '+', '.join(gates[:3])
 ask=next((s['ask'] for s in _run_plan(c,run) if s.get('ask') and state.get(s['id'],{}).get('ask') and not state[s['id']].get('over')),None)
 if ask:
  from hubstore.person_steps import ps_who
  return 'Waits for '+('you' if ask['who']=='' else ps_who(c,ask))
 return 'Still going'
def _routines(c,x):
 from hubstore.prompt_blanks import PB_RE
 from hubstore.routines import _view
 flows={r[0] for r in c.execute('SELECT routine FROM recipe_flows').fetchall()}
 for r in c.execute('SELECT * FROM routines ORDER BY lower(name),id').fetchall():
  v=_view(c,r); rec=v.get('recipe') or {}; pid=rec.get('project') or ''; trig=rec.get('trigger')
  if pid and pid not in x.names or x.one and pid!=x.one: continue
  own=trig in ('save','check_failed')
  if r['id'] in flows and not v['schedule'] and not own: continue   # it is there for its flow
  if not v['schedule'] and not own and not pid: continue   # a saved prompt, sent by hand
  y=v['last_run']; z=rec.get('last')
  last=dict(at=y['at'],state=_state(y['status']),detail=y['detail'] or y['reply']) if y else None
  if z and (not y or z['at']>y['at']): last=dict(at=z['at'],state=_state(z['state']),detail=z['detail'] or z['state_text'])
  starts='After a save, once the project is quiet' if trig=='save' else 'When checks before going live fail' if trig=='check_failed' else v['when'] if v['schedule'] else 'Only when you press Run now'
  room=v.get('room')   # 1.274.0 (hubstore/plan_room.py): its planned runs wait until its plan has room
  if room: starts+=', when its plan has room'
  waits='It waits for room in its plan'+(': '+room['words'] if room['words'] else '') if room and room['due'] else ''
  blanks=bool(PB_RE.search(v['prompt'] or '')) or bool(c.execute('SELECT 1 FROM prompt_blanks WHERE routine=?',(r['id'],)).fetchone())
  x.add('routine',r['id'],v['name'],pid,v['enabled'] and bool(v['schedule'] or own),starts,last,None if room else v['next_run'],('As soon as there is room' if room['due'] else 'From its time on, when there is room') if room else 'When that happens' if own else '',rec.get('paused_why') or (x.held(c,pid) if pid else x.stop) or waits,('self_routine_switch',dict(id=r['id'],on=True)),('self_routine_switch',dict(id=r['id'],on=False)),
   None if blanks else ('routine_run',dict(id=r['id'])),more=dict(by_hand=not v['schedule'] and not own))
def _rules(c,x):
 from hubstore.event_rules import _hub, _view, _why_now
 on=_hub(c)['on']
 for r in c.execute('SELECT * FROM event_rules ORDER BY created,id').fetchall():
  if r['project'] not in x.names: continue
  v=_view(c,r,x.now); y=v['runs'][0] if v['runs'] else None; h=v['last_held']; due=None
  last=dict(at=y['at'],state=_state(y['state']),detail=y['detail']) if y else None
  if h and (not y or h['at']>y['at']): last=dict(at=h['at'],state='held',detail='It did nothing: '+h['detail'])
  if r['trigger']=='quiet':
   s=c.execute('SELECT max(created) FROM checkpoints WHERE project=?',(r['project'],)).fetchone()[0]; due=max(s or 0,r['since'])+v['days']*86400
   if y and s and y['at']>s or due<x.now: due=None   # it ran for this quiet time
  a=dict(project_id=r['project'],id=r['id'])
  x.add('rule',r['id'],v['sentence'],r['project'],r['enabled'],f"When it happens, at most {v['max_day']} time{'' if v['max_day']==1 else 's'} in 24 hours",last,due,'' if due else 'When it happens',_why_now(c,r,x.now) if on else 'Rules are off for the whole hub',
   ('event_rule_switch',dict(a,on=True)),('event_rule_switch',dict(a,on=False)),off_why=v['off_why'])
def _addresses(c,x):
 from hubstore.outside import _od_closed, _od_problem, _od_today
 does=dict(task='adds work to the board',person='gives a person a task',alert='sends an alert')
 for d in c.execute('SELECT * FROM outside_doors ORDER BY made DESC,id').fetchall():
  if d['project'] not in x.names: continue
  y=c.execute("SELECT * FROM outside_calls WHERE door=? AND state NOT IN ('tried','new') ORDER BY at DESC,id DESC LIMIT 1",(d['id'],)).fetchone(); on=d['state']!='off'; n=_od_today(c,d['id'],x.now)
  last=dict(at=y['at'],state='ok' if y['state']=='started' else 'bad' if y['state'] in ('failed','dropped') else 'held',detail=y['why'] or ('It started its work' if y['state']=='started' else 'It started nothing')) if y else None
  a=dict(project_id=d['project'],id=d['id'])
  x.add('address',d['id'],d['name'],d['project'],on,_first(f"a call from outside {does.get(d['then_'],'starts work')}")+f", at most {d['max_day']} a day"+(', each after your yes' if d['ask'] else ''),last,None,'It only listens: nothing starts yet' if d['state']=='listen' else 'When a call comes',
   _od_closed(c,d) or x.held(c,d['project']) or (f"It already started {n} in 24 hours (its limit)" if n>=d['max_day'] else ''),None if _od_problem(d) else ('outside_on',a),('outside_off',a),off_why=d['off_why'])
def _tests(c,x):
 from hubstore.maint_tests import maint_tests_get
 for (pid,) in c.execute('SELECT DISTINCT project FROM mt_schedules').fetchall():
  if pid not in x.names: continue
  for s in maint_tests_get(pid)['schedules']:
   y=s['last']; now=next((r for r in s['runs'] if r['state'] not in ('passed','failed','timed_out','infra','skipped','missed','cancelled')),None); a=dict(project_id=pid,id=s['id'])
   last=dict(at=now['started'] or now['occurrence'],state='going',detail=now['outcome']) if now else dict(at=y['finished'] or y['occurrence'],state=_state(y['state']),detail=f"{y['outcome']}, revision {y['revision']}"+(': '+y['detail'] if y['detail'] and y['state']!='passed' else '')) if y else None
   x.add('test',s['id'],s['name'],pid,s['state']=='on',s['when'],last,s['next_at'],yes=('maint_tests_state',dict(a,state='on')),no=('maint_tests_state',dict(a,state='paused')),run=('maint_tests_run_now',a) if s['state']=='on' else None,off_why='' if s['state']=='on' else s['reason'])
def _testers(c,x):   # 1.322.0 (hubstore/app_tester.py)
 from hubstore.app_tester import AT_LIVE, _at_next, _at_row
 from hubstore.routines import _parse, _when, _zone
 for (pid,) in c.execute('SELECT project FROM at_settings').fetchall():
  if pid not in x.names: continue
  state,s,row=_at_row(c,pid); on=state=='on'
  if not on and not x.one: continue
  y=c.execute('SELECT * FROM at_runs WHERE project=? ORDER BY created DESC LIMIT 1',(pid,)).fetchone()
  last=dict(at=y['finished'] or y['started'] or y['created'],state='going' if y['state'] in AT_LIVE else 'held' if y['state']=='stopped' else _state(y['state']),detail=y['detail']) if y else None
  if row['said'] and (not y or row['last_planned'] and row['last_planned']>y['created']): last=dict(at=row['last_planned'],state='held',detail=row['said'])
  a=lambda v: ('app_tester_set',dict(project_id=pid,on=v))
  x.add('tester',pid,SR_KINDS['tester'],pid,on,_first(_when(_parse(s['schedule']),_zone(s['tz'],s['utc_offset'])[1])) if s['schedule'] else 'Only when you press Run now',last,_at_next(s,row,x.now),'',x.held(c,pid) if s['schedule'] else '',a(True),a(False),('app_tester_run',dict(project_id=pid)) if on else None)
def _deps(c,x):
 from hubstore.deps import _dp_row, _dp_schedule, _dp_settings
 from hubstore.routines import _when
 for pid in x.names:
  row=_dp_row(c,pid); s=_dp_settings(row); on=bool(s['on'])
  if not on and not x.one: continue
  p,_,zone=_dp_schedule(s); y=c.execute('SELECT * FROM dep_checks WHERE project=? ORDER BY at DESC LIMIT 1',(pid,)).fetchone(); ways=[w for w in ('after a save' if s['check'] in ('save','both') else '',_when(p,zone) if p[0] and s['check'] in ('schedule','both') else '') if w]
  a=lambda v: ('deps_set',dict(project_id=pid,settings=dict(on=v)))
  x.add('deps',pid,SR_KINDS['deps'],pid,on,_first(', and '.join(ways)) if ways else 'Only when you press Run now',dict(at=y['at'],state='ok',detail=y['summary'] or f"{y['total']} looked at") if y else None,row['next_check'] or None if row else None,
   'After the next save' if s['check'] in ('save','both') else '',yes=a(True),no=a(False),run=('deps_check_now',dict(project_id=pid)) if on else None)
def _readme(c,x):
 from hubstore.readme_refresh import _enabled, _row, _run_view, _settings
 for pid in x.names:
  row=_row(c,pid); s=_settings(row); on=_enabled(c,pid,s)
  if not on and not x.one: continue
  r=c.execute('SELECT * FROM readme_runs WHERE project=? ORDER BY created DESC LIMIT 1',(pid,)).fetchone(); y=_run_view(c,r) if r else None; a=lambda v: ('readme_refresh_set',dict(project_id=pid,settings=dict(on=v)))
  x.add('readme',pid,SR_KINDS['readme'],pid,on,f"When the version rises by a {s['trigger']} step or more" if s['trigger']!='patch' else 'When the version rises',dict(at=y['finished'] or y['created'],state='held' if y['state']=='asking' else 'next' if y['state']=='waiting' else _state(y['state']),detail=y['why'] or y['words']) if y else None,None,'When the version rises',
   x.held(c,pid),a(True),a(False),('readme_refresh_now',dict(project_id=pid)) if on else None)
def _git(c,x):
 from hubstore.git_work import GW_PARTS, NAMES, _gl_row, _gw_row, _gw_settings, _why_rests
 words=dict(issues='Issues become work',builds='Failed checks become work',pulls='Comments and conflicts on pull requests become work')
 for pid in x.names:
  row=_gl_row(c,pid); w=_gw_row(c,pid); s=_gw_settings(w)
  if not row: continue
  for k in GW_PARTS:
   if not s[k] and not x.one: continue
   n=c.execute('SELECT count(*) FROM git_work_items WHERE project=? AND kind=?',(pid,dict(issues='issue',builds='build',pulls='pull')[k])).fetchone()[0]; a=lambda v: ('git_work_set',dict(project_id=pid,settings={k:v}))
   x.add('git',pid+':'+k,f"{words[k]} ({NAMES[row['provider']]})",pid,s[k],f"A look every {s['every']} minutes"+(', each after your yes' if s['ask'] else ''),dict(at=w['looked'],state='bad' if w['error'] else 'ok',detail=w['error'] or f"{n} taken so far") if w and w['looked'] and s[k] else None,
    w['next_look'] if w and s[k] else None,'',(_why_rests(c,row,w,s) if w else '') or x.held(c,pid),a(True),a(False),('git_work_look',dict(project_id=pid)) if s[k] else None,off_why=(w['why'] if w else '') if not s[k] else '',more=dict(part=k))
def _jobs(c,x):
 from hubstore.plugins import _pl_active, _pl_board, _pl_hub, _pl_job_sched, _pl_load, _pl_settings, _pl_targets, _pl_zone
 from hubstore.routines import _when
 h=_pl_hub(c)
 for p in (_pl_load(r) for r in c.execute('SELECT * FROM plugins ORDER BY id').fetchall()):
  s=_pl_settings(p); live=_pl_active(c,p,'board',h)
  if not live and p['state']!='on': continue   # a plugin that is off is no list of jobs
  for j in p['m'].get('jobs',[]):
   try: sched=_pl_job_sched(s,j)
   except ValueError: continue
   for pid in _pl_targets(c,s,j):
    if pid and pid not in x.names or x.one and pid!=x.one: continue
    y=c.execute('SELECT * FROM plugin_runs WHERE plugin=? AND job=? AND project=?',(p['id'],j['key'],pid)).fetchone(); t=c.execute('SELECT status,note FROM board_tasks WHERE id=?',(y['task'],)).fetchone() if y and y['task'] else None
    st='' if not t else 'ok' if t['status']=='done' else 'bad' if t['status'] in ('needs_you','cancelled') else 'going'; a=lambda off: ('plugin_settings_set',dict(id=p['id'],jobs={j['key']:dict(off=off)}))
    x.add('job',f"{p['id']}:{j['key']}:{pid}",f"{j['title']} ({p['m'].get('name') or p['id']})",pid,sched is not None,_when(sched,_pl_zone(s['tz'],None)[1]) if sched and sched[0] else 'Only when you press Run now',dict(at=y['last'],state=st or ('held' if y['note'] else 'ok'),detail=(t['note'] if t and st=='bad' else '') or y['note'] or {'ok':'Done','going':'On the board'}.get(st,'')) if y and y['last'] else None,
     y['next'] if y else None,'',('' if live else 'Plugins are off, or this one may not add to the board') or (x.held(c,pid) if pid else x.stop),a(False),a(True),('plugin_job_run_now',dict(id=p['id'],job=j['key'],project_id=pid)) if live else None,more=dict(plugin=p['id']))
SR_LOOKS=dict(flow=_flows,routine=_routines,rule=_rules,address=_addresses,test=_tests,tester=_testers,deps=_deps,readme=_readme,git=_git,job=_jobs)

# ---- what holds everything back ----------------------------------------------------------------------------------------------------------------------
def _holds(c,x):
 """[{what, says, project}]: what: stop, archived, paused, policy, look or rules."""
 from hubstore.automation_control import _default, _in_window, _row, _when
 from hubstore.event_rules import _hub
 out=[]; add=lambda what,says,pid='': out.append(dict(what=what,says=_cut(redact(says),300),project=pid,project_name=x.names.get(pid,'')))
 if x.stop: add('stop',x.stop+': nothing that agents do starts')
 for pid in x.names:
  if pid in x.archived:
   if x.one: add('archived','This project is archived: nothing starts by itself here',pid)
   continue
  if not x.may('control_get'): continue
  row=_row(c,pid)
  if not row: continue
  pol=row['policy'] or _default()
  if row['state']=='paused': add('paused','Automation is paused'+(': '+row['reason'] if row['reason'] else '')+'. Nothing goes to agents until you turn it on again',pid)
  elif not pol['actions'].get('hand_out',True): add('policy','What may run by itself is set to nothing: work is added and waits for you',pid)
  elif x.one:
   inside,nxt=_in_window(pol['window'],x.now)
   if not inside: add('policy','Outside the hours in which work may start by itself'+(f" (they start {_when(nxt,pol['window'])})" if nxt else ''),pid)
 if x.may('look_limit_get'):   # 1.273.0: while as much waits for you as you allow, agents start nothing new
  from hubstore.look_limit import look_state
  for s in look_state(c,x.now,set(x.names)|(set() if x.one or x.mine else {''})):
   if s['project'] not in x.archived: add('look',f"Waiting for you: at most {s['most']}, and {s['waiting']} wait{'s' if s['waiting']==1 else ''}"+(f" while {s['working']} {'is' if s['working']==1 else 'are'} being worked on" if s['working'] else '')+(': agents start nothing new here' if s['project'] else ': agents start nothing new without a project')+' until you decide or something is done',s['project'])
 if x.may('event_rules_get') and not _hub(c)['on']: add('rules','Rules are off for the whole hub: no rule does anything')
 return out
def self_runs_of(actor,project_id='',now=None):
 if not isinstance(project_id,str): raise ValueError('project_id is text')
 now=now or time.time()
 with connect() as c:
  if project_id:
   _sr_project(c,project_id)
   if not admin_reads(c,actor,project_id): raise ValueError('Project not found')
  x=_Sr(c,project_id,actor,now)
  from hubstore.guardrails import _stop
  x.stop='Every agent is stopped (Settings, Security, Agent guardrails)' if _stop(c) else ''
  failed=[]; hidden=[]
  for kind,look in SR_LOOKS.items():
   if not x.may(SR_PARTS[kind]): hidden.append(kind); continue
   n=len(x.rows)
   try: look(c,x)
   except Exception:   # one part that cannot be read does not take the page away, and says so
    _LOG.exception('Runs by itself: could not read %s',kind); del x.rows[n:]; failed.append(kind)
  holds=_holds(c,x); new=[k for k,op in dict(flow='flow_new',routine='routine_save',rule='event_rule_save',address='outside_make').items() if x.may(op)] if not project_id or project_id not in x.archived else []
 order={k:i for i,k in enumerate(SR_KINDS)}
 rows=sorted(x.rows,key=lambda r:(not r['on'],order[r['kind']],r['project_name'].lower(),r['name'].lower()))
 return dict(now=now,project=project_id,project_name=x.names.get(project_id,''),kinds=SR_KINDS,rows=rows,on=sum(r['on'] for r in rows),holds=holds,failed=failed,hidden=hidden,new=new)

# ---- a flow in one go, and the two switches that have no operation of their own -------------------------------------------------------------------------
def flow_new_of(project_id,name,steps):
 from hubstore.person_steps import ps_check
 from hubstore.recipe_flows import recipe_flow_set, rf_clean
 from hubstore.routines import routine_delete, routine_save
 if not isinstance(name,str) or not name.strip(): raise ValueError('Give the flow a name')
 clean=rf_clean(steps)
 with connect() as c: _sr_project(c,project_id); ps_check(c,clean,project_id)
 r=routine_save(name=' '.join(name.split()),recipe=dict(kind='status',project=project_id,trigger='schedule'))   # no schedule and no AI: it never runs by itself, and is where the flow lives
 try: return dict(recipe_flow_set(r['id'],steps),name=r['name'])
 except Exception: routine_delete(r['id']); raise
def self_routine_switch_of(id,on):
 """A routine's own save, with what it holds now: a page that is hours old never writes an old prompt back."""
 from hubstore.routines import _get, routine_save
 if type(on) is not bool: raise ValueError('on is true or false')
 with connect() as c:
  if not on:   # off always works, also when its computer or its project is gone and the form would be refused
   from hubstore.routines import SAVERS
   c.execute('BEGIN IMMEDIATE'); r=_get(c,id); c.execute('UPDATE routines SET enabled=0,next_run=NULL,updated=? WHERE id=?',(time.time(),r['id']))
   for fn in SAVERS: fn(c,r['id'],None,r['target'],False)
   return dict(id=r['id'],on=False,next=None)
  r=dict(_get(c,id))
 v=routine_save(r['id'],r['name'],r['prompt'],r['target'],r['agent'],r['schedule'],r['tz'],r['utc_offset'],on)
 return dict(id=v['id'],on=v['enabled'],next=v['next_run'])
def self_flow_switch_of(id,on,actor=None):
 """flow_starts_set with what is saved for this flow."""
 from hubstore.flow_starts import _fs_paths, _fs_row, flow_starts_set
 if type(on) is not bool: raise ValueError('on is true or false')
 with connect() as c: r=_fs_row(c,id)
 if not r: raise ValueError('Say first when it starts by itself: open the flow, Start by itself')
 v=flow_starts_set(id,on,r['schedule'],r['tz'],r['utc_offset'],bool(r['on_save']),_fs_paths(r),r['quiet'],r['max_day'],bool(r['only_new']),_actor=actor)
 return dict(id=id,on=v['on'],next=v['next_run'])
