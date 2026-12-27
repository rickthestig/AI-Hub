"""Team sign-in with SSO (hub 1.44.0; docs/pending/ai-context-sso.md): on a multi-user hub, people sign in themselves through the owner's
OpenID Connect provider (Google, Microsoft Entra ID, Okta, Keycloak or any other OIDC issuer) instead of only working through keys the owner
makes for them. The protocol side (discovery, the token exchange, checking the ID token) is hubweb/oidc.py; the pages and the Guard's side are
hubweb/sso_web.py. This module keeps what is stored.

- Providers (sso_providers): the owner's settings, one row each. The client secret is kept in its own column and never read back out.
- Who is who (sso_identities): a provider's subject (`sub`, never the email, which can change hands) belongs to one person. An invite
  (sso_invites) links a person the owner already added to the first sign-in with that verified email.
- Groups to roles: each provider's rules map a group from its groups claim to a hub-wide role, or to a role in one project. A person's hub-wide
  role is the highest their groups give (or the provider's default role; none means they may not sign in). With sync on, each sign-in sets it
  again and keeps the rule-made project memberships (sso_members) in step: a group that is gone takes its membership away. A membership the
  owner or a maintainer set by hand is never touched by the rules.
- Sessions (sso_sessions): a person's browser session, a hash only, with a shorter life than the owner's (SSO_IDLE, SSO_ABSOLUTE) and a fresh window
  (SSO_FRESH) for steps that make keys or admit apps. Each session acts through the person's portal key (`ps_` id, SSO_PORTAL_LABEL): an ordinary key
  tied to them, so the member check, scoping, guardrails, rates and the audit trail treat the browser like any of their keys. Its secret is never
  made, so it works only through a session. Revoking it signs them out.
- Sign-in requests (sso_requests): state, nonce, PKCE verifier and the browser binding of a sign-in in progress, single use, ten minutes.

- Admin roles (hub 1.45.0, hubstore/admins.py): a rule {"group", "admin"} gives a hub admin role (owner, security, people or auditor) instead of
  a person's role. ADMIN_SYNC (set by admins.py) applies it inside the sign-in's transaction; a role the owner granted by hand is never touched.
- Hub groups (hub 1.46.0, hubstore/groups.py): a rule {"group", "hub_group"} puts whoever signs in with that group into a hub group made by
  hand (GROUP_SYNC, set by groups.py), so the projects the group reaches follow; with sync on, a group that is gone takes them out again. Such a
  rule never lets anyone in by itself, and a provisioned group (SCIM) is never named by one: its provider keeps its members.

Team sign-in never makes anyone the hub's own account: that account keeps the passkey or password sign-in (hubweb/portal_login.py), which works
whatever the provider does. Only an owner's rule ({"group", "admin": "owner"}) makes someone a co-owner, who still signs in as themselves. Team
sign-in is only for a multi-user hub: on a one-person hub invites refuse, people's sessions stop working and their sign-ins are turned away, but
their settings are kept for switching back.

- Your own provider on a one-person hub (hub 1.47.0, sso_owner): a homelab often already has one (Keycloak, Authentik, Authelia, Google or
  Microsoft). The owner adds a provider with only its own settings (no group rules, nobody created) and links the one account they sign in with
  there to the hub's account, from a fresh portal session. From then on that account, and only that account (its `sub` at that issuer and client),
  signs in to the portal, confirms it is them (step-up) and approves apps, beside the passkey or password, which keep working. Changing the
  provider's issuer or client, removing it, or unlinking ends the link. A multi-user hub ignores the link (its own account signs in with its
  passkey or password) and keeps it for switching back. New tables only."""
import hashlib, json, re, secrets, time
from hubstore.db import connect
from hubstore import hosted_limits
from hubstore.teamwork import hub_mode
from hubstore.guardrails import key_turned_away as _guardrail_away
from hubstore.person_passkeys import PASSKEY, pk_identity, pk_moved, pk_offered, pk_refusal
from hubstore.policy import Forbidden
from hubstore.signin_rules import session_limits, sessions_trim, signin_rules
from hubstore.users import ADMIN_ROLES, PERSON_ROLES, RANK, _audit, _end_work, _key_turned_away, _keys_of, _lower, _person, _person_projects_view, _row

