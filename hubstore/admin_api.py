"""Admin API keys and the metrics endpoint (hub 1.65.0; docs/admin-api.md). IT scripts the hub with a key of its own (aia_...) at /admin-api/v1
(https://<your hub>/ai/admin-api/v1 behind the bundled proxy, which needs its /ai/admin-api/ block), and Prometheus or an OpenTelemetry Collector
scrapes /admin-api/v1/metrics with a key that has the metrics scope. hubweb/admin_api_web.py is the HTTP side; this module keeps the keys, says
what each may call, and gathers the metrics.

- Keys (admin_api_keys): made in the portal (Settings, Security, Admin API), shown once; only a hash is kept. Each has scopes, and each scope is
  a fixed list of operations (API_SCOPE_OPS): read, projects, keys, audit, metrics and, on a multi-user hub, people. Optional: the networks it may
  be used from (written like a key's, hubstore/key_hygiene.py) and calls per minute (default 60). A key never reaches file contents, the hub
  account's own sign-in, the hub mode, admin roles, break-glass, deleting or restoring, provisioning tokens or admin API keys (API_NEVER).
- One-person hub: the hub account makes, changes and revokes keys; an end date is optional (at most two years away); a key acts as the portal.
- Multi-user hub (more controls): only owners make and change keys, with a fresh sign-in; security admins may revoke one; auditors and security
  admins see the list. Every key has an end date at most a year away (one made on a one-person hub stops until an owner gives it one). The
  people scope is only here. A key acts like a narrower admin: never on a hub admin, an admin's keys or the hub account's keys, and the keys it
  makes are people's keys. Making, changing and revoking a key raises the admins alert (every destination).
- Every call through a key is an audit trail entry under "Admin API: <name>" with its address and via admin-api, refused calls too.
- Metrics: counts and timestamps only (projects, keys, agents, tasks, backups, alerts, requests), never a project's, file's or person's name.
New tables only."""
import hashlib, json, math, secrets, threading, time
from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode
from hubstore.admins import HUB_ACCOUNT_ONLY, OWNERS_ONLY, admin_preflight
from hubstore.guardrails import RateLimited, _stop
from hubstore.key_hygiene import _ip, _net_match, _nets_clean
from hubstore.notify import notify_wanted
from hubstore.notify_send import notify_event
from hubstore.notify_events import alert_admins

API_PREFIX='aia_'
API_MAX_KEYS=20; API_LABEL_MAX=60; API_RATE_DEFAULT=60; API_RATE_MAX=600
API_DAYS_SINGLE=730; API_DAYS_MULTI=365; API_DAYS_DEFAULT_MULTI=90
API_SCOPES=('read','projects','keys','people','audit','metrics')
API_MULTI_ONLY=frozenset({'people'})
API_SCOPE_TEXT=dict(read="See the hub's state, projects, people, keys, computers, agents, usage and approvals (changes nothing)",
 projects='Create projects, archive and protect them, lift their file-size limit and set their members',
 keys="Make, revoke, replace, pause and limit computers' and apps' keys, and which projects a key reaches",
 people='Add, change and offboard people, invite them to team sign-in, and keep groups (multi-user hubs only)',
 audit='Read, export and verify the audit trail',
 metrics='Read /admin-api/v1/metrics (Prometheus or OpenTelemetry)')
API_SCOPE_OPS=dict(
 read=frozenset({'hub_status','list_projects','project_stats','project_members','people_list','groups_list','tokens_list','access_list','computers_list',
  'agent_status_list','usage_days','usage_cost','approvals_inbox','deploys_held','backups_list','key_hygiene_settings','updates_status','admins_list'}),
 projects=frozenset({'list_projects','project_stats','project_members','access_list','create_project','project_archive','project_protect','project_limit',
  'project_member_set'}),
 keys=frozenset({'tokens_list','key_hygiene_settings','access_list','tokens_create','tokens_revoke','key_rotate','key_policy','key_nets_set','key_wake',
  'device_restrict','access_grant','guardrail_key_set'}),
 people=frozenset({'people_list','groups_list','person_add','person_set','person_offboard','sso_invite','group_add','group_set','group_remove',
  'group_member_set','group_project_set','guardrail_person_set','project_member_set'}),
 audit=frozenset({'audit_trail_list','audit_trail_export','audit_trail_verify','audit_trail_problems'}),
 metrics=frozenset())
