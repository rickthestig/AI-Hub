"""OAuth 2.1 authorization-server state for MCP connectors (Claude Duet and any other client that speaks Dynamic Client Registration + PKCE).
An approved connector becomes an ordinary hub key (a `tokens` row with an `oc_` id) so the portal lists, restricts, limits and revokes it like any
device. Its access token is short-lived and rotated through a refresh token. New tables only, so a rollback to the previous release is safe."""
import hashlib, json, os, secrets, time, urllib.parse
import store
ORIGIN=store.ORIGIN   # PUBLIC_ORIGIN, or the default address (hubstore/identity.py)
PREFIX=os.environ.get('PUBLIC_PREFIX','/ai').rstrip('/')
ISSUER=ORIGIN+PREFIX
RESOURCE=ISSUER+'/mcp'
ACCESS_SECONDS,REFRESH_SECONDS,REQUEST_SECONDS,CODE_SECONDS=3600,30*86400,600,60
MAX_CLIENTS,MAX_REGISTRATIONS_PER_HOUR=500,30
CALLBACKS=('https://claude.ai/api/mcp/auth_callback','https://claude.com/api/mcp/auth_callback')
LOOPBACK=('127.0.0.1','localhost','::1')   # urlsplit gives an IPv6 host without its brackets
MAX_PENDING,MAX_STATE=2000,1000   # sign-in requests kept at once (the oldest go first) and the longest `state` a client may send
class OAuthError(Exception):
 """An OAuth protocol error: `code` is the RFC 6749 error name, `status` the HTTP status."""
 def __init__(self,code,description='',status=400): super().__init__(description); self.code,self.description,self.status=code,description,status
with store.connect() as _c:
 _c.executescript('''
 CREATE TABLE IF NOT EXISTS oauth_clients(client_id TEXT PRIMARY KEY,secret_hash TEXT,name TEXT NOT NULL,redirect_uris TEXT NOT NULL,auth_method TEXT NOT NULL,created REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS oauth_requests(id TEXT PRIMARY KEY,client_id TEXT NOT NULL,redirect_uri TEXT NOT NULL,state TEXT,challenge TEXT NOT NULL,resource TEXT NOT NULL,scope TEXT NOT NULL,passkey_challenge TEXT,expires REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS oauth_codes(hash TEXT PRIMARY KEY,client_id TEXT NOT NULL,redirect_uri TEXT NOT NULL,challenge TEXT NOT NULL,resource TEXT NOT NULL,scope TEXT NOT NULL,expires REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS oauth_grants(token_id TEXT PRIMARY KEY,client_id TEXT NOT NULL,refresh_hash TEXT NOT NULL,prev_refresh_hash TEXT,refresh_expires REAL NOT NULL,resource TEXT NOT NULL,created REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS oauth_person_codes(hash TEXT PRIMARY KEY,user TEXT NOT NULL,expires REAL NOT NULL);
 ''')
def _h(value): return hashlib.sha256(value.encode()).hexdigest()
def _extra_callbacks(): return tuple(x.strip() for x in os.environ.get('AI_OAUTH_REDIRECTS','').split(',') if x.strip())
def redirect_allowed(uri):
 """Exact Claude callbacks, loopback addresses (desktop and CLI clients use a random port) and anything the operator lists in AI_OAUTH_REDIRECTS."""
 if not isinstance(uri,str) or len(uri)>500 or any(ch in uri for ch in ' \r\n\t'): return False
 if uri in CALLBACKS or uri in _extra_callbacks(): return True
 # A loopback address only: no user part ("@"), and no backslash, which browsers read as "/" (http://evil.example\@localhost/ goes to evil.example).
 if '@' in uri or '\\' in uri: return False
 try: parts=urllib.parse.urlsplit(uri); parts.port   # a malformed address or port raises ValueError
 except ValueError: return False
 return parts.scheme=='http' and not parts.fragment and parts.hostname in LOOPBACK
