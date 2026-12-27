"""Watch and steer running board work (hub 1.122.0, client aihub-1.60.0; Erek, Dec 15: "Lets do the watch and steer next"; idea 18 of the
Dec 15 ideas: from the portal, see a running board task's terminal live, then nudge it, pause it, or step in and take over).

- While a computer runs board work it has claimed, its AI Hub client sends what the agent prints with prompt_handoff_live (a few lines at a
  time: every LIVE_FAST seconds while someone watches, every LIVE_SLOW otherwise). The hub cleans each piece with the same redaction it uses
  for task output and deploy logs (hubstore/redact.py), and a private key block that runs over two pieces is dropped whole; the client has
  already taken out the exact values of the project's secrets. Only the last LIVE_KEEP characters of a run are kept, and a run's text goes
  LIVE_DAYS after it ended.
- The task pop-up's Watch and steer box (static/js/board_live.js) reads it with board_live_get every two seconds while it is open. Whoever may
  read the task may watch it (on a hub for more than one person: the owner, co-owners, security admins and auditors; never a project member
  from their own page, which shows no board).
- board_steer sends the agent one of: nudge (a note: the client stops the run and carries the same conversation on with the note, or starts
  it again with the note where its agent cannot carry a conversation on), pause and resume (the agent's processes are stopped where they are,
  or the Docker worker's containers are paused; paused time does not count against the run's time limit, and a pause ends by itself after
  PAUSE_HOURS), and take over (the client stops the run and keeps its folder; the task goes to Needs you with the command that opens the
  agent in that folder: aihub.py task takeover --id ID). Steering is the owner's (and co-owners'): it changes what an agent does.
  Each one goes in the task's history and the audit trail.
- A client older than aihub-1.60.0 never sends a live view, so its work cannot be steered (board_steer says so).
- Hub 1.134.0 (hubstore/board_fast.py): Move to review sends a fifth steer, wrap (never through board_steer: board_task_set to_review): the
  client stops the agent and hands back what it has so far as a finished run. Only a client that says it can (prompt_handoff_live
  can=['wrap'], aihub-1.65.0 or newer; kept in board_live_can) gets one.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import re, secrets, time
from hubstore.db import connect
from hubstore.redact import redact

LIVE_KEEP=200_000; LIVE_PIECE=64*1024; LIVE_DAYS=2; LIVE_FAST=2; LIVE_SLOW=20; WATCHING=15; LIVE_FIRST=45; PAUSE_HOURS=2
NOTE_MAX=4000; STEERS_WAITING=5; STEER_KINDS=('nudge','pause','resume','takeover'); CAN_KINDS=('wrap','price','count','circles')   # circles: 1.267.0; wrap: hub 1.134.0; price, and count (it can start counting what the run uses now): 1.257.0
CIRCLE='circle'   # 1.267.0: the text of the pause, and of the wrap, for a run that goes in circles (hubstore/circles.py)
PRICE='price'   # 1.257.0: the text of the wrap steer of hubstore/cost_stops.py: stop, and nothing unfinished goes in by itself
STEER_RESULTS=('done','failed','taken_over')
_PK_BEGIN=re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----'); _PK_END=re.compile(r'-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_live(handoff TEXT PRIMARY KEY,task TEXT NOT NULL DEFAULT '',text TEXT NOT NULL DEFAULT '',total INTEGER NOT NULL DEFAULT 0,
  state TEXT NOT NULL DEFAULT 'running',in_key INTEGER NOT NULL DEFAULT 0,device TEXT NOT NULL DEFAULT '',client INTEGER NOT NULL DEFAULT 0,
  watched REAL NOT NULL DEFAULT 0,updated REAL NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS board_steers(id TEXT PRIMARY KEY,task TEXT NOT NULL,handoff TEXT NOT NULL,kind TEXT NOT NULL,text TEXT NOT NULL DEFAULT '',
  by_who TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT 'waiting',result TEXT NOT NULL DEFAULT '',created REAL NOT NULL,done REAL NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS board_steers_handoff ON board_steers(handoff,state);
 CREATE INDEX IF NOT EXISTS board_steers_task ON board_steers(task,created);
 CREATE TABLE IF NOT EXISTS board_live_can(handoff TEXT PRIMARY KEY,kinds TEXT NOT NULL DEFAULT '',updated REAL NOT NULL DEFAULT 0);
 ''')

def _clean(piece,in_key):
 """(the piece with secrets taken out, whether a private key block is still open at its end). A key block that started in an earlier piece is
 dropped up to its END line; one that has not ended yet is dropped to the end of this piece."""
 out=[]
 while piece:
  if in_key:
   m=_PK_END.search(piece)
   if not m: out.append('[redacted private key]'); piece=''; break
   out.append('[redacted private key]'); piece=piece[m.end():]; in_key=False; continue
  m=_PK_BEGIN.search(piece)
  if not m: out.append(piece); break
  out.append(piece[:m.start()]); in_key=True; piece=piece[m.end():]
 text=redact(''.join(out)).replace('[redacted private key][redacted private key]','[redacted private key]')
 return text,in_key

def _claimed(c,device_id,handoff_id):
 h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone()
 if not h or h['status']!='claimed' or h['claimed_by']!=device_id: raise ValueError('That prompt handoff is not yours to report on')
 if h['lease_until'] and h['lease_until']<=time.time(): raise ValueError('Task lease expired or revoked')
 return h

def live_prune(c,now=None):
 """Runs that ended (or went quiet) more than LIVE_DAYS ago go, with their finished steers."""
 cut=(now or time.time())-LIVE_DAYS*86400
 c.execute('DELETE FROM board_live WHERE updated<?',(cut,))
 c.execute("DELETE FROM board_steers WHERE created<? AND state!='waiting' AND state!='sent'",(cut,))
 c.execute('DELETE FROM board_live_can WHERE updated<?',(cut,))   # 1.134.0

def can(c,handoff,kind):
 """Hub 1.134.0: whether the client running this hand-off said it can act on this extra steer kind (wrap)."""
 r=c.execute('SELECT kinds FROM board_live_can WHERE handoff=?',(handoff,)).fetchone()
 return bool(r) and kind in r['kinds'].split(',')

live_can=can   # 1.257.0: under a name prompt_handoff_live's own `can` does not hide
def prompt_handoff_live(device_id,handoff_id: str,chunk: str='',state: str='',done: list | None=None,can: list | None=None,circle: dict | None=None):
 """Device (client aihub-1.60.0): what the agent on a handoff this computer has claimed printed since the last call (chunk, up to 64 KB; it is
 cleaned of secrets before it is kept), its state (running or paused), and the steers it has acted on (done: [{id, result done, failed or
 taken_over, detail}]). can (aihub-1.65.0, hub 1.134.0): the extra steer kinds it acts on (wrap: stop the agent and hand back what
 it has so far; hub 1.257.0: price, stop at its price, and count, start counting now). Returns the steers waiting for it ([{id, kind, text}]), count and
 count_must for work with a price limit (hubstore/cost_stops.py, cost_live), circle (aihub-1.98.0, hub 1.267.0): that the run repeats itself (hubstore/circles.py), whether someone is watching, and how often to call again."""
 if not isinstance(chunk,str): raise ValueError('chunk is text')
 if state not in ('','running','paused','ended'): raise ValueError('state is running, paused or ended')
 if done is not None and not isinstance(done,list): raise ValueError('done is a list')
 if can is not None and (not isinstance(can,list) or not all(isinstance(x,str) for x in can)): raise ValueError('can is a list of steer kinds')
 chunk=chunk[-LIVE_PIECE:]; now=time.time(); taken=None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); h=_claimed(c,device_id,handoff_id)
  if not c.execute('SELECT 1 FROM board_live WHERE handoff=?',(handoff_id,)).fetchone(): live_prune(c,now)
  t=c.execute('SELECT id FROM board_tasks WHERE handoff=?',(handoff_id,)).fetchone()
  c.execute("INSERT INTO board_live(handoff,task,device,client,updated) VALUES(?,?,?,1,?) ON CONFLICT(handoff) DO UPDATE SET client=1,device=excluded.device,"
            "task=CASE WHEN excluded.task='' THEN board_live.task ELSE excluded.task END",(handoff_id,t['id'] if t else '',device_id,now))
  row=c.execute('SELECT * FROM board_live WHERE handoff=?',(handoff_id,)).fetchone()
  text,in_key=row['text'],bool(row['in_key'])
  if can is not None:   # 1.134.0
   kinds=','.join(sorted({x for x in can if x in CAN_KINDS}))
   c.execute('INSERT INTO board_live_can(handoff,kinds,updated) VALUES(?,?,?) ON CONFLICT(handoff) DO UPDATE SET kinds=excluded.kinds,updated=excluded.updated',(handoff_id,kinds,now))
  if chunk:
   piece,in_key=_clean(chunk,in_key); text=(text+piece)[-LIVE_KEEP:]
   if piece.strip():
    from hubstore.board_pickup import progressed
    progressed(c,handoff_id,now)   # 1.141.0: the last time the agent printed something (the card's last progress)
  total=row['total']+(len(piece) if chunk else 0)
  c.execute('UPDATE board_live SET text=?,total=?,in_key=?,state=?,updated=? WHERE handoff=?',(text,total,int(in_key),state or row['state'],now,handoff_id))
  for d in done or []:
   if not isinstance(d,dict) or d.get('result') not in STEER_RESULTS: continue
   s=c.execute("SELECT * FROM board_steers WHERE id=? AND handoff=? AND state IN ('waiting','sent')",(str(d.get('id') or ''),handoff_id)).fetchone()
   if not s: continue
   detail=redact(str(d.get('detail') or ''))[:1000]
   c.execute('UPDATE board_steers SET state=?,result=?,done=? WHERE id=?',('failed' if d['result']=='failed' else 'done',detail,now,s['id']))
   _steer_event(c,s,d['result'],detail,now)
   if d['result']=='taken_over' and s['kind']=='takeover': taken=(s,detail)
  if taken: _taken_over(c,h,taken[0],taken[1],now)
  elif circle is not None and state!='ended':   # 1.267.0: the pause it leads to goes with this very answer
   from hubstore.circles import circle_seen
   circle_seen(c,handoff_id,circle,now)
  waiting=[dict(id=s['id'],kind=s['kind'],text=s['text']) for s in c.execute("SELECT * FROM board_steers WHERE handoff=? AND state IN ('waiting','sent') ORDER BY created",(handoff_id,))
           if s['kind']!='wrap' or s['text']!=PRICE or live_can(c,handoff_id,PRICE)]   # 1.257.0: a client that does not know it would hand a half change back as finished work
  c.execute("UPDATE board_steers SET state='sent' WHERE handoff=? AND state='waiting'",(handoff_id,))
  watching=row['watched']>now-WATCHING
  from hubstore.cost_stops import cost_live
  more=cost_live(c,handoff_id,now)   # 1.257.0: count this run from here on, when its task got a price limit
 if taken: _wake()
 return {'steers':[] if taken else waiting,'watching':watching,'every':LIVE_FAST if watching or waiting else LIVE_SLOW,'pause_hours':PAUSE_HOURS,**more}

def _wake():
 from hubstore import board
 board.BOARD_WAKE.set()

def _steer_event(c,s,result,detail,now):
 if not s['task']: return   # 1.241.0: a message of a conversation that a person stopped (hubstore/talks.py), no board task
 from hubstore import board
 from hubstore.circles import circle_steered
 if circle_steered(c,s,result,detail,now): return   # 1.267.0
 what={'nudge':'The note reached the agent','pause':'The agent is paused','resume':'The agent goes on','takeover':'The agent stopped for you to take over',
  'wrap':'The agent stopped and handed back what it has so far, for review'}[s['kind']]
 if s['kind']=='wrap' and s['text']==PRICE:   # 1.257.0
  board._event(c,s['task'],'The agent had ended by itself before it could be stopped at its price' if result=='failed' else 'The agent stopped at its price'); return
 if result=='failed': what={'nudge':'The note could not reach the agent','pause':'The agent could not be paused','resume':'The agent could not be resumed',
  'takeover':'The agent could not be stopped for you','wrap':'The agent could not be stopped to move it to review, so it goes on and is reviewed when it finishes'}[s['kind']]
 board._event(c,s['task'],what+(': '+detail[:300] if detail else ''),now)
 if s['kind']=='wrap' and result=='failed':   # 1.134.0: it goes on, so its note no longer says it is wrapping up
  from hubstore.board_fast import WRAPPING
  c.execute('UPDATE board_tasks SET note=? WHERE id=? AND note=?',('',s['task'],WRAPPING))
  c.execute('DELETE FROM board_early WHERE task=? AND handoff=?',(s['task'],s['handoff']))

def _taken_over(c,h,s,detail,now):
 """The client stopped the run and kept its folder: the work is no longer out, and the task waits in Needs you for the person who took it."""
 from hubstore import board
 c.execute("UPDATE prompt_handoffs SET status='cancelled',finished=?,detail=? WHERE id=? AND status='claimed'",(now,'Taken over by a person' if s['task'] else 'Stopped',h['id']))
 r=c.execute('SELECT * FROM board_tasks WHERE handoff=?',(h['id'],)).fetchone()
 if not r: return
 note=f"Taken over by {s['by_who'] or 'you'}. "+(detail or f"Continue it by hand on that computer: aihub.py task takeover --id {h['id']}")
 board._set(c,r['id'],now,status='needs_you',handoff='',note=board._cut(note,board.NOTE_MAX))

def _task_for(c,device_id,task):
 from hubstore import board
 r=c.execute('SELECT * FROM board_tasks WHERE id=?',(task,)).fetchone()
 mine=board._readable(c,device_id)
 if not r or (mine is not None and r['project'] and r['project'] not in mine): raise ValueError('No such board task')
 return r

def live_view(c,r):
 """For a task's view: {out, state, steerable, why} about its work out now, or None when none is out."""
 if r['kind']!='task' or not r['handoff'] or r['status'] not in ('underway','review'): return None
 from hubstore.cloud_agents import cloud_handoff
 if cloud_handoff(c,r['handoff']): return None   # 1.247.0: it runs at the provider: the task's cloud part has its page and Stop
 h=c.execute('SELECT status,claimed FROM prompt_handoffs WHERE id=?',(r['handoff'],)).fetchone()
 row=c.execute('SELECT state,client FROM board_live WHERE handoff=?',(r['handoff'],)).fetchone()
 claimed=bool(h and h['status']=='claimed')
 why='' if claimed and row and row['client'] else ('Not started on a computer yet' if not claimed else
  'It has just started: the computer has not told the hub yet that it can be watched. Try again in half a minute' if time.time()-(h['claimed'] or 0)<LIVE_FIRST else   # 1.329.0: it said here that the client was too old
  "This computer's AI Hub client sends no live view (it needs aihub-1.60.0 or later: aihub.py update)")
 return dict(out=True,state=row['state'] if row else '',steerable=not why,why=why,wrap=bool(not why and can(c,r['handoff'],'wrap')))   # wrap: 1.134.0

