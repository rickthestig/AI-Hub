"""Key hygiene (hub 1.51.0), the part the key check needs: how long a key may live, and the tables the rest of key hygiene keeps.

hubstore/tokens.py calls _life_refusal on every key it checks; the operations (the settings, rotating a key, network limits, revoking every key
of a person, the reminders) are in hubstore/key_hygiene.py, which comes after tokens (store.py MODULES).

Settings (meta 'key_hygiene'), changed by the owner or a security admin in Settings, Security, Key hygiene:
  max_days         the longest a computer's key works, in days (0: no limit, the default)
  app_max_days     the longest an approved app (Claude and other connectors) works before it must be connected again (0: no limit)
  remind_days      how many days before a key stops the owner, and on a multi-user hub the key's person, are reminded (0: no reminders)
  people_max_days  multi-user hubs only: a shorter longest life for people's keys and apps (0: the same as everyone's)
  people_nets      multi-user hubs only: the networks every person's keys and apps must be used from (empty: anywhere)
  since            when a longest life was last set or changed
A key's life is counted from when it was made, or from `since` when that is later, so a new or shorter rule never stops a key at once: every
key gets the whole new lifetime. A person's portal key (team sign-in, ps_) is left out: its browser sessions have their own limits.

Tables (all new in 1.51.0; nothing is added to the older tables):
  key_rotations  a key being replaced: the old key keeps working until grace_until (ten minutes after the new one's first use, at most)
  key_net_limits the networks one key may be used from (a JSON list of addresses in CIDR form, 'local' or 'anthropic')
  key_use        each key's last use: when, from which address and network (the portal shows it)
  key_life       per key: which reminder went out last (stage), and whether the owner asked its computer to replace its own key (ask)"""
import json, time
from hubstore.db import connect
from hubstore.teamwork import hub_mode

