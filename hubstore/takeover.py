"""Human and agent handoff (hub 1.185.0; TAKEOVER of the roadmap's longer-term features, docs/orchestration-roadmap.md; docs/takeover.md).

A person pauses an agent's board task at a checkpoint, works on it in the portal's editor and hands it back with the correction and new
instructions. It builds on watch and steer (hubstore/board_live.py), recovery drafts (hubstore/prompt_handoffs.py) and RUN-LIVE's leases:

- takeover_begin: the agent's run is stopped (a take over steer when its computer can be steered) and its lease is revoked in the same
  transaction, so that worker can no longer save, stage or report: the save fence (revisions._lease_fence) refuses it. Its unsaved work comes
  along: the recovery draft it last reported and the edits of a change it had staged (that change is withdrawn, kept in the session). The task
  is paused on the board, so nothing hands it out meanwhile.
- One writer at a time: the session has a lease with a token. Only the token's holder may edit; another tab or person gets the session only
  once the lease has lapsed (a disconnect), and then the old token is refused. Every edit is kept on the hub as it is made, so a disconnect
  loses nothing: whoever claims next finds the draft as it was.
- takeover_return: the correction (a diff against the task's revision) and the instructions go back to the board. The task is unpaused and
  waits in To do; the next worker's prompt carries the correction and the instructions (board.WORK_PROMPT_EXTRAS), so it starts from them.
  Nothing is saved to the project by the takeover itself.

New table only; plain SQL."""
import difflib, json, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project