def metadata_protected_resource(): return dict(resource=RESOURCE,authorization_servers=[ISSUER],bearer_methods_supported=['header'],scopes_supported=['hub'],resource_name=store.hub_name())
def metadata_authorization_server():
 return dict(issuer=ISSUER,authorization_endpoint=ISSUER+'/oauth/authorize',token_endpoint=ISSUER+'/oauth/token',registration_endpoint=ISSUER+'/oauth/register',
  response_types_supported=['code'],grant_types_supported=['authorization_code','refresh_token'],code_challenge_methods_supported=['S256'],
  token_endpoint_auth_methods_supported=['none','client_secret_post','client_secret_basic'],scopes_supported=['hub'])
# ---- clients (RFC 7591) ---------------------------------------------------------------------------------------------------------------
def register_client(meta):
 uris=meta.get('redirect_uris') if isinstance(meta,dict) else None
 if not isinstance(uris,list) or not 1<=len(uris)<=5 or not all(redirect_allowed(u) for u in uris): raise OAuthError('invalid_redirect_uri','Redirect URIs must be Claude callbacks or loopback addresses')
 method=meta.get('token_endpoint_auth_method','none')
 if method not in ('none','client_secret_post','client_secret_basic'): raise OAuthError('invalid_client_metadata','Unsupported token_endpoint_auth_method')
 name=' '.join(str(meta.get('client_name') or 'Unnamed client').split())[:80] or 'Unnamed client'
 client_id='aihc_'+secrets.token_urlsafe(24); secret=secrets.token_urlsafe(32) if method!='none' else None
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM oauth_clients WHERE created<? AND client_id NOT IN (SELECT client_id FROM oauth_grants)',(time.time()-86400,))   # registered but never approved
  if c.execute('SELECT COUNT(*) FROM oauth_clients').fetchone()[0]>=MAX_CLIENTS or c.execute('SELECT COUNT(*) FROM oauth_clients WHERE created>?',(time.time()-3600,)).fetchone()[0]>=MAX_REGISTRATIONS_PER_HOUR:
   raise OAuthError('temporarily_unavailable','Too many registrations; try again later',429)
  c.execute('INSERT INTO oauth_clients VALUES(?,?,?,?,?,?)',(client_id,_h(secret) if secret else None,name,json.dumps(uris),method,time.time()))
 out=dict(client_id=client_id,client_name=name,redirect_uris=uris,token_endpoint_auth_method=method,grant_types=['authorization_code','refresh_token'],response_types=['code'],client_id_issued_at=int(time.time()))
 if secret: out.update(client_secret=secret,client_secret_expires_at=0)
 return out
def get_client(client_id):
 with store.connect() as c: r=c.execute('SELECT * FROM oauth_clients WHERE client_id=?',(str(client_id),)).fetchone()
 return dict(r,redirect_uris=json.loads(r['redirect_uris'])) if r else None
# ---- authorization requests and codes ----------------------------------------------------------------------------------------------------
def begin_request(q):
 """Validate an /authorize query and store it. Errors before the redirect URI is trusted (bad client or URI) must be shown, never redirected."""
 client=get_client(q.get('client_id',''))
 if not client or q.get('redirect_uri') not in client['redirect_uris']: raise OAuthError('invalid_request','Unknown client or redirect URI')
 if q.get('response_type')!='code' or q.get('code_challenge_method')!='S256' or not 43<=len(q.get('code_challenge',''))<=128: raise OAuthError('invalid_request','Authorization code with PKCE (S256) is required',302)
 resource=q.get('resource') or RESOURCE
 if resource.rstrip('/') not in (RESOURCE,ISSUER): raise OAuthError('invalid_target','This server only issues tokens for '+RESOURCE,302)
 if len(q.get('state') or '')>MAX_STATE: raise OAuthError('invalid_request',f'state is limited to {MAX_STATE} characters')
 rid=secrets.token_urlsafe(24)
 with store.connect() as c:
  _make_room(c)
  c.execute('INSERT INTO oauth_requests VALUES(?,?,?,?,?,?,?,NULL,?)',(rid,client['client_id'],q['redirect_uri'],q.get('state'),q['code_challenge'],RESOURCE,'hub',time.time()+REQUEST_SECONDS))
 return rid,client
