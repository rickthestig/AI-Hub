"""Owner-set access settings (the portal's Access settings): the permissions new keys and newly approved apps start with, whether device
signatures are required, pausing keys nobody uses, protecting new projects, who may publish skills, whether apps may hand work to computers,
and whether saves deploy to home computers at once or wait for the owner's approval.

Every default is the behaviour from before these settings existed, so a hub whose owner never opens them works exactly as it did. The settings
are one JSON value in meta('access_policy'); per-project deploy choices are rows of their own table. New table only, so a rollback is safe."""
import json, time
from hubstore.db import connect
from hubstore.lookups import _label, _restricted, project
from hubstore.settings import REQUIRE_FINGERPRINT

class Forbidden(PermissionError): pass   # raised by the access checks; the server answers 403
KEY_MODES=('full','write','read')   # full: read, write and publish; write: no publishing; read: read-only
SCOPES=('all','granted')            # granted: the key starts limited to the projects granted to it in the portal
DEPLOYS=('auto','approve','granted')
CHOICES=dict(new_keys=KEY_MODES,new_keys_scope=SCOPES,connectors=KEY_MODES,connectors_scope=SCOPES,connector_sending=('allow','block'),
 skill_publish=('anyone','first','portal'),deploys=DEPLOYS)
FLAGS=('require_fingerprint','protect_new_projects')
DEFAULTS=dict(new_keys='full',new_keys_scope='all',connectors='full',connectors_scope='all',connector_sending='allow',skill_publish='anyone',
 deploys='auto',require_fingerprint=False,protect_new_projects=False,idle_key_days=0)
with connect() as c: c.execute('CREATE TABLE IF NOT EXISTS deploy_rules(project TEXT PRIMARY KEY,mode TEXT NOT NULL,since REAL NOT NULL)')

def _policy(c):
 """The settings in force: the defaults, overlaid with what the owner saved."""
 r=c.execute("SELECT value FROM meta WHERE key='access_policy'").fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 out=dict(DEFAULTS)
 if isinstance(saved,dict): out.update({k:v for k,v in saved.items() if k in DEFAULTS})
 return out
def access_settings():
 """Admin: the hub's access settings, with `forced` naming any the server's environment sets (AI_REQUIRE_FINGERPRINT=1) and `deploy_rules`
 holding each project's own deploy choice (projects not listed follow `deploys`)."""
 with connect() as c:
  out=_policy(c); out['deploy_rules']={r[0]:r[1] for r in c.execute('SELECT project,mode FROM deploy_rules')}
 out['forced']=['require_fingerprint'] if REQUIRE_FINGERPRINT else []
 if REQUIRE_FINGERPRINT: out['require_fingerprint']=True
 return out
def _checked(key,value):
 if key in CHOICES:
  if value not in CHOICES[key]: raise ValueError(f"{key} must be one of: {', '.join(CHOICES[key])}")
 elif key in FLAGS:
  if not isinstance(value,bool): raise ValueError(f'{key} must be true or false')
 elif key=='idle_key_days':
  if isinstance(value,bool) or not isinstance(value,(int,float)) or not 0<=value<=3650: raise ValueError('idle_key_days must be 0 (never) to 3650')
 else: raise ValueError(f'Unknown setting: {key}')
 return value
def access_settings_set(settings: dict):
 """Admin: change some of the access settings, e.g. {"new_keys": "read", "deploys": "approve"}. Settings not named keep their value.
 new_keys / connectors: full, write (no publishing) or read. new_keys_scope / connectors_scope: all, or granted (start limited to granted
 projects). connector_sending: allow or block (apps handing work to computers). skill_publish: anyone, first (only the key that first published a
 skill, and the portal, publish its new versions) or portal. deploys: auto, approve (every save waits for approval before home computers pull it)
 or granted (saves by keys granted to the project deploy at once, others wait). require_fingerprint, protect_new_projects: true or false.
 idle_key_days: pause client keys unused this many days (0: never)."""
 if not isinstance(settings,dict) or not settings: raise ValueError('Name at least one setting to change')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); current=_policy(c)
  current.update({k:_checked(k,v) for k,v in settings.items()})
  changed={k:v for k,v in current.items() if v!=DEFAULTS[k]}
  if changed: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('access_policy',?)",(json.dumps(changed),))
  else: c.execute("DELETE FROM meta WHERE key='access_policy'")
 return access_settings()