SSO_FRESH,SSO_IDLE,SSO_ABSOLUTE=300,2*3600,8*3600
SSO_REQUEST_SECONDS=600; SSO_MAX_REQUESTS=2000
SSO_MAX_PROVIDERS=5; SSO_MAX_RULES=100
SSO_PORTAL_LABEL='Portal sign-in (SSO)'
SSO_AUTH_METHODS=('client_secret_basic','client_secret_post','none')
SSO_ID_RE=re.compile(r'[a-z0-9][a-z0-9-]{0,31}')
SSO_DOMAIN_RE=re.compile(r'[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+')
SSO_SCOPE_RE=re.compile(r'[\x21\x23-\x5b\x5d-\x7e]+')
SSO_ONE_PERSON='Team sign-in is for a hub for more than one person: switch the hub to multi-user first (Settings, Teamwork, Hub mode)'
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS sso_providers(id TEXT PRIMARY KEY,data TEXT NOT NULL,secret TEXT,created REAL NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS sso_identities(provider TEXT NOT NULL,sub TEXT NOT NULL,user TEXT NOT NULL,email TEXT NOT NULL DEFAULT '',created REAL NOT NULL,last_seen REAL,PRIMARY KEY(provider,sub));
 CREATE TABLE IF NOT EXISTS sso_invites(provider TEXT NOT NULL,email TEXT NOT NULL,user TEXT NOT NULL,created REAL NOT NULL,PRIMARY KEY(provider,email));
 CREATE TABLE IF NOT EXISTS sso_members(project TEXT NOT NULL,user TEXT NOT NULL,provider TEXT NOT NULL,since REAL NOT NULL,PRIMARY KEY(project,user));
 CREATE TABLE IF NOT EXISTS sso_sessions(hash TEXT PRIMARY KEY,user TEXT NOT NULL,provider TEXT NOT NULL,key TEXT NOT NULL,created REAL NOT NULL,last_seen REAL NOT NULL,fresh_until REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS sso_requests(state_hash TEXT PRIMARY KEY,provider TEXT NOT NULL,nonce TEXT NOT NULL,verifier TEXT NOT NULL,binding_hash TEXT NOT NULL,purpose TEXT NOT NULL,ref TEXT NOT NULL DEFAULT '',expires REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS sso_owner(provider TEXT PRIMARY KEY,sub TEXT NOT NULL,issuer TEXT NOT NULL,client_id TEXT NOT NULL,email TEXT NOT NULL DEFAULT '',created REAL NOT NULL,last_seen REAL);
 ''')
SSO_TEAM_ONLY='Group rules, default roles and email domains are for team sign-in on a multi-user hub. On a one-person hub a provider signs in only the account you link'
ADMIN_SYNC=[None]   # hubstore/admins.py: fn(c,provider_id,user,name,admin_role_or_'',sync) -> list of changes, inside sso_resolve's transaction
SCIM_PERSON=[None]   # hubstore/scim.py (1.329.0): fn(c,provider_id,verified email) -> the id of the person provisioning made for it, or ''
GROUP_SYNC=[None]   # hubstore/groups.py (1.46.0): fn(c,provider_id,user,name,set of hub group ids,sync) -> list of changes, inside sso_resolve's transaction
class SSORefused(Exception):
 """A sign-in the hub turns away: `why` is for the audit trail, the message for the person."""
 def __init__(self,message,why=''): super().__init__(message); self.why=why or message
def _h(value): return hashlib.sha256(str(value).encode()).hexdigest()
def _multi(c):
 if hub_mode(c)!='multi': raise ValueError(SSO_ONE_PERSON)

# ---- the owner's settings -----------------------------------------------------------------------------------------------------------------
def _url(value,what):
 if not isinstance(value,str) or not value or len(value)>300 or any(ch.isspace() for ch in value): raise ValueError(f'{what} must be an https address')
 low=value.lower()
 if low.startswith('https://') or low.startswith(('http://localhost','http://127.0.0.1')): return value
 raise ValueError(f'{what} must be an https address')
def _text(value,what,most,empty=False):
 if not isinstance(value,str): raise ValueError(f'{what} must be text')
 value=' '.join(value.split())
 if (not value and not empty) or len(value)>most: raise ValueError(f'{what}: 1 to {most} characters')
 return value
def _rules(c,rules):
 if rules is None: return []
 if not isinstance(rules,list) or len(rules)>SSO_MAX_RULES: raise ValueError(f'rules must be a list of up to {SSO_MAX_RULES} rules')
 out=[]
 for r in rules:
  if not isinstance(r,dict): raise ValueError('Each rule is {"group": ..., "role": ..., "project": optional project id}, {"group": ..., "admin": ...} or {"group": ..., "hub_group": ...}')
  group=r.get('group'); role=r.get('role'); pid=r.get('project') or ''
  if not isinstance(group,str) or not group.strip() or len(group)>200: raise ValueError('Each rule needs a group name (up to 200 characters)')
  if r.get('hub_group') is not None:   # hub 1.46.0: put whoever signs in with this group into a hub group (hubstore/groups.py)
   hg=r['hub_group']
   if role or pid or r.get('admin') is not None: raise ValueError(f'Rule for {group.strip()}: a hub group rule fills that group only (no role, project or admin)')
   g=c.execute('SELECT source FROM hub_groups WHERE id=?',(hg,)).fetchone() if isinstance(hg,str) else None
   if not g: raise ValueError(f'Rule for {group.strip()}: no hub group {hg}')
   if g['source']=='scim': raise ValueError(f'Rule for {group.strip()}: that hub group comes from your identity provider (provisioning), which keeps its members')
   out.append(dict(group=group.strip(),hub_group=hg)); continue
  if r.get('admin') is not None:   # hub 1.45.0: a hub admin role from a group (hubstore/admins.py)
   if r['admin'] not in ADMIN_ROLES: raise ValueError(f'Rule for {group.strip()}: admin must be owner, security, people or auditor')
   if role or pid: raise ValueError(f'Rule for {group.strip()}: an admin rule gives an admin role only (no role or project)')
   out.append(dict(group=group.strip(),admin=r['admin'])); continue
  if role not in PERSON_ROLES: raise ValueError(f'Rule for {group.strip()}: role must be maintainer, member or viewer')
  if not isinstance(pid,str): raise ValueError('A rule\'s project is a project id')
  if pid and not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): raise ValueError(f'Rule for {group.strip()}: no project {pid}')
  out.append(dict(group=group.strip(),role=role,**({'project':pid} if pid else {})))
 return out
def _domains(value):
 if value in (None,''): return []
 if isinstance(value,str): value=value.replace(',',' ').split()
 if not isinstance(value,list) or len(value)>20: raise ValueError('email_domains: up to 20 domains')
 out=[]
 for d in value:
  d=str(d).strip().lower().lstrip('@')
  if not SSO_DOMAIN_RE.fullmatch(d): raise ValueError(f'Not a domain: {d}')
  out.append(d)
 return sorted(set(out))
def _view(r):
 d=json.loads(r['data'])
 return dict(d,id=r['id'],has_secret=bool(r['secret']),created=r['created'],updated=r['updated'])
def _provider(c,provider_id):
 r=c.execute('SELECT * FROM sso_providers WHERE id=?',(provider_id,)).fetchone() if isinstance(provider_id,str) else None
 return r
def sso_providers():
 """Admin (portal): the hub's sign-in providers (never their client secrets: has_secret says whether one is kept), who signed in through each
 (person, provider, email and the last time), the invites waiting, and owner: the providers your own account is linked at (hub 1.47.0;
 provider, email and times, never the subject). mode says whether the hub is for one person or more."""
 with connect() as c:
  mode=hub_mode(c)
  people={r['id']:r['name'] for r in c.execute('SELECT id,name FROM users')}
  return dict(mode=mode,providers=[_view(r) for r in c.execute('SELECT * FROM sso_providers ORDER BY created')],
   identities=[dict(user=r['user'],name=people.get(r['user'],'A removed person'),provider=r['provider'],email=r['email'],first=r['created'],last=r['last_seen'])
               for r in c.execute('SELECT * FROM sso_identities ORDER BY last_seen DESC')],
   invites=[dict(user=r['user'],name=people.get(r['user'],'A removed person'),provider=r['provider'],email=r['email'],created=r['created'])
            for r in c.execute('SELECT * FROM sso_invites ORDER BY created DESC')],
   roles=list(PERSON_ROLES),auth_methods=list(SSO_AUTH_METHODS),owner=_owner_links(c))
def _strength(name,value):
 """acr or amr values as they are kept: ask_acr one line for the provider, the others a list to compare with."""
 items=value.replace(',',' ').split() if isinstance(value,str) else value
 if not isinstance(items,list) or len(items)>20 or not all(isinstance(x,str) and re.fullmatch(r'[\x21\x23-\x5b\x5d-\x7e]{1,200}',x) for x in items): raise ValueError(f'{name}: up to 20 values without spaces')
 return ' '.join(items) if name=='ask_acr' else list(dict.fromkeys(items))
def _sso_seal(secret,provider_id):
 """A provider's client secret as it is stored (1.99.0): sealed (hubstore/sealed.py), bound to the provider."""
 from hubstore.sealed import seal
 return seal(secret,'sso-client:'+provider_id)
def _sso_open(stored,provider_id):
 """The client secret to send: opened when sealed, as is when an older hub stored it plain, '' when it no longer opens (enter it again)."""
 from hubstore.sealed import SEAL_PREFIX, SealError, unseal
 if not stored or not stored.startswith(SEAL_PREFIX): return stored or ''
 try: return unseal(stored,'sso-client:'+provider_id)
 except SealError: return ''
def sso_provider_set(name: str,issuer: str,client_id: str,id: str='',client_secret: str | None=None,auth: str='client_secret_basic',
                     scopes: str='openid email profile',groups_claim: str='groups',email_domains=None,default_role: str='',rules: list | None=None,
                     sync: bool=True,create_people: bool=True,enabled: bool=True,ask_acr: str | None=None,
                     require_acr: list | None=None,require_amr: list | None=None):
 """Admin (portal), fresh sign-in only: add a sign-in provider, or change one (by its id). On a one-person hub (hub 1.47.0) only the provider's
 own settings (name, issuer, client, auth, scopes, enabled) change: it signs in only the account you link (sso_owner_link_begin), rules,
 default_role and email_domains are refused, and a new provider creates nobody and lets nobody else in if the hub becomes multi-user. name: the button's words ("Sign in
 with <name>"). issuer: the provider's issuer address, exactly as its discovery document gives it (Keycloak: https://host/realms/<realm>; Google:
 https://accounts.google.com; Entra ID: https://login.microsoftonline.com/<tenant id>/v2.0; Okta: https://<org>.okta.com or an authorization
 server's address). client_id and client_secret: the app you registered there (redirect address: sso_web's callback). Leave client_secret out
 (null) to keep the one saved. auth: how the hub proves it is that app (client_secret_basic, client_secret_post, or none for a public client).
 scopes: must include openid. groups_claim: the ID token claim that lists the person's groups ('' when the provider sends none). email_domains:
 only verified emails at these domains may sign in (empty: any). default_role: the hub-wide role of someone no rule matches ('' turns them
 away). rules: [{"group", "role", optional "project"}]: a group gives that hub-wide role, or that role in one project; [{"group", "admin"}]
 gives a hub admin role (owner, security, people or auditor; hub 1.45.0). sync: every sign-in
 sets the role and the rule-made memberships again from the groups. create_people: a first sign-in creates the person (off: only people you
 invited sign in). enabled: off hides the button and refuses sign-ins. How strongly the provider checked the person (hub 1.282.0; null keeps what is
 set, empty asks for nothing): require_acr and require_amr turn away a sign-in whose ID token does not carry one of these acr (or Entra acrs)
 values, or one of these amr values, such as phr and phrh, or hwk, sc and fido; ask_acr: the acr_values the hub sends to ask for it (empty: the
 require_acr values)."""
 if not isinstance(sync,bool) or not isinstance(create_people,bool) or not isinstance(enabled,bool): raise ValueError('sync, create_people and enabled are true or false')
 name=_text(name,'name',60); issuer=_url(issuer,'issuer'); client_id=_text(client_id,'client_id',200)
 if auth not in SSO_AUTH_METHODS: raise ValueError('auth must be client_secret_basic, client_secret_post or none')
 if not isinstance(scopes,str) or not SSO_SCOPE_RE.fullmatch(scopes.replace(' ','!')) or 'openid' not in scopes.split() or len(scopes)>300: raise ValueError('scopes: space-separated, and openid must be one of them')
 if not isinstance(groups_claim,str) or len(groups_claim)>100 or (groups_claim and not re.fullmatch(r'[A-Za-z0-9_:./-]+',groups_claim)): raise ValueError('groups_claim: a claim name such as groups')
 if default_role not in ('',)+PERSON_ROLES: raise ValueError("default_role must be '', viewer, member or maintainer")
 if client_secret is not None and (not isinstance(client_secret,str) or len(client_secret)>500): raise ValueError('client_secret must be text')
 strength={k:_strength(k,v) for k,v in (('ask_acr',ask_acr),('require_acr',require_acr),('require_amr',require_amr)) if v is not None}
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  old=_provider(c,id) if id else None
  if id and not old: raise ValueError('No such provider')
  if hub_mode(c)=='multi': team=dict(email_domains=_domains(email_domains),default_role=default_role,rules=_rules(c,rules),sync=sync,create_people=create_people)
  else:   # a one-person hub (1.47.0): the team settings stay as they were, or start shut, for a later switch to multi-user
   if rules or default_role or _domains(email_domains): raise ValueError(SSO_TEAM_ONLY)
   was=json.loads(old['data']) if old else dict(email_domains=[],default_role='',rules=[],sync=True,create_people=False)
   team={k:was[k] for k in ('email_domains','default_role','rules','sync','create_people')}
  data=dict(name=name,issuer=issuer,client_id=client_id,auth=auth,scopes=' '.join(scopes.split()),groups_claim=groups_claim,enabled=enabled,**team,
   **dict({k:v for k,v in (json.loads(old['data']) if old else {}).items() if k in ('ask_acr','require_acr','require_amr')},**strength))
  if old and (json.loads(old['data'])['issuer'],json.loads(old['data'])['client_id'])!=(issuer,client_id):
   _owner_drop(c,id,'its issuer or client changed')   # the linked account is someone at the old issuer and client
  secret=client_secret if client_secret is not None else (old['secret'] if old else None)
  if auth!='none' and not secret: raise ValueError('This provider needs its client secret (or auth none for a public client)')
  if old:
   if client_secret: secret=_sso_seal(client_secret,id)
   c.execute('UPDATE sso_providers SET data=?,secret=?,updated=? WHERE id=?',(json.dumps(data),secret if auth!='none' else None,now,id))
  else:
   if c.execute('SELECT COUNT(*) FROM sso_providers').fetchone()[0]>=SSO_MAX_PROVIDERS: raise ValueError(f'A hub keeps up to {SSO_MAX_PROVIDERS} sign-in providers')
   base=re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')[:24] or 'sso'
   id=base if SSO_ID_RE.fullmatch(base) and not _provider(c,base) else base[:20]+'-'+secrets.token_hex(2)
   if secret and auth!='none': secret=_sso_seal(secret,id)
   c.execute('INSERT INTO sso_providers VALUES(?,?,?,?,?)',(id,json.dumps(data),secret if auth!='none' else None,now,now))
  return _view(_provider(c,id))
def sso_provider_remove(id: str):
 """Admin (portal): remove a sign-in provider. Its people stay on the hub with their keys and memberships (the rule-made memberships become
 ordinary ones), but they can no longer sign in through it, and their browser sessions from it end now. Your own linked account (one-person
 hub) is unlinked with it."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _provider(c,id): raise ValueError('No such provider')
  for t in ('sso_identities','sso_invites','sso_members','sso_sessions','sso_requests','sso_owner'): c.execute(f'DELETE FROM {t} WHERE provider=?',(id,))
  c.execute('DELETE FROM sso_providers WHERE id=?',(id,))
 return {'removed':True}
def sso_invite(user: str,provider: str,email: str):
 """Admin (portal), multi-user hubs: let a person you already added sign in through a provider: their first sign-in with this verified email
 becomes theirs (instead of creating a new person). Email '' withdraws the invite."""
 if not isinstance(email,str) or len(email)>254: raise ValueError('email must be text')
 email=email.strip().lower()
 if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email): raise ValueError('Not an email address')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _multi(c); _row(c,user)
  if not _provider(c,provider): raise ValueError('No such provider')
  c.execute('DELETE FROM sso_invites WHERE provider=? AND user=?',(provider,user))
  if email:
   c.execute('INSERT OR REPLACE INTO sso_invites VALUES(?,?,?,?)',(provider,email,user,time.time()))
 return sso_providers()
def sso_identity_remove(user: str,provider: str):
 """Admin (portal): unlink a person from a provider: their next sign-in there is a new person (or refused, when people are not created), and
 their browser sessions from it end now."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); target=_row(c,user)
  n=c.execute('DELETE FROM sso_identities WHERE user=? AND provider=?',(user,provider)).rowcount
  c.execute('DELETE FROM sso_sessions WHERE user=? AND provider=?',(user,provider)); c.execute('DELETE FROM sso_members WHERE user=? AND provider=?',(user,provider))
  if not n: raise ValueError(f"{target['name']} has not signed in through that provider")
 return sso_providers()
def sso_buttons():
 """The enabled providers ({id, name}) a sign-in page offers. A one-person hub offers only those its owner linked their own account at
 ({id, name, owner: true}, hub 1.47.0)."""
 with connect() as c:
  rows=[(r['id'],json.loads(r['data'])) for r in c.execute('SELECT * FROM sso_providers ORDER BY created')]
  if hub_mode(c)=='multi': return [dict(id=i,name=d['name']) for i,d in rows if d.get('enabled')]+([dict(id=PASSKEY,name='your own passkey')] if pk_offered(c) else [])   # 1.332.0: whoever came with an invite link
  linked={r['provider'] for r in c.execute('SELECT provider FROM sso_owner')}
  return [dict(id=i,name=d['name'],owner=True) for i,d in rows if d.get('enabled') and i in linked]
def sso_provider_config(provider_id,include_off=False):
 """The settings a sign-in uses, with the secret (hubweb/oidc.py only): None when missing or turned off (unless include_off, for the portal's
 Check). On a one-person hub only the owner's own sign-in uses them (sso_owner_*): team sign-ins are turned away there."""
 with connect() as c:
  r=_provider(c,provider_id)
  if not r: return None
  d=json.loads(r['data'])
  return dict(d,id=r['id'],secret=_sso_open(r['secret'],r['id'])) if d.get('enabled') or include_off else None

# ---- sign-ins in progress -----------------------------------------------------------------------------------------------------------------
def sso_request_begin(provider,purpose,ref=''):
 """Start a sign-in: returns (state, nonce, verifier, binding). Only hashes of state and binding are kept."""
 state,nonce,verifier,binding=(secrets.token_urlsafe(32) for _ in range(4))
 with connect() as c:
  now=time.time(); c.execute('DELETE FROM sso_requests WHERE expires<?',(now,))
  c.execute('DELETE FROM sso_requests WHERE state_hash IN (SELECT state_hash FROM sso_requests ORDER BY expires DESC LIMIT -1 OFFSET ?)',(SSO_MAX_REQUESTS-1,))
  c.execute('INSERT INTO sso_requests VALUES(?,?,?,?,?,?,?,?)',(_h(state),provider,nonce,verifier,_h(binding),purpose,str(ref)[:200],now+SSO_REQUEST_SECONDS))
 return state,nonce,verifier,binding
def sso_request_take(state,binding):
 """The sign-in this callback finishes, used up as it is read; None when unknown, expired or started in another browser."""
 if not isinstance(state,str) or not state or not binding: return None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM sso_requests WHERE state_hash=?',(_h(state),)).fetchone()
  c.execute('DELETE FROM sso_requests WHERE state_hash=?',(_h(state),))
 if not r or r['expires']<time.time() or not secrets.compare_digest(r['binding_hash'],_h(binding)): return None
 return dict(r)

# ---- who signed in ------------------------------------------------------------------------------------------------------------------------
def _groups(value):
 if isinstance(value,str): value=[value]
 if not isinstance(value,list): return set()
 out=set()
 for g in value[:500]:
  if isinstance(g,str) and g: out|={g,g.lstrip('/'),g.rsplit('/',1)[-1]}   # Keycloak sends /parent/group with "full path" on
 return out
def _verified(claims):
 """The email the provider vouches for, or ''. Microsoft Entra ID sends no email_verified; with its optional claim xms_edov (the tenant owns
 the email's domain, 1.46.0) the email counts as verified, so invites, SCIM-made people and email domains work with Entra too."""
 email=claims.get('email'); ok=claims.get('email_verified'); edov=claims.get('xms_edov')
 ok=ok is True or ok=='true' or edov is True or edov in ('true','1',1)
 return email.strip().lower() if isinstance(email,str) and ok and '@' in email else ''
def _new_name(c,claims):
 for k in ('name','preferred_username','email'):
  v=claims.get(k)
  if isinstance(v,str) and v.strip(): base=' '.join(v.split())[:72]; break
 else: base='Person'
 name=base; n=2
 while c.execute('SELECT 1 FROM users WHERE name=? COLLATE NOCASE',(name,)).fetchone(): name=f'{base} ({n})'; n+=1
 return name
def sso_resolve(provider_id,claims):
 """A provider vouched for these ID token claims: find or create the person, apply the provider's group rules and return
 {user, name, role, created, changes}. Raises SSORefused when this hub does not let them in."""
 cfg=sso_provider_config(provider_id)
 if not cfg: raise SSORefused('This sign-in option is turned off on this hub.','provider off or missing')
 sub=claims.get('sub')
 if not isinstance(sub,str) or not sub or len(sub)>255: raise SSORefused('The provider did not say who you are.','no subject in the ID token')
 email=_verified(claims); groups=_groups(claims.get(cfg['groups_claim'])) if cfg['groups_claim'] else set()
 if cfg['email_domains'] and email.rsplit('@',1)[-1] not in cfg['email_domains']:
  raise SSORefused('Your account is not one this hub lets in (its email domain).' if email else 'Your sign-in provider did not send a verified email address, and this hub asks for one. Ask its owner.',f"email {'unverified or missing' if not email else 'domain '+email.rsplit('@',1)[-1]} not allowed")
 matched=[r for r in cfg['rules'] if r['group'] in groups]
 hub_groups={r['hub_group'] for r in matched if r.get('hub_group')}; matched=[r for r in matched if not r.get('hub_group')]   # 1.46.0: never a role by itself
 admins=[r['admin'] for r in matched if r.get('admin')]
 admin=min(admins,key=ADMIN_ROLES.index) if admins else ''   # the first of owner, security, people, auditor that their groups give
 matched=[r for r in matched if not r.get('admin')]
 hub_roles=[r['role'] for r in matched if not r.get('project')]
 wanted=max(hub_roles,key=RANK.get) if hub_roles else cfg['default_role'] or ('viewer' if admin else '')   # an admin rule alone lets them in, as a viewer
 projects={}
 for r in matched:
  if r.get('project'): projects[r['project']]=max(projects.get(r['project'],'viewer'),r['role'],key=RANK.get)
 changes=[]; now=time.time(); who=f"SSO ({cfg['name']})"
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if hub_mode(c)!='multi': raise SSORefused('This hub is for one person now.','one-person hub')
  ident=c.execute('SELECT * FROM sso_identities WHERE provider=? AND sub=?',(provider_id,sub)).fetchone()
  user=ident['user'] if ident and c.execute('SELECT 1 FROM users WHERE id=?',(ident['user'],)).fetchone() else ''
  if ident and not user: c.execute('DELETE FROM sso_identities WHERE provider=? AND sub=?',(provider_id,sub))
  if not user and email:
   inv=c.execute('SELECT user FROM sso_invites WHERE provider=? AND email=?',(provider_id,email)).fetchone()
   if inv and c.execute('SELECT 1 FROM users WHERE id=?',(inv['user'],)).fetchone() and not c.execute('SELECT 1 FROM sso_identities WHERE provider=? AND user=?',(provider_id,inv['user'])).fetchone():
    user=inv['user']; c.execute('DELETE FROM sso_invites WHERE provider=? AND email=?',(provider_id,email)); changes.append('linked by invite')
   elif SCIM_PERSON[0]:   # 1.329.0
    user=SCIM_PERSON[0](c,provider_id,email)
    if user: changes.append('linked to the person the identity provider made')
  created=False
  if not user:
   if not cfg['create_people']: raise SSORefused('You have not been invited to this hub. Ask its owner.','not invited (people are not created on sign-in)')
   if not wanted: raise SSORefused('Your account is not in a group this hub lets in. Ask its owner.','no matching group and no default role')
   if c.execute('SELECT COUNT(*) FROM users').fetchone()[0]>=500: raise SSORefused('This hub has no room for more people.','hub full')
   if hosted_limits.refusal(c,'people'): raise SSORefused('This hub has no room for more people.',hosted_limits.refusal(c,'people'))   # hub 1.135.0
   user='u_'+secrets.token_hex(6); name=_new_name(c,claims)
   c.execute('INSERT INTO users(id,name,role,disabled,created,note) VALUES(?,?,?,NULL,?,?)',(user,name,wanted,now,f"Signed up through {cfg['name']}"[:300]))
   created=True; changes.append(f'created as {wanted}'); _audit(c,'sso_person_created',f'{name} ({wanted})',who)
  if not ident or not user==ident['user']:
   c.execute('INSERT OR REPLACE INTO sso_identities VALUES(?,?,?,?,?,?)',(provider_id,sub,user,email,now,now))
   pk_moved(c,user)   # 1.332.0: a passkey from an invite link is over
  person=_row(c,user)
  if person['disabled']: raise SSORefused('Your account is turned off on this hub. Ask its owner.',f"{person['name']} is disabled")
  if not created and not wanted and cfg['sync']: raise SSORefused('Your account is no longer in a group this hub lets in. Ask its owner.',f"{person['name']}: no matching group and no default role")
  if cfg['sync'] and not created and wanted and wanted!=person['role']:
   c.execute('UPDATE users SET role=? WHERE id=?',(wanted,user)); changes.append(f"role {person['role']} to {wanted}")
   _audit(c,'sso_role_sync',f"{person['name']}: {person['role']} to {wanted}",who)
   if wanted=='viewer': _end_work(c,[r[0] for r in c.execute('SELECT token FROM token_users WHERE user=?',(user,))],f"{person['name']} became a viewer on this hub (sign-in groups)")
   person['role']=wanted
  if cfg['sync'] or created: changes+=_sync_members(c,provider_id,user,person['name'],projects,who)
  if ADMIN_SYNC[0]: changes+=ADMIN_SYNC[0](c,provider_id,user,person['name'],admin,cfg['sync'] or created)
  if GROUP_SYNC[0]: changes+=GROUP_SYNC[0](c,provider_id,user,person['name'],hub_groups,cfg['sync'] or created)
  c.execute('UPDATE sso_identities SET last_seen=?,email=? WHERE provider=? AND sub=?',(now,email,provider_id,sub))
  out=dict(user=user,name=person['name'],role=person['role'],created=created,changes=changes,email=email,provider=cfg['name'])
 if created:
  from hubstore.notify_events import alert_person_new   # here, not at the top: notify_events comes later (store.py MODULES)
  alert_person_new(person['name'],person['role'],f"by signing in with {cfg['name']}")   # hub 1.49.0: the people alert
 return out
def _sync_members(c,provider_id,user,name,projects,who):
 changes=[]; keys=[r[0] for r in c.execute('SELECT token FROM token_users WHERE user=?',(user,))]
 managed={r['project'] for r in c.execute('SELECT project FROM sso_members WHERE user=? AND provider=?',(user,provider_id))}
 for pid,role in sorted(projects.items()):
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): continue   # a project deleted since the rule was made
  row=c.execute('SELECT role FROM project_members WHERE project=? AND user=?',(pid,user)).fetchone()
  if row and pid not in managed: continue   # set by hand: the rules leave it alone
  if row and row['role']==role: continue
  c.execute('INSERT OR REPLACE INTO project_members VALUES(?,?,?,?)',(pid,user,role,time.time()))
  c.execute('INSERT OR REPLACE INTO sso_members VALUES(?,?,?,?)',(pid,user,provider_id,time.time()))
  changes.append(f'{pid}: {role}'); _audit(c,'sso_member_sync',f'{pid}: {name} {role}',who)
  if role=='viewer' and row: _end_work(c,keys,f'{name} became a viewer in this project (sign-in groups)',pid)
 for pid in sorted(managed-set(projects)):
  c.execute('DELETE FROM project_members WHERE project=? AND user=?',(pid,user)); c.execute('DELETE FROM sso_members WHERE project=? AND user=?',(pid,user))
  changes.append(f'{pid}: removed'); _audit(c,'sso_member_sync',f'{pid}: {name} removed',who)
  _end_work(c,keys,f'{name} was removed from this project (sign-in groups)',pid)
 return changes

# ---- people's browser sessions ------------------------------------------------------------------------------------------------------------
def _portal_key(c,user):
 """The person's portal key, made on their first sign-in. Its hash is of a secret nobody is given, so no bearer can present it."""
 r=c.execute("SELECT t.id FROM tokens t JOIN token_users u ON u.token=t.id WHERE u.user=? AND t.id LIKE 'ps\\_%' ESCAPE '\\'",(user,)).fetchone()
 if r: return r[0]
 key='ps_'+secrets.token_hex(8)
 c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',(key,SSO_PORTAL_LABEL,_h(secrets.token_urlsafe(32)),time.time()))
 c.execute('INSERT OR REPLACE INTO token_users VALUES(?,?,?)',(key,user,time.time()))
 return key
def sso_session_create(user,provider_id,fresh_until=None,passkey=''):
 """passkey: which of their own passkeys answered (provider PASSKEY, 1.332.0); it must still be theirs. A browser session for a person who just signed in: returns (cookie value, portal key). Fresh for SSO_FRESH seconds unless fresh_until is given."""
 token=secrets.token_urlsafe(32); now=time.time()
 fresh=now+SSO_FRESH if fresh_until is None else float(fresh_until); idle,whole=session_limits('team')   # 1.282.0: or shorter, by the owner's sign-in rules
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if provider_id==PASSKEY and (pk_refusal(c,user) or not c.execute('SELECT 1 FROM person_passkeys WHERE id=? AND user=?',(passkey,user)).fetchone()): raise SSORefused('You cannot sign in with this passkey any more. Ask the hub\'s owner.','the passkey or the right to use it went while they signed in')   # decided where the session is made
  c.execute('DELETE FROM sso_sessions WHERE created<? OR last_seen<?',(now-whole,now-idle))
  key=_portal_key(c,user); c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(now,key))
  c.execute('INSERT INTO sso_sessions VALUES(?,?,?,?,?,?,?)',(_h(token),user,provider_id,key,now,now,fresh))
  sessions_trim(c,'sso_sessions',signin_rules()['team_sessions'],user)
 return token,key
def sso_session(token,away=0):
 """The person a cookie signs in, as {user, name, key, provider, fresh}, or None: an unknown or expired session, a one-person hub, a disabled
 or removed person, or a portal key the owner revoked (which signs them out)."""
 if not token or not isinstance(token,str) or len(token)>200: return None
 now=time.time(); idle,whole=session_limits('team')
 with connect() as c:
  r=c.execute('SELECT * FROM sso_sessions WHERE hash=?',(_h(token),)).fetchone()
  if not r: return None
  u=c.execute('SELECT name,disabled FROM users WHERE id=?',(r['user'],)).fetchone()
  live=c.execute('SELECT 1 FROM token_users WHERE token=? AND user=?',(r['key'],r['user'])).fetchone()
  if r['created']<now-whole or r['last_seen']<now-idle or not u or u['disabled'] or not live:
   c.execute('DELETE FROM sso_sessions WHERE hash=?',(r['hash'],)); return None
  if hub_mode(c)!='multi': return None   # kept, so switching back to multi-user restores it within its life
  if r['provider']==PASSKEY and pk_refusal(c,r['user']):   # 1.332.0: invite links turned off, or their sign-in is the provider's business now
   c.execute('DELETE FROM sso_sessions WHERE hash=?',(r['hash'],)); return None
  if now-away-r['last_seen']>60:   # away: signin_rules.idle_from
   c.execute('UPDATE sso_sessions SET last_seen=? WHERE hash=?',(now-away,r['hash']))
   c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(now,r['key']))   # in use, so the owner's idle-key pause never catches it
  away=_key_turned_away(c,r['key']) or _guardrail_away(c,r['key'])   # the stop switch, or the owner pausing this key (1.42.0)
  return dict(user=r['user'],name=u['name'],key=r['key'],provider=r['provider'],fresh=r['fresh_until']>now,refused=away or '')
def sso_session_ref(token):
 """What a step-up keeps to find this session again (its hash): the callback comes back from the provider without the strict cookie."""
 return _h(token or '')
def sso_session_refresh(ref,user,fresh_until=None):
 """A person signed in again (step-up): the session sso_session_ref named is fresh for another SSO_FRESH seconds (or until fresh_until). Only their own session."""
 fresh=time.time()+SSO_FRESH if fresh_until is None else float(fresh_until)
 with connect() as c: return c.execute('UPDATE sso_sessions SET fresh_until=? WHERE hash=? AND user=?',(fresh,str(ref or ''),user)).rowcount==1
def sso_session_end(token):
 with connect() as c: c.execute('DELETE FROM sso_sessions WHERE hash=?',(_h(token or ''),))
def sso_identity_of(user,provider_id):
 with connect() as c:
  r=c.execute('SELECT email,last_seen FROM sso_identities WHERE user=? AND provider=? ORDER BY last_seen DESC',(user,provider_id)).fetchone()
 return dict(r) if r else {}


# ---- your own provider on a one-person hub (hub 1.47.0): one linked account signs in as the hub's own account ------------------------------
SSO_OWNER_WHO='Portal (own sign-in)'
def _owner_links(c):
 names={r['id']:json.loads(r['data'])['name'] for r in c.execute('SELECT id,data FROM sso_providers')}
 return [dict(provider=r['provider'],name=names.get(r['provider'],r['provider']),email=r['email'],created=r['created'],last_seen=r['last_seen'])
         for r in c.execute('SELECT * FROM sso_owner ORDER BY created')]
def _owner_drop(c,provider_id,why):
 if c.execute('DELETE FROM sso_owner WHERE provider=?',(provider_id,)).rowcount: _audit(c,'sso_owner_unlink',f'{provider_id}: {why}',SSO_OWNER_WHO)
def sso_one_person():
 """True on a one-person hub, where a provider signs in only the account its owner linked (sso_owner_*), never team sign-in."""
 with connect() as c: return hub_mode(c)!='multi'
def sso_owner_check(provider_id):
 """The provider's name, when your own account may be linked there now: a one-person hub and an enabled provider. Else ValueError."""
 with connect() as c:
  if hub_mode(c)=='multi': raise ValueError('On a hub for more than one person the hub\'s own account signs in with its passkey or password. People sign in with team sign-in (Settings, People).')
  r=_provider(c,provider_id)
  if not r: raise ValueError('No such provider')
  d=json.loads(r['data'])
  if not d.get('enabled'): raise ValueError(f"{d['name']} is turned off. Turn it on first.")
  return d['name']
def sso_owner_linked(provider_id):
 """True when a one-person hub's own account is linked at this provider (its sign-in page offers the provider then)."""
 with connect() as c: return hub_mode(c)!='multi' and bool(c.execute('SELECT 1 FROM sso_owner WHERE provider=?',(provider_id if isinstance(provider_id,str) else '',)).fetchone())
def _owner_sub(claims):
 sub=claims.get('sub') if isinstance(claims,dict) else None
 if not isinstance(sub,str) or not sub or len(sub)>255: raise SSORefused('The provider did not say who you are.','no subject in the ID token')
 return sub
def sso_owner_link(provider_id,claims):
 """The owner signed in at the provider from a fresh portal session (hubweb/sso_web.py checked it): from now on that account, and no other,
 signs in as the hub's own account through this provider. Linking again replaces the account. Returns {provider, email, replaced}."""
 cfg=sso_provider_config(provider_id)
 if not cfg: raise SSORefused('This sign-in option is turned off on this hub.','provider off or missing')
 sub=_owner_sub(claims); email=_verified(claims); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if hub_mode(c)=='multi': raise SSORefused('This hub is for more than one person now: its own account signs in with its passkey or password.','multi-user hub')
  old=c.execute('SELECT sub FROM sso_owner WHERE provider=?',(provider_id,)).fetchone()
  c.execute('INSERT OR REPLACE INTO sso_owner VALUES(?,?,?,?,?,?,?)',(provider_id,sub,cfg['issuer'],cfg['client_id'],email,now,now))
  replaced=bool(old) and old['sub']!=sub
  _audit(c,'sso_owner_link',f"{cfg['name']}: {email or 'no verified email'}"+(' (replaced another account)' if replaced else ''),SSO_OWNER_WHO)
  return dict(provider=cfg['name'],email=email,replaced=replaced)
def sso_owner_unlink(provider: str):
 """Admin (portal), fresh sign-in: stop your own account at this provider signing in to this hub. Your passkey or password keep working,
 and so do the sessions already signed in (sign them out under Sign-in and passkeys, Portal sign-in)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('DELETE FROM sso_owner WHERE provider=?',(provider if isinstance(provider,str) else '',)).rowcount: raise ValueError('Your account is not linked at that provider')
  return dict(owner=_owner_links(c))
def sso_owner_resolve(provider_id,claims):
 """A provider vouched for these ID token claims: are they the account linked to this one-person hub's own account? Returns {provider, email}
 or raises SSORefused. The link holds only for the issuer and client it was made with (a subject means nothing at another)."""
 cfg=sso_provider_config(provider_id)
 if not cfg: raise SSORefused('This sign-in option is turned off on this hub.','provider off or missing')
 sub=_owner_sub(claims); email=_verified(claims)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if hub_mode(c)=='multi': raise SSORefused('This hub is for more than one person now: its own account signs in with its passkey or password.','owner link on a multi-user hub')
  r=c.execute('SELECT * FROM sso_owner WHERE provider=?',(provider_id,)).fetchone()
  if not r or (r['issuer'],r['client_id'])!=(cfg['issuer'],cfg['client_id']):
   raise SSORefused('This sign-in is not linked to this hub. Sign in with your passkey or password, then link it under Sign-in and passkeys.','no linked account at this provider')
  if not secrets.compare_digest(sub.encode(),r['sub'].encode()):
   raise SSORefused('That is not the account linked to this hub. Sign in with the account you linked, or with your passkey or password.','another account at the provider')
  c.execute('UPDATE sso_owner SET last_seen=?,email=? WHERE provider=?',(time.time(),email or r['email'],provider_id))
  return dict(provider=cfg['name'],email=email or r['email'])


# ---- a person's own page (/me, hubweb/sso_ops.py): every call names the key the hub signed them in with ------------------------------------
def _me(c,key):
 person=_person(c,key) if isinstance(key,str) and key and key!='web' else None
 if person is None or person['disabled'] or hub_mode(c)!='multi': raise Forbidden('This page is for people signed in with team sign-in')
 return person
def sso_me(key):
 """Who a person is on this hub: name, hub-wide role, their projects (with the role they really get there) and the providers they sign in with."""
 with connect() as c:
  p=_me(c,key)
  projects=[dict(project=m['project'],name=m['name'],role=m['role'],effective=m['effective'],via=m['via']) for m in _person_projects_view(c,p['id'],p['role'])
   if c.execute('SELECT 1 FROM projects WHERE id=?',(m['project'],)).fetchone()]   # their own memberships and their groups' (hub 1.46.0)
  names={r['id']:json.loads(r['data'])['name'] for r in c.execute('SELECT id,data FROM sso_providers')}
  ids=[dict(provider=r['provider'],name=names.get(r['provider'],r['provider']),email=r['email'],last=r['last_seen']) for r in
   c.execute('SELECT provider,email,last_seen FROM sso_identities WHERE user=? ORDER BY last_seen DESC',(p['id'],))]
  return dict(user=p['id'],name=p['name'],role=p['role'],projects=projects,identities=ids or pk_identity(c,p['id']))   # 1.332.0: or the passkey they made from an invite
def sso_my_keys(key):
 """A person's own keys and apps (never their portal key): id, name, kind (computer or app), last used, read-only."""
 with connect() as c:
  p=_me(c,key)
  return [dict(k,kind='app' if k['id'].startswith('oc_') else 'computer') for k in _keys_of(c,p['id']) if not k['id'].startswith('ps_')]
def sso_my_key(key,id):
 """The person behind `key`, when `id` is one of their own keys or apps (never the portal key): else ValueError."""
 with connect() as c:
  p=_me(c,key)
  if not isinstance(id,str) or id.startswith('ps_') or not c.execute('SELECT 1 FROM token_users WHERE token=? AND user=?',(id,p['id'])).fetchone():
   raise ValueError('No such key of yours')
  return p['id']
