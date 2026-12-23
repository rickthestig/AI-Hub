"""Does my plan pay off? (hub 1.256.0; hubweb/price_ops.py, static/js/plans.js, docs/does-my-plan-pay-off.md): what a person pays for a plan each month,
beside what the same work would have cost by use, at the list prices of Usage and cost.

A plan is a name, the agent it is for, dollars a month, the day of the month it renews (1 to 28, so every month has it), the computers and apps it is
used on (none named: all) and, on a hub for more than one person, whose it is (then only that person's keys count). plan_worth adds up what was
reported (usage_tokens) in the period that runs now and in the three before it. Periods start at midnight in the Usage and cost time zone.

It never says more than is known. A period in which a fifth or more of the tokens have no price, or in which nothing was reported for more than half of
the days gone, gets no verdict: `why` says what is missing (unpriced, silent). A period older than the hub keeps reports is 'gone', one with no report
'none'. Two plans of the same agent that count the same work in a period (they share a computer, or name none) get no verdict each: `shared` names the
others, and when they count exactly the same work `together` says what it is beside what they cost together. Board work that nobody reported on is counted as runs, never as an amount. No forecast, no advice, no currency but the dollar.

Table plans only. `keys` is a JSON list of key ids ('' for all; hubstore/key_moves.py moves them when a key is replaced); a removed key keeps counting,
since its reports stay. A plan goes with its person (hubstore/data_rules.py); plan_delete can be undone for an hour (hubstore/undo.py)."""
import calendar, json, secrets, time
from hubstore.agent_catalog import AGENT_RE
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holders import _key_label
from hubstore.undo import undo_keep, undo_kind, undo_put
from hubstore.usage_cost import UC_DAY, _cost_of, _multi, _prices, _sums, _uc_conf

PLAN_MAX=30              # plans on a hub
PLAN_USD_MAX=100_000.0
PLAN_NAME_MAX=60
PLAN_KEYS_MAX=200
PLAN_BEFORE=3            # full periods shown before the one that runs
PLAN_UNPRICED=0.2        # this share of the tokens without a price, or more: no verdict
PLAN_SILENT_FROM=7       # days gone before silent days are held against a period
PLAN_LEVEL_FRESH=6*3600  # a "usage left" with no reset time counts this long, as on the board
PLAN_AGENTS=dict(claude='Claude Code',codex='Codex')   # always offered; the others as they are reported

