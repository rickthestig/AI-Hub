"""Complete releases before deploying (hub 1.154.0; Work Log P0, "publish complete releases"; docs/verified-outcomes.md).

A change saved in parts says so in each save's summary ("part 1 of 3", "part 2 of 3", ...; the hub's own rule for agents). Files left out of
r640 and r646, and from the provenance release, needed later saves because an early part was deployed on its own. Now:

- Each part stays a revision of its own, so an intermediate checkpoint can always be read back or restored.
- What a part sends to the project's home computers waits (tasks.GATES, the same hold the checks before going live use) until the final part
  is saved. The final part may name the files the whole change must hold, with a line "Expected files: a.py, b.md" in its summary or next
  steps; each must be in the assembled revision. A part that never came, or an expected file that is missing, keeps the deploy waiting and
  tells the owner once; the owner can still send it from Settings, Approvals.
- The checks before going live (hubstore/live_checks.py) then run on the assembled revision as on any other, and hold it until they pass.
- While parts still come (the last one under PARTS_QUIET seconds ago), nothing is asked of anybody: the waiting deploy is listed apart in
  Settings, Approvals ("Still coming in", with a button to send it early) and is in no count, and an owner whose deploys always wait for a yes
  is alerted once the change is whole, not at its first part (hub 1.241.1).
- A series nobody finished in PARTS_HOURS hours is marked expired: the owner hears once, and later saves are not held by it.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, re, secrets, time
from hubstore import deploys as _deploys, tasks as _tasks
from hubstore.approvals import DEPLOY_NOTES, SELF_GOING
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest
from hubstore.notify_send import notify_event
from hubstore.places import place_project
from hubstore.save_hooks import register_after

RP_RE=re.compile(r'\bpart\s+(\d{1,2})\s+of\s+(\d{1,2})\b',re.I)
RP_EXPECTED=re.compile(r'(?im)^\s*expected files?\s*:\s*(.+)$')
PARTS_HOURS=12; PARTS_QUIET=3600; RP_EXPECTED_MAX=200

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS release_parts(id TEXT PRIMARY KEY,project TEXT NOT NULL,who TEXT NOT NULL DEFAULT '',total INTEGER NOT NULL,
  parts TEXT NOT NULL DEFAULT '{}',expected TEXT NOT NULL DEFAULT '[]',state TEXT NOT NULL DEFAULT 'open',why TEXT NOT NULL DEFAULT '',
  first_rev INTEGER NOT NULL,last_rev INTEGER NOT NULL,created REAL NOT NULL,updated REAL NOT NULL,alerted INTEGER NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS release_parts_project ON release_parts(project,state);
 CREATE TABLE IF NOT EXISTS release_part_holds(task TEXT PRIMARY KEY,project TEXT NOT NULL,owner INTEGER NOT NULL DEFAULT 0,since REAL NOT NULL);
 ''')

def rp_parse(text):
 """(n, total) when a summary says it is part n of total (1 <= n <= total <= 99), else None."""
 m=RP_RE.search(text or '')
 if not m: return None
 n,total=int(m.group(1)),int(m.group(2))
 return (n,total) if 1<=n<=total<=99 and total>1 else None

def rp_expected(*texts):
 out=[]
 for t in texts:
  for m in RP_EXPECTED.finditer(t or ''):
   out+=[p.strip(' `"\'') for p in re.split(r'[,;]\s*|\s+and\s+',m.group(1)) if p.strip(' `"\'')]
 return list(dict.fromkeys(out))[:RP_EXPECTED_MAX]

def _meta(c,project_id,rev):
 r=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
 try: m=json.loads(r[0]) if r else {}
 except (TypeError,ValueError): m={}
 return m if isinstance(m,dict) else {}

def _who(m): return str(m.get('session') or m.get('auth') or m.get('device') or '')[:120]

def _open(c,project_id,now):
 rows=c.execute("SELECT * FROM release_parts WHERE project=? AND state IN ('open','incomplete') ORDER BY created",(project_id,)).fetchall()
 out=[]
 for r in rows:
  if r['updated']<now-PARTS_HOURS*3600:
   c.execute("UPDATE release_parts SET state='expired',why=?,updated=? WHERE id=?",(f'No part came for {PARTS_HOURS} hours',now,r['id']))
   c.execute('UPDATE release_part_holds SET owner=1 WHERE project=?',(project_id,))   # what waited stays for the owner's yes in Approvals
   _tell(c,r,f"The save in parts stopped at part {max(map(int,json.loads(r['parts']) or {'0':0}))} of {r['total']} {PARTS_HOURS} hours ago. "
    'Its deploy still waits in Settings, Approvals: send it there once the change is whole, or save the missing parts.')
   continue
  out.append(r)
 return out

def _tell(c,r,body):
 if r['alerted']: return
 c.execute('UPDATE release_parts SET alerted=1 WHERE id=?',(r['id'],))
 name=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone()
 try: notify_event('deploys','A deploy waits for the rest of a save in parts: '+_cut(name[0] if name else r['project'],60),body,open=place_project(r['project']))
 except Exception: pass

def _note(c,project_id,rev,now=None):
 """Record revision rev when its summary names a part (idempotent), and settle the series it completes. Returns the series row or None."""
 now=time.time() if now is None else now
 m=_meta(c,project_id,rev); got=rp_parse(m.get('summary',''))
 if not got: return None
 n,total=got; who=_who(m)
 for r in c.execute('SELECT * FROM release_parts WHERE project=? ORDER BY updated DESC LIMIT 20',(project_id,)).fetchall():
  if rev in json.loads(r['parts']).values(): return r   # already noted (the gate looks before the after-save hook)
 series=[r for r in _open(c,project_id,now) if r['total']==total and (r['who']==who or not who or not r['who'])]
 r=series[-1] if series else None
 if r and json.loads(r['parts']).get(str(n)) not in (None,rev) and n==1: r=None   # a part 1 again: a new series
 if not r:
  id='rp_'+secrets.token_hex(6)
  c.execute('INSERT INTO release_parts(id,project,who,total,first_rev,last_rev,created,updated) VALUES(?,?,?,?,?,?,?,?)',(id,project_id,who,total,rev,rev,now,now))
  r=c.execute('SELECT * FROM release_parts WHERE id=?',(id,)).fetchone()
 parts=json.loads(r['parts']); parts[str(n)]=rev
 expected=list(dict.fromkeys(json.loads(r['expected'])+rp_expected(m.get('summary',''),m.get('next_steps',''))))[:RP_EXPECTED_MAX]
 state,why='open',''
 if n==total or len(parts)>=total:
  missing=[str(i) for i in range(1,total+1) if str(i) not in parts]
  man=_manifest(c,project_id,rev) or {}
  absent=[p for p in expected if p not in man]
  if missing: state,why='incomplete',f"part{'s' if len(missing)>1 else ''} {', '.join(missing)} of {total} never came"
  elif absent: state,why='incomplete','expected file'+('s' if len(absent)>1 else '')+' missing from the assembled revision: '+', '.join(absent[:5])
  else: state='complete'
 c.execute('UPDATE release_parts SET parts=?,expected=?,state=?,why=?,first_rev=?,last_rev=?,updated=? WHERE id=?',
  (json.dumps(parts,sort_keys=True),json.dumps(expected),state,why,min(r['first_rev'],rev),max(r['last_rev'],rev),now,r['id']))
 r=c.execute('SELECT * FROM release_parts WHERE id=?',(r['id'],)).fetchone()
 if state=='incomplete': _tell(c,r,f"The last part of a save in {total} parts came at revision {rev}, but {why}. Its deploy waits in Settings, Approvals.")
 return r

def _coming(r,now):
 """Whether more parts of this series are still on their way: open, and its last part came within PARTS_QUIET seconds."""
 return r['state']=='open' and r['updated']>=now-PARTS_QUIET
def _missing_words(r):
 have={int(k) for k in json.loads(r['parts'])}; left=[i for i in range(1,r['total']+1) if i not in have]
 if len(left)==1: return f'part {left[0]}'
 if left and left==list(range(left[0],left[-1]+1)): return f'parts {left[0]} to {left[-1]}'
 return 'parts '+', '.join(map(str,left))

def _held_by_parts(c,project_id,now):
 """Whether a deploy of the project's newest revision must wait for more parts."""
 rev=c.execute('SELECT revision FROM projects WHERE id=?',(project_id,)).fetchone()
 if rev: _note(c,project_id,rev[0],now)
 return bool(_open(c,project_id,now))

