"""Server-side switch for portal sign-in, for when the portal itself cannot be reached to change it. Run it where the hub runs: with Docker,
inside the hub's container (docker exec <container> python -m hubweb.recover ...; `docker ps` shows its name, which differs per install);
without Docker, from the hub's folder with AI_DATA set to its data folder.
  python -m hubweb.recover --enable-portal   turn portal sign-in ON (refuses unless a factor is enrolled AND someone signed in at /oauth/portal in the last 15 minutes)
  python -m hubweb.recover                   OFF: portal sign-in off, every browser signed out, lockouts cleared, registration window closed,
                                             and the passkeys-only rule off
  python -m hubweb.recover --reset-factors   as above, and delete every passkey, the password and the authenticator (enroll again afterwards)"""
import json, sys, time
import store
from hubweb import first_run, login_creds as lc, portal_login
def enable():
 """Same safety as the portal toggle: a working factor and a sign-in that just succeeded. Returns a message; raises ValueError when it must not be enabled."""
 if not any(lc.methods().values()): raise ValueError('No passkey, or password with a confirmed authenticator, is enrolled')
 with store.connect() as c: seen=c.execute('SELECT COUNT(*) FROM portal_sessions WHERE created>?',(time.time()-900,)).fetchone()[0]
 if not seen: raise ValueError('Nobody has signed in at /ai/oauth/portal in the last 15 minutes: do that first (it proves the passkey or password works), then run this again')
 lc._put('portal_login',{'on':True})
 return 'Portal sign-in is ON.' if first_run.enabled() else 'Portal sign-in is ON. Now remove the login the proxy adds (in nginx or SWAG, the auth_basic lines) AND the injected Authorization line together.'
def disable(reset_factors=False):
 with store.connect() as c:
  c.execute("DELETE FROM login_secrets WHERE kind IN ('portal_login','register_window')")
  c.execute('DELETE FROM portal_sessions'); c.execute('DELETE FROM sso_sessions'); c.execute('DELETE FROM sso_requests'); c.execute('DELETE FROM person_ceremonies')
  c.execute('DELETE FROM break_glass_sessions'); c.execute('DELETE FROM oauth_requests')
  rules=c.execute("SELECT value FROM meta WHERE key='signin_rules'").fetchone()   # 1.282.0: a lost passkey must not keep the password out
  if rules:
   try: kept={k:v for k,v in json.loads(rules[0]).items() if k!='passkeys_only'}
   except (TypeError,ValueError,AttributeError): kept={}   # damaged: the rules start over
   if kept: c.execute("UPDATE meta SET value=? WHERE key='signin_rules'",(json.dumps(kept,sort_keys=True),))
   else: c.execute("DELETE FROM meta WHERE key='signin_rules'")
  if reset_factors:
   c.execute("DELETE FROM login_secrets WHERE kind IN ('password','totp','reg_challenge','setup_more')")
   c.execute('DELETE FROM login_passkeys'); c.execute('DELETE FROM sso_owner')
 store.signin_rules_forget(); lc.clear_failures()
 note=''
 if first_run.enabled(): note=' Create a new sign-in at /ai/oauth/setup with the setup code.' if reset_factors else ' This hub has no other login: sign in again at /ai/oauth/portal (it turns sign-in back on when the hub restarts).'
 return 'Portal sign-in is off, sessions cleared, lockouts cleared.'+(' All sign-in factors were removed.' if reset_factors else '')+note
def main(argv):
 try: print(enable() if '--enable-portal' in argv else disable('--reset-factors' in argv))
 except ValueError as e: print('Not enabled: '+str(e)); return 1
 return 0
if __name__=='__main__': sys.exit(main(sys.argv[1:]))
