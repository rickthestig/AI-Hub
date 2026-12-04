"""Usage by day (hub 1.34.0): which computers, apps and people did what each day: saves (with the projects, models and agents behind them),
projects handed off and taken, quick tasks sent and taken, and skills used. The Status page shows it, and flags whoever has gone quiet or saves
far more than usual, so a stuck loop or a computer that stopped syncing shows up without reading history.

It reads what the hub already keeps (checkpoints, handoffs, prompt_handoffs, agent_status) plus skill_use_log, the one row per skill use that
hubstore/skills.py writes from 1.34.0 on (skill_usage only keeps totals). Nothing here changes data except the two flag settings in `meta`.
Days follow the viewer's clock: the portal passes its offset from UTC, so "today" is the viewer's today."""
import json, time
from hubstore.db import connect
from hubstore.holders import _key_label

USAGE_FIELDS=('saves','handoffs_sent','handoffs_taken','tasks_sent','tasks_taken','skills_used')
USAGE_DAY=86400
USAGE_DEFAULTS={'quiet_days':3,'busy_saves':100}
USAGE_LIMITS={'quiet_days':90,'busy_saves':100000}
USAGE_MAX_ROWS=USAGE_MAX_DEFAULT=100   # rows returned; `more` counts the rest

def _usage_setting(c,key):
 r=c.execute('SELECT value FROM meta WHERE key=?',('usage_'+key,)).fetchone()
 try: return int(r[0]) if r else USAGE_DEFAULTS[key]
 except ValueError: return USAGE_DEFAULTS[key]
def usage_settings(quiet_days: int | None=None,busy_saves: int | None=None):
 """Admin (portal): when Usage by day flags someone. quiet_days: seen on two days or more in the period, then nothing for this many days
 (default 3; 0 turns the flag off). busy_saves: this many saves or more on one day (default 100; 0 turns it off). Returns both."""
 with connect() as c:
  for key,value in (('quiet_days',quiet_days),('busy_saves',busy_saves)):
   if value is None: continue
   if not isinstance(value,int) or isinstance(value,bool) or not 0<=value<=USAGE_LIMITS[key]: raise ValueError(f'{key} must be a whole number from 0 to {USAGE_LIMITS[key]}')
   c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('usage_'+key,str(value)))
  return {k:_usage_setting(c,k) for k in USAGE_DEFAULTS}

def _usage_who(c,key,cache):
 """The name a key id shows under: the portal, the key's label (after its person's name on a multi-user hub), or the id of a deleted key."""
 if key not in cache: cache[key]='Web portal' if key=='web' else _key_label(c,key) if key else 'Unknown'
 return cache[key]
def usage_days(days: int=14,tz_minutes: int=0):
 """Admin (portal): what each computer, app and person did on each of the last `days` days (1 to 90, today included). tz_minutes is the
 viewer's offset from UTC in minutes (Chicago in winter: -360), so days start at the viewer's midnight. Returns {days: [YYYY-MM-DD oldest
 first], rows: [{who, totals, per_day (one {field: n} per day), projects, models, agents, first, last, flags}], totals, settings}. A row's
 flags: {kind: 'quiet', last} when it was active on two days or more and then nothing for quiet_days; {kind: 'busy', day, saves} for its
 busiest day at or over busy_saves. Fields: saves, handoffs_sent, handoffs_taken, tasks_sent, tasks_taken, skills_used."""
 if not isinstance(days,int) or isinstance(days,bool) or not 1<=days<=90: raise ValueError('days must be 1 to 90')
 if not isinstance(tz_minutes,int) or isinstance(tz_minutes,bool) or not -840<=tz_minutes<=840: raise ValueError('tz_minutes must be -840 to 840')
 now=time.time(); shift=tz_minutes*60
 start=(int((now+shift)//USAGE_DAY)-(days-1))*USAGE_DAY-shift   # the viewer's midnight, days-1 days ago, as a UTC time
 labels=[time.strftime('%Y-%m-%d',time.gmtime(start+i*USAGE_DAY+shift)) for i in range(days)]
 rows={}; names={}
 def row(who):
  if who not in rows: rows[who]=dict(who=who,per_day=[dict.fromkeys(USAGE_FIELDS,0) for _ in range(days)],projects=set(),models=set(),agents=set(),first=None,last=None)
  return rows[who]
 def add(who,at,field):
  if at is None or at<start or at>now+60: return None
  r=row(who); r['per_day'][min(days-1,int((at-start)//USAGE_DAY))][field]+=1
  r['first']=at if r['first'] is None else min(r['first'],at); r['last']=at if r['last'] is None else max(r['last'],at)
  return r
 with connect() as c:
  agents={r['session']:r['agent'] for r in c.execute('SELECT agent,session FROM agent_status')}
  for r in c.execute('SELECT project,created,metadata FROM checkpoints WHERE created>=?',(start,)):
   meta=json.loads(r['metadata'])
   auth=meta.get('auth') or ''
   who='Web portal' if auth=='web' else auth if auth and auth!='local' else str(meta.get('device') or '').strip()[:80] or 'The hub itself'
   got=add(who,r['created'],'saves')
   if not got: continue
   got['projects'].add(r['project'])
   if meta.get('model'): got['models'].add(str(meta['model'])[:60])
   if meta.get('session') in agents: got['agents'].add(agents[meta['session']])
  for table,sent,taken in (('handoffs','handoffs_sent','handoffs_taken'),('prompt_handoffs','tasks_sent','tasks_taken')):
   for r in c.execute(f'SELECT from_device,created,claimed_by,claimed FROM {table} WHERE created>=? OR claimed>=?',(start,start)):
    add(_usage_who(c,r['from_device'],names),r['created'],sent)
    if r['claimed_by']: add(_usage_who(c,r['claimed_by'],names),r['claimed'],taken)
  for r in c.execute('SELECT caller,at FROM skill_use_log WHERE at>=?',(start,)):
   add(_usage_who(c,r['caller'],names),r['at'],'skills_used')
  settings={k:_usage_setting(c,k) for k in USAGE_DEFAULTS}
 out=[]
 for r in rows.values():
  r['totals']={f:sum(d[f] for d in r['per_day']) for f in USAGE_FIELDS}
  active=[i for i,d in enumerate(r['per_day']) if any(d.values())]
  flags=[]
  quiet=settings['quiet_days']
  if quiet and len(active)>=2 and r['last'] is not None and now-r['last']>=quiet*USAGE_DAY: flags.append(dict(kind='quiet',last=r['last']))
  busy=settings['busy_saves']
  if busy:
   top=max(range(days),key=lambda i:r['per_day'][i]['saves'])
   if r['per_day'][top]['saves']>=busy: flags.append(dict(kind='busy',day=labels[top],saves=r['per_day'][top]['saves']))
  out.append(dict(r,projects=len(r['projects']),models=sorted(r['models']),agents=sorted(r['agents']),active_days=len(active),flags=flags))
 out.sort(key=lambda r:(-bool(r['flags']),-sum(r['totals'].values()),r['who'].casefold()))
 totals={f:sum(r['totals'][f] for r in out) for f in USAGE_FIELDS}
 return dict(days=labels,tz_minutes=tz_minutes,rows=out[:USAGE_MAX_ROWS],more=max(0,len(out)-USAGE_MAX_ROWS),totals=totals,settings=settings)
