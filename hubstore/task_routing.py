"""Task routing: send a quick task (a prompt handoff) to "auto" and the hub picks the key that takes it.

The hub picks among the keys that listen for tasks (their AI Hub client polled within online_minutes), carry the tags the task needs, have the
agent it asks for (as their client reports its agents), still have usage left for it (usage_reports, which the model switch, the agent that
picks up after it (usage_limit_hit) and the board write when an agent runs out; hub 1.81.0: on a hub for one person an agent out of usage counts
as out on every computer, on a hub for more than one person on all of that person's computers, unless usage_per_computer is on) and are not busy (open tasks under max_open). The owner sets the rest in the portal (task_inbox.py): hub-wide options, each key's mode,
tags, priority and load, and ordered rules (first match wins) that prefer or limit keys by the task's words, sender, agent or tags, set the agent,
or hold the task for the owner to assign. Nothing is tied to particular computers: with no rules, any listening computer may take one.

A task nobody can take now waits in the task inbox and is routed when someone suitable listens. One its key declines, or cannot do because every
agent there is out of usage, goes on to the next key; one nobody takes within reroute_minutes, or whose key stops listening, is offered elsewhere.
Routed tasks stay ordinary prompt handoffs (to_device 'route', routed_to the chosen key), so clients from aihub-1.15 take them unchanged, and
a release without this module only lets them expire. Defaults keep today's behaviour: only tasks sent to "auto" are routed.
"""
import json, logging, sqlite3, time
from hubstore.ask_files import OLD_CLIENT, files_for, files_key
from hubstore.db import connect
from hubstore.agent_catalog import _catalog
from hubstore.formats import _pc
from hubstore.inbox import _inbox_allows
from hubstore.lookups import _client, _label, _multi_user
from hubstore.prompt_handoffs import ROUTE, _is_connector, _target_label
from hubstore.settings import HANDOFF_DAYS

# name: (default, (lowest, highest) for numbers)
OPTIONS={'enabled':(True,None),'route_anyone':(False,None),'apps':(False,None),'usage_everywhere':(False,None),'usage_per_computer':(False,None),'prefer_success':(False,None),
 'online_minutes':(5,(1,1440)),'reroute_minutes':(10,(1,10080)),'max_open':(2,(0,50)),'usage_hours':(5,(1,168))}
