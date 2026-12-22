"""Accounts (hub 1.107.0, docs/accounts.md): every hub is user-based. One account holds many keys (its computers and the apps it
connected with OAuth, as many as it likes), and the portal's look and view choices follow the account from one browser or phone to the next.

- Which account: the hub's own account (OWNER, ':hub') is the portal signed in as the hub account and every key that belongs to no person. On a hub
  for more than one person each person is an account too (their users row): their keys (token_users), their own page (/me) and, for a hub
  admin, the portal they sign in to with team sign-in. So a one-person hub is one account, and a multi-user hub one account per person.
- Keys: an account lists its own keys, computers and apps apart, and renames them (two Claude apps both called "Connector: Claude" can be told
  apart). Revoking and making keys stay where they were (Connections in the portal, Your computers and apps on a person's page).
- Synced preferences (account_prefs): the small choices the portal keeps in each browser (theme, colours, texture, glass, motion, the last
  Settings tab, how files and Markdown show, the side-by-side diff, pinned projects and the project order) are copied to the account, so another
  device signed in to the same account shows the same. Names are short ids, values short text: at most ACC_PREFS_MAX of them and ACC_BYTES_MAX
  in all. Each change bumps the account's counter (seq); a device asks for what changed since the counter it saw, and a removed choice is kept
  as a mark (value NULL) so other devices drop it too. The newest write wins. An account may turn sync off (its devices then keep their own).
- Multi-user hubs (owners only, accounts_settings_set): whether people's choices sync at all (people_sync, on by default) and how many keys a
  person may add themselves (people_keys_max, 0 for no limit): their own page's Make key and Approve this computer, and an app a person approves
  for themselves. A key an owner makes for a person in Settings, People is never held back by it.
- Nothing here is a secret: no key's secret, only its id, name and last use. A person's preferences go with their data (hubstore/data_rules.py:
  export and delete). New tables only."""
import json, re, time
from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode
from hubstore.lookups import _key_person
from hubstore.admins import _owner_actor
from hubstore.sso import _me as _acc_sso_me

