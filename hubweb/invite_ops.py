"""Operations of invite links and people's own passkeys (hub 1.332.0; docs/invite-links.md; storage: hubstore/invites.py and person_passkeys.py, pages: hubweb/invite_web.py).

ADMIN: Settings, People, Invite links (static/js/invites.js). The switch is the hub's own account's alone, for it changes who can sign in; a link is an owner's to make
and needs a sign-in from the last few minutes, as the address is worth an account; people and security admins may take one back.
PERSON: their own passkeys on their own page (static/js/me-passkeys.js). A new passkey, and taking one away, need the passkey again first."""
import store
from hubweb import oauth_store as o, person_keys as pk, portal_login

NEEDS_PORTAL='Turn on portal sign-in first (Sign-in and passkeys, Portal sign-in): without it everyone past the login in front of the hub is you'
def invites_get():
 """Admin (portal), read: whether invite links are on, the links (open ones and those that ended in the last 90 days; never an address or a code) and who has which passkeys.
 portal_login: whether the portal's own sign-in is on, which invite links need."""
 return dict(store.invites_get(),portal_login=portal_login.required())
def invites_set(on: bool):
 """The hub's own account, fresh sign-in, multi-user hubs: turn invite links on or off (off by default). Off ends every open link for good and signs out everyone who came in
 with such a passkey; the passkeys work again when you turn it back on."""
 if on is True and not portal_login.required(): raise ValueError(NEEDS_PORTAL)
 return dict(store.inv_set(on),portal_login=portal_login.required())
def invite_link_make(name: str='',user: str='',role: str='member',projects: list | None=None,hours: int=24,code: bool=True,confirm: bool=False,_actor=None):
 """Owners, fresh sign-in: add a person (name; role: maintainer, member or viewer; projects: [{"project": id, "role": role}]) and make the link that lets them in, or make one for
 a person on the hub (user) who needs a way in. The answer holds url and digits (the code to tell them another way) once: the hub keeps neither. hours: 1, 24, 72 or 168.
 For somebody who has passkeys it first answers state confirm: with confirm true those are forgotten and their browsers signed out at once."""
 if not portal_login.required(): raise ValueError(NEEDS_PORTAL)
 out=store.inv_make(name,user,role,projects,hours,code,confirm,_actor)
 token=out.pop('token',None)
 return dict(out,**({'url':o.ISSUER+'/oauth/invite#'+token} if token else {}))
ADMIN={f.__name__:f for f in (invites_get,invites_set,invite_link_make,store.invite_link_withdraw,store.person_passkey_remove)}
UNAUDITED=('invites_get',)

def _me(device_id): return store.sso_me(device_id)
def me_passkeys(device_id: str):
 """Your own passkeys on this hub (names and times), whether you may add one, and the most you may have. shown false: you sign in with your provider."""
 me=_me(device_id)
 with store.connect() as c: keys,no=store.pk_list(c,me['user']),store.pk_refusal(c,me['user'])
 return dict(shown=bool(keys) and not no,passkeys=keys,most=store.PK_MAX)
def me_passkey_options(device_id: str):
 """Fresh sign-in: what your browser needs to make another passkey of yours, on this device or in your password manager."""
 me=_me(device_id)
 with store.connect() as c: no=store.pk_refusal(c,me['user']); have=len(store.pk_list(c,me['user']))
 if no or not have: raise store.Forbidden('You do not sign in with a passkey of your own here')
 if have>=store.PK_MAX: raise ValueError(f'At most {store.PK_MAX} passkeys: remove one first')
 return pk.create_options(*store.pk_ask('add',me['user']),me['user'],me['name'])
def me_passkey_add(device_id: str,label: str,answer: dict):
 """Fresh sign-in: keep the passkey your browser just made. label: a name to tell it by."""
 me=_me(device_id)
 try:
  q=pk.asked(answer,'add')
  if q['user']!=me['user']: raise pk.PasskeyRefused('Start again on your own page.')
  cred,key=pk.new_passkey(q,answer)
 except pk.PasskeyRefused as e: raise ValueError(str(e)) from None
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if store.pk_refusal(c,me['user']) or not c.execute('SELECT 1 FROM token_users WHERE token=? AND user=?',(device_id,me['user'])).fetchone() or not store.pk_list(c,me['user']):
   raise store.Forbidden('You were signed out meanwhile. Sign in again.')   # their passkeys were forgotten while this call was on its way (pk_shut)
  store.pk_add_in(c,me['user'],label,cred,key)
 store.alert_people('Passkey added',f"{me['name']} added a passkey to sign in with. Not them? Settings, People, Invite links forgets it.")
 return me_passkeys(device_id)
def me_passkey_remove(device_id: str,id: str):
 """Fresh sign-in: forget one of your passkeys (a lost phone). Never the last one. Every browser of yours signs out, this one too: sign in again with a passkey you still have."""
 me=_me(device_id)
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); keys=[k['id'] for k in store.pk_list(c,me['user'])]
  if not isinstance(id,str) or id not in keys: raise ValueError('No such passkey')
  if len(keys)<2: raise ValueError('This is your only passkey: add another one first, or you could not come back')
  store.pk_drop(c,me['user'],id); store.pk_shut(c,me['user'])
 return dict(removed=True)
PERSON={f.__name__:f for f in (me_passkeys,me_passkey_options,me_passkey_add,me_passkey_remove)}
PERSON_READS={'me_passkeys'}
PERSON_STEPUP={'me_passkey_options','me_passkey_add','me_passkey_remove'}