MAX_TRIES=10; SEEN_EVERY=30; PASS_EVERY=10; NOTE_REASONS=3
EXPIRED,LIMITED,OFF,APP,SENDER='its key has expired','its key is limited to granted projects','routing is off there','apps are not routed to','it sent the task'
TRIED,QUIET_KEY,BUSY,NOT_LISTED='it passed on this task','not listening for tasks','busy','not in the rule\'s list'
CLOSED='its inbox does not take work from this sender'
UNSHOWN=(EXPIRED,LIMITED,OFF,APP,SENDER,CLOSED)  # left out of a waiting task's note unless nothing else explains it
TELLING=(OLD_CLIENT,BUSY,'out of usage','has no ','lacks the tag',QUIET_KEY,TRIED,NOT_LISTED)  # a waiting task's note names these first: the keys that came closest
_SEEN={}; _PASS=[0.0]  # per server process: when each key's listening was last written, and when the last routing pass ran
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS routing_receivers(device TEXT PRIMARY KEY REFERENCES tokens(id) ON DELETE CASCADE,mode TEXT NOT NULL DEFAULT '',
  tags TEXT NOT NULL DEFAULT '[]',priority INTEGER NOT NULL DEFAULT 0,max_open INTEGER);
 CREATE TABLE IF NOT EXISTS routing_seen(device TEXT PRIMARY KEY REFERENCES tokens(id) ON DELETE CASCADE,seen REAL NOT NULL);
 ''')

def _rjson(text,default):
 try: v=json.loads(text) if text else default
 except ValueError: return default
 return v if isinstance(v,type(default)) else default
def _rsettings(c):
 r=c.execute("SELECT value FROM meta WHERE key='task_routing'").fetchone()
 return _rjson(r[0] if r else '',{})
def _ropts(c):
 saved=_rsettings(c).get('options'); saved=saved if isinstance(saved,dict) else {}
 return {k:(saved[k] if type(saved.get(k)) is type(d) else d) for k,(d,_) in OPTIONS.items()}
def _rrules(c):
 rules=_rsettings(c).get('rules')
 return [u for u in rules if isinstance(u,dict)] if isinstance(rules,list) else []
def _receivers(c,now,o):
 """Every key, with what routing weighs: computer, agents, owner settings, when it last listened, its open tasks, agents out of usage there."""
 # Only break ties after owner preferences, agent availability and current load.
 performance={}
 if o.get('prefer_success'):
  rows=c.execute("SELECT claimed_by,agent,status FROM prompt_handoffs WHERE finished>=? "
   "AND status IN ('answered','failed') AND claimed_by IS NOT NULL ORDER BY finished DESC LIMIT 500",(now-30*86400,))
  for device,agent,status in rows:
   counts=performance.setdefault(device,{})
   for key in {agent,''}:
    wins,total=counts.get(key,(0,0))
    counts[key]=(wins+int(status=='answered'),total+1)
 seen={r[0]:r[1] for r in c.execute('SELECT device,seen FROM routing_seen')}
 conf={r['device']:r for r in c.execute('SELECT * FROM routing_receivers')}
 load={r[0]:r[1] for r in c.execute("SELECT COALESCE(claimed_by,routed_to),count(*) FROM prompt_handoffs WHERE created>=? AND "
  "(status='claimed' OR (status='pending' AND to_device=? AND routed_to!='')) GROUP BY 1",(now-HANDOFF_DAYS*86400,ROUTE))}
 spent={}; multi=_multi_user(c); people=_people(c) if multi else {}
 for r in c.execute('SELECT device,agent,observed,resets FROM usage_reports WHERE observed IS NOT NULL'):
  until=min(r['resets'] or r['observed']+o['usage_hours']*3600,r['observed']+7*86400)  # a report counts until its reset, or for usage_hours
  if until>now: spent.setdefault(_spent_scope(r['device'],o,multi,people),set()).add(r['agent'])
 # 1.323.0: a question about a task stands on that screen unanswered: nobody is there now. Whether a computer asks at all it does not tell the hub.
 asks={r[0] for r in c.execute("SELECT DISTINCT progress_by FROM prompt_handoffs WHERE status='pending' AND progress='shown' AND created>=?",(now-HANDOFF_DAYS*86400,))}
 doing=keys_at_work(c); takes=keys_that_take(c,now)   # 1.323.0
 catalog=_catalog(c)   # 1.64.0: the agents and models each client reports (its enrollment list can be cut short)
 out=[]
 keys=c.execute('SELECT id,label,info,last_seen,enrolled,fingerprint,restricted,expires FROM tokens ORDER BY id').fetchall()
 if hasattr(c,'know'): c.know([r['id'] for r in keys])   # 1.275.0: what is asked about each key is read at once (hubstore/read_sets.py)
 for r in keys:
  k=_client(r); s=conf.get(r['id']); cat=catalog.get(r['id'],{})
  out.append(dict(id=r['id'],label=r['label'],hostname=k['hostname'],pc=_pc(r['fingerprint']) if r['fingerprint'] else '',app=_is_connector(r['id']),
   files=files_key(c,r['id']),   # 1.241.0: its client can take a task's files
   agents=k['agents']+[a for a in cat if a not in k['agents']],restricted=bool(r['restricted']),expired=bool(r['expires'] and r['expires']<=now),seen=seen.get(r['id']),
   mode=s['mode'] if s else '',tags=_rjson(s['tags'],[]) if s else [],priority=s['priority'] if s else 0,max_open=s['max_open'] if s else None,
   performance=performance.get(r['id'],{}),asks=r['id'] in asks,at_work=r['id'] in doing,open=load.get(r['id'],0),spent=sorted(spent.get(r['id'],set())|spent.get('*',set())|(spent.get('person:'+people.get(r['id'],''),set()) if multi else set())),
   models={a:v['models'] for a,v in cat.items()},names={a:v['name'] for a,v in cat.items() if v['name']},
   unattended={a for a,v in cat.items() if v['unattended']} if cat else None))
 for x in out: x['idle']=bool(x['pc']) and x['id'] not in takes and any(y['pc']==x['pc'] and y['id'] in takes for y in out)   # another client of that computer does the work
 return out
def keys_at_work(c):
 """1.323.0: the keys whose client is on a deploy, a check or another job of the hub now, which can take a quarter of an hour
 and all of its computer's attention: another client goes first."""
 return {r[0] for r in c.execute("SELECT DISTINCT target FROM tasks WHERE status='running'")}
def keys_that_take(c,now):
 """1.323.0: the keys that took a task here in the last two weeks. A client whose tasks are switched off (agent.json, tasks.mode) asks for work and never takes any, and
 before aihub-1.102.0 it does not say so: next to a client that does, it goes last."""
 return {r[0] for r in c.execute('SELECT DISTINCT claimed_by FROM prompt_handoffs WHERE claimed>=? AND claimed_by IS NOT NULL',(now-14*86400,))}
def _people(c):
 """{key: its person on a multi-user hub}; keys with none (the owner's, the portal's) are the owner's ('')."""
 return {r[0]:r[1] or '' for r in c.execute('SELECT token,user FROM token_users')}
def _spent_scope(device,o,multi,people):
 """Where an agent that ran out of usage on `device` counts as out (hub 1.81.0): everywhere with usage_everywhere; only there with
 usage_per_computer; else on a hub for one person on every computer (one plan: the rest of that agent is most likely out too), on a hub for more
 than one person on all of that person's computers and apps, never on someone else's."""
 if o['usage_everywhere']: return '*'
 if o['usage_per_computer']: return device
 return 'person:'+people.get(device,'') if multi else '*'
def spent_scope_text(c,device):
 """Where a report from this key counts, in words (usage_limit_hit's answer)."""
 o=_ropts(c); multi=_multi_user(c); scope=_spent_scope(device,o,multi,_people(c) if multi else {})
 if scope=='*': return 'on every computer and app on this hub'
 if scope.startswith('person:'): return 'on every computer and app of yours (not on other people\'s)'
 return 'on this computer only'
def spent_scopes(c):
 """{key: where its usage reports count, in words for the admin} (the Status page's agent limits, hub 1.81.0)."""
 o=_ropts(c); multi=_multi_user(c); people=_people(c) if multi else {}
 names={r[0]:r[1] for r in c.execute('SELECT id,name FROM users')} if multi else {}
 out={}
 for (key,) in c.execute('SELECT DISTINCT device FROM usage_reports'):
  scope=_spent_scope(key,o,multi,people)
  out[key]=('counts on every computer and app' if scope=='*' else 'counts on this computer only' if not scope.startswith('person:') else
   'counts on the owner\'s computers and apps' if scope=='person:' else 'counts on '+names.get(scope[7:],'that person')+'\'s computers and apps')
 return out
def _listening(x,o,now): return bool(x['seen'] and x['seen']>=now-o['online_minutes']*60)
def _hits(u,r,needs,asked,senders):
 w=u.get('when') if isinstance(u.get('when'),dict) else {}
 text=r['prompt'].casefold()
 return ((not w.get('words') or any(p in text for p in w['words'])) and (not w.get('agent') or w['agent']==asked)
  and (not w.get('sender') or w['sender'] in senders) and (not w.get('needs') or w['needs'] in needs))
def _rtask(c,r,route,rules):
 """What routing needs to know about one task, with the first owner rule it matches applied."""
 needs=route.get('needs') or []; asked=route.get('agent') or ''; sender=r['from_device']
 senders={sender,r['from_pc'],'label:'+_label(c,sender).casefold()}-{''}
 u=next((u for u in rules if _hits(u,r,needs,asked,senders)),{})
 return dict(files=bool(files_for(c,r['id'])),sender=sender,sender_pc=r['from_pc'],needs=needs,agent=asked or u.get('agent') or '',tried=route.get('tried') or [],
  prefer=u.get('prefer') or [],only=bool(u.get('only')),hold=bool(u.get('hold')) and route.get('mode','')=='',rule=u.get('name',''),avoid=r['routed_to'])
def _is(x,g):
 """Whether key x is the rule target g: a key id, a computer (pc-…), a connector name (label:…) or a tag (tag:…)."""
 if g.startswith('tag:'): return g[4:] in x['tags']
 if g.startswith('label:'): return x['label'].casefold()==g[6:]
 return g in (x['id'],x['pc'])
def _why_not(x,t,o,now):
 """Why key x cannot take task t now, or '' when it can."""
 if x['expired']: return EXPIRED
 if x['restricted']: return LIMITED
 if x['mode']=='off': return OFF
 if x['app'] and not o['apps'] and x['mode']!='on': return APP
 if x['id']==t['sender'] or (x['pc'] and x['pc']==t['sender_pc']): return SENDER
 if t['only'] and not any(_is(x,g) for g in t['prefer']): return NOT_LISTED
 if x['id'] in t['tried']: return TRIED
 if not _listening(x,o,now): return QUIET_KEY
 if t.get('files') and not x.get('files'): return OLD_CLIENT   # 1.241.0
 missing=[n for n in t['needs'] if n not in x['tags']]
 if missing: return 'lacks the tag'+('s ' if len(missing)>1 else ' ')+', '.join(missing)
 if t['agent'] and x['agents'] and t['agent'] not in x['agents']: return 'has no '+t['agent']
 wanted=[t['agent']] if t['agent'] else x['agents']
 if wanted and all(a in x['spent'] for a in wanted): return 'out of usage ('+', '.join(wanted)+')'
 cap=x['max_open'] if x['max_open'] is not None else o['max_open']
 return BUSY if cap and x['open']>=cap else ''
def _rank(x,t):
 pref=next((i for i,g in enumerate(t['prefer']) if _is(x,g)),len(t['prefer']))
 known=0 if (t['agent'] in x['agents'] if t['agent'] else bool(x['agents'])) else 1
 wins,total=x.get('performance',{}).get(t['agent'],(0,0))
 # Smooth small samples toward the same neutral score used for new receivers.
 score=(wins+2)/(total+4) if total>=3 else 0.5
 return (x['id']==t['avoid'],pref,-x['priority'],known,bool(x.get('asks')),bool(x.get('at_work')),bool(x.get('idle')),x['open'],-score,-(x['seen'] or 0),x['id'])
def _agent_for(x,t):
 """The agent to ask for there: the one asked for; else, when the computer's first agent is out of usage, its first one with usage left."""
 if t['agent'] or not x['agents'] or x['agents'][0] not in x['spent']: return t['agent']
 return next((a for a in x['agents'] if a not in x['spent']),'')
def _reasons(why):
 shown=sorted([(w,n) for w,n in why.items() if w not in UNSHOWN] or why.items(),key=lambda p:next((i for i,t in enumerate(TELLING) if p[0].startswith(t)),len(TELLING)))
 if not shown: return 'no computer can take tasks yet'
 return '; '.join(f"{', '.join(n[:3])}{' and others' if len(n)>3 else ''}: {w}" for w,n in shown[:NOTE_REASONS])
def _rsave(c,r,to,agent,route,now,note):
 moved=to!=r['routed_to']
 if not moved and not to and note==route.get('note') and agent==r['agent']: return  # still waiting for the same reason
 route.update(note=note,at=now)
 c.execute("UPDATE prompt_handoffs SET routed_to=?,agent=?,route=?"+(",progress='',progress_by='',detail=''" if moved else '')+" WHERE id=?",(to,agent,json.dumps(route),r['id']))
def _place(c,r,route,xs,o,rules,now):
 t=_rtask(c,r,route,rules); event=route.pop('event','')
 say=lambda text:(event+'; ' if event else '')+text
 if t['hold']: route['mode']='held'; return _rsave(c,r,'',t['agent'],route,now,say(f'Held in the task inbox by the rule "{t["rule"]}" for you to assign'))
 if route.get('mode') in ('held','assigned'): route['mode']='held'; return _rsave(c,r,'',t['agent'],route,now,say('Back in the task inbox for you to assign'))
 ok,why=[],{}; multi=_multi_user(c); people=_people(c) if multi else {}
 for x in xs:
  allowed=_inbox_allows(c,x['id'],t['sender'])
  if not allowed and multi and people.get(x['id'],'')!=people.get(t['sender'],''): continue   # 1.81.0: someone else's key: nothing about it in the note
  w=_why_not(x,t,o,now) or ('' if allowed else CLOSED)   # the owner's inbox rules (Access settings)
  if w: why.setdefault(w,[]).append(x['label'])
  else: ok.append(x)
 if not ok: return _rsave(c,r,'',t['agent'],route,now,say('Waiting in the task inbox: '+_reasons(why)))
 x=min(ok,key=lambda x:_rank(x,t)); x['open']+=1
 _rsave(c,r,x['id'],_agent_for(x,t),route,now,say('Routed to '+x['label']+(f' by the rule "{t["rule"]}"' if t['rule'] else '')))
def _due(r,route,xs,o,now):
 if route.get('mode') in ('assigned','held'): return False
 if not r['routed_to']: return True
 x=next((x for x in xs if x['id']==r['routed_to']),None)
 return not x or not _listening(x,o,now) or (route.get('at') or 0)<now-o['reroute_minutes']*60

def route_tasks(c,ids=None,now=None):
 """Route the routed tasks that are due, or exactly `ids`: new ones, ones waiting in the inbox, ones whose key stopped listening or has not taken
 them within reroute_minutes (offered elsewhere first, kept there when nobody else can). Runs in the caller's transaction; returns how many."""
 now=now or time.time(); o=_ropts(c)
 if ids is not None and not ids or ids is None and not o['enabled']: return 0
 rows=c.execute("SELECT * FROM prompt_handoffs WHERE to_device=? AND status='pending' AND created>=?"+(f" AND id IN ({','.join('?'*len(ids))})" if ids else '')+' ORDER BY created',
  (ROUTE,now-HANDOFF_DAYS*86400,*(ids or ()))).fetchall()
 if not rows: return 0
 xs=_receivers(c,now,o); rules=_rrules(c); n=0
 for r in rows:
  route=_rjson(r['route'],{})
  if ids is None and not _due(r,route,xs,o,now): continue
  _place(c,r,route,xs,o,rules,now); n+=1
 return n
def route_check(c):
 if not _ropts(c)['enabled']: raise ValueError('Task routing is turned off on this hub (portal: Connections, Task inbox): name a computer or connector instead')
def route_anyone(c):
 o=_ropts(c); return o['enabled'] and o['route_anyone']
def route_new(c,handoff_id,needs,agent):
 """A task just sent to "auto": keep what it asked for and route it now."""
 c.execute('UPDATE prompt_handoffs SET route=? WHERE id=?',(json.dumps(dict(needs=needs,agent=agent,tried=[],mode='')),handoff_id))
 route_tasks(c,[handoff_id])
def route_off(device_id):
 """1.323.0: this client says that it takes no tasks (aihub-1.102.0): it only fetches its answers, so nothing is sent its way."""
 _SEEN.pop(device_id,None)
 try:
  with connect() as c:
   if c.execute('SELECT 1 FROM routing_seen WHERE device=?',(device_id,)).fetchone(): c.execute('DELETE FROM routing_seen WHERE device=?',(device_id,))
 except sqlite3.Error: pass
def route_tick(device_id):
 """From each receiver's poll: note that this key listens for tasks (at most every 30 s) and route the tasks that are due (at most every 10 s)."""
 now=time.time()
 try:
  if device_id and device_id!='web' and now-_SEEN.get(device_id,0)>=SEEN_EVERY:
   with connect() as c: c.execute('INSERT INTO routing_seen VALUES(?,?) ON CONFLICT(device) DO UPDATE SET seen=excluded.seen',(device_id,now))
   _SEEN[device_id]=now
  if now-_PASS[0]>=PASS_EVERY:
   _PASS[0]=now
   with connect() as c:
    if c.execute("SELECT 1 FROM prompt_handoffs WHERE to_device=? AND status='pending' LIMIT 1",(ROUTE,)).fetchone(): c.execute('BEGIN IMMEDIATE'); route_tasks(c)
 except sqlite3.Error: pass  # routing is best effort: a busy database never fails a receiver's poll
 except Exception: logging.getLogger('aihub').exception('task routing pass failed')
def route_bounce(c,r,device_id,why):
 """A routed task's key declined it, or every agent there is out of usage: send it on to another key, never back to this one, and return True.
 False once it has been passed on MAX_TRIES times, so it ends as usual. A task the owner assigned goes back to the inbox for the owner."""
 route=_rjson(r['route'],{}); tried=list(dict.fromkeys((route.get('tried') or [])+[device_id]))
 if len(tried)>=MAX_TRIES: return False
 route.update(tried=tried,event=f'{_label(c,device_id)} {why}')
 c.execute("UPDATE prompt_handoffs SET status='pending',claimed_by=NULL,claimed=NULL,routed_to='',progress='',progress_by='',detail='',route=? WHERE id=?",(json.dumps(route),r['id']))
 route_tasks(c,[r['id']])
 return True
def route_describe(c,d,routed_to,route):
 """A routed task as lists and the sender see it: who has it now (to_label) and its routing state (route)."""
 route=_rjson(route,{}); label=_target_label(c,routed_to) if routed_to else ''
 d['to_label']='Auto → '+label if label else 'Auto (task inbox)'
 d['route']=dict(routed_to=routed_to,routed_label=label,needs=route.get('needs') or [],asked_agent=route.get('agent',''),mode=route.get('mode',''),
  tries=len(route.get('tried') or []),note=route.get('note',''),at=route.get('at'))
