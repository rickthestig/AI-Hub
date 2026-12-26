"""Agent guardrails and the stop switch (hub 1.42.0; docs/pending/ai-context-guardrails.md).

What a key may do, and how fast, on top of the access rules in hubstore/access.py:
- actions: a key may be limited to some of save, deploy, handoff and publish. Reading is always allowed, so no action at all is read only.
  save: any change to a project, its files, memories, locks, members or scratchpad (checkpoint, patch_files, upload_part, create_project, ...).
  deploy: running work on a project's home computers (task_create, home_claim, home_release). A key without deploy may still save, but what its
  saves send to a home computer waits for the owner's approval (policy._held), like a deploy under the approve rule.
  handoff: handing work to another computer or app (handoff_create, prompt_handoff_create, prompt_handoff_withdraw).
  publish: what reaches every project (skill_publish, hub-wide memories).
- rates: calls per minute and per hour (0: no limit). Every call through /api/rpc or /mcp counts once, reads too, except the AI Hub client's own
  check-ins and file transfers (UNCOUNTED). Over a rate the call is refused with RateLimited (HTTP 429 and Retry-After over /api/rpc).
- pause: one key turned away until the owner lets it work again.
The hub default (meta 'guardrails', "keys") applies to every key, and a key's own rule (table guardrail_rules, subject = the key id) replaces it
field by field. On a multi-user hub another person's key also meets the people default ("people") or that person's own rule (subject
"person:<user id>"), and the stricter of the two applies: the actions both allow, the lower of two rates. Single-user hubs ship with no limits;
multi-user hubs limit other people's keys to PEOPLE_DEFAULTS until the owner changes it. The key flags set in Connections (read only, no
publishing) still apply on their own (access.authorize).
The stop switch (meta 'agents_stop'), the owner's, in the portal: "pause" turns every key away at sign-in (tokens.token_auth answers 403);
"read_only" lets keys read and report but refuses every change, new work taken (handoff_claim, prompt_handoff_claim; tasks_claim answers
nothing) and every deploy. The portal is never limited, so the owner can always resume.
Refusals raise GuardrailRefused, a store.Forbidden whose message starts "Guardrail:" and whose .guardrail says which rule (stop, action, rate,
paused); hubweb/audit_web.py records each one in the audit trail, and the switch's own use is recorded like every other owner change.
Rate counters live in this process (the hub runs one worker); a restart starts them again. Nothing new is a column: one table, two meta rows."""
import json, threading, time
from collections import deque
from hubstore.access import READ_OPS
from hubstore.db import connect
from hubstore.lookups import _admin, _key_person, _multi_user
from hubstore.memory import MEMORY_OPS
from hubstore.policy import Forbidden
from hubstore.users import _row as _person_row

ACTIONS=('save','deploy','handoff','publish')
STOP_MODES=('pause','read_only')
SCOPES=('keys','people')   # the hub default for every key, and the default for other people's keys on a multi-user hub
HUB_DEFAULTS=dict(actions=list(ACTIONS),per_minute=0,per_hour=0)
PEOPLE_DEFAULTS=dict(actions=list(ACTIONS),per_minute=300,per_hour=6000)
RATE_MAX=1_000_000; REASON_MAX=200
DEPLOY_OPS=frozenset({'task_create','home_claim','home_release'})
HANDOFF_OPS=frozenset({'handoff_conversation_put','handoff_create','prompt_handoff_create','prompt_handoff_withdraw','board_add','impact_flag_board'})   # board_add: the board hands it to agents (1.61.0)
TAKE_OPS=frozenset({'handoff_claim','prompt_handoff_claim','prompt_handoff_reply'})   # taking/answering work: refused while the hub is stopped read-only
SELF_REVOCATION_OPS=frozenset({'me_key_revoke','me_keys_revoke_all','me_chat_link_remove','me_alert_remove'})   # /me self-service security actions: never blocked as 'save'
# Not counted against a key's rates: the AI Hub client's own check-ins and reports, and file transfers (a first sync moves many files).
UNCOUNTED=frozenset({'device_register','device_enroll','agent_status_report','agent_status','usage_report','tasks_claim','tasks_report','handoffs_pending',
 'alerts_pending','prompt_handoffs_poll','offsite_pending','offsite_received','skill_sync','client_files','client_latest','hub_status','blobs_missing',
 'blob_parts','blob_signature','blob_finish','app_key_refreshed','guardrails_mine','usage_tokens_report','report_usage','usage_left_report','agent_models_report','usage_limit_hit','prompt_handoff_live','wake_report','wake_target','undo_report','undo_request','unsaved_report','unsaved_request','app_errors_want','app_errors_report','cloud_agents_report','cloud_report',
 'app_test_begin','app_test_step','app_test_fault','app_test_end',   # 1.322.0: one a step of a run; its limits hold it (hubstore/app_tester.py)
 'tool_list_get','tool_list_report',   # 1.279.0 (hubstore/tool_list.py)
 'thinking_report',   # 1.268.0: what became of a thinking step, once a run (hubstore/thinking.py)
 'agent_ask_open','agent_ask_look','agent_ask_close'})   # 1.251.0: a computer that waits for an answer looks every few seconds; what it may open is limited in agent_asks.py
