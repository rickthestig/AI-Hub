"""Key hygiene (hub 1.51.0): how long keys live and their reminders, replacing a key, the networks a key may be used from, each key's last
use, and revoking every key of a person at once. The settings, the tables and the lifetime check that tokens.token_auth makes are in
hubstore/key_life.py (it comes before tokens); this module comes last (store.py MODULES).

Longest life (Settings, Security, Key hygiene). The owner, or a security admin, sets how long a computer's key may be used (max_days) and how
long an approved app may stay connected (app_max_days); on a multi-user hub also a shorter life for people's keys and apps. Past it the key
check turns the key away (401), and an app's renewal is refused, so it must be connected again. Reminders go to the 'keys' alert (the owner's
destinations and, on a multi-user hub, the key's person's own) remind_days before, again within the last day, and once when it stopped.

Replacing a key. key_rotate (the portal, Connections, Replace key) makes a new key with the old one's name, permissions, projects, computer
binding, modes, guardrails and network limit, and shows its secret once; or, with mode 'ask', the computer's own AI Hub client (aihub-1.22.0
or later) replaces it at its next check-in (device_register answers rotate) with key_rotate_own, and nobody sees the new secret. A client also
does that by itself a day before the reminder would go, so a computer that checks in never needs one. The old key keeps working until ten
minutes after the new one is first used (so a request it already started can finish), or until its grace ends: 7 days for a key made in the
portal, a day for one the computer made. Then its pending work, locks and open intents move to the new key and it is revoked. Everything else
that names the key (the board's roster, followed skills, checks, scheduled tests, allowed computers) follows it too (hubstore/key_moves.py, 1.237.0). A key the
computer made but never used (it could not save it) is dropped instead, and the old key stays. Apps renew their own key every hour, so an app is never replaced: it is
revoked and connected again.

Networks. A key may be limited to some networks (key_nets_set: addresses in CIDR form, 'local' for the local network, 'anthropic' for
Anthropic's published addresses, which Claude's connectors call from); on a multi-user hub people_nets limits every person's keys and apps.
The Guard (server.py) checks each request from a key that has a limit; a refusal is a 403 and an audit trail entry. The address is the
proxy's X-Real-IP when the connection came from the local network (the hub's own proxy) and the connection's own otherwise, and behind
Cloudflare the caller's own (CF-Connecting-IP, believed only from Cloudflare's addresses).

Last use. The Guard records each key's last use, with its address and network, at most once a minute (or when the address changes); the
portal's Connections, the People page and a person's own page show it.

Revoke all. keys_revoke_all revokes every key and app of a person (People) without disabling them: their computers' keys, their apps with
the app's renewal grant, their team sign-in portal key, which signs every browser of theirs out (they can sign in again), and a computer
sign-in approved for them that was not collected yet. With no person it revokes the hub account's own keys (on a one-person hub, every key);
the portal's own sign-in stays. Without confirm it changes nothing and lists what would go, with the home computers whose deploys would stop.
A person revokes all of their own computers and apps on their page (keys_revoke_own). Every change is in the audit trail."""
import ipaddress, json, re, secrets, sqlite3, threading, time
from hubstore.admins import admin_name
from hubstore.audit_trail import audit_trail_record
from hubstore.db import connect
from hubstore.faults import loop_failed, loop_ok
from hubstore.formats import _info
from hubstore.key_life import KH_DAY, KH_MAX_DAYS, KH_REMIND_MAX, _hygiene_view, _kh, _kh_person, _kh_saved, _kind, _life, _nets_of
from hubstore.key_moves import _key_moves, _km_is, key_moves_repair, key_moves_used
from hubstore.key_networks import CLOUDFLARE, LOCAL, SERVICES, _ip, _within, key_network_of
from hubstore.notify_events import alert_key_due, alert_keys_revoked
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode
from hubstore.tokens import _hash_token, tokens_revoke_in
from hubstore.users import _row

