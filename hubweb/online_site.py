"""The site of the pages that are online (hub 1.333.0; docs/put-it-online.md; what is there: hubstore/online_pages.py).

An owner names a host for pages alone, and each page is a name under it: https://garden-plan.pages.example.net/. The Guard (server.py) gives every request whose Host is
that one, or a name under it, to site_app before anything else, and site_app knows pages and nothing else: no path, header, cookie, token or method reaches the hub from
there, whether pages online are switched on or not. What a page holds was written by an agent, so this is why it can do nothing to the hub or to whoever opens it:

- Another site than the hub's (hubstore/online_pages._on_host refuses one that shares cookies with it), so a browser keeps the hub's cookies, storage and answers from it. The
  hub's own cookie is __Host- and SameSite=Strict, and every change there needs the hub's own Origin.
- Each page has a name of its own, so one page reads nothing of another. Origin-Agent-Cluster keeps them apart also where they would agree to be one (document.domain).
- The headers let a page load, call and send forms to itself, and load from the sites the owner ticked; nothing may frame it, and it gets no camera, place or payment.
- Nothing here takes anything in: GET and HEAD alone, no query is looked at, no cookie is read or set, and nothing of a request is kept but a count.
- Nothing stays behind: no service worker can be set up, and a browser asks again before it shows a kept file, so a page that is taken down is gone at the next look.
- A path is looked up among the page's own files, never on a disk."""
import asyncio, html, ipaddress, os, re, threading, time, urllib.parse
from collections import OrderedDict
from starlette.requests import ClientDisconnect, Request
from starlette.responses import Response, StreamingResponse
import anyio, anyio.to_thread, weakref
import store
from hubweb.preview_web import _name

PIECE=64<<10
KEEP=32<<20; KEEP_ONE=4<<20          # files kept in memory, all together and the largest of them
BIG=256<<10; SENDING=60; SENDING_PAGE=30; SENDING_WHO=4; HELD=64<<20   # answers larger than BIG on their way at once: of all pages, of one, to one address, and the bytes of files that are not in the kept ones
WHOLE=900                            # seconds the longest answer may take in all
THREADS=8                            # how many of the hub's workers the pages may have
STALL=30                             # seconds a visitor may take nothing before the answer is broken off
MINUTE=1500; MINUTE_PAGE=6000         # requests in a minute: from one address, and to one page
FIXED={'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Robots-Tag':'noindex, nofollow, noarchive','X-Frame-Options':'SAMEORIGIN','Cross-Origin-Opener-Policy':'same-origin','Cross-Origin-Resource-Policy':'same-origin','Origin-Agent-Cluster':'?1',
 'X-Permitted-Cross-Domain-Policies':'none','Permissions-Policy':'camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), bluetooth=(), hid=(), midi=(), display-capture=(), publickey-credentials-get=(), publickey-credentials-create=(), identity-credentials-get=(), clipboard-read=(), local-fonts=()'}
PLAIN_CSP="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; sandbox"
WORDS=dict(none=('There is no page here','It may have been taken down, or the address may have a typo.',404),missing=('Not on this page','The page has nothing at this address.',404),read=('This page can only be read','It takes nothing in.',405),
 many=('Too much at once','This page is being opened too often right now. Try again in a minute.',429),day=('Come back tomorrow','This page was opened so often today that it rests until tomorrow.',503),busy=('Busy','Try again in a moment.',503),
 works=('This address works','Pages that an AI Hub puts online open under this name. This one holds nothing.',200))

def own_name(scope):
 """The name asked for under the host for pages ('' for the host itself), or None when the request is the hub's. However it is written, a name there is never the hub's."""
 hosts=store.online_hosts()
 if not hosts: return None
 for k,v in scope.get('headers') or ():
  if k==b'host':
   if _ODD.search(v): return ''   # no browser and no proxy writes a name like that: it is nobody's
   asked=_name(v.decode('latin-1'))
   for i,h in enumerate(hosts):
    host=_name(h)
    if i and _hub_has(host): continue
    if asked==host: return ''
    if asked.endswith('.'+host): return asked[:-len(host)-1] if h==store.online_host() else ''
 return None
_ODD=re.compile(rb'[^A-Za-z0-9._:\[\]-]')
def _hub_has(host):
 """Whether a host that pages had before is the hub's own by now."""
 mine=[urllib.parse.urlsplit(store.ORIGIN).hostname or '',*(x.strip().lower().split(':')[0] for x in os.environ.get('AI_EXTRA_HOSTS','').split(','))]
 return any(m and (m==host or m.endswith('.'+host)) for m in mine)
def page_csp(hosts):
 more=''.join(f' https://{h}' for h in hosts)
 return (f"default-src 'self' data: blob:{more}; script-src 'self' 'unsafe-inline' 'unsafe-eval' blob:{more}; style-src 'self' 'unsafe-inline'{more}; connect-src 'self' data: blob:{more}; worker-src 'self' blob:; "
  "object-src 'none'; form-action 'self'; base-uri 'self'; frame-ancestors 'self'; webrtc 'block'")
