"""HTTP side of device sign-in (hubweb/device_signin.py): two public endpoints under /oauth/device/, called by client/aihub.py setup, never by a
browser page (oauth_web._json refuses another site's Origin). Both take and return JSON. Approving is a portal operation (device_code_approve),
so it needs a signed-in session; nothing here can approve anything. Mounted by server.py next to oauth_web's routes."""
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route
from hubweb import device_signin, oauth_web, oauth_store as o
async def code(request):
 """POST {info, fingerprint} -> {device_code, user_code, verification_uri, expires_in, interval}."""
 try:
  data=await oauth_web._json(request)
  out=await run_in_threadpool(device_signin.request_code,data.get('info'),data.get('fingerprint'),oauth_web._ip(request))
  return JSONResponse(out,headers=oauth_web.NOSTORE)
 except o.OAuthError as e: return oauth_web._err(e)
async def token(request):
 """POST {device_code, fingerprint} -> an RFC 8628 error until the code is approved, then {access_token, device_id, label, mode} once."""
 try:
  data=await oauth_web._json(request)
  return JSONResponse(await run_in_threadpool(device_signin.poll,data.get('device_code'),data.get('fingerprint')),headers=oauth_web.NOSTORE)
 except o.OAuthError as e: return oauth_web._err(e)
ROUTES=[Route('/oauth/device/code',code,methods=['POST']),Route('/oauth/device/token',token,methods=['POST'])]
