"""Usage, cost and budgets (hub 1.54.0): tokens and their cost per person, agent, project, model and computer or app, from what agents report;
a monthly view with CSV export; soft monthly budgets that alert before they run over; and storage quotas per project or person.

Where the numbers come from: agents report what they used. The AI Hub client's hooks read Claude Code's transcript and Codex's session log
after each turn and call usage_tokens_report (a device op); any other agent calls the report_usage MCP tool. The hub never sees a model call
itself, so the view is as complete as the reports. A report may carry its own cost; otherwise the hub prices it from usage_prices (dollars per
million tokens, by model, the owner's to change), and the tokens of a model without a price are counted and flagged, never priced at a guess.
Prices are list prices: on a subscription plan the figure says what the same work would cost through the API, not what was paid.

A report row is (key, event): the same event sent again replaces its numbers, so a client can resend a range that failed or an agent can send a
running total, and nothing counts twice. Rows older than keep_days go (usage_cost_tick).

Budgets never stop an agent. Each is a monthly amount (dollars or tokens) for the hub, a project, an agent, a key, and on a multi-user hub a
person or every person (each their own). The 'budgets' alert goes once a month when spending reaches the warning share, and once when it
reaches the whole. Storage quotas measure the bytes the hub keeps (a project: every stored version its history uses; a person: the file
versions their keys saved; the hub: every stored file) and either warn (the 'storage' alert, and a warning on the save) or refuse saves that
would add more past the quota; deleting files, pruning and saves that add nothing always pass, and the portal is never refused.

One person or several: the person scopes, the person grouping and people seeing their own usage exist only on a multi-user hub; on a one-person
hub they are refused, and ones set while it had several people wait, marked, until it has several again. Nothing here names a computer."""
import calendar, csv, io, json, re, secrets, threading, time
from hubstore.db import connect
from hubstore.blobs import _drop_blobs, _sizes
from hubstore.holders import _holder_text, _key_label, _person_of
from hubstore.holds import HELD_PROJECTS, HELD_USERS
from hubstore.lookups import _admin, _granted, _restricted
from hubstore.notify_send import notify_event
from hubstore.policy import Forbidden
from hubstore.save_hooks import Refused, register_after, register_check
from hubstore.status import _file_storage
from hubstore.teamwork import hub_mode
from hubstore.users import _person_projects

UC_DAY=86400
UC_MAX_ENTRIES=200            # entries in one report
UC_TOKEN_MAX=10**12           # tokens of one kind in one entry
UC_COST_MAX=1_000_000.0       # dollars in one entry
UC_TEXT_MAX=100               # a model name
UC_EVENT_MAX=200              # an event id
UC_BACK=40*UC_DAY             # how far back an entry's own time may be
UC_EXPORT_MAX=50000           # rows in one export
UC_RECENT_DAYS=90; UC_RECENT_ROWS=500   # 1.240.0: the last days, for widgets (hubstore/widgets.py)
UC_GROUPS=('project','agent','model','key','person')   # person: multi-user hubs only
UC_GROUP_WORDS=dict(project='project',agent='agent',model='model',key='computer or app',person='person')
UC_DEFAULTS=dict(keep_days=400,tz_minutes=0,people_see_own='on')
UC_LIMITS=dict(keep_days=(30,3650),tz_minutes=(-840,840))
UB_SCOPES=('hub','project','agent','key','person','people')   # budgets; person and people: multi-user hubs only
SQ_SCOPES=('hub','project','projects','person','people')       # storage quotas; projects and people are defaults for each one
MULTI_SCOPES=('person','people')
UB_METRICS=('cost','tokens')
SQ_MODES=('warn','block')
UB_MAX=200; SQ_MAX=200
UB_AMOUNT_MAX=dict(cost=10_000_000.0,tokens=10**15)
SQ_BYTES_MAX=2**50
UC_CHECK_EVERY=60             # seconds between budget checks a report may start (the maintenance tick checks every few minutes anyway)
UC_ENTRY_HOOKS=[]             # 1.173.0: called inside the report's transaction for each entry, with (c, key, entry, row, now): the cost ledger (hubstore/cost_ledger.py) keeps entries that name a hand-off
UC_REPORTED=[]                # 1.71.0: called after each token report (hubstore/usage_alerts.py checks its rules); each must never raise
# Anthropic's list prices in dollars per million tokens: input, output, cache read, cache write (5-minute). A newer hub adds the models it knows
# without touching a price the owner changed or a model the owner removed (meta usage_prices_seeded keeps the names it already offered).
# Claude Haiku 5.5 costs more above a 100K-token prompt (0.50 / 2.50); the hub keeps one price per model, the lower one.
UC_SEED={'claude-fable-5-2':(8,40,0.20,10),'claude-mythos-5-2':(8,40,0.20,10),'claude-fable-5-1':(10,50,0.25,12.5),'claude-mythos-5-1':(10,50,0.25,12.5),
 'claude-fable-5':(10,50,1,12.5),'claude-mythos-5':(10,50,1,12.5),'claude-opus-5-5':(4,20,0.20,5),'claude-opus-5':(5,25,0.5,6.25),
 'claude-opus-4-8':(5,25,0.5,6.25),'claude-opus-4-7':(5,25,0.5,6.25),'claude-opus-4-6':(5,25,0.5,6.25),'claude-sonnet-5-5':(2,10,0.10,2.5),
 'claude-sonnet-5':(2,10,0.2,2.5),'claude-sonnet-4-6':(3,15,0.3,3.75),'claude-haiku-5-5':(0.10,0.50,0.01,0.125),'claude-haiku-4-5':(1,5,0.1,1.25)}
UC_PRICE_MAX=100_000.0        # dollars per million tokens
MODEL_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9._:@/\[\]+-]{0,99}')
MONTH_RE=re.compile(r'(\d{4})-(\d{2})')
_UC_LAST=[0.0]; _UC_LOCK=threading.Lock()

