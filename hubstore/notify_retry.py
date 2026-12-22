"""Alerts that could not be sent, kept and sent again (hub 1.238.0; docs/phone-alerts.md, "When a place cannot be reached").

Until then an alert that met an outage was lost, and five of them switched the destination off without a word. Now what a failed send means
depends on the answer (nr_kind):
- later:   no connection, a timeout, 408, 425, 429 or 5xx. The alert waits here and goes again after growing waits (NR_BACKOFF), and later
           alerts for the same destination join it, so a dead line is tried once per wait, not once per alert. The destination is paused only
           after NR_PAUSE of failing with at least NR_PAUSE_TRIES tries (a hub that was itself off for days starts counting tries anew).
- refused: 401, 403, 404 or 410, or an address the hub cannot open any more. The same waits, but NR_REFUSED_TRIES of them in a row (about 20
           minutes) pause it: the address is most likely gone. (A push subscription answered 404 or 410 is removed, as before: the browser
           ended it.)
- bad:     any other answer: this one alert is not taken, so it is dropped; NT_FAIL_LIMIT of them in a row pause the destination, as before.

Bounded: at most NR_MOST alerts a destination, none older than NR_KEEP. When the destination answers again, up to NR_FOLD alerts go one by one
and more than that as one summary. A destination that answers but does not take the summary gets them one by one after all, NR_AT_ONCE at a time
with a pause between (a chat service limits bursts), and only an alert it refuses by itself is dropped, counted and said on the page. A destination that fails for over NR_SAY, or was paused by the hub, is a hub alert (nr_alerts, for
hubstore/alerts.py). What waits is what the destination would have been sent (names and states only), without an Allow button's one-time link.
It is kept in the database, so a restart loses nothing. New tables only."""
import json, time
from hubstore.db import connect
from hubstore.formats import _cut

NR_BACKOFF=(15,60,300,900,1800)   # seconds before each try; the last one repeats
NR_KEEP=3*86400; NR_MOST=50; NR_FOLD=3; NR_LATE=600; NR_SAY=900; NR_AT_ONCE=5
NR_PAUSE=3*86400; NR_PAUSE_TRIES=20
NR_REFUSED=(401,403,404,410); NR_REFUSED_TRIES=5
_NR_ONES=set()   # destinations that did not take a summary: what waits goes one by one until none is left
NR_OLD_LIMIT=5   # failures at which hubs before 1.238.0 paused a destination: one they switched off is said too
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS notify_waiting(id INTEGER PRIMARY KEY AUTOINCREMENT,target TEXT NOT NULL,at REAL NOT NULL,msg TEXT NOT NULL)')
 c.execute('CREATE INDEX IF NOT EXISTS notify_waiting_target ON notify_waiting(target,id)')
 c.execute('''CREATE TABLE IF NOT EXISTS notify_failing(target TEXT PRIMARY KEY,since REAL NOT NULL,tries INTEGER NOT NULL DEFAULT 0,refused INTEGER NOT NULL DEFAULT 0,bad INTEGER NOT NULL DEFAULT 0,
  next_try REAL NOT NULL DEFAULT 0,dropped INTEGER NOT NULL DEFAULT 0,lost INTEGER NOT NULL DEFAULT 0,paused TEXT NOT NULL DEFAULT '')''')

def nr_kind(status):
 """What a failed send means: 'later', 'refused' or 'bad'. status 0: no answer; -1: the hub cannot open the address or its keys."""
 if status in NR_REFUSED or status==-1: return 'refused'
 return 'later' if status in (0,408,425,429) or status>=500 else 'bad'
def nr_held(c):
 """The destinations whose new alerts join the ones that wait: they fail now, or have some waiting."""
 return {r[0] for r in c.execute("SELECT target FROM notify_failing WHERE paused='' AND tries>0 UNION SELECT target FROM notify_waiting").fetchall()}
def nr_keep(c,target,msg,now):
 """Keep one alert for later. The oldest go once there are NR_MOST; the summary counts them."""
 c.execute('INSERT INTO notify_waiting(target,at,msg) VALUES(?,?,?)',(target,now,json.dumps({k:msg[k] for k in ('event','title','body','open') if msg.get(k)})))
 n=c.execute('DELETE FROM notify_waiting WHERE target=? AND id<=(SELECT id FROM notify_waiting WHERE target=? ORDER BY id DESC LIMIT 1 OFFSET ?)',(target,target,NR_MOST)).rowcount
 if n>0: c.execute('UPDATE notify_failing SET dropped=dropped+? WHERE target=?',(n,target))