API_OPS=frozenset({'admin_api_list','admin_api_create','admin_api_set','admin_api_revoke'})
API_NEVER=HUB_ACCOUNT_ONLY|OWNERS_ONLY|API_OPS|frozenset({'admin_role_set','project_delete','keys_revoke_all','checkpoint','patch_files','read_file','agent_ask_answer','agent_ask_allow',
 'get_project','restore_revision','hub_mode_set'})
assert not any(ops&API_NEVER for ops in API_SCOPE_OPS.values())
API_AUTH_OPS=('project_members','project_member_set','create_project')   # the hub names the caller as the portal ('web'), as server._rpc_args does
API_SERVER_ARGS={op:('auth',) for op in API_AUTH_OPS}   # arguments only the hub sets for these operations, refused from a caller
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS admin_api_keys(id TEXT PRIMARY KEY,label TEXT NOT NULL,hash TEXT UNIQUE NOT NULL,scopes TEXT NOT NULL,
  created REAL NOT NULL,created_by TEXT NOT NULL DEFAULT '',expires REAL,nets TEXT NOT NULL DEFAULT '[]',per_minute INTEGER NOT NULL DEFAULT 60,
  changed REAL,changed_by TEXT NOT NULL DEFAULT '',last_used REAL,last_address TEXT NOT NULL DEFAULT '')''')

def _ak_hash(value): return hashlib.sha256(value.encode()).hexdigest()
def _ak_by(actor): return 'the hub account' if not actor else str(actor.get('name') or 'an owner')[:120]
def _ak_label(v):
 if not isinstance(v,str) or not ' '.join(v.split()) or len(' '.join(v.split()))>API_LABEL_MAX: raise ValueError(f'A name of 1 to {API_LABEL_MAX} characters is required')
 return ' '.join(v.split())
def _ak_scopes(c,v):
 if not isinstance(v,list) or not v or not all(isinstance(s,str) for s in v): raise ValueError(f"scopes: a list of one or more of {', '.join(API_SCOPES)}")
 bad=[s for s in v if s not in API_SCOPES]
 if bad: raise ValueError(f"Unknown scope {bad[0]}: choose from {', '.join(API_SCOPES)}")
 if hub_mode(c)!='multi' and API_MULTI_ONLY&set(v): raise ValueError('The people scope is for a hub for more than one person (Settings, Teamwork, Hub mode)')
 return [s for s in API_SCOPES if s in v]
def _ak_expiry(c,days,now,new):
 """The end date for these days: None (no end date) only on a one-person hub; a multi-user hub always gets one."""
 multi=hub_mode(c)=='multi'; top=API_DAYS_MULTI if multi else API_DAYS_SINGLE
 if days is None:
  if multi and new: days=API_DAYS_DEFAULT_MULTI
  elif not new: return False   # unchanged
  else: return None
 if isinstance(days,bool) or not isinstance(days,int) or not 0<=days<=top: raise ValueError(f'days: whole days from 1 to {top}'+('' if multi else ', or 0 for no end date'))
 if days==0:
  if multi: raise ValueError(f'On a multi-user hub every admin API key has an end date: 1 to {API_DAYS_MULTI} days')
  return None
 return now+days*86400
def _ak_rate(v):
 if isinstance(v,bool) or not isinstance(v,int) or not 1<=v<=API_RATE_MAX: raise ValueError(f'per_minute: calls a minute from 1 to {API_RATE_MAX}')
 return v
def _ak_state(r,multi,now):
 if r['expires'] is not None and r['expires']<=now: return 'expired'
 if multi and r['expires'] is None: return 'needs an end date'
 return 'ok'
def _ak_view(r,multi,now):
 return dict(id=r['id'],label=r['label'],scopes=json.loads(r['scopes']),created=r['created'],created_by=r['created_by'],expires=r['expires'],
  networks=json.loads(r['nets']),per_minute=r['per_minute'],changed=r['changed'],changed_by=r['changed_by'],last_used=r['last_used'],
  last_address=r['last_address'],state=_ak_state(r,multi,now))
def _ak_alert(multi,title,body):
 """Multi-user: every destination (the admins alert). One-person hub: the keys alert, for a destination that wants it."""
 try:
  if multi: alert_admins(title,body)
  elif notify_wanted('keys'): notify_event('keys',title,body,open='#settings/security/access')
 except Exception: pass

# ---- the portal ---------------------------------------------------------------------------------------------------------------------------
def admin_api_list():
 """Admin (portal), read: the admin API keys (never their secrets) with their scopes, end date, networks, calls per minute, last use and state
 (ok, expired, or needs an end date on a multi-user hub), the scopes there are on this hub and what each allows, and the most days a key may
 live. Scripts call the hub's address plus /admin-api/v1 with Authorization: Bearer aia_... (docs/admin-api.md)."""
 now=time.time()
 with connect() as c:
  multi=hub_mode(c)=='multi'
  keys=[_ak_view(r,multi,now) for r in c.execute('SELECT * FROM admin_api_keys ORDER BY created')]
 return dict(mode='multi' if multi else 'single',keys=keys,max_keys=API_MAX_KEYS,max_days=API_DAYS_MULTI if multi else API_DAYS_SINGLE,end_date_required=multi,
  default_days=API_DAYS_DEFAULT_MULTI if multi else 0,scopes=[dict(id=s,text=API_SCOPE_TEXT[s],ops=sorted(API_SCOPE_OPS[s])) for s in API_SCOPES if multi or s not in API_MULTI_ONLY])
def admin_api_create(label: str,scopes: list,days: int | None=None,networks: list | None=None,per_minute: int=API_RATE_DEFAULT,_actor=None):
 """Admin (portal), owners, fresh sign-in: make an admin API key for a script. scopes: which of read, projects, keys, people (multi-user hubs),
 audit and metrics it may use. days: how long it works (a multi-user hub needs 1 to 365, 90 when left out; a one-person hub may leave it out
 for no end date). networks: where it may be used from, like a key's (addresses, ranges, local); empty for anywhere. per_minute: its calls a
 minute (1 to 600, default 60). The key is shown once: keep it in the script's secret store."""
 label=_ak_label(label); now=time.time(); rate=_ak_rate(per_minute); nets=_nets_clean(networks)
 secret=API_PREFIX+secrets.token_urlsafe(32); kid='ak_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  sc=_ak_scopes(c,scopes); expires=_ak_expiry(c,days,now,True); multi=hub_mode(c)=='multi'
  if c.execute('SELECT COUNT(*) FROM admin_api_keys').fetchone()[0]>=API_MAX_KEYS: raise ValueError(f'Up to {API_MAX_KEYS} admin API keys: revoke one first')
  if c.execute('SELECT 1 FROM admin_api_keys WHERE label=?',(label,)).fetchone(): raise ValueError('An admin API key with that name exists: choose another name')
  c.execute('INSERT INTO admin_api_keys(id,label,hash,scopes,created,created_by,expires,nets,per_minute) VALUES(?,?,?,?,?,?,?,?,?)',
   (kid,label,_ak_hash(secret),json.dumps(sc),now,_ak_by(_actor),expires,json.dumps(nets),rate))
 _ak_alert(multi,'New admin API key: '+label,f"{_ak_by(_actor)} made the admin API key {label} ({', '.join(sc)})"+(f", until {time.strftime('%Y-%m-%d',time.gmtime(expires))} UTC" if expires else ', with no end date')+'. If you did not expect it, revoke it (Settings, Security, Admin API).')
 return dict(id=kid,label=label,token=secret,scopes=sc,expires=expires,networks=nets,per_minute=rate)
def admin_api_set(id: str,label: str | None=None,scopes: list | None=None,days: int | None=None,networks: list | None=None,per_minute: int | None=None,_actor=None):
 """Admin (portal), owners, fresh sign-in: change an admin API key: its name, scopes, end date (days from now), networks (an empty list for
 anywhere) or calls per minute. The secret stays the same."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM admin_api_keys WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such admin API key')
  multi=hub_mode(c)=='multi'; changes=[]
  new=dict(label=r['label'],scopes=r['scopes'],expires=r['expires'],nets=r['nets'],per_minute=r['per_minute'])
  if label is not None:
   v=_ak_label(label)
   if v!=r['label'] and c.execute('SELECT 1 FROM admin_api_keys WHERE label=? AND id<>?',(v,id)).fetchone(): raise ValueError('An admin API key with that name exists: choose another name')
   if v!=r['label']: new['label']=v; changes.append(f'renamed from {r["label"]}')
  if scopes is not None:
   v=json.dumps(_ak_scopes(c,scopes))
   if v!=r['scopes']: new['scopes']=v; changes.append('scopes now '+', '.join(json.loads(v)))
  if days is not None:
   v=_ak_expiry(c,days,now,False); new['expires']=v
   changes.append(f"works until {time.strftime('%Y-%m-%d',time.gmtime(v))} UTC" if v else 'no end date')
  if networks is not None:
   v=json.dumps(_nets_clean(networks))
   if v!=r['nets']: new['nets']=v; changes.append('networks '+(', '.join(json.loads(v)) or 'anywhere'))
  if per_minute is not None:
   v=_ak_rate(per_minute)
   if v!=r['per_minute']: new['per_minute']=v; changes.append(f'{v} calls a minute')
  if not changes: return dict(_ak_view(r,multi,now),changed_now=False)
  c.execute('UPDATE admin_api_keys SET label=?,scopes=?,expires=?,nets=?,per_minute=?,changed=?,changed_by=? WHERE id=?',
   (new['label'],new['scopes'],new['expires'],new['nets'],new['per_minute'],now,_ak_by(_actor),id))
  out=_ak_view(c.execute('SELECT * FROM admin_api_keys WHERE id=?',(id,)).fetchone(),multi,now)
 _AK_CACHE.clear()
 _ak_alert(multi,'Admin API key changed: '+out['label'],f"{_ak_by(_actor)} changed the admin API key {out['label']}: "+'; '.join(changes)+'.')
 return dict(out,changed_now=True)
def admin_api_revoke(id: str,_actor=None):
 """Admin (portal), owners and security admins: revoke an admin API key. Scripts using it are refused at once; what they did stays."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT label FROM admin_api_keys WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such admin API key')
  c.execute('DELETE FROM admin_api_keys WHERE id=?',(id,)); multi=hub_mode(c)=='multi'
 _AK_CACHE.clear()
 _ak_alert(multi,'Admin API key revoked: '+r['label'],f"{_ak_by(_actor)} revoked the admin API key {r['label']}.")
 return dict(id=id,label=r['label'],revoked=True)

# ---- a script's call (hubweb/admin_api_web.py) -----------------------------------------------------------------------------------------------
_AK_CACHE={}; _AK_CACHE_LOCK=threading.Lock(); API_CACHE_SECONDS=30
_AK_CALLS={}; _AK_CALLS_LOCK=threading.Lock()
def admin_api_auth(secret,ip=''):
 """(key, why) for a presented secret: key is {id, label, scopes, multi} or None. why says why a known key may not be used now (expired, no end
 date on a multi-user hub, the wrong network), '' when it may. Looked up at most every 30 seconds per key; marks its use at most once a minute."""
 if not isinstance(secret,str) or not secret.startswith(API_PREFIX) or len(secret)>200: return None,''
 h=_ak_hash(secret); now=time.time()
 with _AK_CACHE_LOCK: hit=_AK_CACHE.get(h)
 if hit is None or now-hit[0]>API_CACHE_SECONDS:
  with connect() as c:
   r=c.execute('SELECT * FROM admin_api_keys WHERE hash=?',(h,)).fetchone()
   row=dict(r) if r else None; multi=hub_mode(c)=='multi'
  hit=(now,row,multi)
  with _AK_CACHE_LOCK:
   if len(_AK_CACHE)>1000: _AK_CACHE.clear()
   _AK_CACHE[h]=hit
 _,r,multi=hit
 if not r: return None,''
 key=dict(id=r['id'],label=r['label'],scopes=json.loads(r['scopes']),multi=multi,per_minute=r['per_minute'])
 if r['expires'] is not None and r['expires']<=now: return key,f"This admin API key ended on {time.strftime('%Y-%m-%d',time.gmtime(r['expires']))} UTC: an owner gives it a new end date or makes a new key (Settings, Security, Admin API)"
 if multi and r['expires'] is None: return key,'On a multi-user hub every admin API key needs an end date: an owner sets one (Settings, Security, Admin API)'
 nets=json.loads(r['nets'])
 if nets:
  addr=_ip(ip)
  if addr is None: return key,'This admin API key may be used only from set networks, and the hub could not tell which network this request came from'
  if not _net_match(addr,nets): return key,f'This admin API key may not be used from {addr}: its networks are set in the portal (Settings, Security, Admin API)'
 if not r['last_used'] or now-r['last_used']>60 or r['last_address']!=ip:
  with connect() as c: c.execute('UPDATE admin_api_keys SET last_used=?,last_address=? WHERE id=?',(now,str(ip)[:80],r['id']))
  r['last_used']=now; r['last_address']=ip
 return key,''
def admin_api_rate(key):
 """Count one call of this key; RateLimited when it is over its calls per minute."""
 now=time.monotonic()
 with _AK_CALLS_LOCK:
  times=[t for t in _AK_CALLS.get(key['id'],()) if now-t<60]
  if len(times)>=key['per_minute']:
   _AK_CALLS[key['id']]=times
   raise RateLimited(f"this admin API key is limited to {key['per_minute']} calls a minute",60-(now-times[0]))
  times.append(now); _AK_CALLS[key['id']]=times
def admin_api_ops_of(key):
 """The operations this key may call on this hub now: {op: scope}, the first scope that names it."""
 out={}
 for s in key['scopes']:
  if s in API_MULTI_ONLY and not key['multi']: continue
  for op in API_SCOPE_OPS.get(s,()): out.setdefault(op,s)
 return out
def admin_api_refusal(key,op):
 """'' when this key may call this operation, else why not (the answer is a 403)."""
 if op in API_NEVER: return 'Not through an admin API key: an owner does this in the portal'
 if op in admin_api_ops_of(key): return ''
 for s,ops in API_SCOPE_OPS.items():
  if op in ops:
   if s in API_MULTI_ONLY and not key['multi'] and s in key['scopes']: return f'The {s} scope works on a hub for more than one person only'
   return f'This admin API key does not have the {s} scope'
 return 'Not an operation the admin API offers (GET /admin-api/v1/ops lists them)'
def admin_api_actor(key):
 """What a multi-user hub's checks see: a narrower admin named for the key (hubstore/admins.py admin_preflight). None on a one-person hub."""
 return dict(user='',name='Admin API key '+key['label'],role='api',key=key['id']) if key['multi'] else None
def admin_api_preflight(key,op,args):
 """Before the call runs, on a multi-user hub: never on a hub admin, an admin's keys or the hub account's keys; keys it makes are people's."""
 if not key['multi']: return
 if op=='tokens_create' and not (isinstance(args,dict) and args.get('user')):
  raise Forbidden("On a multi-user hub an admin API key makes keys for people only: name whose key it is (user)")
 try: admin_preflight(admin_api_actor(key),op,args)
 except Forbidden as e: raise Forbidden(str(e).replace('only an owner changes','an admin API key never changes')) from None
def admin_api_whoami(key):
 """GET /admin-api/v1/whoami: this key's name, scopes (and which work on this hub now), end date, networks and calls a minute, and the hub mode."""
 with connect() as c:
  r=c.execute('SELECT * FROM admin_api_keys WHERE id=?',(key['id'],)).fetchone(); multi=hub_mode(c)=='multi'
 if not r: raise ValueError('No such admin API key')
 v=_ak_view(r,multi,time.time())
 return dict(id=v['id'],label=v['label'],scopes=v['scopes'],working_scopes=[s for s in v['scopes'] if multi or s not in API_MULTI_ONLY],expires=v['expires'],
  networks=v['networks'],per_minute=v['per_minute'],mode='multi' if multi else 'single')
def admin_api_count(key,outcome):
 """For the metrics: calls per key and outcome since the hub started."""
 with _AK_CALLS_LOCK:
  k=(key['label'],outcome); API_CALL_COUNTS[k]=API_CALL_COUNTS.get(k,0)+1
API_CALL_COUNTS={}

# ---- metrics ----------------------------------------------------------------------------------------------------------------------------
_AK_METRICS={'at':0.0,'families':None}; _AK_METRICS_LOCK=threading.Lock(); API_METRICS_SECONDS=15
def _ak_fam(name,kind,text,samples): return dict(name=name,type=kind,help=text,samples=samples)
def _ak_one(c,sql,*a):
 try: return c.execute(sql,a).fetchone()[0] or 0
 except Exception: return None
def _ak_groups(c,sql):
 try: return [(str(k or 'unknown'),n) for k,n in c.execute(sql)]
 except Exception: return []
def admin_api_metrics_db():
 """The hub's own gauges, gathered at most every 15 seconds (scrapes in between get the same numbers). Counts and times only."""
 with _AK_METRICS_LOCK:
  if _AK_METRICS['families'] is not None and time.monotonic()-_AK_METRICS['at']<API_METRICS_SECONDS: return _AK_METRICS['families']
 from hubstore.status import hub_status
 from hubstore.approvals import approvals_inbox
 s=hub_status(include_storage=True); fam=[]; g=lambda name,text,value,labels=None: fam.append(_ak_fam(name,'gauge',text,[('',labels or {},value)]))
 g('aihub_uptime_seconds','Seconds since the hub started',s.get('uptime',0))
 g('aihub_database_bytes','Size of the hub database and its write-ahead log',s.get('db_bytes',0))
 g('aihub_disk_free_bytes','Free space on the disk that holds the hub data',s.get('free_bytes',0))
 fam.append(_ak_fam('aihub_projects','gauge','Projects on the hub',[('',{'state':'active'},s.get('projects',0)-s.get('archived',0)),('',{'state':'archived'},s.get('archived',0))]))
 g('aihub_revisions','Saved revisions across every project',s.get('checkpoints',0))
 g('aihub_stored_files','Distinct stored files (identical files are stored once)',s.get('blobs',0))
 for k,text in (('file_bytes','Bytes of every stored file version'),('file_bytes_latest',"Bytes of every project's latest files"),('upload_bytes','Bytes of uploads not finished yet')):
  if k in s: g('aihub_'+k,text,s[k])
 g('aihub_keys','Keys of computers, apps and people',s.get('devices',0))
 g('aihub_keys_seen_24h','Keys used in the last 24 hours',s.get('devices_seen_24h',0))
 g('aihub_tasks_waiting','Quick tasks and deploys waiting or running on computers',s.get('tasks_pending',0))
 g('aihub_tasks_failed_7d','Device tasks of the last 7 days that failed and have not worked since',s.get('tasks_failed_7d',0))
 g('aihub_handoffs_waiting','Handoffs not picked up yet',s.get('handoffs_pending',0))
 g('aihub_skills','Skills in the skill store',s.get('skills',0))
 g('aihub_memories','Project and hub-wide memories',s.get('memories',0))
 b=s.get('backup') or {}; o=s.get('offsite') or {}
 g('aihub_backup_enabled','1 when scheduled database backups are on',1 if b.get('enabled') else 0)
 g('aihub_backup_last_success_timestamp_seconds','When the last good backup finished (Unix time, 0 for never)',b.get('last_ok') or 0)
 g('aihub_backups_kept','Database backups kept on the hub',b.get('count',0))
 g('aihub_offsite_enabled','1 when off-disk backup copies are on',1 if o.get('enabled') else 0)
 g('aihub_offsite_last_success_timestamp_seconds','When the last good off-disk copy was made (Unix time, 0 for never)',o.get('last_ok') or 0)
 levels={}
 for a in s.get('alerts') or []: levels[a.get('level','info')]=levels.get(a.get('level','info'),0)+1
 fam.append(_ak_fam('aihub_alerts','gauge','Alerts that need attention now, by level',[('',{'level':lv},levels.get(lv,0)) for lv in sorted({'error','warn',*levels})]))
 try: waiting=approvals_inbox()['waiting']
 except Exception: waiting=[]
 kinds={}
 for w in waiting: kinds[w.get('kind','other')]=kinds.get(w.get('kind','other'),0)+1
 fam.append(_ak_fam('aihub_approvals_waiting','gauge','Items waiting for an admin\'s yes, by kind',[('',{'kind':k},kinds.get(k,0)) for k in sorted({'deploy','removal',*kinds})]))
 with connect() as c:
  multi=hub_mode(c)=='multi'
  g('aihub_multi_user','1 on a hub for more than one person',1 if multi else 0)
  g('aihub_agents_stopped','1 while the stop switch stops every agent',1 if _stop(c) else 0)
  fam.append(_ak_fam('aihub_agents','gauge','Agents on the Agents now panel, by state',[('',{'state':k},n) for k,n in _ak_groups(c,'SELECT state,COUNT(*) FROM agent_status GROUP BY state ORDER BY state')]))
  for name,text,sql in (('aihub_locks','Active file and section locks',"SELECT COUNT(*) FROM locks WHERE state='active'"),
                        ('aihub_intents_open','Open scratchpad intents',"SELECT COUNT(*) FROM scratch WHERE kind='intent' AND closed IS NULL"),
                        ('aihub_reviews_waiting','Skill and memory changes waiting for review','SELECT COUNT(*) FROM content_reviews'),
                        ('aihub_admin_api_keys','Admin API keys','SELECT COUNT(*) FROM admin_api_keys')):
   v=_ak_one(c,sql)
   if v is not None: g(name,text,v)
  fam.append(_ak_fam('aihub_board_tasks','gauge','Agent board tasks, by status',[('',{'status':k},n) for k,n in _ak_groups(c,'SELECT status,COUNT(*) FROM board_tasks GROUP BY status ORDER BY status')]))
  if multi:
   fam.append(_ak_fam('aihub_people','gauge','People on the hub',[('',{'state':'active'},_ak_one(c,'SELECT COUNT(*) FROM users WHERE disabled IS NULL') or 0),('',{'state':'disabled'},_ak_one(c,'SELECT COUNT(*) FROM users WHERE disabled IS NOT NULL') or 0)]))
   v=_ak_one(c,'SELECT COUNT(*) FROM hub_admins')
   if v is not None: g('aihub_admins','Hub admins (every role)',v)
 with _AK_METRICS_LOCK: _AK_METRICS['families']=fam; _AK_METRICS['at']=time.monotonic()
 return fam
def _ak_esc(v): return str(v).replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')
def _ak_num(v):
 if isinstance(v,bool): return '1' if v else '0'
 if isinstance(v,int): return str(v)
 v=float(v)
 if math.isnan(v): return 'NaN'
 if math.isinf(v): return '+Inf' if v>0 else '-Inf'
 return repr(v) if v!=int(v) or abs(v)>=1e15 else str(int(v))
def metrics_text(families,openmetrics=False):
 """The families in the Prometheus text format (0.0.4), or OpenMetrics 1.0 with openmetrics true. A family: {name, type (gauge, counter,
 summary or info), help, samples: [(suffix, labels, value)]}; a counter's name ends in _total, an info's in _info, as written in either format."""
 out=[]
 for f in families:
  name,kind=f['name'],f['type']
  if openmetrics:
   base=name[:-6] if kind=='counter' and name.endswith('_total') else name[:-5] if kind=='info' and name.endswith('_info') else name
  else: base=name; kind='gauge' if kind=='info' else kind
  out.append(f"# HELP {base} {f['help'].replace(chr(92),chr(92)*2).replace(chr(10),' ')}"); out.append(f'# TYPE {base} {kind}')
  for suffix,labels,value in f['samples']:
   sample=(name if suffix=='' else base+suffix) if not openmetrics or kind not in ('counter','info') else name
   lab=','.join(f'{k}="{_ak_esc(v)}"' for k,v in sorted(labels.items()))
   out.append(f"{sample}{'{'+lab+'}' if lab else ''} {_ak_num(value)}")
 if openmetrics: out.append('# EOF')
 return '\n'.join(out)+'\n'