def _make_room(c):
 """Drop expired sign-in requests, and the oldest beyond MAX_PENDING: anyone can open a sign-in page, so the table must not grow without end."""
 c.execute('DELETE FROM oauth_requests WHERE expires<?',(time.time(),))
 c.execute('DELETE FROM oauth_requests WHERE id IN (SELECT id FROM oauth_requests ORDER BY expires DESC LIMIT -1 OFFSET ?)',(MAX_PENDING-1,))
def begin_portal(stepup=False,next_path=''):
 """A sign-in request for the portal itself (no client): the same request row, so the passkey and password steps are shared with connector approval."""
 target=next_path if isinstance(next_path,str) and next_path.startswith(PREFIX+'/') and '//' not in next_path[len(PREFIX):] and len(next_path)<300 else PREFIX+'/'
 rid=secrets.token_urlsafe(24)
 with store.connect() as c:
  _make_room(c)
  c.execute('INSERT INTO oauth_requests VALUES(?,?,?,?,?,?,?,NULL,?)',(rid,'portal-stepup' if stepup else 'portal',ORIGIN+target,None,'-','-','hub',time.time()+REQUEST_SECONDS))
 return rid
def is_portal(req): return req['client_id'] in ('portal','portal-stepup')
def consume_portal(rid):
 """The operator signed in: use up the request and return where to send the browser."""
 req=get_request(rid)
 with store.connect() as c:
  if not req or not is_portal(req) or c.execute('DELETE FROM oauth_requests WHERE id=?',(rid,)).rowcount!=1: raise OAuthError('invalid_request','This sign-in page expired; reload it')
 return req['redirect_uri']
def get_request(rid):
 with store.connect() as c: r=c.execute('SELECT * FROM oauth_requests WHERE id=? AND expires>?',(str(rid),time.time())).fetchone()
 return dict(r) if r else None
def set_passkey_challenge(rid,challenge):
 with store.connect() as c: c.execute('UPDATE oauth_requests SET passkey_challenge=? WHERE id=?',(challenge,rid))
def take_passkey_challenge(rid):
 """The request's one passkey challenge, cleared as it is read so an assertion cannot be replayed."""
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT passkey_challenge FROM oauth_requests WHERE id=? AND expires>?',(rid,time.time())).fetchone()
  c.execute('UPDATE oauth_requests SET passkey_challenge=NULL WHERE id=?',(rid,))
 return r[0] if r else None
def approve(rid,person=''):
 """The operator proved who they are: turn the request into a single-use code and return the redirect URL for the client. `person`: someone
 who signed in with team sign-in (hubweb/sso_web.py) approved it for themselves, so the key the code becomes is theirs (oauth_person_codes)."""
 req=get_request(rid)
 if req and is_portal(req): raise OAuthError('invalid_request','This request is not a connector approval')
 if not req: raise OAuthError('invalid_request','This sign-in request expired; start again from Claude')
 if person:
  try: store.account_key_room_for(person)   # 1.107.0: the most keys a person may add themselves (hubstore/accounts.py)
  except ValueError as e: raise OAuthError('access_denied',str(e))
 code=secrets.token_urlsafe(32)
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute('DELETE FROM oauth_requests WHERE id=?',(rid,)).rowcount!=1: raise OAuthError('invalid_request','This sign-in request was already used')
  c.execute('INSERT INTO oauth_codes VALUES(?,?,?,?,?,?,?)',(_h(code),req['client_id'],req['redirect_uri'],req['challenge'],req['resource'],req['scope'],time.time()+CODE_SECONDS))
  c.execute('DELETE FROM oauth_person_codes WHERE expires<?',(time.time(),))
  if person: c.execute('INSERT INTO oauth_person_codes VALUES(?,?,?)',(_h(code),person,time.time()+CODE_SECONDS))
 query={'code':code,'iss':ISSUER}
 if req['state']: query['state']=req['state']
 sep='&' if '?' in req['redirect_uri'] else '?'
 return req['redirect_uri']+sep+urllib.parse.urlencode(query)