# ---- the hold on deploys ------------------------------------------------------------------------------------------------------------------------
def _rp_gate(c,project_id):
 try: return _held_by_parts(c,project_id,time.time())
 except Exception: return False   # a fault here never stops a deploy that would go anyway
def _rp_gated(c,task_id,project_id,owner_hold,was_held,gate):
 if not _rp_gate(c,project_id): return
 r=c.execute('SELECT owner FROM release_part_holds WHERE task=?',(task_id,)).fetchone()
 if r is None:
  owner=(1 if was_held else 2) if owner_hold else int(bool(was_held and not _tasks.gate_others(c,task_id,'parts')))   # 2: the owner's alert is still owed (_rp_late)
  c.execute('INSERT INTO release_part_holds(task,project,owner,since) VALUES(?,?,?,?)',(task_id,project_id,owner,time.time()))
 elif owner_hold and not r['owner']: c.execute('UPDATE release_part_holds SET owner=2 WHERE task=?',(task_id,))
_tasks.GATES.append(_rp_gate); _tasks.GATED.append(_rp_gated); _tasks.ALERT_LATER.append(_rp_gate)
_tasks.GATE_HOLDS['parts']=lambda c,task_id:bool(c.execute('SELECT 1 FROM release_part_holds WHERE task=?',(task_id,)).fetchone())

