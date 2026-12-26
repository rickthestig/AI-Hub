"""Who has the work, and finished work moved on at once (hub 1.141.0; orchestration roadmap, P0 "pickup, completion and fallback continuity",
Codex, Dec 16; Erek: "start work on the items in both").

- Each open board card carries `pickup`: the phase its work is in, apart from the column it sits in. To do splits into waiting for the tasks
  it depends on (naming them), paused, waiting for your OK, waiting for a free agent and waiting to try again after a failed try (with the
  reason and, when every agent is out of usage, when the first one resets). Work out splits into dispatched (sent, nobody has taken it yet:
  a sent hand-off is not proof of pickup), claimed (a computer took it and has not started), running, finalizing (its answer is in and the
  board is moving it on), waiting for its item's batch review, waiting for a reviewer and being reviewed. With them: when it was sent, who
  took it and when, its last heartbeat (a lease renewal), its last meaningful progress (what the agent printed, from watch and steer), the
  model it asked for and that model's provider.
- Two board settings raise an alert once per hand-off: unclaimed_alert_minutes (sent and nobody has taken it) and stalled_alert_minutes
  (taken, and no heartbeat or output since). 0 turns one off. An alert only tells: the check-in (checkin_minutes) still decides when
  unclaimed work goes to another agent, and work a computer holds on a live lease is never handed out a second time.
- A board task's answer wakes the board at once (prompt_handoff_reply sets BOARD_WAKE through `wake_for`), so it moves to Review in the
  same second instead of at the next 15-second look, and the portal asks for `board_stamp` every few seconds and redraws the board only when
  it changed. board_timings keeps how long each step took (sent to taken, taken to answered, answered to moved on, moved on to first shown
  in the portal), so the p95 the roadmap asks for can be read (board_pickup_timings).

New tables only; plain SQL (SQLite and PostgreSQL)."""
import hashlib, json, re, time
from hubstore.db import connect

TIMINGS_DAYS=30; TIMINGS_KEEP=20000; SHOWN_WITHIN=3600
PHASES=dict(blocked='Waits for the tasks it depends on',paused='Paused',needs_yes='Waits for your OK',needs_folder='Waits for your OK on a folder',waiting='Waits for a free agent',
 retry='Waits to try again',dispatched='Sent: not taken yet',claimed='Taken: not started yet',running='Running',finalizing='Finished: moving on',
 waiting_batch='Waits for its item\'s review',review_queue='Waits for a reviewer',reviewing='Being reviewed',leader='With the leader')
TIMING_KINDS=('pickup','work','collect','shown')
# 1.154.0 (Work Log P0, "distinguish silence from a lost worker"): quiet work on a healthy lease is told apart from a worker that stopped
# checking in. A build, an install or a test run may print nothing for a while: the last thing the agent printed shows it (BUILDING), or the
# agent says so itself with a line "AIHUB-QUIET <minutes>" (at most QUIET_MAX), and the quiet warning waits that much longer.
BUILDING=re.compile(r'(?i)\b(?:build(?:ing)?|compil\w*|install\w*|npm (?:ci|install)|pip install|uv sync|docker (?:build|pull)|pull(?:ing)?|'
 r'download\w*|running (?:the )?tests?|pytest|unittest|test suite|cargo (?:build|test)|go test|webpack|vite build|tsc)\b')
