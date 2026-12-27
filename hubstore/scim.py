"""SCIM 2.0 provisioning (hub 1.46.0, RFC 7643 and 7644) on a multi-user hub: the company's identity provider (Okta, Microsoft Entra ID, or any
other SCIM client) creates people, keeps their names and emails up to date, turns them off and on, and keeps provisioned groups and their
members in step. hubweb/scim_web.py is the HTTP side (/scim/v2, behind the proxy at /ai/scim/v2); this module keeps what is stored.

- Tokens (scim_tokens): an owner makes one in the portal (Settings, People, Provisioning) and pastes it into the provider; it is shown once and
  only its hash is kept. Revoking it stops the provider at once. Only owners make, see and revoke them.
- People (scim_users, in hubstore/db.py): the provider's userName, externalId and profile for each person it manages. The hub's own id (u_...)
  is the SCIM id. A new person gets the default role (setting, member unless changed) and, when a team sign-in provider is chosen, an invite
  for their email there, so their first sign-in is them. A POST for someone already on the hub with a team sign-in at that email links them
  instead of making a second person. Their role on the hub stays the hub's: the provider sets names, emails, active and groups only.
- active false: offboarding (hubstore/offboard.py: every key, app and session revoked, work kept) or, with the setting deactivate "disable", only
  disabling. active true again enables a person the provider turned off; someone disabled by hand in the portal stays disabled. DELETE always
  offboards and unlinks the person (they stay on the hub, disabled, with their work).
- Groups: the provider's groups become hub groups with source 'scim' (hubstore/groups.py); it keeps their names and members, and the portal
  says which projects each reaches. SCIM sees only these groups and the people it manages.
- The last owner who can sign in is never turned off: such a call fails with 409 and the person stays.
Every change is an audit trail entry (hubweb/scim_web.py records them with the provider's token name and address), and creating, turning off
and bringing back a person raises the 'people' alert. Only on a multi-user hub: on a one-person hub every call is refused (403) and the
settings are kept. New tables only."""
import hashlib, json, re, secrets, time
from hubstore.db import connect
from hubstore import hosted_limits
from hubstore.groups import _gname, _scim_group_delete, _scim_group_new, _scim_members
from hubstore.notify_events import alert_people
from hubstore.offboard import _last_owner, offboard_alert, offboard_in
from hubstore.people_store import pt_person_gone
from hubstore.signin_rules import person_kept
from hubstore.sso import SCIM_PERSON
from hubstore.teamwork import hub_mode
from hubstore.users import MAX_PEOPLE, PERSON_ROLES, _end_work, _keys_of_person, _row

