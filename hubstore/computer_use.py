"""How a computer is used (hub 1.262.0; docs/other-computers.md, Always on, or comes and goes). A laptop that sleeps is no fault.

- Every computer is Always on until somebody says otherwise: a row in computer_use ('sleeps') is the only other state. It is kept under the computer's own id
  (pc-..., from its fingerprint), so a new key changes nothing; a key that is on no computer yet has its own row, which moves with the key (key_moves.KM_ROWS).
- Always on and a project's home: silent for SILENT_MINUTES is an alert, as before. Comes and goes: only when work has waited for it for CU_WAIT seconds, and then
  the alert says what waits (alerts.py). Board work is left out: the board says itself that nobody took it (board_pickup.py).
- When the hub itself was off, or its own computer slept, nobody could check in: everybody gets SILENT_MINUTES from then (cu_since)."""
import time
from hubstore.db import connect
from hubstore.formats import _cut, _info, _pc
from hubstore.lookups import _key_person, _multi_user, _pc_clients, _pc_name
from hubstore.settings import SILENT_MINUTES, STARTED

CU_USES=dict(on='Always on',sleeps='Comes and goes')
CU_WAIT=3600        # seconds that work waits for a computer that comes and goes before the hub says so
CU_SLEPT=120        # seconds the clock on the wall gained on the one that stands still while a computer sleeps
CU_OWN=('update','usage_backfill','wake')   # the hub's own errands: nobody waits for them
_CU_CLOCK=[None,0.0]   # [wall clock minus the steady one, when the hub's computer was last seen to have slept]
with connect() as c: c.execute("CREATE TABLE IF NOT EXISTS computer_use(pc TEXT PRIMARY KEY,uses TEXT NOT NULL,by_name TEXT NOT NULL DEFAULT '',at REAL NOT NULL)")

def cu_pc(r): return _pc(r['fingerprint']) if r['fingerprint'] else r['id']
def cu_sleepers(c): return {r[0] for r in c.execute("SELECT pc FROM computer_use WHERE uses='sleeps'").fetchall()}
def cu_since(now):
 """Since when computers could reach the hub: its start, or when its own computer woke up."""
 gap=now-time.monotonic(); was=_CU_CLOCK[0]
 if _CU_CLOCK[1]>now: _CU_CLOCK[1]=0.0   # the clock was put back since
 if was is not None and gap-was>CU_SLEPT: _CU_CLOCK[1]=now
 _CU_CLOCK[0]=gap
 return max(STARTED,_CU_CLOCK[1])
