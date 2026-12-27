"""Standby hub (hub 1.67.0): two or more hub instances on one PostgreSQL database, one active and the others waiting to take over.

Off unless AI_FAILOVER=1 with AI_DB_URL (hubstore/settings.py); a SQLite hub, or a PostgreSQL hub without it, never imports more of this
than start(), which then returns at once. How it works (setup and compose examples in docs/postgres-and-standby.md):

- The active instance holds a lease, the one row of pghub_leader: its name, an epoch that grows with every takeover, and a time the lease
  runs until, all read with the database server's own clock (the instances' clocks never matter). It renews the lease every third of
  AI_FAILOVER_LEASE seconds (default 15).
- server.py calls start() before it touches the database or opens its port. A standby waits there: it serves nothing, so the proxy in front
  sends every request to the active instance. When the lease has run out it takes over: it first takes the hub's writer lock, so any write
  the old instance began has finished (a writer stuck past the lease is disconnected), then moves the epoch on and starts as the hub.
- Every write checks, inside the database, that its instance still holds the lease at its epoch (hub_gate in hubstore/pgdb.py), so an
  instance that lost the lease can never write again, even if it does not know yet. When the renewal finds the lease taken it stops the
  process; Docker's restart policy brings it back as a standby.
- A clean stop gives the lease up, so a standby takes over at once; a crash or a lost machine takes at most AI_FAILOVER_LEASE seconds.
- `python -m hubstore.ha status` shows who is active and who is waiting; `python -m hubstore.ha step-down` hands over on purpose (for
  maintenance on the active machine): the active instance stops and a standby takes over. `python -m hubstore.ha check` is a container
  healthcheck that passes on either role (an active instance must also answer its own /healthz).
"""
import atexit, logging, os, random, sqlite3, sys, threading, time, urllib.request, uuid
from hubstore import settings

log = logging.getLogger('aihub.failover')

EPOCH = 0            # the lease epoch this instance writes under; hubstore/pgdb.py's gate reads it (0: no standby, no lease check)
ROLE = 'single'      # 'single' (no standby), 'standby' (waiting) or 'active'
HOLDER = ''          # this instance in the lease row: its node name and a token for this run of the process
_SINCE = 0.0         # when this instance became active (time.time())
_STOP = threading.Event()

def enabled(): return settings.FAILOVER

def _wire():
 """A connection of its own (not the pool): the lease never waits for a busy pool."""
 from hubstore import pgdb, pgwire
 p = pgdb.pool(); w = p.take(); p.give(w)   # the first connection installs the helpers (pghub_leader, hub_gate)
 return pgwire.Conn(settings.DB_URL, {'application_name': 'ai-hub-failover', 'standard_conforming_strings': 'on'})

def _lit(s): return "'" + str(s).replace("'", "''") + "'"

def _lease_s(): return f"make_interval(secs => {float(settings.FAILOVER_LEASE)})"

_VERSION = []
def _version():
 """This instance's hub version, read from server.py's VERSION line (server.py is not imported yet while a standby waits)."""
 if not _VERSION:
  import re
  try: m = re.search(r"^VERSION='([^']+)'", (settings.Path(__file__).resolve().parent.parent / 'server.py').read_text(encoding='utf-8'), re.M)
  except OSError: m = None
  _VERSION.append(os.environ.get('AI_HUB_VERSION') or (m.group(1) if m else ''))
 return _VERSION[0]

def _seen(w, role):
 """Note this instance in pghub_nodes, which status lists (instances quiet for 2 minutes drop off it)."""
 version = _version()
 w.simple(f"INSERT INTO pghub_nodes(node, role, seen, version) VALUES({_lit(settings.NODE_NAME)}, {_lit(role)}, clock_timestamp(), {_lit(version)}) "
  "ON CONFLICT (node) DO UPDATE SET role = EXCLUDED.role, seen = EXCLUDED.seen, version = EXCLUDED.version; "
  "DELETE FROM pghub_nodes WHERE seen < clock_timestamp() - interval '1 day'")

def _try_take(w, holder, again=True):
 """Take the lease if it is free or has run out; returns the new epoch, or 0 while another instance holds it."""
 from hubstore import pgdb
 w.simple('BEGIN')
 try:
  row = w.simple('SELECT holder, lease_until > clock_timestamp() FROM pghub_leader WHERE id = 1 FOR UPDATE')[0].rows
  if row and row[0][1] and row[0][0] != holder:
   w.simple('ROLLBACK'); return 0
  # the writer lock: every write the old active instance began ends before this one starts (one stuck longer is disconnected)
  w.simple("SET LOCAL lock_timeout = '5s'")
  try:
   w.simple(f'SELECT pg_advisory_xact_lock({pgdb.WRITE_LOCK})')
  except Exception:
   w.simple('ROLLBACK')
   return _try_take(w, holder, False) if _end_stuck_writers(w) and again else 0   # 1.329.0: at once, not after another wait
  got = w.simple(
   f"INSERT INTO pghub_leader(id, holder, epoch, lease_until, started) VALUES(1, {_lit(holder)}, 1, clock_timestamp() + {_lease_s()}, clock_timestamp()) "
   f"ON CONFLICT (id) DO UPDATE SET holder = EXCLUDED.holder, epoch = pghub_leader.epoch + 1, lease_until = EXCLUDED.lease_until, started = EXCLUDED.started "
   "RETURNING epoch")[0].rows
  w.simple('COMMIT')
  return int(got[0][0])
 except BaseException:
  if not w.closed and w.status != b'I':
   try: w.simple('ROLLBACK')
   except Exception: pass
  raise

