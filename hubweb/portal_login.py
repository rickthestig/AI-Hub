"""Portal sign-in: browser sessions that replace the SWAG basic-auth login with the same passkey / password+TOTP sign-in the connectors use.
Off by default, so a deploy changes nothing; the operator turns it on in the portal once a factor is enrolled and has been tested (see set_required).
Sessions live server-side (only a hash is stored) with an idle and an absolute expiry. A "fresh" sign-in (last few minutes) gates everything that
admits a new client or changes how you sign in. Also: the short window in which a new connector may register itself. New tables only."""
import hashlib, json, os, secrets, threading, time
import store
from hubweb import first_run, login_creds as lc, oauth_store
PREFIX=os.environ.get('PUBLIC_PREFIX','/ai').rstrip('/')
COOKIE='__Secure-aihub_session'
IDLE,ABSOLUTE,FRESH=2*3600,12*3600,300
WINDOW_SECONDS,WINDOW_USES=600,3
PROXY_HEADERS=(b'x-forwarded-for',b'x-real-ip',b'forwarded')
# Operations that admit a new client or change how the operator signs in: portal sessions need a fresh sign-in for these.
STEPUP=frozenset({'policy_apply','profile_apply','profile_rollback','project_template_apply','project_template_rollback','offline_device_add','peer_job_create','peer_job_accept','continuity_rehearse','drift_plan_decide','incident_remediation_approve','setup_package_import','setup_package_undo','market_hub_set','market_source_add','market_source_trust','market_install','market_update_apply','market_key_new','opencode_key_put','opencode_key_remove','plan_signin_login_start','board_settings_set','board_lessons_set','suggestions_set','calendar_feed_make','calendar_feed_renew','calendar_feed_names','outside_make','outside_loosen','outside_renew','outside_on','project_egress_set','tokens_create','device_code_approve','device_unbind','create_device_bundle','login_password_set','login_totp_begin','login_totp_confirm','login_totp_remove',
 'login_passkey_options','login_passkey_add','login_passkey_remove','login_portal_set','connector_window_open',
 'access_settings_set','deploy_approve','deploy_rule_set','approval_approve','approval_rule_set','offsite_set','offsite_key','backup_full_set','atrest_set','atrest_recovery_key','fips_prepare','notify_push_add','notify_webhook_add','notify_desktop_add',
 'key_policy','device_restrict','access_grant','device_mode_set','project_protect','project_delete','project_bin_remove','audit_trail_settings_set','agents_resume',
 'guardrails_default_set','guardrail_key_set','removal_guard_set','removal_guard_set_many','secret_check_settings_set','planted_settings_set','person_set','person_add','group_member_set','group_project_set','hub_mode_set',
 'sso_provider_set','sso_invite','admin_role_set','break_glass_seal','break_glass_unseal','signin_rules_set','scim_token_create','scim_settings_set','sso_owner_link_begin','sso_owner_unlink','updates_settings_set','update_choose','key_hygiene_set','key_rotate','key_nets_set',
 'data_retention_set','legal_hold_end','legal_hold_copies_clear','project_export','person_export','project_data_delete','person_data_delete',
 'project_restore','person_restore','webhook_add','webhook_set','webhook_secret_rotate','chat_settings_set','chat_link_code','git_link_set','git_link_resolve','admin_api_create','admin_api_set','tracker_link_set','approval_link_allow','peer_share_create','peer_link_set','peer_link_resolve','plugin_data_key_new','share_link_create','share_link_set','progress_make','progress_renew','invites_set','invite_link_make','online_put','online_update','online_set','preview_open_set','preview_open_project_set','agent_ask_allow','approvals_keep_many','board_plan_settings_set'})   # 1.113.0: a key that reads the hub's activity (hubstore/plugin_data.py)   # who may read, change and deploy; letting new code run on a computer; where copies of the whole hub go, and the key that opens them; a new place alerts go; who may sign in with team sign-in (1.44.0); who is a hub admin and the break-glass code (1.45.0); the identity provider's provisioning token and settings (1.46.0); your own provider sign-in (1.47.0); how hub updates install and the answer to an update's conflicts (1.48.0); key lifetimes, replacing a key and where a key may be used from (1.51.0); how long records are kept, ending a legal hold, data leaving the hub as an export and data deleted (1.55.0); a project or person restored from a backup (1.56.0); where event webhooks go and their secrets, the chat apps' secrets and what chat may do, and a chat account linked to you (1.59.0); a project's Git link, its token and rules, and which side wins a conflict (1.60.0); an admin API key made or widened (1.65.0); an issue tracker link, its token, signing secret and who it acts as (1.66.0)