def _wants_page(request): return request.headers.get('sec-fetch-dest','') in ('document','iframe','frame') or not request.headers.get('sec-fetch-dest') and 'text/html' in request.headers.get('accept','')
def _plain(kind,request,more=None):
 title,text,status=WORDS[kind]; page=_wants_page(request)
 body=('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">'
  f'<title>{html.escape(title)}</title><style>body{{font:16px/1.5 system-ui,sans-serif;max-width:34rem;margin:12vh auto;padding:0 1.2rem}}</style></head><body><h1>{html.escape(title)}</h1><p>{html.escape(text)}</p></body></html>') if page else title+'. '+text+'\n'
 return Response(b'' if request.method=='HEAD' else body,status_code=status,media_type='text/html; charset=utf-8' if page else 'text/plain; charset=utf-8',headers={**FIXED,'Cache-Control':'no-store','Content-Security-Policy':PLAIN_CSP,**(more or {})})

# ---- how much ----
_RATE={}; _MIN=[0]
def _too_many(*keys):
 """Whether one of these ((who, most)) is past its number for this minute. A dictionary for one minute, never more than a size."""
 now=int(time.time()//60)
 if _MIN[0]!=now or len(_RATE)>50000: _RATE.clear(); _MIN[0]=now
 over=False
 for who,most in keys: n=_RATE[who]=_RATE.get(who,0)+1; over|=n>most
 return over
def _who(scope,request):
 client=scope.get('client'); h=lambda k: request.headers.get(k,'').strip()
 ip=store.key_request_ip(client[0] if client else '',h('x-real-ip'),h('cf-connecting-ip'))
 return str(ipaddress.ip_network(ip+'/64',strict=False)) if ':' in ip and '%' not in ip else ip or 'somebody'   # one connection has 2^64 addresses there
_LIMIT=weakref.WeakKeyDictionary()
async def _thread(f,*a):
 loop=asyncio.get_running_loop(); limit=_LIMIT.get(loop)
 if limit is None: limit=_LIMIT[loop]=anyio.CapacityLimiter(THREADS)
 return await anyio.to_thread.run_sync(lambda: f(*a),limiter=limit)
_FILES=OrderedDict(); _FILES_SIZE=[0]; _FILES_LOCK=threading.Lock()
def _file(page,hash):
 """(bytes, packed bytes or None) of a file of a page, from memory when it was asked for lately."""
 key=(page,hash)
 with _FILES_LOCK:
  got=_FILES.get(key)
  if got: _FILES.move_to_end(key); return got
 got=store.online_file(page,hash)
 if got and (n:=len(got[0])+len(got[1] or b''))<=KEEP_ONE:
  with _FILES_LOCK:
   if key not in _FILES:
    _FILES[key]=got; _FILES_SIZE[0]+=n
    while _FILES_SIZE[0]>KEEP: _,old=_FILES.popitem(last=False); _FILES_SIZE[0]-=len(old[0])+len(old[1] or b'')
 return got
_NOW={}; _HELD=[0]   # large answers on their way: of all, by page and by address; bytes of large files held for them (the event loop alone touches these)
class _Stalled(Exception): pass
class _Sent(StreamingResponse):
 """An answer on its way: counted until the visitor has it, and broken off when nobody takes it."""
 def __init__(self,took,*a,**k): super().__init__(*a,**k); self.took=took; self.ends=time.monotonic()+WHOLE
 async def __call__(self,scope,receive,send):
  async def on(message):
   try:
    async with asyncio.timeout(min(STALL,max(self.ends-time.monotonic(),0.01))): await send(message)
   except TimeoutError: raise _Stalled() from None
  try: await super().__call__(scope,receive,on)
  except (_Stalled,ClientDisconnect): pass   # the server closes a connection whose answer has no end
  finally: _leave(*self.took); await self.body_iterator.aclose()
def _take(held,*keys):
 for k in keys: _NOW[k]=_NOW.get(k,0)+1
 _HELD[0]+=held; return (held,*keys)
def _leave(held,*keys):
 _HELD[0]-=held
 for k in keys:
  n=_NOW.get(k,1)-1
  if n>0: _NOW[k]=n
  else: _NOW.pop(k,None)
async def _pieces(data,a,b,page):
 view=memoryview(data); turn=store.online_turn()
 for at in range(a,b,PIECE):
  if store.online_turn()!=turn:   # something changed meanwhile: a page that was taken down stops here
   turn=store.online_turn(); now=await _thread(store.online_find,page['name'])
   if not store.online_open(now) or now['id']!=page['id']: raise _Stalled()
  yield bytes(view[at:min(at+PIECE,b)])

# ---- one request ----
def _path(scope):
 """The path as a file's name has it, or None: percent signs worked out once, and nothing else done to it. What it names is looked up, so it leads nowhere."""
 raw=(scope.get('raw_path') or scope['path'].encode()).split(b'?')[0]
 try: return urllib.parse.unquote_to_bytes(raw).decode('utf-8').removeprefix('/')
 except UnicodeDecodeError: return None
def _range(value,size):
 """(from, to) of one range, 'bad' for one that is not there, None for none or for several: then the whole file goes."""
 m=re.fullmatch(r'bytes=(\d{0,12})-(\d{0,12})',value.strip()) if value else None
 if not m or not (m[1] or m[2]): return None
 a,b=(int(m[1]),min(int(m[2])+1 if m[2] else size,size)) if m[1] else (max(size-int(m[2]),0),size)
 return (a,b) if a<b else 'bad'
async def site_app(scope,receive,send,name):
 if scope['type']=='websocket': await receive(); return await send({'type':'websocket.close','code':1008})
 if scope['type']!='http': return
 request=Request(scope,receive)
 try: r=await _answer(scope,request,name)
 except Exception: r=_plain('busy',request,{'Retry-After':'10'})   # a database that is busy: never a word of why, out there
 await r(scope,receive,send)
 if store.online_due(): await _thread(store.online_flush)
async def _answer(scope,request,name):
 if request.method not in ('GET','HEAD'): return _plain('read',request,{'Allow':'GET, HEAD'})
 who=_who(scope,request)
 if _too_many(('a:'+who,MINUTE),('p:'+name[:60],MINUTE_PAGE)): return _plain('many',request,{'Retry-After':'60'})
 if name=='check': store.online_reached(); return _plain('works',request)
 page=(store.online_kept(name) or await _thread(store.online_find,name)) if store.ON_NAME.fullmatch(name) and not store.online_unknown(name) else None
 if not store.online_open(page): return _plain('none',request)
 if request.headers.get('service-worker')=='script': return _plain('missing',request)   # it would go on answering here after the page is gone
 path=_path(scope); files=page['files']
 if path is None: return _plain('missing',request)
 key=page['first'] if path=='' else path if path in files else path+'index.html' if path.endswith('/') and path+'index.html' in files else path+'.html' if path+'.html' in files else None
 if key is None:
  if path and path+'/index.html' in files: return Response(status_code=308,headers={**FIXED,'Cache-Control':'no-store','Location':'/'+urllib.parse.quote(path)+'/'})
  return _plain('missing',request)
 f=files[key]; view=request.method=='GET' and f['type'].startswith('text/html') and request.headers.get('sec-fetch-dest','document')=='document'
 if store.online_spent(page)>=store.ON_DAY: return _plain('day',request,{'Retry-After':'3600'})
 packed='gzip' in request.headers.get('accept-encoding','').lower() and not request.headers.get('range')
 etag=f'"{f["hash"][:32]}"'
 headers={**FIXED,'Cache-Control':'private, no-cache','CDN-Cache-Control':'no-store','Content-Security-Policy':page_csp(page['hosts']),'ETag':etag,'Accept-Ranges':'bytes','Vary':'Accept-Encoding'}
 if etag in [x.strip().removeprefix('W/') for x in request.headers.get('if-none-match','').split(',')]:
  if view: store.online_count(page['id'],0,1)
  return Response(status_code=304,headers=headers)
 big=f['size']>BIG; held=f['size'] if f['size']>KEEP_ONE//2 else 0; keys=('all','p:'+page['id'],'a:'+who) if big else ()
 if big and (any(_NOW.get(k,0)>=most for k,most in zip(keys,(SENDING,SENDING_PAGE,SENDING_WHO))) or _HELD[0]+held>HELD): return _plain('busy',request,{'Retry-After':'5'})
 took=_take(held,*keys)   # before the file is read
 try:
  got=await _thread(_file,page['id'],f['hash'])
  if not got: _leave(*took); return _plain('none',request)
  data=got[1] if packed and got[1] is not None else got[0]
  if data is got[1]: headers['Content-Encoding']='gzip'
  a,b=0,len(data); status=200; part=_range(request.headers.get('range',''),len(data)) if request.headers.get('if-range',etag)==etag else None
  if part=='bad': _leave(*took); return Response(status_code=416,headers={**headers,'Content-Range':f'bytes */{len(data)}'})
  if part: a,b=part; status=206; headers['Content-Range']=f'bytes {a}-{b-1}/{len(data)}'
  headers['Content-Length']=str(b-a); headers['Content-Type']=f['type']
  if request.method=='HEAD': _leave(*took); return Response(status_code=status,headers=headers)
  store.online_count(page['id'],b-a,int(view))
  return _Sent(took,_pieces(data,a,b,page),status_code=status,headers=headers)
 except BaseException: _leave(*took); raise
