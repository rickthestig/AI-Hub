"""Skill subscriptions and sync (1.22.0): computers and apps follow skills by purpose tag or by name, optionally pinned to a version; a sync
call tells each caller which version of each skill it should hold and sends what changed; a caller can report that an agent used a skill.

Who follows what is the owner's choice, made in the portal (Skills > Who gets which skills): a subscriber is "*" (every computer and app), a computer
("pc-" and 12 hex digits: every client on it) or one key (one client or one connected app). The owner can also let computers and apps change
their own subscriptions (skill_follow / skill_unfollow, on by default; Skills > Who gets which skills > "Computers and apps may change what they follow themselves").
Nothing is followed until someone subscribes, so hubs and clients from before 1.22.0 behave exactly as they did. Tables are new; a rollback
ignores them. Usage and installs live in hubstore/skills.py."""
import json, re, time
from hubstore.access import Forbidden
from hubstore.backups import _meta, _meta_set
from hubstore.db import connect
from hubstore.lookups import _label, _pc_clients, _pc_name
from hubstore.skill_tags import skill_tag_id
from hubstore.skills import _skill_name, _use

with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS skill_subscriptions(subscriber TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,pin INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',PRIMARY KEY(subscriber,kind,value))")
SUB_KINDS=('tag','skill')
MAX_SUBS=200  # per subscriber
MAX_HAVE=1000  # skills a caller may say it holds
_PC=re.compile(r'pc-[0-9a-f]{12}')
EVERYONE='*'
def _subscriber(c,who):
 who=str(who or '').strip()
 if who==EVERYONE: return who
 if _PC.fullmatch(who):
  if not _pc_clients(c,who): raise ValueError('No computer with that id: see Connect devices for computer ids (pc-...)')
  return who
 if who and c.execute('SELECT 1 FROM tokens WHERE id=?',(who,)).fetchone(): return who
 raise ValueError('The subscriber must be "*" (every computer and app), a computer id (pc-...) or a key id from Connect devices')
def _target(c,kind,value,pin):
 if kind not in SUB_KINDS: raise ValueError('kind must be tag or skill')
 if not isinstance(pin,int) or isinstance(pin,bool) or pin<0: raise ValueError('pin must be a version number, or 0 to follow the latest')
 if kind=='tag':
  if pin: raise ValueError('Only a single skill can be pinned to a version, not a tag')
  return skill_tag_id(value)
 _skill_name(value)
 if not c.execute('SELECT 1 FROM skills WHERE name=?',(value,)).fetchone(): raise ValueError('Skill not found')
 if pin and not c.execute('SELECT 1 FROM skill_versions WHERE name=? AND version=?',(value,pin)).fetchone(): raise ValueError('That skill has no such version')
 return value
def _who(c,subscriber):
 if subscriber==EVERYONE: return 'Every computer and app'
 if subscriber.startswith('pc-'): return _pc_name(_pc_clients(c,subscriber),subscriber)
 return _label(c,subscriber)
def skill_subscribe(subscriber: str,kind: str,value: str,pin: int=0,by: str='web'):
 """Admin (portal): make a subscriber follow skills. kind 'tag' follows every skill with that purpose tag (latest versions); kind 'skill' follows one
 skill, at its latest version or, with pin, at that version. Subscribing again changes the pin."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  who=_subscriber(c,subscriber); value=_target(c,kind,value,pin)
  have=c.execute('SELECT count(*) FROM skill_subscriptions WHERE subscriber=? AND NOT (kind=? AND value=?)',(who,kind,value)).fetchone()[0]
  if have>=MAX_SUBS: raise ValueError(f'Limit: {MAX_SUBS} subscriptions per subscriber')
  c.execute('INSERT INTO skill_subscriptions VALUES(?,?,?,?,?,?) ON CONFLICT(subscriber,kind,value) DO UPDATE SET pin=excluded.pin,by=excluded.by',(who,kind,value,pin,time.time(),str(by or 'web')[:64]))
 return {'subscribed':True,'subscriber':who,'kind':kind,'value':value,'pin':pin}
def skill_unsubscribe(subscriber: str,kind: str,value: str):
 """Admin (portal): stop a subscription."""
 with connect() as c:
  if not c.execute('DELETE FROM skill_subscriptions WHERE subscriber=? AND kind=? AND value=?',(str(subscriber),str(kind),str(value))).rowcount: raise ValueError('Subscription not found')
 return {'unsubscribed':True}
def _rows(c,where='',args=()):
 out=[]
 for r in c.execute('SELECT * FROM skill_subscriptions'+where+' ORDER BY subscriber,kind,value',args):
  row=dict(subscriber=r['subscriber'],who=_who(c,r['subscriber']),kind=r['kind'],value=r['value'],pin=r['pin'],created=r['created'],by=_label(c,r['by']) if r['by']!='web' else 'web')
  if r['kind']=='skill': row['missing']=not c.execute('SELECT 1 FROM skills WHERE name=?',(r['value'],)).fetchone()
  out.append(row)
 return out
def skill_subscriptions(subscriber: str=''):
 """Admin (portal): every subscription (or one subscriber's), with who it is, and the setting that lets computers and apps change their own."""
 with connect() as c:
  rows=_rows(c,' WHERE subscriber=?',(subscriber,)) if subscriber else _rows(c)
  return {'subscriptions':rows,'self_service':_meta(c,'skill_subs_self','on')=='on'}
def skill_subscriptions_setting(self_service: bool):
 """Admin (portal): may computers and apps follow and unfollow skills themselves (skill_follow / skill_unfollow)? The owner's subscriptions in the
 portal always apply; with this off, only the portal changes them."""
 if not isinstance(self_service,bool): raise ValueError('self_service must be true or false')
 with connect() as c: _meta_set(c,'skill_subs_self','on' if self_service else 'off')
 return {'self_service':self_service}
def _self_service(c):
 if _meta(c,'skill_subs_self','on')!='on': raise Forbidden('The owner manages skill subscriptions in the portal (Skills > Who gets which skills)')
def skill_follow(device_id,kind,value,pin=0):
 """Device: this key follows skills by tag or by name (pin a version with pin). Allowed while the owner lets computers and apps manage their own."""
 with connect() as c: _self_service(c)
 return skill_subscribe(device_id,kind,value,pin,by=device_id)
def skill_unfollow(device_id,kind,value):
 """Device: this key stops following a tag or skill it followed itself (or that the portal set for this key)."""
 with connect() as c: _self_service(c)
 return skill_unsubscribe(device_id,kind,value)
def _subscribers(c,device_id):
 """Most general first: everyone, the caller's computer, the caller's own key."""
 r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(device_id,)).fetchone()
 return [EVERYONE]+(['pc-'+r['fingerprint'][:12]] if r and r['fingerprint'] else [])+[device_id]
def _plan(c,device_id):
 """{skill: dict(version, latest, pinned, via)} the caller should hold. A tag follows the latest version of every skill with that tag; a skill
 subscription follows one skill; a pin fixes its version, and the most specific subscriber's pin wins (key over computer over everyone)."""
 latest={r['name']:r['latest'] for r in c.execute('SELECT name,latest FROM skills')}
 tags={r['name']:json.loads(r['tags']) for r in c.execute('SELECT name,tags FROM skill_tags')}
 want={}
 for level,who in enumerate(_subscribers(c,device_id)):
  for s in c.execute("SELECT kind,value,pin FROM skill_subscriptions WHERE subscriber=? ORDER BY kind='skill',value",(who,)):
   names=[n for n,t in tags.items() if s['value'] in t and n in latest] if s['kind']=='tag' else [s['value']] if s['value'] in latest else []
   for name in names:
    pin=s['pin'] if s['kind']=='skill' else 0
    if pin and not c.execute('SELECT 1 FROM skill_versions WHERE name=? AND version=?',(name,pin)).fetchone(): pin=0  # a pinned version that is gone: follow the latest
    old=want.get(name)
    if old and old['pinned'] and not pin: continue  # a tag or an unpinned follow never undoes a pin
    want[name]=dict(version=pin or latest[name],latest=latest[name],pinned=bool(pin),via=('tag '+s['value'] if s['kind']=='tag' else 'skill')+(' (everyone)' if level==0 else ' (this computer)' if who.startswith('pc-') else ''))
 return want
def _have(have):
 if have in (None,''): return {}
 if isinstance(have,str):
  try: have=json.loads(have)
  except ValueError: raise ValueError('have must map skill names to the version held') from None
 if not isinstance(have,dict) or len(have)>MAX_HAVE or any(not isinstance(k,str) or not isinstance(v,int) or isinstance(v,bool) for k,v in have.items()):
  raise ValueError('have must map skill names to the version held (whole numbers)')
 return have
def skill_sync(device_id,have=None,include_files=True):
 """Device: which skills this computer or app should hold, from the subscriptions that apply to it (everyone's, its computer's, its own).
 `have` maps skill names to the version it holds now (what earlier syncs delivered). Each skill comes back with version (pinned or latest),
 latest, pinned and via; `changed` marks the ones whose version differs from `have`, and with include_files those carry their files and
 description. `remove` lists skills in `have` that no subscription covers any more: delete them only if the sync put them there."""
 have=_have(have)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  plan=_plan(c,device_id); out=[]
  for name,w in sorted(plan.items()):
   row=dict(name=name,**w)
   if have.get(name)!=w['version']:
    row['changed']=True
    if include_files:
     v=c.execute('SELECT files,description FROM skill_versions WHERE name=? AND version=?',(name,w['version'])).fetchone()
     row['files']=json.loads(v['files']); row['description']=v['description']; _use(c,name,device_id,'install',w['version'])
   out.append(row)
  now=time.time(); held={n:(plan[n]['version'] if include_files else have[n]) for n in plan if include_files or n in have}
  c.execute('DELETE FROM skill_installs WHERE caller=?',(device_id,))
  c.executemany('INSERT INTO skill_installs VALUES(?,?,?,?)',[(device_id,n,v,now) for n,v in held.items()])
 return {'skills':out,'remove':sorted(set(have)-set(plan)),'checked':now}
def skill_used(device_id,name,version=0):
 """Device: an agent on this computer (or this app) used a skill. Counts toward the skill's uses in the portal and in skill_search(sort='uses')."""
 _skill_name(name)
 if not isinstance(version,int) or isinstance(version,bool) or version<0: raise ValueError('version must be a whole number')
 with connect() as c:
  if not c.execute('SELECT 1 FROM skills WHERE name=?',(name,)).fetchone(): raise ValueError('Skill not found')
  _use(c,name,device_id,'used',version)
 return {'recorded':True}
def skill_usage(name: str=''):
 """Admin (portal): who used which skill and how: per skill and caller, fetches (get), file reads (file), sync deliveries (install) and
 reported uses (used), with the version each caller holds through a sync."""
 with connect() as c:
  rows=[dict(name=r['name'],caller=r['caller'],who=_label(c,r['caller']),kind=r['kind'],uses=r['uses'],first=r['first'],last=r['last'],version=r['version'])
   for r in c.execute("SELECT * FROM skill_usage WHERE ?='' OR name=? ORDER BY last DESC LIMIT 2000",(name,name))]
  held=[dict(name=r['name'],caller=r['caller'],who=_label(c,r['caller']),version=r['version'],at=r['at']) for r in c.execute("SELECT * FROM skill_installs WHERE ?='' OR name=? ORDER BY name,caller",(name,name))]
 return {'usage':rows,'installed':held}