with store.connect() as _c:
 _c.execute('CREATE TABLE IF NOT EXISTS portal_sessions(hash TEXT PRIMARY KEY,created REAL NOT NULL,last_seen REAL NOT NULL,fresh_until REAL NOT NULL)')
_CACHE_TTL=5.0
_CACHE_MAX=512
_CACHE_LOCK=threading.Lock()
_REQUIRED_CACHE=None   # (monotonic_ts, cache_token, bool)
_SESSION_CACHE={}      # token_hash -> (monotonic_ts, cache_token, created, last_seen, fresh_until)
def invalidate_cache():
 """Drop cached portal_login required() and session() entries immediately."""
 global _REQUIRED_CACHE
 with _CACHE_LOCK:
  _REQUIRED_CACHE=None
  _SESSION_CACHE.clear()
def _h(value): return hashlib.sha256(value.encode()).hexdigest()
def _required_cached():
 tok=store.cache_token(); now=time.monotonic()
 with _CACHE_LOCK:
  hit=_REQUIRED_CACHE
  if hit is not None and hit[1]==tok and now-hit[0]<_CACHE_TTL: return hit[2]
 return None
def required():
 """True when the portal needs a signed-in session (a stored setting, off until the operator turns it on)."""
 global _REQUIRED_CACHE
 hit=_required_cached()
 if hit is not None: return hit
 tok=store.cache_token()
 val=bool((lc._get('portal_login') or {}).get('on'))
 with _CACHE_LOCK:
  if store.cache_token()==tok: _REQUIRED_CACHE=(time.monotonic(),tok,val)
 return val
def set_required(on: bool,_session_fresh: bool=False):
 """Admin: require sign-in for the portal. Turning it on needs an enrolled factor AND a fresh portal session, which proves the sign-in works before the old login goes away."""
 if not isinstance(on,bool): raise ValueError('Expected true or false')
 if not _session_fresh: raise ValueError('Sign in with your passkey or password first (Test sign-in), then try again')
 if on and not any(lc.methods().values()): raise ValueError('Enroll a passkey, or a password with an authenticator app, first')
 if not on and first_run.enabled(): raise ValueError('This hub has no other login in front of it, so portal sign-in stays on. Locked out? See the recovery command in its README.')
 lc._put('portal_login',{'on':on})
 invalidate_cache()
 if not on: revoke_all()
 return status()
def status(): return dict(portal_login=required(),sessions=_count(),register_window=window_left(),fixed=first_run.enabled())   # fixed: no proxy login, so it cannot be turned off
def _count():
 with store.connect() as c: return c.execute('SELECT COUNT(*) FROM portal_sessions WHERE last_seen>?',(time.time()-store.session_limits('owner')[0],)).fetchone()[0]
def _alive(now):
 """The oldest start and last use a session may have now: IDLE and ABSOLUTE, or shorter by the owner's sign-in rules (1.282.0, hubstore/signin_rules.py)."""
 idle,whole=store.session_limits('owner'); return now-whole,now-idle
def create_session(lifetime=None,fresh_until=None):
 """A new session after a successful sign-in: returns the cookie value. Fresh for five minutes unless fresh_until is given. lifetime: a shorter session that ends after
 that many seconds and stays fresh for all of them (the break-glass account, hub 1.45.0: it has no factor yet to confirm it with)."""
 token=secrets.token_urlsafe(32); now=time.time()
 whole=store.session_limits('owner')[1]; born,used=_alive(now)
 created=now if not lifetime else now-(whole-min(int(lifetime),whole))   # sessions end `whole` seconds after `created`
 fresh=now+(min(int(lifetime),ABSOLUTE) if lifetime else FRESH) if fresh_until is None else float(fresh_until)
 with store.connect() as c:
  c.execute('DELETE FROM portal_sessions WHERE created<? OR last_seen<?',(born,used))
  c.execute('INSERT INTO portal_sessions VALUES(?,?,?,?)',(_h(token),created,now,fresh))
  if not lifetime and (most:=store.signin_rules()['owner_sessions']): store.sessions_trim(c,'portal_sessions',most,spare={r[0] for r in c.execute('SELECT hash FROM break_glass_sessions')})   # 1.282.0: the oldest browsers beyond the owner's limit sign out
 invalidate_cache()
 return token
def refresh_session(token):
 """Step-up: an existing session signed in again, so it is fresh for another five minutes."""
 with store.connect() as c: ok=c.execute('UPDATE portal_sessions SET fresh_until=? WHERE hash=?',(time.time()+FRESH,_h(token or ''))).rowcount==1
 invalidate_cache()
 return ok