def nr_failed(c,table,id,status,error,now,msg=None):
 """A real send failed (never a test): count it, keep the alert when waiting can help, and pause the destination when it is time."""
 kind=nr_kind(status)
 if not c.execute(f'SELECT 1 FROM {table} WHERE id=?',(id,)).fetchone(): return   # removed meanwhile
 c.execute(f'UPDATE {table} SET last_error=?,failures=failures+1 WHERE id=?',(error,id))
 f=c.execute('SELECT * FROM notify_failing WHERE target=?',(id,)).fetchone(); why=''
 if kind=='bad':   # it answers, so an outage is over
  from hubstore.notify_send import NT_FAIL_LIMIT
  since,tries,refused,next_try,bad=f['since'] if f and f['bad'] else now,0,0,now,(f['bad'] if f else 0)+1
  if bad>=NT_FAIL_LIMIT: why=f'it did not take {bad} alerts in a row ({error})'
 else:
  since,tries,bad=(f['since'],f['tries']+1,0) if f and f['tries'] else (now,1,0)
  refused=(f['refused'] if f else 0)+1 if kind=='refused' else 0
  next_try=now+NR_BACKOFF[min(tries,len(NR_BACKOFF))-1]
  if refused>=NR_REFUSED_TRIES: why=f'its address was refused {refused} times in a row ({error})'
  elif now-since>=NR_PAUSE and tries>=NR_PAUSE_TRIES: why=f'it could not be reached for {round((now-since)/86400)} days ({error})'
 c.execute('INSERT INTO notify_failing(target,since,tries,refused,bad,next_try,paused) VALUES(?,?,?,?,?,?,?) ON CONFLICT(target) DO UPDATE SET '
           'since=excluded.since,tries=excluded.tries,refused=excluded.refused,bad=excluded.bad,next_try=excluded.next_try,paused=excluded.paused',(id,since,tries,refused,bad,next_try,why))
 if msg and kind!='bad': nr_keep(c,id,msg,now)
 if why: c.execute(f'UPDATE {table} SET enabled=0 WHERE id=?',(id,))
def nr_ok(c,target,now):
 """A send arrived: the destination works again, and what waits for it goes at the next look. One the hub paused stays so until someone turns it on."""
 if c.execute('SELECT 1 FROM notify_waiting WHERE target=?',(target,)).fetchone(): c.execute("UPDATE notify_failing SET since=?,tries=0,refused=0,bad=0,next_try=? WHERE target=? AND paused=''",(now,now,target))
 else:   # alerts it did not take stay said for a while (nr_seen)
  c.execute("DELETE FROM notify_failing WHERE target=? AND paused='' AND (dropped+lost=0 OR since<?)",(target,now-NR_KEEP))
  c.execute("UPDATE notify_failing SET since=CASE WHEN tries>0 OR bad>0 THEN ? ELSE since END,tries=0,refused=0,bad=0,next_try=0 WHERE target=? AND paused=''",(now,target))
def nr_tested(c,table,r,now):
 """A test arrived at a destination that is off: it stays off until someone turns it on, and so does what the hub says about it."""
 why=_nr_why('',r['failures'],r['last_error'])   # an older hub kept only the count and the error, which end here
 if why:
  c.execute('INSERT OR IGNORE INTO notify_failing(target,since) VALUES(?,?)',(r['id'],now)); c.execute("UPDATE notify_failing SET paused=? WHERE target=? AND paused=''",(why,r['id']))
 c.execute(f"UPDATE {table} SET last_ok=?,last_error='' WHERE id=?",(now,r['id']))
def nr_again(c,target):
 """Try again, or Turn on: the count starts over and what waits goes at the next look."""
 c.execute('DELETE FROM notify_failing WHERE target=?',(target,))
def nr_off(c):
 """Alerts were turned off: what waits is not sent when they are turned on again."""
 c.execute('DELETE FROM notify_waiting'); c.execute("DELETE FROM notify_failing WHERE paused=''")
def nr_forget(c,target):
 """Removed, or paused by its owner: nothing waits for it and nothing is said about it."""
 c.execute('DELETE FROM notify_waiting WHERE target=?',(target,)); c.execute('DELETE FROM notify_failing WHERE target=?',(target,))

# ---- the look ----------------------------------------------------------------------------------------------------------------------------
def _nr_due(c,now):
 return [r[0] for r in c.execute("SELECT DISTINCT w.target FROM notify_waiting w LEFT JOIN notify_failing f ON f.target=w.target WHERE f.target IS NULL OR (f.paused='' AND f.next_try<=?)",(now,)).fetchall()]