def deny_url(rid):
 req=get_request(rid)
 if not req: return None
 with store.connect() as c: c.execute('DELETE FROM oauth_requests WHERE id=?',(rid,))
 query={'error':'access_denied','iss':ISSUER}
 if req['state']: query['state']=req['state']
 return req['redirect_uri']+('&' if '?' in req['redirect_uri'] else '?')+urllib.parse.urlencode(query)
# ---- token endpoint ----------------------------------------------------------------------------------------------------------------------
def authenticate_client(client_id,secret):
 client=get_client(client_id)
 if not client: raise OAuthError('invalid_client','Unknown client',401)
 if client['auth_method']!='none' and not (secret and client['secret_hash'] and secrets.compare_digest(_h(secret),client['secret_hash'])): raise OAuthError('invalid_client','Client authentication failed',401)
 return client
def _pkce_ok(verifier,challenge):
 import base64
 if not isinstance(verifier,str) or not 43<=len(verifier)<=128: return False
 return secrets.compare_digest(base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode(),challenge)
def _tokens(c,token_id):
 access='aio_'+secrets.token_urlsafe(40); refresh='aor_'+secrets.token_urlsafe(40)
 c.execute('UPDATE tokens SET hash=?,expires=? WHERE id=?',(store._hash_token(access),time.time()+ACCESS_SECONDS,token_id))
 return dict(access_token=access,token_type='Bearer',expires_in=ACCESS_SECONDS,refresh_token=refresh,scope='hub'),refresh
def _key_room_refused(c,user):
 """Why a person may not add one more key of their own ('' when they may; hubstore/accounts.py)."""
 try: store.account_key_room(c,user); return ''
 except ValueError as e: return str(e)
def exchange_code(client,code,redirect_uri,verifier,resource=''):
 digest=_h(str(code)); failure=None; body=None; token_id=None
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); now=time.time()
  row=c.execute('SELECT * FROM oauth_codes WHERE hash=?',(digest,)).fetchone()
  c.execute('DELETE FROM oauth_codes WHERE hash=? OR expires<?',(digest,now))   # single use, and an expired code is not kept
  who=c.execute('SELECT user FROM oauth_person_codes WHERE hash=?',(digest,)).fetchone()
  c.execute('DELETE FROM oauth_person_codes WHERE hash=? OR expires<?',(digest,now))
  if not row or row['expires']<now or row['client_id']!=client['client_id'] or row['redirect_uri']!=redirect_uri:
   failure=('invalid_grant','Code is invalid, expired or already used')
  elif not _pkce_ok(verifier,row['challenge']):
   failure=('invalid_grant','PKCE verification failed')
  elif resource and resource.rstrip('/') not in (RESOURCE,ISSUER):
   failure=('invalid_target','Unknown resource')
  elif who and not c.execute('SELECT 1 FROM users WHERE id=? AND disabled IS NULL',(who[0],)).fetchone():
   failure=('invalid_grant','The person who approved this app is no longer on this hub')
  elif who and _key_room_refused(c,who[0]):
   failure=('invalid_grant',_key_room_refused(c,who[0]))
  else:
   token_id='oc_'+secrets.token_hex(8)
   c.execute('INSERT INTO tokens(id,label,hash,created,expires) VALUES(?,?,?,?,?)',(token_id,('Connector: '+client['name'])[:100],_h(secrets.token_urlsafe(8)),now,now+ACCESS_SECONDS))
   store._new_key(c,token_id,connector=True)   # the owner's starting permissions for apps (Access settings)
   if who: c.execute('INSERT OR REPLACE INTO token_users VALUES(?,?,?)',(token_id,who[0],now))   # their own app: their projects and role, named after them
   body,refresh=_tokens(c,token_id)
   c.execute('INSERT INTO oauth_grants VALUES(?,?,?,NULL,?,?,?)',(token_id,client['client_id'],_h(refresh),now+REFRESH_SECONDS,row['resource'],now))
 if failure: raise OAuthError(*failure)
 store.alert_key_new(token_id,'app')   # hub 1.49.0: the keys alert, once the app has its key
 return body