def session_ref(token):
 """What a provider sign-in keeps to find this session again (hub 1.47.0, hubweb/sso_web.py): the callback comes back from the provider
 without the strict cookie. Only the hash, as the table keeps."""
 return _h(token or '')
def session_ref_valid(ref):
 """True while the session session_ref named is still signed in."""
 now=time.time()
 with store.connect() as c: return bool(c.execute('SELECT 1 FROM portal_sessions WHERE hash=? AND created>=? AND last_seen>=?',(str(ref or ''),*_alive(now))).fetchone())
def refresh_session_ref(ref,fresh_until=None):
 """Step-up through your own provider: the session session_ref named is fresh for another five minutes (or until fresh_until), while it is still signed in."""
 now=time.time()
 fresh=now+FRESH if fresh_until is None else float(fresh_until)
 with store.connect() as c: ok=c.execute('UPDATE portal_sessions SET fresh_until=? WHERE hash=? AND created>=? AND last_seen>=?',(fresh,str(ref or ''),*_alive(now))).rowcount==1
 invalidate_cache()
 return ok
def _session_cached(token,away=0):
 if not token: return False,False
 h=_h(token); tok=store.cache_token(); mono=time.monotonic()
 with _CACHE_LOCK:
  hit=_SESSION_CACHE.get(h)
  if hit is None: return None
  ts,ctok,created,last_seen,fresh_until=hit
  if ctok!=tok or mono-ts>=_CACHE_TTL:
   _SESSION_CACHE.pop(h,None); return None
 now=time.time(); born,used=_alive(now)
 if created<born or last_seen<used:
  with _CACHE_LOCK: _SESSION_CACHE.pop(h,None)
  return None   # the database decides: a rule or a break-glass session's start may have changed since
 if now-away-last_seen>60: return None   # fall through to DB to touch last_seen
 return True,fresh_until>now
def session(token,away=0):
 """(valid, fresh) for a cookie value; touches last_seen. away: seconds since the person last did something in the page (signin_rules.idle_from), so a page
 that only asks for news by itself does not keep the session alive."""
 if not token: return False,False
 hit=_session_cached(token,away)
 if hit is not None: return hit
 h=_h(token); now=time.time(); born,used=_alive(now)
 with store.connect() as c:
  r=c.execute('SELECT * FROM portal_sessions WHERE hash=?',(h,)).fetchone()
  if not r or r['created']<born or r['last_seen']<used:
   with _CACHE_LOCK: _SESSION_CACHE.pop(h,None)
   return False,False
  created,last_seen,fresh_until=r['created'],r['last_seen'],r['fresh_until']
  if now-away-last_seen>60:
   last_seen=now-away; c.execute('UPDATE portal_sessions SET last_seen=? WHERE hash=?',(last_seen,h))
 tok=store.cache_token()
 with _CACHE_LOCK:
  if len(_SESSION_CACHE)>=_CACHE_MAX: _SESSION_CACHE.clear()
  _SESSION_CACHE[h]=(time.monotonic(),tok,created,last_seen,fresh_until)
 return True,fresh_until>now
def end_session(token):
 with store.connect() as c: c.execute('DELETE FROM portal_sessions WHERE hash=?',(_h(token or ''),))
 invalidate_cache()
def revoke_all():
 """Sign every browser out (a factor was removed or changed, or portal sign-in was turned off)."""
 with store.connect() as c: c.execute('DELETE FROM portal_sessions')
 invalidate_cache()
def cookie_value(headers):
 for part in headers.get(b'cookie',b'').decode('latin-1').split(';'):
  name,_,value=part.strip().partition('=')
  if name==COOKIE: return value
 return ''
def via_proxy(headers): return any(h in headers for h in PROXY_HEADERS)
def web_auth_cached(headers,token_is_web):
 """Pure-memory fast path for Guard: returns (web, session_fresh, via_session) on cache hit, or None when DB lookup is needed."""
 on=_required_cached()
 if on is None: return None
 tok=cookie_value(headers)
 if tok:
  if not store.signin_rules_warm(): return None
  hit=_session_cached(tok,store.idle_from(headers.get(b'x-ai-idle')))
  if hit is None: return None
  valid,fresh=hit
  if valid: return True,fresh,True
 if token_is_web and not (on and via_proxy(headers)): return True,True,False
 return False,False,False
def web_auth(headers,token_is_web):
 """Decide whether this request is the portal. Returns (web, session_fresh, via_session).
 While portal sign-in is required the shared web token is honoured only for callers that did not come through the proxy (the deploy scripts talk to the container directly); the proxy's injected token is refused."""
 on=required()
 valid,fresh=session(cookie_value(headers),store.idle_from(headers.get(b'x-ai-idle')))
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