def cu_ago(seconds):
 m=int(max(0,seconds)//60)
 return f"{m} minute{'' if m==1 else 's'}" if m<120 else f'{m//60} hours' if m<2880 else f'{m//1440} days'
def _cu_groups(c):
 """{computer: its keys' rows}, revoked and run-out keys left out, but for a key that ran out and still is a project's home: that computer is silent, and somebody must hear of it."""
 out={}
 for r in c.execute('SELECT id,label,fingerprint,info,last_seen,expires FROM tokens WHERE (expires IS NULL OR expires=0 OR expires>? OR id IN (SELECT device FROM homes)) ORDER BY label',(time.time(),)).fetchall(): out.setdefault(cu_pc(r),[]).append(r)
 return out
def _cu_name(pc,rows): return _pc_name(rows,'') or rows[0]['label'] or pc
def _cu_waits(c,pc,rows,before):
 """What was sent to this computer before then and waits for it: (words, oldest first), names of projects only."""
 keys=[r['id'] for r in rows]; marks=','.join('?'*len(keys)); to=[*keys,*([pc] if pc not in keys else [])]; all_=','.join('?'*len(to)); got=[]
 from hubstore.deploys import DEPLOY_ACTIONS
 for r in c.execute(f"SELECT t.kind,t.name,t.created,p.name AS project FROM tasks t LEFT JOIN projects p ON p.id=t.project WHERE t.status='pending' AND t.target IN ({marks}) AND t.created<=?",(*keys,before)).fetchall():
  if r['kind'] in CU_OWN: continue
  deploy=r['kind']=='sync' or r['kind']=='run' and r['name'] in DEPLOY_ACTIONS
  got.append((r['created'],('a deploy' if deploy else 'a task')+(f" of {_cut(r['project'],60)}" if r['project'] else '')))
 for r in c.execute(f"""SELECT h.created FROM prompt_handoffs h WHERE h.status='pending' AND h.to_device IN ({all_}) AND h.created<=? AND h.created>?
   AND NOT EXISTS(SELECT 1 FROM board_attempts a WHERE a.handoff=h.id)""",(*to,before,before-7*86400)).fetchall(): got.append((r['created'],'a quick task'))
 for r in c.execute(f"SELECT h.created,p.name AS project FROM handoffs h LEFT JOIN projects p ON p.id=h.project WHERE h.status='pending' AND h.to_device IN ({all_}) AND h.created<=? AND h.created>?",(*to,before,before-7*86400)).fetchall():
  got.append((r['created'],'a handoff'+(f" of {_cut(r['project'],60)}" if r['project'] else '')))
 words=[]
 for _,w in sorted(got):
  if w not in words: words.append(w)
 return words
def cu_off_alerts(c,now,known=()):
 """The alerts about computers that are off: [(id, level, text)]. known: ids that stand already; those stay through the first minutes after the hub was off,
 when nothing new is said."""
 if SILENT_MINUTES<=0: return []
 quiet=SILENT_MINUTES*60; fresh=now-cu_since(now)<=quiet; sleeps=cu_sleepers(c); out=[]; homes={r[0] for r in c.execute('SELECT DISTINCT device FROM homes').fetchall()}
 for pc,rows in _cu_groups(c).items():
  if pc in sleeps:
   seen=max((r['last_seen'] or 0 for r in rows),default=0); id='home-waits:'+pc
   if now-seen<=quiet or fresh and id not in known: continue
   words=_cu_waits(c,pc,rows,now-CU_WAIT)
   if words: out.append((id,'warn',f"{_cu_name(pc,rows)} has been off for {cu_ago(now-seen) if seen else 'a long time'}, and work waits for it: {', '.join(words[:3])}"+(f' and {len(words)-3} more' if len(words)>3 else '')))
   continue
  for r in rows:
   id='home-silent:'+r['id']
   if r['id'] in homes and now-(r['last_seen'] or 0)>quiet and (not fresh or id in known):
    out.append((id,'error',f"Home device {r['label']} has not contacted the hub for "+(cu_ago(now-r['last_seen']) if r['last_seen'] else 'a long time')+('; its key has run out' if r['expires'] and r['expires']<=now else '')))
 return out
def cu_back_words(c,id,now):
 """The line when an alert about a computer that is off is over: it is back, or '' when somebody said that it comes and goes, or it is gone."""
 kind,_,ref=id.partition(':'); rows=c.execute('SELECT id,label,info,last_seen FROM tokens WHERE id=?',(ref,)).fetchall() if not ref.startswith('pc-') else _pc_clients(c,ref)
 if not rows or now-max(r['last_seen'] or 0 for r in rows)>max(1,SILENT_MINUTES)*60: return ''
 return f"Resolved: {rows[0]['label'] if kind=='home-silent' else _cu_name(ref,rows)} is back"

# ---- what people say about it ------------------------------------------------------------------------------------------------------------------
def _cu_mine(c,user):
 """The computers whose keys are this person's; None: every computer (an owner: it is about what the hub tells its owners)."""
 groups=_cu_groups(c)
 return groups if user is None else {pc:mine for pc,rows in groups.items() if (mine:=[r for r in rows if _key_person(c,r['id'])==user])}
def _cu_alone(c,pc,user):
 """Whether every key on this computer is this person's: only then the word is theirs, for it decides what others are told of their own keys there."""
 return all(_key_person(c,r['id'])==user for r in ([dict(id=pc)] if not pc.startswith('pc-') else _pc_clients(c,pc)))
def computer_uses_of(user=None):
 now=time.time()
 with connect() as c:
  sleeps=cu_sleepers(c); out=[]
  for pc,rows in _cu_mine(c,user).items():
   if pc.startswith(('oc_','ps_')): continue   # an app or a person's portal session is no computer
   seen=max((r['last_seen'] or 0 for r in rows),default=0); uses='sleeps' if pc in sleeps else 'on'
   out.append(dict(pc=pc,name=_cu_name(pc,rows),uses=uses,seen=seen or None,state=cu_state(uses,seen,now),**({} if user is None or _cu_alone(c,pc,user) else dict(shared=True))))
 return dict(computers=sorted(out,key=lambda x:(x['name'].casefold(),x['pc'])),uses=CU_USES,now=now)
def cu_state(uses,seen,now):
 """How a computer stands, in words: 'on', or 'off for 2 hours, comes and goes'."""
 if seen and now-seen<=max(1,SILENT_MINUTES)*60: return 'on'
 return (f'off for {cu_ago(now-seen)}' if seen else 'never seen')+(', comes and goes' if uses=='sleeps' else '')
def computer_use_set_of(user,id,uses,by):
 if uses not in CU_USES: raise ValueError('uses is on (Always on) or sleeps (Comes and goes)')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); mine=_cu_mine(c,user); pc=id if id in mine else next((p for p,rows in mine.items() if any(r['id']==id for r in rows)),'') if isinstance(id,str) else ''
  if not pc or pc.startswith(('oc_','ps_')): raise ValueError('That computer is not on this hub any more')
  if user is not None and not _cu_alone(c,pc,user): raise ValueError("Somebody else's key is on that computer too: only an owner of the hub can say how it is used")
  if uses=='sleeps': c.execute('INSERT INTO computer_use(pc,uses,by_name,at) VALUES(?,?,?,?) ON CONFLICT(pc) DO UPDATE SET uses=excluded.uses,by_name=excluded.by_name,at=excluded.at',(pc,uses,str(by or '')[:120],now))
  else: c.execute('DELETE FROM computer_use WHERE pc=?',(pc,))
  rows=mine[pc]; seen=max((r['last_seen'] or 0 for r in rows),default=0)
  return dict(pc=pc,name=_cu_name(pc,rows),uses=uses,state=cu_state(uses,seen,now))
def cu_forget_key(c,key,fingerprint=''):
 """Inside revoking a key or taking it off its computer: what was said about a computer goes with its last key."""
 c.execute('DELETE FROM computer_use WHERE pc=?',(key,))
 pc=_pc(fingerprint) if fingerprint else ''
 if pc and not _pc_clients(c,pc): c.execute('DELETE FROM computer_use WHERE pc=?',(pc,))
