"""Acceptance criteria for board work (hub 1.163.0; December 20 review, larger proposal 1, first part; docs/acceptance.md).

An owner writes what "done" means for a board task or item as a short list of criteria. Each criterion is checked against the CANDIDATE: the
change the task's run staged for approval, or the revisions it saved (hubstore/board_verify.py's evidence, whose fingerprint names it).

Kinds:
- file: a path exists in the candidate (or, with absent=true, does not).
- text: a file in the candidate contains a piece of text.
- check: a named check before going live (hubstore/live_checks.py) passed on the candidate's revision.
- claims: the hub's own check of the worker's claims (verified outcomes) says verified, and is not stale.
- manual: an owner marks it met, with a note saying what they looked at. The mark is tied to the candidate's fingerprint: when the candidate
  changes (a new round, another save), the mark no longer counts and the criterion asks again.

Each criterion reads met, unmet or waiting (no candidate yet, no check result yet, or a manual one not marked for this candidate), with the
evidence it went by. The worker's prompt lists the criteria; the task pop-up, the Work Log and the approvals inbox show where they stand. A
project setting is not needed: criteria guide review and approval and never block them by themselves (an owner still decides).

New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, re, time
from hubstore.db import connect
from hubstore.formats import _cut

AC_KINDS=('file','text','check','claims','manual')
AC_MAX=20
AC_TEXT=300

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_acceptance(task TEXT PRIMARY KEY,criteria TEXT NOT NULL DEFAULT '[]',updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS board_acceptance_marks(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,criterion TEXT NOT NULL,
  candidate TEXT NOT NULL,met INTEGER NOT NULL,note TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS board_acceptance_marks_task ON board_acceptance_marks(task,criterion,id);
 ''')

def _clean(criteria):
 if not isinstance(criteria,list) or len(criteria)>AC_MAX: raise ValueError(f'criteria is a list of up to {AC_MAX}')
 out=[]; ids=set()
 for i,x in enumerate(criteria,1):
  if isinstance(x,str): x=dict(text=x,kind='manual')
  if not isinstance(x,dict): raise ValueError('each criterion is text or {text, kind, ...}')
  kind=x.get('kind') or 'manual'
  if kind not in AC_KINDS: raise ValueError('kind is '+', '.join(AC_KINDS))
  text=str(x.get('text') or '').strip()
  if not text or len(text)>AC_TEXT: raise ValueError(f'each criterion says what it means in 1 to {AC_TEXT} characters')
  cid=str(x.get('id') or f'c{i}')
  if not re.fullmatch(r'[a-z0-9_-]{1,20}',cid) or cid in ids: raise ValueError('criterion ids are short, lower case and different')
  ids.add(cid); item=dict(id=cid,kind=kind,text=text)
  if kind in ('file','text'):
   path=str(x.get('path') or '').strip().lstrip('/')
   if not path or len(path)>300 or '..' in path.split('/'): raise ValueError(f'{cid}: a file criterion names a path in the project')
   item['path']=path
   if kind=='file': item['absent']=bool(x.get('absent'))
   else:
    want=str(x.get('contains') or '')
    if not want or len(want)>500: raise ValueError(f'{cid}: a text criterion gives the text to find (1 to 500 characters)')
    item['contains']=want
  if kind=='check':
   name=str(x.get('check') or '').strip()
   if not name or len(name)>100: raise ValueError(f'{cid}: a check criterion names the check before going live')
   item['check']=name
  out.append(item)
 return out

def _task(c,task_id):
 r=c.execute('SELECT * FROM board_tasks WHERE id=?',(task_id,)).fetchone()
 if not r: raise ValueError('No such board task')
 return r

def ac_criteria(c,task_id):
 r=c.execute('SELECT criteria FROM board_acceptance WHERE task=?',(task_id,)).fetchone()
 if r: return json.loads(r[0] or '[]')
 t=c.execute('SELECT product FROM board_tasks WHERE id=?',(task_id,)).fetchone()   # a task of an item follows its item's criteria
 if t and t['product']:
  r=c.execute('SELECT criteria FROM board_acceptance WHERE task=?',(t['product'],)).fetchone()
  if r: return json.loads(r[0] or '[]')
 return []

def board_acceptance_set(task: str,criteria: list,by: str='web'):
 """Admin: write what done means for a board task or item: a list of criteria, each text (a criterion an owner marks) or
 {text, kind: file|text|check|claims|manual, path, absent, contains, check}. An empty list removes them. A task of an item follows its item's
 criteria unless it has its own. Marks made earlier stay recorded but count only for the candidate they were made on."""
 got=_clean(criteria)
 with connect() as c:
  _task(c,task)
  if got: c.execute('''INSERT INTO board_acceptance(task,criteria,updated,by) VALUES(?,?,?,?) ON CONFLICT(task) DO UPDATE SET
   criteria=excluded.criteria,updated=excluded.updated,by=excluded.by''',(task,json.dumps(got),time.time(),str(by)[:80]))
  else: c.execute('DELETE FROM board_acceptance WHERE task=?',(task,))
  try:
   from hubstore.board import _event
   _event(c,task,f'Acceptance criteria set: {len(got)}' if got else 'Acceptance criteria removed',time.time())
  except Exception: pass
 return board_acceptance_get(task)

def _candidate(c,t):
 """(fingerprint, evidence) of the task's candidate, or ('', None) when its run has not handed anything back yet."""
 from hubstore.board_verify import bv_evidence
 if not t['project']: return '',None
 if not t['handoff']:   # 1.164.0: a finished task no longer names its hand-off; its last work hand-off still holds the candidate
  from hubstore.work_log import _handoff_rows
  stage={r['handoff']:r['stage'] for r in c.execute('SELECT handoff,stage FROM board_attempts WHERE task=?',(t['id'],))}
  hs=[h for h in _handoff_rows(c,t) if h['id']!='api' and stage.get(h['id'],'work') in ('','work','fix')]
  if not hs: return '',None
  t=dict(t); t['handoff']=hs[-1]['id']
 ev=bv_evidence(c,t)
 if not ev['saves'] and not ev['proposal']: return '',ev
 return ev['candidate'],ev

