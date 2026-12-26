"""The OpenID Connect side of team sign-in (hub 1.44.0; settings and people: hubstore/sso.py, pages: hubweb/sso_web.py). The hub is the
relying party: the authorization code flow with PKCE (S256), a nonce, and the ID token checked here before anyone is let in:
- signature by a key from the provider's own JWKS (RSA, RSA-PSS or EC; never "none" or a shared-secret HMAC), fetched again once when a token
  names a key it does not know (key rotation);
- iss exactly the configured issuer, aud containing the client id (and azp the client id when there are several audiences), exp, nbf and iat
  within SKEW seconds, and the nonce this sign-in sent.
The discovery document must name the same issuer, and every endpoint must be https (or the provider's own loopback address in a test lab).
Everything the hub fetches goes through _http: no redirects followed, a time limit and a size cap. Discovery documents and key sets are kept
for CACHE seconds. Provider errors become OIDCError, whose text is safe to show (never a token or secret)."""
import base64, hashlib, json, time, urllib.error, urllib.parse, urllib.request
import jwt

TIMEOUT=10; MAX_BYTES=1<<20; SKEW=120; CACHE=3600; FRESH_AUTH_MAX=300
ALGORITHMS=['RS256','RS384','RS512','PS256','PS384','PS512','ES256','ES384','ES512']
_CACHE={}   # (kind, address) -> (time fetched, value)
class OIDCError(Exception):
 """A sign-in the provider side could not complete: the message is safe to show and record."""
class _NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**kw): return None
_OPENER=urllib.request.build_opener(_NoRedirect)
def _http(method,url,data=None,headers=None):
 """One request to the provider: (status, body bytes). Replaced in the tests by a mock provider."""
 req=urllib.request.Request(url,data=data,method=method,headers={'Accept':'application/json','User-Agent':'AI-Hub-SSO',**(headers or {})})
 try:
  with _OPENER.open(req,timeout=TIMEOUT) as r: body=r.read(MAX_BYTES+1); status=r.status
 except urllib.error.HTTPError as e: body=e.read(MAX_BYTES+1); status=e.code
 except (urllib.error.URLError,OSError,ValueError) as e: raise OIDCError(f'Could not reach the sign-in provider ({type(e).__name__})') from None
 if len(body)>MAX_BYTES: raise OIDCError('The sign-in provider sent too much')
 return status,body
def _json(method,url,data=None,headers=None,what='answer'):
 status,body=_http(method,url,data,headers)
 try: doc=json.loads(body)
 except ValueError: doc=None
 if not isinstance(doc,dict): raise OIDCError(f'The sign-in provider sent no usable {what} (HTTP {status})')
 return status,doc
def _secure(url,issuer=''):
 """An endpoint the hub may use: https, or http on the issuer's own loopback host (a test lab)."""
 if not isinstance(url,str) or len(url)>500: return False
 parts=urllib.parse.urlsplit(url)
 if parts.scheme=='https' and parts.hostname: return True
 home=urllib.parse.urlsplit(issuer)
 return parts.scheme=='http' and parts.hostname in ('localhost','127.0.0.1') and home.scheme=='http' and parts.hostname==home.hostname
def _cached(kind,url):
 hit=_CACHE.get((kind,url))
 return hit[1] if hit and time.time()-hit[0]<CACHE else None
def forget(): _CACHE.clear()
def discover(issuer,fresh=False):
 """The provider's discovery document, checked: its issuer is exactly ours and its endpoints are safe."""
 url=issuer.rstrip('/')+'/.well-known/openid-configuration'
 doc=None if fresh else _cached('doc',url)
 if doc: return doc
 status,doc=_json('GET',url,what='discovery document')
 if status!=200: raise OIDCError(f'The provider\'s discovery document answered HTTP {status}: check the issuer address')
 if doc.get('issuer')!=issuer: raise OIDCError(f"The provider calls itself {str(doc.get('issuer'))[:120]!r}: set the issuer to exactly that")
 for k in ('authorization_endpoint','token_endpoint','jwks_uri'):
  if not _secure(doc.get(k),issuer): raise OIDCError(f'The provider\'s {k} is missing or not https')
 if doc.get('userinfo_endpoint') and not _secure(doc['userinfo_endpoint'],issuer): doc=dict(doc,userinfo_endpoint=None)
 _CACHE[('doc',url)]=(time.time(),doc)
 return doc
