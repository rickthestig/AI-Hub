"""The pages of an opened preview (hub 1.246.0; docs/open-previews.md; who may: hubstore/preview_open.py, the way to the computer: hubweb/preview_relay.py).

What is shown is code nobody has reviewed yet, so it must never act as the hub or as the person looking at it. Two ways, and why each holds:

1. On the hub's own address: /oauth/preview/<token>/..., shown in a frame of static/preview.html. (Under /oauth/ because every proxy the hub
   ships or documents already passes that on without its own sign-in, without the hub's token and without page rules of its own.)
   - Every answer, whatever it is, carries "Content-Security-Policy: sandbox" without allow-same-origin (PAGE_CSP), and the frame says the same.
     A browser gives such a page an origin of its own that equals nothing: it cannot read the hub's cookies, storage, pages or answers, and no
     service worker can be set up. The hub's session cookie is SameSite=Strict and is not sent with anything such a page asks for.
   - The same header lets it load, call, send forms to and frame its own path alone, so a request to the hub's API does not even leave. If one did,
     the Guard refuses every change without the X-AI-Request header and the hub's own Origin (server.py), and this page's Origin is "null".
   - The token was made for one signed-in person's press, is looked at again every few seconds, and is never stored. The address bar shows the hub's
     page and not the token; opened by itself, the address sends the person there, where they sign in (_alone).
2. On an address of its own, for an app that needs its own cookies, storage or root path: a random name under a host the owner set up in the proxy.
   Another site than the hub's (hubstore/preview_open._host refuses one that shares cookies with it), so the browser keeps the two apart by itself.
   Each opening has its own name, so nothing one preview leaves behind reaches the next. The person comes in with a ticket that works once, traded for a
   cookie that only the hub can read.

In both, only a short list of the app's own headers reaches the browser: one from the app could otherwise set a cookie for the hub, steer the proxy
(X-Accel-Redirect) or change rules for the whole address (Alt-Svc, NEL, Clear-Site-Data). Only a short list of the browser's reaches the app: never the
hub's cookie, its token, the referring page or the person's address."""
import asyncio, html, json, re, urllib.parse
from pathlib import Path
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route, WebSocketRoute
import store
from hubweb import audit_web, preview_relay as relay
from hubweb.bodies import read_body
from hubweb.oauth_store import ORIGIN, PREFIX
from hubweb.preview_relay import AT, OWN

COOKIE='__Host-aihub_preview'
METHODS=['GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS']
SHORT=16<<10; HEADERS_MAX=64<<10   # an answer that goes out at once and is forgotten, and the headers of one
REWRITE_MAX=2<<20; PIECE=32<<10   # the longest page, style sheet or script whose addresses are changed, and how much of it at a time (_pieces)
CLOSED_CSP="default-src 'none'; style-src 'unsafe-inline'; sandbox; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
FIXED={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Robots-Tag':'noindex, nofollow, noarchive','Cross-Origin-Opener-Policy':'same-origin',
 'Permissions-Policy':'camera=(), microphone=(), geolocation=(), payment=(), usb=(), publickey-credentials-get=(), display-capture=()'}
TO_APP=frozenset({'accept','accept-language','content-type','range','x-requested-with','x-csrf-token','x-csrftoken','x-xsrf-token','x-http-method-override','cache-control','last-event-id','rsc','next-action','next-router-state-tree'})
FROM_APP=frozenset({'content-type','content-language','content-disposition','content-range','accept-ranges','x-total-count','retry-after'})
WORDS=dict(closed=('This preview is closed','Its time was up, someone closed it, or the hub was restarted. Open it again from its task.',404),
 busy=('Too much at once','This preview is answering many requests already. Try again in a moment.',503),
 away=('The computer does not answer','The computer that runs this preview has not answered. It may be off, asleep or offline. This page works again when it is back.',503),
 off=('Turned off on that computer','The computer that runs this preview does not pass previews on any more.',503),
 slow=('The app takes too long','The app did not answer in time. It may still be starting. Try again in a moment.',504),
 stopped=('The app has stopped','The computer is there, but nothing answers in the preview. Its container may have stopped: look at the task, or start the preview again.',502),
 lost=('No answer came','The computer took this request, but its answer stopped or never came. Its connection may have dropped, or the app may be very slow. Try again in a moment.',504),
 upload=('The upload took too long','What you sent did not arrive here in time. Try again on a better connection, or open the preview on its own computer for it.',408),
 broken=('The app sent something unreadable','The app answered in a way that could not be passed on.',502),
 large=('Too large to pass on','This file or request is larger than a preview on another device can carry. Open the preview on its own computer for it.',413),
 live=('A live connection','This app wants to keep a connection open both ways (a WebSocket). A preview on another device cannot do that. Open it on its own computer for that part.',501))

