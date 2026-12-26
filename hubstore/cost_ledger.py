"""The cost ledger (hub 1.173.0; P0 COST-LEDGER of the ranked proposals, docs/orchestration-roadmap.md; docs/cost-ledger.md).

Reserve per assignment (hubstore/route_rules.py) holds an estimate for each active board hand-out; provider usage arrives later, sometimes
twice, out of order or corrected. The ledger reconciles the two per attempt:

- An attempt is one send of board work (a row of board_attempts, written by the board for every hand-out, so a retry is its own attempt
  with its own id). The ledger takes each new attempt once, with the estimate that held for its project at that time (reserve_usd) and the
  month it belongs to (the Usage and cost months).
- A report names the attempt by the hand-off it was sent as (`handoff`, or `attempt` for an attempt id): usage_tokens_report entries and the
  report_usage tool accept handoff, seq and final. Only the key that holds that hand-off (the one it was sent to or that took it) can report
  on it. Each report is kept by (attempt, key, event): the same event again with the same or a lower seq is a duplicate or arrived late and
  changes nothing; a higher seq is a correction and replaces it.
- States: held (the work is still out: its estimate is held), settled (a final report came, or the work ended and the reports went quiet
  for SETTLE_QUIET), unknown (the work ended and nothing was reported). An attempt settles once: a later correction changes its amount and is
  counted as an adjustment, never a second settlement. Unknown stays visible across restarts and in later months (carried).

The view keeps estimated, held, settled and unknown apart and never adds an estimate to a cost. New tables only; plain SQL."""
import json, time
from hubstore.db import connect
from hubstore.formats import _cut