def board_live_get(device_id='web',task: str='',after: int=0):
 """Admin (portal; whoever may read the task): its work out now as the agent prints it. after: how much of it you already have (the total
 the last call gave); text is what came since (or the last part kept, with cut true, when more came than is kept). Also its state (running,
 paused, ended), whether it can be steered (and why not), and its steers, newest first. Calling it tells the computer someone is watching."""
 if not isinstance(after,int) or after<0: after=0
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_task_for(c,device_id,task)
  v=live_view(c,r) or dict(out=False,state='',steerable=False,why='No work of this task is out now')
  row=c.execute('SELECT * FROM board_live WHERE handoff=?',(r['handoff'],)).fetchone() if r['handoff'] else None
  if r['handoff'] and v['out']:
   c.execute("INSERT INTO board_live(handoff,task,watched,updated) VALUES(?,?,?,?) ON CONFLICT(handoff) DO UPDATE SET watched=excluded.watched",(r['handoff'],r['id'],now,now))
  steers=[dict(id=s['id'],kind=s['kind'],text=s['text'],by=s['by_who'],state=s['state'],result=s['result'],at=s['created'],done=s['done'] or None)
          for s in c.execute('SELECT * FROM board_steers WHERE task=? ORDER BY created DESC LIMIT 20',(r['id'],))]
 total=row['total'] if row else 0; text=row['text'] if row else ''
 start=total-len(text); cut=after<start
 if after>total: after=0; cut=start>0
 piece=text[max(0,after-start):] if not cut else text
 return dict(task=r['id'],handoff=r['handoff'] if v['out'] else '',text=piece,total=total,cut=cut,state=v['state'] or (row['state'] if row else ''),
             steerable=v['steerable'],why=v['why'],steers=steers,every=LIVE_FAST)