# ---- what every answer carries ----
def page_csp(base,outside,own):
 """base: the address everything of the page lies under (it ends in /). outside: also scripts, styles and pictures from other sites, when the person
 allowed it; calls, forms and frames never."""
 src="'self'" if own else base; ws=src if own else 'ws'+base[4:]
 return (f"sandbox allow-scripts allow-forms allow-modals{' allow-same-origin' if own else ''}; default-src {src} data: blob: 'unsafe-inline' 'unsafe-eval'{' https:' if outside else ''}; "
  f"connect-src {src} {ws} data: blob:; frame-src {src} data: blob:; worker-src {src} blob:; object-src 'none'; form-action {src}; base-uri {src}; frame-ancestors 'self'; webrtc 'block'")
def _plain(kind,wants_page,more=None):
 title,text,status=WORDS.get(kind,WORDS['broken'])
 body=(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{html.escape(title)}</title>'
  '<style>body{font:16px/1.5 system-ui,sans-serif;max-width:34rem;margin:12vh auto;padding:0 1.2rem}</style></head>'
  f'<body><h1>{html.escape(title)}</h1><p>{html.escape(text)}</p>{more or ""}</body></html>') if wants_page else title+'. '+text
 return Response(body,status_code=status,media_type='text/html; charset=utf-8' if wants_page else 'text/plain; charset=utf-8',headers={**FIXED,'Content-Security-Policy':CLOSED_CSP,'X-Preview':kind})
def _page_wanted(request): return request.headers.get('sec-fetch-dest','') in ('document','iframe','frame') or (not request.headers.get('sec-fetch-dest') and 'text/html' in request.headers.get('accept',''))
def _cors(request,response):
 """A sandboxed page's own calls carry Origin: null, and its scripts of type module do too: they may read what lies under their own address, which
 nobody else knows. No other origin may."""
 if request.headers.get('origin')=='null': response.headers['Access-Control-Allow-Origin']='null'; response.headers['Access-Control-Allow-Credentials']='true'; response.headers['Vary']='Origin'
 return response

