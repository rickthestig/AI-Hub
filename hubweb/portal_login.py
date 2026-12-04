"""Portal sign-in: browser sessions that replace the SWAG basic-auth login with the same passkey / password+TOTP sign-in the connectors use.
Off by default, so a deploy changes nothing; the operator turns it on in the portal once a factor is enrolled and has been tested (see set_required).
Sessions live server-side (only a hash is stored) with an idle and an absolute expiry. A "fresh" sign-in (last few minutes) gates everything that
admits a new client or changes how you sign in. Also: the short window in which a new connector may register itself. New tables only."""
import hashlib, json, os, secrets, time
import store
from hubweb import first_run, login_creds as lc, oauth_store
PREFIX=os.environ.get('PUBLIC_PREFIX','/ai').rstrip('/')
COOKIE='__Secure-aihub_session'
IDLE,ABSOLUTE,FRESH=2*3600,12*3600,300
WINDOW_SECONDS,WINDOW_USES=600,3
PROXY_HEADERS=(b'x-forwarded-for',b'x-real-ip',b'forwarded')
# Operations that admit a new client or change how the operator signs in: portal sessions need a fresh sign-in for these.
STEPUP=frozenset({'tokens_create','device_code_approve','device_unbind','create_device_bundle','login_password_set','login_totp_begin','login_totp_confirm','login_totp_remove',
 'login_passkey_options','login_passkey_add','login_passkey_remove','login_portal_set','connector_window_open',
 'access_settings_set','deploy_approve','approval_approve','approval_rule_set','offsite_set','offsite_key','notify_push_add','notify_webhook_add',
 'sso_provider_set','sso_invite','admin_role_set','break_glass_seal','break_glass_unseal','scim_token_create','scim_settings_set','sso_owner_link_begin','sso_owner_unlink','updates_settings_set','update_choose','key_hygiene_set','key_rotate','key_nets_set',
 'data_retention_set','legal_hold_end','legal_hold_copies_clear','project_export','person_export','project_data_delete','person_data_delete',
 'project_restore','person_restore'})   # who may read, change and deploy; letting new code run on a computer; where copies of the whole hub go, and the key that opens them; a new place alerts go; who may sign in with team sign-in (1.44.0); who is a hub admin and the break-glass code (1.45.0); the identity provider's provisioning token and settings (1.46.0); your own provider sign-in (1.47.0); how hub updates install and the answer to an update's conflicts (1.48.0); key lifetimes, replacing a key and where a key may be used from (1.51.0); how long records are kept, ending a legal hold, data leaving the hub as an export and data deleted (1.55.0); a project or person restored from a backup (1.56.0)
with store.connect() as _c:
 _c.execute('CREATE TABLE IF NOT EXISTS portal_sessions(hash TEXT PRIMARY KEY,created REAL NOT NULL,last_seen REAL NOT NULL,fresh_until REAL NOT NULL)')
def _h(value): return hashlib.sha256(value.encode()).hexdigest()
def required():
 """True when the portal needs a signed-in session (a stored setting, off until the operator turns it on)."""
 return bool((lc._get('portal_login') or {}).get('on'))
def set_required(on: bool,_session_fresh: bool=False):
 """Admin: require sign-in for the portal. Turning it on needs an enrolled factor AND a fresh portal session, which proves the sign-in works before the old login goes away."""
 if not isinstance(on,bool): raise ValueError('Expected true or false')
 if not _session_fresh: raise ValueError('Sign in with your passkey or password first (Test sign-in), then try again')
 if on and not any(lc.methods().values()): raise ValueError('Enroll a passkey, or a password with an authenticator app, first')
 if not on and first_run.enabled(): raise ValueError('This hub has no other login in front of it, so portal sign-in stays on. Locked out? See the recovery command in its README.')
 lc._put('portal_login',{'on':on})
 if not on: revoke_all()
 return status()
def status(): return dict(portal_login=required(),sessions=_count(),register_window=window_left(),fixed=first_run.enabled())   # fixed: no proxy login, so it cannot be turned off
def _count():
 with store.connect() as c: return c.execute('SELECT COUNT(*) FROM portal_sessions WHERE last_seen>?',(time.time()-IDLE,)).fetchone()[0]
