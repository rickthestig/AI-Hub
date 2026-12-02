"""Task inbox and routing, the owner's side (portal: Connections, Task inbox). Routing itself is in task_routing.py.

The owner sees the routed tasks that wait or run, assigns one to a key, routes one again or withdraws it (prompt_handoff_cancel), and sets how
routing works on this hub: the options, each key's mode (follow the options, always a candidate, never), tags, priority and number of open tasks,
and the ordered rules. Every setting starts empty, so a new hub routes with no rules to any computer that listens, and keys are named by id.
"""
import json, time
from hubstore.db import connect
from hubstore.inbox import _inbox_allows
from hubstore.lookups import _device
from hubstore.prompt_handoffs import ROUTE, TAG_RE, _row, _target, _target_label, _view
from hubstore.settings import HANDOFF_DAYS, NAME_RE
from hubstore.task_routing import (OPTIONS, _listening, _receivers, _rjson, _ropts, _rrules, _rsettings, _why_not, route_tasks)

RECEIVER_MODES=('','on','off')  # '' follows the hub options; on: a candidate even when it is an app and apps are off; off: never routed to
MAX_RULES=50; MAX_TARGETS=10; MAX_WORDS=20; NAME_MAX=60; PRIORITY=(-100,100); RECEIVER_TAGS=16

def _route_tags(value,limit):
 words=value.split(',') if isinstance(value,str) else value if isinstance(value,list) else None
 if words is None or not all(isinstance(w,str) for w in words): raise ValueError('tags must be a list or a comma-separated text')
 tags=list(dict.fromkeys(w.strip().casefold() for w in words if w.strip()))
 if len(tags)>limit or any(not TAG_RE.fullmatch(t) for t in tags): raise ValueError(f'Up to {limit} tags, each of letters, digits, . _ or - (up to 32)')
 return tags
def _goal(c,word):
 """A rule target, stored resolved so a rename does not change the rule: tag:x, a key id, a computer (pc-…) or label:<connector name>."""
 if not isinstance(word,str) or not word.strip(): raise ValueError('A rule names an empty computer or tag')
 word=word.strip()
 if not word.casefold().startswith('tag:'): return _target(c,word,'web')
 tags=_route_tags(word[4:],1)
 if not tags: raise ValueError('A rule names an empty tag')
 return 'tag:'+tags[0]
def _goal_label(c,g):
 if g=='web': return 'Web portal'
 return 'tag '+g[4:] if g.startswith('tag:') else _target_label(c,g)
def _route_rule(c,u,i):
 if not isinstance(u,dict): raise ValueError(f'Rule {i} must be an object')
 name=u.get('name') if isinstance(u.get('name'),str) else ''
 if not name.strip() or len(name)>NAME_MAX: raise ValueError(f'Rule {i} needs a name of up to {NAME_MAX} characters')
 w=u.get('when') or {}
 if not isinstance(w,dict): raise ValueError(f'Rule "{name}": when must be an object')
 words=w.get('words') or []
 words=[p.strip().casefold() for p in (words.split(',') if isinstance(words,str) else words) if isinstance(p,str) and p.strip()]
 if len(words)>MAX_WORDS or any(len(p)>80 for p in words): raise ValueError(f'Rule "{name}": up to {MAX_WORDS} words or phrases of up to 80 characters')
 agent,sets=w.get('agent') or '',u.get('agent') or ''
 for a in (agent,sets):
  if not isinstance(a,str) or (a and not NAME_RE.fullmatch(a)): raise ValueError(f'Rule "{name}": an agent is a short name such as codex')
 sender=w.get('sender') or ''
 if not isinstance(sender,str): raise ValueError(f'Rule "{name}": sender must be text')
 sender='web' if sender.strip().casefold() in ('web','portal','web portal') else _target(c,sender,'web') if sender.strip() else ''
 needs=_route_tags(w.get('needs') or '',1); prefer=u.get('prefer') or []
 if not isinstance(prefer,list) or len(prefer)>MAX_TARGETS: raise ValueError(f'Rule "{name}": prefer is a list of up to {MAX_TARGETS} computers, keys or tags')
 prefer=list(dict.fromkeys(_goal(c,g) for g in prefer))
 only,hold=u.get('only',False),u.get('hold',False)
 if not isinstance(only,bool) or not isinstance(hold,bool): raise ValueError(f'Rule "{name}": only and hold are true or false')
 if only and not prefer: raise ValueError(f'Rule "{name}": "only" needs computers, keys or tags in prefer')
 return dict(name=name.strip(),when=dict(words=words,agent=agent,sender=sender,needs=needs[0] if needs else ''),prefer=prefer,only=only,agent=sets,hold=hold)
def _rule_view(c,u):
 v=json.loads(json.dumps(u)); w=v['when']=v['when'] if isinstance(v.get('when'),dict) else {}
 w['sender_label']=_goal_label(c,w['sender']) if w.get('sender') else ''
 v['prefer_labels']=[_goal_label(c,g) for g in v.get('prefer') or []]
 return v
def _receiver_view(x,o,now):
 probe=dict(sender='web',sender_pc='',needs=[],agent='',tried=[],prefer=[],only=False)
 keep=('id','label','hostname','pc','app','agents','mode','tags','priority','max_open','open','spent','seen')
 return dict({k:x[k] for k in keep},listening=_listening(x,o,now),ready=_why_not(x,probe,o,now) or 'ready')

