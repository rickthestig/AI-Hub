"""Automation control per project (hub 1.175.0; P0 CONTROL of the ranked proposals, docs/orchestration-roadmap.md; docs/automation-control.md).

One policy per project says what may happen by itself: the board handing work out, merging reviewed work, and deploying a save to the
project's home computers; in which time window; within which spending (the project's own spend caps in the routing rules, hubstore/
route_rules.py, which the board already keeps); and when to stop by itself (failures in a row, unknown cost in the cost ledger, a failed
deploy). A dry run explains each allow and each denial, now or at another time. Pausing stops new side effects (no new hand-out, no merge,
deploys held), keeps every finished step and lists what is still running; resuming checks the stop switch, the window, the spending and the
stop conditions again first.

It reuses the existing controls instead of adding new paths: the board's routing hook (route_rules.BLOCK_HOOKS) for hand-outs, the board's
merge hook (board.MERGE_HOLDS) for merges and the deploy gates (tasks.GATES, GATED, GATE_HOLDS) for deploys. The hub-wide stop switch
(guardrails) stays above it. A project with no policy is not affected. New tables only; plain SQL."""
import calendar, json, re, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import project
from hubstore import tasks as _tasks, route_rules as _rr, board as _board

ACTIONS=('hand_out','merge','deploy')
ACTION_WORDS=dict(hand_out='Hand board work out',merge='Merge reviewed work',deploy='Deploy a save to the home computers')
DAYS=('Mon','Tue','Wed','Thu','Fri','Sat','Sun')
HHMM=re.compile(r'([01]\d|2[0-3]):([0-5]\d)|24:00')
ZONE=re.compile(r'[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){0,2}')
STOP_MAX=dict(failures_in_row=50,unknown_cost_usd=100000)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS ac_policies(project TEXT PRIMARY KEY,policy TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'on',reason TEXT NOT NULL DEFAULT '',
  paused_at REAL,paused_by TEXT NOT NULL DEFAULT '',updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS ac_holds(task TEXT PRIMARY KEY,project TEXT NOT NULL,reason TEXT NOT NULL DEFAULT '',since REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS ac_events(project TEXT NOT NULL,at REAL NOT NULL,what TEXT NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS ac_events_project ON ac_events(project,at);
 ''')

def _default(): return dict(actions={a:True for a in ACTIONS},window=None,spending=dict(spend_day=0,spend_month=0),stop=dict(failures_in_row=0,unknown_cost_usd=0,failed_deploy=False))
def _clean(given):
 """A policy as stored, from what the owner sent; ValueError with a plain reason otherwise."""
 if not isinstance(given,dict): raise ValueError('policy must be an object')
 p=_default()
 acts=given.get('actions',{})
 if not isinstance(acts,dict) or set(acts)-set(ACTIONS) or any(not isinstance(v,bool) for v in acts.values()): raise ValueError('actions is {hand_out, merge, deploy}: true or false each')
 p['actions'].update(acts)
 w=given.get('window')
 if w not in (None,{}):
  if not isinstance(w,dict) or set(w)-{'days','start','end','tz_minutes','tz'}: raise ValueError('window is {days, start, end, tz_minutes, tz}')
  days=w.get('days',list(range(7)))
  if not isinstance(days,list) or not days or any(isinstance(d,bool) or not isinstance(d,int) or not 0<=d<=6 for d in days): raise ValueError('window.days lists weekdays, 0 (Monday) to 6 (Sunday)')
  start,end=str(w.get('start','00:00')),str(w.get('end','24:00'))
  if not HHMM.fullmatch(start) or not HHMM.fullmatch(end) or start=='24:00': raise ValueError('window.start and end are HH:MM (end may be 24:00)')
  if _mins(start)==_mins(end): raise ValueError('window.start and end must differ')
  tz=w.get('tz_minutes',0)
  if isinstance(tz,bool) or not isinstance(tz,int) or not -840<=tz<=840: raise ValueError('window.tz_minutes is minutes east of UTC')
  p['window']=dict(days=sorted(set(days)),start=start,end=end,tz_minutes=tz)
  zone=w.get('tz')   # 1.200.0 (UX-SAFETY): a time zone name follows local time through clock changes; tz_minutes alone is a fixed offset
  if zone not in (None,''):
   if not isinstance(zone,str) or not ZONE.fullmatch(zone): raise ValueError('window.tz is a time zone name such as Europe/Berlin')
   if _zone(zone) is None: raise ValueError(f'This hub cannot read the time zone {zone} (its computer has no time zone data): choose a fixed offset instead')
   p['window']['tz']=zone
 s=given.get('spending',{})
 if not isinstance(s,dict) or set(s)-{'spend_day','spend_month'}: raise ValueError('spending is {spend_day, spend_month} in dollars, 0 for none')
 for k,v in s.items():
  if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=1e6: raise ValueError(f'spending.{k} is dollars, 0 to 1000000')
  p['spending'][k]=float(v)
 st=given.get('stop',{})
 if not isinstance(st,dict) or set(st)-{'failures_in_row','unknown_cost_usd','failed_deploy'}: raise ValueError('stop is {failures_in_row, unknown_cost_usd, failed_deploy}')
 for k in ('failures_in_row','unknown_cost_usd'):
  if k in st:
   v=st[k]
   if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=STOP_MAX[k] or (k=='failures_in_row' and v!=int(v)): raise ValueError(f'stop.{k} is 0 (off) to {STOP_MAX[k]}')
   p['stop'][k]=int(v) if k=='failures_in_row' else float(v)
 if 'failed_deploy' in st:
  if not isinstance(st['failed_deploy'],bool): raise ValueError('stop.failed_deploy is true or false')
  p['stop']['failed_deploy']=st['failed_deploy']
 return p
def _mins(hhmm): h,m=hhmm.split(':'); return int(h)*60+int(m)

UNREADABLE='The saved policy of this project cannot be read. Save it again under Runs by itself'
def _policy_of(d):
 """1.307.0: a policy that cannot be read holds its own project, as a pause does, until somebody saves one again. It neither lets work out nor stops the others."""
 try:
  p=json.loads(d['policy']); full=_default()
  if not isinstance(p,dict) or any(k not in p or not isinstance(p[k],type(v)) for k,v in full.items() if v is not None): raise ValueError('not a policy')
  d['policy']=p
 except (TypeError,ValueError): d.update(policy=_default(),state='paused',reason=UNREADABLE)
 return d
def _row(c,pid):
 r=c.execute('SELECT * FROM ac_policies WHERE project=?',(pid,)).fetchone()
 return _policy_of(dict(r)) if r else None
def _event(c,pid,what,by,now=None): c.execute('INSERT INTO ac_events(project,at,what,by) VALUES(?,?,?,?)',(pid,now or time.time(),_cut(what,300),str(by)[:64]))

# ---- the window ---------------------------------------------------------------------------------------------------------------------------
def _zone(name):
 try:
  from zoneinfo import ZoneInfo
  return ZoneInfo(name)
 except Exception: return None
def _offsets(w):
 """Minutes east of UTC at a time: the zone's own offset then (clock changes included) when the window names a zone, else tz_minutes.
 Cached per hour within one call."""
 z=_zone(w['tz']) if w.get('tz') else None
 if z is None: return lambda ts:w['tz_minutes']
 import datetime
 cache={}
 def off(ts):
  h=int(ts//3600)
  if h not in cache: cache[h]=int(datetime.datetime.fromtimestamp(h*3600+1,z).utcoffset().total_seconds()//60)
  return cache[h]
 return off
def _inside(w,d,mm):
 a,b=_mins(w['start']),_mins(w['end'])
 if a<b: return d in w['days'] and a<=mm<b
 return (d in w['days'] and mm>=a) or (((d-1)%7) in w['days'] and mm<b)   # a window past midnight belongs to the day it starts
def _changes(w,now,minutes,off=None):
 """(inside now, [each later minute's timestamp where it opens or closes]) over the next `minutes`."""
 off=off or _offsets(w)
 def at(ts):
  t=time.gmtime(ts+off(ts)*60); return _inside(w,t.tm_wday,t.tm_hour*60+t.tm_min),t.tm_sec
 now_in,sec=at(now); state=now_in; out=[]
 base=now-sec
 for step in range(1,minutes+1):
  ts=base+step*60; s,_=at(ts)
  if s!=state: out.append(ts); state=s
 return now_in,out
def _in_window(w,now):
 """(inside, when it next opens or closes as seconds since 1970)."""
 if not w: return True,None
 inside,ch=_changes(w,now,8*24*60)   # minute by minute up to a week ahead
 return inside,(ch[0] if ch else None)
def window_next(w,now,n=3):
 """The next n times the window is open: [{opens, closes}] (the first may have opened already), up to three weeks ahead."""
 if not w: return []
 inside,ch=_changes(w,now,21*24*60)
 out=[];opened=now if inside else None
 for ts in ch:
  if opened is None: opened=ts
  else: out.append(dict(opens=opened,closes=ts,open_now=opened==now)); opened=None
  if len(out)>=n: break
 return out
def _zone_words(w,ts):
 if w.get('tz') and _zone(w['tz']): return w['tz']
 tz=_offsets(w)(ts); return f'UTC{tz/60:+g}' if tz else 'UTC'
def _when(ts,w):
 if ts is None: return ''
 if isinstance(w,int): w=dict(tz_minutes=w)
 return time.strftime('%a %H:%M',time.gmtime(ts+_offsets(w)(ts)*60))+(lambda z:' UTC' if z=='UTC' else f' ({z})')(_zone_words(w,ts))

# ---- stop conditions ------------------------------------------------------------------------------------------------------------------------
def _failures_in_row(c,pid):
 n=0
 for r in c.execute("SELECT status FROM board_tasks WHERE project=? AND kind='task' AND status IN ('done','needs_you') ORDER BY updated DESC LIMIT 60",(pid,)):
  if r['status']!='needs_you': break
  n+=1
 return n
def _unknown_cost(c,pid):
 try: return round(sum(r[0] or 0 for r in c.execute("SELECT estimate FROM cl_attempts WHERE project=? AND state='unknown'",(pid,))),6)
 except Exception: return 0.0
def _deploy_failed(c,pid):
 r=c.execute("SELECT status FROM tasks WHERE project=? AND kind='sync' AND status IN ('done','failed') ORDER BY finished DESC LIMIT 1",(pid,)).fetchone()
 return bool(r and r['status']=='failed')
def _stops(c,pid,pol):
 """The stop conditions that are met now, in words."""
 st=pol['stop']; out=[]
 if st['failures_in_row']:
  n=_failures_in_row(c,pid)
  if n>=st['failures_in_row']: out.append(f'{n} board tasks in a row needed you (the policy stops at {st["failures_in_row"]})')
 if st['unknown_cost_usd']:
  u=_unknown_cost(c,pid)
  if u>=st['unknown_cost_usd']: out.append(f'${u:.2f} of board work has no reported cost yet (the policy stops at ${st["unknown_cost_usd"]:.2f})')
 if st['failed_deploy'] and _deploy_failed(c,pid): out.append('The last deploy to a home computer failed')
 return out

# ---- the verdict ------------------------------------------------------------------------------------------------------------------------
def _why(c,pid,action,now,row=None,policy=None):
 """'' when the policy lets `action` happen by itself now, else why not (in words)."""
 row=row if row is not None else _row(c,pid)
 if not row and policy is None: return ''
 pol=policy or row['policy']
 if row and policy is None and row['state']=='paused': return 'Automation is paused for this project'+(': '+row['reason'] if row['reason'] else '')
 if not pol['actions'].get(action,True): return f"The project's policy does not let it {ACTION_WORDS[action].lower()} by itself"
 inside,nxt=_in_window(pol['window'],now)
 if not inside: return "Outside the policy's time window"+(f" (it opens {_when(nxt,pol['window'])})" if nxt else '')
 return ''
UNCHECKED='The hub could not check whether this project is paused, so nothing starts here for now. It looks again by itself'
def _hold(c,t,action,now):
 """1.307.0: the board passes over a check that fails (route_rules._hooked, board._merge_hold), so that one broken optional check cannot stop it for good. This one is no
 optional check: when it cannot be made, this project's work waits for this look, with the reason on the task, and the next look asks again."""
 try:
  pid=t['project'] if t is not None and 'project' in t.keys() else ''
  return _why(c,pid,action,now or time.time()) if pid else ''
 except Exception: return UNCHECKED
def _hand_out_hook(c,t,now=None): return _hold(c,t,'hand_out',now)
def _merge_hook(c,t,now=None): return _hold(c,t,'merge',now)
def _deploy_gate(c,pid): return bool(pid and _why(c,pid,'deploy',time.time()))
def _deploy_gated(c,task_id,pid,owner_hold,was_held,gate):
 why=_why(c,pid,'deploy',time.time()) if pid else ''
 if why: c.execute('INSERT OR IGNORE INTO ac_holds(task,project,reason,since) VALUES(?,?,?,?)',(task_id,pid,_cut(why,200),time.time()))
_rr.BLOCK_HOOKS.append(_hand_out_hook); _board.MERGE_HOLDS.append(_merge_hook)
_tasks.GATES.append(_deploy_gate); _tasks.GATED.append(_deploy_gated)
_tasks.GATE_HOLDS['control']=lambda c,task_id:bool(c.execute('SELECT 1 FROM ac_holds WHERE task=?',(task_id,)).fetchone())

def ac_sweep(now=None):
 """The background look (the board's thread): a project whose stop condition is met pauses itself; a held deploy goes once its policy lets
 it. Safe to run twice."""
 now=time.time() if now is None else now; moved=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for row in [dict(r) for r in c.execute("SELECT * FROM ac_policies WHERE state='on'")]:
   if _policy_of(row)['state']!='on': continue   # 1.307.0: unreadable: held above, and the others are still looked at
   met=_stops(c,row['project'],row['policy'])
   if met:
    why='Stopped by itself: '+'; '.join(met)
    c.execute("UPDATE ac_policies SET state='paused',reason=?,paused_at=?,paused_by='the policy',updated=? WHERE project=?",(_cut(why,300),now,now,row['project']))
    _event(c,row['project'],why,'the policy',now); moved+=1
  for h in [dict(r) for r in c.execute('SELECT * FROM ac_holds')]:
   if not _why(c,h['project'],'deploy',now):
    c.execute('DELETE FROM ac_holds WHERE task=?',(h['task'],)); _tasks.gate_release(c,h['task'],'control'); moved+=1
 return moved

# ---- ops ------------------------------------------------------------------------------------------------------------------------------------
def _running(c,pid):
 """What is still running for the project: board work out on computers, computer tasks taken or waiting, deploys held."""
 board=[dict(id=r['id'],title=r['title'],status=r['status']) for r in c.execute("SELECT id,title,status FROM board_tasks WHERE project=? AND status IN ('underway','review') AND handoff<>''",(pid,))]
 tasks=[dict(id=r['id'],kind=r['kind'],status=r['status'],revision=r['revision']) for r in c.execute("SELECT id,kind,status,revision FROM tasks WHERE project=? AND status IN ('running','pending','held') ORDER BY created",(pid,))]
 held=[dict(task=r['task'],reason=r['reason'],since=r['since']) for r in c.execute('SELECT * FROM ac_holds WHERE project=?',(pid,))]
 return dict(board=board,tasks=tasks,deploys_held_by_policy=held)
def _spend_view(c,pid,pol):
 try: u=_rr.usage_today(c,pid,time.time(),True)
 except Exception: u={}
 return dict(spend_day=pol['spending']['spend_day'],spend_month=pol['spending']['spend_month'],spent_today=round(u.get('spend',0) or 0,4),
             spent_month=round(u.get('month_spend',0) or 0,4),unpriced_month=u.get('month_unpriced',0) or 0)
def control_get(project_id: str):
 """Admin: a project's automation policy (the default lets everything when none is set), whether it is on or paused (and why), what is
 still running, and its history."""
 with connect() as c:
  project(c,project_id); row=_row(c,project_id); pol=row['policy'] if row else _default()
  return dict(project=project_id,set=bool(row),policy=pol,state=row['state'] if row else 'none',reason=row['reason'] if row else '',
              paused_at=row['paused_at'] if row else None,spending=_spend_view(c,project_id,pol),running=_running(c,project_id),
              history=[dict(at=r['at'],what=r['what'],by=r['by']) for r in c.execute('SELECT * FROM ac_events WHERE project=? ORDER BY at DESC LIMIT 30',(project_id,))])
def control_set(project_id: str,policy: dict,by: str='web'):
 """Admin: set a project's automation policy: actions {hand_out, merge, deploy} (true lets it happen by itself), window {days 0-6, start,
 end HH:MM, tz_minutes} (none: any time), spending {spend_day, spend_month} dollars (kept as the project's spend caps in the routing rules,
 0 for none), stop {failures_in_row, unknown_cost_usd, failed_deploy}. A paused project stays paused."""
 p=_clean(policy); now=time.time()
 with connect() as c:
  project(c,project_id)
 _spending(project_id,p['spending'])
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('''INSERT INTO ac_policies(project,policy,updated,by) VALUES(?,?,?,?) ON CONFLICT(project) DO UPDATE SET policy=excluded.policy,updated=excluded.updated,by=excluded.by''',
            (project_id,json.dumps(p),now,str(by)[:64]))
  _event(c,project_id,'Policy set: '+_summary(p),by,now)
 return control_get(project_id)
def _spending(pid,s):
 """The spend caps go to the project's routing rules (the board keeps them already); its other rules there are kept as they are."""
 from hubstore.route_rules import setup_route_rules_set
 with connect() as c: cur=_rr._read(c,'project:'+pid)
 caps=dict(cur.get('caps') or {})
 if not (s['spend_day'] or s['spend_month'] or caps.get('spend_day') or caps.get('spend_month')): return
 caps.update(spend_day=s['spend_day'],spend_month=s['spend_month'])
 if caps.get('reserve_usd') and not caps.get('spend_month'): caps['reserve_usd']=0
 setup_route_rules_set(pid,data=cur.get('data') or '',computers=list(cur.get('computers') or []),roles=dict(cur.get('roles') or {}),caps={k:v for k,v in caps.items() if v})
def _days_said(days):
 """Mon to Fri; Mon, Wed and Sun; every day."""
 d=sorted(set(days)); names=[DAYS[x] for x in d]
 if len(d)==7: return 'every day'
 if len(d)>2 and d[-1]-d[0]==len(d)-1: return f'{names[0]} to {names[-1]}'
 return ' and '.join(([', '.join(names[:-1])] if names[1:] else [])+names[-1:])
def _summary(p):
 off=[ACTION_WORDS[a].lower() for a in ACTIONS if not p['actions'][a]]
 w=p['window']; s=p['spending']; st=p['stop']
 parts=['nothing by itself: '+', '.join(off) if off else 'everything by itself']
 if w: parts.append(f"only {_days_said(w['days'])}, {w['start']} to {w['end']}")
 if s['spend_day'] or s['spend_month']: parts.append('spend '+' / '.join(x for x in ((f"${s['spend_day']:g} a day" if s['spend_day'] else ''),(f"${s['spend_month']:g} a month" if s['spend_month'] else '')) if x))
 stops=[f"{st['failures_in_row']} failures in a row" if st['failures_in_row'] else '',f"${st['unknown_cost_usd']:g} unknown cost" if st['unknown_cost_usd'] else '','a failed deploy' if st['failed_deploy'] else '']
 if any(stops): parts.append('stops on '+', '.join(x for x in stops if x))
 return '; '.join(parts)

def control_dry_run(project_id: str,policy: dict | None=None,at: float | None=None):
 """Admin: what the policy (the saved one, or `policy` before you save it) allows and denies, and why: each action at `at` (default now),
 the window's next change, the spending against its caps, the stop conditions that are met, and the board's waiting tasks of the project
 with what would happen to each. Changes nothing."""
 now=time.time() if at is None else at
 if isinstance(now,bool) or not isinstance(now,(int,float)): raise ValueError('at is seconds since 1970')
 with connect() as c:
  project(c,project_id); row=_row(c,project_id)
  pol=_clean(policy) if policy is not None else (row['policy'] if row else _default())
  paused=bool(row and row['state']=='paused' and policy is None)
  hub_stop=False
  try:
   from hubstore.guardrails import _stop
   hub_stop=bool(_stop(c))
  except Exception: pass
  actions=[]
  for a in ACTIONS:
   why=('The hub-wide stop switch is on' if hub_stop else '') or _why(c,project_id,a,now,row,None if policy is None else pol)
   if not why and paused: why='Automation is paused for this project'
   actions.append(dict(action=a,words=ACTION_WORDS[a],allowed=not why,why=why or 'Allowed by the policy'))
  inside,nxt=_in_window(pol['window'],now)
  sp=_spend_view(c,project_id,pol); spend=[]
  if pol['spending']['spend_day']: spend.append(dict(cap='a day',limit=pol['spending']['spend_day'],spent=sp['spent_today'],over=sp['spent_today']>=pol['spending']['spend_day']))
  if pol['spending']['spend_month']: spend.append(dict(cap='a month',limit=pol['spending']['spend_month'],spent=sp['spent_month'],over=sp['spent_month']>=pol['spending']['spend_month']))
  stops=_stops(c,project_id,pol)
  ready=[]
  for t in c.execute("SELECT * FROM board_tasks WHERE project=? AND kind='task' AND status IN ('todo','ready') ORDER BY priority,created LIMIT 20",(project_id,)).fetchall():
   why=actions[0]['why'] if not actions[0]['allowed'] else ''
   if not why:
    try: why=_rr.cap_reached(c,t,now,'work')
    except Exception: why=''
   ready.append(dict(id=t['id'],title=t['title'],would=('wait: '+why) if why else 'be handed out when a computer fits'))
 return dict(project=project_id,at=now,policy=pol,summary=_summary(pol),actions=actions,
             window=dict(set=bool(pol['window']),inside=inside,next_change=_when(nxt,pol['window']) if pol['window'] and nxt else '',
                         next=window_next(pol['window'],now),zone=_zone_words(pol['window'],now) if pol['window'] else '',follows=('local time' if pol['window'] and pol['window'].get('tz') else 'a fixed offset') if pol['window'] else ''),
             spending=spend,stops_met=stops,would_pause=bool(stops) and not paused,ready_tasks=ready)

def control_pause(project_id: str,reason: str='',by: str='web'):
 """Admin: pause automation for one project: no new hand-out, no merge, deploys held. Work already out keeps running and finished steps
 stay; the answer lists what is still running."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id)
  if not _row(c,project_id): c.execute('INSERT INTO ac_policies(project,policy,updated,by) VALUES(?,?,?,?)',(project_id,json.dumps(_default()),now,str(by)[:64]))
  c.execute("UPDATE ac_policies SET state='paused',reason=?,paused_at=?,paused_by=?,updated=? WHERE project=?",(_cut(str(reason or ''),300),now,str(by)[:64],now,project_id))
  _event(c,project_id,'Paused'+(': '+reason if reason else ''),by,now)
 return control_get(project_id)
def control_resume(project_id: str,anyway: bool=False,by: str='web'):
 """Admin: resume a paused project after checking again: the hub-wide stop switch, the time window, the spending caps and the stop
 conditions. When a check fails it stays paused and says why; anyway=true resumes past a window or spending check (never past the stop
 switch or a stop condition that is still met)."""
 if not isinstance(anyway,bool): raise ValueError('anyway is true or false')
 now=time.time()
 with connect() as c:
  project(c,project_id); row=_row(c,project_id)
  if not row or row['state']!='paused': raise ValueError('This project is not paused')
  if row['reason']==UNREADABLE: raise ValueError(UNREADABLE)   # 1.307.0: resuming alone would not help
 d=control_dry_run(project_id,row['policy'],now)
 checks=[]
 try:
  from hubstore.guardrails import stopped_now
  if stopped_now(): checks.append(('hard','The hub-wide stop switch is on: turn it off first'))
 except Exception: pass
 for s in d['stops_met']: checks.append(('hard','A stop condition is still met: '+s))
 if d['window']['set'] and not d['window']['inside']: checks.append(('soft',"Outside the policy's time window"+(f" (opens {d['window']['next_change']})" if d['window']['next_change'] else '')))
 for s in d['spending']:
  if s['over']: checks.append(('soft',f"Spending ${s['spent']:.2f} has reached the cap of ${s['limit']:g} {s['cap']}"))
 blocked=[w for k,w in checks if k=='hard' or not anyway]
 if blocked: return dict(resumed=False,why=blocked,checks=[w for _k,w in checks],report=control_get(project_id))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute("UPDATE ac_policies SET state='on',reason='',paused_at=NULL,updated=? WHERE project=?",(now,project_id))
  _event(c,project_id,'Resumed after checking the stop switch, window, spending and stop conditions'+(' (past: '+'; '.join(w for _k,w in checks)+')' if checks else ''),by,now)
 ac_sweep(now)
 return dict(resumed=True,why=[],checks=[w for _k,w in checks],report=control_get(project_id))
