"""Requests to an opened preview, waiting in memory for the computer that runs it (hub 1.246.0; hubstore/preview_open.py says who may open one,
hubweb/preview_web.py has the pages, client/aihubclient/preview_line.py the computer's side; docs/open-previews.md).

The computer is behind its own router, so the hub cannot call it. Its client keeps one request open here (wait: an idle connection and no thread,
no database, for up to WAIT seconds) for as long as it runs a preview that may be opened. A browser's request joins the line of that computer
(ask), the waiting call returns at once with what is in it, and the client sends each answer back in parts (answer), which go on to the browser as
they come. Each call says which batch it got last, so requests that went into a connection the network had dropped are handed out once more, and a
newer call of the same computer takes the place of an older one. Nothing here is written down: not the pages, not their addresses, not the cookies the app sets.

One process serves the hub (a standby waits before it opens its port, hubstore/ha.py), so this memory is all there is. After a restart the open
page asks for a new address by itself. Everything asynchronous runs on the server's one event loop; the few functions operations call from a worker
thread (page_address, forget, recheck) only change dictionaries under _LOCK."""
import asyncio, collections, itertools, secrets, threading, time, weakref
from email.utils import parsedate_to_datetime
from starlette.concurrency import run_in_threadpool
import store
from hubweb.oauth_store import ORIGIN, PREFIX

AT='/oauth/preview/'       # where a preview lies on the hub's own address (preview_web says why there)
OWN='/~aihub/'             # the hub's own few addresses inside a preview
WAIT=25.0                 # seconds one call of a computer waits: under every proxy's own limit
BATCH,BATCH_BYTES=16,1<<20 # requests handed over at once (one larger body goes alone)
QUIET=12.0                # a computer not heard of for this long does not answer: say so rather than wait
HEAD=45.0                 # the longest wait for an app to begin its answer
GAP=30.0                  # the longest pause between two parts of one
LOOK=2.0                  # seconds between looks at a request or an answer that waits
LONGEST=180.0             # one answer in all (an event stream: until the preview is closed)
ANSWER_MAX=25<<20; BODY_MAX=10<<20; BODIES_MAX=40<<20   # bytes of one answer, of one request, of all large requests held here, those still coming in too
UPLOADS,UPLOAD_BIG,UPLOADS_WAIT=4,64<<10,40   # requests with a body over UPLOAD_BIG that one opening may send at once, and how many may wait for their turn
OPENING_BODIES=(4<<20,20<<20)      # bytes of small and of large requests that one opening may have here, so that none takes the room of all
ROOM_WAIT,UPLOAD_TIME=10.0,120.0  # seconds a request waits for room, and has to come in
OPENING_ANSWERS,ANSWERS_MAX=24<<20,64<<20   # bytes of answers the browsers have not taken yet, of one opening and in all: the computer waits with more
STALL=30.0                # the longest a browser may take none of an answer: a page can ask for hundreds and read none
PATH_MAX,HEAD_MAX=16000,256<<10   # the longest address (the client's own limit), and the longest head of an answer
PART_MAX=640<<10          # one part, as it comes and unpacked
PER_PAGE,IN_ALL=200,1000  # requests on their way at once
TOKENS_MAX=64             # addresses of one opening: each device, tab and reload has its own. One that is dropped is asked for anew (oldest)
SLICE=128<<10             # bytes given to the browser at a time: what packs them for the way holds the hub's one loop meanwhile
CHECK=4.0                 # seconds between looks at whether an opening still holds
JAR_MAX,COOKIE_MAX=40,4096
BOOT=secrets.token_hex(6) # changes with every start, so an open page knows that its address is gone

_LOCK=threading.Lock()
ENDED=collections.deque(maxlen=1000)   # addresses that worked a while ago: a page left open that still asks is no wrong guess
PAGES={}; TOKENS={}; TICKETS={}; LINES={}; ASKS={}
_HELD=[0]; _KEPT=[0]
_TURNS=weakref.WeakKeyDictionary()   # by loop
_NUMBER=itertools.count(1)   # addresses in the order they were made, so that a page can tell whether its own still works
_STOP=[]
def on_stop():
 """At the hub's start (server.py lifespan): when it is told to stop, the calls that wait here end at once. The server waits for every open call before
 it goes, so an update would otherwise take as long as the longest of them."""
 import signal
 loop=asyncio.get_running_loop()
 def end():
  for line in LINES.values(): line.event.set()
 def hooked(old):
  def f(sig,frame):
   _STOP.append(1); loop.call_soon_threadsafe(end)
   if callable(old): old(sig,frame)
  return f
 try:
  for s in (signal.SIGTERM,signal.SIGINT): signal.signal(s,hooked(signal.getsignal(s)))
 except (ValueError,OSError): pass   # not the main thread (a test's server)