KH_DEFAULTS=dict(max_days=0,app_max_days=0,remind_days=14,people_max_days=0,people_nets=[],since=0)
KH_MAX_DAYS=3650; KH_REMIND_MAX=90; KH_DAY=86400
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS key_rotations(old TEXT PRIMARY KEY,new TEXT NOT NULL,at REAL NOT NULL,made_by TEXT NOT NULL DEFAULT '',grace_until REAL NOT NULL,how TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS key_rotations_new ON key_rotations(new);
 CREATE TABLE IF NOT EXISTS key_net_limits(key TEXT PRIMARY KEY,nets TEXT NOT NULL,set_at REAL NOT NULL,set_by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS key_use(key TEXT PRIMARY KEY,at REAL NOT NULL,address TEXT NOT NULL DEFAULT '',net TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS key_life(key TEXT PRIMARY KEY,stage INTEGER NOT NULL DEFAULT 0,reminded REAL,ask REAL);
 ''')

def _kh_saved(c):
 r=c.execute("SELECT value FROM meta WHERE key='key_hygiene'").fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 out=dict(KH_DEFAULTS)
 if isinstance(saved,dict): out.update({k:v for k,v in saved.items() if k in KH_DEFAULTS})
 return out
def _kh(c):
 """The settings in force: on a hub for one person the people's settings are kept but do nothing."""
 s=_kh_saved(c)
 if hub_mode(c)!='multi': s['people_max_days']=0; s['people_nets']=[]
 return s
def _kh_person(c,key):
 r=c.execute('SELECT user FROM token_users WHERE token=?',(key,)).fetchone()
 return r[0] if r else ''
def _kind(key): return 'app' if key.startswith('oc_') else 'portal' if key.startswith('ps_') else 'computer'
def _life_days(c,s,key):
 """The longest life of this key in days under the settings s, or 0 for no limit."""
 if _kind(key)=='portal': return 0
 days=[s['app_max_days'] if key.startswith('oc_') else s['max_days']]
 if s['people_max_days'] and _kh_person(c,key): days.append(s['people_max_days'])
 days=[d for d in days if d]
 return min(days) if days else 0
def _life(c,s,row):
 """(start, deadline, lead, auto) for a key row with id and created, or None when no longest life applies. lead: how long before the deadline
 the reminder goes (0: none); auto: how long before it a computer's AI Hub client replaces its own key, a day before the reminder, so a
 computer that checks in never needs one. Neither is ever more than half the life, so a short life does not rotate a key straight away."""
 days=_life_days(c,s,row['id'])
 if not days: return None
 life=days*KH_DAY; start=max(float(row['created'] or 0),float(s['since'] or 0))
 lead=min(s['remind_days']*KH_DAY,life/2); auto=min(lead+KH_DAY,life/2)
 return start,start+life,lead,auto
def _life_refusal(c,row,now=None):
 """'' while the key is inside its longest life, else why it was turned away (tokens.token_auth, the app's renewal in hubweb/oauth_store.py)."""
 s=_kh(c)
 if not (s['max_days'] or s['app_max_days'] or s['people_max_days']): return ''
 life=_life(c,s,row)
 if not life or (time.time() if now is None else now)<life[1]: return ''
 if row['id'].startswith('oc_'): return 'This app reached the longest time an app may stay connected (Settings, Security, Key hygiene): connect it again'
 return ('This key reached the longest time a key may be used (Settings, Security, Key hygiene): replace it in the portal (Connections, Replace key) '
  'or sign this computer in again')
def key_past_life(c,key_id,now=None):
 """_life_refusal for a key id ('' for a key that is gone)."""
 r=c.execute('SELECT id,created FROM tokens WHERE id=?',(key_id,)).fetchone()
 return _life_refusal(c,r,now) if r else ''
def _rotate_due(c,key_id,now=None):
 """Whether a computer's client should replace its own key now: the owner asked (Connections, Replace key), or its longest life is near."""
 now=time.time() if now is None else now
 if key_id.startswith(('oc_','ps_')): return False
 if c.execute('SELECT 1 FROM key_rotations WHERE old=?',(key_id,)).fetchone(): return False   # already being replaced
 asked=c.execute('SELECT ask FROM key_life WHERE key=?',(key_id,)).fetchone()
 if asked and asked[0]: return True
 r=c.execute('SELECT id,created FROM tokens WHERE id=?',(key_id,)).fetchone()
 life=_life(c,_kh(c),r) if r else None
 return bool(life) and life[1]-life[3]<=now<life[1]   # past the deadline the key no longer works: it is replaced in the portal
def _nets_of(c,key):
 r=c.execute('SELECT nets FROM key_net_limits WHERE key=?',(key,)).fetchone()
 try: nets=json.loads(r[0]) if r else []
 except ValueError: nets=[]
 return [n for n in nets if isinstance(n,str)] if isinstance(nets,list) else []
def _hygiene_view(c,ids,now=None):
 """For the portal and a person's page: per key id, its last use, when it must be replaced, its network limit and a replacement under way."""
 now=time.time() if now is None else now; s=_kh(c); out={}
 ids=[i for i in ids if isinstance(i,str)]
 if not ids: return out
 marks=','.join('?'*len(ids))
 use={r['key']:r for r in c.execute(f'SELECT * FROM key_use WHERE key IN ({marks})',ids)}
 nets={r['key']:r['nets'] for r in c.execute(f'SELECT key,nets FROM key_net_limits WHERE key IN ({marks})',ids)}
 olds={r['old']:r for r in c.execute(f'SELECT * FROM key_rotations WHERE old IN ({marks})',ids)}
 news={r['new']:r['old'] for r in c.execute(f'SELECT old,new FROM key_rotations WHERE new IN ({marks})',ids)}
 asks={r['key']:r['ask'] for r in c.execute(f'SELECT key,ask FROM key_life WHERE key IN ({marks}) AND ask IS NOT NULL',ids)}
 rows={r['id']:r for r in c.execute(f'SELECT id,created FROM tokens WHERE id IN ({marks})',ids)}
 labels={}
 for i in ids:
  v={}
  u=use.get(i)
  if u: v.update(last_used=u['at'],last_address=u['address'],last_network=u['net'])
  try: n=json.loads(nets[i]) if i in nets else []
  except ValueError: n=[]
  v['networks']=n if isinstance(n,list) else []
  life=_life(c,s,rows[i]) if i in rows else None
  if life:
   v['replace_by']=life[1]; v['replace_state']='stopped' if now>=life[1] else 'due' if life[2] and now>=life[1]-life[2] else 'ok'
  o=olds.get(i)
  if o:
   if o['new'] not in labels: labels[o['new']]=(c.execute('SELECT label FROM tokens WHERE id=?',(o['new'],)).fetchone() or [''])[0]
   v['replaced']=dict(by=o['new'],label=labels[o['new']],until=o['grace_until'],how=o['how'])
  if i in news: v['replaces']=news[i]
  if i in asks: v['replace_asked']=asks[i]
  out[i]=v
 return out