# Keys
def _new_key(c,key_id,connector=False,chosen=False):
 """Give a key created inside the caller's transaction the owner's starting permissions. `chosen`: the portal picked its permissions when it
 approved it (device sign-in), so only the project scope applies. An app approved again keeps the grants of the earlier keys with its name."""
 p=_policy(c); mode,scope=(p['connectors'],p['connectors_scope']) if connector else (p['new_keys'],p['new_keys_scope'])
 if mode!='full' and not chosen: c.execute('UPDATE tokens SET read_only=?,no_publish=1 WHERE id=?',(mode=='read',key_id))
 if scope=='granted':
  c.execute('UPDATE tokens SET restricted=1 WHERE id=?',(key_id,))
  if connector: c.execute("INSERT OR IGNORE INTO grants(project,device) SELECT DISTINCT g.project,? FROM grants g JOIN tokens t ON t.id=g.device "
   "WHERE substr(t.id,1,3)='oc_' AND t.id!=? AND t.label=?",(key_id,key_id,_label(c,key_id)))
def _paused(p,row,now):
 """True when a client key has not been used for the owner's idle limit. Approved apps renew through their sign-in and are never paused."""
 days=p['idle_key_days']
 return bool(days) and not row['id'].startswith('oc_') and now-(row['last_seen'] or row['created'] or now)>days*86400
def _signature_required(c): return REQUIRE_FINGERPRINT or _policy(c)['require_fingerprint']
def key_wake(id: str):
 """Admin: let a key that was paused for not being used work again (it counts as used now)."""
 with connect() as c:
  if c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),id)).rowcount!=1: raise ValueError('Unknown key')
 return {'awake':True}

# Projects and skills
def _project_created(device_id,project_id):
 """Protect a project just created when the owner asked for that, and grant it to the key that created it, so that key can keep working on it."""
 with connect() as c:
  if not project_id or not _policy(c)['protect_new_projects']: return
  c.execute('INSERT OR IGNORE INTO protected VALUES(?,?)',(project_id,time.time()))
  if device_id and device_id!='web': c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(project_id,device_id))
def _publish_check(c,name,author):
 """Raise Forbidden when the skill setting does not let `author` publish this skill. The portal ('web') may always publish."""
 rule=_policy(c)['skill_publish']
 if author=='web': return
 if rule=='anyone' and author and _restricted(c,author): rule='first'   # a key restricted to some projects may add skills but not rewrite others' (every project's agents follow them)
 if rule=='anyone': return
 if rule=='portal': raise Forbidden('On this hub only the portal publishes skills (Settings, Security, Access settings)')
 first=c.execute('SELECT author FROM skill_versions WHERE name=? ORDER BY version LIMIT 1',(name,)).fetchone()
 if first and first[0]!=author: raise Forbidden(f'Only the key that first published {name}, and the portal, can publish its new versions (Settings, Security, Access settings)')

# Deploys: sync and run tasks for a project's home computers
def _deploy_mode(c,project_id):
 r=c.execute('SELECT mode FROM deploy_rules WHERE project=?',(project_id,)).fetchone()
 return r[0] if r else _policy(c)['deploys']
def _held(c,project_id,writer):
 """True when work that `writer` queued for this project's computers must wait for the owner's approval. The portal is never held."""
 if not project_id or writer in ('','web'): return False
 from hubstore.guardrails import deploy_held   # here, not at the top: guardrails comes later (store.py MODULES)
 if deploy_held(c,writer): return True   # 1.42.0: a key without the deploy action, or every agent stopped
 from hubstore.approvals import person_waits   # 1.43.0: on a multi-user hub, a person whose deploys always wait (Settings, Approvals)
 if person_waits(c,writer,'deploys'): return True
 mode=_deploy_mode(c,project_id)
 if mode=='approve': return True
 return mode=='granted' and not c.execute('SELECT 1 FROM grants WHERE project=? AND device=?',(project_id,writer)).fetchone()
def deploy_rule_set(project_id: str,mode: str=''):
 """Admin: how saves to this project reach its home computers: auto (at once), approve (each waits for approval in the portal), granted (saves by
 keys granted to the project go at once, others wait), or empty to follow the hub-wide `deploys` setting."""
 if mode not in ('',*DEPLOYS): raise ValueError('mode must be auto, approve, granted, or empty for the hub setting')
 with connect() as c:
  project(c,project_id)
  if mode: c.execute('INSERT OR REPLACE INTO deploy_rules VALUES(?,?,?)',(project_id,mode,time.time()))
  else: c.execute('DELETE FROM deploy_rules WHERE project=?',(project_id,))
  return {'project':project_id,'mode':_deploy_mode(c,project_id),'own_rule':bool(mode)}