S_USER='urn:ietf:params:scim:schemas:core:2.0:User'
S_GROUP='urn:ietf:params:scim:schemas:core:2.0:Group'
S_LIST='urn:ietf:params:scim:api:messages:2.0:ListResponse'
S_PATCH='urn:ietf:params:scim:api:messages:2.0:PatchOp'
S_ERROR='urn:ietf:params:scim:api:messages:2.0:Error'
S_SPC='urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig'
S_RT='urn:ietf:params:scim:schemas:core:2.0:ResourceType'
S_SCHEMA='urn:ietf:params:scim:schemas:core:2.0:Schema'
SCIM_DEFAULTS=dict(default_role='member',provider='auto',deactivate='offboard')   # auto (1.329.0): nobody chose; the hub's only team sign-in provider counts, see _scim_person
DEACTIVATE=('offboard','disable')
PAGE_MAX=200; MAX_TOKENS=10; LABEL_MAX=60; TEXT_MAX=254; MAX_EMAILS=10; MAX_OPS=100; MAX_MEMBERS_CALL=1000
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS scim_tokens(id TEXT PRIMARY KEY,label TEXT NOT NULL,hash TEXT UNIQUE NOT NULL,created REAL NOT NULL,
  created_by TEXT NOT NULL DEFAULT '',last_used REAL)''')

class ScimError(Exception):
 """A SCIM error response: HTTP status, detail and, where RFC 7644 names one, scimType (uniqueness, invalidFilter, invalidValue, ...)."""
 def __init__(self,status,detail,scim_type=''):
  super().__init__(detail); self.status,self.detail,self.scim_type=status,detail,scim_type
def scim_error_body(e):
 return {'schemas':[S_ERROR],'status':str(e.status),'detail':e.detail,**({'scimType':e.scim_type} if e.scim_type else {})}

def _h(value): return hashlib.sha256(value.encode()).hexdigest()
def _iso(t): return time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(t))
def _conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='scim'").fetchone()
 try: saved=json.loads(r['value']) if r else {}
 except ValueError: saved={}
 return {k:saved.get(k,v) if isinstance(saved,dict) else v for k,v in SCIM_DEFAULTS.items()}

# ---- the portal (owners only) ------------------------------------------------------------------------------------------------------------------
def scim_settings():
 """Admin (portal), owners: provisioning (SCIM) for your identity provider: whether the hub is multi-user, the tokens (never the secrets), the
 settings (role for new people, which team sign-in provider invites them, what turning someone off does), and how many people and groups the
 provider manages. The base URL to give the provider is the hub's address plus /scim/v2."""
 with connect() as c:
  conf=_conf(c)
  providers=[dict(id=r['id'],name=json.loads(r['data']).get('name',r['id'])) for r in c.execute('SELECT id,data FROM sso_providers ORDER BY created')]
  return dict(mode=hub_mode(c),settings=conf,roles=list(PERSON_ROLES),deactivate_options=list(DEACTIVATE),providers=providers,
   tokens=[dict(id=r['id'],label=r['label'],created=r['created'],created_by=r['created_by'],last_used=r['last_used']) for r in c.execute('SELECT * FROM scim_tokens ORDER BY created')],
   people=c.execute('SELECT COUNT(*) FROM scim_users').fetchone()[0],groups=c.execute("SELECT COUNT(*) FROM hub_groups WHERE source='scim'").fetchone()[0])
def _multi(c):
 if hub_mode(c)!='multi': raise ValueError('Provisioning is for a hub for more than one person: switch the hub to multi-user first (Settings, Teamwork, Hub mode)')
def scim_settings_set(default_role: str | None=None,provider: str | None=None,deactivate: str | None=None):
 """Admin (portal), owners, fresh sign-in: the role new provisioned people get on the hub (maintainer, member or viewer), the team sign-in
 provider their invite is for (auto: the hub's only one; '' for none), and what turning someone off in the provider does: offboard (revoke every key, app and session)
 or disable (their keys stop working but are kept)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _multi(c); conf=_conf(c)
  if default_role is not None:
   if default_role not in PERSON_ROLES: raise ValueError('default_role must be maintainer, member or viewer')
   conf['default_role']=default_role
  if provider is not None:
   if provider not in ('','auto') and not c.execute('SELECT 1 FROM sso_providers WHERE id=?',(provider,)).fetchone(): raise ValueError('No such team sign-in provider')
   conf['provider']=provider
  if deactivate is not None:
   if deactivate not in DEACTIVATE: raise ValueError('deactivate must be offboard or disable')
   conf['deactivate']=deactivate
  c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('scim',?)",(json.dumps(conf,sort_keys=True),))
 return scim_settings()
def scim_token_create(label: str='Identity provider',_actor=None):
 """Admin (portal), owners, fresh sign-in: make a provisioning token for your identity provider. The token is shown once: paste it into the
 provider with the base URL. Anyone holding it can add, change and turn off people on this hub, so keep it only there."""
 if not isinstance(label,str) or not ' '.join(label.split()) or len(' '.join(label.split()))>LABEL_MAX: raise ValueError(f'A name of 1 to {LABEL_MAX} characters is required')
 label=' '.join(label.split()); secret='scim_'+secrets.token_urlsafe(32)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _multi(c)
  if c.execute('SELECT COUNT(*) FROM scim_tokens').fetchone()[0]>=MAX_TOKENS: raise ValueError(f'Up to {MAX_TOKENS} provisioning tokens: revoke one first')
  tid='st_'+secrets.token_hex(6)
  c.execute('INSERT INTO scim_tokens(id,label,hash,created,created_by) VALUES(?,?,?,?,?)',(tid,label,_h(secret),time.time(),'the hub account' if not _actor else _actor.get('name','')[:120]))
 return dict(id=tid,label=label,token=secret)
def scim_token_revoke(id: str):
 """Admin (portal), owners: revoke a provisioning token. The provider using it is refused from now on; people and groups it made stay."""
 with connect() as c:
  if c.execute('DELETE FROM scim_tokens WHERE id=?',(id,)).rowcount!=1: raise ValueError('No such provisioning token')
 return scim_settings()

# ---- the provider's side (hubweb/scim_web.py) ----------------------------------------------------------------------------------------------------
def scim_auth(secret):
 """The token this secret is, as {id, label}, or None. Marks it used (at most once a minute)."""
 if not isinstance(secret,str) or not secret.startswith('scim_') or len(secret)>200: return None
 with connect() as c:
  r=c.execute('SELECT id,label,last_used FROM scim_tokens WHERE hash=?',(_h(secret),)).fetchone()
  if not r: return None
  now=time.time()
  if not r['last_used'] or now-r['last_used']>60: c.execute('UPDATE scim_tokens SET last_used=? WHERE id=?',(now,r['id']))
  return dict(id=r['id'],label=r['label'])
def scim_ready():
 """'' when provisioning may run, else why not (a one-person hub)."""
 with connect() as c: return '' if hub_mode(c)=='multi' else 'This hub is for one person: provisioning works on a multi-user hub only'
def _ready(c):
 if hub_mode(c)!='multi': raise ScimError(403,'This hub is for one person: provisioning works on a multi-user hub only')

def scim_service_provider_config(base):
 return {'schemas':[S_SPC],'patch':{'supported':True},'bulk':{'supported':False,'maxOperations':0,'maxPayloadSize':0},
  'filter':{'supported':True,'maxResults':PAGE_MAX},'changePassword':{'supported':False},'sort':{'supported':False},'etag':{'supported':False},
  'authenticationSchemes':[{'type':'oauthbearertoken','name':'Bearer token','description':'A provisioning token made in the hub portal (Settings, People, Provisioning)','primary':True}],
  'meta':{'resourceType':'ServiceProviderConfig','location':base+'/ServiceProviderConfig'}}
def scim_resource_types(base):
 return [{'schemas':[S_RT],'id':'User','name':'User','endpoint':'/Users','schema':S_USER,'meta':{'resourceType':'ResourceType','location':base+'/ResourceTypes/User'}},
         {'schemas':[S_RT],'id':'Group','name':'Group','endpoint':'/Groups','schema':S_GROUP,'meta':{'resourceType':'ResourceType','location':base+'/ResourceTypes/Group'}}]
def _attr(name,type_='string',multi=False,required=False,mutability='readWrite',uniqueness='none',sub=None):
 a=dict(name=name,type=type_,multiValued=multi,required=required,caseExact=False,mutability=mutability,returned='default',uniqueness=uniqueness)
 if sub: a['subAttributes']=sub
 return a
def scim_schemas(base):
 user=[_attr('userName',required=True,uniqueness='server'),_attr('externalId'),_attr('displayName'),_attr('active','boolean'),
  _attr('name','complex',sub=[_attr('givenName'),_attr('familyName'),_attr('formatted')]),
  _attr('emails','complex',True,sub=[_attr('value'),_attr('type'),_attr('primary','boolean')]),
  _attr('groups','complex',True,mutability='readOnly',sub=[_attr('value',mutability='readOnly'),_attr('display',mutability='readOnly')])]
 group=[_attr('displayName',required=True,uniqueness='server'),_attr('externalId'),_attr('members','complex',True,sub=[_attr('value',mutability='immutable'),_attr('display',mutability='readOnly')])]
 return [{'schemas':[S_SCHEMA],'id':S_USER,'name':'User','description':'A person on the hub','attributes':user,'meta':{'resourceType':'Schema','location':base+'/Schemas/'+S_USER}},
         {'schemas':[S_SCHEMA],'id':S_GROUP,'name':'Group','description':'A hub group','attributes':group,'meta':{'resourceType':'Schema','location':base+'/Schemas/'+S_GROUP}}]

# ---- values --------------------------------------------------------------------------------------------------------------------------------------
def _text(v,what,required=False):
 if v is None or v=='':
  if required: raise ScimError(400,f'{what} is required','invalidValue')
  return ''
 if not isinstance(v,str) or len(v)>TEXT_MAX: raise ScimError(400,f'{what} must be text of up to {TEXT_MAX} characters','invalidValue')
 return ' '.join(v.split()) if what!='externalId' else v.strip()
def _bool(v):
 if isinstance(v,bool): return v
 if isinstance(v,str) and v.strip().lower() in ('true','false'): return v.strip().lower()=='true'   # Microsoft Entra ID sends "True" and "False"
 raise ScimError(400,'active must be true or false','invalidValue')
def _emails(v):
 if v in (None,''): return []
 if not isinstance(v,list): raise ScimError(400,'emails must be a list','invalidValue')
 out=[]
 for e in v[:MAX_EMAILS]:
  if not isinstance(e,dict) or not isinstance(e.get('value'),str) or len(e['value'])>TEXT_MAX: raise ScimError(400,'Each email is {"value": ...}','invalidValue')
  out.append(dict(value=e['value'].strip(),**({'type':str(e['type'])[:30]} if isinstance(e.get('type'),str) else {}),**({'primary':True} if e.get('primary') in (True,'true','True') else {})))
 return out
def _primary(emails,user_name):
 for pick in (lambda e:e.get('primary'),lambda e:e.get('type')=='work',lambda e:True):
  for e in emails:
   if pick(e) and re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',e['value']): return e['value'].lower()
 return user_name.lower() if re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',user_name or '') else ''
_KEYS={'username':'userName','externalid':'externalId','displayname':'displayName','active':'active','name':'name','emails':'emails',
 'name.givenname':'givenName','name.familyname':'familyName','name.formatted':'formatted'}
def _profile(body):
 """The attributes the hub keeps from a User body (attribute names are case-insensitive; anything else, like the enterprise extension, is
 ignored)."""
 if not isinstance(body,dict): raise ScimError(400,'The body must be a JSON object','invalidSyntax')
 out={}
 for k,v in body.items():
  key=_KEYS.get(str(k).lower())
  if key=='name':
   if v is not None and not isinstance(v,dict): raise ScimError(400,'name must be an object','invalidValue')
   for nk,nv in (v or {}).items():
    sub={'givenname':'givenName','familyname':'familyName','formatted':'formatted'}.get(str(nk).lower())
    if sub: out[sub]=_text(nv,'name.'+sub)
  elif key in ('givenName','familyName','formatted'): out[key]=_text(v,key)
  elif key=='emails': out['emails']=_emails(v)
  elif key=='active': out['active']=_bool(v)
  elif key: out[key]=_text(v,key)
 return out
def _display(p):
 name=p.get('displayName') or p.get('formatted') or ' '.join(x for x in (p.get('givenName'),p.get('familyName')) if x) or p.get('userName') or 'Person'
 return ' '.join(name.split())[:72]
def _unique_name(c,base,user=''):
 name=base; n=2
 while c.execute('SELECT 1 FROM users WHERE name=? COLLATE NOCASE AND id<>?',(name,user)).fetchone(): name=f'{base} ({n})'; n+=1
 return name

# ---- users -----------------------------------------------------------------------------------------------------------------------------------------
def _scim_row(c,user):
 r=c.execute('SELECT * FROM scim_users WHERE user=?',(user,)).fetchone() if isinstance(user,str) else None
 if not r: raise ScimError(404,'No such user')
 return r
def _user_res(c,r,base):
 d=json.loads(r['data'] or '{}'); u=c.execute('SELECT name FROM users WHERE id=?',(r['user'],)).fetchone()
 name={k:d[k] for k in ('givenName','familyName','formatted') if d.get(k)}
 res={'schemas':[S_USER],'id':r['user'],'userName':r['user_name'],'active':bool(r['active']),'displayName':d.get('displayName') or (u['name'] if u else ''),
  'groups':[{'value':g['id'],'display':g['name'],'$ref':base+'/Groups/'+g['id']} for g in c.execute("SELECT g.id,g.name FROM group_members m JOIN hub_groups g ON g.id=m.grp WHERE m.user=? AND g.source='scim' ORDER BY g.name COLLATE NOCASE",(r['user'],))],
  'meta':{'resourceType':'User','created':_iso(r['created']),'lastModified':_iso(r['updated']),'location':base+'/Users/'+r['user']}}
 if r['external_id']: res['externalId']=r['external_id']
 if name: res['name']=name
 if d.get('emails'): res['emails']=d['emails']
 return res
def _set_invite(c,user,email,conf):
 """The invite for the chosen team sign-in provider follows the person's email, until they have signed in there."""
 prov=conf.get('provider')
 if not prov or not c.execute('SELECT 1 FROM sso_providers WHERE id=?',(prov,)).fetchone(): return
 if c.execute('SELECT 1 FROM sso_identities WHERE provider=? AND user=?',(prov,user)).fetchone(): return
 c.execute('DELETE FROM sso_invites WHERE provider=? AND user=?',(prov,user))
 if email and not c.execute('SELECT 1 FROM sso_invites WHERE provider=? AND email=?',(prov,email)).fetchone():
  c.execute('INSERT INTO sso_invites VALUES(?,?,?,?)',(prov,email,user,time.time()))
def _scim_person(c,provider_id,email):
 """Who the identity provider made for this verified email, when nobody chose a team sign-in provider for the invites and the hub has only this one
 (1.329.0). Without it their first sign-in made a second person, whom turning them off at the provider did not reach."""
 if _conf(c)['provider']!='auto' or c.execute('SELECT COUNT(*) FROM sso_providers').fetchone()[0]!=1: return ''
 found=[r['user'] for r in c.execute('SELECT s.user,s.user_name,s.data FROM scim_users s JOIN users u ON u.id=s.user')
        if email in {r['user_name'].lower(),*(str(e.get('value','')).lower() for e in json.loads(r['data']).get('emails') or [])}]
 found=[u for u in found if not c.execute('SELECT 1 FROM sso_identities WHERE provider=? AND user=?',(provider_id,u)).fetchone()]
 return found[0] if len(found)==1 else ''
SCIM_PERSON[0]=_scim_person
def _turn_off(c,user,conf,by,why):
 """The provider turned a person off: offboard or disable them (setting). Returns ('offboarded', summary), ('disabled', None) or ('', None)."""
 person=_row(c,user)
 if _last_owner(c,user)=='last owner':
  raise ScimError(409,f"{person['name']} is the last owner who can sign in to this hub: make someone else a co-owner first, then turn them off again")
 if conf['deactivate']=='offboard':
  try: return 'offboarded',offboard_in(c,user,by,why)
  except ValueError as e: raise ScimError(409,str(e))
 if person['disabled']: return '',None
 from hubstore.calendar_feed import cf_forget_person
 c.execute('UPDATE users SET disabled=? WHERE id=?',(time.time(),user)); cf_forget_person(c,user)   # 1.255.0: as person_set does (hubstore/users.py)
 pt_person_gone(c,user,person['name'],time.time())   # 1.259.0: the same
 from hubstore.outside_store import od_person_gone
 od_person_gone(c,user,time.time())   # 1.261.0
 _end_work(c,_keys_of_person(c,user),f"{person['name']} was turned off by the identity provider")
 c.execute('DELETE FROM sso_sessions WHERE user=?',(user,))
 return 'disabled',None
def _apply_user(c,user,old,new,conf,by,record):
 """Store a person's new profile and act on what changed: their hub name, the invite, and turning them off or on."""
 now=time.time(); person=_row(c,user)
 if new.get('userName','').lower()!=(old.get('userName') or '').lower() and c.execute('SELECT 1 FROM scim_users WHERE user_name=? AND user<>?',(new['userName'],user)).fetchone():
  raise ScimError(409,'Another person already has that userName','uniqueness')
 data={k:new[k] for k in ('displayName','givenName','familyName','formatted','emails') if new.get(k)}
 c.execute('UPDATE scim_users SET user_name=?,external_id=?,data=?,active=?,updated=? WHERE user=?',(new['userName'],new.get('externalId',''),json.dumps(data,sort_keys=True),int(new['active']),now,user))
 name=_unique_name(c,_display(new),user)
 if _display(new)!=_display(old) and name!=person['name']:
  c.execute('UPDATE users SET name=? WHERE id=?',(name,user)); record.append(('scim_user_renamed',name,dict(was=person['name'])))
 email=_primary(new.get('emails') or [],new['userName'])
 if email!=_primary(old.get('emails') or [],old.get('userName') or ''): _set_invite(c,user,email,conf)
 if old.get('active',True) and not new['active']:
  state,summary=_turn_off(c,user,conf,by,'turned off by the identity provider')
  if state: record.append(('scim_user_'+('offboarded' if state=='offboarded' else 'disabled'),name,summary or {}))
  return state,summary
 if not old.get('active',True) and new['active'] and person['disabled']:
  c.execute('UPDATE users SET disabled=NULL WHERE id=?',(user,)); person_kept(c,user); _set_invite(c,user,email,conf)
  record.append(('scim_user_enabled',name,{}))
  return 'enabled',None
 return '',None
def _old_profile(r):
 d=json.loads(r['data'] or '{}')
 return dict(d,userName=r['user_name'],externalId=r['external_id'],active=bool(r['active']))
def _after(state,name,summary,by):
 if state=='offboarded': offboard_alert(name,summary,by)
 elif state=='disabled': alert_people('Person turned off',f'{name} was turned off by {by}. Their keys are kept but stop working.')
 elif state=='enabled': alert_people('Person back',f'{name} was turned on again by {by}.')
 elif state=='created': alert_people('Person added',f'{name} was added to the hub by {by}.')

def _filter(text,allowed):
 """[(attribute, value)] from a filter of eq clauses joined by and: what Okta and Microsoft Entra ID send. Anything else is invalidFilter."""
 if not text: return []
 if not isinstance(text,str) or len(text)>1000: raise ScimError(400,'Filter too long','invalidFilter')
 out=[]
 for part in re.split(r'\s+and\s+',text.strip(),flags=re.I):
  m=re.fullmatch(r'\s*members\[\s*value\s+eq\s+("(?:[^"\\]|\\.)*")\s*\]\s*',part,re.I)
  if m: attr,raw='members.value',m.group(1)
  else:
   m=re.fullmatch(r'\s*([A-Za-z][\w.:]*(?:\[[^\]]*\])?(?:\.\w+)?)\s+eq\s+("(?:[^"\\]|\\.)*"|true|false)\s*',part,re.I)
   if not m: raise ScimError(400,'Only "attribute eq value" filters, joined by and, are supported','invalidFilter')
   attr,raw=m.group(1).lower(),m.group(2)
   attr=re.sub(r'\[type eq "[^"]*"\]','',attr)
  try: value=json.loads(raw if raw.startswith('"') else raw.lower())
  except ValueError: raise ScimError(400,'Bad filter value','invalidFilter')
  if attr not in allowed: raise ScimError(400,f'Filtering on {attr} is not supported','invalidFilter')
  out.append((attr,value))
 return out
def _page(start,count):
 try: start=max(1,int(start or 1)); count=PAGE_MAX if count in (None,'') else max(0,min(int(count),PAGE_MAX))
 except (TypeError,ValueError): raise ScimError(400,'startIndex and count must be numbers','invalidValue')
 return start,count
def _list(resources,total,start):
 return {'schemas':[S_LIST],'totalResults':total,'startIndex':start,'itemsPerPage':len(resources),'Resources':resources}
def scim_users_list(base,filter='',start=1,count=None):
 start,count=_page(start,count)
 clauses=_filter(filter,('id','username','externalid','emails.value','emails'))
 with connect() as c:
  _ready(c)
  rows=c.execute('SELECT * FROM scim_users ORDER BY created').fetchall()
  def match(r):
   d=json.loads(r['data'] or '{}')
   for attr,v in clauses:
    v=str(v).lower()
    if attr=='id' and r['user'].lower()!=v: return False
    if attr=='username' and r['user_name'].lower()!=v: return False
    if attr=='externalid' and r['external_id'].lower()!=v: return False
    if attr in ('emails.value','emails') and v not in {e['value'].lower() for e in d.get('emails',[])}: return False
   return True
  hits=[r for r in rows if match(r)]
  return _list([_user_res(c,r,base) for r in hits[start-1:start-1+count]],len(hits),start)
def scim_user_get(base,user):
 with connect() as c: _ready(c); return _user_res(c,_scim_row(c,user),base)
def scim_user_create(base,body,by):
 """Returns (resource, [(op, target, detail)] for the audit trail)."""
 p=_profile(body); p['userName']=_text(p.get('userName'),'userName',True); p.setdefault('active',True)
 record=[]; state='created'; summary=None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ready(c); conf=_conf(c)
  if c.execute('SELECT 1 FROM scim_users WHERE user_name=?',(p['userName'],)).fetchone(): raise ScimError(409,'A user with that userName already exists','uniqueness')
  email=_primary(p.get('emails') or [],p['userName'])
  linked=c.execute('SELECT i.user FROM sso_identities i JOIN users u ON u.id=i.user WHERE lower(i.email)=? AND i.user NOT IN (SELECT user FROM scim_users) ORDER BY i.last_seen DESC LIMIT 1',(email,)).fetchone() if email else None
  now=time.time()
  if linked:
   user=linked['user']; name=_row(c,user)['name']; state='linked'; record.append(('scim_user_linked',name,dict(id=user)))
  else:
   if c.execute('SELECT COUNT(*) FROM users').fetchone()[0]>=MAX_PEOPLE: raise ScimError(409,f'A hub holds up to {MAX_PEOPLE} people')
   if hosted_limits.refusal(c,'people'): raise ScimError(409,hosted_limits.refusal(c,'people'))   # hub 1.135.0: a hosted team's plan
   user='u_'+secrets.token_hex(6); name=_unique_name(c,_display(p))
   c.execute('INSERT INTO users(id,name,role,disabled,created,note) VALUES(?,?,?,NULL,?,?)',(user,name,conf['default_role'],now,f'Provisioned by {by}'[:300]))
   record.append(('scim_user_created',name,dict(id=user,role=conf['default_role'])))
  c.execute('INSERT INTO scim_users(user,user_name,external_id,data,active,created,updated) VALUES(?,?,?,?,1,?,?)',(user,p['userName'],p.get('externalId',''),'{}',now,now))
  from hubstore.person_passkeys import pk_moved
  pk_moved(c,user)   # 1.332.0: the identity provider decides whether they come in from now on
  if state=='created': _set_invite(c,user,email,conf); before=dict(userName=p['userName'],active=True)
  else: before=dict(p,active=True)   # a person who was already here keeps their hub name and sign-in
  st,summary=_apply_user(c,user,before,p,conf,by,record)
  res=_user_res(c,_scim_row(c,user),base); name=_row(c,user)['name']
 if state=='created': _after('created',name,None,by)
 _after(st,name,summary,by)
 return res,record
def scim_user_replace(base,user,body,by):
 p=_profile(body); p['userName']=_text(p.get('userName'),'userName',True); p.setdefault('active',True); record=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ready(c); r=_scim_row(c,user); old=_old_profile(r)
  st,summary=_apply_user(c,user,old,p,_conf(c),by,record)
  record.insert(0,('scim_user_replaced',_row(c,user)['name'],dict(id=user)))
  res=_user_res(c,_scim_row(c,user),base); name=_row(c,user)['name']
 _after(st,name,summary,by)
 return res,record
def _patch_ops(body):
 if not isinstance(body,dict) or not isinstance(body.get('Operations'),list) or not body['Operations']: raise ScimError(400,'A PATCH needs Operations','invalidSyntax')
 if len(body['Operations'])>MAX_OPS: raise ScimError(400,f'Up to {MAX_OPS} operations at a time','tooMany')
 out=[]
 for o in body['Operations']:
  if not isinstance(o,dict) or str(o.get('op','')).lower() not in ('add','replace','remove'): raise ScimError(400,'Each operation is add, replace or remove','invalidSyntax')
  path=o.get('path')
  if path is not None and (not isinstance(path,str) or len(path)>300): raise ScimError(400,'path must be text','invalidPath')
  out.append((str(o['op']).lower(),(path or '').strip(),o.get('value')))
 return out
def scim_user_patch(base,user,body,by):
 ops=_patch_ops(body); record=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ready(c); r=_scim_row(c,user); old=_old_profile(r); new=dict(old)
  for op,path,value in ops:
   if not path:
    if op=='remove': raise ScimError(400,'remove needs a path','noTarget')
    new.update(_profile(value))
    continue
   low=re.sub(r'^urn:ietf:params:scim:schemas:core:2\.0:user:','',path.lower())
   if low.startswith('emails'):
    if op=='remove': new['emails']=[]; continue
    if isinstance(value,list): new['emails']=_emails(value); continue
    m=re.fullmatch(r'emails\[type eq "([^"]*)"\]\.value',low)
    if m:
     v=_text(value,'email'); kind=m.group(1); emails=[dict(e) for e in new.get('emails') or [] if e.get('type','').lower()!=kind]
     new['emails']=([dict(value=v,type=kind,primary=True)] if v else [])+emails
    continue
   key=_KEYS.get(low)
   if not key: continue   # an attribute the hub does not keep (title, the enterprise extension, ...)
   if op=='remove':
    if key in ('userName','active'): raise ScimError(400,f'{key} cannot be removed','mutability')
    new.pop(key,None)
    if key=='name': [new.pop(k,None) for k in ('givenName','familyName','formatted')]
    continue
   if key=='name':
    if op=='replace': [new.pop(k,None) for k in ('givenName','familyName','formatted')]
    new.update(_profile({'name':value}))
   elif key in ('givenName','familyName','formatted'): new[key]=_text(value,key)
   else: new.update(_profile({key:value}))
  new['userName']=_text(new.get('userName'),'userName',True)
  st,summary=_apply_user(c,user,old,new,_conf(c),by,record)
  record.insert(0,('scim_user_patched',_row(c,user)['name'],dict(id=user,operations=len(ops))))
  res=_user_res(c,_scim_row(c,user),base); name=_row(c,user)['name']
 _after(st,name,summary,by)
 return res,record
def scim_user_delete(user,by):
 """The provider removed the person: offboard them and stop managing them (they stay on the hub, disabled, with their work)."""
 record=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ready(c); _scim_row(c,user); person=_row(c,user)
  if _last_owner(c,user)=='last owner': raise ScimError(409,f"{person['name']} is the last owner who can sign in to this hub: make someone else a co-owner first")
  try: summary=offboard_in(c,user,by,'removed by the identity provider')
  except ValueError as e: raise ScimError(409,str(e))
  for g in [r[0] for r in c.execute("SELECT m.grp FROM group_members m JOIN hub_groups g ON g.id=m.grp WHERE m.user=? AND g.source='scim'",(user,))]:
   _sm(c,g,remove={user})
  c.execute('DELETE FROM scim_users WHERE user=?',(user,))
  record.append(('scim_user_deleted',person['name'],dict(summary,id=user)))
 offboard_alert(person['name'],summary,by)
 return record

# ---- groups ----------------------------------------------------------------------------------------------------------------------------------------
def _sm(c,gid,**change):
 try: return _scim_members(c,gid,**change)
 except ValueError as e: raise ScimError(400,str(e),'invalidValue')
def _group_row(c,gid):
 r=c.execute("SELECT * FROM hub_groups WHERE id=? AND source='scim'",(gid,)).fetchone() if isinstance(gid,str) else None
 if not r: raise ScimError(404,'No such group')
 return r
def _group_res(c,r,base,members=True):
 res={'schemas':[S_GROUP],'id':r['id'],'displayName':r['name'],'meta':{'resourceType':'Group','created':_iso(r['created']),'lastModified':_iso(r['updated']),'location':base+'/Groups/'+r['id']}}
 if r['external_id']: res['externalId']=r['external_id']
 if members: res['members']=[{'value':m['user'],'display':m['name'],'$ref':base+'/Users/'+m['user']} for m in
  c.execute('SELECT gm.user,u.name FROM group_members gm JOIN users u ON u.id=gm.user WHERE gm.grp=? ORDER BY u.name COLLATE NOCASE',(r['id'],))]
 return res
def _member_ids(c,value):
 if value in (None,''): return set()
 if isinstance(value,dict): value=[value]
 if not isinstance(value,list) or len(value)>MAX_MEMBERS_CALL: raise ScimError(400,f'members must be a list of up to {MAX_MEMBERS_CALL}','invalidValue')
 ids=set()
 for m in value:
  v=m.get('value') if isinstance(m,dict) else None
  if not isinstance(v,str) or not c.execute('SELECT 1 FROM scim_users WHERE user=?',(v,)).fetchone(): raise ScimError(400,f'No such user: {str(v)[:60]}','invalidValue')   # only people this provider manages
  ids.add(v)
 return ids
def _group_profile(body):
 if not isinstance(body,dict): raise ScimError(400,'The body must be a JSON object','invalidSyntax')
 return {{'displayname':'displayName','externalid':'externalId','members':'members'}[k.lower()]:v for k,v in body.items() if isinstance(k,str) and k.lower() in ('displayname','externalid','members')}
def _rename(c,gid,name):
 try: name=_gname(name)
 except ValueError as e: raise ScimError(400,str(e),'invalidValue')
 if c.execute('SELECT 1 FROM hub_groups WHERE name=? AND id<>?',(name,gid)).fetchone(): raise ScimError(409,'A group with that name already exists on the hub','uniqueness')
 c.execute('UPDATE hub_groups SET name=?,updated=? WHERE id=?',(name,time.time(),gid))
def scim_groups_list(base,filter='',start=1,count=None,members=True):
 start,count=_page(start,count)
 clauses=_filter(filter,('id','displayname','externalid','members.value'))
 with connect() as c:
  _ready(c)
  rows=c.execute("SELECT * FROM hub_groups WHERE source='scim' ORDER BY created").fetchall()
  def match(r):
   for attr,v in clauses:
    v=str(v)
    if attr=='id' and r['id']!=v: return False
    if attr=='displayname' and r['name'].lower()!=v.lower(): return False
    if attr=='externalid' and r['external_id']!=v: return False
    if attr=='members.value' and not c.execute('SELECT 1 FROM group_members WHERE grp=? AND user=?',(r['id'],v)).fetchone(): return False
   return True
  hits=[r for r in rows if match(r)]
  return _list([_group_res(c,r,base,members) for r in hits[start-1:start-1+count]],len(hits),start)
def scim_group_get(base,gid,members=True):
 with connect() as c: _ready(c); return _group_res(c,_group_row(c,gid),base,members)
def scim_group_create(base,body,by):
 p=_group_profile(body); record=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ready(c)
  name=_text(p.get('displayName'),'displayName',True)
  if c.execute('SELECT 1 FROM hub_groups WHERE name=?',(name,)).fetchone(): raise ScimError(409,'A group with that name already exists on the hub','uniqueness')
  try: gid=_scim_group_new(c,name,_text(p.get('externalId'),'externalId'))
  except ValueError as e: raise ScimError(400,str(e),'invalidValue')
  added,_=_sm(c,gid,add=_member_ids(c,p.get('members')))
  record.append(('scim_group_created',name,dict(id=gid,members=added)))
  return _group_res(c,_group_row(c,gid),base),record
def scim_group_replace(base,gid,body,by):
 p=_group_profile(body); record=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ready(c); r=_group_row(c,gid)
  name=_text(p.get('displayName'),'displayName',True)
  if name!=r['name']: _rename(c,gid,name)
  c.execute('UPDATE hub_groups SET external_id=? WHERE id=?',(_text(p.get('externalId'),'externalId'),gid))
  added,removed=_sm(c,gid,replace=_member_ids(c,p.get('members')))
  record.append(('scim_group_replaced',name,dict(id=gid,added=added,removed=removed)))
  return _group_res(c,_group_row(c,gid),base),record
def scim_group_patch(base,gid,body,by):
 ops=_patch_ops(body); record=[]; added=removed=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ready(c); r=_group_row(c,gid)
  for op,path,value in ops:
   low=path.lower()
   if not path:
    if op=='remove': raise ScimError(400,'remove needs a path','noTarget')
    p=_group_profile(value)
    if 'displayName' in p: _rename(c,gid,_text(p['displayName'],'displayName',True))
    if 'externalId' in p: c.execute('UPDATE hub_groups SET external_id=? WHERE id=?',(_text(p['externalId'],'externalId'),gid))
    if 'members' in p:
     a,d=_sm(c,gid,**({'replace':_member_ids(c,p['members'])} if op=='replace' else {'add':_member_ids(c,p['members'])})); added+=a; removed+=d
    continue
   m=re.fullmatch(r'members\[\s*value\s+eq\s+"([^"]*)"\s*\]',low)
   if m and op=='remove':
    target=re.fullmatch(r'members\[\s*value\s+eq\s+"([^"]*)"\s*\]',path,re.I).group(1)
    _,d=_sm(c,gid,remove={target}); removed+=d; continue
   if low=='members':
    if op=='remove':
     ids=_member_ids(c,value) if value not in (None,'',[]) else {u[0] for u in c.execute('SELECT user FROM group_members WHERE grp=?',(gid,))}
     _,d=_sm(c,gid,remove=ids); removed+=d
    elif op=='add': a,_=_sm(c,gid,add=_member_ids(c,value)); added+=a
    else: a,d=_sm(c,gid,replace=_member_ids(c,value)); added+=a; removed+=d
    continue
   if low=='displayname':
    if op=='remove': raise ScimError(400,'displayName cannot be removed','mutability')
    _rename(c,gid,_text(value,'displayName',True)); continue
   if low=='externalid':
    c.execute('UPDATE hub_groups SET external_id=? WHERE id=?',('' if op=='remove' else _text(value,'externalId'),gid)); continue
   raise ScimError(400,f'Unsupported path {path[:80]}','invalidPath')
  r=_group_row(c,gid)
  record.append(('scim_group_patched',r['name'],dict(id=gid,operations=len(ops),added=added,removed=removed)))
  return _group_res(c,r,base),record
def scim_group_delete(gid,by):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ready(c); r=_group_row(c,gid)
  lost=_scim_group_delete(c,gid)
 if lost: alert_people('Group removed',f"The group {r['name']} was removed by {by}: {lost} {'people' if lost!=1 else 'person'} lost access to its projects.")
 return [('scim_group_deleted',r['name'],dict(id=gid,lost=lost))]