OWNER=':hub'   # never a person id (those have no colon)
ACC_NAME_RE=re.compile(r'^[a-z][a-z0-9._-]{0,99}$')
ACC_VALUE_MAX=2000; ACC_PREFS_MAX=100; ACC_BYTES_MAX=32768; ACC_CHANGES_MAX=50
ACC_LABEL_MAX=100; ACC_TITLE_MAX=80
ACC_KEYS_CHOICES=(0,3,5,10,20,50)
ACC_SETTINGS_DEFAULTS=dict(people_sync=True,people_keys_max=0)
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS account_profiles(account TEXT PRIMARY KEY,data TEXT NOT NULL,seq INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS account_prefs(account TEXT NOT NULL,name TEXT NOT NULL,value TEXT,seq INTEGER NOT NULL,updated REAL NOT NULL,device TEXT NOT NULL DEFAULT '',PRIMARY KEY(account,name));
 CREATE TABLE IF NOT EXISTS account_settings(id INTEGER PRIMARY KEY CHECK(id=1),data TEXT NOT NULL);
 ''')

# ---- whose account --------------------------------------------------------------------------------------------------------------------------
def _acc_portal(actor):
 """The portal's caller: the hub's own account, or the person a hub admin signed in as (server.py passes _actor)."""
 if not actor: return OWNER
 user=actor.get('user') or ''
 if not user: raise Forbidden('This sign-in has no account')
 return user
def _acc_of_key(c,key):
 """A client or app key's account: its person, or the hub's own account for a key that belongs to no person."""
 if not isinstance(key,str) or not key or key=='web': raise Forbidden('account_mine is for a client or app key')
 return _key_person(c,key) or OWNER

# ---- the hub-wide rules (multi-user hubs, owners) -----------------------------------------------------------------------------------------
def _acc_settings(c):
 r=c.execute('SELECT data FROM account_settings WHERE id=1').fetchone()
 out=dict(ACC_SETTINGS_DEFAULTS)
 if r:
  try: saved=json.loads(r['data'])
  except ValueError: saved={}
  out.update({k:v for k,v in saved.items() if k in ACC_SETTINGS_DEFAULTS})
 return out
def accounts_settings_set(people_sync: bool|None=None,people_keys_max: int|None=None,_actor=None):
 """Admin (portal), owners, multi-user hubs: whether people's look and view choices follow them between devices (people_sync), and how many
 keys a person may add themselves (people_keys_max: 0 for no limit, or 3, 5, 10, 20 or 50). Keys they already have stay."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if hub_mode(c)!='multi': raise ValueError("These rules are for a hub for more than one person (Settings, Teamwork, Hub mode)")
  s=_acc_settings(c)
  if people_sync is not None:
   if not isinstance(people_sync,bool): raise ValueError('people_sync must be true or false')
   s['people_sync']=people_sync
  if people_keys_max is not None:
   if isinstance(people_keys_max,bool) or people_keys_max not in ACC_KEYS_CHOICES: raise ValueError('people_keys_max must be one of '+', '.join(map(str,ACC_KEYS_CHOICES)))
   s['people_keys_max']=people_keys_max
  c.execute('INSERT OR REPLACE INTO account_settings(id,data) VALUES(1,?)',(json.dumps(s),))
 return account_get(_actor=_actor)
def _acc_person_keys(c,user):
 return c.execute("SELECT COUNT(*) FROM token_users k JOIN tokens t ON t.id=k.token WHERE k.user=? AND substr(k.token,1,3)!='ps_'",(user,)).fetchone()[0]
def account_key_room(c,user):
 """Before a person adds a key of their own (their page, or an app they approve): refuse when the owners' limit is reached."""
 if not user or hub_mode(c)!='multi': return
 most=_acc_settings(c)['people_keys_max']
 if most and _acc_person_keys(c,user)>=most:
  raise ValueError(f"You have {most} keys, the most this hub lets a person add: revoke one you no longer use, or ask the hub's owner")
def account_key_room_for(user):
 with connect() as c: account_key_room(c,user)

# ---- an account's profile and keys ----------------------------------------------------------------------------------------------------------
def _acc_profile(c,account):
 r=c.execute('SELECT data,seq FROM account_profiles WHERE account=?',(account,)).fetchone()
 data={}
 if r:
  try: data=json.loads(r['data'])
  except ValueError: data={}
 return dict(name=data.get('name','') if isinstance(data.get('name',''),str) else '',sync=data.get('sync',True) is not False,seq=r['seq'] if r else 0)
def _acc_profile_save(c,account,prof,seq=None):
 data=json.dumps(dict(name=prof['name'],sync=prof['sync']))
 c.execute('INSERT OR REPLACE INTO account_profiles(account,data,seq,updated) VALUES(?,?,?,?)',(account,data,prof['seq'] if seq is None else seq,time.time()))
def _acc_sync(c,account,prof=None):
 """(on, why): whether this account's choices sync now."""
 prof=prof or _acc_profile(c,account)
 if account!=OWNER and hub_mode(c)=='multi' and not _acc_settings(c)['people_sync']: return False,"The hub's owner turned syncing off for people"
 if not prof['sync']: return False,'Turned off for this account'
 return True,''
def _acc_kind(key_id): return 'app' if key_id.startswith('oc_') else 'computer'
def _acc_keys(c,account,this=''):
 if account==OWNER:
  rows=c.execute("SELECT t.id,t.label,t.last_seen,t.read_only,t.created FROM tokens t LEFT JOIN token_users k ON k.token=t.id WHERE k.token IS NULL ORDER BY t.created").fetchall()
 else:
  rows=c.execute('SELECT t.id,t.label,t.last_seen,t.read_only,t.created FROM tokens t JOIN token_users k ON k.token=t.id WHERE k.user=? ORDER BY t.created',(account,)).fetchall()
 return [dict(id=r['id'],label=r['label'],kind=_acc_kind(r['id']),last_seen=r['last_seen'],created=r['created'],read_only=bool(r['read_only']),**(dict(this=True) if r['id']==this else {}))
  for r in rows if not r['id'].startswith('ps_')]   # a person's portal sign-in key is how they reach their page, not a computer
def _acc_view(c,account,this=''):
 prof=_acc_profile(c,account); on,why=_acc_sync(c,account,prof); mode=hub_mode(c)
 if account==OWNER: name=prof['name']; kind='owner'
 else:
  r=c.execute('SELECT name FROM users WHERE id=?',(account,)).fetchone(); name=r['name'] if r else account; kind='person'
 keys=_acc_keys(c,account,this)
 count=c.execute('SELECT COUNT(*) FROM account_prefs WHERE account=? AND value IS NOT NULL',(account,)).fetchone()[0]
 out=dict(account=account,kind=kind,name=name,mode=mode,sync=on,sync_choice=prof['sync'],why=why,seq=prof['seq'],prefs=count,
  keys=keys,computers=sum(k['kind']=='computer' for k in keys),apps=sum(k['kind']=='app' for k in keys))
 if mode=='multi':
  s=_acc_settings(c); out['rules']=dict(s,keys_choices=list(ACC_KEYS_CHOICES))
 return out
def account_get(_actor=None):
 """Admin (portal): your own account: its name, your computers' keys and connected apps (each with its last use; never a secret), and whether
 your look and view choices follow you to other devices. On a hub for more than one person also the rules for people (rules), which owners
 change with accounts_settings_set."""
 account=_acc_portal(_actor)
 with connect() as c:
  out=_acc_view(c,account)
 out['may_rules']=out['mode']=='multi' and (not _actor or _actor.get('role')=='owner')
 if account==OWNER: out['sign_in']=_acc_sign_in()
 return out
def _acc_sign_in():
 """1.115.0: which ways in the hub's own account has (counts and switches only, never a secret), so Settings, Your account can say what is
 still missing. The tables are made by hubweb/login_creds.py; a hub that never made them has none."""
 try:
  with connect() as c:
   passkeys=c.execute('SELECT COUNT(*) FROM login_passkeys').fetchone()[0]
   rows={r['kind']:r['data'] for r in c.execute("SELECT kind,data FROM login_secrets WHERE kind IN ('password','totp')")}
 except Exception: return dict(passkeys=0,password=False,missing=[])
 password=bool(rows.get('password') and json.loads(rows.get('totp') or '{}').get('active'))
 missing=([] if passkeys else ['passkey'])+([] if password else ['password'])
 return dict(passkeys=passkeys,password=password,missing=missing if len(missing)<2 else [])   # none at all: a proxy login guards this hub, nothing to nudge
def _acc_set(account,name,sync):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); prof=_acc_profile(c,account)
  if name is not None:
   if account!=OWNER: raise ValueError("A person's name is set in Settings, People (or comes from their sign-in)")
   if not isinstance(name,str) or len(name.strip())>ACC_TITLE_MAX or any(ord(ch)<32 for ch in name): raise ValueError(f'The name is up to {ACC_TITLE_MAX} characters of plain text')
   prof['name']=name.strip()
  if sync is not None:
   if not isinstance(sync,bool): raise ValueError('sync must be true or false')
   prof['sync']=sync
  _acc_profile_save(c,account,prof)
def account_set(name: str|None=None,sync: bool|None=None,_actor=None):
 """Admin (portal): name the hub's own account (shown on its account panel and to its agents through account_mine), or turn syncing your look
 and view choices on or off for your account. Turned off, every device keeps its own; what was synced stays until you clear it."""
 _acc_set(_acc_portal(_actor),name,sync)
 return account_get(_actor=_actor)
def _acc_rename(c,account,id,label):
 if not isinstance(label,str) or not label.strip() or len(label.strip())>ACC_LABEL_MAX or any(ord(ch)<32 for ch in label): raise ValueError(f'A key name is 1 to {ACC_LABEL_MAX} characters of plain text')
 if not isinstance(id,str) or id.startswith('ps_') or not any(k['id']==id for k in _acc_keys(c,account)): raise ValueError('No such key of yours')
 c.execute('UPDATE tokens SET label=? WHERE id=?',(label.strip(),id))
def account_key_rename(id: str,label: str,_actor=None):
 """Admin (portal): rename one of your own keys or apps, so two of the same kind can be told apart (its id, secret and settings stay)."""
 account=_acc_portal(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _acc_rename(c,account,id,label)
  out=_acc_view(c,account)
 out['may_rules']=out['mode']=='multi' and (not _actor or _actor.get('role')=='owner')
 return out

# ---- synced preferences ---------------------------------------------------------------------------------------------------------------------
def _acc_prefs(c,account,since):
 prof=_acc_profile(c,account); on,why=_acc_sync(c,account,prof)
 if not on: return dict(account=account,sync=False,why=why,seq=prof['seq'],full=True,prefs={})
 full=not isinstance(since,int) or isinstance(since,bool) or since<=0 or since>prof['seq']   # a counter from before a clear starts over
 if full: rows=c.execute('SELECT name,value FROM account_prefs WHERE account=? AND value IS NOT NULL ORDER BY name',(account,)).fetchall()
 else: rows=c.execute('SELECT name,value FROM account_prefs WHERE account=? AND seq>? ORDER BY name',(account,since)).fetchall()
 return dict(account=account,sync=True,why='',seq=prof['seq'],full=full,prefs={r['name']:r['value'] for r in rows})
def _acc_prefs_set(account,changes,base,device):
 if not isinstance(changes,dict) or len(changes)>ACC_CHANGES_MAX: raise ValueError(f'changes is an object of up to {ACC_CHANGES_MAX} choices')
 for name,value in changes.items():
  if not isinstance(name,str) or not ACC_NAME_RE.fullmatch(name): raise ValueError(f'Not a choice name: {str(name)[:40]}')
  if value is not None and (not isinstance(value,str) or len(value)>ACC_VALUE_MAX or any(ord(ch)<32 and ch not in '\t' for ch in value)):
   raise ValueError(f'{name}: a value is plain text up to {ACC_VALUE_MAX} characters')
 device=device if isinstance(device,str) and len(device)<=100 else ''
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); prof=_acc_profile(c,account); on,_=_acc_sync(c,account,prof)
  if on and changes:
   now=time.time(); kept={r['name']:r['value'] for r in c.execute('SELECT name,value FROM account_prefs WHERE account=?',(account,))}
   after={k:v for k,v in kept.items() if v is not None}
   for name,value in changes.items():
    if value is None: after.pop(name,None)
    else: after[name]=value
   if len(after)>ACC_PREFS_MAX: raise ValueError(f'An account keeps up to {ACC_PREFS_MAX} choices')
   if sum(len(k)+len(v) for k,v in after.items())>ACC_BYTES_MAX: raise ValueError(f'An account keeps up to {ACC_BYTES_MAX} characters of choices')
   seq=prof['seq']
   for name,value in changes.items():
    if kept.get(name,'\0')==value or (value is None and name not in kept): continue   # unchanged: no new counter
    seq+=1
    c.execute('INSERT OR REPLACE INTO account_prefs(account,name,value,seq,updated,device) VALUES(?,?,?,?,?,?)',(account,name,value,seq,now,device))
   if seq!=prof['seq']: _acc_profile_save(c,account,prof,seq)
  return _acc_prefs(c,account,base)
def _acc_prefs_clear(account):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); prof=_acc_profile(c,account)
  n=c.execute('SELECT COUNT(*) FROM account_prefs WHERE account=? AND value IS NOT NULL',(account,)).fetchone()[0]
  c.execute('DELETE FROM account_prefs WHERE account=?',(account,))
  prof['sync']=False   # otherwise each open device would send its choices straight back
  _acc_profile_save(c,account,prof,prof['seq']+1)
 return dict(cleared=n,sync=False)
def account_prefs_get(since: int=0,_actor=None):
 """Admin (portal): your synced look and view choices. since: the counter (seq) a device saw last; only what changed after it comes back (a
 removed choice as null), or all of them (full) for 0 or a counter from before a clear."""
 with connect() as c: return _acc_prefs(c,_acc_portal(_actor),since)
def account_prefs_set(changes: dict,base: int=0,device: str='',_actor=None):
 """Admin (portal): copy changed look and view choices to your account ({name: value}, null removes one), then answer as account_prefs_get
 from base. The newest write wins. With syncing off nothing is kept and sync comes back false."""
 return _acc_prefs_set(_acc_portal(_actor),changes,base,device)
def account_prefs_clear(_actor=None):
 """Admin (portal): forget every synced choice of your account and stop syncing it (turn it back on with account_set sync=true). Each
 device keeps what it shows now."""
 return _acc_prefs_clear(_acc_portal(_actor))

# ---- a person on their own page (hubweb/sso_ops.py fills the key) ----------------------------------------------------------------------------
def _acc_me(key):
 with connect() as c: return _acc_sso_me(c,key)['id']
def me_account_get_of(key):
 user=_acc_me(key)
 with connect() as c: return _acc_view(c,user)
def me_account_set_of(key,sync):
 _acc_set(_acc_me(key),None,sync); return me_account_get_of(key)
def me_key_rename_of(key,id,label):
 user=_acc_me(key)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _acc_rename(c,user,id,label); return _acc_view(c,user)
def me_prefs_get_of(key,since):
 user=_acc_me(key)
 with connect() as c: return _acc_prefs(c,user,since)
def me_prefs_set_of(key,changes,base,device): return _acc_prefs_set(_acc_me(key),changes,base,device)
def me_prefs_clear_of(key): return _acc_prefs_clear(_acc_me(key))

# ---- a client or app key: its own account (DEVICE, MCP tool account_mine) --------------------------------------------------------------------
def account_mine(device_id: str):
 """The account this key belongs to: the hub's own account or a person's (multi-user hubs), its name, all its keys (computers and the apps it
 connected, each with its last use; this one marked), and its synced look and view choices when syncing is on. Never a secret."""
 with connect() as c:
  account=_acc_of_key(c,device_id)
  out=_acc_view(c,account,this=device_id); out.pop('rules',None)
  out['choices']=_acc_prefs(c,account,0)['prefs'] if out['sync'] else {}
  return out

# ---- a person's data (hubstore/data_rules.py) -------------------------------------------------------------------------------------------------
def account_forget(c,user):
 """Inside the caller's transaction: drop a person's synced choices and profile (person_data_delete)."""
 c.execute('DELETE FROM account_prefs WHERE account=?',(user,)); c.execute('DELETE FROM account_profiles WHERE account=?',(user,))