def _file_text(c,t,ev,path):
 """The text of path in the candidate, or None when it is not there (or not text)."""
 from hubstore.project_state import _text
 prop=ev.get('proposal')
 if prop and not prop.get('revision'):
  row=c.execute('SELECT edits,base_rev FROM change_proposals WHERE id=?',(prop['id'],)).fetchone()
  from hubstore.board_verify import _manifest_at
  from hubstore.patches import _apply
  man,texts,_,_,_=_apply(c,_manifest_at(c,t['project'],row['base_rev']),json.loads(row['edits'] or '[]'))
  if path in texts: return texts[path]
  return _text(c,man[path]) if path in man else None
 if ev['saves']:
  from hubstore.board_verify import _manifest_at
  man=_manifest_at(c,t['project'],ev['saves'][-1])
  return _text(c,man[path]) if path in man else None
 return None

def _exists(c,t,ev,path):
 prop=ev.get('proposal')
 if path in ev['after']: return True
 if path in ev['touched']: return False   # touched and not after: removed
 full=ev.get('full_after')
 if full is not None: return full.get(path) is not None
 from hubstore.board_verify import _manifest_at
 base=_manifest_at(c,t['project'],prop['base']) if prop and not prop.get('revision') else {}
 return path in base

def ac_status(c,t):
 """[{id, kind, text, state: met|unmet|waiting, evidence}] for the task's criteria against its candidate, with the candidate fingerprint."""
 crit=ac_criteria(c,t['id'])
 if not crit: return dict(criteria=[],candidate='',met=0,total=0,unmet=0,waiting=0)
 fp,ev=_candidate(c,t)
 out=[]
 for x in crit:
  state,why='waiting','no candidate yet: the work has not handed anything back'
  try:
   if x['kind']=='manual':
    m=c.execute('SELECT met,note,by,at,candidate FROM board_acceptance_marks WHERE task=? AND criterion=? ORDER BY id DESC LIMIT 1',(t['id'],x['id'])).fetchone()
    if m and fp and m['candidate']==fp: state,why=('met' if m['met'] else 'unmet'),f"marked by {m['by'] or 'an owner'}: {m['note'] or 'no note'}"
    elif m: why='marked for an earlier candidate: the change has moved on since, so look again'
    elif fp: why='waiting for an owner to look and mark it'
   elif ev is None or not fp: pass
   elif x['kind']=='file':
    there=_exists(c,t,ev,x['path'])
    ok=(not there) if x.get('absent') else there
    state,why=('met' if ok else 'unmet'),f"{x['path']} is {'there' if there else 'not there'} in {ev.get('where') or 'the candidate'}"
   elif x['kind']=='text':
    text=_file_text(c,t,ev,x['path'])
    if text is None: state,why='unmet',f"{x['path']} is not in the candidate"
    else: state,why=('met' if x['contains'] in text else 'unmet'),f"{x['path']} {'contains' if x['contains'] in text else 'does not contain'} the text"
   elif x['kind']=='check':
    hit=[k for k in ev['checks'] if k.get('name')==x['check']]
    if hit: state,why=('met' if hit[-1]['state'] in ('passed','pass','ok') else 'unmet'),f"{x['check']}: {hit[-1]['state']}"
    else: why=f"no result for {x['check']} on the candidate yet"
   elif x['kind']=='claims':
    v=c.execute('SELECT verdict,stale,candidate FROM board_verify WHERE task=? ORDER BY id DESC LIMIT 1',(t['id'],)).fetchone()
    if v and not v['stale'] and v['candidate']==fp: state,why=('met' if v['verdict']=='verified' else 'unmet'),f"claims {v['verdict']}"
    elif v: why='the claims check is stale or for an earlier candidate'
    else: why='its claims have not been checked yet'
  except Exception as e:
   state,why='waiting','could not read the candidate: '+_cut(str(e),160)
  out.append(dict(x,state=state,evidence=_cut(why,300)))
 n=lambda s: sum(1 for x in out if x['state']==s)
 return dict(criteria=out,candidate=fp,met=n('met'),unmet=n('unmet'),waiting=n('waiting'),total=len(out))