def notify_retry_tick(now=None):
 """Background (hubweb/maintenance._integrations, every 5 seconds): forget what waited too long, and have the alerts' own worker send what is
 due. A read and no more when nothing waits, the usual case."""
 from hubstore import notify_send as ns
 from hubstore.notify import _nt_conf
 now=time.time() if now is None else now
 with connect() as c:
  oldest=c.execute('SELECT min(at) FROM notify_waiting').fetchone()[0]
  if oldest is None: return 0
  gone=c.execute('SELECT 1 FROM notify_waiting WHERE target NOT IN (SELECT id FROM notify_targets UNION SELECT id FROM notify_person_targets) LIMIT 1').fetchone()
  if gone or oldest<now-NR_KEEP:
   c.execute('BEGIN IMMEDIATE')
   for t in ('notify_waiting','notify_failing'): c.execute(f'DELETE FROM {t} WHERE target NOT IN (SELECT id FROM notify_targets UNION SELECT id FROM notify_person_targets)')
   for r in c.execute('SELECT target,count(*) AS n FROM notify_waiting WHERE at<? GROUP BY target',(now-NR_KEEP,)).fetchall(): c.execute('UPDATE notify_failing SET dropped=dropped+? WHERE target=?',(r['n'],r['target']))
   c.execute('DELETE FROM notify_waiting WHERE at<?',(now-NR_KEEP,))
  due=_nr_due(c,now) if _nt_conf(c)['enabled'] else []
 return ns.nt_queue_retry() if due else 0
def _nr_when(at): return time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(at))
def _nr_batch(rows,dropped,now,ones=False):
 """What to send for the alerts that waited: [(their ids, message, whether it stands for all of them)]. The same alert twice goes once (the
 newest); more than NR_FOLD go as one, unless ones."""
 from hubstore.notify import NT_ALWAYS
 from hubstore.notify_send import NT_BODY_MAX, NT_URGENT, _nt_message, _nt_text
 msgs={}
 for r in rows:
  try: m=json.loads(r['msg'])
  except ValueError: m={}
  m=dict(event=str(m.get('event') or 'alerts'),title=str(m.get('title') or 'Alert'),body=str(m.get('body') or ''),open=m.get('open') or ''); key=(m['event'],m['title'])
  ids=msgs.pop(key,([],))[0]; msgs[key]=(ids+[r['id']],r['at'],m)   # moved to the end: newest last
 out=[]
 if ones or (len(msgs)<=NR_FOLD and not dropped):
  for ids,at,m in msgs.values():
   late=f' (From {_nr_when(at)}, sent late.)' if now-at>=NR_LATE else ''
   out.append((ids,{**{k:v for k,v in m.items() if v},'body':(_nt_text(m['body'],NT_BODY_MAX-len(late))+late).strip()},False))
  return out
 rank=lambda x:0 if x[2]['event'] in NT_ALWAYS else 1 if x[2]['event'] in NT_URGENT else 2
 found=sorted(reversed(list(msgs.values())),key=rank); n=len(rows)+dropped; same={x[2]['event'] for x in found}
 m=_nt_message(found[0][2]['event'],f'{n} alerts could not reach you until now',f'Since {_nr_when(rows[0]["at"])}: '+'; '.join(x[2]['title'] for x in found),open='' if len(same)==1 else '#status')
 return [([r['id'] for r in rows],m,True)]
def notify_retry(now=None):
 """The alerts' worker (notify_send._nt_work): send what is due, one destination after another. Returns how many messages arrived."""
 from hubstore import notify_send as ns
 from hubstore.notify import _nt_conf, _nt_people_on, _nt_person_rows, _nt_vapid
 now=time.time() if now is None else now; sent=0
 with connect() as c:
  conf=_nt_conf(c); due=_nr_due(c,now) if conf['enabled'] else []
 for id in due:
  with connect() as c:
   table='notify_targets'; r=c.execute('SELECT * FROM notify_targets WHERE id=? AND enabled=1',(id,)).fetchone()
   if not r: table='notify_person_targets'; r=next(iter(_nt_person_rows(c,_nt_people_on(c,conf),' AND t.id=?',(id,))),None)   # still theirs to get
   if not r: nr_forget(c,id); continue
   rows=c.execute('SELECT * FROM notify_waiting WHERE target=? ORDER BY id',(id,)).fetchall()
   dropped=(c.execute('SELECT dropped FROM notify_failing WHERE target=?',(id,)).fetchone() or [0])[0]
   vapid=_nt_vapid(c) if r['kind']=='push' else None
  batch=_nr_batch(rows,dropped,now,id in _NR_ONES)
  if id in _NR_ONES: batch=batch[:NR_AT_ONCE]
  while batch:
   ids,m,whole=batch.pop(0)
   ok,status,error=ns._nt_send(r,m,vapid,conf['contact'],table); kind='' if ok else nr_kind(status)
   if kind=='bad' and whole:   # not one of them is lost for it, and it is no failure of theirs
    _NR_ONES.add(id); batch=_nr_batch(rows,dropped,now,True)[:NR_AT_ONCE]; continue
   if ok or kind=='bad':
    with connect() as c:
     c.execute(f"DELETE FROM notify_waiting WHERE id IN ({','.join('?'*len(ids))})",ids)
     if whole: c.execute('UPDATE notify_failing SET dropped=0 WHERE target=?',(id,))   # the summary counted them
   ns._nt_result(r,ok,status,error,table,now=now); sent+=ok
   if kind=='bad':
    with connect() as c:
     c.execute('UPDATE notify_failing SET lost=lost+? WHERE target=?',(len(ids),id))   # said on the page; dropped is what the next summary still counts
     if c.execute("SELECT 1 FROM notify_failing WHERE target=? AND paused<>''",(id,)).fetchone(): break   # it takes nothing at all: the rest waits for Try again
   elif not ok: break
  if id in _NR_ONES:
   with connect() as c:
    if not c.execute('SELECT 1 FROM notify_waiting WHERE target=?',(id,)).fetchone(): _NR_ONES.discard(id); continue
    c.execute('INSERT OR IGNORE INTO notify_failing(target,since) VALUES(?,?)',(id,now)); c.execute('UPDATE notify_failing SET next_try=max(next_try,?) WHERE target=?',(now+NR_BACKOFF[0],id))
 return sent

