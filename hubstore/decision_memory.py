"""Project decisions for agents (hub 1.179.0; P1 MEMORY of the ranked proposals, docs/orchestration-roadmap.md; docs/project-decisions.md).

Each project keeps a reviewable history of decisions: an instruction for agents ("use the v2 orders API", "never touch deploy/"), with its
evidence (a revision, a file, a hub item or a note), the revision it was made on, its owner and an optional expiry. Replacing a decision
keeps the old one in the history and leaves it out of everything new; an expired one is left out too.

decision_packet builds a small context packet for one task: the active decisions that fit it best within a size limit, each with its
source, and how many tokens it saves against handing the agent every decision and memory of the project. The board puts that packet in each
work prompt (board.WORK_PROMPT_EXTRAS). Reading goes through the caller's access every time: a key whose project membership or grant was
taken away gets nothing from the next call on. New tables only; plain SQL."""
import json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import project

TEXT_MAX=1000
PACKET_DEFAULT=1600
PACKET_MAX=8000
EVIDENCE_KINDS=('revision','file','item','note')
WORD=re.compile(r'[a-z0-9_]{3,}')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS dm_decisions(id TEXT PRIMARY KEY,project TEXT NOT NULL,text TEXT NOT NULL,evidence TEXT NOT NULL DEFAULT '[]',
  revision INTEGER,owner TEXT NOT NULL DEFAULT '',expires REAL,state TEXT NOT NULL DEFAULT 'active',replaces TEXT NOT NULL DEFAULT '',
  replaced_by TEXT NOT NULL DEFAULT '',created REAL NOT NULL,created_by TEXT NOT NULL DEFAULT '',updated REAL NOT NULL,note TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS dm_decisions_project ON dm_decisions(project,state,created);
 ''')

def _may(c,pid,auth):
 """The caller may read the project now (checked on every call, so a revoked membership or grant counts at once)."""
 project(c,pid)
 if not auth or auth=='web': return
 from hubstore.access import _readable
 seen=_readable(c,auth)
 if seen is not None and pid not in seen: raise ValueError('Project not found')
def _clean_evidence(ev):
 if ev in (None,''): return []
 if not isinstance(ev,list) or len(ev)>10: raise ValueError('evidence is a list of up to 10 {kind, ref}')
 out=[]
 for e in ev:
  if not isinstance(e,dict) or e.get('kind') not in EVIDENCE_KINDS or not isinstance(e.get('ref'),(str,int)) or not str(e.get('ref')).strip():
   raise ValueError('each evidence item is {kind: revision | file | item | note, ref}')
  out.append(dict(kind=e['kind'],ref=_cut(str(e['ref']).strip(),300)))
 return out
def _live(r,now): return r['state']=='active' and not (r['expires'] and r['expires']<=now)
def _view(r,now=None):
 now=now or time.time()
 st='expired' if r['state']=='active' and r['expires'] and r['expires']<=now else r['state']
 return dict(id=r['id'],project=r['project'],text=r['text'],evidence=json.loads(r['evidence']),revision=r['revision'],owner=r['owner'],
             expires=r['expires'],state=st,replaces=r['replaces'],replaced_by=r['replaced_by'],created=r['created'],created_by=r['created_by'],note=r['note'])

def decision_add(project_id: str,text: str,evidence: list | None=None,revision: int=0,owner: str='',expires_days: float=0,replaces: str='',auth: str=''):
 """Record a decision for agents in a project: text (one instruction, up to 1000 characters), evidence ([{kind: revision | file | item |
 note, ref}]), the revision it was made on (default the latest), its owner (a person or team; default whoever adds it) and expires_days
 (0: never). replaces: the id of a decision this one takes the place of; the old one stays in the history and leaves new packets."""
 if not isinstance(text,str) or not text.strip() or len(text)>TEXT_MAX: raise ValueError(f'text is one instruction of up to {TEXT_MAX} characters')
 ev=_clean_evidence(evidence)
 if isinstance(expires_days,bool) or not isinstance(expires_days,(int,float)) or not 0<=expires_days<=3650: raise ValueError('expires_days is 0 (never) to 3650')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _may(c,project_id,auth)
  p=project(c,project_id); rev=revision or p['revision']
  if isinstance(rev,bool) or not isinstance(rev,int) or not 0<=rev<=p['revision']: raise ValueError(f"revision is a revision of this project (latest {p['revision']})")
  old=None
  if replaces:
   old=c.execute('SELECT * FROM dm_decisions WHERE id=? AND project=?',(replaces,project_id)).fetchone()
   if not old: raise ValueError('No such decision to replace')
   if old['state']!='active': raise ValueError('That decision was already replaced or withdrawn')
  did='dec_'+secrets.token_hex(6); who=_who(c,auth)
  c.execute('INSERT INTO dm_decisions(id,project,text,evidence,revision,owner,expires,replaces,created,created_by,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (did,project_id,text.strip(),json.dumps(ev),rev,_cut(str(owner or who),120),now+expires_days*86400 if expires_days else None,replaces or '',now,who,now))
  if old: c.execute("UPDATE dm_decisions SET state='replaced',replaced_by=?,updated=? WHERE id=?",(did,now,replaces))
  return _view(c.execute('SELECT * FROM dm_decisions WHERE id=?',(did,)).fetchone(),now)
def _who(c,auth):
 if not auth or auth=='web': return 'You (portal)'
 r=c.execute('SELECT label FROM tokens WHERE id=?',(auth,)).fetchone()
 return r['label'] if r else auth
def decision_withdraw(project_id: str,id: str,note: str='',auth: str=''):
 """Withdraw a decision: it stays in the history and leaves new packets."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _may(c,project_id,auth)
  r=c.execute('SELECT * FROM dm_decisions WHERE id=? AND project=?',(id,project_id)).fetchone()
  if not r: raise ValueError('No such decision')
  if r['state']!='active': raise ValueError('That decision is not active')
  c.execute("UPDATE dm_decisions SET state='withdrawn',note=?,updated=? WHERE id=?",(_cut(str(note or ''),300),now,id))
  return _view(c.execute('SELECT * FROM dm_decisions WHERE id=?',(id,)).fetchone(),now)
def decisions_list(project_id: str,history: bool=False,auth: str=''):
 """A project's decisions: the active ones, and with history=true every one (replaced, withdrawn, expired), newest first, each with its
 evidence, revision, owner, expiry and what replaced it."""
 now=time.time()
 with connect() as c:
  _may(c,project_id,auth)
  rows=c.execute('SELECT * FROM dm_decisions WHERE project=? ORDER BY created DESC',(project_id,)).fetchall()
 out=[_view(r,now) for r in rows if history or _live(r,now)]
 return dict(project=project_id,decisions=out,active=sum(1 for r in rows if _live(r,now)),total=len(rows))

def _words(s): return set(WORD.findall(str(s or '').lower()))
def _line(r): return f"- {r['text']} [decision {r['id']}, revision {r['revision']}, owner {r['owner']}"+(', expires '+time.strftime('%Y-%m-%d',time.gmtime(r['expires'])) if r['expires'] else '')+']'
def _packet(c,pid,task,max_chars,now):
 rows=[r for r in c.execute('SELECT * FROM dm_decisions WHERE project=? ORDER BY created DESC',(pid,)).fetchall() if _live(r,now)]
 want=_words(task)
 ranked=sorted(rows,key=lambda r:(-len(want&_words(r['text'])),-r['created']))
 head='Decisions for this project (follow them; each names its source):'
 lines=[]; used=len(head)+1; left_out=0; sources=[]
 for r in ranked:
  ln=_line(r)
  if used+len(ln)+1>max_chars: left_out+=1; continue
  lines.append(ln); used+=len(ln)+1; sources.append(dict(id=r['id'],revision=r['revision'],evidence=json.loads(r['evidence'])))
 text=(head+'\n'+'\n'.join(lines)) if lines else ''
 full=sum(len(_line(r))+1 for r in rows)
 try: full+=sum(len(m['body'] or '')+len(m['name'] or '') for m in c.execute('SELECT name,body FROM memories WHERE project=?',(pid,)))
 except Exception: pass
 return dict(text=text,decisions=len(lines),left_out=left_out,sources=sources,tokens=(len(text)+3)//4,
             tokens_without=(full+3)//4,tokens_saved=max(0,(full-len(text))//4))
def decision_packet(project_id: str,task: str='',max_chars: int=PACKET_DEFAULT,auth: str=''):
 """A small context packet for one task: the project's active decisions that fit the task best, within max_chars (200 to 8000), each with
 its decision id, revision and owner, the sources, and the tokens it takes against the tokens of every decision and memory of the project."""
 if isinstance(max_chars,bool) or not isinstance(max_chars,int) or not 200<=max_chars<=PACKET_MAX: raise ValueError(f'max_chars is 200 to {PACKET_MAX}')
 with connect() as c:
  _may(c,project_id,auth)
  return dict(project=project_id,**_packet(c,project_id,task,max_chars,time.time()))

def _work_lines(c,t):
 """board.WORK_PROMPT_EXTRAS: the packet for a board task, as prompt lines."""
 if not t['project']: return []
 from hubstore.board import _own_words   # 1.261.0
 got=_packet(c,t['project'],(t['title'] or '')+'\n'+_own_words(t),PACKET_DEFAULT,time.time())
 return [got['text'],''] if got['text'] else []
def _hook():
 from hubstore import board as _board
 if _work_lines not in _board.WORK_PROMPT_EXTRAS: _board.WORK_PROMPT_EXTRAS.append(_work_lines)
_hook()