# ---- making a page work under an address that is not the root ----
# What is read here may be written to be slow to read, and it is read on the one loop everything of the hub runs on. So no pattern may look at the same
# text twice (one optional part between two runs of spaces, or a run up to a sign that never comes, does), and a page is read a piece at a time (_pieces).
_ATTR=re.compile(rb'''(\s(?:src|href|action|formaction|poster|data-src)\s*=\s*["']?)/(?!/)''',re.I)
_SRCSET=re.compile(rb'''(\s(?:srcset|imagesrcset)\s*=\s*)(?:"([^"]*)"|'([^']*)')''',re.I)
_URL=re.compile(rb'''(\burl\(\s*["']?)/(?!/)''',re.I)
_IMPORT=re.compile(rb'''((?:\bfrom|\bimport)\s*(?:\(\s*)?["'])/(?!/)''')
_CSS_IMPORT=re.compile(rb'''(@import\s+["'])/(?!/)''',re.I)
_HEAD=re.compile(rb'<head(?:\s[^<>]*)?>',re.I); _HTML=re.compile(rb'<html(?:\s[^<>]*)?>',re.I); _DOCTYPE=re.compile(rb'\s*<!doctype[^>]*>',re.I)
def rewritten(data,kind,base,port,cookies='',first=True):
 """An app's page, style sheet or script with its root addresses (/x) put under base (no / at its end). Works on bytes: every pattern is plain ASCII, so
 any text encoding that keeps ASCII as it is comes through unharmed. first: the start of a page, which gets the helper script."""
 b=next((bytes([n]) for n in (*range(1,9),*range(14,32),0) if n not in data),None)   # stands for the base until the end: a text full of addresses would grow a hundredfold between two patterns
 if b is None: return data   # every control character there is: no text
 for own in (b'http://127.0.0.1:%d'%port,b'http://localhost:%d'%port):   # the address the app believes it has: a root address like the others
  if own in data: data=re.sub(rb'''(=\s*["']?)'''+re.escape(own)+rb'''(?=["'\s>?#])''',rb'\1/',data).replace(own,b'')
 to=lambda m: m[1]+b+b'/'; done=lambda text: text.replace(b,base.encode())
 if kind=='script': return done(_IMPORT.sub(to,data))
 data=_URL.sub(to,data)
 if kind=='style': return done(_CSS_IMPORT.sub(to,data))
 data=_ATTR.sub(to,data)
 def srcset(m):
  v=m[2] if m[2] is not None else m[3]; q=b'"' if m[2] is not None else b"'"
  return m[1]+q+b','.join((lambda t: x[:len(x)-len(t)]+(b+t if t.startswith(b'/') and not t.startswith(b'//') else t))(x.lstrip()) for x in v.split(b','))+q
 data=_SRCSET.sub(srcset,data); data=_IMPORT.sub(to,data)
 if not first: return done(data)
 tag=b'<script src="'+base.encode()+OWN.encode()+b'shim.js" data-cookies="'+html.escape(cookies,quote=True).encode()+b'"></script>'
 m=_HEAD.search(data) or _HTML.search(data) or _DOCTYPE.match(data); at=m.end() if m else 0
 return done(data[:at])+tag+done(data[at:])
def _pieces(data):
 """A text in pieces of at most PIECE bytes, cut where none of the patterns above can lie across: before a tag, else at the end of a statement."""
 out=[]; at=0
 while len(data)-at>PIECE:
  low,end=at+PIECE//2,at+PIECE; cut=data.rfind(b'<',low,end)
  if cut<0: cut=max(data.rfind(x,low,end) for x in (b';',b'}',b'\n'))
  if cut<0: cut=end
  out.append(data[at:cut]); at=cut
 return out+[data[at:]]
async def _reworked(pieces,kind,base,port,cookies):
 """rewritten() piece by piece; whatever else the hub has to do gets its turn between two of them, whichever pages they are of."""
 for i,piece in enumerate(pieces): await relay.turn(); yield rewritten(piece,kind,base,port,cookies,not i)
def _kind(media):
 m=media.split(';')[0].strip().lower()
 return 'page' if m in ('text/html','application/xhtml+xml') else 'style' if m=='text/css' else 'script' if m in ('text/javascript','application/javascript','application/x-javascript') else ''
def _location(value,base,port,path):
 """Where a redirect of the app leads, under base ('' for one to another site, which is not followed)."""
 try:
  u=urllib.parse.urlsplit(urllib.parse.urljoin(f'http://127.0.0.1:{port}{path}',value))
  if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost') or u.port!=port: return ''
 except ValueError: return ''   # a port that is none, too
 return base+_inside(u.path)+('?'+u.query if u.query else '')+('#'+u.fragment if u.fragment else '')

def _inside(path):
 """A path with its dots worked out as a browser would (\\ is /, %2e a dot), so that it can neither climb out of the preview nor start with //, which
 names another site."""
 out=[]
 for part in path.replace('\\','/').split('/')[1:]:
  dots=part.lower().replace('%2e','.')
  if dots=='..': out=out[:-1]
  if dots in ('.','..'): last=''
  else: out.append(part); last=None
 return '/'+('/'.join(out)+('/' if out and last=='' else '')).lstrip('/') if out else '/'