VERBS=dict(save='save changes',deploy='run deploys or other work on home computers',handoff='hand work to other computers or apps',
 publish='publish skills or hub-wide memories')
WHERE="Settings, Security, Agent guardrails"
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS guardrail_rules(subject TEXT PRIMARY KEY,actions TEXT,per_minute INTEGER,per_hour INTEGER,'
           'paused INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL)')

class GuardrailRefused(Forbidden):
 """A call the guardrails refused. .guardrail: stop, action, rate or paused."""
 def __init__(self,message,rule):
  super().__init__('Guardrail: '+message); self.guardrail=rule
class RateLimited(GuardrailRefused):
 """Over a key's calls per minute or per hour. .retry_after: whole seconds until one more call fits."""
 def __init__(self,message,retry_after):
  super().__init__(message,'rate'); self.retry_after=max(1,int(-(-retry_after//1)))

def action_of(op,args=None):
 """The action an operation needs: '' for a read (always allowed), else save, deploy, handoff or publish. An operation the hub does not list
 as a read counts as a save."""
 if op in SELF_REVOCATION_OPS: return ''
 if op in DEPLOY_OPS: return 'deploy'
 if op in HANDOFF_OPS: return 'handoff'
 if op=='skill_publish' or (op in MEMORY_OPS and isinstance(args,dict) and args.get('hub_wide')): return 'publish'
 return '' if op in READ_OPS else 'save'

# ---- settings ---------------------------------------------------------------------------------------------------------------------------
def _meta(c,key):
 r=c.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
 try: v=json.loads(r[0]) if r else {}
 except (TypeError,ValueError): v={}
 return v if isinstance(v,dict) else {}
def _stop(c):
 """The stop switch: {mode, since, reason} while every agent is stopped, else None."""
 s=_meta(c,'agents_stop')
 return s if s.get('mode') in STOP_MODES else None
def _default(c,scope):
 base=dict(HUB_DEFAULTS if scope=='keys' else PEOPLE_DEFAULTS)
 saved=_meta(c,'guardrails').get(scope)
 if isinstance(saved,dict): base.update({k:v for k,v in saved.items() if k in base and v is not None})
 return base
def _rule(c,subject):
 """A key's or person's own rule: only the fields it sets, and paused."""
 r=c.execute('SELECT * FROM guardrail_rules WHERE subject=?',(subject,)).fetchone()
 if not r: return {'paused':False}
 out={'paused':bool(r['paused'])}
 if r['actions'] is not None:
  try: out['actions']=[a for a in json.loads(r['actions']) if a in ACTIONS]
  except ValueError: pass
 for k in ('per_minute','per_hour'):
  if r[k] is not None: out[k]=int(r[k])
 return out
def _over(base,rule): return {k:rule.get(k,base[k]) for k in ('actions','per_minute','per_hour')}
def _lower(a,b): return a if not b else b if not a else min(a,b)
def _stricter(a,b):
 return dict(actions=[x for x in ACTIONS if x in a['actions'] and x in b['actions']],per_minute=_lower(a['per_minute'],b['per_minute']),
             per_hour=_lower(a['per_hour'],b['per_hour']))
def _limits(c,key):
 """What a key meets now: {actions, per_minute, per_hour, paused, person}. person: another person's id on a multi-user hub, else ''."""
 own=_rule(c,key); out=_over(_default(c,'keys'),own)
 person=_key_person(c,key) if _multi_user(c) else ''
 if person: out=_stricter(out,_over(_default(c,'people'),_rule(c,'person:'+person)))
 return dict(out,paused=own['paused'],person=person)

def _clean_actions(v):
 if not isinstance(v,list) or any(a not in ACTIONS for a in v): raise ValueError(f"actions is a list of: {', '.join(ACTIONS)} (an empty list is read only)")
 return [a for a in ACTIONS if a in v]
def _clean_rate(name,v):
 if isinstance(v,bool) or not isinstance(v,int) or not 0<=v<=RATE_MAX: raise ValueError(f'{name} is a whole number from 0 (no limit) to {RATE_MAX}')
 return v
def _clean(settings,allowed):
 if not isinstance(settings,dict) or not settings: raise ValueError('Name at least one setting to change')
 out={}
 for k,v in settings.items():
  if k not in allowed: raise ValueError(f"Unknown guardrail setting: {k} (choose from {', '.join(allowed)})")
  if v is None: out[k]=None
  elif k=='actions': out[k]=_clean_actions(v)
  elif k=='paused':
   if not isinstance(v,bool): raise ValueError('paused is true or false')
   out[k]=v
  else: out[k]=_clean_rate(k,v)
 return out

# ---- checks -----------------------------------------------------------------------------------------------------------------------------
def _since(stop):
 return time.strftime(' since %Y-%m-%d %H:%M UTC',time.gmtime(stop['since'])) if isinstance(stop.get('since'),(int,float)) else ''
def _stopped_text(stop):
 why=f": {stop['reason']}" if stop.get('reason') else ''
 if stop['mode']=='pause':
  return f"every agent is stopped: the hub's owner paused all keys{_since(stop)}{why}. Nothing was done; work resumes when the owner lets agents run again ({WHERE})."
 return (f"the hub is read-only for agents: the hub's owner stopped every agent{_since(stop)}{why}. Reading works, but this would change something "
         f"or take new work, so nothing was done. Work resumes when the owner lets agents run again ({WHERE}).")
def key_turned_away(c,key):
 """For tokens.token_auth: why a key may not sign in now (the stop switch's pause, or this key's own pause), else ''."""
 stop=_stop(c)
 if stop and stop['mode']=='pause': return 'Guardrail: '+_stopped_text(stop)
 r=c.execute('SELECT paused FROM guardrail_rules WHERE subject=?',(key,)).fetchone()
 if r and r[0]: return f"Guardrail: this key is paused by the hub's owner ({WHERE}). Nothing was done."
 return ''
def key_own_pause(c,key):
 """This key's own pause by the owner, without the stop switch: a hub admin's portal session (hubstore/admins.py) is never stopped by the
 switch, so an admin can always turn it off again, but a pause of their own key still signs them out."""
 r=c.execute('SELECT paused FROM guardrail_rules WHERE subject=?',(key,)).fetchone()
 return f"Guardrail: this key is paused by the hub's owner ({WHERE}). Nothing was done." if r and r[0] else ''
def check(c,key,op,args):
 """For access.authorize, for every key (never the portal): raise GuardrailRefused when the stop switch or the key's allowed actions refuse
 `op` with these arguments."""
 if _admin(key): return
 need=action_of(op,args); stop=_stop(c)
 if stop and (stop['mode']=='pause' or need or op in TAKE_OPS): raise GuardrailRefused(_stopped_text(stop),'stop')
 if not need: return
 lim=_limits(c,key)
 if lim['paused']: raise GuardrailRefused(f"this key is paused by the hub's owner ({WHERE}). Nothing was done.",'paused')
 if need not in lim['actions']:
  may=', '.join(['read']+[a for a in ACTIONS if a in lim['actions']])
  whose=' (the rule for this person\'s keys)' if lim['person'] else ''
  raise GuardrailRefused(f"this key may not {VERBS[need]}{whose}; it may {may}. Nothing was done. The hub's owner sets what each key may do in {WHERE}.",'action')
def deploy_held(c,key):
 """For policy._held: True when what this key's saves send to a home computer must wait for approval (no deploy action, or the stop switch)."""
 if _admin(key): return False
 if _stop(c): return True
 return 'deploy' not in _limits(c,key)['actions']
def stopped_now():
 """The stop switch's state ({mode, since, reason}) or None. For tasks.tasks_claim, status and the alerts."""
 with connect() as c: return _stop(c)

# ---- rates: per-second counts for the last minute, per-minute counts for the last hour, per key -------------------------------------------
_LOCK=threading.Lock(); _SECONDS={}; _MINUTES={}
def _trim(key,now):
 sec=int(now); minute=sec//60
 s=_SECONDS.setdefault(key,deque()); m=_MINUTES.setdefault(key,deque())
 while s and s[0][0]<=sec-60: s.popleft()
 while m and m[0][0]<=minute-60: m.popleft()
 return s,m,sec,minute
def usage(key,now=None):
 """Calls this key made in the last minute and the last hour (counted ones only)."""
 now=time.time() if now is None else now
 with _LOCK:
  s,m,_sec,_minute=_trim(key,now); return dict(minute=sum(n for _t,n in s),hour=sum(n for _t,n in m))
def count_call(key,name):
 """Count one call by `key` (an operation or MCP tool name) and raise RateLimited when it is over a rate. Called once per call, before it runs,
 by server._rpc_call and hubweb/audit_web.audited. The portal and UNCOUNTED calls are not counted; a refused call is not counted."""
 if _admin(key) or name in UNCOUNTED: return
 with connect() as c: lim=_limits(c,key)
 pm,ph=lim['per_minute'],lim['per_hour']; now=time.time()
 with _LOCK:
  s,m,sec,minute=_trim(key,now)
  if pm:
   used=sum(n for _t,n in s)
   if used>=pm: raise RateLimited(f'this key made {used} calls in the last minute and may make {pm}. Nothing was done; try again in a moment.',s[0][0]+60-now)
  if ph:
   used=sum(n for _t,n in m)
   if used>=ph: raise RateLimited(f'this key made {used} calls in the last hour and may make {ph}. Nothing was done; try again later.',(m[0][0]+60)*60-now)
  if s and s[-1][0]==sec: s[-1][1]+=1
  else: s.append([sec,1])
  if m and m[-1][0]==minute: m[-1][1]+=1
  else: m.append([minute,1])
def forget_counts():
 """Drop every rate counter (tests; also after the owner changes a key's rates, so a lowered limit does not count old calls twice)."""
 with _LOCK: _SECONDS.clear(); _MINUTES.clear()

# ---- the owner's panel (Settings, Security, Agent guardrails) ---------------------------------------------------------------------------
def _key_view(c,r,now):
 lim=_limits(c,r['id']); own=_rule(c,r['id'])
 return dict(id=r['id'],label=r['label'],connector=r['id'].startswith('oc_'),last_seen=r['last_seen'],read_only=bool(r['read_only']),
  can_publish=not bool(r['no_publish']),own={k:v for k,v in own.items() if k!='paused'},paused=own['paused'],
  limits={k:lim[k] for k in ('actions','per_minute','per_hour')},use=usage(r['id'],now),
  **(dict(user=lim['person'],person=_person_row(c,lim['person'])['name']) if lim['person'] else {}))
def guardrails_settings():
 """Admin (portal): the stop switch, the defaults, every key with its own rule, the limits it meets now and its calls in the last minute and
 hour, and on a multi-user hub every other person's rule."""
 now=time.time()
 with connect() as c:
  multi=_multi_user(c); stop=_stop(c); saved=_meta(c,'guardrails')
  keys=[_key_view(c,r,now) for r in c.execute('SELECT id,label,last_seen,read_only,no_publish FROM tokens ORDER BY label COLLATE NOCASE,created').fetchall()]
  out=dict(stop=stop,mode='multi' if multi else 'single',actions=list(ACTIONS),stop_modes=list(STOP_MODES),
   defaults={s:_default(c,s) for s in SCOPES if multi or s=='keys'},
   own_defaults={s:sorted(k for k,v in (saved.get(s) or {}).items() if v is not None) for s in SCOPES if multi or s=='keys'},
   built_in={'keys':HUB_DEFAULTS,**({'people':PEOPLE_DEFAULTS} if multi else {})},keys=keys,limits=dict(rate_max=RATE_MAX,reason=REASON_MAX))
  if multi:
   out['people']=[dict(id=r['id'],name=r['name'],disabled=bool(r['disabled']),own={k:v for k,v in _rule(c,'person:'+r['id']).items() if k!='paused'},
    limits=_over(_default(c,'people'),_rule(c,'person:'+r['id'])),keys=sum(1 for k in keys if k.get('user')==r['id']))
    for r in c.execute('SELECT id,name,disabled FROM users ORDER BY name COLLATE NOCASE')]
  return out
def guardrails_default_set(scope: str,settings: dict):
 """Admin (portal): change a default. scope "keys" is every key's (a key's own rule replaces it field by field); "people" is other people's
 keys on a multi-user hub (the stricter of it and the keys default applies). settings: actions (a list of save, deploy, handoff, publish),
 per_minute, per_hour (0: no limit); null goes back to the built-in default."""
 if scope not in SCOPES: raise ValueError('scope is keys or people')
 values=_clean(settings,('actions','per_minute','per_hour'))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if scope=='people' and not _multi_user(c): raise ValueError('The people default is a multi-user setting: switch the hub to multi-user first (Settings, Teamwork, Hub mode)')
  saved=_meta(c,'guardrails'); cur=dict(saved.get(scope) or {})
  for k,v in values.items():
   if v is None: cur.pop(k,None)
   else: cur[k]=v
  if cur: saved[scope]=cur
  else: saved.pop(scope,None)
  if saved: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('guardrails',?)",(json.dumps(saved,sort_keys=True),))
  else: c.execute("DELETE FROM meta WHERE key='guardrails'")
 return guardrails_settings()
def _rule_set(c,subject,values):
 r=c.execute('SELECT * FROM guardrail_rules WHERE subject=?',(subject,)).fetchone()
 row=dict(actions=r['actions'],per_minute=r['per_minute'],per_hour=r['per_hour'],paused=r['paused']) if r else dict(actions=None,per_minute=None,per_hour=None,paused=0)
 for k,v in values.items():
  if k=='actions': row[k]=None if v is None else json.dumps(v)
  elif k=='paused': row[k]=int(bool(v))
  else: row[k]=v
 if row['actions'] is None and row['per_minute'] is None and row['per_hour'] is None and not row['paused']:
  c.execute('DELETE FROM guardrail_rules WHERE subject=?',(subject,))
 else:
  c.execute('INSERT OR REPLACE INTO guardrail_rules(subject,actions,per_minute,per_hour,paused,updated) VALUES(?,?,?,?,?,?)',
   (subject,row['actions'],row['per_minute'],row['per_hour'],row['paused'],time.time()))
def guardrail_key_set(id: str,settings: dict):
 """Admin (portal): one key's own rule. settings: actions (a list of save, deploy, handoff, publish; [] is read only), per_minute, per_hour
 (0: no limit), paused (true turns the key away until set false); null follows the hub default again. Settings not named keep their value."""
 values=_clean(settings,('actions','per_minute','per_hour','paused'))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT id,label,last_seen,read_only,no_publish FROM tokens WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('Unknown key')
  _rule_set(c,id,values)
 with _LOCK: _SECONDS.pop(id,None); _MINUTES.pop(id,None)
 with connect() as c: return _key_view(c,r,time.time())
def guardrail_person_set(user: str,settings: dict):
 """Admin (portal), multi-user hubs: one person's rule for all their keys (actions, per_minute, per_hour; null follows the people default
 again). The stricter of it and each key's own limits applies. To turn a person away altogether, disable them (Settings, People)."""
 values=_clean(settings,('actions','per_minute','per_hour'))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _multi_user(c): raise ValueError('Rules for people are a multi-user setting: switch the hub to multi-user first (Settings, Teamwork, Hub mode)')
  p=_person_row(c,user)
  _rule_set(c,'person:'+p['id'],values)
  return dict(id=p['id'],name=p['name'],own={k:v for k,v in _rule(c,'person:'+p['id']).items() if k!='paused'},limits=_over(_default(c,'people'),_rule(c,'person:'+p['id'])))
def agents_stop(mode: str='pause',reason: str=''):
 """Admin (portal): stop every agent at once. mode "pause" turns every key away (each call gets 403 until you resume); "read_only" lets keys
 read and report but refuses every change, new work and deploy. reason (optional, up to 200 characters) is shown to the agents turned away.
 Pressing it again changes the mode or reason and keeps the time it began. The portal is never stopped."""
 if mode not in STOP_MODES: raise ValueError('mode is pause or read_only')
 if not isinstance(reason,str): raise ValueError('reason must be text')
 reason=' '.join(reason.split())[:REASON_MAX]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); cur=_stop(c)
  state=dict(mode=mode,since=cur['since'] if cur and isinstance(cur.get('since'),(int,float)) else time.time(),**({'reason':reason} if reason else {}))
  c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('agents_stop',?)",(json.dumps(state,sort_keys=True),))
  keys=c.execute('SELECT count(*) FROM tokens').fetchone()[0]
 return dict(stopped=True,stop=state,keys=keys)
def agents_resume():
 """Admin (portal): let every agent work again after agents_stop. Keys paused one by one stay paused."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); cur=_stop(c)
  c.execute("DELETE FROM meta WHERE key='agents_stop'")
 return dict(stopped=False,was=cur,minutes=round((time.time()-cur['since'])/60,1) if cur and isinstance(cur.get('since'),(int,float)) else 0)
def guardrails_mine(device_id):
 """Any key: the limits this key meets now (actions, per_minute, per_hour), its calls in the last minute and hour, and whether every agent is
 stopped. Reading is always allowed."""
 with connect() as c:
  lim=_limits(c,device_id); stop=_stop(c)
 return dict(actions=lim['actions'],may=['read']+lim['actions'],per_minute=lim['per_minute'],per_hour=lim['per_hour'],paused=lim['paused'],
  use=usage(device_id),stop=stop,**({'stopped':_stopped_text(stop)} if stop else {}))