def create_session(lifetime=None):
 """A new session after a successful sign-in: returns the cookie value. Fresh for five minutes. lifetime: a shorter session that ends after
 that many seconds and stays fresh for all of them (the break-glass account, hub 1.45.0: it has no factor yet to confirm it with)."""
 token=secrets.token_urlsafe(32); now=time.time()
 created=now if not lifetime else now-(ABSOLUTE-min(int(lifetime),ABSOLUTE))   # sessions end ABSOLUTE after `created`
 with store.connect() as c:
  c.execute('DELETE FROM portal_sessions WHERE created<? OR last_seen<?',(now-ABSOLUTE,now-IDLE))
  c.execute('INSERT INTO portal_sessions VALUES(?,?,?,?)',(_h(token),created,now,now+(min(int(lifetime),ABSOLUTE) if lifetime else FRESH)))
 return token
def refresh_session(token):
 """Step-up: an existing session signed in again, so it is fresh for another five minutes."""
 with store.connect() as c: return c.execute('UPDATE portal_sessions SET fresh_until=? WHERE hash=?',(time.time()+FRESH,_h(token or ''))).rowcount==1
def session_ref(token):
 """What a provider sign-in keeps to find this session again (hub 1.47.0, hubweb/sso_web.py): the callback comes back from the provider
 without the strict cookie. Only the hash, as the table keeps."""
 return _h(token or '')
def session_ref_valid(ref):
 """True while the session session_ref named is still signed in."""
 now=time.time()
 with store.connect() as c: return bool(c.execute('SELECT 1 FROM portal_sessions WHERE hash=? AND created>=? AND last_seen>=?',(str(ref or ''),now-ABSOLUTE,now-IDLE)).fetchone())
def refresh_session_ref(ref):
 """Step-up through your own provider: the session session_ref named is fresh for another five minutes, while it is still signed in."""
 now=time.time()
 with store.connect() as c: return c.execute('UPDATE portal_sessions SET fresh_until=? WHERE hash=? AND created>=? AND last_seen>=?',(now+FRESH,str(ref or ''),now-ABSOLUTE,now-IDLE)).rowcount==1
def session(token):
 """(valid, fresh) for a cookie value; touches last_seen."""
 if not token: return False,False
 now=time.time()
 with store.connect() as c:
  r=c.execute('SELECT * FROM portal_sessions WHERE hash=?',(_h(token),)).fetchone()
  if not r or r['created']<now-ABSOLUTE or r['last_seen']<now-IDLE: return False,False
  if now-r['last_seen']>60: c.execute('UPDATE portal_sessions SET last_seen=? WHERE hash=?',(now,r['hash']))
  return True,r['fresh_until']>now
def end_session(token):
 with store.connect() as c: c.execute('DELETE FROM portal_sessions WHERE hash=?',(_h(token or ''),))
def revoke_all():
 """Sign every browser out (a factor was removed or changed, or portal sign-in was turned off)."""
 with store.connect() as c: c.execute('DELETE FROM portal_sessions')
def cookie_value(headers):
 for part in headers.get(b'cookie',b'').decode('latin-1').split(';'):
  name,_,value=part.strip().partition('=')
  if name==COOKIE: return value
 return ''
def via_proxy(headers): return any(h in headers for h in PROXY_HEADERS)
def web_auth(headers,token_is_web):
 """Decide whether this request is the portal. Returns (web, session_fresh, via_session).
 While portal sign-in is required the shared web token is honoured only for callers that did not come through the proxy (the deploy scripts talk to the container directly); the proxy's injected token is refused."""
 on=required()
 valid,fresh=session(cookie_value(headers))
 if valid: return True,fresh,True
 if token_is_web and not (on and via_proxy(headers)): return True,True,False
 return False,False,False
# ---- the window in which a new connector may register itself ------------------------------------------------------------------------------
def window_left():
 w=lc._get('register_window'); return max(0,int(w['until']-time.time())) if w and w.get('uses',0)>0 else 0
def connector_window_open():
 """Admin: allow new connectors to register for ten minutes (three registrations). Without this, /oauth/register refuses everyone."""
 lc._put('register_window',dict(until=time.time()+WINDOW_SECONDS,uses=WINDOW_USES)); return status()
def connector_window_close():
 with store.connect() as c: c.execute("DELETE FROM login_secrets WHERE kind='register_window'")
 return status()
def take_registration():
 """Use one registration from the open window; False when none is open. Atomic, so two racing registrations cannot overspend it."""
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute("SELECT data FROM login_secrets WHERE kind='register_window'").fetchone()
  if not r: return False
  w=json.loads(r['data'])
  if w['until']<time.time() or w.get('uses',0)<=0: return False
  w['uses']-=1; c.execute("UPDATE login_secrets SET data=? WHERE kind='register_window'",(json.dumps(w),)); return True
def portal_status(): return status()
OPS={'connectors_list':oauth_store.connectors_list,'portal_status':portal_status,'login_portal_set':set_required,'connector_window_open':connector_window_open,'connector_window_close':connector_window_close}