def _end_stuck_writers(w):
 """Disconnect the sessions holding the writer lock after the lease ran out (an instance that hung mid-write): its write is undone.
 Only this database's (1.329.0): pg_locks lists the whole server's, and another hub in a database of its own there uses the same lock number."""
 from hubstore import pgdb
 try:
  w.simple("SELECT pg_terminate_backend(pid) FROM pg_locks WHERE locktype = 'advisory' AND classid = 0 "
   f"AND objid = {pgdb.WRITE_LOCK} AND objsubid = 1 AND granted AND pid <> pg_backend_pid() "
   "AND database = (SELECT oid FROM pg_database WHERE datname = current_database())")
  log.warning('Standby: disconnected a write still holding the lock after the active instance\'s lease ran out')
  return True
 except Exception as e:
  log.warning('Standby: could not end a stuck write (%s); trying again', e)

def _renew(w):
 """Extend the lease; False once another instance took it (the epoch moved on)."""
 got = w.simple(f'UPDATE pghub_leader SET lease_until = clock_timestamp() + {_lease_s()} WHERE id = 1 AND epoch = {int(EPOCH)} RETURNING 1')[0].rows
 return bool(got)

def start():
 """Called first by server.py. Without a standby setup, returns at once. With one, waits until this instance is the active one."""
 global EPOCH, ROLE, HOLDER, _SINCE
 if os.environ.get('AI_FAILOVER', '') == '1' and not settings.DB_URL:
  log.warning('AI_FAILOVER=1 needs AI_DB_URL (a PostgreSQL database both instances share); running as a single hub')
 if not settings.FAILOVER or ROLE == 'active': return
 HOLDER = f'{settings.NODE_NAME}/{uuid.uuid4().hex[:8]}'
 ROLE = 'standby'; w = None; told = 0.0
 every = max(1.0, settings.FAILOVER_LEASE / 3)
 while True:
  try:
   if w is None or w.closed: w = _wire()
   _seen(w, 'standby')
   e = _try_take(w, HOLDER)
   if e:
    EPOCH, ROLE, _SINCE = e, 'active', time.time()
    _seen(w, 'active')
    log.warning('This instance (%s) is now the active hub (epoch %s)', settings.NODE_NAME, e)
    break
   if time.time() - told > 300:
    row = w.simple('SELECT holder, lease_until FROM pghub_leader WHERE id = 1')[0].rows
    log.warning('Standby (%s): waiting; the active hub is %s', settings.NODE_NAME, row[0][0].split('/')[0] if row else 'starting')
    told = time.time()
  except Exception as e:   # the database is down or restarting: keep waiting
   log.warning('Standby (%s): cannot reach the database yet (%s)', settings.NODE_NAME, type(e).__name__)
   try:
    if w is not None: w.close()
   except Exception: pass
   w = None
  time.sleep(every * random.uniform(0.8, 1.2))
 threading.Thread(target=_keep, args=(w,), name='aihub-failover-lease', daemon=True).start()
 atexit.register(release)

def _keep(w):
 """The active instance's renewal loop. Stops the whole process once the lease is lost."""
 every = max(1.0, settings.FAILOVER_LEASE / 3)
 ok_at = time.monotonic()
 while not _STOP.wait(every):
  try:
   if w is None or w.closed: w = _wire()
   if not _renew(w):
    log.error('This instance (%s) lost the lease to a standby; stopping so it restarts as a standby', settings.NODE_NAME)
    _exit()
    return
   ok_at = time.monotonic()
   _seen(w, 'active')
  except Exception as e:
   if time.monotonic() - ok_at > settings.FAILOVER_LEASE:
    log.warning('Failover: the lease could not be renewed for %.0f s (%s); writes wait until it is', time.monotonic() - ok_at, type(e).__name__)
   try:
    if w is not None: w.close()
   except Exception: pass
   w = None

def _exit():
 """Stop the process now (Docker's restart policy starts it again, as a standby). Tests replace this."""
 os._exit(75)