with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY,name TEXT NOT NULL,agent TEXT NOT NULL,usd REAL NOT NULL,day INTEGER NOT NULL,
  keys TEXT NOT NULL DEFAULT '',person TEXT NOT NULL DEFAULT '',at REAL NOT NULL)''')

def _plan_start(y,m,day,tz): return calendar.timegm((y,m,day,0,0,0))-tz*60
def _plan_periods(day,tz,now,before=PLAN_BEFORE):
 """[(start, end)] of the period that runs at now, then the ones before it, newest first; each from its renewal day to the next one."""
 t=time.gmtime(now+tz*60); n=t.tm_year*12+t.tm_mon-1-(1 if t.tm_mday<day else 0)
 at=lambda i: _plan_start(i//12,i%12+1,day,tz)
 return [(at(n-i),at(n-i+1)) for i in range(before+1)]
def _plan_day(at,tz): return time.strftime('%Y-%m-%d',time.gmtime(at+tz*60))
def _plan_keys(r):
 try: got=json.loads(r['keys']) if r['keys'] else []
 except ValueError: got=[]
 return [k for k in got if isinstance(k,str)] if isinstance(got,list) else []
def _plan_where(r):
 """(where, args) over usage_tokens: this plan's agent, on its computers, by its person."""
 keys=_plan_keys(r); where,args=' AND lower(agent)=?',(r['agent'],)
 if keys: where+=f" AND key IN ({','.join('?'*len(keys))})"; args+=tuple(keys)
 if r['person']: where+=' AND user=?'; args+=(r['person'],)
 return where,args
def _plan_silent(seen,gone):
 """The longest run of days, of the days gone, on which nothing was reported."""
 most=run=0
 for d in range(gone):
  run=0 if d in seen else run+1; most=max(most,run)
 return most
def _plan_shared(c,r,plans,start,end):
 """The other plans that count some of the same reports in this time: no work can be paid by both."""
 where,args=_plan_where(r); out=[]
 for o in plans:
  if o['id']==r['id'] or o['agent']!=r['agent']: continue
  w,a=_plan_where(o)
  if c.execute(f'SELECT 1 FROM usage_tokens WHERE at>=? AND at<?{where}{w} LIMIT 1',(start,end)+args+a).fetchone(): out.append(o)
 return out
def _plan_together(r,shared,cost):
 """What the work is beside all these plans, when they count exactly the same and renew on the same day; else None."""
 if any((_plan_where(o),o['day'])!=(_plan_where(r),r['day']) for o in shared): return None
 usd=r['usd']+sum(o['usd'] for o in shared)
 return dict(usd=round(usd,2),times=round(cost/usd,2))
def _plan_period(c,r,start,end,now,tz,prices,cache,kept,plans=()):
 """One period: what was reported in it and whether that is enough to say anything. state: worth (the work would have cost at least what the plan
 costs), early (it runs and has not got there), less (it is over and did not), shared (another plan counts the same work), unknown (see why), none (nothing was reported), gone (older than
 the hub keeps reports)."""
 days=round((end-start)/UC_DAY); gone=min(days,int((min(now,end)-start)//UC_DAY)); where,args=_plan_where(r)
 out=dict(start=_plan_day(start,tz),end=_plan_day(end,tz),days=days,gone=gone,running=now<end,cost=0.0,tokens=0,unpriced_tokens=0,unpriced=[],computers=0,silent=0,why=[],times=None,shared=[],together=None)
 if start<kept: return dict(out,state='gone')
 rows=_sums(c,start,end,('key','day'),where,args); seen=set(); keys=set(); models={}
 for x in rows:
  cost,un=_cost_of(x,prices,cache); out['cost']+=cost; out['tokens']+=x['input']+x['output']+x['cache_read']+x['cache_write']; out['unpriced_tokens']+=un
  seen.add(x['day']); keys.add(x['key'])
  if un: models[x['model'] or '']=models.get(x['model'] or '',0)+un
 out.update(cost=round(out['cost'],4),unpriced=[dict(model=m,tokens=n) for m,n in sorted(models.items(),key=lambda x:-x[1])[:5]],computers=len(keys))
 if not rows: return dict(out,state='none')
 out['silent']=_plan_silent(seen,gone)
 if out['unpriced_tokens'] and out['unpriced_tokens']>=PLAN_UNPRICED*out['tokens']: out['why'].append('unpriced')
 if gone>=PLAN_SILENT_FROM and out['silent']*2>gone: out['why'].append('silent')
 both=_plan_shared(c,r,plans,start,end); out['shared']=[o['name'] for o in both]
 if out['why']: return dict(out,state='unknown')
 if both: return dict(out,state='shared',together=_plan_together(r,both,out['cost']))
 out['times']=round(out['cost']/r['usd'],2)
 return dict(out,state='worth' if out['cost']>=r['usd'] else 'early' if now<end else 'less')
def _plan_board(c,r,start,end):
 """How many runs of board work this plan's agent took on its computers in this time that nobody reported on: they are not in the figure."""
 keys=_plan_keys(r); where,args='',()
 if keys: where+=f" AND h.claimed_by IN ({','.join('?'*len(keys))})"; args+=tuple(keys)
 if r['person']: where+=' AND h.claimed_by IN (SELECT token FROM token_users WHERE user=?)'; args+=(r['person'],)
 return c.execute(f'''SELECT count(DISTINCT h.id) FROM prompt_handoffs h JOIN board_attempts a ON a.handoff=h.id WHERE h.claimed>=? AND h.claimed<? AND h.agent=?{where}
  AND NOT EXISTS(SELECT 1 FROM cl_attempts x JOIN cl_reports p ON p.attempt=x.id WHERE x.handoff=h.id)''',(start,end,r['agent'])+args).fetchone()[0]
def _plan_left(c,r,multi,now):
 """What the agent itself says is left, as the board has it now (usage_levels): the newest report of each limit. Nothing for a plan that may be several
 people's (no computers named, on a hub for more than one person): their limits are not one limit."""
 keys=_plan_keys(r)
 if multi and not keys and not r['person']: return []
 if r['person']: keys=[k for k in (x[0] for x in c.execute('SELECT token FROM token_users WHERE user=?',(r['person'],))) if not keys or k in keys]
 out={}
 for x in c.execute('SELECT * FROM usage_levels WHERE agent=? ORDER BY at',(r['agent'],)):
  if (keys or r['person']) and x['target'] not in keys: continue
  if x['resets']<=now if x['resets'] else x['at']<now-PLAN_LEVEL_FRESH: continue   # it has reset since, or nobody has said it lately
  out[x['meter']]=dict(meter=x['meter'],left=x['remaining'],resets=x['resets'],at=x['at'])
 return list(out.values())
def _plan_names(c):
 names=dict(PLAN_AGENTS)
 for x in c.execute('SELECT DISTINCT agent,name FROM agent_models'): names.setdefault(x['agent'],x['name'] or x['agent'])
 for x in c.execute("SELECT DISTINCT lower(agent) AS agent FROM usage_tokens WHERE agent<>''"):
  if AGENT_RE.fullmatch(x['agent']): names.setdefault(x['agent'],x['agent'])
 return names
def _plan_counting(c):
 from hubstore.cost_stops import cost_counting   # 1.257.0: it builds on the board, which is loaded after this
 return cost_counting(c)
def plan_worth():
 """Admin (portal): every plan with what it costs a month and what its work would have cost by use: `now`, the period that runs, and `before`, the three
 before it (see _plan_period for their fields), `left`, what the agent says is left of its limits now, and `board`, how many runs of board work in the
 period that runs nobody reported on. Also the choices for a new plan: agents, computers and apps (keys) and, on a hub for more than one person, people."""
 now=time.time()
 with connect() as c:
  conf=_uc_conf(c); tz=conf['tz_minutes']; multi=_multi(c); prices=_prices(c); cache={}; kept=now-conf['keep_days']*UC_DAY; names=_plan_names(c)
  labels={x['key']:x['label'] for x in c.execute('SELECT key,max(label) AS label FROM usage_tokens GROUP BY key')}; live={x[0] for x in c.execute("SELECT id FROM tokens WHERE substr(id,1,3)<>'ps_'")}
  label=lambda k: _key_label(c,k) if k in live else (labels.get(k) or 'A removed computer')
  people={x['id']:x['name'] for x in c.execute('SELECT id,name FROM users ORDER BY name COLLATE NOCASE,id')}
  plans=[]; rows=c.execute('SELECT * FROM plans ORDER BY at,id').fetchall()
  for r in rows:
   spans=_plan_periods(r['day'],tz,now); keys=_plan_keys(r)
   got=[_plan_period(c,r,a,b,now,tz,prices,cache,kept,rows) for a,b in spans]
   plans.append(dict(id=r['id'],name=r['name'],agent=r['agent'],agent_name=names.get(r['agent'],r['agent']),usd=r['usd'],day=r['day'],keys=[dict(id=k,label=label(k)) for k in keys],
    person=r['person'],person_name=people.get(r['person'],'A removed person') if r['person'] else '',now=got[0],before=got[1:],board=_plan_board(c,r,*spans[0]),left=_plan_left(c,r,multi,now)))
  return dict(plans=plans,mode='multi' if multi else 'single',agents=[dict(id=k,name=v) for k,v in sorted(names.items(),key=lambda x:x[1].casefold())],
   keys=sorted((dict(id=k,label=_key_label(c,k)) for k in live),key=lambda x:x['label'].casefold()),
   people=[dict(id=k,name=v) for k,v in people.items()] if multi else [],tz_minutes=tz,keep_days=conf['keep_days'],counting=_plan_counting(c))
def plan_set(name: str,agent: str,usd: float,day: int,keys: list | None=None,person: str='',id: str=''):
 """Admin (portal): add a plan, or change one (id). name: what you call it. agent: whose plan it is, such as claude or codex. usd: dollars a month. day:
 the day of the month it renews, 1 to 28. keys: the ids of the computers and apps it is used on; none for all of them. person (a hub for more than one
 person): whose plan it is; only their computers count. Returns the plan's id."""
 name=name.strip() if isinstance(name,str) else ''
 if not name or len(name)>PLAN_NAME_MAX or not name.isprintable(): raise ValueError(f'name must be 1 to {PLAN_NAME_MAX} characters')
 agent=agent.strip().lower() if isinstance(agent,str) else ''
 if not AGENT_RE.fullmatch(agent): raise ValueError('agent must be a short name such as claude or codex')
 if isinstance(usd,bool) or not isinstance(usd,(int,float)) or not 0.01<=usd<=PLAN_USD_MAX: raise ValueError(f'usd must be dollars a month, more than 0 and at most {int(PLAN_USD_MAX)}')
 if isinstance(day,bool) or not isinstance(day,int) or not 1<=day<=28: raise ValueError('day must be the day of the month it renews, 1 to 28 (for the 29th to the 31st, pick 28)')
 keys=[] if keys is None else keys
 if not isinstance(keys,list) or len(keys)>PLAN_KEYS_MAX or any(not isinstance(k,str) for k in keys): raise ValueError(f'keys must be a list of at most {PLAN_KEYS_MAX} computers and apps')
 keys=list(dict.fromkeys(keys))
 if not isinstance(person,str): raise ValueError("person must be a person's id, or empty")
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); had=None
  if id:
   had=c.execute('SELECT * FROM plans WHERE id=?',(id,)).fetchone()
   if not had: raise ValueError('Plan not found')
  elif c.execute('SELECT count(*) FROM plans').fetchone()[0]>=PLAN_MAX: raise ValueError(f'A hub keeps up to {PLAN_MAX} plans: remove one first')
  was=_plan_keys(had) if had else []
  for k in keys:   # one that was removed since may stay: its reports are still there
   if k not in was and not c.execute('SELECT 1 FROM tokens WHERE id=?',(k,)).fetchone(): raise ValueError('No such computer or app')
  if person and not (had and had['person']==person):
   if not _multi(c): raise ValueError('Whose plan it is can be said on a hub for more than one person')
   if not c.execute('SELECT 1 FROM users WHERE id=?',(person,)).fetchone(): raise ValueError('Person not found')
  row=(name,agent,float(usd),day,json.dumps(keys) if keys else '',person)
  if had: c.execute('UPDATE plans SET name=?,agent=?,usd=?,day=?,keys=?,person=? WHERE id=?',(*row,id))
  else:
   id='pl_'+secrets.token_hex(6)
   c.execute('INSERT INTO plans(name,agent,usd,day,keys,person,id,at) VALUES(?,?,?,?,?,?,?,?)',(*row,id,time.time()))
 return dict(id=id,name=name)
def plan_delete(id: str,undo: bool=False):
 """Admin (portal): remove a plan. What was reported stays. undo: keep it for an hour and answer with `undo`, the value undo_restore takes."""
 if not isinstance(undo,bool): raise ValueError('undo must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM plans WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('Plan not found')
  token=undo_keep(c,'plan',_cut(r['name'],PLAN_NAME_MAX),dict(plan=dict(r)),person=r['person'],who='web') if undo else ''
  c.execute('DELETE FROM plans WHERE id=?',(id,))
 return dict(deleted=True,name=r['name'],**({'undo':token} if token else {}))
def _plan_restore(c,p,ctx,row):
 r=p['plan']
 if c.execute('SELECT 1 FROM plans WHERE id=?',(r['id'],)).fetchone(): raise ValueError('it is already back')
 if r['person'] and not c.execute('SELECT 1 FROM users WHERE id=?',(r['person'],)).fetchone(): raise ValueError('its person was removed')
 if c.execute('SELECT count(*) FROM plans').fetchone()[0]>=PLAN_MAX: raise ValueError(f'a hub keeps up to {PLAN_MAX} plans: remove one first')
 undo_put(c,'plans',r)
undo_kind('plan',_plan_restore,owner=True,noun=('plan','plans'))
