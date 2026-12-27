"""The files of a plugin's screens (hub 1.310.0; docs/plugin-threat-model.md; hubstore/plugin_app.py): GET /oauth/plugin/<token>/<path>.

A plugin's code is somebody else's, so what is served here must never act as the hub or as the person looking at it:
- Every answer carries "Content-Security-Policy: sandbox" without allow-same-origin, and the hub's page shows it in a frame that says the same. A
  browser gives such a page an origin of its own that equals nothing: it reads none of the hub's cookies, storage, pages or answers. The hub's session
  cookie is SameSite=Strict besides, and the Guard refuses every change without the hub's own Origin (server.py); this page's Origin is "null".
- The same header lets it load and call its own files and the sites an owner approved by name, nothing else: not the hub, not another plugin, no
  frame, no form. WebRTC is the gap: no browser lets a page's rules forbid it (docs/plugin-threat-model.md, What remains).
- The address names a plugin that is on, by a token that is good for a day or two (hubstore/plugin_app.pa_token). It opens the plugin's files: no
  data, no session. Under /oauth/ because every proxy the hub ships or documents already passes that on as it is.
- A page is shown inside the hub alone: opened by itself, the address answers that there is nothing here."""
import re
from pathlib import Path
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response
from starlette.routing import Route
from hubstore import plugin_app as pa
from hubweb import audit_web
from hubweb.oauth_store import ORIGIN, PREFIX

AT='/oauth/plugin/'
_STATIC=Path(__file__).resolve().parent.parent/'static'
HUBS={'_hub/aihub.js':'plugin-sdk.js','_hub/aihub.css':'plugin-ui.css'}   # the hub's own two files, the same for every plugin
HEADERS={'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Robots-Tag':'noindex, nofollow, noarchive','Cross-Origin-Opener-Policy':'same-origin','X-DNS-Prefetch-Control':'off',
 'Permissions-Policy':'camera=(), microphone=(), geolocation=(), payment=(), usb=(), publickey-credentials-get=(), display-capture=(), clipboard-read=(), clipboard-write=()'}
def is_plugin(path): return path.startswith(AT)
def plugin_csp(base,sites):
 """base: the address the plugin's files lie under (it ends in /), or a few with a space between."""
 return (f"sandbox allow-scripts allow-forms; default-src 'none'; script-src {base} blob: 'wasm-unsafe-eval'; style-src {base} blob: 'unsafe-inline'; img-src {base} blob: data:; font-src {base} blob: data:; "
  f"media-src {base} blob: data:; worker-src {base} blob:; connect-src {base} blob: data:{''.join(' https://'+s for s in sites)}; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'; "
  "frame-ancestors 'self'")
def _bases(request,token):
 """Where the plugin's files lie, for the policy ('self' names nothing in a page without an origin): under the hub's public address, and under the one this browser
 used when that is another, on the home network say. http there covers https too. Few and short: a proxy may refuse an answer with long headers."""
 at=f'{AT}{token}/'; out=f'{ORIGIN}{PREFIX}{at}'; host=request.headers.get('host','')
 if not re.fullmatch(r'[A-Za-z0-9.-]{1,120}(:\d{1,5})?|\[[0-9A-Fa-f:]{2,45}\](:\d{1,5})?',host) or ORIGIN=='https://'+host: return out
 return ' '.join(dict.fromkeys((out,f'http://{host}{at}',f'http://{host}{PREFIX}{at}')))
_SCRIPT=re.compile(rb'<script(?=[\s>/])(?![^>]*\bdata-cfasync\b)',re.I)
def _as_written(page):
 """A page as its scripts need it when Cloudflare stands in front (hub 1.336.1). Its Rocket Loader changes every <script> into something its own loader starts, and that
 loader is not among what this page may load, so nothing of the screen would ever run. Cloudflare leaves a script alone that says this, before its src."""
 return _SCRIPT.sub(b'<script data-cfasync="false"',page)
CLOSED="sandbox; default-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
def _cors(request,r):
 if request.headers.get('origin')=='null': r.headers['Access-Control-Allow-Origin']='null'; r.headers['Vary']='Origin'   # its modules, fonts and calls carry Origin: null; no other site may read them
 return r
def _gone(request): return _cors(request,Response('Nothing here. A plugin\'s screen opens inside the hub.',status_code=404,media_type='text/plain; charset=utf-8',headers={**HEADERS,'Cache-Control':'no-store','Content-Security-Policy':CLOSED}))
async def plugin_file(request):
 token=request.path_params['token']; path=request.path_params['path']; call=audit_web.of(request.scope)
 opened=await run_in_threadpool(pa.pa_opened,token)
 if not opened:
  audit_web.note(request,'plugin_address','Plugin screen',kind='sign-in'); audit_web.refuse(request,'Unknown or ended address of a plugin'); return _gone(request)
 if call: call.handled=True; call.throttle=False
 page=path.lower().endswith('.html')
 dest=request.headers.get('sec-fetch-dest','')
 asks=dest=='empty' and request.headers.get('sec-fetch-site')=='same-origin'   # the hub's own page, which reads this one when it did not start, to say why (static/js/plugin-host.js)
 if dest=='document' or page and dest not in ('','iframe') and not asks: return _gone(request)   # nothing of it by itself, a picture that holds scripts neither: a page of its own would look as if the hub said it
 if path in HUBS: data=await run_in_threadpool((_STATIC/HUBS[path]).read_bytes)
 else: data=await run_in_threadpool(pa.pa_file,opened,path)
 if data is None: return _gone(request)
 if page: data=_as_written(data)
 return _cors(request,Response(data,headers={**HEADERS,'Content-Type':pa.pa_type(path) or 'application/octet-stream','Content-Security-Policy':CLOSED+"; style-src 'unsafe-inline'; img-src data:" if path.lower().endswith('.svg') else plugin_csp(_bases(request,token),opened['sites']),
  'Cache-Control':'no-store, no-transform' if page or path in HUBS else 'private, max-age=43200'}))   # a page holds the rules of the moment; the rest changes its address with its content
ROUTES=[Route(AT+'{token:str}/{path:path}',plugin_file,methods=['GET'])]