with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS usage_tokens(id INTEGER PRIMARY KEY,at REAL NOT NULL,key TEXT NOT NULL DEFAULT '',label TEXT NOT NULL DEFAULT '',
  user TEXT,agent TEXT NOT NULL DEFAULT '',session TEXT NOT NULL DEFAULT '',project TEXT NOT NULL DEFAULT '',model TEXT NOT NULL DEFAULT '',
  input INTEGER NOT NULL DEFAULT 0,output INTEGER NOT NULL DEFAULT 0,cache_read INTEGER NOT NULL DEFAULT 0,cache_write INTEGER NOT NULL DEFAULT 0,
  cost REAL,event TEXT NOT NULL,UNIQUE(key,event))''')
 c.execute('CREATE INDEX IF NOT EXISTS usage_tokens_at ON usage_tokens(at)')
 c.execute('CREATE INDEX IF NOT EXISTS usage_tokens_user ON usage_tokens(user,at)')
 c.execute('CREATE INDEX IF NOT EXISTS usage_tokens_project ON usage_tokens(project,at)')
 c.execute('CREATE INDEX IF NOT EXISTS usage_tokens_session ON usage_tokens(session)')   # 1.275.0: How work went asks by hand-off
 c.execute('CREATE TABLE IF NOT EXISTS usage_prices(model TEXT PRIMARY KEY,input REAL NOT NULL,output REAL NOT NULL,cache_read REAL,cache_write REAL,updated REAL NOT NULL,source TEXT NOT NULL DEFAULT \'\')')
 c.execute('''CREATE TABLE IF NOT EXISTS usage_budgets(id TEXT PRIMARY KEY,scope TEXT NOT NULL,target TEXT NOT NULL DEFAULT '',metric TEXT NOT NULL,
  amount REAL NOT NULL,warn_at INTEGER NOT NULL,created REAL NOT NULL,updated REAL NOT NULL,UNIQUE(scope,target))''')
 c.execute('CREATE TABLE IF NOT EXISTS usage_budget_alerts(budget TEXT NOT NULL,who TEXT NOT NULL,month TEXT NOT NULL,level TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(budget,who,month,level))')
 c.execute('''CREATE TABLE IF NOT EXISTS storage_quotas(id TEXT PRIMARY KEY,scope TEXT NOT NULL,target TEXT NOT NULL DEFAULT '',bytes INTEGER NOT NULL,
  mode TEXT NOT NULL,warn_at INTEGER NOT NULL,created REAL NOT NULL,updated REAL NOT NULL,UNIQUE(scope,target))''')
 c.execute('CREATE TABLE IF NOT EXISTS storage_measure(scope TEXT NOT NULL,target TEXT NOT NULL,bytes INTEGER NOT NULL,measured REAL NOT NULL,PRIMARY KEY(scope,target))')
 c.execute('CREATE TABLE IF NOT EXISTS storage_alerts(quota TEXT NOT NULL,target TEXT NOT NULL,level TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(quota,target,level))')
 c.execute('BEGIN IMMEDIATE')
 _seeded=c.execute("SELECT value FROM meta WHERE key='usage_prices_seeded'").fetchone()
 _seeded=set(json.loads(_seeded[0])) if _seeded else set()
 _new=[m for m in UC_SEED if m not in _seeded]
 if _new:
  for _m in _new: c.execute('INSERT OR IGNORE INTO usage_prices VALUES(?,?,?,?,?,?,?)',(_m,*map(float,UC_SEED[_m]),time.time(),'list'))
  c.execute("INSERT INTO meta VALUES('usage_prices_seeded',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(sorted(_seeded|set(_new))),))
 # Once: the budget and storage alerts reach every alert destination made before them (as notify.py does for the security events).
 if not c.execute("SELECT 1 FROM meta WHERE key='notify_usage'").fetchone():
  for r in c.execute('SELECT id,events FROM notify_targets').fetchall():
   try: had=json.loads(r['events'])
   except ValueError: continue
   c.execute('UPDATE notify_targets SET events=? WHERE id=?',(json.dumps(had+[e for e in ('budgets','storage') if e not in had]),r['id']))
  c.execute("INSERT INTO meta(key,value) VALUES('notify_usage','[\"budgets\",\"storage\"]')")
 c.execute('COMMIT')

# ---- settings ----
def _uc_conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='usage_cost'").fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 out=dict(UC_DEFAULTS)
 for k,v in (saved if isinstance(saved,dict) else {}).items():
  if k in UC_LIMITS and isinstance(v,int) and not isinstance(v,bool) and UC_LIMITS[k][0]<=v<=UC_LIMITS[k][1]: out[k]=v
  elif k=='people_see_own' and v in ('on','off'): out[k]=v
 return out
def _multi(c): return hub_mode(c)=='multi'
def _whole(name,value,low,high):
 if not isinstance(value,int) or isinstance(value,bool) or not low<=value<=high: raise ValueError(f'{name} must be a whole number from {low} to {high}')
 return value
def usage_cost_settings():
 """Admin (portal): Usage and cost settings. keep_days: how long token reports are kept (30 to 3650, default 400). tz_minutes: the offset from
 UTC that months start in, for the monthly view and budgets (default 0, UTC). people_see_own (a multi-user hub only): whether each person
 sees their own usage and budgets on their own page (on by default). Also the hub mode and the prices."""
 with connect() as c: return _settings_view(c)
def _settings_view(c):
 conf=_uc_conf(c); multi=_multi(c)
 return dict(settings=dict(conf,**({} if multi else {'people_see_own':'off'})),mode='multi' if multi else 'single',
  groups=[g for g in UC_GROUPS if multi or g!='person'],budget_scopes=[s for s in UB_SCOPES if multi or s not in MULTI_SCOPES],
  quota_scopes=[s for s in SQ_SCOPES if multi or s not in MULTI_SCOPES],multi_only=list(MULTI_SCOPES),prices=_prices_view(c))
def usage_cost_settings_set(keep_days: int | None=None,tz_minutes: int | None=None,people_see_own: str | None=None):
 """Admin (portal): change Usage and cost settings (see usage_cost_settings). people_see_own ('on' or 'off') is a multi-user setting: switch
 the hub to several people first. Returns the settings."""
 with connect() as c:
  conf=_uc_conf(c)
  if keep_days is not None: conf['keep_days']=_whole('keep_days',keep_days,*UC_LIMITS['keep_days'])
  if tz_minutes is not None: conf['tz_minutes']=_whole('tz_minutes',tz_minutes,*UC_LIMITS['tz_minutes'])
  if people_see_own is not None:
   if people_see_own not in ('on','off'): raise ValueError("people_see_own must be 'on' or 'off'")
   if not _multi(c): raise ValueError('people_see_own is a multi-user setting: switch the hub to several people first (Settings, Teamwork, Hub mode)')
   conf['people_see_own']=people_see_own
  c.execute("INSERT INTO meta VALUES('usage_cost',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(conf),))
  return _settings_view(c)

# ---- prices ----
def _norm_model(m):
 """The model a price is looked up by: lower case, without a provider's prefix (anthropic/, us.anthropic.), a context tag ([1m]) or spaces."""
 m=str(m or '').strip().lower()
 m=re.sub(r'\[[^\]]*\]$','',m).rsplit('/',1)[-1]
 m=re.sub(r'^(?:(?:us|eu|apac|global|jp|au)\.)?anthropic\.','',m)
 return m
def _prices(c):
 return {r['model']:(r['input'],r['output'],r['input']*0.1 if r['cache_read'] is None else r['cache_read'],r['input']*1.25 if r['cache_write'] is None else r['cache_write'])
         for r in c.execute('SELECT * FROM usage_prices')}
def _price_for(prices,model,cache):
 """The price of a reported model: the longest price name it starts with, followed by nothing or by - @ : . (claude-opus-4-6 prices
 claude-opus-4-6-20260101 and claude-opus-4-6@20260101, never claude-opus-4-60). None when no price fits."""
 if model in cache: return cache[model]
 m=_norm_model(model); best=None
 for name,p in prices.items():
  if (m==name or m.startswith(name) and m[len(name)] in '-@:.') and (best is None or len(name)>len(best[0])): best=(name,p)
 cache[model]=best
 return best
def _prices_view(c):
 return [dict(model=r['model'],input=r['input'],output=r['output'],cache_read=r['cache_read'],cache_write=r['cache_write'],source=r['source'],updated=r['updated'])
         for r in c.execute('SELECT * FROM usage_prices ORDER BY model')]
def _price(name,v,required):
 if v is None:
  if required: raise ValueError(f'{name} is required')
  return None
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=UC_PRICE_MAX: raise ValueError(f'{name} must be dollars per million tokens, 0 to {int(UC_PRICE_MAX)}')
 return float(v)
def usage_price_set(model: str,input: float | None=None,output: float | None=None,cache_read: float | None=None,cache_write: float | None=None,remove: bool=False):
 """Admin (portal): the price of a model, in dollars per million tokens, or remove=True to take it away (its tokens then count as unpriced).
 model is matched as the start of what agents report (claude-opus-4-6 also prices claude-opus-4-6-20260101). cache_read and cache_write
 left out mean a tenth and 1.25 times the input price. Returns every price."""
 if not isinstance(model,str) or not MODEL_RE.fullmatch(model.strip()): raise ValueError('model must be a model name of at most 100 letters, digits and . _ - : @ /')
 name=_norm_model(model)
 if not name: raise ValueError('model must be a model name')
 with connect() as c:
  if remove:
   if not c.execute('DELETE FROM usage_prices WHERE model=?',(name,)).rowcount: raise ValueError('No price for that model')
  else:
   c.execute('INSERT INTO usage_prices VALUES(?,?,?,?,?,?,?) ON CONFLICT(model) DO UPDATE SET input=excluded.input,output=excluded.output,cache_read=excluded.cache_read,cache_write=excluded.cache_write,updated=excluded.updated,source=excluded.source',
    (name,_price('input',input,True),_price('output',output,True),_price('cache_read',cache_read,False),_price('cache_write',cache_write,False),time.time(),'owner'))
  return dict(prices=_prices_view(c))

# ---- reports ----
def _tokens(name,v):
 if v is None: return 0
 if isinstance(v,bool) or not isinstance(v,int) or not 0<=v<=UC_TOKEN_MAX: raise ValueError(f'{name} must be a whole number of tokens, 0 to {UC_TOKEN_MAX}')
 return v
def _may_use_project(c,key,pid):
 if _admin(key): return True
 if _restricted(c,key) and pid not in _granted(c,key): return False
 theirs=_person_projects(c,key)
 return theirs is None or pid in theirs
def _entry(c,key,e,now,checked,max_back=UC_BACK,back_days=40):
 if not isinstance(e,dict): raise ValueError('Each entry must be an object')
 unknown=set(e)-{'input','output','cache_read','cache_write','model','cost','project_id','agent','session','event','at','handoff','attempt','seq','final','before'}   # 1.173.0: the last five are the cost ledger's (before: 1.257.0)
 if unknown: raise ValueError('Unknown field in an entry: '+sorted(unknown)[0])
 row=dict(input=_tokens('input',e.get('input')),output=_tokens('output',e.get('output')),cache_read=_tokens('cache_read',e.get('cache_read')),cache_write=_tokens('cache_write',e.get('cache_write')))
 model=e.get('model') or ''
 if model and (not isinstance(model,str) or not MODEL_RE.fullmatch(model)): raise ValueError('model must be a model name of at most 100 letters, digits and . _ - : @ / [ ] +')
 cost=e.get('cost')
 if cost is not None and (isinstance(cost,bool) or not isinstance(cost,(int,float)) or not 0<=cost<=UC_COST_MAX): raise ValueError(f'cost must be dollars, 0 to {int(UC_COST_MAX)}')
 pid=e.get('project_id') or ''
 if pid:
  if not isinstance(pid,str): raise ValueError('project_id must be a project id')
  if pid not in checked:
   if not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): raise ValueError('Project not found')
   if not _may_use_project(c,key,pid): raise ValueError('That project is not one this key may use')
   checked.add(pid)
 event=e.get('event') or ''
 if event and (not isinstance(event,str) or len(event)>UC_EVENT_MAX or not event.isprintable()): raise ValueError(f'event must be text of at most {UC_EVENT_MAX} characters')
 at=e.get('at')
 if at is None: at=now
 elif e.get('handoff') and not isinstance(at,bool) and isinstance(at,(int,float)) and at>now: at=now   # 1.257.0: a computer whose clock is ahead: what a run uses while it works is used now
 elif isinstance(at,bool) or not isinstance(at,(int,float)) or not now-max_back<=at<=now+60: raise ValueError(f'at must be a time in the last {back_days} days (seconds since 1970)')
 return dict(row,model=model,cost=None if cost is None else float(cost),project=pid,agent=_holder_text('agent',e.get('agent')),
  session=_holder_text('session',e.get('session')),event=event or 'r:'+secrets.token_hex(12),at=float(at))
def usage_tokens_report(device_id,entries,backfill: bool=False):
 """Device: report tokens this key's agents used. entries: up to 200 of {input, output, cache_read, cache_write (whole numbers of tokens),
 model, cost (dollars, when the agent knows it; otherwise the hub prices it), project_id, agent, session, event, at (seconds since 1970, at most
 40 days back; default now), and for the cost ledger (1.173.0) handoff (the board hand-off the tokens were for), seq (higher for a correction)
 and final (true on the last report of that hand-off), and before (1.257.0: the tokens of that running total an earlier hand-off used)}. With backfill=True, `at` may reach back up to keep_days (for retroactive transcript backfill). The same event from
 the same key replaces its earlier numbers, so resending is safe. Returns {saved}."""
 if not device_id or device_id=='web': raise ValueError('Usage is reported by a client or app key')
 if not isinstance(backfill,bool): raise ValueError('backfill must be true or false')
 if not isinstance(entries,list) or not 1<=len(entries)<=UC_MAX_ENTRIES: raise ValueError(f'entries must be a list of 1 to {UC_MAX_ENTRIES} reports')
 now=time.time(); saved=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  back_days=_uc_conf(c)['keep_days'] if backfill else 40
  max_back=back_days*UC_DAY
  user,_name=_person_of(c,device_id); label=_key_label(c,device_id); checked=set()
  for e in entries:
   r=_entry(c,device_id,e,now,checked,max_back,back_days)
   if backfill:   # 1.257.0: a transcript read again later: what was counted during a run keeps the project and the run it was for (hubstore/cost_stops.py)
    was=c.execute('SELECT project,session FROM usage_tokens WHERE key=? AND event=?',(device_id,r['event'])).fetchone()
    if was and not r['project'] and (was['project'] or c.execute('SELECT 1 FROM cl_attempts WHERE handoff=? LIMIT 1',(was['session'],)).fetchone()): r.update(project=was['project'],session=was['session'])
   for hook in UC_ENTRY_HOOKS: hook(c,device_id,e,r,now)   # 1.173.0: a report that names a hand-off also goes to the cost ledger
   if not any(r[k] for k in ('input','output','cache_read','cache_write')) and not r['cost']: continue   # nothing used (a synthetic message)
   c.execute('''INSERT INTO usage_tokens(at,key,label,user,agent,session,project,model,input,output,cache_read,cache_write,cost,event) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    ON CONFLICT(key,event) DO UPDATE SET at=excluded.at,label=excluded.label,user=excluded.user,agent=excluded.agent,session=excluded.session,project=excluded.project,
    model=excluded.model,input=excluded.input,output=excluded.output,cache_read=excluded.cache_read,cache_write=excluded.cache_write,cost=excluded.cost''',
    (r['at'],device_id,label,user,r['agent'],r['session'],r['project'],r['model'],r['input'],r['output'],r['cache_read'],r['cache_write'],r['cost'],r['event']))
   saved+=1
  c.execute('COMMIT')
 _check_soon()
 for hook in UC_REPORTED:
  try: hook()
  except Exception: pass   # an alert must never fail the report that started it
 return {'saved':saved}
def usage_report_one(device_id,input_tokens=0,output_tokens=0,model='',cache_read_tokens=0,cache_write_tokens=0,cost_usd=None,project_id='',agent='',session='',event_id='',handoff='',seq=0,final=False):
 """One report (the report_usage MCP tool)."""
 e=dict(input=input_tokens,output=output_tokens,cache_read=cache_read_tokens,cache_write=cache_write_tokens,model=model,project_id=project_id,agent=agent,session=session,event=event_id)
 if handoff: e.update(handoff=handoff,seq=seq,final=final)   # 1.173.0: the cost ledger
 if cost_usd is not None: e['cost']=cost_usd
 return usage_tokens_report(device_id,[e])

# ---- months and sums ----
def _month(month,tz):
 """(label 'YYYY-MM', start, end) of a month in the hub's months (tz minutes from UTC); '' is the current month."""
 if month in ('',None):
  t=time.gmtime(time.time()+tz*60); y,m=t.tm_year,t.tm_mon
 else:
  got=MONTH_RE.fullmatch(month) if isinstance(month,str) else None
  if not got or not 1<=int(got[2])<=12 or not 2000<=int(got[1])<=2200: raise ValueError('month must be YYYY-MM')
  y,m=int(got[1]),int(got[2])
 start=calendar.timegm((y,m,1,0,0,0))-tz*60
 ny,nm=(y+1,1) if m==12 else (y,m+1)
 return f'{y:04d}-{m:02d}',start,calendar.timegm((ny,nm,1,0,0,0))-tz*60
def _cost_of(r,prices,cache):
 """(cost, priced or reported, unpriced tokens) of a summed row (its model, token sums, reported cost sum, and whether it was reported)."""
 tokens=r['input']+r['output']+r['cache_read']+r['cache_write']
 if r['reported']: return r['cost'] or 0.0,0
 p=_price_for(prices,r['model'],cache)
 if not p: return 0.0,tokens
 a,b,cr,cw=p[1]
 return (r['input']*a+r['output']*b+r['cache_read']*cr+r['cache_write']*cw)/1e6,0
def _sums(c,start,end,dims,where='',args=()):
 """Token and cost sums between start and end grouped by dims (columns of usage_tokens, plus 'day' for the day index from start)."""
 cols=[('CAST((at-?)/86400 AS INTEGER)' if d=='day' else d)+' AS '+d for d in dims]
 sql=(f"SELECT {','.join(cols+['model'])},cost IS NOT NULL AS reported,sum(input) AS input,sum(output) AS output,sum(cache_read) AS cache_read,"
      f"sum(cache_write) AS cache_write,sum(cost) AS cost,count(*) AS reports FROM usage_tokens WHERE at>=? AND at<?{where} GROUP BY {','.join(list(dims)+['model','reported'])}")
 return c.execute(sql,((start,) if 'day' in dims else ())+(start,end)+tuple(args)).fetchall()
def _blank(): return dict(input=0,output=0,cache_read=0,cache_write=0,tokens=0,cost=0.0,unpriced_tokens=0,reports=0)
def _add(acc,r,cost,unpriced):
 for k in ('input','output','cache_read','cache_write'): acc[k]+=r[k]
 acc['tokens']+=r['input']+r['output']+r['cache_read']+r['cache_write']; acc['cost']+=cost; acc['unpriced_tokens']+=unpriced; acc['reports']+=r['reports']
def _round(acc): return dict(acc,cost=round(acc['cost'],4))
def _namer(c,by,multi):
 names={}
 if by=='project': names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
 elif by=='person': names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM users')}
 def name(v,label=''):
  if by=='project': return names.get(v) or ('No project' if not v else 'A deleted project')
  if by=='person': return names.get(v) or ('The hub owner' if not v else 'A removed person')
  if by=='key': return 'Web portal' if v=='web' else (_key_label(c,v) if c.execute('SELECT 1 FROM tokens WHERE id=?',(v,)).fetchone() else (label or 'A removed key'))
  if by=='agent': return v or 'Unknown agent'
  return v or 'Unknown model'
 return name

# ---- the monthly view ----
def _person_filter(c,person,multi):
 """(where, args, name) of the person filter (1.71.0): '' is everyone; 'owner' the hub owner's own keys (no person); else a person's id.
 A hub for more than one person only."""
 if person in ('',None): return '',(),''
 if not isinstance(person,str): raise ValueError('person must be a person id, owner, or empty for everyone')
 if not multi: raise ValueError('The person filter is for a hub with several people')
 if person=='owner': return " AND COALESCE(user,'')=''",(),'The hub owner'
 r=c.execute('SELECT name FROM users WHERE id=?',(person,)).fetchone()
 if not r: raise ValueError('Person not found')
 return ' AND user=?',(person,),r[0]
def _people_choices(c,multi):
 if not multi: return []
 return [dict(id='owner',name='The hub owner')]+[dict(id=r['id'],name=r['name']) for r in c.execute('SELECT id,name FROM users ORDER BY name COLLATE NOCASE,id')]
def _recent(c,days,where='',args=(),multi=False,only=''):
 """The last days days, today included, in the hub's days (1.240.0, for widgets): a row for each project, agent and model with what it cost and
 used, how many of its tokens have no price, and per_day as [day index, cost, tokens] for the days it did. Past UC_RECENT_ROWS rows the
 cheapest are one row, Everything else. only: a project's id, for its rows alone (the rows then count within it)."""
 if not isinstance(only,str): raise ValueError('project must be a project id, or empty for every project')
 if only: where,args=where+' AND project=?',tuple(args)+(only,)
 days=_whole('days',days,1,UC_RECENT_DAYS); tz=_uc_conf(c)['tz_minutes']*60
 start=(int((time.time()+tz)//UC_DAY)-(days-1))*UC_DAY-tz; prices=_prices(c); cache={}; rows={}; unpriced=0
 for r in _sums(c,start,start+days*UC_DAY,('project','agent','day'),where,args):
  cost,un=_cost_of(r,prices,cache); t=r['input']+r['output']+r['cache_read']+r['cache_write']; unpriced+=un
  acc=rows.setdefault((r['project'] or '',r['agent'] or '',r['model'] or ''),dict(cost=0.0,tokens=0,unpriced_tokens=0,days={}))
  day=acc['days'].setdefault(min(max(r['day'],0),days-1),[0.0,0]); acc['cost']+=cost; acc['tokens']+=t; acc['unpriced_tokens']+=un; day[0]+=cost; day[1]+=t
 project,agent,model=(_namer(c,g,multi) for g in ('project','agent','model'))
 out=[dict(project=p,project_name=project(p),agent=agent(a),model=model(m),**v) for (p,a,m),v in rows.items()]
 out.sort(key=lambda x:(-x['cost'],-x['tokens'],x['project_name'].casefold(),x['agent'],x['model']))
 if len(out)>UC_RECENT_ROWS:
  rest=dict(project=only,project_name='Everything else',agent='',model='',cost=0.0,tokens=0,unpriced_tokens=0,days={})
  for x in out[UC_RECENT_ROWS-1:]:
   for k in ('cost','tokens','unpriced_tokens'): rest[k]+=x[k]
   for i,(a,b) in x['days'].items(): day=rest['days'].setdefault(i,[0.0,0]); day[0]+=a; day[1]+=b
  out=out[:UC_RECENT_ROWS-1]+[rest]
 for x in out: x['cost']=round(x['cost'],4); x['per_day']=[[i,round(a,4),b] for i,(a,b) in sorted(x.pop('days').items())]
 return dict(days=[time.strftime('%Y-%m-%d',time.gmtime(start+tz+i*UC_DAY)) for i in range(days)],rows=out,unpriced_tokens=unpriced)
def usage_cost(month: str='',by: str='project',person: str='',days: int=0,project: str=''):
 """Admin (portal): tokens and cost in one month (YYYY-MM, default this month, in the hub's months: usage_cost_settings tz_minutes), one row per
 project, agent, model, key (computer or app) or, on a multi-user hub, person (by). Each row: tokens of each kind, cost (reported, or priced
 from usage_prices), unpriced_tokens (a model with no price), reports, and cost and tokens per day. Also the month's totals and days, the months
 that have reports, the models without a price, every budget with this month's spending, and every storage quota with what it measures.
 On a multi-user hub, person (1.71.0) shows one person's usage alone (their id, or owner for the hub owner's own keys); people lists the
 choices. Budgets and quotas stay whole. days (1.240.0; 1 to 90): the last days in place of a month, and only {days, rows, unpriced_tokens}: a
 row for each project, agent and model with its cost, tokens, unpriced_tokens and per_day ([day index, cost, tokens]). project, with days: that
 project's rows alone."""
 if project and days==0: raise ValueError('project goes with days')
 with connect() as c:
  multi=_multi(c); conf=_uc_conf(c)
  if days!=0: where,args,_=_person_filter(c,person,multi); return _recent(c,days,where,args,multi,project)
  if by not in UC_GROUPS or (by=='person' and not multi): raise ValueError('by must be one of: '+', '.join(g for g in UC_GROUPS if multi or g!='person'))
  where,args,_pname=_person_filter(c,person,multi)
  label,start,end=_month(month,conf['tz_minutes'])
  days=round((end-start)/UC_DAY); prices=_prices(c); cache={}
  rows={}; totals=_blank(); per_day=[dict(cost=0.0,tokens=0) for _ in range(days)]; unpriced={}
  labels={}
  if by=='key': labels={r['key']:r['label'] for r in c.execute(f'SELECT key,max(label) AS label FROM usage_tokens WHERE at>=? AND at<?{where} GROUP BY key',(start,end)+args)}
  name=_namer(c,by,multi)
  for r in _sums(c,start,end,(by if by!='person' else 'user','day'),where,args):
   g=r[by if by!='person' else 'user'] or ''
   cost,un=_cost_of(r,prices,cache)
   if g not in rows: rows[g]=dict(_blank(),id=g,name=name(g,labels.get(g,'')),models=set(),per_day=[dict(cost=0.0,tokens=0) for _ in range(days)])
   acc=rows[g]; _add(acc,r,cost,un); _add(totals,r,cost,un); acc['models'].add(r['model'] or '')
   d=min(max(r['day'],0),days-1); t=r['input']+r['output']+r['cache_read']+r['cache_write']
   acc['per_day'][d]['cost']+=cost; acc['per_day'][d]['tokens']+=t; per_day[d]['cost']+=cost; per_day[d]['tokens']+=t
   if un: unpriced[r['model'] or '']=unpriced.get(r['model'] or '',0)+un
  out=[]
  for acc in rows.values():
   acc['per_day']=[dict(cost=round(x['cost'],4),tokens=x['tokens']) for x in acc['per_day']]
   out.append(_round(dict(acc,models=sorted(m for m in acc['models'] if m))))
  out.sort(key=lambda x:(-x['cost'],-x['tokens'],x['name'].casefold()))
  first=c.execute('SELECT min(at) FROM usage_tokens').fetchone()[0]
  months=_months(first,conf['tz_minutes'])
  daylabels=[time.strftime('%Y-%m-%d',time.gmtime(start+conf['tz_minutes']*60+i*UC_DAY)) for i in range(days)]
  return dict(month=label,by=by,mode='multi' if multi else 'single',tz_minutes=conf['tz_minutes'],start=start,end=end,days=daylabels,rows=out,
   totals=_round(totals),per_day=[dict(cost=round(x['cost'],4),tokens=x['tokens']) for x in per_day],months=months,
   unpriced=[dict(model=m or 'Unknown model',tokens=n) for m,n in sorted(unpriced.items(),key=lambda x:-x[1])],
   budgets=_budget_status(c,label,start,end,multi),quotas=_quota_status(c,multi),groups=[g for g in UC_GROUPS if multi or g!='person'],
   person=person or '',people=_people_choices(c,multi))
def _months(first,tz):
 """The months from the first report to now, newest first (at most 24)."""
 now=time.gmtime(time.time()+tz*60); y,m=now.tm_year,now.tm_mon; out=[]
 low=time.gmtime(first+tz*60) if first else now
 while len(out)<24 and (y,m)>=(low.tm_year,low.tm_mon):
  out.append(f'{y:04d}-{m:02d}'); y,m=(y-1,12) if m==1 else (y,m-1)
 return out or [f'{now.tm_year:04d}-{now.tm_mon:02d}']
def _slug(name): return re.sub('[^a-z0-9]+','-',name.casefold()).strip('-')[:40] or 'person'
def usage_cost_export(month: str='',by: str='entries',person: str=''):
 """Admin (portal): a month as CSV. by='entries': one line per report (time, person, key, agent, session, project, model, tokens of each kind,
 cost and whether it was reported, priced or unpriced; at most 50000, `truncated` says there were more); or by project, agent, model, key or
 person: one line per row of usage_cost. Cells a spreadsheet would run as a formula are kept as text. person (1.71.0, multi-user hubs): one
 person's usage alone, as in usage_cost."""
 if by!='entries':
  view=usage_cost(month,by,person)
  who='' if not person else '-'+_slug(next((p['name'] for p in view['people'] if p['id']==person),'person'))
  buf=io.StringIO(); w=csv.writer(buf)
  w.writerow([UC_GROUP_WORDS[by],'id','input','output','cache_read','cache_write','tokens','cost_usd','unpriced_tokens','reports','models'])
  for r in view['rows']: w.writerow([_cell(x) for x in (r['name'],r['id'],r['input'],r['output'],r['cache_read'],r['cache_write'],r['tokens'],f"{r['cost']:.4f}",r['unpriced_tokens'],r['reports'],' '.join(r['models']))])
  t=view['totals']; w.writerow(['Total','',t['input'],t['output'],t['cache_read'],t['cache_write'],t['tokens'],f"{t['cost']:.4f}",t['unpriced_tokens'],t['reports'],''])
  return dict(filename=f"usage-{view['month']}-by-{by}{who}.csv",mime='text/csv',content=buf.getvalue(),count=len(view['rows']),truncated=False)
 with connect() as c:
  conf=_uc_conf(c); label,start,end=_month(month,conf['tz_minutes'])
  where,args,pname=_person_filter(c,person,_multi(c)); who='' if not person else '-'+_slug(pname)
  rows=c.execute(f'SELECT * FROM usage_tokens WHERE at>=? AND at<?{where} ORDER BY at,id LIMIT ?',(start,end)+args+(UC_EXPORT_MAX+1,)).fetchall()
  truncated=len(rows)>UC_EXPORT_MAX; rows=rows[:UC_EXPORT_MAX]
  prices=_prices(c); cache={}; projects={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}; people={r['id']:r['name'] for r in c.execute('SELECT id,name FROM users')}
  buf=io.StringIO(); w=csv.writer(buf)
  w.writerow(['time','person','key_label','key','agent','session','project','project_id','model','input','output','cache_read','cache_write','tokens','cost_usd','cost_from','event'])
  for r in rows:
   s=dict(input=r['input'],output=r['output'],cache_read=r['cache_read'],cache_write=r['cache_write'],cost=r['cost'],model=r['model'],reported=r['cost'] is not None)
   cost,un=_cost_of(s,prices,cache)
   w.writerow([_cell(x) for x in (time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(r['at'])),people.get(r['user'],'') if r['user'] else '',r['label'],r['key'],r['agent'],r['session'],
    projects.get(r['project'],'') if r['project'] else '',r['project'],r['model'],r['input'],r['output'],r['cache_read'],r['cache_write'],
    r['input']+r['output']+r['cache_read']+r['cache_write'],'' if un else f'{cost:.6f}','reported' if s['reported'] else 'unpriced' if un else 'priced',r['event'])])
 return dict(filename=f'usage-{label}-entries{who}.csv',mime='text/csv',content=buf.getvalue(),count=len(rows),truncated=truncated)
def _cell(v):
 """A spreadsheet runs a cell that starts with = + - @ as a formula: such text is kept as text with a leading apostrophe."""
 v='' if v is None else str(v)
 return "'"+v if v[:1] in ('=','+','-','@','\t','\r') else v

# ---- budgets ----
def _target_ok(c,scope,target,multi,quota=False):
 if scope in MULTI_SCOPES and not multi: raise ValueError(f'A {scope} {"quota" if quota else "budget"} is for a hub with several people: switch the hub to several people first (Settings, Teamwork, Hub mode)')
 if scope in ('hub','people','projects'):
  if target: raise ValueError(f'A {scope} {"quota" if quota else "budget"} has no target')
  return ''
 if not isinstance(target,str) or not target.strip(): raise ValueError('target is required: '+{'project':'a project id','agent':'an agent name','key':'a key id','person':'a person id'}[scope])
 target=target.strip()
 if scope=='project' and not c.execute('SELECT 1 FROM projects WHERE id=?',(target,)).fetchone(): raise ValueError('Project not found')
 if scope=='key' and not c.execute('SELECT 1 FROM tokens WHERE id=?',(target,)).fetchone(): raise ValueError('Key not found')
 if scope=='person' and not c.execute('SELECT 1 FROM users WHERE id=?',(target,)).fetchone(): raise ValueError('Person not found')
 if scope=='agent': target=_holder_text('agent',target)
 return target
def _percent(name,v):
 return _whole(name,v,1,99)
def usage_budget_set(scope: str,target: str='',amount: float=0,metric: str='cost',warn_at: int=80,id: str=''):
 """Admin (portal): a soft monthly budget. scope: hub, project (target: its id), agent (target: its name), key (target: the key id), or on a
 multi-user hub person (target: their id) or people (every person, each their own; a person's own budget wins). metric: cost (amount in
 dollars) or tokens (amount in tokens, cache included). warn_at: the share (1 to 99 %) that alerts first; reaching the whole alerts again.
 Budgets never stop an agent. Pass id to change one (scope and target stay). Returns the budget."""
 if metric not in UB_METRICS: raise ValueError('metric must be cost or tokens')
 if isinstance(amount,bool) or not isinstance(amount,(int,float)) or not 0<amount<=UB_AMOUNT_MAX[metric]: raise ValueError(f'amount must be more than 0 and at most {UB_AMOUNT_MAX[metric]:,.0f}'+(' dollars' if metric=='cost' else ' tokens'))
 if metric=='tokens' and (not float(amount).is_integer()): raise ValueError('A tokens budget is a whole number of tokens')
 warn_at=_percent('warn_at',warn_at); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if id:
   old=c.execute('SELECT * FROM usage_budgets WHERE id=?',(id,)).fetchone()
   if not old: raise ValueError('Budget not found')
   c.execute('UPDATE usage_budgets SET metric=?,amount=?,warn_at=?,updated=? WHERE id=?',(metric,float(amount),warn_at,now,id))
   if old['metric']!=metric or old['amount']!=float(amount) or old['warn_at']!=warn_at: c.execute('DELETE FROM usage_budget_alerts WHERE budget=?',(id,))   # a new limit may alert again this month
  else:
   if scope not in UB_SCOPES: raise ValueError('scope must be one of: '+', '.join(UB_SCOPES))
   target=_target_ok(c,scope,target,_multi(c))
   if c.execute('SELECT 1 FROM usage_budgets WHERE scope=? AND target=?',(scope,target)).fetchone(): raise ValueError('There is already a budget for that: change it instead')
   if c.execute('SELECT count(*) FROM usage_budgets').fetchone()[0]>=UB_MAX: raise ValueError(f'At most {UB_MAX} budgets')
   id='ub_'+secrets.token_hex(6)
   c.execute('INSERT INTO usage_budgets VALUES(?,?,?,?,?,?,?,?)',(id,scope,target,metric,float(amount),warn_at,now,now))
  r=dict(c.execute('SELECT * FROM usage_budgets WHERE id=?',(id,)).fetchone())
  c.execute('COMMIT')
 _check_soon(force=True)
 return r
def usage_budget_remove(id: str):
 """Admin (portal): remove a budget."""
 with connect() as c:
  if not c.execute('DELETE FROM usage_budgets WHERE id=?',(id,)).rowcount: raise ValueError('Budget not found')
  c.execute('DELETE FROM usage_budget_alerts WHERE budget=?',(id,))
 return {'removed':id}
def _spend(c,start,end):
 """This month's cost and tokens by every budget dimension: {dim: {value: [cost, tokens]}} and the hub's whole."""
 prices=_prices(c); cache={}; out={d:{} for d in ('project','agent','key','user')}; hub=[0.0,0]
 for r in _sums(c,start,end,('project','agent','key','user')):
  cost,_un=_cost_of(r,prices,cache); t=r['input']+r['output']+r['cache_read']+r['cache_write']
  hub[0]+=cost; hub[1]+=t
  for d in out:
   s=out[d].setdefault(r[d] or '',[0.0,0]); s[0]+=cost; s[1]+=t
 return out,hub
def _level(used,amount,warn_at):
 return 'over' if used>=amount else 'warn' if used>=amount*warn_at/100 else 'ok'
def _budget_rows(c,month,start,end,multi):
 """Every budget's state this month: one entry per budget, and for 'people' one per person who spent anything (their own budget wins)."""
 spend,hub=_spend(c,start,end); out=[]
 names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM users')}
 own={r['target'] for r in c.execute("SELECT target FROM usage_budgets WHERE scope='person'")}
 projects={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
 for b in c.execute('SELECT * FROM usage_budgets ORDER BY created').fetchall():
  b=dict(b); idx=0 if b['metric']=='cost' else 1
  paused=b['scope'] in MULTI_SCOPES and not multi
  def one(who,whoname,used,person=None):
   return dict(b,who=who,name=whoname,used=round(used,4) if idx==0 else used,share=round(100*used/b['amount'],1) if b['amount'] else 0,
               level='paused' if paused else _level(used,b['amount'],b['warn_at']),**({'person':person} if person else {}))
  if b['scope']=='hub': out.append(one('','The whole hub',hub[idx]))
  elif b['scope']=='project': out.append(one(b['target'],projects.get(b['target'],'A deleted project'),spend['project'].get(b['target'],[0.0,0])[idx]))
  elif b['scope']=='agent': out.append(one(b['target'],b['target'],spend['agent'].get(b['target'],[0.0,0])[idx]))
  elif b['scope']=='key':
   exists=c.execute('SELECT 1 FROM tokens WHERE id=?',(b['target'],)).fetchone()
   out.append(one(b['target'],_key_label(c,b['target']) if exists else 'A removed key',spend['key'].get(b['target'],[0.0,0])[idx],_person_of(c,b['target'])[0] if exists else None))
  elif b['scope']=='person': out.append(one(b['target'],names.get(b['target'],'A removed person'),spend['user'].get(b['target'],[0.0,0])[idx],b['target']))
  else:
   rows=[one(u,names.get(u,'A removed person'),v[idx],u) for u,v in spend['user'].items() if u and u not in own]
   rows.sort(key=lambda x:-x['share'])
   out.append(dict(b,who='',name='Each person',people=rows,used=None,share=max([x['share'] for x in rows] or [0]),
                   level='paused' if paused else max([x['level'] for x in rows] or ['ok'],key=('ok','warn','over').index)))
 return out
def _budget_status(c,month,start,end,multi):
 cur,_s,_e=_month('',_uc_conf(c)['tz_minutes'])
 rows=_budget_rows(c,month,start,end,multi)
 return dict(month=month,current=month==cur,items=rows)
def _money(x): return f'${x:,.2f}'
def _amount(b,v): return _money(v) if b['metric']=='cost' else f'{int(v):,} tokens'
def _alert_budget(b,level):
 what={'hub':'The whole hub','project':f"Project {b['name']}",'agent':f"Agent {b['name']}",'key':b['name'],'person':b['name'],'people':b['name']}[b['scope']]
 title=('Budget used up: ' if level=='over' else f"Budget at {int(b['share'])}%: ")+what
 body=(f"{what} has used {_amount(b,b['used'])} of its {_amount(b,b['amount'])} monthly budget ({b['share']:.0f}%)." if b['scope']!='people' else
       f"{b['name']} has used {_amount(b,b['used'])} of the {_amount(b,b['amount'])} each person may use in a month ({b['share']:.0f}%).")+' Budgets never stop an agent (Status, Usage and cost).'
 return title,body
def _budget_alerts(c,now):
 """Alert once a month per budget (and person) on reaching warn_at and once on reaching the whole. Returns the alerts as (title, body, people):
 the person a budget is about gets it too, on a multi-user hub that shows people their own usage."""
 conf=_uc_conf(c); multi=_multi(c); own=multi and conf['people_see_own']=='on'
 month,start,end=_month('',conf['tz_minutes'])
 sent=[]
 for b in _budget_rows(c,month,start,end,multi):
  for x in (b['people'] if b['scope']=='people' else [b]):
   if x['level'] not in ('warn','over'): continue
   levels=('warn','over') if x['level']=='over' else ('warn',)
   had={r[0] for r in c.execute('SELECT level FROM usage_budget_alerts WHERE budget=? AND who=? AND month=?',(b['id'],x['who'],month))}
   if all(l in had for l in levels): continue
   for l in levels: c.execute('INSERT OR IGNORE INTO usage_budget_alerts VALUES(?,?,?,?,?)',(b['id'],x['who'],month,l,now))
   title,body=_alert_budget(dict(x,scope=b['scope'],name=x['name']),x['level'])
   sent.append((title,body,(x['person'],) if x.get('person') and own else ()))
 return sent

# ---- storage quotas ----
def storage_quota_set(scope: str,target: str='',bytes: int=0,mode: str='warn',warn_at: int=90,id: str=''):
 """Admin (portal): a storage quota. scope: hub (every stored file), project (target: its id; every stored version its history uses), projects
 (each project without its own quota), or on a multi-user hub person (target: their id; the file versions their keys saved) or people (each
 person without their own). bytes: the quota. mode: warn (an alert and a warning on the save) or block (a save that would add more past the
 quota is refused; deleting, pruning and saves that add nothing always pass, and the portal is never refused). warn_at: 1 to 99 %. Pass id to
 change one. Returns the quota."""
 if mode not in SQ_MODES: raise ValueError('mode must be warn or block')
 _whole('bytes',bytes,1,SQ_BYTES_MAX); warn_at=_percent('warn_at',warn_at); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if id:
   if not c.execute('UPDATE storage_quotas SET bytes=?,mode=?,warn_at=?,updated=? WHERE id=?',(bytes,mode,warn_at,now,id)).rowcount: raise ValueError('Quota not found')
   c.execute('DELETE FROM storage_alerts WHERE quota=?',(id,))
  else:
   if scope not in SQ_SCOPES: raise ValueError('scope must be one of: '+', '.join(SQ_SCOPES))
   target=_target_ok(c,scope,target,_multi(c),quota=True)
   if c.execute('SELECT 1 FROM storage_quotas WHERE scope=? AND target=?',(scope,target)).fetchone(): raise ValueError('There is already a quota for that: change it instead')
   if c.execute('SELECT count(*) FROM storage_quotas').fetchone()[0]>=SQ_MAX: raise ValueError(f'At most {SQ_MAX} quotas')
   id='sq_'+secrets.token_hex(6)
   c.execute('INSERT INTO storage_quotas VALUES(?,?,?,?,?,?,?,?)',(id,scope,target,bytes,mode,warn_at,now,now))
  r=dict(c.execute('SELECT * FROM storage_quotas WHERE id=?',(id,)).fetchone())
  c.execute('COMMIT')
 return r
def storage_quota_remove(id: str):
 """Admin (portal): remove a storage quota."""
 with connect() as c:
  if not c.execute('DELETE FROM storage_quotas WHERE id=?',(id,)).rowcount: raise ValueError('Quota not found')
  c.execute('DELETE FROM storage_alerts WHERE quota=?',(id,))
 return {'removed':id}
def _measure_project(c,pid):
 every=set()
 for (m,) in c.execute('SELECT manifest FROM checkpoints WHERE project=?',(pid,)): every.update(json.loads(m).values())
 return _drop_blobs(c,every,False)
def _measure_person(c,user):
 hashes={r[0] for r in c.execute("SELECT DISTINCT f.hash FROM file_versions f JOIN token_users t ON t.token=f.key WHERE t.user=? AND f.op!='delete' AND f.hash!=''",(user,))}
 return _drop_blobs(c,hashes,False)
def _measure(c,scope,target,now,max_age=3600):
 """Bytes a quota scope uses: the kept measure when it is younger than max_age seconds (None: any kept measure), else measured now and kept.
 Saves add what they store to the kept measures (_storage_after), so a save never measures a whole history; pruning and deleting show at the
 next measure (within the hour), and a refused save always measures afresh first."""
 r=c.execute('SELECT bytes,measured FROM storage_measure WHERE scope=? AND target=?',(scope,target)).fetchone()
 if r and (max_age is None or now-r['measured']<max_age): return r['bytes']
 if scope=='project': n=_measure_project(c,target)
 elif scope=='person': n=_measure_person(c,target)
 else: n=_file_storage(c)['file_bytes']
 c.execute('INSERT INTO storage_measure VALUES(?,?,?,?) ON CONFLICT(scope,target) DO UPDATE SET bytes=excluded.bytes,measured=excluded.measured',(scope,target,n,now))
 return n
def _quotas_for(c,project_id,user,multi):
 """The quotas a save in this project by this person meets: (quota row, scope measured, target)."""
 rows={(r['scope'],r['target']):r for r in c.execute('SELECT * FROM storage_quotas')}
 out=[]
 if ('hub','') in rows: out.append((rows[('hub','')],'hub',''))
 q=rows.get(('project',project_id)) or rows.get(('projects',''))
 if q: out.append((q,'project',project_id))
 if user and multi:
  q=rows.get(('person',user)) or rows.get(('people',''))
  if q: out.append((q,'person',user))
 return out
def _bytes_text(n):
 for unit in ('bytes','KB','MB','GB','TB'):
  if n<1000 or unit=='TB': return f'{n:,.0f} {unit}' if unit=='bytes' else f'{n:,.1f} {unit}'
  n/=1000
def _quota_what(c,scope,target):
 if scope=='hub': return 'The hub'
 if scope=='project':
  r=c.execute('SELECT name FROM projects WHERE id=?',(target,)).fetchone()
  return f"Project {r[0] if r else target}"
 r=c.execute('SELECT name FROM users WHERE id=?',(target,)).fetchone()
 return r[0] if r else 'A removed person'
def _grow(c,project_id,base_manifest,new_manifest,before=None):
 """Bytes a save adds: files it brings that its project's history does not hold yet (a file put back from an older revision adds nothing)."""
 added=set(new_manifest.values())-set(base_manifest.values())
 if not added: return 0
 added=sorted(added); had=set()
 for i in range(0,len(added),500):
  part=added[i:i+500]; marks=','.join('?'*len(part))
  sql=f'SELECT DISTINCT hash FROM file_versions WHERE project=? AND hash IN ({marks})'+('' if before is None else ' AND revision<?')
  had.update(r[0] for r in c.execute(sql,[project_id,*part]+([] if before is None else [before])))
 return sum(_sizes(c,[h for h in added if h not in had]).values())
@register_check
def _storage_check(c,project_id,base_manifest,new_manifest,holder,settings):
 """The save check: a save that adds stored bytes past a block quota is refused; past a warn quota it is warned. The portal and the hub itself
 are never limited, and a save that adds nothing always passes."""
 if not c.execute('SELECT 1 FROM storage_quotas LIMIT 1').fetchone(): return []
 key=(holder or {}).get('key') or ''
 if _admin(key): return []
 grow=_grow(c,project_id,base_manifest,new_manifest)
 if not grow: return []
 now=time.time(); warnings=[]
 for q,scope,target in _quotas_for(c,project_id,(holder or {}).get('user'),_multi(c)):
  used=_measure(c,scope,target,now,None)
  if used+grow>q['bytes'] and q['mode']=='block': used=_measure(c,scope,target,now,0)   # measured afresh before refusing: pruning frees space at once
  if used+grow<=q['bytes']: continue
  what=_quota_what(c,scope,target)
  text=(f"Storage quota: {what} uses {_bytes_text(used)} of its {_bytes_text(q['bytes'])} quota and this save adds {_bytes_text(grow)}. "
        'Delete files or prune old revisions, or ask the hub owner to raise the quota (Status, Usage and cost).')
  if q['mode']=='block': raise Refused(text,{'storage':[dict(quota=q['id'],scope=q['scope'],used=used,adds=grow,limit=q['bytes'])]})
  warnings.append(text)
 return warnings
@register_after
def _storage_after(c,project_id,revision,old_manifest,new_manifest,holder):
 """After a save: what it stored is added to the kept measures it touches (the hub, its project, the person who saved)."""
 if not c.execute('SELECT 1 FROM storage_measure LIMIT 1').fetchone(): return
 grow=_grow(c,project_id,old_manifest or {},new_manifest or {},revision)
 if not grow: return
 user=(holder or {}).get('user') or ''
 c.execute("UPDATE storage_measure SET bytes=bytes+? WHERE scope='hub' OR (scope='project' AND target=?) OR (scope='person' AND target=? AND ?!='')",(grow,project_id,user,user))
def _quota_rows(c,multi,now):
 """Every quota with what it measures: one entry per quota, and for projects and people the ones nearest their quota."""
 out=[]
 rows=c.execute('SELECT * FROM storage_quotas ORDER BY created').fetchall()
 own_projects={r['target'] for r in rows if r['scope']=='project'}; own_people={r['target'] for r in rows if r['scope']=='person'}
 for q in rows:
  q=dict(q); paused=q['scope'] in MULTI_SCOPES and not multi
  def one(scope,target):
   used=_measure(c,scope,target,now)
   return dict(scope=scope,target=target,name=_quota_what(c,scope,target),used=used,share=round(100*used/q['bytes'],1),level='paused' if paused else _level(used,q['bytes'],q['warn_at']))
  if q['scope']=='projects':
   each=[one('project',p) for (p,) in c.execute('SELECT id FROM projects') if p not in own_projects]
  elif q['scope']=='people':
   each=[] if paused else [one('person',u) for (u,) in c.execute('SELECT id FROM users WHERE disabled IS NULL') if u not in own_people]
  else:
   x=one(q['scope'],q['target'])
   out.append(dict(q,**{k:x[k] for k in ('name','used','share','level')})); continue
  each.sort(key=lambda x:-x['share'])
  out.append(dict(q,name='Each project' if q['scope']=='projects' else 'Each person',each=each,
   count=len(each),warn=sum(x['level']=='warn' for x in each),over=sum(x['level']=='over' for x in each),
   share=each[0]['share'] if each else 0,level='paused' if paused else max([x['level'] for x in each] or ['ok'],key=('ok','warn','over').index)))
 return out
def _quota_status(c,multi):
 """The quotas for a view: for projects and people the 20 nearest their quota (more counts the rest)."""
 return [dict(q,each=q['each'][:20],more=max(0,len(q['each'])-20)) if 'each' in q else q for q in _quota_rows(c,multi,time.time())]
def _storage_alerts(c,now):
 multi=_multi(c); own=multi and _uc_conf(c)['people_see_own']=='on'; sent=[]
 for q in _quota_rows(c,multi,now):
  for x in q.get('each') or [q]:
   target=x.get('target',q['target'])
   if x['level'] not in ('warn','over'):
    c.execute('DELETE FROM storage_alerts WHERE quota=? AND target=?',(q['id'],target)); continue   # back under: may alert again later
   had={r[0] for r in c.execute('SELECT level FROM storage_alerts WHERE quota=? AND target=?',(q['id'],target))}
   levels=('warn','over') if x['level']=='over' else ('warn',)
   if x['level']=='warn' and 'over' in had: c.execute("DELETE FROM storage_alerts WHERE quota=? AND target=? AND level='over'",(q['id'],target))
   if all(l in had for l in levels): continue
   for l in levels: c.execute('INSERT OR IGNORE INTO storage_alerts VALUES(?,?,?,?)',(q['id'],target,l,now))
   title=('Storage quota reached: ' if x['level']=='over' else f"Storage at {int(x['share'])}% of its quota: ")+x['name']
   body=(f"{x['name']} uses {_bytes_text(x['used'])} of its {_bytes_text(q['bytes'])} storage quota ({x['share']:.0f}%). "
         +('Saves that add more are refused until space is freed or the quota is raised.' if q['mode']=='block' and x['level']=='over' else 'Status, Usage and cost shows the quotas.'))
   person=target if own and (x.get('scope') or q['scope'])=='person' else None
   sent.append((title,body,(person,) if person else ()))
 return sent

# ---- the background tick ----
def _send(event,alerts):
 for title,body,people in alerts: notify_event(event,title,body,people=people,open='#status/usage')
def _check(now):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  try: budgets=_budget_alerts(c,now); c.execute('COMMIT')
  except Exception: c.execute('ROLLBACK'); raise
 _send('budgets',budgets)
def _check_soon(force=False):
 """After a report or a budget change: check the budgets, at most once a minute (a forced check: now)."""
 now=time.time()
 with _UC_LOCK:
  if not force and now-_UC_LAST[0]<UC_CHECK_EVERY: return
  _UC_LAST[0]=now
 try:
  with connect() as c:
   if not c.execute('SELECT 1 FROM usage_budgets LIMIT 1').fetchone(): return
  _check(now)
 except Exception: pass   # an alert must never fail the report that started it
def usage_cost_tick(now=None):
 """Every few minutes (hubweb/maintenance.py): drop reports older than keep_days, send the budget alerts and the storage quota alerts."""
 now=time.time() if now is None else now
 with connect() as c:
  keep=_uc_conf(c)['keep_days']
  c.execute(f"DELETE FROM usage_tokens WHERE at<? AND project NOT IN {HELD_PROJECTS} AND COALESCE(user,'') NOT IN {HELD_USERS}",(now-keep*UC_DAY,))   # 1.55.0: legal holds keep theirs
  c.execute('DELETE FROM usage_budget_alerts WHERE at<?',(now-400*UC_DAY,))
  budgets=bool(c.execute('SELECT 1 FROM usage_budgets LIMIT 1').fetchone()); quotas=bool(c.execute('SELECT 1 FROM storage_quotas LIMIT 1').fetchone())
 if budgets: _check(now); _UC_LAST[0]=now
 if quotas:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   try: storage=_storage_alerts(c,now); c.execute('COMMIT')
   except Exception: c.execute('ROLLBACK'); raise
  _send('storage',storage)
 return dict(budgets=budgets,quotas=quotas)

# ---- a key's and a person's own ----
def _own(c,start,end,where,args,prices):
 cache={}; out={g:{} for g in ('agent','project','model')}; total=_blank()
 names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
 for r in _sums(c,start,end,('agent','project'),where,args):
  cost,un=_cost_of(r,prices,cache); _add(total,r,cost,un)
  for g in out:
   v=r[g] or ''
   acc=out[g].setdefault(v,dict(_blank(),name=(names.get(v) or ('No project' if not v else 'A deleted project')) if g=='project' else (v or ('Unknown agent' if g=='agent' else 'Unknown model'))))
   _add(acc,r,cost,un)
 return _round(total),{g:sorted((_round(x) for x in v.values()),key=lambda x:-x['cost']) for g,v in out.items()}
def usage_mine(device_id,month: str=''):
 """Device (also the usage_mine MCP tool): this key's own tokens and cost in a month (YYYY-MM, default this month) by agent, project and model,
 and the budgets that apply to it (its own, and on a multi-user hub its person's) with this month's share."""
 if not device_id or device_id=='web': raise ValueError('usage_mine is for a client or app key')
 with connect() as c:
  conf=_uc_conf(c); multi=_multi(c)
  user=_person_of(c,device_id)[0] if multi else None
  if user and conf['people_see_own']!='on': raise Forbidden("The hub's owner does not show people their own usage.")
  label,start,end=_month(month,conf['tz_minutes'])
  total,by=_own(c,start,end,' AND key=?',(device_id,),_prices(c))
  cur,cs,ce=_month('',conf['tz_minutes'])
  budgets=[b for b in _budget_rows(c,cur,cs,ce,multi) if (b['scope']=='key' and b['target']==device_id) or (user and b['scope']=='person' and b['target']==user)]
  if user and not any(b['scope']=='person' for b in budgets):
   budgets+=[dict(p,scope='people') for b in _budget_rows(c,cur,cs,ce,multi) if b['scope']=='people' for p in b['people'] if p['who']==user]
  return dict(month=label,totals=total,**by,budgets=[{k:b[k] for k in ('scope','metric','amount','warn_at','used','share','level') if k in b} for b in budgets],
   note='Costs are list prices; budgets never stop an agent.')
def me_usage_of(user_id,month='',days=0,project=''):
 """A person's own page (hub 1.54.0): their tokens and cost in a month by agent, project and model, their budget and their storage quota. days
 (1.240.0): their own last days instead, as usage_cost with days, and with project that project's alone."""
 if project and days==0: raise ValueError('project goes with days')
 with connect() as c:
  conf=_uc_conf(c)
  if not _multi(c): return dict(shown=False,why='Usage is shown on the owner\'s portal on a one-person hub.')
  if conf['people_see_own']!='on': return dict(shown=False,why='The hub\'s owner does not show people their own usage.')
  if days!=0: return dict(shown=True,**_recent(c,days,' AND user=?',(user_id,),True,project))
  label,start,end=_month(month,conf['tz_minutes'])
  total,by=_own(c,start,end,' AND user=?',(user_id,),_prices(c))
  cur,cs,ce=_month('',conf['tz_minutes']); budget=None
  for b in _budget_rows(c,cur,cs,ce,True):
   if b['scope']=='person' and b['target']==user_id: budget=b
   if b['scope']=='people' and budget is None: budget=next((dict(p,scope='people') for p in b['people'] if p['who']==user_id),dict(b,people=None,used=0,share=0,level='ok'))
  quota=None; now=time.time()
  for q,scope,target in _quotas_for(c,'',user_id,True):
   if scope=='person':
    used=_measure(c,'person',user_id,now); quota=dict(bytes=q['bytes'],mode=q['mode'],warn_at=q['warn_at'],used=used,share=round(100*used/q['bytes'],1),level=_level(used,q['bytes'],q['warn_at']))
  first=c.execute('SELECT min(at) FROM usage_tokens WHERE user=?',(user_id,)).fetchone()[0]
  return dict(shown=True,month=label,months=_months(first,conf['tz_minutes']),totals=total,**by,
   budget=None if budget is None else {k:budget.get(k) for k in ('scope','metric','amount','warn_at','used','share','level')},storage=quota,
   note='Costs are list prices (on a subscription plan, what the same work would cost through the API). Budgets never stop an agent.')