def steer_note(text):
 note=text.strip() if isinstance(text,str) else ''
 if not note or len(note)>NOTE_MAX: raise ValueError(f'A nudge needs a note for the agent, up to {NOTE_MAX} characters')
 if redact(note)!=note: raise ValueError('That note looks like it holds a secret (a key, token or password): leave it out')
 return note
def board_steer(task: str,kind: str,text: str='',_actor=None):
 """Admin (portal, the owner's): steer a task's work out now on a computer. kind: nudge (text: a note the agent gets now; it carries on with
 it), pause, resume, or takeover (the agent stops, its folder stays, and the task waits in Needs you with the command that opens it there).
 The computer acts on it within a few seconds; board_live_get shows when it has."""
 from hubstore import board
 from hubstore.admins import admin_name
 if kind not in STEER_KINDS: raise ValueError('kind is nudge, pause, resume or takeover')
 note=steer_note(text) if kind=='nudge' else ''
 by=admin_name(_actor) if _actor else 'you'
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_task_for(c,'web',task)
  v=live_view(c,r)
  if not v: raise ValueError('No work of this task is out on a computer now')
  if not v['steerable']: raise ValueError(v['why'])
  open_=c.execute("SELECT kind,text FROM board_steers WHERE handoff=? AND state IN ('waiting','sent') ORDER BY created",(r['handoff'],)).fetchall()
  if len(open_)>=STEERS_WAITING: raise ValueError('The computer has not acted on the last few yet: wait a moment')
  if any(o['kind']=='takeover' for o in open_): raise ValueError('It is already being stopped for you to take over')
  if kind=='pause' and (v['state']=='paused' or any(o['kind']=='pause' for o in open_)): raise ValueError('It is already paused')
  if kind=='resume' and v['state']!='paused' and not any(o['kind']=='pause' for o in open_): raise ValueError('It is not paused')
  if any(o['kind']=='wrap' for o in open_): raise ValueError('It is being stopped at its price' if any(o['text']==PRICE for o in open_) else 'It is being stopped, because it went in circles' if any(o['text']==CIRCLE for o in open_) else 'It is being moved to review')   # 1.134.0
  sid=add_steer(c,r,kind,note,by,now)
 return {'id':sid,'task':r['id'],'kind':kind,'state':'waiting'}

def add_steer(c,r,kind,note,by,now):
 """Queue a steer for the computer running r's work, with its line in the task's history. Returns its id."""
 from hubstore import board
 from hubstore.circles import circle_added
 circle_added(c,r['handoff'],kind,note,now)   # 1.267.0
 sid='st_'+secrets.token_hex(8)
 c.execute('INSERT INTO board_steers(id,task,handoff,kind,text,by_who,created) VALUES(?,?,?,?,?,?,?)',(sid,r['id'],r['handoff'],kind,note,by,now))
 who='You' if by=='you' else by
 board._event(c,r['id'],{'nudge':f'{who} nudged the agent: '+board._cut(note,300),'pause':'It goes on in circles: the agent is told to pause' if note==CIRCLE else f'{who} paused the agent','resume':f'{who} let the agent go on',
  'takeover':f'{who} took it over: the agent stops and keeps its folder',
  'wrap':'Its price limit is reached: the agent is told to stop' if note==PRICE else ('The agent' if by=='the hub' else f'{who} stopped it, because it went in circles: the agent')+' is told to stop' if note==CIRCLE else f'{who} moved it to review: the agent stops and hands back what it has so far'}[kind],now)
 return sid