TK_LEASE=600; TK_FILES=50; TK_FILE_MAX=512*1024; TK_PROMPT=20000; TK_NOTE=4000

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS tk_sessions(id TEXT PRIMARY KEY,task TEXT NOT NULL,project TEXT NOT NULL,handoff TEXT NOT NULL DEFAULT '',revision INTEGER NOT NULL,
  state TEXT NOT NULL,holder TEXT NOT NULL DEFAULT '',token_hash TEXT NOT NULL DEFAULT '',lease_until REAL NOT NULL DEFAULT 0,worker_draft TEXT NOT NULL DEFAULT '',
  staged TEXT NOT NULL DEFAULT '[]',files TEXT NOT NULL DEFAULT '{}',instructions TEXT NOT NULL DEFAULT '',diff TEXT NOT NULL DEFAULT '',created REAL NOT NULL,
  updated REAL NOT NULL,returned REAL,by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS tk_sessions_task ON tk_sessions(task,state);
 ''')

def _h(token): import hashlib; return hashlib.sha256(str(token).encode()).hexdigest()
def _who(actor):
 if not actor: return 'you'
 from hubstore.admins import admin_name
 return admin_name(actor)
def _session(c,id):
 r=c.execute('SELECT * FROM tk_sessions WHERE id=?',(id,)).fetchone()
 if not r: raise ValueError('No such takeover')
 return dict(r)
def _view(r,now,token_ok=False):
 files=json.loads(r['files'])
 return dict(id=r['id'],task=r['task'],project=r['project'],revision=r['revision'],state=r['state'],holder=r['holder'],
             lease_seconds=max(0,int(r['lease_until']-now)) if r['state']=='held' else 0,worker_draft=r['worker_draft'],staged=json.loads(r['staged']),
             files=sorted(files),instructions=r['instructions'],diff=r['diff'],created=r['created'],returned=r['returned'],yours=token_ok)

def takeover_begin(task: str,_actor=None):
 """Admin (portal, the owner's): take a running or waiting board task over. Its worker's lease is revoked at once (its saves and reports are
 refused from now on), its computer is told to stop, its unsaved work (recovery draft, staged change) comes into the takeover, and the task is
 paused on the board. Returns the takeover with a token: only the token's holder may edit until the lease lapses."""
 from hubstore import board
 now=time.time(); by=_who(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  t=c.execute('SELECT * FROM board_tasks WHERE id=?',(task,)).fetchone()
  if not t: raise ValueError('No such board task')
  if t['kind']!='task' or not t['project']: raise ValueError('Only a task with a project can be taken over')
  if t['status'] in ('done','cancelled'): raise ValueError('That task is finished')
  if c.execute("SELECT 1 FROM tk_sessions WHERE task=? AND state='held'",(task,)).fetchone(): raise ValueError('It is already taken over')
  from hubstore.cloud_agents import cloud_waits
  if cloud_waits(c,task): raise ValueError('It works in the cloud, so there is nothing here to take over. Stop waiting for it first')   # 1.247.0
  draft=''; staged=[]
  h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(t['handoff'],)).fetchone() if t['handoff'] and t['handoff']!='api' else None
  if h:
   if h['status'] in ('pending','claimed'):
    c.execute("UPDATE prompt_handoffs SET status='expired',lease_until=?,finished=?,detail=? WHERE id=?",(int(now)-1,now,'Taken over by '+by,h['id']))   # the fence refuses its saves from now
   w=c.execute('SELECT draft FROM worker_receipts WHERE handoff=? AND draft IS NOT NULL ORDER BY saved DESC LIMIT 1',(h['id'],)).fetchone()
   draft=(w['draft'] if w else '') or ''
   if h['worker_proposal']:
    p=c.execute('SELECT id,edits,state FROM change_proposals WHERE id=?',(h['worker_proposal'],)).fetchone()
    if p and p['state']=='open':
     staged=json.loads(p['edits'])
     c.execute("UPDATE change_proposals SET state='withdrawn',decided_by=?,updated=? WHERE id=?",('taken over by '+by,now,p['id']))
   live=c.execute('SELECT 1 FROM board_live WHERE handoff=?',(h['id'],)).fetchone()
   if live:
    from hubstore import board_live
    try: board_live.add_steer(c,dict(t),'takeover','',by,now)
    except Exception: pass
  rev=project(c,t['project'])['revision']
  c.execute('INSERT OR IGNORE INTO board_paused(task,at,by) VALUES(?,?,?)',(task,now,'takeover'))
  board._set(c,task,now,status='needs_you',handoff='',note=_cut(f'Taken over by {by}: hand it back from the takeover when the correction is ready',400))
  board._event(c,task,f'{by} took it over: the worker was stopped and can no longer save'+(' (its unsaved draft came along)' if draft else '')+(' (its staged change came along)' if staged else ''),now)
  sid='tk_'+secrets.token_hex(6); token=secrets.token_urlsafe(24)
  c.execute('INSERT INTO tk_sessions(id,task,project,handoff,revision,state,holder,token_hash,lease_until,worker_draft,staged,created,updated,by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (sid,task,t['project'],t['handoff'] or '',rev,'held',by,_h(token),now+TK_LEASE,draft,json.dumps(staged),now,now,by))
  r=_session(c,sid)
 return dict(_view(r,now,True),token=token)

def _hold(c,id,token,now):
 r=_session(c,id)
 if r['state']!='held': raise ValueError('This takeover was already handed back' if r['state']=='returned' else 'This takeover has ended')
 if not token or _h(token)!=r['token_hash']: raise PermissionError('Someone else holds this takeover now (or your token is old): claim it again once it is free')
 if r['lease_until']<=now: raise PermissionError('Your hold lapsed: claim the takeover again (your edits are kept)')
 return r

def takeover_claim(id: str,_actor=None):
 """Admin (portal): hold a takeover to edit it. Refused while someone else's hold is alive; once it lapses (a closed tab, a lost connection),
 a new token is given and the old one is refused. The draft is as it was left."""
 now=time.time(); by=_who(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=_session(c,id)
  if r['state']!='held': raise ValueError('This takeover has ended')
  if r['lease_until']>now: raise PermissionError(f"{r['holder']} holds it for another {int(r['lease_until']-now)} seconds")
  token=secrets.token_urlsafe(24)
  c.execute('UPDATE tk_sessions SET holder=?,token_hash=?,lease_until=?,updated=? WHERE id=?',(by,_h(token),now+TK_LEASE,now,id))
  r=_session(c,id)
 return dict(_view(r,now,True),token=token)

def takeover_heartbeat(id: str,token: str):
 """Admin (portal): keep holding a takeover while its editor is open (every minute or so)."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _hold(c,id,token,now)
  c.execute('UPDATE tk_sessions SET lease_until=?,updated=? WHERE id=?',(now+TK_LEASE,now,id))
 return dict(id=id,lease_seconds=TK_LEASE)

def takeover_edit(id: str,token: str,path: str,content: str | None=None,instructions: str | None=None):
 """Admin (portal): save one file of the correction (its whole new text; content null takes the file back to the task's revision) and/or the
 instructions for the next worker. Kept on the hub at once, so nothing is lost if the editor closes."""
 from hubstore.formats import clean_path
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_hold(c,id,token,now)
  files=json.loads(r['files'])
  if path:
   clean_path(path)
   if content is None: files.pop(path,None)
   else:
    if not isinstance(content,str) or len(content.encode())>TK_FILE_MAX: raise ValueError('content is the file\'s new text, up to 512 KiB')
    if path not in files and len(files)>=TK_FILES: raise ValueError(f'A correction changes up to {TK_FILES} files')
    files[path]=content
  ins=r['instructions']
  if instructions is not None:
   if not isinstance(instructions,str) or len(instructions)>TK_NOTE: raise ValueError(f'instructions are up to {TK_NOTE} characters')
   ins=instructions.strip()
  diff=_diff(c,r['project'],r['revision'],files)
  c.execute('UPDATE tk_sessions SET files=?,instructions=?,diff=?,lease_until=?,updated=? WHERE id=?',(json.dumps(files),ins,diff,now+TK_LEASE,now,id))
  r=_session(c,id)
 return _view(r,now,True)

def _diff(c,pid,rev,files):
 from hubstore.blobs import iter_blob
 man=_manifest(c,pid,rev) or {}
 out=[]
 for path in sorted(files):
  try: old=b''.join(iter_blob(man[path])).decode('utf-8') if path in man else ''
  except Exception: old=''
  new=files[path]
  if old==new: continue
  out+=difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+path if path in man else '/dev/null','b/'+path)
 return ''.join(out)

def takeover_return(id: str,token: str,instructions: str='',_actor=None):
 """Admin (portal): hand the task back: the correction (as a diff against the task's revision) and the instructions go to the next worker's
 prompt, the task is unpaused and waits in To do. Nothing is saved to the project here."""
 from hubstore import board
 now=time.time(); by=_who(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_hold(c,id,token,now)
  ins=(instructions or '').strip() or r['instructions']
  if len(ins)>TK_NOTE: raise ValueError(f'instructions are up to {TK_NOTE} characters')
  if not r['diff'] and not ins: raise ValueError('Make a correction or write instructions before handing it back')
  c.execute("UPDATE tk_sessions SET state='returned',instructions=?,returned=?,lease_until=0,token_hash='',updated=? WHERE id=?",(ins,now,now,id))
  c.execute("DELETE FROM board_paused WHERE task=? AND by='takeover'",(r['task'],))
  board._set(c,r['task'],now,status='todo',handoff='',note='')
  from hubstore.cloud_agents import cloud_asked
  cloud_asked(c,r['task'],now)   # 1.247.0: you sent it to the next worker (one of yours: a cloud agent would not get the correction)
  board._event(c,r['task'],f"{by} handed it back"+(f" with a correction to {len(json.loads(r['files']))} file(s)" if r['diff'] else '')+(' and instructions' if ins else ''),now)
  r=_session(c,id)
 return _view(r,now)

def takeover_cancel(id: str,_actor=None):
 """Admin (portal): end a takeover without a correction: the task is unpaused and waits in To do as it was (any holder's token is refused)."""
 from hubstore import board
 now=time.time(); by=_who(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_session(c,id)
  if r['state']!='held': raise ValueError('This takeover has ended')
  c.execute("UPDATE tk_sessions SET state='cancelled',lease_until=0,token_hash='',updated=? WHERE id=?",(now,id))
  c.execute("DELETE FROM board_paused WHERE task=? AND by='takeover'",(r['task'],))
  board._set(c,r['task'],now,status='todo',handoff='',note=''); board._event(c,r['task'],f'{by} ended the takeover without a correction',now)
 return dict(id=id,state='cancelled')

def takeover_get(id: str='',task: str=''):
 """Admin (portal): a takeover (by id, or the newest of a task), without its token: the files of the correction, the diff, the worker's
 draft and staged edits, who holds it and for how long."""
 now=time.time()
 with connect() as c:
  if id: r=_session(c,id)
  else:
   r=c.execute('SELECT * FROM tk_sessions WHERE task=? ORDER BY created DESC LIMIT 1',(task,)).fetchone()
   if not r: raise ValueError('This task was never taken over')
   r=dict(r)
 v=_view(r,now); v['file_texts']=json.loads(r['files']); return v

# ---- the next worker sees the correction ---------------------------------------------------------------------------------------------------
def _work_lines(c,t):
 """board.WORK_PROMPT_EXTRAS: a task handed back from a takeover carries the person's correction and instructions."""
 r=c.execute("SELECT * FROM tk_sessions WHERE task=? AND state='returned' ORDER BY returned DESC LIMIT 1",(t['id'],)).fetchone()
 if not r: return []
 lines=[f"A person ({r['holder']}) took this task over and handed it back. Start from their correction and follow their instructions."]
 if r['instructions']: lines+=['Their instructions:',r['instructions']]
 if r['diff']: lines+=[f"Their correction, against revision {r['revision']} (apply it first if the project does not have it yet):",_cut(r['diff'],TK_PROMPT)]
 return lines+['']
def _hook():
 from hubstore import board as _board
 if _work_lines not in _board.WORK_PROMPT_EXTRAS: _board.WORK_PROMPT_EXTRAS.append(_work_lines)
_hook()