SETTLE_QUIET=6*3600     # an ended attempt whose reports went quiet this long settles on what it has
UNKNOWN_LOOK=2*86400   # an attempt that ended with no report is looked at this long: its task may still go on
FIRST_LOOK=45*86400     # on the first look, attempts from this far back are taken
SEQ_MAX=10**9
LEDGER_STATES=('held','settled','unknown')
CL_HOOKS=[]             # 1.257.0: called inside the report's transaction with (c, attempt, now) once a report on it was kept (hubstore/cost_stops.py)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS cl_attempts(id INTEGER PRIMARY KEY,task TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',handoff TEXT NOT NULL DEFAULT '',
  stage TEXT NOT NULL DEFAULT '',label TEXT NOT NULL DEFAULT '',at REAL NOT NULL,month TEXT NOT NULL,estimate REAL,state TEXT NOT NULL,
  ended REAL,settled REAL,cost REAL,unpriced INTEGER NOT NULL DEFAULT 0,reports INTEGER NOT NULL DEFAULT 0,adjustments INTEGER NOT NULL DEFAULT 0,
  last_report REAL,final INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS cl_attempts_month ON cl_attempts(month,state);
 CREATE INDEX IF NOT EXISTS cl_attempts_handoff ON cl_attempts(handoff);
 CREATE INDEX IF NOT EXISTS cl_attempts_state ON cl_attempts(state,ended);
 CREATE INDEX IF NOT EXISTS cl_attempts_updated ON cl_attempts(updated);
 CREATE INDEX IF NOT EXISTS cl_attempts_task ON cl_attempts(task);
 CREATE TABLE IF NOT EXISTS cl_reports(attempt INTEGER NOT NULL,key TEXT NOT NULL,event TEXT NOT NULL,seq INTEGER NOT NULL DEFAULT 0,
  model TEXT NOT NULL DEFAULT '',input INTEGER NOT NULL DEFAULT 0,output INTEGER NOT NULL DEFAULT 0,cache_read INTEGER NOT NULL DEFAULT 0,
  cache_write INTEGER NOT NULL DEFAULT 0,cost REAL,final INTEGER NOT NULL DEFAULT 0,at REAL NOT NULL,updated REAL NOT NULL,
  PRIMARY KEY(attempt,key,event));
 CREATE TABLE IF NOT EXISTS cl_state(name TEXT PRIMARY KEY,value TEXT NOT NULL);
 ''')

def _tz(c):
 from hubstore.usage_cost import _uc_conf
 try: return int(_uc_conf(c).get('tz_minutes') or 0)
 except Exception: return 0
def _month_of(at,tz): return time.strftime('%Y-%m',time.gmtime(at+tz*60))
def _estimate(c,project):
 from hubstore import route_rules as rr
 try:
  hub,proj=rr._read(c,'hub'),rr._read(c,'project:'+project) if project else rr._blank()
  rules,_=rr.effective(hub,proj)
  v=rules.get('caps',{}).get('reserve_usd') if isinstance(rules.get('caps'),dict) else rules.get('reserve_usd')
  return float(v) if v else None
 except Exception: return None

# ---- taking new attempts and moving states on --------------------------------------------------------------------------------------------
def _take_new(c,now):
 seen=c.execute("SELECT value FROM cl_state WHERE name='last_attempt'").fetchone()
 last=int(seen['value']) if seen else None
 tz=_tz(c); n=0
 q=('SELECT a.*,t.project FROM board_attempts a LEFT JOIN board_tasks t ON t.id=a.task WHERE a.id>? ORDER BY a.id LIMIT 2000',(last,)) if last is not None else \
   ('SELECT a.*,t.project FROM board_attempts a LEFT JOIN board_tasks t ON t.id=a.task WHERE a.at>=? ORDER BY a.id LIMIT 2000',(now-FIRST_LOOK,))
 top=last or 0
 for a in c.execute(*q).fetchall():
  c.execute('INSERT OR IGNORE INTO cl_attempts(id,task,project,handoff,stage,label,at,month,estimate,state,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (a['id'],a['task'],a['project'] or '',a['handoff'] or '',a['stage'] or '',a['label'] or '',a['at'],_month_of(a['at'],tz),_estimate(c,a['project'] or ''),'held',now))
  top=max(top,a['id']); n+=1
 if last is None and not n: top=c.execute('SELECT COALESCE(max(id),0) FROM board_attempts').fetchone()[0]
 if top!=last: c.execute("INSERT INTO cl_state(name,value) VALUES('last_attempt',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(str(top),))
 return n
def _out(c,a):
 """Is the attempt's work still out? Its task still carries its hand-off and is underway or in review (for a hand-off the hub ran itself,
 'api' or none, the task's newest attempt only)."""
 t=c.execute('SELECT status,handoff FROM board_tasks WHERE id=?',(a['task'],)).fetchone()
 if not t or t['status'] not in ('underway','review'): return False
 if a['handoff'] and a['handoff']!='api': return t['handoff']==a['handoff']
 newest=c.execute('SELECT max(id) FROM board_attempts WHERE task=?',(a['task'],)).fetchone()[0]
 return newest==a['id'] and t['handoff'] in ('api','')
def _sum(c,a):
 """(cost, unpriced tokens, reports, any final, newest report time) of an attempt's kept reports."""
 from hubstore.usage_cost import _prices, _price_for
 prices=_prices(c); cache={}; cost=0.0; unpriced=0; n=0; final=False; newest=None
 for r in c.execute('SELECT * FROM cl_reports WHERE attempt=?',(a['id'],)):
  n+=1; final=final or bool(r['final']); newest=max(newest or 0,r['updated'])
  if r['cost'] is not None: cost+=r['cost']; continue
  p=_price_for(prices,r['model'],cache)
  tokens=r['input']+r['output']+r['cache_read']+r['cache_write']
  if not p: unpriced+=tokens; continue
  i,o,cr,cw=p[1]; cost+=(r['input']*i+r['output']*o+r['cache_read']*cr+r['cache_write']*cw)/1e6
 return round(cost,6),unpriced,n,final,newest
def _settle(c,a,now):
 """Move one attempt on from what is recorded. Settles once."""
 a=dict(a) if not isinstance(a,dict) else a
 cost,unpriced,n,final,newest=_sum(c,a)
 out=_out(c,a)
 ended=a['ended'] or (None if out else now)
 if a['state']=='settled':
  if (cost,unpriced)!=(a['cost'],a['unpriced']):
   c.execute('UPDATE cl_attempts SET cost=?,unpriced=?,reports=?,adjustments=adjustments+1,last_report=?,updated=? WHERE id=?',(cost,unpriced,n,newest,now,a['id']))
  return
 if out and not final: state='held'
 elif n and (final or (newest and now-newest>=SETTLE_QUIET)): state='settled'
 elif not n: state='unknown' if not out else 'held'
 else: state='unknown'   # ended with reports still arriving: not settled yet, and not a held estimate any more
 new=dict(state=state,ended=ended,settled=now if state=='settled' else None,cost=cost if n else None,unpriced=unpriced,reports=n,last_report=newest,final=int(final))
 if all(a[k]==v for k,v in new.items()): return   # 1.238.0: this ran every 15 seconds for every open attempt, and rewrote each one that had not changed
 c.execute('UPDATE cl_attempts SET state=?,ended=?,settled=?,cost=?,unpriced=?,reports=?,last_report=?,final=?,updated=? WHERE id=?',(*new.values(),now,a['id']))
def cl_sweep(now=None):
 """The background look (the board's thread): take new attempts, then move open ones on. Safe to run twice and after a restart. Hub 1.238.0: an
 unknown attempt nobody reported on is left alone UNKNOWN_LOOK after its work ended; a report that still comes moves it on by itself (_record)."""
 now=time.time() if now is None else now
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  n=_take_new(c,now)
  for a in c.execute("SELECT * FROM cl_attempts WHERE state='held' OR (state='unknown' AND (reports>0 OR ended IS NULL OR ended>=?))",(now-UNKNOWN_LOOK,)).fetchall(): _settle(c,dict(a),now)
 return n

# ---- reports ------------------------------------------------------------------------------------------------------------------------------
def _attempt_for(c,key,e):
 """The attempt a report names, when this key holds its hand-off; else None."""
 aid=e.get('attempt'); hid=e.get('handoff')
 if aid not in (None,''):
  try: aid=int(str(aid).removeprefix('att:'))
  except ValueError: return None
  a=c.execute('SELECT * FROM cl_attempts WHERE id=?',(aid,)).fetchone()
 elif isinstance(hid,str) and hid and hid!='api':
  a=c.execute('SELECT * FROM cl_attempts WHERE handoff=? ORDER BY id DESC LIMIT 1',(hid,)).fetchone()
  if not a and c.execute('SELECT 1 FROM board_attempts WHERE handoff=?',(hid,)).fetchone():   # reported before the ledger's look took the attempt
   _take_new(c,time.time())
   a=c.execute('SELECT * FROM cl_attempts WHERE handoff=? ORDER BY id DESC LIMIT 1',(hid,)).fetchone()
 else: return None
 if not a or not a['handoff'] or a['handoff']=='api': return None
 h=c.execute('SELECT to_device,claimed_by FROM prompt_handoffs WHERE id=?',(a['handoff'],)).fetchone()
 if not h: return None
 try: routed=c.execute('SELECT routed_to FROM prompt_handoffs WHERE id=?',(a['handoff'],)).fetchone()['routed_to']
 except Exception: routed=None
 return dict(a) if key in (h['to_device'],h['claimed_by'],routed) else None
def _since(e,r):
 """Hub 1.257.0: a run that goes on in an earlier run's conversation reports that conversation's running total, and in `before` what of it was there when
 it began ([input, output, cache_read, cache_write]): only the rest is this attempt's. Usage and cost keep the total."""
 b=e.get('before')
 if b is None: return r
 if not isinstance(b,list) or len(b)!=4 or any(isinstance(x,bool) or not isinstance(x,int) or x<0 for x in b): raise ValueError('before must be four whole numbers of tokens')
 return dict(r,**{k:max(0,r[k]-x) for k,x in zip(('input','output','cache_read','cache_write'),b)})
def _record(c,key,e,r,now):
 """usage_cost hook: one usage report that names a hand-off or attempt. Returns 'kept', 'duplicate', 'late' or 'unmatched'."""
 if e.get('handoff') in (None,'') and e.get('attempt') in (None,''): return None
 a=_attempt_for(c,key,e)
 if not a: return 'unmatched'
 seq=e.get('seq',0)
 if isinstance(seq,bool) or not isinstance(seq,int) or not 0<=seq<=SEQ_MAX: raise ValueError('seq must be a whole number, higher for a correction')
 final=e.get('final',False)
 if not isinstance(final,bool): raise ValueError('final must be true or false')
 r=_since(e,r)
 old=c.execute('SELECT seq FROM cl_reports WHERE attempt=? AND key=? AND event=?',(a['id'],key,r['event'])).fetchone()
 if old and seq<=old['seq']: return 'duplicate' if seq==old['seq'] else 'late'
 c.execute('''INSERT INTO cl_reports(attempt,key,event,seq,model,input,output,cache_read,cache_write,cost,final,at,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
  ON CONFLICT(attempt,key,event) DO UPDATE SET seq=excluded.seq,model=excluded.model,input=excluded.input,output=excluded.output,cache_read=excluded.cache_read,
  cache_write=excluded.cache_write,cost=excluded.cost,final=excluded.final,at=excluded.at,updated=excluded.updated''',
  (a['id'],key,r['event'],seq,r['model'],r['input'],r['output'],r['cache_read'],r['cache_write'],r['cost'],int(final),r['at'],now))
 _settle(c,a,now)
 for hook in CL_HOOKS: hook(c,a,now)
 return 'kept'

def _hook():
 from hubstore import usage_cost
 if _record not in usage_cost.UC_ENTRY_HOOKS: usage_cost.UC_ENTRY_HOOKS.append(_record)
_hook()

# ---- the view -----------------------------------------------------------------------------------------------------------------------------
def _row(r):
 return dict(id='att:'+str(r['id']),task=r['task'],project=r['project'],handoff=r['handoff'],stage=r['stage'],label=r['label'],at=r['at'],month=r['month'],
             estimate=r['estimate'],state=r['state'],cost=r['cost'],unpriced_tokens=r['unpriced'],reports=r['reports'],adjustments=r['adjustments'],
             final=bool(r['final']),ended=r['ended'],settled=r['settled'])
def cost_ledger(month: str='',project: str='',limit: int=200):
 """Admin: the cost ledger of a month (YYYY-MM in the Usage and cost months; '' this month), for the hub or one project. totals keeps
 estimated (every attempt's estimate), held (estimates of work still out, whatever its month), settled (reported or priced cost) and unknown
 (work that ended with nothing reported, and its estimate) apart; carried lists unknown attempts of earlier months. attempts: newest first,
 with the task's title ('' once the task is gone) and label, the agent it went to. thinking (1.268.0): the step each ran at (set: as set on its
 computer; unknown: its computer has not said), and by_thinking the month's attempts by it, with the cost of those where it is known."""
 from hubstore.usage_cost import _month
 if not isinstance(limit,int) or isinstance(limit,bool) or not 1<=limit<=1000: raise ValueError('limit is 1 to 1000')
 cl_sweep()
 with connect() as c:
  label,_s,_e=_month(month,_tz(c))
  where,args=('month=?',[label])
  if project: where+=' AND project=?'; args.append(str(project))
  rows=[dict(r) for r in c.execute(f'SELECT * FROM cl_attempts WHERE {where} ORDER BY id DESC',args)]
  pw,pa=('AND project=?',[str(project)]) if project else ('',[])
  held=[dict(r) for r in c.execute(f"SELECT * FROM cl_attempts WHERE state='held' {pw}",pa)]
  carried=[dict(r) for r in c.execute(f"SELECT * FROM cl_attempts WHERE state='unknown' AND month<? {pw} ORDER BY id",[label]+pa)]
  shown=rows[:limit]; asked=list({x['task'] for x in shown+carried[:50]}); titles={}   # 1.258.1: a task by its name
  for k in range(0,len(asked),400): part=asked[k:k+400]; titles.update((x['id'],x['title']) for x in c.execute(f"SELECT id,title FROM board_tasks WHERE id IN ({','.join('?'*len(part))})",part))
  from hubstore.thinking import think_ledger, think_of
  steps=think_of(c,[x['handoff'] for x in shown+carried[:50]]); by_thinking=think_ledger(c,rows)   # 1.268.0 (hubstore/thinking.py)
 named=lambda x:dict(_row(x),title=titles.get(x['task'],''),thinking='' if x['handoff'] in ('','api') else steps.get(x['handoff'],'set'))
 est=lambda xs:round(sum(x['estimate'] or 0 for x in xs),6)
 settled=[x for x in rows if x['state']=='settled']; unknown=[x for x in rows if x['state']=='unknown']
 totals=dict(attempts=len(rows),estimated=est(rows),no_estimate=sum(1 for x in rows if x['estimate'] is None),
             held=est(held),held_attempts=len(held),settled=round(sum(x['cost'] or 0 for x in settled),6),settled_attempts=len(settled),
             unpriced_tokens=sum(x['unpriced'] for x in settled),adjusted_attempts=sum(1 for x in settled if x['adjustments']),
             unknown_attempts=len(unknown),unknown_estimate=est(unknown))
 return dict(month=label,project=project,totals=totals,
             carried=dict(attempts=len(carried),estimate=est(carried),oldest=carried[0]['month'] if carried else '',items=[named(x) for x in carried[:50]]),
             attempts=[named(x) for x in shown],more=max(0,len(rows)-limit),by_thinking=by_thinking,   # 1.268.0
             how='A report names its hand-off (usage reports with handoff, seq and final). Duplicates and late reports change nothing; a higher seq corrects.')
def cost_ledger_attempt(id: str):
 """Admin: one attempt of the cost ledger, with every kept report."""
 try: aid=int(str(id).removeprefix('att:'))
 except ValueError: raise ValueError('No such attempt')
 with connect() as c:
  r=c.execute('SELECT * FROM cl_attempts WHERE id=?',(aid,)).fetchone()
  if not r: raise ValueError('No such attempt')
  reps=[dict(key=x['key'],event=_cut(x['event'],80),seq=x['seq'],model=x['model'],input=x['input'],output=x['output'],cache_read=x['cache_read'],
             cache_write=x['cache_write'],cost=x['cost'],final=bool(x['final']),at=x['at'])
        for x in c.execute('SELECT * FROM cl_reports WHERE attempt=? ORDER BY at',(aid,))]
 return dict(_row(r),report_list=reps)