# ---- one request ----
_SEEN=''.join(map(chr,range(33,127)))   # a query goes on as it came, but for spaces and what no request line may hold
class Passed(StreamingResponse):
 """An answer on its way to the browser: it counts as one until the browser has it, and is broken off when nobody reads it (preview_relay.sending).
 However it ends, the computer is told."""
 def __init__(self,a,*args,stream=False,held=None,**kw): super().__init__(*args,**kw); self.a=a; self.stream=stream; self.held=held if held is not None else []
 async def __call__(self,scope,receive,send):
  try: await super().__call__(scope,receive,relay.sending(self.a,send,self.stream))
  except relay.Cut: pass   # the server closes a connection whose answer has no end
  finally: relay.done(self.a); self.held.clear(); await self.body_iterator.aclose()   # now: what an error's own trail still names would lie here until Python tidies up
async def _whole(held): yield held[0]
def _raw_path(scope,skip):
 """The path as it was asked for (percent signs kept), without its first `skip` parts, and the query."""
 raw=(scope.get('raw_path') or scope['path'].encode()).split(b'?')[0].decode('latin-1'); q=scope.get('query_string',b'').decode('latin-1')
 rest='/'+'/'.join(raw.lstrip('/').split('/')[skip:])
 return urllib.parse.quote(rest,safe="/%:@!$&'()*+,;=-._~")+('?'+urllib.parse.quote(q,safe=_SEEN) if q else '')
def _for_app(request,page,path,own):
 port=page.row['port']; out=[]
 for k,v in request.headers.items():
  if (k in TO_APP or k.startswith('hx-')) and v.isprintable(): out.append([k,v])
 auth=request.headers.get('x-preview-authorization') or request.headers.get('authorization','')   # what the app's own script sets; never the proxy's sign-in, the hub's token or a hub key
 if auth[:7].lower()=='bearer ' and not auth[7:].startswith(('aih_','aia_','shr_')) and not _hub_token(auth[7:]) and auth.isprintable(): out.append(['authorization',auth])
 if request.headers.get('origin'): out.append(['origin',f'http://127.0.0.1:{port}'])   # the app sees the address it listens on, as at home
 jar='; '.join(x for x in (p.strip() for p in request.headers.get('cookie','').split(';')) if x and not x.lower().startswith(('__host-aihub','__secure-aihub'))) if own else relay.jar_get(page,path)
 if jar: out.append(['cookie',jar])
 return out
def _hub_token(v):
 import secrets, server
 return secrets.compare_digest(v.encode(),server.WEB_TOKEN.encode())