class Page:
 """One opening while the hub runs: its addresses, the app's cookies, and whether it still holds."""
 __slots__=('id','row','why','checked','tokens','jar','pending','count','size','live','flushed','uploads','queued','bodies','kept')
 def __init__(self,row):
  self.id=row['id']; self.row=row; self.why=''; self.checked=time.monotonic(); self.tokens=collections.deque(); self.jar={}; self.pending=0; self.count=self.size=0; self.live=False; self.flushed=time.monotonic(); self.uploads=self.queued=self.kept=0; self.bodies=[0,0]
class Line:
 """One computer's requests, and when it was last heard of."""
 __slots__=('waiting','event','callers','heard','turn','batch','out','who')
 def __init__(self): self.waiting=collections.deque(); self.event=asyncio.Event(); self.callers=0; self.heard=0.0; self.turn=0; self.batch=self.who=''; self.out=[]
class Ask:
 __slots__=('id','page','device','what','body','parts','taken','gone','at','next','room','kept')
 def __init__(self,page,what,body,room=None):
  self.id=secrets.token_urlsafe(18); self.page=page; self.device=page.row['device']; self.what=what; self.body=body; self.parts=asyncio.Queue(2); self.taken=False; self.gone=False; self.at=time.monotonic(); self.next=self.kept=0; self.room=room
class Refused(Exception):
 """The request cannot be answered: .kind says why (preview_web has the words)."""
 def __init__(self,kind): super().__init__(kind); self.kind=kind
class Cut(RuntimeError):
 """An answer that cannot go on after it began: its connection is closed, so that the browser sees a broken file, never a short one that looks whole."""

# ---- addresses (called from operations, in a thread) ----
def page_address(opening,ticket=False):
 """A new address for an opening that holds: a token for the path, or with ticket a one-minute, one-use word that the preview's own host trades for
 a cookie. ValueError when it does not hold."""
 row,why=store.po_check(opening)
 if why: raise ValueError(why)
 word=secrets.token_urlsafe(32)
 with _LOCK:
  page=PAGES.get(opening)
  if not page or page.why: page=PAGES[opening]=Page(row)
  else: page.row=row; page.checked=time.monotonic()
  if ticket:
   now=time.monotonic()
   for k in [k for k,(_,t) in TICKETS.items() if t<now]: del TICKETS[k]
   TICKETS[word]=(page,now+60)
  else: _add_token(page,word)
 return word
def _add_token(page,word):
 page.tokens.append((next(_NUMBER),word)); TOKENS[word]=page
 while len(page.tokens)>TOKENS_MAX: _,old=page.tokens.popleft(); TOKENS.pop(old,None); ENDED.append(old)
def oldest(opening):
 """The number of the oldest address of an opening that still works, or None when none does: a page whose own is older asks for a new one."""
 with _LOCK: page=PAGES.get(opening); return page.tokens[0][0] if page and page.tokens else None
def _number(word):
 with _LOCK: page=TOKENS.get(word); return next((n for n,w in page.tokens if w==word),0) if page else 0
def address(opening):
 """(the address that lets this person in, whether it is the preview's own host, its number)."""
 host=store.po_host(); word=page_address(opening,ticket=bool(host))
 return (f"{ORIGIN.split(':',1)[0]}://p{opening[3:]}.{host}{OWN}enter?k={word}",True,0) if host else (f'{PREFIX}{AT}{word}/',False,_number(word))
def trade(ticket):
 """The token for a ticket, once; None for a wrong, used or old one."""
 with _LOCK:
  page,until=TICKETS.pop(ticket,(None,0))
  if not page or until<time.monotonic() or page.why: return None
  word=secrets.token_urlsafe(32); _add_token(page,word); return word
def _drop(page,why):
 page.why=why or 'It was closed'
 for _,t in page.tokens: TOKENS.pop(t,None); ENDED.append(t)
 page.tokens.clear(); page.jar.clear()
 if PAGES.get(page.id) is page: del PAGES[page.id]
def forget(opening=''):
 """An opening was closed or changed (or, without one, a switch): its addresses stop now. One that still holds gets a new address when its page asks."""
 with _LOCK:
  for page in [PAGES[opening]] if opening in PAGES else [] if opening else list(PAGES.values()): _drop(page,'It was closed')
