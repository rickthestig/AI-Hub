"""What a database error means, and the hub's background jobs that keep failing (hub 1.228.0).

- db_fault says whether an sqlite3 error (or the one pgdb makes of a PostgreSQL error) is the database being busy, its disk being full, or
  something else, so a full disk is never answered as "busy, retry" (db_answer). disk_full_seen feeds the alert for it.
- loop_step runs one step of a background thread. A step that raises stops nothing else, but it is no longer silent: its last error, how many
  times in a row and since when are kept (in memory: they start again with the hub), printed once per distinct error, shown by hub_status, and
  after LOOP_TIMES failures in a row over LOOP_SECONDS an alert like any other (hubstore/alerts.py), which clears once the step works again."""
import contextlib, os, re, sqlite3, threading, time
from hubstore.formats import _cut
from hubstore.redact import redact
from hubstore.settings import STARTED

FULL_ALERT=900                     # seconds the disk-full alert stays after the last write that found no room
LOOP_TIMES=5; LOOP_SECONDS=300     # failures in a row, and for how long, before a background job alerts
LOOP_LOG_AGAIN=86400               # the same error of the same job is printed again after a day
FULL_WORDS="The hub's disk is full, so this was not saved. Free some space on the hub's computer (or make its disk larger), then try again."
FAULT_WORDS="The hub's database had a problem, so this was not done. The hub's log says what it was."
_BUSY=re.compile(r'locked|busy|cannot be reached|connection is in use|too many (?:clients|connections)|connection slots|terminating connection|starting up|shutting down|in recovery',re.I)
_FULL=re.compile(r'disk is full|no space left|disk full|could not extend file',re.I)
_DISK=re.compile(r'disk i/o error|readonly database|read-only|unable to open database|malformed|not a database',re.I)
_FULL_AT=[0.0]
_LOOPS={}; _LOOPS_LOCK=threading.Lock()

def db_fault(e):
 """'busy' (a retry helps), 'full' (no room on the disk), 'disk' (the file cannot be read or written) or '' (anything else, or no database error)."""
 if not isinstance(e,sqlite3.Error): return ''
 code=getattr(e,'sqlite_errorcode',None); text=str(e)
 low=code&0xff if isinstance(code,int) else None
 if low==sqlite3.SQLITE_FULL or _FULL.search(text): return 'full'
 if low in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED) or _BUSY.search(text): return 'busy'
 return 'disk' if _DISK.search(text) else ''
def db_answer(e,what,busy='Database busy; retry shortly'):
 """(status, words, headers) to answer a request with when the database raised e: 503 when it is busy (a client tries again), 507 when the disk
 is full (trying again at once only repeats it, so an older client stops and keeps its work), else 500, with a line in the hub's log."""
 kind=db_fault(e)
 if kind=='busy': return 503,busy,{'Retry-After':'2'}
 print(f'Database error in {what}: {fault_line(e)}',flush=True)
 if kind=='full': disk_full_seen(); return 507,FULL_WORDS,{}
 return 500,FAULT_WORDS,{}
def disk_full_seen(now=None): _FULL_AT[0]=now or time.time()
def disk_full_lately(now=None): return (now or time.time())-_FULL_AT[0]<FULL_ALERT

# ---- background jobs ----
def _where(e):
 """The last line of the hub's own code an error passed through (file:line), for the log."""
 tb=e.__traceback__; at=''
 while tb:
  name=tb.tb_frame.f_code.co_filename
  if 'site-packages' not in name and os.sep+'lib'+os.sep+'python' not in name: at=f'{os.path.basename(name)}:{tb.tb_lineno}'
  tb=tb.tb_next
 return at
def _said(e):
 try: text=redact(' '.join(str(e).split()))
 except Exception: text=''
 return _cut(type(e).__name__+(': '+text if text else ''),200).encode('utf-8','replace').decode()
def loop_failed(name,e,now=None):
 """One step of a background thread raised."""
 now=now or time.time(); said=_said(e); at=_where(e)
 if db_fault(e)=='full': disk_full_seen(now)
 with _LOOPS_LOCK:
  x=_LOOPS.setdefault(name,dict(times=0,since=now,printed={}))
  if not x['times']: x['since']=now
  x['times']+=1; x['last']=now; x['error']=said
  sig=(type(e).__name__,at); new=now-x['printed'].get(sig,0)>LOOP_LOG_AGAIN
  if new:
   if len(x['printed'])>50: x['printed'].clear()
   x['printed'][sig]=now
 if new: print(f'Background job failed: {name}: {said}'+(f' ({at})' if at else ''),flush=True)
def loop_ok(name):
 with _LOOPS_LOCK:
  x=_LOOPS.setdefault(name,dict(times=0,since=0,printed={}))
  x['times']=0; x['ok']=True
@contextlib.contextmanager
def loop_step(name):
 """with loop_step(name): one step of a background thread. What it raises ends that step only, and is recorded."""
 try: yield
 except Exception as e: loop_failed(name,e)
 else: loop_ok(name)
def loop_problems():
 """The background jobs whose last run failed: name, error, times in a row, since, last, and whether it went on long enough to alert."""
 with _LOOPS_LOCK:
  return [dict(name=n,error=x['error'],times=x['times'],since=x['since'],last=x['last'],alert=x['times']>=LOOP_TIMES and x['last']-x['since']>=LOOP_SECONDS)
          for n,x in sorted(_LOOPS.items()) if x['times']]
def loop_words(p): return f"The hub's background job \"{p['name']}\" keeps failing ({p['times']} times in a row): {p['error']}"
def loop_alert_id(name): return 'job-failing:'+name
def loop_unsure(id):
 """Whether an alert says a background job failed and this run of the hub has not seen that job work yet: after a restart it is not over
 until it does."""
 if not id.startswith('job-failing:') or time.time()-STARTED>86400: return False
 with _LOOPS_LOCK: x=_LOOPS.get(id[len('job-failing:'):])
 return not x or bool(x['times']) or not x.get('ok')
def alert_cleared_words(id):
 """The line sent when an alert is over: a background job by its name, anything else by its id, as before."""
 return 'Resolved: '+(f"the hub's background job \"{id[len('job-failing:'):]}\" is working again" if id.startswith('job-failing:') else 'no work sent to a computer fails any more' if id=='tasks-failed' else
  'the workers no longer use a '+{'codex':'Codex','claude':'Claude Code'}.get(id[12:],'plan')+' sign-in that has ended' if id.startswith('plan-signin:') else id)   # 1.323.0
def fault_line(e):
 """One line on an error for the hub's log: its type, its words without secrets, and where in the hub's code it came from."""
 at=_where(e)
 return _said(e)+(f' ({at})' if at else '')
