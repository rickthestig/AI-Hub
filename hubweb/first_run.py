"""First-run setup: on a hub that has no other login in front of it (the standalone and local packages), creating the owner's sign-in is the first step.
Open only while the deployment provides a setup-code file (AI_SETUP_CODE_FILE, written once by its init step) AND no sign-in method works yet.
Every step needs that code, which only someone on the server can read; wrong codes count toward the same lockout as wrong passwords.
Once a passkey, or a password with a confirmed authenticator app, exists, setup closes for good and the portal requires that sign-in.
The SWAG install has no setup-code file, so none of this is reachable there. No new tables; recover.py --reset-factors reopens setup.
1.106.0: a new hub can instead start from a saved backup of another hub (hubstore/start_from.py): the backup_* steps, then a restart.
1.115.0: the account is set up whole at creation. The first way in closes setup to everyone else as before, but the browser that made it gets
a one-time continuation token (kept only as a SHA-256, for MORE_MINUTES) with which it may add the other ways in: more passkeys, and the
password with its authenticator app when the first was a passkey (or a passkey when the first was the password). Every such step still needs
the setup code too. Finish (or the time running out) ends it; then the account is changed only from Settings, Your account, Sign-in and passkeys."""
import hashlib, hmac, os, secrets, time
from pathlib import Path
from hubstore import start_from as sf
from hubweb import login_creds as lc, oauth_store
def _file(): return Path(os.environ.get('AI_SETUP_CODE_FILE','/run/secrets/setup_code'))
def _norm(text): return ''.join(ch for ch in str(text or '').upper() if ch.isascii() and ch.isalnum())   # dashes, spaces and case do not matter
def _code():
 try: return _norm(_file().read_text())
 except OSError: return ''
def enabled():
 """True on a deployment that signs people in itself instead of behind a proxy login: it has a setup-code file."""
 return len(_code())>=16
def is_open(): return enabled() and not any(lc.methods().values())
def _on(): return bool((lc._get('portal_login') or {}).get('on'))
MORE_MINUTES=30
MORE_STEPS=frozenset({'check','password','totp','passkey_options','passkey_add','finish'})   # what the continuation token may do: ways in, nothing else
PASSKEYS_MAX=10   # passkeys added during setup; more later from Settings
def _sha(text): return hashlib.sha256(str(text).encode()).hexdigest()
def _more_live():
 row=lc._get('setup_more'); return bool(row and time.time()<row.get('until',0))
def _more_ok(token):
 row=lc._get('setup_more')
 return bool(row and isinstance(token,str) and 20<=len(token)<=100 and time.time()<row.get('until',0) and hmac.compare_digest(_sha(token),row.get('hash','')))
def _more_end():
 from hubstore.db import connect
 with connect() as c: c.execute("DELETE FROM login_secrets WHERE kind='setup_more'")
def _have():
 m=lc.methods(); return dict(passkeys=len(lc.passkey_allowed()),password=m['password'])
def check(code,ip='',more='',step='check'):
 """Pass when setup is open (or this browser holds the continuation token, for a step in MORE_STEPS) and `code` is the setup code.
 Raises lc.Locked while this address is locked out, PermissionError otherwise."""
 if not is_open() and not (more and step in MORE_STEPS and _more_ok(more)): raise PermissionError('This hub is already set up: sign in instead')
 wait=lc.lockout_seconds(ip)
 if wait: raise lc.Locked(wait)
 if not hmac.compare_digest(_norm(code).encode(),_code().encode()):
  lc.note_failure(ip); raise PermissionError('That setup code is not right')
 lc.clear_failures(ip)
def _finish():
 """Once a method works, the portal requires it from now on, and the browser goes to sign in with it (which proves it works). The first time,
 the answer carries the continuation token (more) so this browser can add the other ways in before it signs in."""
 if not any(lc.methods().values()): return dict(done=False)
 lc._put('portal_login',{'on':True})
 out=dict(done=True,redirect=f'{oauth_store.ISSUER}/oauth/portal?next={oauth_store.PREFIX}/',have=_have(),minutes=MORE_MINUTES)
 if not _more_live():
  token=secrets.token_urlsafe(32); lc._put('setup_more',dict(hash=_sha(token),until=time.time()+MORE_MINUTES*60)); out['more']=token
 return out
def _password(password):
 if lc.methods()['password']: raise ValueError('This account already has a password and authenticator: change them later in Settings, Your account')
 lc.password_set(password); return lc.totp_begin()   # the password, then the authenticator secret to add to an app
def _totp(totp): lc.totp_confirm(totp); return _finish()
def _passkey_add(label,credential_id,client_data_json,attestation_object='',public_key=''):
 if len(lc.passkey_allowed())>=PASSKEYS_MAX: raise ValueError(f'Setup adds up to {PASSKEYS_MAX} passkeys: add more later in Settings, Your account')
 lc.passkey_add(label,credential_id,client_data_json,public_key,attestation_object); return _finish()
def _look(look):
 from hubweb import portal_look
 return portal_look.portal_look_set(look)
def _done():
 """Finish: no more setup steps from this browser either; it goes to sign in."""
 if not any(lc.methods().values()): raise ValueError('Create a way to sign in first')
 _more_end(); return dict(done=True,finished=True,redirect=f'{oauth_store.ISSUER}/oauth/portal?next={oauth_store.PREFIX}/',have=_have())
def _check():
 return dict(ok=True,start_from=sf.status()) if is_open() else dict(ok=True,have=_have(),more=True)
def _backup_use(reset_sign_in=False):
 out=sf.use(reset_sign_in); sf.restart_soon(); return out
STEPS={'check':_check,'finish':_done,'backup_begin':sf.begin,'backup_open':lambda recovery_key='': sf.open_soon(recovery_key),
 'backup_use':_backup_use,'backup_cancel':sf.cancel,'look':_look,'password':_password,'totp':_totp,'passkey_options':lc.passkey_options,'passkey_add':_passkey_add}
def run(step,code,ip,args):
 """One setup step for the page: the code is checked every time, so nothing is remembered between steps."""
 if step not in STEPS: raise ValueError('Unknown setup step')
 more=args.pop('more','') if isinstance(args,dict) else ''
 check(code,ip,more,step)
 out=STEPS[step](**args)
 if more and isinstance(out,dict) and out.get('done') and not out.get('finished'): out['more']=more   # the same token keeps working
 return out
def entry():
 """Where an anonymous browser that opens the portal is sent: setup, the sign-in page, or None (a proxy login decides)."""
 if is_open(): return oauth_store.PREFIX+'/oauth/setup'
 if _on() or enabled(): return oauth_store.PREFIX+'/oauth/portal'
 return None
def on_start():
 """Lines for the hub's log at start. An install made before 1.17 that already enrolled a sign-in, but never required it, requires it now: its proxy login is gone."""
 lines=[]
 if enabled() and not is_open() and not _on():
  lc._put('portal_login',{'on':True}); lines.append('Portal sign-in turned on: this hub has no other login.')
 if is_open(): lines.append(f'First-run setup is open: {oauth_store.ISSUER}/oauth/setup (enter the setup code your install printed).')
 return lines
