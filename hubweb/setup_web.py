"""HTTP side of first-run setup (hubweb/first_run.py): the page, its script and one POST endpoint per step. Public paths under /oauth/, like the sign-in
pages, because nobody can sign in yet; every step needs the setup code. Mounted by server.py next to oauth_web's routes."""
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from hubweb import audit_web, first_run, login_creds, oauth_web, setup_page, oauth_store as o
def _answer(error,text,status): return JSONResponse(dict(error=error,error_description=text),status_code=status,headers=oauth_web.NOSTORE)
async def page(request): return oauth_web._page(setup_page.page(await run_in_threadpool(first_run.is_open)))
async def script(request): return Response(setup_page.JS,media_type='text/javascript',headers={'Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'})
async def step(request):
 try:
  audit_web.note(request,'first_run_setup',str(request.path_params['step'])[:40])   # every step needs the setup code; a wrong code is a refusal
  data=await oauth_web._json(request); args={k:v for k,v in data.items() if k!='code'}
  return JSONResponse(await run_in_threadpool(first_run.run,request.path_params['step'],data.get('code'),oauth_web._ip(request),args),headers=oauth_web.NOSTORE)
 except login_creds.Locked as e: return _answer('locked',f'Too many wrong tries. Try again in {e.args[0]} seconds.',429)
 except PermissionError as e: return _answer('access_denied',str(e),403)
 except o.OAuthError as e: return oauth_web._err(e)
 except TypeError: return _answer('invalid_request','Invalid request',400)   # missing or unexpected fields
 except ValueError as e: return _answer('invalid_request',str(e),400)
ROUTES=[Route('/oauth/setup',page,methods=['GET']),Route('/oauth/setup/app.js',script,methods=['GET']),Route('/oauth/setup/{step}',step,methods=['POST'])]