async def serve(request,page,path,base,own):
 """Pass one request on and give its answer. base: '' on its own address, else the path everything lies under (no / at its end)."""
 row=page.row; wants=_page_wanted(request); full=(ORIGIN if not own else '')+base+'/'
 if request.headers.get('service-worker')=='script': return _plain('broken',False)   # nothing of a preview may stay behind in the browser
 if request.headers.get('upgrade','').lower()=='websocket' or request.headers.get('sec-websocket-key'): relay.note_live(page); return _plain('live',False)
 if request.method=='OPTIONS' and request.headers.get('access-control-request-method'):
  r=Response(status_code=204,headers={**FIXED,'Access-Control-Allow-Methods':', '.join(METHODS),'Access-Control-Allow-Headers':re.sub(r'[^A-Za-z0-9,_ -]','',request.headers.get('access-control-request-headers',''))[:1000],'Access-Control-Max-Age':'600'})
  return _cors(request,r)
 if len(path)>relay.PATH_MAX: return _cors(request,_plain('large',wants))   # the computer would turn it away, and many would lie here until then
 at=path.split('?')[0]
 if at==OWN+'shim.js' and not own: return _cors(request,Response(_shim(),media_type='text/javascript; charset=utf-8',headers={**FIXED,'Content-Security-Policy':page_csp(full,False,own)}))
 declared=request.headers.get('content-length','')
 size=0 if request.method in ('GET','HEAD') else min(int(declared[:12]),relay.BODY_MAX+1) if declared.isdecimal() else relay.BODY_MAX if request.headers.get('transfer-encoding') else 0
 if size>relay.BODY_MAX: return _cors(request,_plain('large',wants))
 room=None
 try:
  body=b''
  if size:
   room=await relay.room(page,size)   # before a byte of it is read
   try:
    async with asyncio.timeout(relay.UPLOAD_TIME): body=await read_body(request,size)
   except TimeoutError: raise relay.Refused('upload') from None
   if body is None: raise relay.Refused('large')
   await relay.claim(room)
  a,head,data,last=await relay.ask(page,dict(preview=row['preview_project'],service=row['service'],port=row['port'],method=request.method,path=path,headers=_for_app(request,page,path,own)),body,room)
 except relay.Refused as e: relay.leave(room); return _cors(request,_plain(e.kind,wants))
 except ClientDisconnect: relay.leave(room); return Response(status_code=400)   # the browser went away: nobody reads this
 except BaseException: relay.leave(room); raise
 try:
  status=head.get('status') if type(head.get('status')) is int and 200<=head['status']<=599 else 502
  got=[(str(k).lower(),str(v)) for k,v in head.get('headers') or [] if isinstance(k,str) and isinstance(v,str)][:100]
  headers={**FIXED,'Content-Security-Policy':page_csp(full,bool(row['outside']),own)}; cookies=[]; media=''; long=0
  for k,v in got:
   long+=len(k)+len(v)
   if not _clean(v) or long>HEADERS_MAX: continue
   if k=='set-cookie':
    if own: cookies.append(v)
    else: relay.jar_set(page,v)
   elif k=='content-type': media=v
   elif k=='location':
    to=_location(v,base,row['port'],path)
    if to: headers['Location']=to
   elif k in FROM_APP or re.fullmatch(r'hx-[a-z0-9-]{1,60}',k): headers[k]=v
  if status in (301,302,303,307,308) and 'Location' not in headers:
   relay.done(a); return _cors(request,_plain('broken',wants,'<p>The app wanted to send you to another site. That is not followed from a preview.</p>'))
  stream=media.split(';')[0].strip().lower()=='text/event-stream'
  if stream: headers['X-Accel-Buffering']='no'   # the proxy passes each event on at once
  pieces=held=None; kind=_kind(media) if not own and status not in (204,304) and request.method!='HEAD' else ''
  if kind:
   data,last=await relay.whole(a,data,last,REWRITE_MAX)
   if last: headers.pop('content-range',None); held=_pieces(data); pieces=_reworked(held,kind,base,row['port'],relay.jar_get(page,'/',True) if kind=='page' else '')
   if last and len(data)<=PIECE: was=len(data); data=b''.join([x async for x in pieces]); pieces=None; relay.keep(a,len(data)-was)   # addresses only: ten times as long
  none=status in (204,304) or request.method=='HEAD'
  if pieces: page.size+=len(data); r=Passed(a,relay.given(a,pieces),held=held,status_code=status,headers=headers)
  elif none or (last and len(data)<=SHORT): page.size+=len(data); relay.done(a); r=Response(b'' if none else data,status_code=status,headers=headers)
  elif last: page.size+=len(data); held=[data]; r=Passed(a,relay.given(a,_whole(held)),held=held,status_code=status,headers={**headers,'Content-Length':str(len(data))})
  else: r=Passed(a,relay.rest(a,data,last,stream),stream=stream,status_code=status,headers=headers)
  if media: r.headers['content-type']=media
  for v in cookies:
   parts=[x.strip() for x in v.split(';')]   # never the hub's names, nor one for every preview's name (Domain)
   if not parts[0].lstrip('= ').lower().startswith(('__host-aihub','__secure-aihub')): r.headers.append('set-cookie','; '.join(x for x in parts if x.partition('=')[0].strip().lower()!='domain'))
  return _cors(request,r)
 except relay.Refused as e: relay.done(a); return _cors(request,_plain(e.kind,wants))
 except BaseException: relay.done(a); raise