def _keys(doc,fresh=False):
 url=doc['jwks_uri']; keys=None if fresh else _cached('jwks',url)
 if keys is None:
  status,body=_json('GET',url,what='key set')
  if status!=200 or not isinstance(body.get('keys'),list): raise OIDCError(f'The provider\'s key set answered HTTP {status}')
  keys=[k for k in body['keys'] if isinstance(k,dict)]
  _CACHE[('jwks',url)]=(time.time(),keys)
 return keys
def pkce(verifier): return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
def auth_url(cfg,doc,redirect_uri,state,nonce,verifier,prompt='',max_age=None):
 """Where to send the browser: the provider's sign-in, asking for a code with PKCE. prompt=login and max_age=0 ask the person to sign in again (step-up)."""
 q=dict(response_type='code',client_id=cfg['client_id'],redirect_uri=redirect_uri,scope=cfg['scopes'],state=state,nonce=nonce,code_challenge=pkce(verifier),code_challenge_method='S256')
 if prompt: q['prompt']=prompt
 if max_age is not None: q['max_age']=str(int(max_age))
 if cfg.get('ask_acr') or cfg.get('require_acr'): q['acr_values']=cfg.get('ask_acr') or ' '.join(cfg['require_acr'])   # 1.282.0
 end=doc['authorization_endpoint']
 return end+('&' if '?' in end else '?')+urllib.parse.urlencode(q)
def exchange(cfg,doc,code,verifier,redirect_uri):
 """Trade the code for tokens at the provider's token endpoint, as the registered app."""
 if not isinstance(code,str) or not code or len(code)>4096: raise OIDCError('The provider sent no sign-in code')
 form=dict(grant_type='authorization_code',code=code,redirect_uri=redirect_uri,code_verifier=verifier)
 headers={'Content-Type':'application/x-www-form-urlencoded'}
 if cfg['auth']=='client_secret_basic':
  pair=urllib.parse.quote(cfg['client_id'],safe='')+':'+urllib.parse.quote(cfg['secret'],safe='')
  headers['Authorization']='Basic '+base64.b64encode(pair.encode()).decode()
 else:
  form['client_id']=cfg['client_id']
  if cfg['auth']=='client_secret_post': form['client_secret']=cfg['secret']
 status,body=_json('POST',doc['token_endpoint'],urllib.parse.urlencode(form).encode(),headers,what='token answer')
 if status!=200 or not isinstance(body.get('id_token'),str):
  err=str(body.get('error') or f'HTTP {status}')[:80]
  raise OIDCError(f'The provider refused the sign-in code ({err})')
 return body
def auth_time_of(claims):
 """The ID token's auth_time as a float, or None when absent or not a JSON number."""
 at=claims.get('auth_time') if isinstance(claims,dict) else None
 return float(at) if isinstance(at,(int,float)) and not isinstance(at,bool) else None
def fresh_until(claims,window=FRESH_AUTH_MAX):
 """When a sign-in from these claims stops being fresh (0.0 when auth_time is absent, from the future or older than window)."""
 at=auth_time_of(claims); now=time.time()
 if at is None or at>now+SKEW or now-at>window: return 0.0
 return min(now,at)+window
def verify(cfg,doc,id_token,nonce,max_age=None):
 """The ID token's claims once its signature, issuer, audience, times and nonce check out. When max_age is set (step-up), auth_time must be present and recent."""
 try: head=jwt.get_unverified_header(id_token)
 except jwt.PyJWTError: raise OIDCError('The provider sent an ID token the hub cannot read') from None
 alg=head.get('alg'); kid=head.get('kid')
 if alg not in ALGORITHMS: raise OIDCError(f'The ID token is signed with {str(alg)[:20]}, which the hub does not accept')
 key=_pick(_keys(doc),kid,alg) or _pick(_keys(doc,True),kid,alg)   # a key the hub has not seen: the provider may have rotated its keys
 if key is None: raise OIDCError('The ID token was signed by a key the provider does not publish')
 try:
  claims=jwt.decode(id_token,key,algorithms=[alg],audience=cfg['client_id'],issuer=cfg['issuer'],leeway=SKEW,options={'require':['exp','iat','iss','aud','sub']})
 except jwt.PyJWTError as e: raise OIDCError(f'The ID token did not check out ({type(e).__name__})') from None
 aud=claims.get('aud')
 if isinstance(aud,list) and len(aud)>1 and claims.get('azp')!=cfg['client_id']: raise OIDCError('The ID token was issued to another app (azp)')
 if 'azp' in claims and claims['azp']!=cfg['client_id']: raise OIDCError('The ID token was issued to another app (azp)')
 if not isinstance(claims.get('nonce'),str) or claims['nonce']!=nonce: raise OIDCError('The ID token does not belong to this sign-in (nonce)')
 now=time.time()
 if claims.get('iat',0)>now+SKEW: raise OIDCError('The ID token is from the future')
 if max_age is not None:
  at=auth_time_of(claims)
  if at is None: raise OIDCError('The sign-in provider did not report when you signed in (auth_time)')
  if at>now+SKEW: raise OIDCError('The ID token authentication time is from the future')
  if now-at>max_age: raise OIDCError('The sign-in at the provider is not recent enough; confirm it is you again')
 return claims