def refresh_token(client,refresh):
 """Rotate: the old refresh token dies with this call. Presenting an already-rotated one means it leaked, so the whole grant is revoked."""
 digest=_h(str(refresh)); failure=None; body=None
 def end(failure,why=''):
  store.app_refused(c,g['token_id'],client.get('name') or '',why or failure,time.time()); revoke(c,g['token_id']); return failure   # 1.258.1: What is wrong says it (hubstore/hub_health.py)
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE')
  g=c.execute('SELECT * FROM oauth_grants WHERE (refresh_hash=? OR prev_refresh_hash=?) AND client_id=?',(digest,digest,client['client_id'])).fetchone()
  if not g: failure='Refresh token is invalid'
  elif g['refresh_hash']!=digest: failure=end('Refresh token was reused; the connector was disconnected','Its renewal was used a second time, so the hub took its access away. Somebody may have a copy of it.')
  elif g['refresh_expires']<time.time() or not c.execute('SELECT 1 FROM tokens WHERE id=?',(g['token_id'],)).fetchone(): failure=end('Refresh token expired or the key was revoked','It had not renewed for 30 days.')
  elif store.key_past_life(c,g['token_id']): failure=end(store.key_past_life(c,g['token_id']))   # hub 1.51.0: the longest life an app may stay connected
  else:
   body,new=_tokens(c,g['token_id'])
   c.execute('UPDATE oauth_grants SET refresh_hash=?,prev_refresh_hash=?,refresh_expires=? WHERE token_id=?',(_h(new),digest,time.time()+REFRESH_SECONDS,g['token_id']))
 if failure: raise OAuthError('invalid_grant',failure)
 return body
def revoke(c,token_id):
 c.execute('DELETE FROM oauth_grants WHERE token_id=?',(token_id,))
 if token_id.startswith('oc_'): store.tokens_revoke_in(c,token_id)
def connectors_list():
 """Admin: the apps you have approved (one per grant), newest first. Each is a hub key, so id works with tokens_revoke and key_policy."""
 with store.connect() as c:
  rows=c.execute('SELECT g.token_id,g.created,g.refresh_expires,t.label,t.last_seen,t.read_only,t.no_publish,t.restricted,t.expires,cl.name,cl.redirect_uris,u.name AS person FROM oauth_grants g JOIN tokens t ON t.id=g.token_id LEFT JOIN oauth_clients cl ON cl.client_id=g.client_id LEFT JOIN token_users tu ON tu.token=g.token_id LEFT JOIN users u ON u.id=tu.user ORDER BY g.created DESC').fetchall()
  view=store._hygiene_view(c,[r['token_id'] for r in rows])   # hub 1.51.0: last use and when it must connect again (hubstore/key_life.py)
 out=[]
 for r in rows:
  uris=json.loads(r['redirect_uris'] or '[]')
  out.append(dict(id=r['token_id'],name=r['label'] if r['label'] and not r['label'].startswith('Connector: ') else r['name'] or r['label'],approved=r['created'],last_seen=r['last_seen'],renews_until=r['refresh_expires'],read_only=bool(r['read_only']),can_publish=not r['no_publish'],restricted=bool(r['restricted']),host=urllib.parse.urlsplit(uris[0]).netloc if uris else '',person=r['person'] or '',**view.get(r['token_id'],{})))
 return out
def is_connector(device_id): return isinstance(device_id,str) and device_id.startswith('oc_')