def release():
 """Give the lease up on a clean stop, so a standby takes over at its next look. server.py calls it when the hub is told to stop (1.329.0): uvicorn then
 ends the process with the same signal, and what atexit holds never runs."""
 global ROLE
 _STOP.set()
 if ROLE != 'active' or not EPOCH: return
 try:
  from hubstore import pgwire
  w = pgwire.Conn(settings.DB_URL, {'application_name': 'ai-hub-failover'})
  try:
   w.simple(f'UPDATE pghub_leader SET lease_until = clock_timestamp() WHERE id = 1 AND epoch = {int(EPOCH)}')
   w.simple(f"UPDATE pghub_nodes SET role = 'stopped', seen = clock_timestamp() WHERE node = {_lit(settings.NODE_NAME)}")
  finally: w.close()
 except Exception:
  pass
 ROLE = 'stopped'

def status(c=None):
 """What the Status page and hub_status show: the storage, and with a standby who is active and who waits."""
 from hubstore.db import PG
 out = dict(storage='postgres' if PG else 'sqlite', failover=bool(settings.FAILOVER), node=settings.NODE_NAME if settings.FAILOVER else '')
 if not settings.FAILOVER or c is None: return out
 out.update(role=ROLE, epoch=EPOCH, active_since=round(_SINCE) if _SINCE else None, lease_seconds=settings.FAILOVER_LEASE)
 try:
  row = c.execute("SELECT holder, epoch, extract(epoch FROM lease_until) FROM pghub_leader WHERE id = 1").fetchone()
  out['active'] = row[0].split('/')[0] if row else ''
  if row: out['epoch'] = int(row[1])   # the lease's, also from the command line, which is no instance itself
  out['lease_until'] = float(row[2]) if row else None
  out['instances'] = [dict(node=r[0], role=r[1] if r[1] != 'active' or r[0] == out['active'] else 'gone', seen=float(r[2]), version=r[3]) for r in c.execute(
   "SELECT node, role, extract(epoch FROM seen), version FROM pghub_nodes WHERE seen > clock_timestamp() - interval '2 minutes' ORDER BY node")]
  out['standbys'] = sum(1 for i in out['instances'] if i['role'] == 'standby')
 except sqlite3.Error:
  pass
 return out

def step_down():
 """Hand over on purpose: move the epoch on and end the lease, so the active instance stops at its next renewal and a standby takes over."""
 from hubstore import pgdb, pgwire
 pgdb.pool()   # make sure the helpers exist
 w = _wire()
 try:
  got = w.simple('UPDATE pghub_leader SET epoch = epoch + 1, lease_until = clock_timestamp() WHERE id = 1 RETURNING holder')[0].rows
  return got[0][0].split('/')[0] if got else ''
 finally: w.close()

def check():
 """A container healthcheck that passes on either role: (True, role) when this instance (AI_NODE_NAME) checked in within three lease
 renewals and, when it is the active one, its own /healthz answers (AI_HEALTH_URL, default http://127.0.0.1:8790/healthz)."""
 from hubstore import pgwire
 try:
  w = pgwire.Conn(settings.DB_URL, {'application_name': 'ai-hub-healthcheck'})
  try: rows = w.simple(f"SELECT role, extract(epoch FROM clock_timestamp() - seen) FROM pghub_nodes WHERE node = {_lit(settings.NODE_NAME)}")[0].rows
  finally: w.close()
 except Exception as e:
  return False, f'cannot read the database ({type(e).__name__})'
 if not rows: return False, f'{settings.NODE_NAME} has not checked in yet'
 role, age = rows[0][0], float(rows[0][1])
 if role not in ('active', 'standby') or age > 3 * settings.FAILOVER_LEASE:
  return False, f'{settings.NODE_NAME} is {role}, last seen {age:.0f} s ago'
 if role == 'active':
  try: urllib.request.urlopen(os.environ.get('AI_HEALTH_URL', 'http://127.0.0.1:8790/healthz'), timeout=5).close()
  except Exception as e: return False, f'{settings.NODE_NAME} is active but its /healthz does not answer ({type(e).__name__})'
 return True, role

def _main(argv):
 import json
 if not settings.DB_URL:
  print('This hub stores its data in SQLite (no AI_DB_URL): it has no standby.'); return 1
 if not argv or argv[0] not in ('status', 'step-down', 'check'):
  print('usage: python -m hubstore.ha status | step-down | check'); return 2
 if argv[0] == 'check':
  ok, why = check(); print(why); return 0 if ok else 1
 if argv[0] == 'step-down':
  who = step_down()
  print(f'Asked {who} to hand over: a standby takes over within {settings.FAILOVER_LEASE:.0f} seconds.' if who else 'No instance holds the lease.')
  return 0
 from hubstore import pgdb
 c = pgdb.connect()
 try:
  saved = settings.FAILOVER; settings.FAILOVER = True
  try: print(json.dumps(status(c), indent=1))
  finally: settings.FAILOVER = saved
 finally: c.close()
 return 0

if __name__ == '__main__':
 logging.basicConfig(level=logging.INFO)
 sys.exit(_main(sys.argv[1:]))