def _values(*claims):
 out=set()
 for v in claims: out|={x for x in (v if isinstance(v,list) else [v]) if isinstance(x,str)}
 return out
def strong_enough(cfg,claims):
 """1.282.0: raise OIDCError when the owner asks for a kind of sign-in at the provider and the ID token does not show it. acr: the level the
 provider says the sign-in reached (Entra: acrs, the authentication contexts); amr: how the person proved it (RFC 8176)."""
 for name,wanted,got in (('acr',cfg.get('require_acr'),_values(claims.get('acr'),claims.get('acrs'))),('amr',cfg.get('require_amr'),_values(claims.get('amr')))):
  if wanted and not got&set(wanted):
   raise OIDCError(f"This hub asks for a stronger sign-in at {cfg['name']}: use a passkey, a security key or a smart card there ({name} was {', '.join(sorted(got))[:80] or 'not sent'})")
def _pick(keys,kid,alg):
 kty='EC' if alg.startswith('ES') else 'RSA'
 fits=[k for k in keys if k.get('kty')==kty and k.get('use','sig')=='sig' and (not kid or k.get('kid')==kid) and k.get('alg') in (None,alg)]
 if not kid and len(fits)!=1: return None
 for k in fits:
  try: return jwt.PyJWK(k,alg).key
  except (jwt.PyJWTError,ValueError,TypeError): continue
 return None
def userinfo(doc,access_token,sub):
 """Extra claims from the userinfo endpoint (some providers put groups only there). Ignored unless it names the same subject."""
 end=doc.get('userinfo_endpoint')
 if not end or not isinstance(access_token,str) or not access_token: return {}
 try: status,body=_json('GET',end,headers={'Authorization':'Bearer '+access_token},what='user information')
 except OIDCError: return {}
 return body if status==200 and body.get('sub')==sub else {}
def claims_for(cfg,code,verifier,nonce,redirect_uri,max_age=None):
 """The whole callback: exchange the code, check the ID token, add userinfo when the groups claim is missing. Returns the claims."""
 doc=discover(cfg['issuer'])
 tokens=exchange(cfg,doc,code,verifier,redirect_uri)
 claims=verify(cfg,doc,tokens['id_token'],nonce,max_age=max_age)
 strong_enough(cfg,claims)   # before anything is made, linked or approved
 if cfg.get('groups_claim') and cfg['groups_claim'] not in claims:
  extra=userinfo(doc,tokens.get('access_token'),claims['sub'])
  if cfg['groups_claim'] in extra: claims=dict(claims,**{cfg['groups_claim']:extra[cfg['groups_claim']]})
 return claims
def check(cfg):
 """For the owner's Check button: fetch the discovery document and key set fresh and say what was found."""
 doc=discover(cfg['issuer'],fresh=True)
 keys=_keys(doc,fresh=True)
 return dict(ok=True,issuer=doc['issuer'],authorization_endpoint=doc['authorization_endpoint'],token_endpoint=doc['token_endpoint'],
  userinfo=bool(doc.get('userinfo_endpoint')),keys=len(keys),scopes_supported=[s for s in doc.get('scopes_supported') or [] if isinstance(s,str)][:30],
  claims_supported=[s for s in doc.get('claims_supported') or [] if isinstance(s,str)][:60],
  groups_listed=cfg.get('groups_claim','') in (doc.get('claims_supported') or []))