def recheck():
 """A switch or the longest time changed: what ended by it stops now, and every other open page goes on undisturbed."""
 for page in list(PAGES.values()):
  row,why=store.po_check(page.id)
  if why:
   with _LOCK: _drop(page,why)
  else: page.row=row
async def holds(page):
 """Whether an opening still holds, looked up at most every CHECK seconds."""
 if page.why: return False
 if time.monotonic()-page.checked>=CHECK:
  page.checked=time.monotonic(); row,why=await run_in_threadpool(store.po_check,page.id)
  if why:
   with _LOCK: _drop(page,why)
   return False
  page.row=row; await _write_use(page)
 return True
async def _write_use(page,all_=False):
 if page.count and (all_ or time.monotonic()-page.flushed>=20):
  n,s,live=page.count,page.size,page.live; page.count=page.size=0; page.flushed=time.monotonic(); await run_in_threadpool(store.po_used,page.id,n,s,live)
def note_live(page):
 """The app tried to keep a connection open both ways, which this cannot do: said on the page and kept with the opening."""
 if not page.live: page.live=True; page.count=max(1,page.count); page.flushed=0.0
def seen_live(opening):
 page=PAGES.get(opening); return bool(page and page.live)

# ---- a browser's request ----
def _line(device):
 line=LINES.get(device)
 if line is None: line=LINES[device]=Line()
 return line
def heard(device):
 """Seconds since the computer was last heard of here, or None."""
 line=LINES.get(device); return None if not line or not line.heard else 0.0 if line.callers else time.monotonic()-line.heard
async def room(page,n):
 """Room for a request body of n bytes, taken before one byte of it is read: within what one opening may send at once and, for a large one, what all
 previews may hold here. A small one never waits for another preview. Waits a little; Refused when there is none. Give it back with leave()."""
 big=n>UPLOAD_BIG; r=[page,0,0,None,0]; end=time.monotonic()+ROOM_WAIT
 full=lambda: page.bodies[big]+n>OPENING_BODIES[big] or (big and (page.uploads>=UPLOADS or _HELD[0]+n>BODIES_MAX))
 if full():
  if page.queued>=UPLOADS_WAIT: raise Refused('busy')
  page.queued+=1
  try:
   while full():
    if page.why: raise Refused('closed')
    if time.monotonic()>=end: raise Refused('busy')
    await asyncio.sleep(0.05)
  finally: page.queued-=1
 r[1]=n; r[2]=int(big); page.bodies[big]+=n; page.uploads+=r[2]; _HELD[0]+=n if big else 0
 return r
async def claim(r):
 """A place in the hub's own budget for large bodies (hubweb/bodies.py), once the whole body is here: a slow upload keeps none of the hub's waiting.
 Given back when the body went to the computer (unclaim), or with the rest."""
 import server   # late: server.py imports this
 budget=server.BODIES; held=budget.size(str(r[1]),BODY_MAX)
 if held and not await budget.acquire(held): raise Refused('busy')
 r[3],r[4]=budget,held
def unclaim(r):
 if r and r[3]: budget,held=r[3:]; r[3:]=[None,0]; budget.release(held)
def leave(r):
 """The body is not held any more; a second call changes nothing."""
 if not r: return
 unclaim(r); page,n,big=r[:3]; r[1:3]=[0,0]; page.bodies[big]-=n; page.uploads-=big; _HELD[0]-=n if big else 0
async def ask(page,what,body,room=None):
 """Put a request in the computer's line and wait for the start of its answer: (Ask, head, first bytes, whether it is all). Raises Refused.
 room: what the body took (room()); it is given back when the computer has the request or the request is over."""
 if not await holds(page): raise Refused('closed')
 if page.pending>=PER_PAGE or len(ASKS)>=IN_ALL: raise Refused('busy')
 a=Ask(page,what,body,room); line=_line(a.device); ASKS[a.id]=a; page.pending+=1; page.count+=1
 try:
  line.waiting.append(a); line.event.set()
  while True:
   try: head,data,last=await asyncio.wait_for(a.parts.get(),LOOK); break
   except asyncio.TimeoutError: pass
   now=time.monotonic(); quiet=0 if line.callers else now-max(line.heard,a.at)
   if page.why: raise Refused('closed')
   if quiet>QUIET: raise Refused('away')
   if now-a.at>HEAD: raise Refused('lost' if a.taken else 'away')   # the computer itself says when the app is slow: here nothing came at all
  if not head: raise Refused('broken')
  if data is None: raise Refused('broken')
  if head.get('error'): raise Refused(str(head['error'])[:20])
  return a,head,data,last
 except BaseException: done(a); raise