def _clean(v): return len(v)<=8000 and all(32<=ord(ch)<256 or ch=='\t' for ch in v)
_SHIM=[None]
def _shim():
 if _SHIM[0] is None: _SHIM[0]=(Path(__file__).resolve().parent.parent/'static'/'preview-shim.js').read_bytes()
 return _SHIM[0]

# ---- way 1: a path on the hub, in the frame of static/preview.html ----
def is_preview(path): return path.startswith(AT)
def _alone(page):
 """The address of a preview opened by itself, outside the hub's page: say where it is. A link that leaked shows nothing."""
 to=f"{PREFIX}/static/preview.html#{page.row['preview']}"
 return _plain('closed',True) if not re.fullmatch(r'pv_[0-9a-f]+',page.row['preview']) else Response(status_code=303,headers={**FIXED,'Location':to,'Content-Security-Policy':CLOSED_CSP})
async def under_path(request):
 call=audit_web.of(request.scope); token=request.path_params.get('token',''); page=relay.TOKENS.get(token)
 if not page or not await relay.holds(page):
  if call and (page or token in relay.ENDED or not _page_wanted(request)): call.handled=True; call.throttle=False   # not a stranger's try
  elif call: audit_web.note(request,'preview_address','Opened preview',kind='sign-in'); audit_web.refuse(request,'Unknown or ended preview address')
  return _cors(request,_plain('closed',_page_wanted(request)))
 if call: call.handled=True; call.throttle=False
 if request.headers.get('sec-fetch-dest')=='document': return _alone(page)
 return await serve(request,page,_raw_path(request.scope,3),f'{PREFIX}{AT}{token}',False)
async def live_path(socket):
 page=relay.TOKENS.get(socket.path_params.get('token',''))
 if page: relay.note_live(page)
 await socket.close(1011)
# ---- the computer's side (its own key alone) ----
def is_line(path): return path.startswith('/api/preview-line/')
def _not_a_computer(request):
 scope=request.scope; key=scope.get('device_id')
 return not key or scope.get('person') or scope.get('agent_key') or scope.get('web_admin') or key.startswith(('oc_','ps_'))
async def line_wait(request):
 """A computer that runs a preview asks for requests to it, and waits here for up to 25 seconds."""
 call=audit_web.of(request.scope)
 if call: call.handled=True
 if _not_a_computer(request): return JSONResponse({'error':'Only a computer\'s own key may do this'},status_code=403)
 device=request.scope['device_id']
 if not await run_in_threadpool(store.po_device,device): return JSONResponse({'requests':[],'again':60},headers={'Cache-Control':'no-store'})
 store.po_called(device)
 import base64
 try: said=json.loads(await read_body(request,4096) or b'{}'); last,who=said.get('got'),said.get('who')
 except (ValueError,AttributeError): last=who=None
 got,batch=await relay.wait(device,last if isinstance(last,str) else '',who if isinstance(who,str) else ''); store.po_called(device)
 if not got: return JSONResponse({'requests':[],'again':5 if relay._STOP or got is None else 0},headers={'Cache-Control':'no-store'})   # None: a newer call took this one's place, or two programs use one key
 what=[(dict(a.what,id=a.id),a.body) for a in got]   # taken here: a request that ends meanwhile lets go of its body
 pack=lambda: json.dumps({'requests':[dict(w,body=base64.b64encode(b).decode() if b else '') for w,b in what],'batch':batch,'again':0},ensure_ascii=False).encode()
 try: packed=await run_in_threadpool(pack) if any(b for _,b in what) else pack()
 finally:
  for a in got: relay.unclaim(a.room)   # the hub's own uploads wait no longer for this one, however long the app takes
 return Response(packed,media_type='application/json',headers={'Cache-Control':'no-store'})