KH_GRACE=7*KH_DAY        # a key replaced in the portal: the old one works this long, or until soon after the new one is used
KH_SELF_GRACE=KH_DAY     # a key a computer replaced by itself
KH_AFTER_USE=600         # once the new key is used, the old one works this much longer (then key_hygiene_tick retires it)
KH_NETS_MAX=20
NET_WORDS={'local':'the local network','anthropic':SERVICES[0][1]}
_ANTHROPIC=SERVICES[0][2]
# Copied to the new key when a key is replaced: (table, the column that names the key). What follows it later is in hubstore/key_moves.py.
COPIED=(('token_users','token'),('homes','device'),('grants','device'),('client_modes','device'),('guardrail_rules','subject'),('inbox_rules','receiver'),
 ('routing_receivers','device'),('key_networks','key'),('key_net_limits','key'),('deploy_heads','target'),('approval_grants','key'))
# Moved to the new key when the old one is retired: (table, column, the rows' condition). Work in progress and its history stay with the computer.
MOVED=(('tasks','target',"status IN ('pending','running','held')"),('handoffs','from_device','1'),('handoffs','to_device','1'),
 ('prompt_handoffs','from_device','1'),('prompt_handoffs','to_device','1'),('prompt_handoffs','claimed_by','1'),('prompt_handoffs','routed_to','1'),
 ('locks','key',"state='active'"),('scratch','key','closed IS NULL'),('routines','target','1'),
 ('later_sends','target',"state NOT IN ('sent','sending')"))   # 1.242.0: what is kept for later goes to the computer's new key (hubstore/send_later.py)

# ---- settings ----------------------------------------------------------------------------------------------------------------------------
SELF_ROTATE_CLIENT=(1,22,0)   # the first AI Hub client that replaces its own key (client/aihub.py rotate_key)
def _client_before(client,version):
 """True when a computer's reported client (aihub-1.21.0) is older than version, or unknown."""
 parts=re.findall(r'\d+',str(client or ''))[:3]
 return not parts or tuple(int(x) for x in parts+['0']*(3-len(parts)))<version
def _days(name,v,top=KH_MAX_DAYS):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or v!=int(v) or not 0<=v<=top: raise ValueError(f'{name}: whole days from 0 (off) to {top}')
 return int(v)
def _net_entry(v):
 if not isinstance(v,str) or not v.strip() or len(v)>60: raise ValueError('Each network is an address or a range such as 203.0.113.0/24, or local or anthropic')
 v=v.strip().lower()
 if v in NET_WORDS: return v
 try: n=ipaddress.ip_network(v,strict=False)
 except ValueError: raise ValueError(f'{v} is not an address or a range: write it as 203.0.113.0/24, 2001:db8::/48, local or anthropic') from None
 if n.prefixlen==0: raise ValueError(f'{v} allows every address: leave the list empty instead')
 return str(n)
def _nets_clean(nets):
 if nets is None: return []
 if not isinstance(nets,list) or len(nets)>KH_NETS_MAX: raise ValueError(f'networks: a list of up to {KH_NETS_MAX}')
 out=[]
 for v in nets:
  e=_net_entry(v)
  if e not in out: out.append(e)
 return out
def _net_match(ip,nets):
 for n in nets:
  if n=='local':
   if _within(ip,LOCAL): return True
  elif n=='anthropic':
   if _within(ip,_ANTHROPIC): return True
  else:
   try: net=ipaddress.ip_network(n)
   except ValueError: continue
   if ip.version==net.version and ip in net: return True
 return False
def key_hygiene_settings():
 """Admin (portal), read: the key hygiene settings (Settings, Security, Key hygiene) and where the keys stand: max_days (a computer's key),
 app_max_days (an approved app), remind_days, since (when a longest life was last set), and on a multi-user hub people_max_days and
 people_nets; due (keys to replace soon), stopped (keys past their longest life), old_clients (computers whose AI Hub client is older than
 aihub-1.22.0, so cannot replace their own key), limited (how many keys have a network limit), replacing (keys being replaced)."""
 now=time.time()
 with connect() as c:
  saved=_kh_saved(c); multi=hub_mode(c)=='multi'
  rows=c.execute("SELECT id,label,info FROM tokens WHERE id NOT LIKE 'ps\\_%' ESCAPE '\\' ORDER BY label").fetchall()
  view=_hygiene_view(c,[r['id'] for r in rows],now)
 infos={r['id']:_info(r['info']) for r in rows}   # a key no computer has used yet reports nothing and is left out
 old=[r['label'] for r in rows if _kind(r['id'])=='computer' and infos[r['id']] and _client_before(infos[r['id']].get('client'),SELF_ROTATE_CLIENT)]
 due=[dict(id=r['id'],label=r['label'],kind=_kind(r['id']),replace_by=view[r['id']]['replace_by']) for r in rows if view.get(r['id'],{}).get('replace_state')=='due']
 stopped=[dict(id=r['id'],label=r['label'],kind=_kind(r['id']),replace_by=view[r['id']]['replace_by']) for r in rows if view.get(r['id'],{}).get('replace_state')=='stopped']
 out=dict(max_days=saved['max_days'],app_max_days=saved['app_max_days'],remind_days=saved['remind_days'],since=saved['since'] or None,multi=multi,
  due=due,stopped=stopped,old_clients=old,limited=sum(1 for v in view.values() if v.get('networks')),replacing=sum(1 for v in view.values() if v.get('replaced')))
 if multi: out.update(people_max_days=saved['people_max_days'],people_nets=saved['people_nets'])
 return out