QUIET_MARK=re.compile(r'AIHUB-QUIET[ :]+(\d{1,4})')
QUIET_MAX=240

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_pickup_alerts(handoff TEXT NOT NULL,kind TEXT NOT NULL,task TEXT NOT NULL DEFAULT '',at REAL NOT NULL,PRIMARY KEY(handoff,kind));
 CREATE TABLE IF NOT EXISTS board_timings(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,handoff TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,
  at REAL NOT NULL,seconds REAL NOT NULL,shown REAL);
 CREATE INDEX IF NOT EXISTS board_timings_kind ON board_timings(kind,at);
 CREATE INDEX IF NOT EXISTS board_timings_task ON board_timings(task);
 CREATE TABLE IF NOT EXISTS board_progress(handoff TEXT PRIMARY KEY,at REAL NOT NULL);
 ''')

def _provider(model):
 """The provider of a model name as a worker asks for it: the part before '/' (deeprelay/..., vibe/...), codex, claude, or ''."""
 m=(model or '').strip().lower()
 if '/' in m: return m.split('/',1)[0]
 for p in ('codex','claude','opencode'):
  if m.startswith(p): return p
 return ''

def _hand(c,handoff):
 if not handoff or handoff=='api': return None
 return c.execute('SELECT status,claimed_by,claimed,created,progress,lease_ttl,lease_until,model,finished,to_device,routed_to FROM prompt_handoffs WHERE id=?',(handoff,)).fetchone()

def _computer(c,h):
 """1.239.0: the name of the computer (or app) that has this hand-off, or that it was sent to; '' when it may go anywhere."""
 from hubstore.formats import _pc
 from hubstore.prompt_handoffs import _target_label
 to=h['claimed_by'] or h['routed_to'] or h['to_device'] or ''
 if not to: return ''
 r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(to,)).fetchone()
 name=_target_label(c,_pc(r['fingerprint']) if r and r['fingerprint'] else to)
 return name[:-11] if name.endswith(' (computer)') else name
def _blocking(c,t):
 try: deps=json.loads(t['depends'] or '[]')
 except ValueError: deps=[]
 if not deps: return []
 rows=c.execute(f"SELECT id,title,status,stage FROM board_tasks WHERE id IN ({','.join('?'*len(deps))})",deps).fetchall()
 found={r['id']:r for r in rows}
 out=[]
 for d in deps:
  r=found.get(d)
  if r is None: continue   # 1.228.0: a deleted task is not waited for (board._unfinished)
  if r['status']=='done' or (r['status']=='review' and r['stage']=='batch'): continue
  out.append(dict(id=r['id'],title=r['title'],status=r['status']))
 return out

def _signs(c,t,h):
 """(last heartbeat, last meaningful progress) of the work out now, as times or None. A heartbeat is a lease renewal or the client's live
 view checking in (every LIVE_SLOW seconds, with output or not); progress is the last time the agent printed something."""
 beat=h['lease_until']-h['lease_ttl'] if h and h['lease_ttl'] and h['lease_until'] else None
 live=c.execute('SELECT updated FROM board_live WHERE handoff=?',(t['handoff'],)).fetchone() if t['handoff'] else None
 if live and live['updated'] and (beat is None or live['updated']>beat): beat=live['updated']
 row=c.execute('SELECT at FROM board_progress WHERE handoff=?',(t['handoff'],)).fetchone() if t['handoff'] else None
 return beat,(row['at'] if row else None)

def progressed(c,handoff,now):
 """watch and steer: the agent printed something new for this hand-off (hubstore/board_live.prompt_handoff_live)."""
 c.execute('INSERT INTO board_progress(handoff,at) VALUES(?,?) ON CONFLICT(handoff) DO UPDATE SET at=excluded.at',(handoff,now))

FOLDER_NEXT='Open the task and press Allow or Decline beside the folder it asks for (also in Settings, Approvals)'
def pickup_view(c,t,now=None,s=None,paused='',failure=None,folder=False):
 """The pickup phase of one board task or item (dict), or None once it is done or cancelled. s: the board settings (for the alert
 thresholds); paused: why it is paused ('' when it is not); failure: its last failed try ({at, who, text}) or None; folder (1.323.0): it waits for
 a person's yes on a folder. needs_you and next say that it waits for a person, and what to press."""
 now=now or time.time()
 if t['status'] in ('done','cancelled','needs_you'): return None
 h=_hand(c,t['handoff']); out=dict(phase='',label='',since=None,sent=t['sent'] if t['handoff'] else None,taken_by='',computer='',taken=None,heartbeat=None,
  progress=None,model='',provider='',blocking=[],retry_reason='',retry_at=None,alert='',lease='',quiet_for=None,quiet_allowed=None,needs_you=False,next='')
 if h:
  out['model']=h['model'] or ''; out['provider']=_provider(h['model']); out['computer']=_computer(c,h)
 if t['status']=='todo':
  if t['needs_yes']: out.update(phase='needs_yes',needs_you=True,next='Open the task and press Approve')
  elif paused: out['phase']='paused'
  elif folder: out.update(phase='needs_folder',needs_you=True,next=FOLDER_NEXT)   # 1.323.0: it said that it waits for a free agent
  else:
   blocking=_blocking(c,t) if t['kind']=='task' else []
   if blocking: out.update(phase='blocked',blocking=blocking)
   elif failure and t['tries']:
    out.update(phase='retry',retry_reason=failure.get('text','')[:300],since=failure.get('at'))
    if 'out of usage' in (t['note'] or '') or 'low on usage' in (t['note'] or ''):
     rs=[r[0] for r in c.execute('SELECT resets FROM usage_levels WHERE resets>?',(now,))]+[r[0] for r in c.execute('SELECT resets FROM usage_reports WHERE resets>?',(now,))]
     if rs: out['retry_at']=min(rs)
   else: out['phase']='waiting'
  out['since']=out['since'] or t['updated']
 elif t['status']=='review' and t['stage']=='batch':   # finished; the item's one review waits for its other tasks, named here
  out.update(phase='waiting_batch',since=t['updated'])
  if t['product']: out['blocking']=[dict(id=r['id'],title=r['title'],status=r['status']) for r in c.execute(
   "SELECT id,title,status FROM board_tasks WHERE product=? AND kind='task' AND id<>? AND status NOT IN ('done','cancelled') AND NOT (status='review' AND stage='batch') ORDER BY created",
   (t['product'],t['id']))][:10]
 elif t['handoff']=='api': out.update(phase='leader',since=t['sent'])
 elif not t['handoff'] and t['kind']=='product' and t['status']=='underway': return None   # its tasks carry their own
 elif not t['handoff']: out.update(phase='review_queue' if t['status']=='review' else 'waiting',since=t['updated'])
 elif not h or h['status'] in ('cancelled','expired','declined'): out.update(phase='finalizing',since=h['finished'] if h else t['updated'])
 elif h['status']=='pending': out.update(phase='dispatched',since=h['created'])
 elif h['status'] in ('answered','failed'): out.update(phase='finalizing',since=h['finished'])
 else:
  beat,progress=_signs(c,t,h)
  started=bool(progress) or h['progress'] in ('running','heartbeat') or bool(beat and h['claimed'] and beat>h['claimed']+1)
  review=t['stage']=='review'
  out.update(phase=('reviewing' if review else 'running') if started else 'claimed',since=h['claimed'],taken_by=h['claimed_by'] or '',taken=h['claimed'],
   heartbeat=beat,progress=progress)
  out.update(_quiet(c,t,h,beat,progress,now,s))   # 1.154.0: lease health apart from time since progress
 out['label']=PHASES.get(out['phase'],'')
 if s: out['alert']=_alert(out,s,now)
 return out

def _quiet(c,t,h,beat,progress,now,s):
 """lease (healthy, late: no heartbeat for the stalled threshold, lost: the lease ran out, or '' when the client sends none), quiet_for
 (seconds since it last printed, or since it was taken) and quiet_allowed (seconds of quiet allowed before the quiet warning: the board's
 quiet_alert_minutes, longer during a build or as the agent announced). quiet_for is None when its client sends no live view."""
 st=(s or {}).get('stalled_alert_minutes',0)
 lease=''
 if h['lease_until'] and h['lease_until']<now: lease='lost'
 elif beat: lease='late' if st and now-beat>=st*60 else 'healthy'
 live=c.execute('SELECT text,client FROM board_live WHERE handoff=?',(t['handoff'],)).fetchone() if t['handoff'] else None
 from hubstore.circles import circle_paused
 if live and circle_paused(c,t['handoff']): live=None   # 1.267.0: it waits for its owner
 if not live or not live['client']: return dict(lease=lease,quiet_for=None,quiet_allowed=None)
 last=progress or h['claimed'] or now
 allowed=(s or {}).get('quiet_alert_minutes',0)*60
 tail=(live['text'] or '')[-2000:]
 marks=QUIET_MARK.findall(tail)
 if allowed and marks: allowed=max(allowed,min(int(marks[-1]),QUIET_MAX)*60)
 elif allowed:
  lines=[x for x in tail.splitlines() if x.strip()]
  if lines and BUILDING.search(lines[-1]): allowed*=2
 return dict(lease=lease,quiet_for=max(0,now-last),quiet_allowed=allowed or None)
def _alert(p,s,now):
 """'unclaimed' or 'stalled' once the board's thresholds pass, else ''. Work whose client sends neither a lease heartbeat nor a live view
 (an AI Hub client older than aihub-1.60.0 with leases off) cannot be judged, so it is never called stalled."""
 un=s.get('unclaimed_alert_minutes',0); st=s.get('stalled_alert_minutes',0)
 if p['phase']=='dispatched' and un and p['since'] and now-p['since']>=un*60: return 'unclaimed'
 if p['phase'] in ('claimed','running','reviewing') and st and p['heartbeat'] and now-p['heartbeat']>=st*60: return 'stalled'
 if p['phase'] in ('running','reviewing') and p.get('lease')!='lost' and p.get('quiet_allowed') and p.get('quiet_for') is not None and p['quiet_for']>=p['quiet_allowed']:
  return 'quiet'   # 1.154.0: checking in, but printing nothing: a warning only, never a second claim
 return ''

def pickup_alerts(c,s,now,label=lambda c,t:''):
 """Board tick: alert once per hand-off that has passed a threshold. Returns how many alerts went."""
 from hubstore.notify_send import notify_event
 from hubstore.places import place_task
 if not (s.get('unclaimed_alert_minutes') or s.get('stalled_alert_minutes') or s.get('quiet_alert_minutes')): return 0
 sent=0
 for t in c.execute("SELECT * FROM board_tasks WHERE status IN ('underway','review') AND handoff NOT IN ('','api')").fetchall():
  p=pickup_view(c,t,now,s)
  if not p or not p['alert']: continue
  if c.execute('SELECT 1 FROM board_pickup_alerts WHERE handoff=? AND kind=?',(t['handoff'],p['alert'])).fetchone(): continue
  c.execute('INSERT INTO board_pickup_alerts(handoff,kind,task,at) VALUES(?,?,?,?)',(t['handoff'],p['alert'],t['id'],now))
  mins=int((p['quiet_for'] if p['alert']=='quiet' else now-(p['since'] if p['alert']=='unclaimed' else p['heartbeat']))//60)
  who=label(c,t) or 'the agent'
  if p['alert']=='unclaimed': text=f"Sent to {who} {mins} minutes ago and nobody has taken it yet"
  elif p['alert']=='quiet': text=f"{who} still checks in, but has printed nothing for {mins} minutes: it may be stuck on a long step (it is not handed out again)"
  else: text=f"{who} took it and has not checked in for {mins} minutes"
  c.execute('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',(t['id'],now,text))
  notify_event('board','Board work '+{'unclaimed':'not picked up','quiet':'quiet for a long time'}.get(p['alert'],'stalled'),f"{t['title']}: {text}",open=place_task(t['id']))
  sent+=1
 c.execute('DELETE FROM board_pickup_alerts WHERE at<?',(now-TIMINGS_DAYS*86400,))
 c.execute("DELETE FROM board_progress WHERE handoff NOT IN (SELECT handoff FROM board_tasks WHERE status IN ('underway','review'))")
 return sent

# ---- moving finished work on promptly, and how long each step took ----
def wake_for(c,handoff_id):
 """Whether a hand-off is a board task's (its answer should wake the board at once)."""
 return bool(c.execute('SELECT 1 FROM board_tasks WHERE handoff=? LIMIT 1',(handoff_id,)).fetchone())

def wake(handoff_id):
 """After a hand-off's answer is saved: wake the board when it is a board task's. Never raises."""
 try:
  with connect() as c: mine=wake_for(c,handoff_id)
  if mine:
   from hubstore.board import BOARD_WAKE
   BOARD_WAKE.set()
  return mine
 except Exception: return False

def record(c,task,handoff,kind,seconds,now):
 if kind not in TIMING_KINDS or seconds is None or seconds<0: return
 c.execute('INSERT INTO board_timings(task,handoff,kind,at,seconds) VALUES(?,?,?,?,?)',(task,handoff or '',kind,now,float(seconds)))

def record_collect(c,t,now):
 """_collect moved a task on after its answer: sent to taken (pickup), taken to answered (work), answered to moved on (collect)."""
 h=c.execute('SELECT created,claimed,finished FROM prompt_handoffs WHERE id=?',(t['handoff'],)).fetchone() if t['handoff'] else None
 if not h or not h['finished']: return
 if h['claimed']: record(c,t['id'],t['handoff'],'pickup',h['claimed']-h['created'],now); record(c,t['id'],t['handoff'],'work',h['finished']-h['claimed'],now)
 record(c,t['id'],t['handoff'],'collect',now-h['finished'],now)

def mark_shown(now=None,seen=None):
 """The portal drew the board: the moves it had not shown yet are shown now (moved on to shown). seen (1.155.0): {task id: the updated time
 of the card the browser drew}; only a move of one of those tasks, made no later than the card it drew, counts as shown."""
 now=now or time.time()
 try:
  with connect() as c:
   rows=c.execute("SELECT id,task,at,seconds FROM board_timings WHERE kind='collect' AND shown IS NULL AND at>?",(now-SHOWN_WITHIN,)).fetchall()
   if seen is not None: rows=[r for r in rows if r['task'] in seen and seen[r['task']]+1>=r['at']]
   for r in rows:
    c.execute('UPDATE board_timings SET shown=? WHERE id=?',(now,r['id']))
    c.execute("INSERT INTO board_timings(task,handoff,kind,at,seconds) SELECT task,handoff,'shown',?,? FROM board_timings WHERE id=?",(now,r['seconds']+(now-r['at']),r['id']))
   if rows:
    old=c.execute('SELECT id FROM board_timings ORDER BY id DESC LIMIT 1 OFFSET ?',(TIMINGS_KEEP,)).fetchone()
    if old: c.execute('DELETE FROM wl_sums WHERE task IN (SELECT task FROM board_timings WHERE id<=?)',(old[0],)); c.execute('DELETE FROM board_timings WHERE id<=?',(old[0],))   # 1.275.0: what the Work Log keeps was made from them too (hubstore/work_sum.py)
   return len(rows)
 except Exception: return 0

def _pct(xs,q):
 if not xs: return None
 xs=sorted(xs); i=min(len(xs)-1,max(0,int(round(q*(len(xs)-1)))))
 return round(xs[i],2)

def board_pickup_timings(days: int=7):
 """Admin: how long board work took at each step over the last `days` days (1 to 30): pickup (sent to taken), work (taken to answered),
 collect (answered to moved on by the board) and shown (answered to first drawn in a connected portal; the roadmap's target is a p95 under
 five seconds). Each with count, median and p95 in seconds."""
 if isinstance(days,bool) or not isinstance(days,int) or not 1<=days<=TIMINGS_DAYS: raise ValueError(f'days is 1 to {TIMINGS_DAYS}')
 since=time.time()-days*86400; out={}
 with connect() as c:
  for k in TIMING_KINDS:
   xs=[r[0] for r in c.execute('SELECT seconds FROM board_timings WHERE kind=? AND at>?',(k,since))]
   out[k]=dict(count=len(xs),median=_pct(xs,0.5),p95=_pct(xs,0.95))
 return dict(days=days,steps=out,target_shown_p95=5)

def board_stamp(device_id='web',project_id: str=''):
 """Portal: a short stamp of the board's state (cheap to ask every few seconds); the board is drawn again only when it changes."""
 if not isinstance(project_id,str): raise ValueError('project_id must be text')
 with connect() as c:
  a=c.execute('SELECT count(*),max(updated) FROM board_tasks').fetchone()
  b=c.execute("SELECT count(*),max(COALESCE(h.claimed,0)),max(COALESCE(h.finished,0)),count(g.handoff) FROM board_tasks t "
   "JOIN prompt_handoffs h ON h.id=t.handoff LEFT JOIN board_progress g ON g.handoff=t.handoff WHERE t.status IN ('underway','review')").fetchone()
  own=c.execute('SELECT count(*),max(seq) FROM board_places').fetchone()   # 1.239.0: a place given by hand
  pend=c.execute("SELECT count(*) FROM board_tasks t JOIN prompt_handoffs h ON h.id=t.handoff WHERE t.status IN ('underway','review') AND (h.status='pending' OR h.progress='running')").fetchone()[0]
 raw=repr((tuple(a),tuple(b),tuple(own),pend,int(time.time()//60)))   # the minute: ages and alerts move on (heartbeats alone do not redraw the board)
 return dict(stamp=hashlib.sha256(raw.encode()).hexdigest()[:16])

def board_shown(device_id='web',cards: list | None=None):
 """Portal (1.155.0): the browser drew these board cards ([{id, updated}], up to 500): the moves to them it had not shown yet count as shown
 now, so the shown timing measures the update the browser actually rendered."""
 if not isinstance(cards,list) or len(cards)>500: raise ValueError('cards is a list of up to 500 {id, updated}')
 seen={}
 for x in cards:
  if isinstance(x,dict) and isinstance(x.get('id'),str) and isinstance(x.get('updated'),(int,float)) and not isinstance(x.get('updated'),bool): seen[x['id']]=float(x['updated'])
 return dict(marked=mark_shown(seen=seen))
