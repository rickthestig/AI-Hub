"""Usage alerts (hub 1.71.0; docs/pending/usage-alerts-1.71.0.md): lines on usage that alert once when they are crossed. Hub admins set them on
the Status page (Usage and cost, Usage alerts); on a hub for more than one person, people set their own on their own page, about their own
usage alone, while the owner shows people their own usage.

Four kinds of rule:
- left:   an agent's usage left (the meters the AI Hub client reports for the board, hubstore/board.py usage_levels, or the owner types in) is
          at or under a share: settings {percent 1-99, agent ('' any), meter ('' any, or five_hour, seven_day, spend_limit, monthly, credits)}.
- amount: tokens or cost over a period, from the token reports (hubstore/usage_cost.py): settings {metric cost or tokens, amount, period day,
          week (from Monday) or month}, in the hub's months (usage_cost_settings tz_minutes).
- quiet:  a computer goes quiet: a key not seen by the hub for this many hours: settings {hours 1-720}. Only keys seen in the last 30 days
          count, so an old computer nobody uses does not alert for ever.
- busy:   a busy day: a computer or app saves (or uses tokens) this much or more today: settings {measure saves or tokens, amount, times
          (0, or 1.5 to 100: also this many times its usual day, the average of the 14 days before)}.
Scopes: hub (every computer and app, or the whole hub's spending), project, agent (amount only), key (one computer or app), and on a
multi-user hub person (that person's keys or spending) and people (amount only: each person, on their own). A person's own rule is always
about themselves (scope person, target them) or one of their own keys (scope key).

One alert per crossing: a rule keeps one state row per thing it is crossed for (usage_alert_state); while the line stays crossed nothing is sent
again, and when it is no longer crossed (usage back above the line, the meter reset, the computer seen again, a new day, week or month) the
row goes, so the next crossing alerts again. A changed rule starts over. Checked within a minute of a token report and every few minutes in the
maintenance loop (usage_alerts_tick).

Where an alert goes: an admin's rule sends the 'usage' alert to the owner's alert destinations (hubstore/notify.py; phones, computers, Slack,
Teams, Discord), the 'usage' webhook category (usage.alert, hubstore/webhooks.py) and, on a multi-user hub that shows people their own usage,
the person it is about too. A person's own rule goes only to that person's own destinations (never the owner's, never a webhook). Every alert
is also kept on the hub for 90 days (usage_alert_log) and shown with the rules. New tables only: usage_alert_rules, usage_alert_state,
usage_alert_log; the once-only meta row notify_usage_alerts."""
import json, secrets, threading, time
from hubstore.db import connect
from hubstore.board import METERS, _levels
from hubstore.holders import _key_label, _person_of
from hubstore.lookups import _key_person, _pc_clients
from hubstore.notify_send import notify_event
from hubstore.policy import Forbidden
from hubstore.prompt_handoffs import _target_label
from hubstore.settings import NAME_RE
from hubstore.teamwork import hub_mode
from hubstore.usage_cost import UB_AMOUNT_MAX, UC_REPORTED, _cost_of, _month, _money, _prices, _sums, _uc_conf
from hubstore.webhooks import _wh_wanted

UA_KINDS=('left','amount','quiet','busy')
UA_KIND_WORDS=dict(left='Usage left is low',amount='Tokens or cost over an amount',quiet='A computer goes quiet',busy='A busy day')
UA_SCOPES=dict(left=('hub','key','person'),amount=('hub','project','agent','key','person','people'),quiet=('hub','key','person'),busy=('hub','key','person'))
UA_MULTI=('person','people')        # a hub for more than one person only
UA_PERIODS=('day','week','month')
UA_THIS=dict(day='today',week='this week',month='this month')
UA_METER_WORDS=dict(five_hour='5-hour limit',seven_day='7-day limit',spend_limit='spend limit',monthly='monthly limit',credits='credits')
UA_METRICS=('cost','tokens')
UA_MEASURES=('saves','tokens')
UA_MAX=200; UA_PERSON_MAX=20        # rules on the hub, and of one person
UA_DAY=86400
UA_SEEN_DAYS=30                     # quiet: keys seen this recently
UA_USUAL_DAYS=14                    # busy: the days its usual day is the average of
UA_LOG_DAYS=90; UA_LOG_MAX=2000     # alerts kept
UA_RECENT=50                        # alerts shown
UA_CHECK_EVERY=60                   # seconds between checks a report may start
_UA_LAST=[0.0]; _UA_LOCK=threading.Lock()