def key_hygiene_set(max_days: int | None=None,app_max_days: int | None=None,remind_days: int | None=None,people_max_days: int | None=None,people_nets: list | None=None):
 """Admin (portal): change the key hygiene settings (leave one out to keep it). max_days: the longest a computer's key may be used, in days (0:
 no limit). app_max_days: the longest an approved app stays connected before it must be connected again (0: no limit). remind_days: how long
 before a key stops its reminder goes (0: none). Multi-user hubs only: people_max_days, a shorter longest life for people's keys and apps,
 and people_nets, the networks people's keys and apps must be used from (addresses or ranges such as 203.0.113.0/24, local or anthropic).
 A new or changed longest life counts from now for every key that already exists, so no key stops at once."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_kh_saved(c); multi=hub_mode(c)=='multi'; before=dict(s)
  if (people_max_days is not None or people_nets is not None) and not multi:
   raise ValueError("People's key settings are for a hub for more than one person (Settings, Teamwork, Hub mode)")
  if max_days is not None: s['max_days']=_days('max_days',max_days)
  if app_max_days is not None: s['app_max_days']=_days('app_max_days',app_max_days)
  if remind_days is not None: s['remind_days']=_days('remind_days',remind_days,KH_REMIND_MAX)
  if people_max_days is not None: s['people_max_days']=_days('people_max_days',people_max_days)
  if people_nets is not None: s['people_nets']=_nets_clean(people_nets)
  life=('max_days','app_max_days','people_max_days')
  if any(s[k]!=before[k] for k in life):
   s['since']=time.time() if any(s[k] for k in life) else 0
   c.execute('UPDATE key_life SET stage=0')   # the deadlines moved: the reminders start again
  elif s['remind_days']!=before['remind_days']: c.execute('UPDATE key_life SET stage=0')
  c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('key_hygiene',?)",(json.dumps(s,sort_keys=True),))
 _nets_changed()
 return key_hygiene_settings()

# ---- networks ----------------------------------------------------------------------------------------------------------------------------
_NL={'any':False,'at':-1e9}; NL_TTL=30
def _nets_changed(): _NL['at']=-1e9
def key_nets_on():
 """For the Guard, with no database work: whether any key, or people's keys, have a network limit; None when it must be read again
 (key_nets_load, at most every NL_TTL seconds, and at once after a change here)."""
 if time.monotonic()-_NL['at']>NL_TTL: return None
 return _NL['any']
def key_nets_load():
 try:
  with connect() as c: on=bool(c.execute('SELECT 1 FROM key_net_limits LIMIT 1').fetchone()) or bool(_kh(c)['people_nets'])
 except sqlite3.OperationalError: return True   # unknown: check each key (key_net_refusal) rather than let one through
 _NL.update(any=on,at=time.monotonic())
 return on
def key_request_ip(peer,real='',forwarded=''):
 """The address a key's request came from, as text ('' when it cannot be told). real: the proxy's X-Real-IP, believed when the connection
 itself came from the local network (the hub's own proxy) or from no address at all (a socket); forwarded: CF-Connecting-IP, believed only
 when the address is one of Cloudflare's."""
 p=_ip(peer)
 ip=_ip(real) if real and (p is None or _within(p,LOCAL)) else p
 if ip is not None and _within(ip,CLOUDFLARE):
  f=_ip(forwarded)
  if f is not None: ip=f
 return str(ip) if ip is not None else ''
def key_net_refusal(key,ip):
 """'' when this key may be used from this address, else why not (the Guard answers 403 and the audit trail records it)."""
 with connect() as c:
  own=_nets_of(c,key); people=_kh(c)['people_nets'] if _kh_person(c,key) else []
 if not own and not people: return ''
 addr=_ip(ip)
 if addr is None: return 'This key may be used only from set networks, and the hub could not tell which network this request came from'
 if own and not _net_match(addr,own): return f'This key may not be used from {addr}: its networks are set in the portal (Connections, Networks)'
 if people and not _net_match(addr,people): return f"People's keys may not be used from {addr} (Settings, Security, Key hygiene)"
 return ''
def key_nets_set(id: str,networks: list,confirm: bool=False,_actor=None):
 """Admin (portal): the networks a key or app may be used from: addresses or ranges such as 203.0.113.0/24 or 2001:db8::/48, local (the
 local network) or anthropic (Anthropic's servers, where Claude's connectors call from). An empty list lets it be used from anywhere again.
 When the key was last used from an address the new list leaves out, nothing is saved and the answer says so (saved false, warning):
 call again with confirm true to save it anyway."""
 if not isinstance(id,str) or not id: raise ValueError('Name a key')
 if not isinstance(confirm,bool): raise ValueError('confirm must be true or false')
 nets=_nets_clean(networks); by=admin_name(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT label FROM tokens WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('Unknown key')
  if _kind(id)=='portal': raise ValueError("A person's team sign-in is not limited by network here: their sign-in provider decides where they may sign in from")
  last=c.execute('SELECT address FROM key_use WHERE key=?',(id,)).fetchone()
  addr=_ip(last[0]) if last and last[0] else None
  if nets and addr is not None and not _net_match(addr,nets) and not confirm:
   return dict(saved=False,id=id,networks=nets,warning=f"{r['label']} was last used from {addr}, which this list leaves out: it would stop working there. Save again to confirm.")
  if nets: c.execute('INSERT OR REPLACE INTO key_net_limits(key,nets,set_at,set_by) VALUES(?,?,?,?)',(id,json.dumps(nets),time.time(),by))
  else: c.execute('DELETE FROM key_net_limits WHERE key=?',(id,))
 _nets_changed()
 return dict(saved=True,id=id,networks=nets)

# ---- last use, and a replacement's first use ----------------------------------------------------------------------------------------------
_KU={}; _KU_LOCK=threading.Lock(); KU_EVERY=60; KU_CACHE_MAX=20000
def key_use_due(key,ip):
 """For the Guard, with no database work: whether this key's use should be recorded now (once a minute, or when its address changed)."""
 t=_KU.get(key)
 return t is None or t[1]!=ip or time.monotonic()-t[0]>KU_EVERY
def key_use_forget():
 with _KU_LOCK: _KU.clear()
def key_use_seen(key,ip=''):
 """Record a key's use (when, from which address and network). A new key's first use ends the key it replaces KH_AFTER_USE seconds later
 (a request the old key already started, such as a long upload in another program on that computer, can finish). Never raises."""
 if not isinstance(key,str) or not key or key=='web': return
 try:
  net=key_network_of(ip)[0] if ip else ''
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   if not c.execute('SELECT 1 FROM tokens WHERE id=?',(key,)).fetchone(): return
   first=c.execute("SELECT old FROM key_rotations WHERE new=? AND NOT EXISTS(SELECT 1 FROM key_moved m WHERE m.old=key_rotations.old AND m.new=key_rotations.new AND m.what='used')",(key,)).fetchone()   # 1.237.0: written with the copy itself, so one that failed goes again at the next request
   c.execute('INSERT INTO key_use(key,at,address,net) VALUES(?,?,?,?) ON CONFLICT(key) DO UPDATE SET at=excluded.at,address=excluded.address,net=excluded.net',
    (key,time.time(),str(ip or '')[:80],net))
   c.execute('UPDATE key_rotations SET grace_until=min(grace_until,?) WHERE new=?',(time.time()+KH_AFTER_USE,key))   # the old key goes soon after (key_hygiene_tick)
  if first: key_moves_used(first[0],key)   # 1.237.0: before this first request is answered, so a skill sync does not find an empty list
  with _KU_LOCK:
   if len(_KU)>=KU_CACHE_MAX: _KU.clear()
   _KU[key]=(time.monotonic(),ip)
 except Exception: pass

# ---- replacing a key ---------------------------------------------------------------------------------------------------------------------
def _cols(c,table):
 """The table's columns, without an INTEGER PRIMARY KEY (a copied row gets its own); [] for a table this hub has not made."""
 try: return [r[1] for r in c.execute(f'PRAGMA table_info("{table}")') if not (r[5] and str(r[2]).upper()=='INTEGER')]
 except sqlite3.OperationalError: return []
def _replace_in(c,old,by,how,grace):
 """Make the key that replaces `old`, inside the caller's transaction: (the new key's id, its secret, its name)."""
 r=c.execute('SELECT * FROM tokens WHERE id=?',(old,)).fetchone()
 if not r: raise ValueError('Unknown key')
 kind=_kind(old)
 if kind=='app': raise ValueError('An app renews its own key every hour, so it is never replaced: to start it afresh, revoke it and connect the app again')
 if kind=='portal': raise ValueError("A person's team sign-in key is not replaced: revoke all their keys (People) to sign them out everywhere")
 pending=c.execute('SELECT new FROM key_rotations WHERE old=?',(old,)).fetchone()
 if pending and _km_is(c,old,pending[0],'used'): _key_moves(c,pending[0],old)   # 1.237.0: it was used, so what had followed it comes back first and follows the next one
 if pending: tokens_revoke_in(c,pending[0])   # a replacement never used (its computer did not save it, or the secret was lost): this one takes its place
 token='aih_'+secrets.token_urlsafe(40); new=secrets.token_hex(8); now=time.time()
 c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',(new,r['label'],_hash_token(token),now))
 c.execute('UPDATE tokens SET fingerprint=?,info=?,enrolled=?,restricted=?,read_only=?,no_publish=?,expires=? WHERE id=?',
  (r['fingerprint'],r['info'],r['enrolled'],r['restricted'],r['read_only'],r['no_publish'],r['expires'],new))
 for table,col in COPIED:
  cols=_cols(c,table)
  if col not in cols: continue
  rest=[x for x in cols if x!=col]
  names=','.join(f'"{x}"' for x in rest)
  c.execute(f'INSERT OR IGNORE INTO "{table}"("{col}"{","+names if names else ""}) SELECT ?{","+names if names else ""} FROM "{table}" WHERE "{col}"=?',(new,old))
 c.execute('INSERT OR REPLACE INTO key_rotations(old,new,at,made_by,grace_until,how) VALUES(?,?,?,?,?,?)',(old,new,now,str(by)[:120],now+grace,how))
 if how!='computer': c.execute('UPDATE key_life SET ask=NULL WHERE key=?',(old,))   # the owner replaced it: their ask is answered (a computer's own stays, so a key it never used is asked for again)
 return new,token,r['label']
def _retire_in(c,old,new):
 """The replaced key goes, inside the caller's transaction: its work in progress, locks and open intents move to the new key first."""
 r=c.execute('SELECT label FROM tokens WHERE id=?',(old,)).fetchone()
 if not r: c.execute('DELETE FROM key_rotations WHERE old=?',(old,)); return None
 if new and c.execute('SELECT 1 FROM tokens WHERE id=?',(new,)).fetchone():
  from hubstore.work_sum import ws_forget
  ws_forget(c,'claimed_by=?',(old,))   # 1.275.0: what the Work Log keeps of finished work names the key too, and is made again (hubstore/work_sum.py)
  for table,col,where in MOVED:
   if col in _cols(c,table): c.execute(f'UPDATE "{table}" SET "{col}"=? WHERE "{col}"=? AND {where}',(new,old))
  from hubstore.agent_keys import _agent_keys_move
  _agent_keys_move(c,old,new)   # 1.115.0: the computer's agents keep their own keys, now under the new key
  from hubstore.provenance import _pv_signers_move
  _pv_signers_move(c,old,new)   # 1.128.0: and its registered signing keys (hubstore/provenance.py)
  _key_moves(c,old,new)   # 1.237.0: and everything else that names it (hubstore/key_moves.py)
  c.execute('UPDATE key_rotations SET new=? WHERE new=?',(new,old))   # one replaced twice: the key before this one, still waiting to retire, gives way to the newest
 tokens_revoke_in(c,old)
 return dict(old=old,label=r['label'])
def _replace(id,mode,by):
 if mode not in ('now','ask'): raise ValueError("mode: now (a new key now, shown once) or ask (the computer replaces its own key)")
 if not isinstance(id,str) or not id: raise ValueError('Name a key')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if mode=='ask':
   r=c.execute('SELECT label FROM tokens WHERE id=?',(id,)).fetchone()
   if not r: raise ValueError('Unknown key')
   if _kind(id)!='computer': raise ValueError("Only a computer's key is replaced by its computer: an app is connected again instead")
   if c.execute('SELECT 1 FROM key_rotations WHERE old=?',(id,)).fetchone(): raise ValueError(f"{r['label']} is already being replaced: use the new key, or replace it now")
   c.execute('INSERT INTO key_life(key,ask) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET ask=excluded.ask',(id,time.time()))
   return dict(state='asked',id=id,label=r['label'])
  new,token,label=_replace_in(c,id,by,'portal',KH_GRACE)
 return dict(state='replaced',id=new,token=token,label=label,replaces=id,old_works_until=time.time()+KH_GRACE)
def key_rotate(id: str,mode: str='now',_actor=None):
 """Admin (portal): replace a computer's key. mode now: a new key with the same name, permissions, projects, computer, modes, guardrails
 and networks, its secret shown once (put it in that computer's AI Hub config); the old key keeps working until ten minutes after the new one
 is first used, or for 7 days. mode ask: the computer's AI Hub client (1.22.0 or later) replaces its own key at its next check-in (within ten minutes),
 and nobody sees the new secret. An app is never replaced: revoke it and connect it again."""
 return _replace(id,mode,admin_name(_actor))
def key_rotate_person(user,id,mode='now'):
 """A person replaces one of their own computers' keys on their page (hubweb/sso_ops.py me_key_rotate checks that it is theirs)."""
 with connect() as c: name=_row(c,user)['name']
 return _replace(id,mode,name)
def key_rotate_own(device_id):
 """Device: replace this computer's own key (AI Hub client 1.22.0: when device_register answers rotate, or `aihub.py rotate-key`). The answer
 carries the new key once (token): save it in place of the old one. The old key keeps working until ten minutes after the new one is first used, or for a day."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  new,token,label=_replace_in(c,device_id,'the computer itself','computer',KH_SELF_GRACE)
 return dict(id=new,token=token,label=label,replaces=device_id)

# ---- revoke every key of a person ---------------------------------------------------------------------------------------------------------
def _held_keys(c,user,portal=True):
 if user: rows=c.execute('SELECT t.id,t.label FROM tokens t JOIN token_users u ON u.token=t.id WHERE u.user=? ORDER BY t.label',(user,))
 else: rows=c.execute("SELECT id,label FROM tokens WHERE id NOT IN (SELECT token FROM token_users) AND id NOT LIKE 'ps\\_%' ESCAPE '\\' ORDER BY label")
 return [dict(id=r['id'],label=r['label'],kind=_kind(r['id'])) for r in rows if portal or _kind(r['id'])!='portal']
def _approved_signins(c,user):
 try:
  if user: return c.execute("SELECT COUNT(*) FROM token_users k JOIN device_requests r ON 'req:'||r.device_hash=k.token WHERE k.user=? AND r.state='approved'",(user,)).fetchone()[0]
  return c.execute("SELECT COUNT(*) FROM device_requests WHERE state='approved' AND 'req:'||device_hash NOT IN (SELECT token FROM token_users)").fetchone()[0]
 except sqlite3.OperationalError: return 0   # made by hubweb/device_signin.py
def _plan(c,keys,user):
 homes={}
 for k in keys:
  for r in c.execute('SELECT p.name,h.project FROM homes h LEFT JOIN projects p ON p.id=h.project WHERE h.device=?',(k['id'],)): homes.setdefault(k['label'],[]).append(r['name'] or r['project'])
 sessions=c.execute('SELECT COUNT(*) FROM sso_sessions WHERE user=?',(user,)).fetchone()[0] if user and any(k['kind']=='portal' for k in keys) else 0
 warnings=[f"{label} deploys {', '.join(sorted(p))}: deploys there stop until that computer is signed in again." for label,p in sorted(homes.items())]
 return dict(computers=[k['label'] for k in keys if k['kind']=='computer'],apps=[k['label'] for k in keys if k['kind']=='app'],
  portal=any(k['kind']=='portal' for k in keys),sessions=sessions,signins=_approved_signins(c,user),count=len(keys),warnings=warnings)
def _revoke_in(c,keys,user):
 ids=[k['id'] for k in keys]; now=time.time()
 if ids:
  marks=','.join('?'*len(ids))
  for sql,args in ((f"UPDATE handoffs SET status='cancelled' WHERE status='pending' AND (from_device IN ({marks}) OR to_device IN ({marks}))",(*ids,*ids)),
    (f"UPDATE prompt_handoffs SET status='cancelled',finished=? WHERE status IN ('pending','claimed') AND (from_device IN ({marks}) OR to_device IN ({marks}) OR claimed_by IN ({marks}) OR routed_to IN ({marks}))",(now,*ids,*ids,*ids,*ids))):
   try: c.execute(sql,args)
   except sqlite3.OperationalError: pass
 for k in keys:
  try: c.execute('DELETE FROM oauth_grants WHERE token_id=?',(k['id'],))   # the app's renewal grant (hubweb/oauth_store.py)
  except sqlite3.OperationalError: pass
  tokens_revoke_in(c,k['id'])
 for sql,args in (("UPDATE device_requests SET state='denied' WHERE state='approved' AND 'req:'||device_hash IN (SELECT token FROM token_users WHERE user=?)",(user,)) if user else
                  ("UPDATE device_requests SET state='denied' WHERE state='approved' AND 'req:'||device_hash NOT IN (SELECT token FROM token_users)",()),):
  try: c.execute(sql,args)
  except sqlite3.OperationalError: pass
 if user and any(k['kind']=='portal' for k in keys): c.execute('DELETE FROM sso_sessions WHERE user=?',(user,))   # every browser of theirs signs out
 _nets_changed()
def keys_revoke_all(user: str='',confirm: bool=False,_actor=None):
 """Admin (portal): revoke every key and app at once, for a lost laptop or a leaked key. user: a person on a multi-user hub (People): their
 computers' keys, their apps, their team sign-in (every browser of theirs signs out; they can sign in again) and a computer sign-in approved
 for them but not collected yet. They are not disabled: offboarding (person_offboard) is for someone who leaves. With no user: the hub
 account's own keys and apps (on a one-person hub, every key); the portal's own sign-in stays, and only an owner does this. Without confirm
 nothing changes and the answer lists what would go (state preview, with warnings such as home computers whose deploys would stop)."""
 if not isinstance(user,str): raise ValueError('user must be a person id, or empty for the hub account')
 if not isinstance(confirm,bool): raise ValueError('confirm must be true or false')
 by=admin_name(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if user:
   if hub_mode(c)!='multi': raise ValueError("A person's keys are for a hub for more than one person: leave the person out to revoke the hub account's own keys")
   name=_row(c,user)['name']
  else:
   if _actor and _actor.get('role')!='owner': raise Forbidden("Only an owner revokes the hub account's own keys")
   name='the hub account'
  keys=_held_keys(c,user); plan=_plan(c,keys,user)
  if _actor and user and _actor.get('user')==user and plan['portal']: plan['warnings'].append('This signs you out of every browser too, this one included.')
  if not confirm: return dict(state='preview',user=user,name=name,**plan)
  _revoke_in(c,keys,user)
 alert_keys_revoked(name,len(keys),by,user)
 return dict(state='revoked',user=user,name=name,revoked=len(keys),computers=plan['computers'],apps=plan['apps'],signed_out=plan['portal'])
def keys_revoke_own(user,confirm=False):
 """A person on their own page: revoke all of their own computers' keys and apps at once (their sign-in in this browser stays)."""
 if not isinstance(confirm,bool): raise ValueError('confirm must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  name=_row(c,user)['name']; keys=_held_keys(c,user,portal=False); plan=_plan(c,keys,user)
  if not confirm: return dict(state='preview',**plan)
  _revoke_in(c,keys,user)
 alert_keys_revoked(name,len(keys),name,user)
 return dict(state='revoked',revoked=len(keys),computers=plan['computers'],apps=plan['apps'])
def key_hygiene_view(ids):
 """Per key id: last use, when to replace it, its networks and a replacement under way (a person's page, the apps list)."""
 with connect() as c: return _hygiene_view(c,list(ids))

# ---- background --------------------------------------------------------------------------------------------------------------------------
def key_hygiene_tick(now=None):
 """Every few minutes (hubweb/maintenance.py): retire the replaced keys whose grace ended, and send the reminders (once per stage: within
 remind_days, within the last day, stopped). Each key retires in a transaction of its own (1.237.0): one that fails is tried again at the next look
 and holds up nothing else; the background job "Replaced keys" says so (hubstore/faults.py)."""
 now=time.time() if now is None else now; sends=[]; retired=[]; kept=[]; failed=[]
 with connect() as c: ended=[r[0] for r in c.execute('SELECT old FROM key_rotations WHERE grace_until<=?',(now,)).fetchall()]
 for old in ended:
  try:
   with connect() as c:
    c.execute('BEGIN IMMEDIATE')
    r=c.execute('SELECT old,new,how FROM key_rotations WHERE old=? AND grace_until<=?',(old,now)).fetchone(); out=None; drop=False   # as it is now: it may have been replaced again
    if not r: continue
    if r['how']=='computer' and not c.execute('SELECT 1 FROM key_use WHERE key=? UNION SELECT 1 FROM tokens WHERE id=? AND last_seen IS NOT NULL',(r['new'],r['new'])).fetchone():
     tokens_revoke_in(c,r['new']); drop=True   # the computer never used the key it made (it could not save it): keep the old one, which asks again
    else:
     used=bool(c.execute('SELECT 1 FROM key_use WHERE key=?',(r['new'],)).fetchone())
     out=_retire_in(c,r['old'],r['new'])
   if drop: kept.append(r['old'])
   if out: retired.append(dict(out,new=r['new'],used=used))
  except Exception as e: failed.append(e)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM key_life WHERE key NOT IN (SELECT id FROM tokens)')
  s=_kh(c)
  if s['remind_days'] and (s['max_days'] or s['app_max_days'] or s['people_max_days']):
   replacing={r[0] for r in c.execute('SELECT old FROM key_rotations')}
   stages={r['key']:r['stage'] for r in c.execute('SELECT key,stage FROM key_life')}
   for r in c.execute("SELECT id,label,created FROM tokens WHERE id NOT LIKE 'ps\\_%' ESCAPE '\\'").fetchall():
    if r['id'] in replacing: continue
    life=_life(c,s,r)
    if not life or not life[2]: continue
    end,lead=life[1],life[2]
    stage=3 if now>=end else 2 if now>=end-min(KH_DAY,lead/2) else 1 if now>=end-lead else 0
    if stage>stages.get(r['id'],0):
     c.execute('INSERT INTO key_life(key,stage,reminded) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET stage=excluded.stage,reminded=excluded.reminded',(r['id'],stage,now))
     sends.append((r['id'],stage,end-now))
 for key,stage,left in sends: alert_key_due(key,stage,left)
 for r in retired: audit_trail_record('key_replaced',key=r['new'],target=r['label'],detail=dict(old=r['old'],why='the new key is in use' if r['used'] else 'its grace period ended'))
 for k in kept: audit_trail_record('key_replace_dropped',key=k,detail=dict(why='the computer never used the key it made, so it keeps its old one'))
 try:   # last: it reads the audit entries just written, and its trouble is no other key's
  repaired,trouble=key_moves_repair(); failed+=trouble
  for old,new in repaired: audit_trail_record('key_links_repaired',key=new,detail=dict(old=old,why='what still named a key replaced before hub 1.237.0 now names the key that took its place'))
 except Exception as e: failed.append(e)
 if failed: loop_failed('Replaced keys',failed[0])
 else: loop_ok('Replaced keys')
 return dict(reminded=len(sends),retired=len(retired),dropped=len(kept))
