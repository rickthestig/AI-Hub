"""The hosted service's own web front (docs/hosted-hub.md, Running it): the sign-up pages, the operator API and page, and the test billing
webhook. It listens on 127.0.0.1 unless the owner makes it public (config.bind). Each team's hub runs separately on its own port."""
import asyncio, contextlib, hmac, json, os, secrets
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route
from hosted import billing, config, mailer, pages, plans, registry, signup, teams, usage

NAME=os.environ.get('AI_HOSTED_NAME','AI Hub for teams')[:60]
MAX_BODY=64*1024
HEADERS={'Content-Security-Policy':"default-src 'self'; style-src 'unsafe-inline' 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
         'X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Cache-Control':'no-store'}

def operator_token():
 """The operator token: made once (0600) in the data folder. Only its hash is compared."""
 p=config.operator_token_file()
 if not p.exists():
  p.parent.mkdir(parents=True,exist_ok=True); p.write_text(secrets.token_urlsafe(32)); p.chmod(0o600)
 return p.read_text().strip()
def rotate_operator_token():
 p=config.operator_token_file(); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(secrets.token_urlsafe(32)); p.chmod(0o600)
 return p.read_text().strip()
def _is_operator(request):
 got=request.headers.get('authorization','')
 if not got.startswith('Bearer '): return False
 return hmac.compare_digest(registry.sha(got[7:].strip()),registry.sha(operator_token()))
def _ip(request):
 if config.trust_proxy():
  fwd=request.headers.get('x-forwarded-for','').split(',')[0].strip()
  if fwd: return fwd[:64]
 return request.client.host if request.client else ''
def _html(text,status=200): return HTMLResponse(text,status,headers=HEADERS)
def _json(data,status=200): return JSONResponse(data,status,headers=HEADERS)
async def _body(request):
 raw=await request.body()
 if len(raw)>MAX_BODY: raise ValueError('Too large')
 return raw
async def _form(request):
 from urllib.parse import parse_qs
 raw=await _body(request)
 return {k:v[0] for k,v in parse_qs(raw.decode('utf-8','replace')).items()}

# ---- public pages ----------------------------------------------------------------------------------------------------------------------------
async def home(request):
 with registry.connect() as c: m=signup.mode(c)
 return _html(pages.closed(NAME) if m=='closed' else pages.form(NAME,m))
async def signup_post(request):
 try: f=await _form(request)
 except ValueError: return _html(pages.message(NAME,'That was too large.',True),413)
 def run():
  with registry.connect() as c:
   m=signup.mode(c)
   if m=='closed': return 403,pages.closed(NAME)
   try: return 200,pages.message(NAME,signup.start(c,f.get('email'),f.get('team_name'),f.get('slug'),_ip(request),f.get('invite','')))
   except PermissionError as e: return 429 if 'Too many' in str(e) else 403,pages.form(NAME,m,str(e),f)
   except ValueError as e: return 400,pages.form(NAME,m,str(e),f)
 status,text=await run_in_threadpool(run)
 return _html(text,status)
async def check_get(request):
 t=request.query_params.get('t','')
 with registry.connect() as c: info=signup.peek(c,t)
 return _html(pages.check(NAME,t,info),200 if info else 404)
async def check_post(request):
 try: f=await _form(request)
 except ValueError: return _html(pages.message(NAME,'That was too large.',True),413)
 def run():
  with registry.connect() as c:
   try:
    state,code=signup.confirm(c,f.get('t',''),_ip(request))
    return 200,pages.made(NAME,code,state=='waiting')
   except PermissionError as e: return 429,pages.message(NAME,str(e),True)
   except (ValueError,RuntimeError) as e: return 400,pages.message(NAME,str(e),True)
 status,text=await run_in_threadpool(run)
 return _html(text,status)
async def health(request): return _json({'ok':True})
async def operator_page(request): return _html(pages.OPERATOR)
async def operator_js(request): return Response(pages.OPERATOR_JS,media_type='text/javascript',headers=HEADERS)

# ---- operator API ----------------------------------------------------------------------------------------------------------------------------
def _settings(c):
 return dict(signup_mode=signup.mode(c),signup_approval=signup.needs_approval(c),max_teams=teams.max_teams(c),billing=config.billing(),
             provisioner=config.provisioner(),team_domain=config.team_domain() or None,plans=plans.all_plans(c))