def done(a):
 """The request is over, however it ended: the computer is told to stop at its next part."""
 if ASKS.pop(a.id,None) is None: return
 keep(a,-a.kept); a.gone=True; a.page.pending-=1; a.body=b''; leave(a.room)
 line=LINES.get(a.device)
 if line and a in line.waiting: line.waiting.remove(a)   # a computer that is off never comes for it: a page that keeps asking would fill the memory
 while not a.parts.empty(): a.parts.get_nowait()   # a part that waits for room goes on, and is told
def keep(a,n):
 """n more bytes (or fewer) of an answer lie here until its browser takes them."""
 if not a.gone: a.kept+=n; a.page.kept+=n; _KEPT[0]+=n
async def turn():
 """One at a time through here, and what else the hub has to do in between: a page's text is read, and an answer packed for the way, on the hub's one
 loop, so a hundred of them at once hold everyone else up no longer than one. The wait lies inside the lock: a lock nobody waits in holds nobody."""
 async with _TURNS.setdefault(asyncio.get_running_loop(),asyncio.Lock()): await asyncio.sleep(0)
def sending(a,send,stream):
 """send, for an answer whose browser may stop reading: Cut when it takes nothing for STALL seconds, when the preview was closed meanwhile, or when
 the answer takes longer than one may (an event stream may). What waits in the connection counts as kept here until then."""
 until=None if stream else time.monotonic()+LONGEST
 async def out(message):
  if len(message.get('body') or b'')>UPLOAD_BIG>>2:
   if until and time.monotonic()>until: raise Cut('too long')
   await turn()
  t=asyncio.ensure_future(send(message)); start=time.monotonic()
  try:
   while not (await asyncio.wait({t},timeout=LOOK))[0]:
    now=time.monotonic()
    if _STOP or now-start>=STALL or (until and now>until) or not await holds(a.page): raise Cut('nobody reads it')
   t.result()
  finally: t.cancel()   # nothing when it is done
 return out
async def given(a,pieces):
 """An answer that is here already, a slice at a time, for as long as the preview is open."""
 async for data in pieces:
  if not await holds(a.page): raise Cut('closed')
  for i in range(0,len(data),SLICE): yield data[i:i+SLICE]
async def rest(a,data,last,stream):
 """The answer's bytes as they come. stream: an event stream, which ends only with the opening or the computer."""
 size=0; start=time.monotonic()
 try:
  while True:
   if data is None: raise Cut('broke off')
   size+=len(data); a.page.size+=len(data)
   for i in range(0,len(data),SLICE):
    if i: await asyncio.sleep(0)
    yield data[i:i+SLICE]
   keep(a,-len(data))
   if last: return
   if _STOP or not await holds(a.page):
    if stream: return
    raise Cut('closed')
   if size>ANSWER_MAX or (not stream and time.monotonic()-start>LONGEST): raise Cut('too much')
   waited=0.0
   while True:
    try: _,data,last=await asyncio.wait_for(a.parts.get(),LOOK); break
    except asyncio.TimeoutError: waited+=LOOK; data=b''
    if stream and (_STOP or not await holds(a.page)): return
    q=heard(a.device)
    if q is None or q>QUIET*3 or (not stream and waited>GAP): raise Cut('no more came')
 finally: done(a)
async def whole(a,data,last,limit):
 """(bytes, True) for an answer up to limit, or (what came so far, False) when it is longer and has to be passed on as it is."""
 out=[data]; size=len(data)
 if not last:
  start=time.monotonic(); waited=0.0
  while not last and size<=limit:
   if time.monotonic()-start>LONGEST: raise Refused('slow')
   try: _,data,last=await asyncio.wait_for(a.parts.get(),LOOK); waited=0.0
   except asyncio.TimeoutError:
    waited+=LOOK; quiet=heard(a.device)
    if a.page.why: raise Refused('closed') from None
    if quiet is None or quiet>QUIET: raise Refused('away') from None
    if waited>GAP: raise Refused('lost') from None
    continue
   if data is None: raise Refused('broken')
   out.append(data); size+=len(data)
 return b''.join(out),last

