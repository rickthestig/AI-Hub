"""First-run setup: on a hub that has no other login in front of it (the standalone and local packages), creating the owner's sign-in is the first step.
Open only while the deployment provides a setup-code file (AI_SETUP_CODE_FILE, written once by its init step) AND no sign-in method works yet.
Every step needs that code, which only someone on the server can read; wrong codes count toward the same lockout as wrong passwords.
Once a passkey, or a password with a confirmed authenticator app, exists, setup closes for good and the portal requires that sign-in.
The SWAG install has no setup-code file, so none of this is reachable there. No new tables; recover.py --reset-factors reopens setup.
1.106.0: a new hub can instead start from a saved backup of another hub (hubstore/start_from.py): the backup_* steps, then a restart."""
import hmac, os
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
def check(code,ip=''):
 """Pass when setup is open and `code` is the setup code. Raises lc.Locked while this address is locked out, PermissionError otherwise."""
 if not is_open(): raise PermissionError('This hub is already set up: sign in instead')
 wait=lc.lockout_seconds(ip)
 if wait: raise lc.Locked(wait)
 if not hmac.compare_digest(_norm(code).encode(),_code().encode()):
  lc.note_failure(ip); raise PermissionError('That setup code is not right')
 lc.clear_failures(ip)
def _finish():
 """Once a method works, the portal requires it from now on, and the browser goes to sign in with it (which proves it works)."""
 if not any(lc.methods().values()): return dict(done=False)
 lc._put('portal_login',{'on':True})
 return dict(done=True,redirect=f'{oauth_store.ISSUER}/oauth/portal?next={oauth_store.PREFIX}/')
def _password(password): lc.password_set(password); return lc.totp_begin()   # the password, then the authenticator secret to add to an app
def _totp(totp): lc.totp_confirm(totp); return _finish()
def _passkey_add(label,credential_id,client_data_json,attestation_object='',public_key=''):
 lc.passkey_add(label,credential_id,client_data_json,public_key,attestation_object); return _finish()
def _look(look):
 from hubweb import portal_look
 return portal_look.portal_look_set(look)
def _backup_use(reset_sign_in=False):
 out=sf.use(reset_sign_in); sf.restart_soon(); return out
STEPS={'check':lambda: dict(ok=True,start_from=sf.status()),'backup_begin':sf.begin,'backup_open':lambda recovery_key='': sf.open_soon(recovery_key),
 'backup_use':_backup_use,'backup_cancel':sf.cancel,'look':_look,'password':_password,'totp':_totp,'passkey_options':lc.passkey_options,'passkey_add':_passkey_add}
def run(step,code,ip,args):
 """One setup step for the page: the code is checked every time, so nothing is remembered between steps."""
 if step not in STEPS: raise ValueError('Unknown setup step')
 check(code,ip)
 return STEPS[step](**args)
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