def _operator_call(path,method,data):
 """One operator action. Returns (status, answer)."""
 actor='operator'; parts=[p for p in path.split('/') if p]
 with registry.connect() as c:
  if parts==['settings']:
   if method=='POST':
    if 'signup_mode' in data or 'signup_approval' in data:
     signup.set_mode(c,data.get('signup_mode',signup.mode(c)),actor,data.get('signup_approval'))
    if 'max_teams' in data:
     v=data['max_teams']; registry.setting_set(c,'max_teams',None if v in (None,'') else max(0,int(v))); registry.audit(c,actor,'max_teams','service',{'value':v})
   return 200,_settings(c)
  if parts==['teams'] and method=='GET': return 200,{'teams':teams.listing(c)}
  if parts==['teams'] and method=='POST':
   t,code=teams.create(c,data.get('name'),data.get('slug'),data.get('owner_email'),actor,data.get('plan') or None,start=bool(data.get('start',True)))
   return 201,{'team':teams.public(t),'setup_code':code}
  if len(parts)==3 and parts[0]=='teams' and method=='POST':
   ref,act=parts[1],parts[2]
   if act=='start': return 200,{'note':teams.start(c,ref,actor)}
   if act=='plan': return 200,{'team':teams.public(teams.change_plan(c,ref,data.get('plan'),actor))}
   if act=='limits': return 200,{'limits':teams.set_limits(c,ref,data.get('limits') or {},actor)}
   if act=='suspend': return 200,{'team':teams.public(teams.suspend(c,ref,data.get('reason',''),actor))}
   if act=='resume': return 200,{'team':teams.public(teams.resume(c,ref,actor))}
   if act=='close': return 200,{'team':teams.public(teams.close(c,ref,actor))}
   if act=='purge': return 200,{'purged':teams.purge(c,ref,data.get('confirm_slug'),actor)}
   if act=='invoice': t=teams.get(c,ref); return 200,billing.provider().invoice_preview(c,t,plans.get(c,t['plan']))
   if act=='refresh': t=teams.get(c,ref); u,_l=usage.refresh(c,t); return 200,{'usage':u}
  if parts==['signups'] and method=='GET': return 200,{'waiting':signup.waiting(c)}
  if len(parts)==3 and parts[0]=='signups' and method=='POST':
   if parts[2]=='approve': return 200,{'team':teams.public(signup.approve(c,parts[1],actor))}
   if parts[2]=='decline': return 200,{'declined':signup.decline(c,parts[1],actor)}
  if parts==['invites'] and method=='POST':
   return 201,{'code':signup.make_invite(c,actor,data.get('note',''),data.get('plan',''),data.get('uses',1),data.get('days',14))}
  if parts==['plans'] and method=='POST':
   return 200,{'plan':plans.set_plan(c,data.get('id'),data.get('name',''),data.get('price_cents',0),data.get('limits') or {},actor,
                                    data.get('currency','usd'),data.get('interval','month'),data.get('trial_days',0))}
 if parts==['outbox'] and method=='GET': return 200,{'outbox':mailer.recent()}
 if parts==['audit'] and method=='GET': return 200,{'audit':registry.audit_list()}
 if parts==['billing'] and method=='GET': return 200,{'events':billing.events()}
 if parts==['refresh'] and method=='POST': return 200,{'teams':usage.refresh_all(record=True)}
 return 404,{'error':'No such operator call'}
async def operator_api(request):
 if not _is_operator(request): return _json({'error':'Operator token needed'},401)
 data={}
 if request.method=='POST':
  try: raw=await _body(request); data=json.loads(raw or b'{}')
  except ValueError: return _json({'error':'The body must be JSON, at most 64 KB'},400)
  if not isinstance(data,dict): return _json({'error':'The body must be a JSON object'},400)
 try: status,answer=await run_in_threadpool(_operator_call,request.path_params['path'],request.method,data)
 except LookupError as e: return _json({'error':str(e)},404)
 except (ValueError,PermissionError,RuntimeError,TypeError) as e: return _json({'error':str(e)},400)
 return _json(answer,status)
async def test_webhook(request):
 if config.billing()!='test': return _json({'error':'Test billing is off'},404)
 try: raw=await _body(request)
 except ValueError: return _json({'error':'Too large'},413)
 def run():
  with registry.connect() as c: return billing.provider().webhook(c,raw,request.headers.get('x-test-signature',''))
 try: return _json(await run_in_threadpool(run))
 except PermissionError as e: return _json({'error':str(e)},401)
 except ValueError as e: return _json({'error':str(e)},400)

@contextlib.asynccontextmanager
async def lifespan(app):
 async def loop():
  while True:
   await asyncio.sleep(int(os.environ.get('AI_HOSTED_REFRESH_SECONDS','300')))
   with contextlib.suppress(Exception): await run_in_threadpool(usage.refresh_all,True)
 task=asyncio.create_task(loop())
 try: yield
 finally: task.cancel()
def make_app():
 if not config.on(): raise RuntimeError('Hosted mode is off: set AI_HOSTED=1 to run the hosted service')
 config.billing(); config.provisioner(); operator_token()
 return Starlette(routes=[Route('/',home),Route('/signup',signup_post,methods=['POST']),Route('/signup/check',check_get),
                          Route('/signup/check',check_post,methods=['POST']),Route('/healthz',health),Route('/operator',operator_page),
                          Route('/operator.js',operator_js),Route('/api/{path:path}',operator_api,methods=['GET','POST']),
                          Route('/billing/test-webhook',test_webhook,methods=['POST'])],lifespan=lifespan)