async def line_answer(request):
 """One part of an answer: a line of JSON ({n, last, gz, cut, head}), then the bytes."""
 call=audit_web.of(request.scope)
 if call: call.handled=True
 if _not_a_computer(request): return JSONResponse({'error':'Only a computer\'s own key may do this'},status_code=403)
 raw=await read_body(request,relay.PART_MAX+65536)
 try:
  if raw is None: raise ValueError('too large')
  line,_,data=raw.partition(b'\n'); d=json.loads(line)
  if not isinstance(d,dict) or not isinstance(d.get('head') or {},dict): raise ValueError('not an answer')
  if len(line)>relay.HEAD_MAX: d=dict(n=d.get('n'),head=dict(error='broken'),last=True); data=b''
  if d.get('gz'):
   import zlib
   z=zlib.decompressobj(31); data=z.decompress(data,relay.PART_MAX)
   if z.unconsumed_tail or not z.eof: raise ValueError('too large')
 except (ValueError,UnicodeDecodeError) as e: return JSONResponse({'error':'Not a part of an answer: '+str(e)[:80]},status_code=400)
 except Exception: return JSONResponse({'error':'Not a part of an answer'},status_code=400)   # zlib.error
 on=await relay.answer(request.scope['device_id'],request.path_params['id'],d.get('n'),d.get('head'),None if d.get('cut') is True else data,d.get('last') is True)
 return JSONResponse({'stop':not on},headers={'Cache-Control':'no-store'})
ROUTES=[Route(AT+'{token}/{path:path}',under_path,methods=METHODS),WebSocketRoute(AT+'{token}/{path:path}',live_path),
 Route('/api/preview-line/wait',line_wait,methods=['POST']),Route('/api/preview-line/answer/{id}',line_answer,methods=['POST'])]

# ---- way 2: an address of its own ----
def _name(host):
 """A Host header's name alone: no port, no final dots, small letters."""
 h=host.strip().lower(); return h if h.startswith('[') else h.partition(':')[0].rstrip('.')
def own_host(scope):
 """The name asked for under the owner's preview host ('' for the host itself), or None when the request is the hub's. A name under it is never the
 hub's, however it is written: own_app answers only what it knows."""
 host=_name(store.po_host())
 if not host: return None
 for k,v in scope.get('headers') or ():
  if k==b'host':
   asked=_name(v.decode('latin-1'))
   if asked==host: return ''
   if asked.endswith('.'+host): return asked[:-len(host)-1]
 return None
async def own_app(scope,receive,send,label):
 """Every request to the previews' own host: nothing of the hub answers there."""
 if scope['type']=='websocket':
  page=relay.TOKENS.get(_own_cookie(scope))
  if page: relay.note_live(page)
  await receive(); return await send({'type':'websocket.close','code':1011})
 if scope['type']!='http': return
 request=Request(scope,receive); path=_raw_path(scope,0); r=None
 if path.startswith(OWN+'enter?') and request.method=='GET':
  token=relay.trade(request.query_params.get('k','')); page=relay.TOKENS.get(token) if token else None
  if page and label=='p'+page.id[3:]:
   r=Response(status_code=303,headers={**FIXED,'Location':'/','Content-Security-Policy':CLOSED_CSP}); r.set_cookie(COOKIE,token,path='/',secure=True,httponly=True,samesite='lax')
 else:
  page=relay.TOKENS.get(_own_cookie(scope))
  if page and label=='p'+page.id[3:] and await relay.holds(page): r=await serve(request,page,path,'',True)
 await (r or _plain('closed',_page_wanted(request)))(scope,receive,send)
def _own_cookie(scope):
 for part in dict(scope.get('headers') or ()).get(b'cookie',b'').decode('latin-1').split(';'):
  k,_,v=part.strip().partition('=')
  if k==COOKIE: return v
 return ''
