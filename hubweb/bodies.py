"""Request bodies: read with a size limit, the 413 answer when one is too large, and the memory budget for large ones."""
import asyncio, collections, itertools, threading, time

from starlette.responses import JSONResponse


class BodyTooLarge(Exception):
 """Raised by the server's guard when a body that declared no length grows past the cap; handlers turn it into a 413."""


def too_large(limit):
 return JSONResponse({'error':f'Request too large (limit {limit>>20} MiB)'},status_code=413)


async def read_body(request,limit):
 """Read the request body, or return None once it exceeds the limit."""
 parts=[]; size=0
 try:
  async for chunk in request.stream():
   size+=len(chunk)
   if size>limit: return None
   parts.append(chunk)
 except BodyTooLarge: return None
 return b''.join(parts)


class BodyBudget:
 """How many bytes of large request bodies the hub holds in memory at once. The load check (deploy/load_check.py) measured about three
 times the body size per request while it is parsed and stored, on top of about 64 MiB at rest: a 66 MiB checkpoint peaked at 264 MiB, three
 at once at 591 MiB, past the container's 512 MiB limit. So a request whose body is over `big` bytes waits, in arrival order, until its
 declared size fits in the budget beside those already running; one larger than the whole budget runs alone. A wait longer than `wait`
 seconds is answered 503 with Retry-After, which the sync client retries. Small requests never wait.
 Settings: AI_BODY_BUDGET_BYTES (default 96 MiB; 0 turns the budget off), AI_BIG_BODY_BYTES (default 1 MiB), AI_BODY_WAIT_SECONDS (default 30)."""
 def __init__(self,budget,big=1<<20,wait=30.0):
  self.budget=budget; self.big=big; self.wait=wait
  self.used=0; self.running=0; self.queue=collections.deque(); self._ids=itertools.count(); self._lock=threading.Lock()
 def size(self,declared,cap,chunked=False):
  """The bytes a request reserves: 0 when it is small, has no body or is not held in memory (no cap: a blob spooled to disk), and the cap when
  it streams a body of unknown length (chunked)."""
  if not self.budget or cap is None: return 0
  n=int(declared) if declared.isdigit() else (cap if chunked else 0)
  return min(n,cap) if n>self.big else 0
 def _try(self,ticket,n):
  with self._lock:
   if self.queue[0]!=ticket or (self.running and self.used+n>self.budget): return False
   self.queue.popleft(); self.used+=n; self.running+=1; return True
 async def acquire(self,n):
  """Wait for room for n bytes. True once they are reserved (call release(n) when the request ends), False when the wait ran out."""
  if not n: return True
  ticket=next(self._ids)
  with self._lock: self.queue.append(ticket)
  deadline=time.monotonic()+self.wait
  try:
   while not self._try(ticket,n):
    if time.monotonic()>=deadline: return False
    await asyncio.sleep(0.05)
   return True
  finally:
   with self._lock:
    if ticket in self.queue: self.queue.remove(ticket)
 def release(self,n):
  if not n: return
  with self._lock: self.used-=n; self.running-=1


def budget_from_env(environ):
 return BodyBudget(int(environ.get('AI_BODY_BUDGET_BYTES',96*1024*1024)),int(environ.get('AI_BIG_BODY_BYTES',1024*1024)),float(environ.get('AI_BODY_WAIT_SECONDS',30)))


def busy_bodies(wait):
 return JSONResponse({'error':f'The hub is busy storing other large uploads; retry shortly (waited {wait:g} s)'},status_code=503,headers={'Retry-After':'5'})
