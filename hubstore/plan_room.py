"""When there is room (hub 1.274.0; hubweb/room_ops.py, static/js/plan-room.js, docs/when-there-is-room.md): board tasks and routines that go out only when a plan would otherwise lose
its allowance: enough of it is left, and it resets soon. The opposite of hubstore/send_later.py, which waits for a reset.

As installed no plan is ticked, and then nothing marked goes out. An owner ticks the plans that may be used this way and says from how much left, how long before the
reset, at which hours, how many a day at most and how much stays for the owner.

- A plan (_rm_plans): one an owner wrote down (hubstore/plans.py) with the computers it names, else simply the agent: one person, one plan. On a hub for several people only
  the owner's own computers count, since board work goes nowhere else. Its readings are the weekly and the short window as its agent reported them (usage_levels), the newest of
  all its computers: they share one number. Credits, spend limits, monthly figures and what was typed in are no allowance that is lost.
- There is room (_rm_state) when a reading of at most ROOM_FRESH says that a window resets within the hours set and has more left than set, and no window is down to what stays
  for the owner. The short window alone counts only while the week has as much left too: what is spent in it comes out of the week. An older reading of a week that still runs is
  held against it as well, since by now it can only be less.
- One at a time for a plan: the last one is over, and a newer reading is there, or the drops measured after earlier ones (ROOM_LEARN of them) say that the next still fits. They
  say it only of the window they were measured in, so while a reading of the other one counts as well, a newer one is waited for.
- Only an agent on that plan with a model of its own gets the task (rm_bars, asked by board._look and _pick_none); its reviews and fixes go as always. Every other rule of
  the board holds: routing rules, caps, pauses, places, a computer that listens. Decided anew at each look, so a reading that jumps or a reset that moves changes the answer.
- "or by" a day: from then on it is ordinary work. Send it now (look_limit.board_task_go) the same.
- A routine with the mark waits from its planned time until there is room and then runs once, however often its time came meanwhile.

Own tables; plain SQL (SQLite and PostgreSQL). An older hub ignores them: marked work goes out like any other."""
import json, time
from hubstore import board as _bd, routines as _rt
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.look_limit import look_go
from hubstore.plans import PLAN_AGENTS, _plan_keys, _plan_names