def _release(c,project_id):
 for h in c.execute('SELECT h.task,h.owner,t.status,t.target,t.kind,t.name,t.revision,t.actors FROM release_part_holds h LEFT JOIN tasks t ON t.id=h.task WHERE h.project=?',(project_id,)).fetchall():
  c.execute('DELETE FROM release_part_holds WHERE task=?',(h['task'],))
  if h['status']=='held' and not h['owner']: _tasks.gate_release(c,h['task'],'parts')
  elif h['status']=='held' and h['owner']==2 and not _tasks._board_wait(c,project_id):   # whole now: the yes it needs is asked for once, here
   keys=_tasks._actors_parse(h['actors'])[0]
   _tasks._alert_held(c,project_id,h['target'],h['kind'],h['name'],h['revision'],keys[-1] if keys else 'web',h['task'])

@register_after
def _rp_after(c,project_id,revision,old,new,holder):
 """After a save: note its part; once no series of the project is open any more, what waited for it goes on."""
 now=time.time()
 r=_note(c,project_id,revision,now)
 if not c.execute('SELECT 1 FROM release_part_holds WHERE project=? LIMIT 1',(project_id,)).fetchone(): return
 if not _open(c,project_id,now): _release(c,project_id)

def _rp_hold_view(c,task):
 h=c.execute('SELECT owner FROM release_part_holds WHERE task=?',(task['id'],)).fetchone()
 if not h: return {}
 rows=c.execute("SELECT * FROM release_parts WHERE project=? AND state IN ('open','incomplete','expired') ORDER BY updated DESC LIMIT 1",(task['project'],)).fetchall()
 if not rows: return dict(parts=dict(state='waiting'))
 r=rows[0]; got=sorted(int(k) for k in json.loads(r['parts'])); now=time.time(); coming=_coming(r,now)
 if r['state']=='open' and not coming:
  ago=int((now-r['updated'])//3600)
  return dict(parts=dict(state='open',total=r['total'],saved=got,revisions=json.loads(r['parts']),why=r['why'] or None,coming=False,
   words=f"A save in {r['total']} parts stopped: nothing came for {ago} hour{'' if ago==1 else 's'}, and {_missing_words(r)} of {r['total']} {'is' if r['total']-len(got)==1 else 'are'} missing"))
 return dict(parts=dict(state=r['state'],total=r['total'],saved=got,revisions=json.loads(r['parts']),why=r['why'] or None,coming=coming,
  words=(f"Waits for {_missing_words(r)} of {r['total']} of a save that is still coming in; after the last one it {'asks for a yes' if h['owner'] else 'goes by itself'}" if r['state']=='open' else
   f"A save in {r['total']} parts is not whole: {r['why']}")))
def _rp_by_itself(c):
 """Held deploys nobody needs to decide on: the rest of the save they belong to is still coming in (SELF_GOING, hubstore/approvals.py)."""
 now=time.time(); ids=set(); seen={}
 for h in c.execute("SELECT h.task,h.project FROM release_part_holds h JOIN tasks t ON t.id=h.task WHERE t.status='held'").fetchall():
  if h['project'] not in seen:
   r=c.execute("SELECT * FROM release_parts WHERE project=? AND state IN ('open','incomplete','expired') ORDER BY updated DESC LIMIT 1",(h['project'],)).fetchone()
   seen[h['project']]=bool(r) and _coming(r,now)
  if seen[h['project']]: ids.add(h['task'])
 return ids
SELF_GOING.append(_rp_by_itself)
DEPLOY_NOTES.append(lambda c,item,task:_rp_hold_view(c,task)); _deploys.HELD_NOTES.append(_rp_hold_view)
_deploys.MESSAGES['parts']=('Waiting for the rest of a save in parts: what a part sends to the home computers waits until its final part is saved '
 '(`parts` on each home says which parts came). The owner can send it anyway from the portal (Settings, Approvals).')

def release_parts_list(project_id: str,limit: int=20):
 """Admin: the project's saves in parts, newest first: each series' parts and their revisions, the files its final part expected, and its state
 (open, complete, incomplete with why, or expired)."""
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=100: raise ValueError('limit is 1 to 100')
 with connect() as c:
  from hubstore.lookups import project
  project(c,project_id)
  return [dict(id=r['id'],total=r['total'],revisions=json.loads(r['parts']),expected=json.loads(r['expected']),state=r['state'],why=r['why'] or None,
   first_revision=r['first_rev'],last_revision=r['last_rev'],updated=r['updated'])
   for r in c.execute('SELECT * FROM release_parts WHERE project=? ORDER BY updated DESC LIMIT ?',(project_id,limit))]