def board_acceptance_get(task: str):
 """Admin: a board task's acceptance criteria and where each stands against its current candidate."""
 with connect() as c: return dict(task=task,**ac_status(c,_task(c,task)))

def board_acceptance_mark(task: str,criterion: str,met: bool=True,note: str='',by: str='web'):
 """Admin: mark a manual criterion met (or not) for the task's current candidate, with a note on what was looked at. The mark counts only
 while the candidate stays the same."""
 if not isinstance(met,bool): raise ValueError('met is true or false')
 note=str(note or '').strip()
 if len(note)>500: raise ValueError('note: up to 500 characters')
 with connect() as c:
  t=_task(c,task)
  crit={x['id']:x for x in ac_criteria(c,task)}
  if criterion not in crit: raise ValueError('No such criterion')
  if crit[criterion]['kind']!='manual': raise ValueError('Only a manual criterion is marked by hand: the others are read from the candidate')
  fp,_=_candidate(c,t)
  if not fp: raise ValueError('There is no candidate to mark yet: the work has not handed anything back')
  c.execute('INSERT INTO board_acceptance_marks(task,criterion,candidate,met,note,by,at) VALUES(?,?,?,?,?,?,?)',(task,criterion,fp,int(met),note,str(by)[:80],time.time()))
  try:
   from hubstore.board import _event
   _event(c,task,f"Acceptance {criterion} marked {'met' if met else 'not met'}"+(f': {_cut(note,120)}' if note else ''),time.time())
  except Exception: pass
 return board_acceptance_get(task)

def ac_prompt_lines(c,t):
 """The lines a worker's prompt gets: what done means here."""
 crit=ac_criteria(c,t['id'])
 if not crit: return []
 lines=['','Acceptance criteria (the owner checks your work against these; meet every one):']
 for x in crit:
  extra=f" ({x['path']} must {'not ' if x.get('absent') else ''}exist)" if x['kind']=='file' else f" ({x['path']} must contain the given text)" if x['kind']=='text' else f" (the check \"{x['check']}\" must pass)" if x['kind']=='check' else ''
  lines.append(f"- {x['text']}{extra}")
 return lines

def ac_summary(c,task_id):
 """'3 of 4 acceptance criteria met' style line for lists, or '' when the task has none."""
 t=c.execute('SELECT * FROM board_tasks WHERE id=?',(task_id,)).fetchone()
 if not t: return ''
 s=ac_status(c,t)
 if not s['total']: return ''
 return f"{s['met']} of {s['total']} acceptance criteria met"+(f", {s['unmet']} not met" if s['unmet'] else '')