with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS usage_alert_rules(id TEXT PRIMARY KEY,owner TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,scope TEXT NOT NULL,
  target TEXT NOT NULL DEFAULT '',settings TEXT NOT NULL DEFAULT '{}',enabled INTEGER NOT NULL DEFAULT 1,created REAL NOT NULL,updated REAL NOT NULL)''')
 c.execute('CREATE INDEX IF NOT EXISTS usage_alert_rules_owner ON usage_alert_rules(owner)')
 c.execute('CREATE TABLE IF NOT EXISTS usage_alert_state(rule TEXT NOT NULL,who TEXT NOT NULL,mark TEXT NOT NULL DEFAULT \'\',at REAL NOT NULL,PRIMARY KEY(rule,who))')
 c.execute('''CREATE TABLE IF NOT EXISTS usage_alert_log(id INTEGER PRIMARY KEY,rule TEXT NOT NULL,owner TEXT NOT NULL DEFAULT '',person TEXT NOT NULL DEFAULT '',
  at REAL NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL)''')
 c.execute('CREATE INDEX IF NOT EXISTS usage_alert_log_at ON usage_alert_log(at)')
 c.execute('BEGIN IMMEDIATE')
 # Once: the 'usage' alert reaches every alert destination made before it, the owner's and people's own (as usage_cost.py did for budgets).
 # A rule exists only when someone makes one, so nobody gets it before they ask.
 if not c.execute("SELECT 1 FROM meta WHERE key='notify_usage_alerts'").fetchone():
  for _t in ('notify_targets','notify_person_targets'):
   for r in c.execute(f'SELECT id,events FROM {_t}').fetchall():
    try: had=json.loads(r['events'])
    except ValueError: continue
    if isinstance(had,list) and 'usage' not in had: c.execute(f'UPDATE {_t} SET events=? WHERE id=?',(json.dumps(had+['usage']),r['id']))
  c.execute("INSERT INTO meta(key,value) VALUES('notify_usage_alerts','[\"usage\"]')")
 c.execute('COMMIT')

# ---- checking a rule ----
def _number(name,v,low,high,whole=False):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not low<=v<=high or (whole and not float(v).is_integer()):
  raise ValueError(f'{name} must be {"a whole number" if whole else "a number"} from {low:,} to {high:,}')
 return int(v) if whole else float(v)
def _settings(kind,s):
 """The settings of a kind, checked and with nothing else in them."""
 s=s if s is not None else {}
 if not isinstance(s,dict): raise ValueError('settings must be an object')
 allowed=dict(left={'percent','agent','meter'},amount={'metric','amount','period'},quiet={'hours'},busy={'measure','amount','times'})[kind]
 extra=set(s)-allowed
 if extra: raise ValueError(f'Unknown setting for a {kind} alert: {sorted(extra)[0]} (it takes {", ".join(sorted(allowed))})')
 if kind=='left':
  agent=s.get('agent') or ''; meter=s.get('meter') or ''
  if agent and (not isinstance(agent,str) or not NAME_RE.fullmatch(agent)): raise ValueError('agent: a short name such as claude, or empty for any agent')
  if meter and meter not in METERS: raise ValueError('meter: one of '+', '.join(METERS)+', or empty for any')
  return dict(percent=_number('percent',s.get('percent',10),1,99,True),agent=agent,meter=meter)
 if kind=='amount':
  metric=s.get('metric','cost')
  if metric not in UA_METRICS: raise ValueError('metric must be cost or tokens')
  period=s.get('period','day')
  if period not in UA_PERIODS: raise ValueError('period must be day, week or month')
  amount=s.get('amount')
  if isinstance(amount,bool) or not isinstance(amount,(int,float)) or not 0<amount<=UB_AMOUNT_MAX[metric]:
   raise ValueError(f'amount must be more than 0 and at most {UB_AMOUNT_MAX[metric]:,.0f}'+(' dollars' if metric=='cost' else ' tokens'))
  if metric=='tokens' and not float(amount).is_integer(): raise ValueError('An amount of tokens is a whole number')
  return dict(metric=metric,amount=float(amount) if metric=='cost' else int(amount),period=period)
 if kind=='quiet': return dict(hours=_number('hours',s.get('hours',24),1,720,True))
 measure=s.get('measure','saves')
 if measure not in UA_MEASURES: raise ValueError('measure must be saves or tokens')
 times=s.get('times') or 0
 if times: times=_number('times',times,1.5,100)
 return dict(measure=measure,amount=_number('amount',s.get('amount'),1,10**12,True) if s.get('amount') is not None else _need('amount'),times=times)
def _need(name): raise ValueError(f'{name} is required')
def _multi(c): return hub_mode(c)=='multi'
def _people_see_own(c): return _multi(c) and _uc_conf(c)['people_see_own']=='on'
def _target(c,kind,scope,target,owner):
 """The checked target of a rule. A person's own rule: about them (person) or one of their own keys (key)."""
 if scope not in UA_SCOPES[kind]: raise ValueError(f'A {kind} alert is for: '+', '.join(UA_SCOPES[kind]))
 if scope in UA_MULTI and not _multi(c): raise ValueError(f'A {scope} alert is for a hub with several people: switch the hub to several people first (Settings, Teamwork, Hub mode)')
 if owner:
  if scope=='person': return owner
  if scope!='key': raise Forbidden('Your own alerts are about your own usage: all of it, or one of your keys')
  if not isinstance(target,str) or _key_person(c,target)!=owner: raise Forbidden('That key is not one of yours')
  return target
 if scope in ('hub','people'):
  if target: raise ValueError(f'A {scope} alert has no target')
  return ''
 if not isinstance(target,str) or not target.strip(): raise ValueError('target is required: '+dict(project='a project id',agent='an agent name',key='a key id',person='a person id')[scope])
 target=target.strip()
 if scope=='project' and not c.execute('SELECT 1 FROM projects WHERE id=?',(target,)).fetchone(): raise ValueError('Project not found')
 if scope=='key' and not c.execute('SELECT 1 FROM tokens WHERE id=?',(target,)).fetchone(): raise ValueError('Key not found')
 if scope=='person' and not c.execute('SELECT 1 FROM users WHERE id=?',(target,)).fetchone(): raise ValueError('Person not found')
 if scope=='agent' and not NAME_RE.fullmatch(target): raise ValueError('target: an agent name such as claude')
 return target

# ---- naming ----
def _amount_text(metric,v):
 if metric!='cost': return f'{int(v):,} tokens'
 return _money(v) if v>=0.01 or not v else f'${v:.4f}'.rstrip('0')   # a line under a cent keeps its digits
def _whose(c,scope,target,kind):
 if scope=='hub': return {'amount':'the whole hub','left':'every computer and app','quiet':'every computer','busy':'every computer and app'}[kind]
 if scope=='people': return 'each person'
 if scope=='project':
  r=c.execute('SELECT name FROM projects WHERE id=?',(target,)).fetchone(); return 'project '+(r[0] if r else 'a deleted project')
 if scope=='agent': return 'agent '+target
 if scope=='key': return _key_label(c,target) if c.execute('SELECT 1 FROM tokens WHERE id=?',(target,)).fetchone() else 'a removed key'
 r=c.execute('SELECT name FROM users WHERE id=?',(target,)).fetchone()
 name=r[0] if r else 'a removed person'
 return name+("'s computers and apps" if kind!='amount' else '')
def _describe(c,r,s):
 who=_whose(c,r['scope'],r['target'],r['kind'])
 if r['kind']=='left':
  what=(s['agent'] or 'any agent')+', '+(UA_METER_WORDS[s['meter']] if s['meter'] else 'any limit')
  return f"Usage left at or under {s['percent']}% ({what}) on {who}"
 if r['kind']=='amount': return f"Over {_amount_text(s['metric'],s['amount'])} in a {s['period']} for {who}"
 if r['kind']=='quiet': return f"Quiet for {s['hours']} hour{'s' if s['hours']!=1 else ''}: {who}"
 more=f" ({s['times']:g} times its usual day)" if s['times'] else ''
 return f"A busy day: {s['amount']:,} {s['measure'] if s['amount']!=1 else s['measure'][:-1]} or more{more} on {who}"
def _paused(c,r,multi,own):
 """Why a rule is not checked now, or ''."""
 if r['owner']:
  u=c.execute('SELECT disabled FROM users WHERE id=?',(r['owner'],)).fetchone()
  if not u or u['disabled']: return 'Its person is turned off or gone'
  if not multi: return 'Waits until the hub has several people again'
  if not own: return "Waits while the hub's owner does not show people their own usage"
 if r['scope'] in UA_MULTI and not multi: return 'Waits until the hub has several people again'
 if not r['enabled']: return 'Turned off'
 return ''
def _view(c,r,multi,own,names,full=True):
 s=json.loads(r['settings'])
 out=dict(id=r['id'],kind=r['kind'],kind_label=UA_KIND_WORDS[r['kind']],scope=r['scope'],target=r['target'],settings=s,name=_describe(c,r,s),
  enabled=bool(r['enabled']),paused=_paused(c,r,multi,own),created=r['created'],updated=r['updated'])
 crossed=c.execute('SELECT who,at FROM usage_alert_state WHERE rule=? ORDER BY at DESC',(r['id'],)).fetchall()
 out['crossed']=len(crossed)
 if r['owner']: out['owner']=dict(id=r['owner'],name=names.get(r['owner'],'A removed person'))
 if full: out['crossed_since']=crossed[0]['at'] if crossed else None
 return out

# ---- what each rule sees now ----
def _local_day(now,tz):
 """The start of today (the hub's months' midnight) as a UTC time, and its label."""
 start=(int((now+tz*60)//UA_DAY))*UA_DAY-tz*60
 return start,time.strftime('%Y-%m-%d',time.gmtime(start+tz*60))
def _period(period,now,tz):
 """(start, label) of the day, week (from Monday) or month that now is in."""
 day,label=_local_day(now,tz)
 if period=='day': return day,label
 if period=='week':
  start=day-time.gmtime(now+tz*60).tm_wday*UA_DAY
  return start,'week of '+time.strftime('%Y-%m-%d',time.gmtime(start+tz*60))
 label,start,_end=_month('',tz)
 return start,label
class _Seen:
 """What one check reads, read once however many rules need it."""
 def __init__(self,c,now):
  self.c=c; self.now=now; self.tz=_uc_conf(c)['tz_minutes']; self._spend={}; self._levels=None; self._saves={}; self._owners={}; self._labels=None
 def spend(self,start):
  """{dim: {value: [cost, tokens]}} and the whole [cost, tokens] from start to now."""
  if start not in self._spend:
   prices=_prices(self.c); cache={}; out={d:{} for d in ('project','agent','key','user')}; whole=[0.0,0]
   for r in _sums(self.c,start,self.now+60,('project','agent','key','user')):
    cost,_un=_cost_of(r,prices,cache); t=r['input']+r['output']+r['cache_read']+r['cache_write']
    whole[0]+=cost; whole[1]+=t
    for d in out:
     v=out[d].setdefault(r[d] or '',[0.0,0]); v[0]+=cost; v[1]+=t
   self._spend[start]=(out,whole)
  return self._spend[start]
 def levels(self):
  if self._levels is None: self._levels=_levels(self.c,self.now)
  return self._levels
 def person(self,key):
  """The person (user id) a key or computer belongs to, or ''."""
  if key not in self._owners:
   if key.startswith('pc-'): self._owners[key]=next((p for p in (_person_of(self.c,r['id'])[0] for r in _pc_clients(self.c,key)) if p),'') or ''
   else: self._owners[key]=_person_of(self.c,key)[0] or ''
  return self._owners[key]
 def labels(self):
  """{label as history names it: key id} of every key (busy saves count by the name a save was made under)."""
  if self._labels is None: self._labels={_key_label(self.c,r['id']):r['id'] for r in self.c.execute('SELECT id FROM tokens')}
  return self._labels
 def saves(self,start,end):
  """{key id: saves} between start and end."""
  if (start,end) not in self._saves:
   out={}; labels=self.labels()
   for r in self.c.execute('SELECT metadata FROM checkpoints WHERE created>=? AND created<?',(start,end)):
    try: auth=json.loads(r['metadata']).get('auth') or ''
    except (ValueError,AttributeError): continue
    key=labels.get(auth)
    if key: out[key]=out.get(key,0)+1
   self._saves[(start,end)]=out
  return self._saves[(start,end)]
def _keys_of(c,scope,target,seen,computers=False):
 """The keys a rule is about: every key, one key, or a person's keys (computers: only keys bound to a computer, unless it names one key)."""
 rows=c.execute('SELECT id,fingerprint,last_seen FROM tokens').fetchall()
 out=[]
 for r in rows:
  if scope=='key' and r['id']!=target: continue
  if scope!='key' and computers and not r['fingerprint']: continue
  if scope=='person' and seen.person(r['id'])!=target: continue
  out.append(r)
 return out
def _hits(c,r,s,seen):
 """{who: (mark, person, title, body, data)} of what this rule is crossed for now."""
 now=seen.now; kind=r['kind']; scope=r['scope']; target=r['target']; out={}
 if kind=='amount':
  start,label=_period(s['period'],now,seen.tz); spend,whole=seen.spend(start); idx=0 if s['metric']=='cost' else 1
  if scope=='hub': items=[('','',whole[idx],'The whole hub')]
  elif scope=='people':
   names={u['id']:u['name'] for u in c.execute('SELECT id,name FROM users')}
   items=[(u,u,v[idx],names.get(u,'A removed person')) for u,v in spend['user'].items() if u]
  else:
   dim=dict(project='project',agent='agent',key='key',person='user')[scope]
   items=[('',target if scope=='person' else seen.person(target) if scope=='key' else '',spend[dim].get(target,[0.0,0])[idx],_whose(c,scope,target,kind))]
  for who,person,used,name in items:
   if used<s['amount']: continue
   name=name[:1].upper()+name[1:]
   title=f'Over {_amount_text(s["metric"],s["amount"])} {UA_THIS[s["period"]]}: {name}'
   body=f'{name} has used {_amount_text(s["metric"],used)} {UA_THIS[s["period"]]} ({label}), past the {_amount_text(s["metric"],s["amount"])} alert line.'
   out[who]=(label,person,title,body,dict(metric=s['metric'],used=round(used,4) if idx==0 else used,amount=s['amount'],period=s['period'],period_label=label))
 elif kind=='left':
  for (tgt,agent),meters in seen.levels().items():
   if s['agent'] and agent!=s['agent']: continue
   if scope=='key' and tgt!=target and not (tgt.startswith('pc-') and any(x['id']==target for x in _pc_clients(c,tgt))): continue
   if scope=='person' and seen.person(tgt)!=target: continue
   for remaining,resets,_at,meter,_src in meters:
    if s['meter'] and meter!=s['meter']: continue
    if remaining>s['percent']: continue
    name=_target_label(c,tgt); what=(agent or 'An agent')+' on '+name
    title=f'Usage low: {agent or "an agent"} on {name} has {remaining:g}% left'
    body=f"{what} has {remaining:g}% of its {UA_METER_WORDS.get(meter,meter)} left (the alert line is {s['percent']}%)."+(f" It resets {time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(resets))}." if resets else '')
    out[f'{tgt}|{agent}|{meter}']=('',seen.person(tgt),title,body,dict(agent=agent,meter=meter,left=remaining,percent=s['percent'],resets=resets,computer=name))
 elif kind=='quiet':
  for k in _keys_of(c,scope,target,seen,computers=True):
   last=k['last_seen']
   if not last or last<now-UA_SEEN_DAYS*UA_DAY or now-last<s['hours']*3600: continue
   name=_key_label(c,k['id']); hours=int((now-last)//3600)
   title=f'Gone quiet: {name}'
   body=f"{name} has not been in touch with the hub for {hours} hour{'s' if hours!=1 else ''} (the alert line is {s['hours']} hour{'s' if s['hours']!=1 else ''}). Last seen {time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(last))}."
   out[k['id']]=('',seen.person(k['id']),title,body,dict(last_seen=last,hours=s['hours']))
 else:
  start,label=_local_day(now,seen.tz)
  if s['measure']=='saves': today=seen.saves(start,now+60); before=seen.saves(start-UA_USUAL_DAYS*UA_DAY,start) if s['times'] else {}
  else:
   today={k:v[1] for k,v in seen.spend(start)[0]['key'].items()}
   before={}
   if s['times']:
    a=seen.spend(start-UA_USUAL_DAYS*UA_DAY)[0]['key']
    before={k:v[1]-today.get(k,0) for k,v in a.items()}
  for k in _keys_of(c,scope,target,seen):
   n=today.get(k['id'],0)
   if n<s['amount']: continue
   usual=before.get(k['id'],0)/UA_USUAL_DAYS
   if s['times'] and usual and n<s['times']*usual: continue
   name=_key_label(c,k['id']); unit=s['measure'] if n!=1 else s['measure'][:-1]
   title=f'Busy day: {name}'
   body=f'{name} has {n:,} {unit} today ({label})'+(f', about {n/usual:.1f} times its usual {usual:,.0f} a day' if usual else '')+f'. The alert line is {s["amount"]:,}'+(f' and {s["times"]:g} times its usual day.' if s['times'] else '.')
   out[k['id']]=(label,seen.person(k['id']),title,body,dict(measure=s['measure'],today=n,usual=round(usual,1),amount=s['amount'],times=s['times'],day=label))
 return out

# ---- the check ----
def _check(now):
 """Look at every rule that is on, keep the state, and return the alerts to send: [(rule row, settings, person, title, body, data)]."""
 sent=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  try:
   multi=_multi(c); own=_people_see_own(c); seen=_Seen(c,now)
   for r in c.execute('SELECT * FROM usage_alert_rules ORDER BY created').fetchall():
    if _paused(c,r,multi,own): continue
    s=json.loads(r['settings'])
    hits=_hits(c,r,s,seen)
    state={x['who']:x['mark'] for x in c.execute('SELECT who,mark FROM usage_alert_state WHERE rule=?',(r['id'],))}
    for who,mark in state.items():
     if who not in hits or hits[who][0]!=mark: c.execute('DELETE FROM usage_alert_state WHERE rule=? AND who=?',(r['id'],who))   # no longer crossed: armed again
    for who,(mark,person,title,body,data) in hits.items():
     if state.get(who)==mark: continue
     c.execute('INSERT INTO usage_alert_state(rule,who,mark,at) VALUES(?,?,?,?) ON CONFLICT(rule,who) DO UPDATE SET mark=excluded.mark,at=excluded.at',(r['id'],who,mark,now))
     c.execute('INSERT INTO usage_alert_log(rule,owner,person,at,title,body) VALUES(?,?,?,?,?,?)',(r['id'],r['owner'],person or '',now,title,body))
     sent.append((dict(r),s,person,title,body,data))
   c.execute('COMMIT')
  except Exception: c.execute('ROLLBACK'); raise
 return sent
def _deliver(alerts,now):
 """Send each alert: an admin's rule to the owner's destinations, the person it is about (when people see their own usage) and the 'usage'
 webhooks; a person's own rule to that person's own destinations alone."""
 if not alerts: return
 with connect() as c:
  own=_people_see_own(c); hooks='usage' in _wh_wanted(c)
  names={u['id']:u['name'] for u in c.execute('SELECT id,name FROM users')}
  events=[]
  for r,s,person,title,body,data in alerts:
   if r['owner']: continue
   d=dict(data,rule=r['id'],kind=r['kind'],scope=r['scope'],title=title,name=_describe(c,r,s))
   if r['scope']=='project': d['project']=r['target']
   if person: d['by']={'person':names.get(person,'A removed person')}
   events.append(('usage.alert',r['target'] if r['scope']=='project' else '',d))
  if hooks and events:
   c.execute('BEGIN IMMEDIATE')
   for t,project,d in events: c.execute('INSERT INTO webhook_events(at,type,project,data) VALUES(?,?,?,?)',(now,t,project,json.dumps(d,sort_keys=True,ensure_ascii=False,default=str)))
   c.execute('COMMIT')
 for r,_s,person,title,body,_d in alerts:
  if r['owner']: notify_event('usage',title,body,people=(r['owner'],),only_people=True,open='#settings/usage')
  else: notify_event('usage',title,body,people=(person,) if person and own else (),open='#settings/usage')
def _tidy(now):
 with connect() as c:
  c.execute('DELETE FROM usage_alert_log WHERE at<?',(now-UA_LOG_DAYS*UA_DAY,))
  top=c.execute('SELECT coalesce(max(id),0) FROM usage_alert_log').fetchone()[0]
  c.execute('DELETE FROM usage_alert_log WHERE id<=?',(top-UA_LOG_MAX,))
  c.execute('DELETE FROM usage_alert_state WHERE rule NOT IN (SELECT id FROM usage_alert_rules)')
def usage_alerts_tick(now=None):
 """Every few minutes (hubweb/maintenance.py): check the rules, send what crossed its line and forget alerts older than 90 days. Returns how
 many alerts were sent."""
 now=time.time() if now is None else now
 with connect() as c: any_rule=c.execute('SELECT 1 FROM usage_alert_rules LIMIT 1').fetchone()
 _tidy(now)
 if not any_rule: return 0
 alerts=_check(now); _UA_LAST[0]=now
 _deliver(alerts,now)
 return len(alerts)
def _soon(force=False):
 """After a token report or a rule change: check, at most once a minute (a forced check: now). Never raises."""
 now=time.time()
 with _UA_LOCK:
  if not force and now-_UA_LAST[0]<UA_CHECK_EVERY: return
  _UA_LAST[0]=now
 try:
  with connect() as c:
   if not c.execute('SELECT 1 FROM usage_alert_rules LIMIT 1').fetchone(): return
  _deliver(_check(now),now)
 except Exception: pass   # an alert must never fail the report that started it
UC_REPORTED.append(_soon)

# ---- the rules: admins ----
def _choices(multi):
 return dict(kinds=[dict(id=k,label=UA_KIND_WORDS[k],scopes=[x for x in UA_SCOPES[k] if multi or x not in UA_MULTI]) for k in UA_KINDS],
  periods=list(UA_PERIODS),metrics=list(UA_METRICS),measures=list(UA_MEASURES),meters=list(METERS))
def _recent(c,where,args):
 return [dict(id=x['id'],rule=x['rule'],at=x['at'],title=x['title'],body=x['body'],mine=bool(x['owner'])) for x in
  c.execute(f'SELECT * FROM usage_alert_log WHERE {where} ORDER BY id DESC LIMIT ?',(*args,UA_RECENT))]
def usage_alerts():
 """Admin (portal): every usage alert rule (an admin's, and on a multi-user hub people's own, marked with their owner) with whether it is
 crossed now and why it waits when it does; the latest alerts (admins' rules only: people's own alerts are theirs); and the choices for a
 new rule. Rules: id, kind, scope, target, settings, name (in words), enabled, paused (why it is not checked now, or ''), crossed (how many
 things it is crossed for now)."""
 with connect() as c:
  multi=_multi(c); own=_people_see_own(c)
  names={u['id']:u['name'] for u in c.execute('SELECT id,name FROM users')}
  rules=[_view(c,r,multi,own,names) for r in c.execute('SELECT * FROM usage_alert_rules ORDER BY owner,created')]
  return dict(mode='multi' if multi else 'single',rules=rules,recent=_recent(c,"owner=''",()),people_see_own=own,**_choices(multi),
   note='Each rule alerts once when its line is crossed, and again only after it was clear (Alerts: the usage event).')
def _save(owner,kind,scope,target,settings,enabled,id):
 if kind not in UA_KINDS: raise ValueError('kind must be one of: '+', '.join(UA_KINDS))
 s=_settings(kind,settings)
 if not isinstance(enabled,bool): raise ValueError('enabled must be true or false')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if id:
   old=c.execute('SELECT * FROM usage_alert_rules WHERE id=?',(id,)).fetchone()
   if not old or old['owner']!=owner: raise ValueError('Usage alert not found')
   if kind!=old['kind']: raise ValueError('A rule keeps its kind: make a new one instead')
   target=_target(c,kind,scope,target,owner)
   c.execute('UPDATE usage_alert_rules SET scope=?,target=?,settings=?,enabled=?,updated=? WHERE id=?',(scope,target,json.dumps(s),int(enabled),now,id))
   c.execute('DELETE FROM usage_alert_state WHERE rule=?',(id,))   # a changed line starts over
  else:
   target=_target(c,kind,scope,target,owner)
   if owner and c.execute('SELECT count(*) FROM usage_alert_rules WHERE owner=?',(owner,)).fetchone()[0]>=UA_PERSON_MAX: raise ValueError(f'At most {UA_PERSON_MAX} usage alerts of your own')
   if c.execute('SELECT count(*) FROM usage_alert_rules').fetchone()[0]>=UA_MAX: raise ValueError(f'At most {UA_MAX} usage alerts on the hub')
   id='ua_'+secrets.token_hex(6)
   c.execute('INSERT INTO usage_alert_rules(id,owner,kind,scope,target,settings,enabled,created,updated) VALUES(?,?,?,?,?,?,?,?,?)',(id,owner,kind,scope,target,json.dumps(s),int(enabled),now,now))
  c.execute('COMMIT')
 _soon(force=True)   # a line that is already crossed alerts now
 with connect() as c:
  r=c.execute('SELECT * FROM usage_alert_rules WHERE id=?',(id,)).fetchone()
  names={u['id']:u['name'] for u in c.execute('SELECT id,name FROM users')}
  return _view(c,r,_multi(c),_people_see_own(c),names)
def usage_alert_set(kind: str,scope: str='hub',target: str='',settings: dict | None=None,enabled: bool=True,id: str=''):
 """Admin (portal): make a usage alert, or change one (id; its kind stays). kind: left (settings {percent, agent, meter}), amount ({metric
 cost or tokens, amount, period day, week or month}), quiet ({hours}) or busy ({measure saves or tokens, amount, times}). scope: hub,
 project (amount; target: its id), agent (amount; target: its name), key (target: the key id), and on a multi-user hub person (target: their
 id) or people (amount: each person). A change starts the rule over, so it may alert again at once. Returns the rule."""
 return _save('',kind,scope,target,settings,enabled,id)
def usage_alert_remove(id: str):
 """Admin (portal): remove a usage alert rule (an admin's, or a person's own). Its sent alerts stay in the list until they age out."""
 with connect() as c:
  if not c.execute('DELETE FROM usage_alert_rules WHERE id=?',(id,)).rowcount: raise ValueError('Usage alert not found')
  c.execute('DELETE FROM usage_alert_state WHERE rule=?',(id,))
 return {'removed':id}

# ---- a person's own (their own page; hubweb/sso_ops.py) ----
def _me_user(c,key):
 user=_key_person(c,key) if isinstance(key,str) and key and key!='web' else ''
 if not user: raise Forbidden('Your own usage alerts are for people signed in on their own page')
 r=c.execute('SELECT disabled FROM users WHERE id=?',(user,)).fetchone()
 if not r or r['disabled']: raise Forbidden('Your account is turned off on this hub')
 return user
def _me_may(c,user):
 if not _multi(c): raise Forbidden("Usage is shown on the owner's portal on a one-person hub.")
 if _uc_conf(c)['people_see_own']!='on': raise Forbidden("The hub's owner does not show people their own usage.")
def me_usage_alerts_of(key):
 """A person's own page: their own usage alert rules, the alerts about them (their own rules', and admins' rules about them while the
 owner shows people their own usage), their keys for a rule about one of them, and the choices."""
 with connect() as c:
  user=_me_user(c,key); multi=_multi(c); own=_people_see_own(c)
  if not own: return dict(shown=False,why="Usage is shown on the owner's portal on a one-person hub." if not multi else "The hub's owner does not show people their own usage.")
  names={u['id']:u['name'] for u in c.execute('SELECT id,name FROM users')}
  rules=[_view(c,r,multi,own,names) for r in c.execute('SELECT * FROM usage_alert_rules WHERE owner=? ORDER BY created',(user,))]
  for r in rules: r.pop('owner',None)
  keys=[dict(id=r['token'],label=r['label']) for r in c.execute('SELECT t.token,k.label FROM token_users t JOIN tokens k ON k.id=t.token WHERE t.user=? ORDER BY k.label',(user,)) if not r['token'].startswith('ps_')]   # never their portal sign-in
  ch=_choices(True)
  for k in ch['kinds']: k['scopes']=['person','key']
  return dict(shown=True,rules=rules,recent=_recent(c,'owner=? OR person=?',(user,user)),keys=keys,max=UA_PERSON_MAX,**ch,
   note='Your own alerts go to your own alert destinations (Your alerts, the usage event) and are listed here. Each alerts once when its line is crossed.')
def me_usage_alert_set_of(key,kind,scope='person',target='',settings=None,enabled=True,id=''):
 """A person's own usage alert: scope person (all their own usage) or key (target: one of their own keys)."""
 with connect() as c:
  user=_me_user(c,key); _me_may(c,user)
 if scope not in ('person','key'): raise Forbidden('Your own alerts are about your own usage: all of it, or one of your keys')
 return _save(user,kind,scope,target,settings,enabled,id)
def me_usage_alert_remove_of(key,id):
 """Remove one of a person's own usage alerts."""
 with connect() as c:
  user=_me_user(c,key)
  if not c.execute('DELETE FROM usage_alert_rules WHERE id=? AND owner=?',(id,user)).rowcount: raise ValueError('Usage alert not found')
  c.execute('DELETE FROM usage_alert_state WHERE rule=?',(id,))
 return {'removed':id}