# ---- saying so ---------------------------------------------------------------------------------------------------------------------------
def _nr_why(paused,failures,error):
 """Why the hub paused a destination, '' when it did not. One an older hub paused has only its count."""
 return paused or (f"it failed {failures} times in a row ({error or 'no answer'})" if failures>=NR_OLD_LIMIT else '')
def nr_seen(views):
 """The portal's lists: each destination with how many alerts wait for it, since when it fails, its next try, why the hub paused it, and how many
 alerts it did not take (dropped) since when."""
 ids=[v['id'] for v in views]
 if not ids: return views
 marks=','.join('?'*len(ids))
 with connect() as c:
  wait={r[0]:r[1] for r in c.execute(f'SELECT target,count(*) FROM notify_waiting WHERE target IN ({marks}) GROUP BY target',ids).fetchall()}
  fail={r['target']:r for r in c.execute(f'SELECT * FROM notify_failing WHERE target IN ({marks})',ids).fetchall()}
 for v in views:
  f=fail.get(v['id']); down=f if f and not f['paused'] and (f['tries'] or f['bad']>1) else None
  v.update(waiting=wait.get(v['id'],0),dropped=f['dropped']+f['lost'] if f else 0,failing_since=down['since'] if down else None,next_try=down['next_try'] if down and down['tries'] else None,
   paused_why='' if v['enabled'] else _nr_why(f['paused'] if f else '',v['failures'],v['last_error']))
 return views
NR_FAILING,NR_PAUSED='notify-failing:','notify-paused:'
def nr_alerts(c,now):
 """For the hub's alerts (hubstore/alerts.py): the owner's destinations that failed for over NR_SAY, and those the hub paused by itself, those an
 older hub paused among them. Never a person's own: those are said on their page."""
 from hubstore.notify import _nt_conf
 if not _nt_conf(c)['enabled']: return []
 wait={r[0]:r[1] for r in c.execute('SELECT target,count(*) FROM notify_waiting GROUP BY target').fetchall()}; out=[]
 for r in c.execute("SELECT t.id,t.name,t.enabled,t.failures,t.last_error,f.since,f.paused,f.tries,f.bad FROM notify_targets t LEFT JOIN notify_failing f ON f.target=t.id ORDER BY t.created").fetchall():
  n=wait.get(r['id'],0); where='Try again: Alerts and notifications, Your alert destinations'
  why='' if r['enabled'] else _nr_why(r['paused'],r['failures'],r['last_error'])
  if why:
   out.append((NR_PAUSED+r['id'],'warn',_cut(f"{r['name']} gets no alerts: the hub paused it because {why}. {where}",400)))
  elif r['enabled'] and r['since'] and not r['paused'] and (r['tries'] or r['bad']>1) and now-r['since']>=NR_SAY:
   out.append((NR_FAILING+r['id'],'warn',_cut(f"Alerts do not reach {r['name']} since {_nr_when(r['since'])} ({r['last_error'] or 'no answer'}); {n} alert{' waits' if n==1 else 's wait'} and the hub keeps trying. {where}",400)))
 return out
def nr_quiet(id):
 """Whether an alert's beginning is only shown, not sent out: a line that fails for a while says so in the portal; every destination would else
 hear of it once the line is back, together with what waited. A pause is sent (to the others)."""
 return id.startswith(NR_FAILING)
def nr_cleared(id):
 """The words when such an alert is over, '' for nothing to send."""
 if id.startswith(NR_FAILING): return ''
 with connect() as c: r=c.execute('SELECT name FROM notify_targets WHERE id=? AND enabled=1',(id[len(NR_PAUSED):],)).fetchone()
 return f"Resolved: alerts go to {r['name']} again" if r else ''