# ---- the computer's side ----
async def wait(device,got='',who='',seconds=WAIT):
 """(up to BATCH requests for this computer, as soon as there is one, the word of this batch); ([],'') after `seconds`, and (None,'') when a newer call of
 the same computer took this one's place. got: the word of the last batch the computer received. When that is not the last one handed out, its
 connection had been dropped: what was in it and got no answer yet is handed out again. who: a word of the program that calls, made when it started.
 Another one than had the batch (a second program with the same key, one started anew, or one that names none) may ask while the first still works on
 it: then only what changes nothing goes out twice."""
 line=_line(device); line.callers+=1; line.turn+=1; mine=line.turn; end=time.monotonic()+seconds; out=[]; size=0
 if line.out and got!=line.batch:
  for a in reversed(line.out):
   if not a.gone and not a.next and ((who and who==line.who) or a.what.get('method') in ('GET','HEAD')): line.waiting.appendleft(a)
 line.out=[]; line.event.set()   # an older call that still waits here ends
 try:
  while True:
   if line.turn!=mine: return None,''
   while line.waiting and len(out)<BATCH and size<BATCH_BYTES:
    a=line.waiting.popleft()
    if a.gone: continue
    a.taken=True; out.append(a); size+=len(a.body)
   left=end-time.monotonic()
   if out: line.out=out; line.who=who; line.batch=secrets.token_hex(6); return out,line.batch
   if left<=0 or _STOP: return [],''
   line.event.clear()
   try: await asyncio.wait_for(line.event.wait(),left)
   except asyncio.TimeoutError: pass
 finally:
  line.callers-=1
  if line.turn==mine: line.heard=time.monotonic()   # a call that was replaced says nothing about the computer now
async def answer(device,id,n,head,data,last):
 """One part of an answer (n: which; data None: it broke off). False when nobody waits for it any more, so the computer stops."""
 a=ASKS.get(id); line=LINES.get(device)
 if not a or a.device!=device or a.gone: return False
 if line: line.heard=time.monotonic()
 if n!=a.next: return isinstance(n,int) and n<a.next   # sent again after a connection broke: it is here already
 a.next+=1
 if n==0: a.body=b''; leave(a.room)   # the computer has the whole request: it is not handed out again
 end=time.monotonic()+GAP; size=len(data or b''); small=n==0 and last and size<=UPLOAD_BIG   # a small answer never waits for another preview
 full=lambda: a.page.kept+size>OPENING_ANSWERS or not (small or _KEPT[0]+size<=ANSWERS_MAX)
 while full():   # browsers that take nothing: the computer waits here, not the hub's memory
  if a.gone or a.page.why or time.monotonic()>=end: return False
  if line: line.heard=time.monotonic()
  await asyncio.sleep(0.1)
 if a.gone or a.page.why: return False
 keep(a,size)
 while not a.gone and time.monotonic()<end:   # a slow phone: the same
  try: await asyncio.wait_for(a.parts.put((head,data,last)),LOOK); return not a.gone
  except asyncio.TimeoutError:
   if line: line.heard=time.monotonic()
 keep(a,-size); return False

# ---- the app's cookies, for a page that cannot hold any ----
def jar_set(page,value):
 """Keep one Set-Cookie of the app in memory, for this opening alone."""
 pair,*attrs=value.split(';'); name,eq,val=pair.partition('='); name=name.strip(); val=val.strip()
 if not eq or not name or len(pair)>COOKIE_MAX or any(ord(ch)<33 or ord(ch)>126 for ch in name+val if ch!=' '): return
 a={k.strip().lower():v.strip() for k,_,v in (x.partition('=') for x in attrs)}; until=None
 if 'max-age' in a:
  try: until=time.time()+max(-1,min(int(a['max-age']),400*86400))   # no browser keeps one longer
  except ValueError: pass
 elif 'expires' in a:
  try: until=parsedate_to_datetime(a['expires']).timestamp()
  except (TypeError,ValueError,OverflowError,OSError): pass
 page.jar.pop(name,None)
 if until is not None and until<=time.time(): return
 if len(page.jar)<JAR_MAX: page.jar[name]=(val,a['path'] if a.get('path','').startswith('/') else '/',until,'httponly' in a)
def jar_get(page,path,readable=False):
 """The Cookie header for a path (readable: only those a script may see), or ''."""
 now=time.time(); at=path.split('?')[0]
 return '; '.join(f'{k}={v}' for k,(v,p,until,hidden) in page.jar.items() if (until is None or until>now) and (at==p or at.startswith(p if p.endswith('/') else p+'/')) and not (readable and hidden))