ROOM_META='plan_room'; ROOM_FRESH=_bd.USAGE_FRESH; ROOM_AHEAD=366*86400; ROOM_KEEP=400*86400; ROOM_LEARN=3; ROOM_MANY=200
ROOM_WINDOWS=(('seven_day','long_hours'),('five_hour','short_hours'))
ROOM_DEFAULTS=dict(plans=[],from_left=40,long_hours=24,short_hours=1,hours=None,tz='',most_day=5,keep=10)
ROOM_RANGES=dict(from_left=(5,95),long_hours=(1,96),short_hours=(0,4),most_day=(1,50),keep=(0,90))
ROOM_MODELS=dict(claude=('claude','opus','sonnet','haiku','fable'),codex=('gpt','codex'))   # the models an agent has on its own plan; another one is paid for elsewhere
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS room_marks(task TEXT PRIMARY KEY REFERENCES board_tasks(id) ON DELETE CASCADE,by_at REAL,tz TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS room_routines(routine TEXT PRIMARY KEY,due REAL,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS room_runs(id INTEGER PRIMARY KEY AUTOINCREMENT,plan TEXT NOT NULL,what TEXT NOT NULL,ref TEXT NOT NULL,handoff TEXT NOT NULL DEFAULT '',at REAL NOT NULL,
  meter TEXT NOT NULL,had REAL NOT NULL,resets REAL NOT NULL,ended REAL,used REAL);
 CREATE INDEX IF NOT EXISTS room_runs_plan ON room_runs(plan,id);
 CREATE INDEX IF NOT EXISTS room_runs_at ON room_runs(at);
 ''')
_ONLY={}   # board task -> the plans that have room for it, in the look at the board that runs now
_GOES={}   # board task -> its room_runs row, from the plan to the hand-out

# ---- what an owner set ----------------------------------------------------------------------------------------------------------------------------------------
def _rm_conf(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(ROOM_META,)).fetchone(); got=_bd._json(r[0] if r else '',{}); out=dict(ROOM_DEFAULTS,plans=[])
 for k,(lo,hi) in ROOM_RANGES.items():
  if type(got.get(k)) in (int,float) and lo<=got[k]<=hi: out[k]=got[k]
 if isinstance(got.get('plans'),list): out['plans']=[p for p in got['plans'] if isinstance(p,str)]
 if isinstance(got.get('hours'),dict): out['hours']=got['hours']
 if isinstance(got.get('tz'),str): out['tz']=got['tz']
 return out
def _rm_window(conf): return dict(days=list(range(7)),start=conf['hours']['start'],end=conf['hours']['end'],tz_minutes=0,tz=conf['tz']) if conf['hours'] else None
def _rm_when(conf,at):
 from hubstore.automation_control import _when
 return _when(at,dict(tz_minutes=0,tz=conf['tz']))
def _rm_midnight(conf,now):
 """When the day that runs now began, in the zone that was set."""
 import datetime
 from hubstore.automation_control import _zone
 z=_zone(conf['tz']) if conf['tz'] else None; z=z or datetime.timezone.utc; d=datetime.datetime.fromtimestamp(now,z)
 return datetime.datetime(d.year,d.month,d.day,tzinfo=z).timestamp()

# ---- the plans and what they have left ------------------------------------------------------------------------------------------------------------------------
def _rm_typed(c): return [dict(id=r['id'],name=r['name'],agent=r['agent'].lower(),keys=set(_plan_keys(r)) or None) for r in c.execute("SELECT * FROM plans WHERE person='' ORDER BY at,id")]
def _rm_of(c,typed,target,agent):
 """The plan that work of this agent on this target uses: the first written down that covers it, else the agent's own."""
 agent=(agent or '').lower(); keys=None
 for p in typed:
  if p['agent']!=agent: continue
  if p['keys'] is None: return p['id']
  keys=({target,*_bd._out_keys(c,target)} if target else set()) if keys is None else keys
  if p['keys']&keys: return p['id']
 return 'agent:'+agent
def _rm_plans(c,conf):
 """{id: dict(id, name, agent, meters: {window: dict(left, resets, at)})}: every plan with a reading, written down or ticked, and the agents on
 the board and the computers whose plan could have one."""
 typed=_rm_typed(c); names=_plan_names(c); out={p['id']:dict(id=p['id'],name=p['name'],agent=p['agent'],meters={}) for p in typed}; owned={}
 def one(id,agent): return out.setdefault(id,dict(id=id,name=names.get(agent,agent),agent=agent,meters={}))
 for a in {p[6:] for p in conf['plans'] if p.startswith('agent:')}|{a for a in {(r[0] or '').lower() for q in ('SELECT DISTINCT agent FROM board_agents','SELECT DISTINCT agent FROM agent_models') for r in c.execute(q)}&set(ROOM_MODELS) if not any(p['agent']==a for p in typed)}: one('agent:'+a,a)
 for r in c.execute("SELECT target,agent,meter,remaining,resets,at FROM usage_levels WHERE meter IN ('seven_day','five_hour') AND agent<>'' AND source<>'owner' ORDER BY at").fetchall():
  if r['target'] not in owned: owned[r['target']]=_bd._owners(c,r['target'])
  if owned[r['target']]: one(_rm_of(c,typed,r['target'],r['agent']),r['agent'].lower())['meters'][r['meter']]=dict(left=r['remaining'],resets=r['resets'],at=r['at'])   # the newest of its computers is last
 return out
def _rm_over(c,r):
 """When this run ended, or None while it goes on. One that no computer took before the reset has used nothing, and keeps nobody waiting after it."""
 if r['ended']: return r['ended']
 h=c.execute('SELECT status,finished FROM prompt_handoffs WHERE id=?',(r['handoff'],)).fetchone() if r['handoff'] else None
 if h and h['status']=='pending' and r['resets']<time.time(): return r['at']
 if h: return (h['finished'] or r['at']) if h['status'] not in ('pending','claimed') else None
 if r['what']=='task':
  t=c.execute('SELECT status,handoff,updated FROM board_tasks WHERE id=?',(r['ref'],)).fetchone()
  return None if t and t['handoff'] and t['handoff']==r['handoff'] and t['status'] in ('underway','review') else t['updated'] if t else r['at']
 return r['at'] if r['at']<time.time()-86400 else None
def _rm_last(c,p,write=False):
 """What this plan's runs say: {busy} while one goes on, {runs: how many no reading has followed yet, meter: the window they went out on, each: the most that one took of it lately, None while too few were measured},
 {} when nothing is left to wait for. write (the board's look, never a page): what was learnt is kept on the runs."""
 rows=c.execute('SELECT * FROM room_runs WHERE plan=? ORDER BY id DESC LIMIT 12',(p['id'],)).fetchall(); open_=[]
 for r in rows:
  if r['used'] is not None: continue
  end=_rm_over(c,r)
  if end is None: return dict(busy=True)
  if write and not r['ended'] and not (r['handoff'] and c.execute("SELECT 1 FROM prompt_handoffs WHERE id=? AND status='pending'",(r['handoff'],)).fetchone()): c.execute('UPDATE room_runs SET ended=? WHERE id=?',(end,r['id']))
  open_.append(dict(r,ended=end))
 if not open_: return {}
 since={}; learnt={}   # the runs that no reading has followed yet, for each window; those that one has: what the window lost, shared among them. -1: it cannot be told
 for r in open_:
  m=p['meters'].get(r['meter'])
  if m and m['at']>r['ended']: since.setdefault((r['meter'],'seen'),[]).append(r)
  else: since.setdefault((r['meter'],'open'),[]).append(r)
 for (meter,state),rs in since.items():
  if state!='seen': continue
  m=p['meters'][meter]; same=[r for r in rs if m['resets'] and abs(r['resets']-m['resets'])<600 and r['had']>=m['left']]
  used=round((max(r['had'] for r in same)-m['left'])/len(same),2) if same else -1
  for r in rs:
   took=used if r in same else -1; learnt.setdefault(meter,[]).append(took)
   if write: c.execute('UPDATE room_runs SET used=? WHERE id=?',(took,r['id']))
 left=[r for (_,state),rs in since.items() if state=='open' for r in rs]
 if not left: return {}
 meters={r['meter'] for r in left}; meter=left[0]['meter'] if len(meters)==1 else ''
 seen=[r[0] for r in c.execute('SELECT used FROM room_runs WHERE plan=? AND meter=? AND used>=0 ORDER BY id DESC LIMIT 8',(p['id'],meter))]+([] if write else [x for x in learnt.get(meter,()) if x>=0])
 return dict(runs=len(left),meter=meter,each=max(seen) if len(seen)>=ROOM_LEARN else None)
def _rm_state(c,p,conf,now,today,write=False):
 """How this plan stands: dict(state, words, starts, meter, left, resets). state open: there is room."""
 from hubstore.automation_control import _in_window
 name=p['name']; say=lambda state,words,**k: dict(dict(id=p['id'],name=name,agent=p['agent'],state=state,words=words,starts=None,meter='',left=None,resets=None),**k)
 if not p['meters']: return say('none',f'{name} has not said yet what it has left')
 fresh={k:m for k,m in p['meters'].items() if m['resets'] and m['resets']>now and now-ROOM_FRESH<=m['at']<=now+600}
 if not fresh:
  at=max(m['at'] for m in p['meters'].values())
  return say('stale',f"{name} last said what it has left {_rm_when(conf,at)}. That is too old, or it has reset since: it waits for a new reading",at=at)
 week=p['meters'].get('seven_day'); week=week if week and (week['resets']>now if week['resets'] else now-ROOM_FRESH<=week['at']) else None   # also when it was said long ago: it can only be less by now
 last=_rm_last(c,p,write); down=(last.get('runs') or 0)*(last.get('each') or 0); empty=[m for k,m in ({**fresh,'seven_day':week} if week else fresh).items() if m['left']-(down if k==last.get('meter') else 0)<=conf['keep']]
 if empty: m=min(empty,key=lambda m:m['left']); return say('keep',f"{name} has {round(m['left'])} percent left, and {conf['keep']} percent stay for you",left=m['left'],resets=m['resets'])
 got=[]
 for k,hours in ROOM_WINDOWS:
  m=fresh.get(k)
  if not m or not conf[hours] or m['left']<=conf['from_left'] or k=='five_hour' and week and week['left']<=conf['from_left']: continue
  got.append(dict(meter=k,left=m['left'],resets=m['resets'],starts=m['resets']-conf[hours]*3600))
 if not got:
  k,m=('seven_day',week) if week else next((k,fresh[k]) for k,_ in ROOM_WINDOWS if k in fresh)
  return say('low',f"{name} has {round(m['left'])} percent left. It goes out only with more than {conf['from_left']} percent",left=m['left'],resets=m['resets'],meter=k)
 best=min(got,key=lambda g:(max(g['starts'],now),g['meter']!='seven_day')); info=dict(meter=best['meter'],left=best['left'],resets=best['resets'])
 head=f"{name} resets {_rm_when(conf,best['resets'])}, {round(best['left'])} percent left"; w=_rm_window(conf); starts=max(best['starts'],now); inside,opens=_in_window(w,starts) if w else (True,None)
 if not inside and opens: starts=opens
 if starts>now: return say('early' if starts<best['resets'] else 'hours',head+(f', starts {_rm_when(conf,starts)} at the earliest' if starts<best['resets'] else ', and the hours you set begin only after that'),starts=starts if starts<best['resets'] else None,**info)
 if today>=conf['most_day']: return say('day',head+f". {today} went out today already, the most you set",**info)
 if last.get('busy'): return say('busy',head+'. One goes at a time, and another one is out now',**info)
 if last.get('runs') and (last['each'] is None or set(fresh)!={last['meter']} or best['left']-down<=conf['from_left'] or best['left']-down-last['each']<=conf['keep']):
  return say('reading',head+' before the last one that went out. The next waits for a new reading',**info)
 return say('open',head,starts=now,**info)
_RM_ORDER=('busy','reading','day','early','hours','low','keep','stale','none')
def _rm_states(c,conf,now,write=False):
 """The ticked plans as they stand, best first."""
 if not conf['plans']: return []
 plans=_rm_plans(c,conf); today=c.execute('SELECT count(*) FROM room_runs WHERE at>=?',(_rm_midnight(conf,now),)).fetchone()[0]
 out=[_rm_state(c,plans[p],conf,now,today,write) for p in conf['plans'] if p in plans]
 return sorted(out,key=lambda s:(-1 if s['state']=='open' else _RM_ORDER.index(s['state']),s['starts'] or 0))
ROOM_FAULT='it could not be worked out what your plans have left. The hub tries again at each look'
ROOM_NONE='no plan is chosen for it yet (Settings, Tasks and board, When there is room). Choose one, or send it now'
def _rm_note(states): return _cut('Waits for room: '+(states[0]['words'] if states else ROOM_NONE),_bd.NOTE_MAX)

def _rm_was_out(t,marks):
 """Whether it was out since it was marked: then a fix or another try goes as always. A mark on a task that came back holds it."""
 return bool(t['sent']) and all(m['at']<=t['sent'] for m in marks)

# ---- the board's look ------------------------------------------------------------------------------------------------------------------------------------------
class RoomPass:
 """One look at the board (board._plan): which marked tasks may go, and on which plans. unread: before that is worked out, or when it cannot be: then none of them goes."""
 def __init__(self,c,now,unread=False):
  _ONLY.clear(); _GOES.clear(); self.c=c; self.now=now; self.states=None
  self.marks={r['task']:r for r in c.execute("SELECT m.* FROM room_marks m JOIN board_tasks t ON t.id=m.task WHERE t.status IN ('todo','underway')")}
  if self.marks and not unread: self.conf=_rm_conf(c); self.typed=_rm_typed(c); self.states=_rm_states(c,self.conf,now,True)
 def _mark(self,t,group=()): return [m for m in (self.marks.get(x) for y in (t,*group) for x in (y['id'],y['product']) if x) if m]
 def hold(self,t,group=()):
  """Why this task or item waits for room, or ''. From then on only an agent on a plan with room gets it."""
  if not self.marks: return ''
  marks=self._mark(t,group)
  if not marks or _rm_was_out(t,marks) or look_go(self.c,t,group) or any(m['by_at'] and m['by_at']<=self.now for m in marks): return ''
  if self.states is None: return _cut('Waits for room: '+ROOM_FAULT,_bd.NOTE_MAX)
  open_=[s for s in self.states if s['state']=='open']
  if not open_: return _rm_note(self.states)
  if t['kind']=='task': _ONLY[t['id']]=dict(typed=self.typed,plans={s['id']:s for s in open_},agents={s['id']:s['agent'] for s in open_})
  return ''
 def nobody(self,t,why):
  """The note for a task there is room for, and no agent on that plan can take."""
  only=_ONLY.get(t['id']); return _cut('Waits for room: '+' and '.join(s['name'] for s in only['plans'].values())+(' has' if len(only['plans'])==1 else ' have')+' room, but no agent on it can take this now. '+why,_bd.NOTE_MAX) if only else why
 def took(self,t,e):
  only=_ONLY.get(t['id'])
  if not only: return
  plan=_rm_of(self.c,only['typed'],e['target'],e['agent']); s=only['plans'].get(plan)
  if not s: return
  _GOES[t['id']]=dict(plan=plan,meter=s['meter'],had=s['left'],resets=s['resets'])
  s.update(state='busy',words=s['words']+'. One goes at a time, and another one goes out now'); today=len(_GOES)+self.c.execute('SELECT count(*) FROM room_runs WHERE at>=?',(_rm_midnight(self.conf,self.now),)).fetchone()[0]
  if today>=self.conf['most_day']:
   for x in self.states:
    if x['state']=='open': x.update(state='day',words=x['words']+f'. {today} go out today, the most you set')
  self.states.sort(key=lambda s:s['state']!='open')
def rm_only(t): return t['id'] in _ONLY if 'id' in t.keys() else False
def _rm_model(agent,model):
 """Whether this is a model of the agent's own plan: none named, or one of its maker's without a provider before it."""
 own=ROOM_MODELS.get(agent); m=(model or '').lower()
 if agent.startswith('opencode'): return False   # whose model it runs is not known here
 return not m or bool(own) and '/' not in m and any(x in m for x in own)
def rm_bars(c,t,e):
 """hubstore/board.py: why this roster entry gets no task that only goes out on a plan with room, or ''."""
 only=_ONLY.get(t['id']) if 'id' in t.keys() else None
 if not only or 'status' in t.keys() and t['status']=='review': return ''
 agent=(e.get('agent') or '').lower()
 if agent not in only['agents'].values(): return 'not on a plan with room'
 if not _rm_model(agent,e.get('model')): return 'its model is not on the plan'
 return '' if not e.get('target') or _rm_of(c,only['typed'],e['target'],agent) in only['plans'] else 'not on a plan with room'
def rm_receivers(c,t,receivers):
 """hubstore/board.py _pick: of the computers, those whose agent is on a plan with room, so that an entry any computer may take goes to one of them."""
 only=_ONLY.get(t['id']) if 'id' in t.keys() else None
 if not only or 'status' in t.keys() and t['status']=='review' or not any(p['keys'] for p in only['typed']): return receivers
 return [x for x in receivers if any(_rm_of(c,only['typed'],x['id'],a) in only['plans'] for a in only['agents'].values() if not x['agents'] or a in {b.lower() for b in x['agents']})]   # one that has not said which agents it has may have it
def rm_sent(c,task,handoff,now):
 """hubstore/board.py _sent_out, in its transaction: this task went out on a plan's room."""
 g=_GOES.pop(task,None)
 if g: _rm_ran(c,g['plan'],'task',task,handoff,now,g); _bd._event(c,task,_cut(f"There is room: {round(g['had'])} percent left before the reset",200),now)
def _rm_ran(c,plan,what,ref,handoff,now,s):
 c.execute('DELETE FROM room_runs WHERE at<?',(now-ROOM_KEEP,))
 c.execute('INSERT INTO room_runs(plan,what,ref,handoff,at,meter,had,resets) VALUES(?,?,?,?,?,?,?,?)',(plan,what,ref,handoff,now,s['meter'],s['had'],s['resets']))
def rm_view(c,r,full=False):
 """hubstore/board.py _view: None for a task without the mark; else dict(own, by: its last day, tz, waits, and in full plans: how each ticked plan stands)."""
 own=c.execute('SELECT * FROM room_marks WHERE task=?',(r['id'],)).fetchone(); m=own or (c.execute('SELECT * FROM room_marks WHERE task=?',(r['product'],)).fetchone() if r['product'] else None)
 if not m: return None
 now=time.time(); waits=r['status']=='todo' and not _rm_was_out(r,[m]) and not look_go(c,r) and not (m['by_at'] and m['by_at']<=now); out=dict(own=bool(own),by=m['by_at'],tz=m['tz'],waits=waits)
 if full and waits: out['plans']=[{k:s[k] for k in ('name','state','words','starts','left','resets')} for s in _rm_states(c,_rm_conf(c),now)]
 return out

# ---- marking --------------------------------------------------------------------------------------------------------------------------------------------------
def room_put(c,task,room,now):
 """Mark a task or item in the caller's transaction. room: {by: the last time it waits, seconds since 1970 or none, tz}; None or False takes the mark away."""
 if not room: c.execute('DELETE FROM room_marks WHERE task=?',(task,)); _bd._event(c,task,'Goes out as soon as its turn comes: set by you',now); return
 room=room if isinstance(room,dict) else {}; by=room.get('by') or None; tz=_bd.send_later._ls_tz(room.get('tz') or '')
 if by is not None and (isinstance(by,bool) or not isinstance(by,(int,float)) or by!=by): raise ValueError('by is a time in seconds since 1970, or none')
 if by is not None and not now<by<=now+ROOM_AHEAD: raise ValueError('Pick a day in the next year')
 c.execute('INSERT INTO room_marks(task,by_at,tz,at) VALUES(?,?,?,?) ON CONFLICT(task) DO UPDATE SET by_at=excluded.by_at,tz=excluded.tz,at=excluded.at',(task,by,tz,now)); c.execute('DELETE FROM board_go WHERE task=?',(task,))
 _bd._event(c,task,'Goes out when there is room'+(', or '+_bd.send_later._nb_words(by,tz)+' in any case' if by else '')+': set by you',now)
def board_room_set(ids: list,on: bool=True,by: float | None=None,tz: str=''):
 """Admin (portal), When there is room: these board tasks and items, still in To do, go out only when a ticked plan would otherwise lose its allowance (plan_room_set). by: a
 last day (seconds since 1970, picked in the zone tz) from which they go out like any other task. on false takes the mark away. An item holds its tasks too."""
 if not isinstance(ids,list) or not 1<=len(ids)<=ROOM_MANY or any(not isinstance(x,str) for x in ids): raise ValueError(f'ids is a list of 1 to {ROOM_MANY} board tasks')
 if type(on) is not bool: raise ValueError('on is true or false')
 now=time.time(); done=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for id in dict.fromkeys(ids):
   r=_bd._row(c,id)
   if r['status']!='todo' and not (r['kind']=='product' and r['status']=='underway'): raise ValueError(f"Only work that still waits in To do can wait for room, and \"{_cut(r['title'],80)}\" does not")
   if not on and not c.execute('SELECT 1 FROM room_marks WHERE task=?',(id,)).fetchone(): continue
   room_put(c,id,dict(by=by,tz=tz) if on else None,now); _bd._set(c,id,now,**({'note':''} if (r['note'] or '').startswith('Waits for room') else {})); done.append(id)
  out=dict(changed=len(done),ticked=bool(_rm_conf(c)['plans']))
 _bd.BOARD_WAKE.set(); return out

# ---- routines --------------------------------------------------------------------------------------------------------------------------------------------------
def _rm_routine(c,r,states,typed):
 """The state of the plan that this routine's agent uses, or None."""
 target=r['target'] or ''; target='' if target.startswith('auto') else target; plan=_rm_of(c,typed,target,r['agent'])
 return next((s for s in states if s['id']==plan),None)
def _rm_can(c,r):
 """Raise when a routine cannot wait for room: the plan it would use must be known."""
 from hubstore.recipes import AI_KINDS
 x=c.execute('SELECT kind,trigger FROM recipes WHERE routine=?',(r['id'],)).fetchone()
 if x and x['kind'] not in AI_KINDS: raise ValueError('This recipe uses no agent, so there is no plan to wait for')
 if not r['schedule'] or x and x['trigger']!='schedule': raise ValueError('Only a routine with a schedule can wait for room')
 if not r['agent']: raise ValueError('Name the agent first: the hub has to know whose plan it uses')
 if (not r['target'] or r['target'].startswith('auto')) and any(p['keys'] and p['agent']==r['agent'].lower() for p in _rm_typed(c)): raise ValueError('Pick one computer first: you wrote down more than one plan for this agent')
def routine_room_set(id: str,on: bool):
 """Admin (portal), When there is room: this routine's planned runs wait until the plan its agent uses would otherwise lose its allowance. One run waits at most."""
 if type(on) is not bool: raise ValueError('on is true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_rt._get(c,id)
  if on: _rm_can(c,r); c.execute('INSERT INTO room_routines(routine,due,at) VALUES(?,NULL,?) ON CONFLICT(routine) DO NOTHING',(id,time.time()))
  else: c.execute('DELETE FROM room_routines WHERE routine=?',(id,))
  return _rt._view(c,r)
def _rm_sender(r,how,now):
 """routines.SENDERS, before the others: a planned run of a marked routine is kept until there is room (room_routine_tick sends it then)."""
 if how not in ('schedule','rule'): return None
 with connect() as c:
  if not c.execute('SELECT 1 FROM room_routines WHERE routine=?',(r['id'],)).fetchone(): return None
  if 'room_open' not in r.keys():
   c.execute('UPDATE room_routines SET due=? WHERE routine=? AND due IS NULL',(now,r['id'])); return dict(routine=r['id'],outcome='waits',detail='it waits for room in its plan')
 return None
def room_routine_tick(now=None):
 """routines.TICKS (every 30 seconds): send the marked runs that are due once their plan has room. Returns the runs it made."""
 now=now or time.time(); go=[]
 with connect() as c:
  rows=c.execute('SELECT t.*,m.due FROM room_routines m JOIN routines t ON t.id=m.routine WHERE m.due IS NOT NULL AND t.enabled=1 ORDER BY m.due').fetchall()
  if not rows: return []
  from hubstore.guardrails import _stop
  if _stop(c): return []
  c.execute('BEGIN IMMEDIATE'); conf=_rm_conf(c); states=_rm_states(c,conf,now,True); typed=_rm_typed(c)
  for r in rows:
   s=_rm_routine(c,r,states,typed)
   if not s or s['state']!='open' or _rt._busy(c,r['id'],now): continue
   c.execute('UPDATE room_routines SET due=NULL WHERE routine=?',(r['id'],)); go.append((dict(r,room_open=True),dict(s))); s.update(state='busy')
 out=[]
 for r,s in go:
  got=_rt._send(r,'schedule',now); out.append(got)
  if got.get('outcome')=='sent':
   with connect() as c: _rm_ran(c,s['id'],'routine',r['id'],got.get('handoff') or '',now,dict(meter=s['meter'],had=s['left'],resets=s['resets']))
 return out
def _rm_routine_view(c,r):
 m=c.execute('SELECT due FROM room_routines WHERE routine=?',(r['id'],)).fetchone()
 if not m: return {}
 s=_rm_routine(c,r,_rm_states(c,_rm_conf(c),time.time()),_rm_typed(c)) if m['due'] else None
 return dict(room=dict(due=m['due'],words=(s['words'] if s else 'The plan its agent uses is not ticked (Settings, Tasks and board, When there is room)') if m['due'] else ''))
_rt.SENDERS.insert(0,_rm_sender); _rt.TICKS.append(room_routine_tick); _rt.VIEWS.append(_rm_routine_view); _rt.DELETES.append(lambda c,id: c.execute('DELETE FROM room_routines WHERE routine=?',(id,))); _rt.UNDO_TABLES.append(('room_routines','routine'))

# ---- the settings, the calendar and the digest ----------------------------------------------------------------------------------------------------------------
def _rm_get(c,now=None):
 now=now or time.time(); conf=_rm_conf(c); plans=_rm_plans(c,conf); today=c.execute('SELECT count(*) FROM room_runs WHERE at>=?',(_rm_midnight(conf,now),)).fetchone()[0]; rows=[]
 for p in sorted(plans.values(),key=lambda p:p['name'].casefold()):
  s=_rm_state(c,p,conf,now,today); rows.append(dict(id=p['id'],name=p['name'],agent=p['agent'],ticked=p['id'] in conf['plans'],state=s['state'],words=s['words'],at=max((m['at'] for m in p['meters'].values()),default=None),
   windows=[dict(meter=k,left=round(p['meters'][k]['left']),resets=p['meters'][k]['resets']) for k,_ in ROOM_WINDOWS if k in p['meters']]))
 marked=c.execute("SELECT count(*) FROM room_marks m JOIN board_tasks t ON t.id=m.task WHERE t.status='todo'").fetchone()[0]+c.execute('SELECT count(*) FROM room_routines').fetchone()[0]
 return dict(conf,plans=rows,ticked=conf['plans'],ranges={k:list(v) for k,v in ROOM_RANGES.items()},marked=marked,today=today,ran=c.execute('SELECT count(*) FROM room_runs WHERE at>=?',(now-7*86400,)).fetchone()[0])
def plan_room_get():
 """Admin (portal), When there is room: the plans with what they have left and whether marked work may use them (plans, ticked), from how much left (from_left, percent), how many
 hours before the reset (long_hours for the week, short_hours for the short window, 0: not at all), the hours of the day (hours {start, end} in tz, none: any), at most
 how many a day (most_day), what stays for you (keep, percent), and how many are marked (marked), went out today and in the last 7 days (ran)."""
 with connect() as c: return _rm_get(c)
def plan_room_set(plans: list | None=None,from_left: int | None=None,long_hours: int | None=None,short_hours: int | None=None,hours: dict | None=None,any_hour: bool=False,tz: str | None=None,
 most_day: int | None=None,keep: int | None=None):
 """Admin (portal): change it; leave out what stays. plans: the ids that may be used this way, none for nothing. hours {start, end} as HH:MM in the zone tz; any_hour true: no hours."""
 from hubstore.automation_control import _clean
 given=dict(from_left=from_left,long_hours=long_hours,short_hours=short_hours,most_day=most_day,keep=keep)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); conf=_rm_conf(c)
  for k,v in given.items():
   if v is None: continue
   lo,hi=ROOM_RANGES[k]
   if type(v) is not int or not lo<=v<=hi: raise ValueError(f'{k} is a whole number from {lo} to {hi}')
   conf[k]=v
  if conf['keep']>=conf['from_left']: raise ValueError('What stays for you has to be less than what must be left for it to start')
  if tz is not None:
   from hubstore.automation_control import _zone
   conf['tz']=_bd.send_later._ls_tz(tz)
   if tz and _zone(tz) is None: raise ValueError(f'This hub does not know the time zone {tz}')
  if any_hour: conf['hours']=None
  elif hours is not None:
   if not isinstance(hours,dict) or set(hours)-{'start','end'}: raise ValueError('hours is {start, end}, each HH:MM')
   w=_clean(dict(window=dict(start=hours.get('start'),end=hours.get('end'),tz=conf['tz'])))['window']; conf['hours']=dict(start=w['start'],end=w['end'])
  if plans is not None:
   known=_rm_plans(c,conf)
   if not isinstance(plans,list) or any(not isinstance(p,str) or p not in known for p in plans): raise ValueError('plans is a list of the ids plan_room_get names')
   conf['plans']=list(dict.fromkeys(plans))
  c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(ROOM_META,json.dumps(conf,sort_keys=True))); out=_rm_get(c)
 _bd.BOARD_WAKE.set(); return out
def room_waiting(c,owner=True):
 """For the seven days and what runs next: what waits for room, without a time: [dict(kind, id, name, project, project_name, words)]."""
 names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}; out=[]
 for r in c.execute("SELECT t.* FROM room_marks m JOIN board_tasks t ON t.id=m.task WHERE t.status='todo' ORDER BY t.priority,t.created LIMIT 100").fetchall() if owner else []:
  v=rm_view(c,r)
  if v and v['waits']: out.append(dict(kind='task',id=r['id'],name=r['title'],project=r['project'],project_name=names.get(r['project'],''),words=(r['note'] or '')[16:] if (r['note'] or '').startswith('Waits for room: ') else ''))
 for r in c.execute('SELECT t.*,m.due FROM room_routines m JOIN routines t ON t.id=m.routine WHERE t.enabled=1 ORDER BY lower(t.name)').fetchall():
  zone=_rt._zone(r['tz'],r['utc_offset'])[1]; when=_rt._when(_rt._parse(r['schedule']),zone); out.append(dict(kind='routine',id=r['id'],name=r['name'],project='',project_name='',words=_rm_routine_view(c,r)['room']['words'] or 'From its time on ('+when+')'))
 return out
def room_ran(c,start,end):
 """For the weekly digest: how many went out on allowance that would have been lost."""
 return c.execute('SELECT count(*) FROM room_runs WHERE at>=? AND at<?',(start,end)).fetchone()[0]
def room_forget(c,task): c.execute('DELETE FROM room_marks WHERE task=?',(task,))