def routing_get():
 """Admin: how routing works on this hub: options (with their defaults and limits), rules, and every key with its routing settings, whether
 it listens for tasks now, its agents, open tasks and agents out of usage, and `ready` (why it would not take a plain routed task now)."""
 with connect() as c:
  now=time.time(); o=_ropts(c); xs=_receivers(c,now,o)
  return dict(options=o,limits={k:dict(default=d,range=list(r) if r else None) for k,(d,r) in OPTIONS.items()},
   rules=[_rule_view(c,u) for u in _rrules(c)],receivers=sorted((_receiver_view(x,o,now) for x in xs),key=lambda x:(not x['listening'],x['app'],x['label'].casefold())))
def routing_set(options: dict=None,rules: list=None):
 """Admin: change routing options (only the ones given) and/or replace the rules (an ordered list; the first that matches a task applies).
 A rule: {name, when: {words, agent, sender, needs}, prefer: [computers, keys or tag:x], only, agent, hold}. Computers and keys are stored by id."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); saved=_rsettings(c); o=_ropts(c)
  if options is not None:
   if not isinstance(options,dict): raise ValueError('options must be an object')
   for k,v in options.items():
    if k not in OPTIONS: raise ValueError('Unknown routing option: '+str(k))
    default,span=OPTIONS[k]
    if type(v) is not type(default) or (span and not span[0]<=v<=span[1]): raise ValueError(f'{k} must be '+(f'a whole number from {span[0]} to {span[1]}' if span else 'true or false'))
    o[k]=v
   saved['options']=o
  if rules is not None:
   if not isinstance(rules,list) or len(rules)>MAX_RULES: raise ValueError(f'rules must be a list of up to {MAX_RULES}')
   saved['rules']=[_route_rule(c,u,i+1) for i,u in enumerate(rules)]
  c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('task_routing',json.dumps(saved)))
 return routing_get()
def routing_receiver_set(device_id: str,mode: str='',tags=None,priority: int=0,max_open=None):
 """Admin: one key's routing settings. mode '' follows the hub options, on makes it a candidate even as an app, off never routes to it. tags: what
 tasks sent to "auto:tag" need. priority (-100 to 100): higher goes first. max_open: its own limit of open tasks (empty: the hub's; 0: none)."""
 if mode not in RECEIVER_MODES: raise ValueError('mode must be empty, on or off')
 tags=_route_tags(tags if tags is not None else [],RECEIVER_TAGS)
 if isinstance(priority,bool) or not isinstance(priority,int) or not PRIORITY[0]<=priority<=PRIORITY[1]: raise ValueError('priority must be a whole number from -100 to 100')
 if max_open=='': max_open=None
 if max_open is not None and (isinstance(max_open,bool) or not isinstance(max_open,int) or not 0<=max_open<=50): raise ValueError('max_open must be empty or a whole number from 0 to 50')
 with connect() as c:
  _device(c,device_id)
  if not (mode or tags or priority or max_open is not None): c.execute('DELETE FROM routing_receivers WHERE device=?',(device_id,))
  else: c.execute('INSERT INTO routing_receivers VALUES(?,?,?,?,?) ON CONFLICT(device) DO UPDATE SET mode=excluded.mode,tags=excluded.tags,priority=excluded.priority,'
   'max_open=excluded.max_open',(device_id,mode,json.dumps(tags),priority,max_open))
 return dict(device=device_id,mode=mode,tags=tags,priority=priority,max_open=max_open)
def task_inbox_list(limit: int=50):
 """Admin: routed tasks that wait (in the inbox or with a key that has not taken them yet) or run, oldest first, with their routing state."""
 with connect() as c:
  rows=c.execute("SELECT * FROM prompt_handoffs WHERE to_device=? AND status IN ('pending','claimed') AND created>=? ORDER BY created LIMIT ?",
   (ROUTE,time.time()-HANDOFF_DAYS*86400,max(1,min(int(limit),200)))).fetchall()
  return [_view(c,r,full=False) for r in rows]
def _waiting_routed(c,handoff_id):
 r=_row(c,handoff_id)
 if r['to_device']!=ROUTE or r['status']!='pending': raise ValueError('Only a routed task nobody has taken yet can be assigned or routed again')
 return r,_rjson(r['route'],{})
def task_inbox_assign(handoff_id: str,to: str):
 """Admin: give a waiting routed task to one key (by id or name); it stays there until that key takes it, declines it or you route it again."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r,route=_waiting_routed(c,handoff_id); key=_target(c,to,'web')
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(key,)).fetchone(): raise ValueError('Pick one key: a computer or a name several keys share is not one')
  if key==r['from_device']: raise ValueError('That key sent the task')
  if not _inbox_allows(c,key,r['from_device']): raise ValueError("That key's inbox does not take work from this task's sender (Access settings)")
  route.update(mode='assigned',tried=[k for k in route.get('tried') or [] if k!=key],note='Assigned by you to '+_target_label(c,key),at=time.time())
  c.execute("UPDATE prompt_handoffs SET routed_to=?,route=?,progress='',progress_by='',detail='' WHERE id=?",(key,json.dumps(route),handoff_id))
  return _view(c,_row(c,handoff_id))
def task_inbox_route(handoff_id: str):
 """Admin: route a waiting task again now, as if new: keys that passed on it may take it again, and a rule that holds tasks no longer holds it."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r,route=_waiting_routed(c,handoff_id)
  route.update(mode='free',tried=[])
  c.execute("UPDATE prompt_handoffs SET routed_to='',route=?,progress='',progress_by='',detail='' WHERE id=?",(json.dumps(route),handoff_id))
  route_tasks(c,[handoff_id])
  return _view(c,_row(c,handoff_id))
