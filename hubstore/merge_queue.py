"""Merge queue: combined change testing (hub 1.183.0; MERGE-QUEUE, the first longer-term feature of docs/orchestration-roadmap.md;
docs/merge-queue.md).

Changes that wait for review (hubstore/proposals.py) can pass their tests one by one and still break together: an API change and its
consumer, edited by two agents, touch different lines. A project's merge queue tests the intended merge order on temporary revisions before
anything lands:

- An owner turns the queue on for a project with one of its scheduled tests (hubstore/maint_tests.py): its computers, image and approved
  commands run every queue test, as runs of kind 'merge' that stay out of the schedule's own report.
- Queued changes keep their order. Each is tested alone on the latest revision, then the queue tests the changes that pass alone together,
  in order, one more each time (the first one, the first two, ...). Every test is a temporary revision: the latest revision with the changes'
  edits laid over it (an overlay only the testing computer can read). Nothing is saved to the project.
- When adding a change makes the combination fail, the queue tests it with each earlier change in turn to find the pair. Both changes of an
  incompatible pair are held and stay as they are (nothing is edited or declined), with the failing test as the reproducible evidence, and the
  queue goes on with the rest, so unrelated work proceeds. When no single earlier change explains it, the change is held against the
  combination. Edits that cannot even be applied together are held the same way, as a conflict.
- Results belong to the revision they ran on. When the project moves on (a change lands, someone saves), every result is stale and the
  queue tests again on the new revision.
- Landing stays an approval in Approvals: the queue shows each change's state there, and never lands, declines or edits a change itself.

A project whose branch is owned by a Git queue (the Git link, hubstore/git_link.py) keeps that queue: this one is for changes reviewed on the
hub. New tables only; plain SQL."""
import hashlib, json, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project

MQ_MAX=20              # changes in one project's queue
MQ_TESTS_PER_REV=40    # tests one project's queue may run on one revision
MQ_STEPS=8             # tests planned or settled per project in one sweep
STATES=('queued','testing','ready','failed','incompatible','conflict','untested','waiting')
WORDS=dict(queued='Waiting for its tests',testing='Being tested',ready='Passes in queue order',failed='Fails on its own',
           incompatible='Incompatible with another change',conflict='Its edits do not apply together with another change',
           untested='Could not be tested',waiting='Test budget for this revision used up')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS mq_settings(project TEXT PRIMARY KEY,schedule TEXT NOT NULL,on_ INTEGER NOT NULL DEFAULT 1,updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS mq_entries(proposal TEXT PRIMARY KEY,project TEXT NOT NULL,position REAL NOT NULL,state TEXT NOT NULL DEFAULT 'queued',
  detail TEXT NOT NULL DEFAULT '',partner TEXT NOT NULL DEFAULT '',revision INTEGER,added REAL NOT NULL,by TEXT NOT NULL DEFAULT '',updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS mq_entries_project ON mq_entries(project,position);
 CREATE TABLE IF NOT EXISTS mq_tests(id TEXT PRIMARY KEY,project TEXT NOT NULL,revision INTEGER NOT NULL,combo TEXT NOT NULL,run TEXT NOT NULL DEFAULT '',
  outcome TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',created REAL NOT NULL,finished REAL);
 CREATE INDEX IF NOT EXISTS mq_tests_project ON mq_tests(project,revision,combo);
 ''')

# ---- the order of tests (pure) ------------------------------------------------------------------------------------------------------------
def plan(entries,known):
 """The next test the queue needs, or the verdict. entries: proposal ids in queue order. known(combo tuple) -> 'passed', 'failed',
 'conflict', 'error', 'pending' or None (not run yet). Returns ('test', combo) when a result is missing, ('wait', combo) while one is
 pending, or ('done', {id: (state, partner, why)})."""
 held={}
 for e in entries:
  r=known((e,))
  if r is None: return ('test',(e,))
  if r=='pending': return ('wait',(e,))
  if r=='failed': held[e]=('failed','','its test fails with this change alone')
  elif r=='conflict': held[e]=('conflict','','its edits no longer apply to the latest revision')
  elif r=='error': held[e]=('untested','','the computer could not run its test')
 while True:
  prefix=[]; restart=False
  for e in [x for x in entries if x not in held]:
   cand=tuple(prefix+[e])
   if len(cand)>1:
    r=known(cand)
    if r is None: return ('test',cand)
    if r=='pending': return ('wait',cand)
    if r=='error': held[e]=('untested','','the computer could not run the combined test'); restart=True; break
    if r in ('failed','conflict'):
     for j in prefix:
      r2=known((j,e))
      if r2 is None: return ('test',(j,e))
      if r2=='pending': return ('wait',(j,e))
      if r2 in ('failed','conflict'):
       kind='incompatible' if r2=='failed' else 'conflict'
       held[j]=(kind,e,f'fails together with change:{e}' if kind=='incompatible' else f'edits clash with change:{e}')
       held[e]=(kind,j,f'fails together with change:{j}' if kind=='incompatible' else f'edits clash with change:{j}')
       break
     else:
      held[e]=('incompatible' if r=='failed' else 'conflict','+'.join(prefix),'fails only together with the changes before it in the queue')
     restart=True; break
   prefix.append(e)
  if not restart: break
 out={e:('ready','','passes alone and together with the changes before it') for e in prefix}
 out.update(held)
 return ('done',out)

# ---- building a temporary revision --------------------------------------------------------------------------------------------------------
def _blob(c,text,now):
 data=text.encode('utf-8'); h=hashlib.sha256(data).hexdigest()
 if not c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone(): c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,now))
 return h
def _overlay(c,pid,latest,combo,now):
 """The changes of `combo`, in order, laid over the latest revision: (overlay {path: blob hash or None}, '') or (None, why it does not apply)."""
 from hubstore.patches import _apply
 cur=_manifest(c,pid,latest) or {}
 manifest=dict(cur)
 for pidx in combo:
  r=c.execute('SELECT base_rev,edits,state FROM change_proposals WHERE id=? AND project=?',(pidx,pid)).fetchone()
  if not r or r['state']!='open': return None,f'{pidx} is no longer waiting for review'
  try: base=_manifest(c,pid,r['base_rev']) or {}
  except ValueError: return None,f'the base revision of {pidx} has no files'
  others={p for p in set(base)|set(manifest) if base.get(p)!=manifest.get(p)}
  try: manifest,texts,done,conflicts,_m=_apply(c,manifest,json.loads(r['edits']),base,others)
  except ValueError as e: return None,f'{pidx}: {_cut(str(e),200)}'
  if conflicts: return None,f"{pidx}: {_cut(conflicts[0].get('why') or conflicts[0].get('reason') or str(conflicts[0]),200)}"
  for path,text in texts.items(): manifest[path]=_blob(c,text,now)
 ov={p:h for p,h in manifest.items() if cur.get(p)!=h}
 ov.update({p:None for p in cur if p not in manifest})
 return ov,''

def _cid(x):
 """A change's id as the proposals table keeps it: 'change:<id>' (as Approvals and propose_change show it) or the bare id."""
 x=str(x or '')
 return x[7:] if x.startswith('change:') else x

# ---- settings and the queue -----------------------------------------------------------------------------------------------------------------
def _settings(c,pid):
 r=c.execute('SELECT * FROM mq_settings WHERE project=?',(pid,)).fetchone()
 return dict(r) if r else None
def merge_queue_set(project_id: str,schedule_id: str='',on: bool=True,by: str='web'):
 """Admin: turn a project's merge queue on with one of its scheduled tests (Work Log, Scheduled tests), whose computers, image and approved
 commands run every queue test; on=false turns it off (queued changes stay queued)."""
 if not isinstance(on,bool): raise ValueError('on is true or false')
 now=time.time()
 with connect() as c:
  project(c,project_id)
  cur=_settings(c,project_id)
  sid=schedule_id or (cur or {}).get('schedule') or ''
  if on:
   s=c.execute('SELECT state FROM mt_schedules WHERE id=? AND project=?',(sid,project_id)).fetchone()
   if not s: raise ValueError('Name one of this project\'s scheduled tests (Work Log, Scheduled tests): the queue runs its check')
   if s['state']!='on': raise ValueError('Turn that scheduled test on first: the queue uses its approved commands')
  elif not cur: raise ValueError('The merge queue is not set up for this project')
  c.execute('INSERT INTO mq_settings(project,schedule,on_,updated,by) VALUES(?,?,?,?,?) ON CONFLICT(project) DO UPDATE SET schedule=excluded.schedule,on_=excluded.on_,updated=excluded.updated,by=excluded.by',
            (project_id,sid,1 if on else 0,now,str(by)[:64]))
 return merge_queue_view(project_id)

def merge_queue_add(project_id: str,proposal_id: str,by: str='web'):
 """Admin: put a change that waits for review at the end of the project's merge queue."""
 now=time.time(); proposal_id=_cid(proposal_id)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _settings(c,project_id): raise ValueError('Turn the merge queue on for this project first (merge_queue_set)')
  r=c.execute('SELECT state FROM change_proposals WHERE id=? AND project=?',(proposal_id,project_id)).fetchone()
  if not r: raise ValueError('No such proposed change in this project')
  if r['state']!='open': raise ValueError('That change no longer waits for review')
  if c.execute('SELECT 1 FROM mq_entries WHERE proposal=?',(proposal_id,)).fetchone(): raise ValueError('That change is already in the queue')
  n,top=c.execute('SELECT count(*),max(position) FROM mq_entries WHERE project=?',(project_id,)).fetchone()
  if n>=MQ_MAX: raise ValueError(f'The queue holds up to {MQ_MAX} changes')
  c.execute('INSERT INTO mq_entries(proposal,project,position,added,by,updated) VALUES(?,?,?,?,?,?)',(proposal_id,project_id,(top or 0)+1,now,str(by)[:64],now))
 return merge_queue_view(project_id)

def merge_queue_remove(project_id: str,proposal_id: str):
 """Admin: take a change out of the merge queue (the change itself still waits for review)."""
 proposal_id=_cid(proposal_id)
 with connect() as c:
  if not c.execute('DELETE FROM mq_entries WHERE proposal=? AND project=?',(proposal_id,project_id)).rowcount: raise ValueError('That change is not in the queue')
 return merge_queue_view(project_id)

def merge_queue_order(project_id: str,order: list):
 """Admin: set the intended merge order: every queued change, first to land first. Results for the old order are kept; the queue tests what
 the new order needs."""
 if not isinstance(order,list) or not all(isinstance(x,str) for x in order): raise ValueError('order lists the queued changes')
 order=[_cid(x) for x in order]
 with connect() as c:
  have=[r['proposal'] for r in c.execute('SELECT proposal FROM mq_entries WHERE project=? ORDER BY position',(project_id,))]
  if sorted(have)!=sorted(order) or len(set(order))!=len(order): raise ValueError('order must list every queued change once')
  for i,p in enumerate(order): c.execute('UPDATE mq_entries SET position=? WHERE proposal=?',(i+1,p))
 return merge_queue_view(project_id)

# ---- the background look --------------------------------------------------------------------------------------------------------------------
def _known(c,pid,rev):
 res={}
 for r in c.execute('SELECT combo,outcome FROM mq_tests WHERE project=? AND revision=? ORDER BY created',(pid,rev)):
  res[tuple(json.loads(r['combo']))]=r['outcome']
 return res
def _poll(c,pid,now):
 for t in c.execute("SELECT id,run FROM mq_tests WHERE project=? AND outcome='pending'",(pid,)).fetchall():
  x=c.execute('SELECT state,detail FROM mt_runs WHERE id=?',(t['run'],)).fetchone()
  if x and x['state'] in ('planned','dispatched','running'): continue
  st=x['state'] if x else 'missed'
  out='passed' if st=='passed' else 'failed' if st=='failed' else 'error'
  c.execute('UPDATE mq_tests SET outcome=?,detail=?,finished=? WHERE id=?',(out,_cut((x['detail'] if x else 'The run was lost'),400),now,t['id']))
def _step(c,pid,now):
 """One move for one project: settle a finished test, plan the next or record the verdict. True when something changed."""
 from hubstore import maint_tests as _mt
 st=_settings(c,pid)
 for r in c.execute("SELECT e.proposal FROM mq_entries e LEFT JOIN change_proposals p ON p.id=e.proposal WHERE e.project=? AND (p.id IS NULL OR p.state<>'open')",(pid,)).fetchall():
  c.execute('DELETE FROM mq_entries WHERE proposal=?',(r['proposal'],))   # it landed, was declined or withdrawn: it leaves the queue
 _poll(c,pid,now)
 entries=[r['proposal'] for r in c.execute('SELECT proposal FROM mq_entries WHERE project=? ORDER BY position,added',(pid,))]
 if not entries: return False
 latest=project(c,pid)['revision']
 known=_known(c,pid,latest)
 kind,what=plan(entries,known.get)
 if kind=='done':
  for e,(state,partner,why) in what.items():
   c.execute('UPDATE mq_entries SET state=?,partner=?,detail=?,revision=?,updated=? WHERE proposal=?',(state,partner,why,latest,now,e))
  return False
 for e in entries: c.execute("UPDATE mq_entries SET state='testing',revision=?,updated=? WHERE proposal=? AND (state<>'testing' OR revision IS NULL OR revision<>?)",(latest,now,e,latest))
 if kind=='wait' or not st or not st['on_']: return False
 if sum(1 for _ in known)>=MQ_TESTS_PER_REV:
  c.execute("UPDATE mq_entries SET state='waiting',detail=?,updated=? WHERE project=? AND state='testing'",(f'{MQ_TESTS_PER_REV} tests ran on revision {latest}: save or reorder to test again',now,pid))
  return False
 tid='mqt_'+secrets.token_hex(6)
 ov,why=_overlay(c,pid,latest,what,now)
 if ov is None:
  c.execute('INSERT INTO mq_tests(id,project,revision,combo,outcome,detail,created,finished) VALUES(?,?,?,?,?,?,?,?)',(tid,pid,latest,json.dumps(list(what)),'conflict',_cut(why,400),now,now))
  return True
 s=c.execute('SELECT * FROM mt_schedules WHERE id=?',(st['schedule'],)).fetchone()
 if not s or s['state']!='on':
  c.execute("UPDATE mq_entries SET detail=?,updated=? WHERE project=? AND state='testing'",('The queue\'s scheduled test is off: turn it on, or pick another (merge_queue_set)',now,pid))
  return False
 s=_mt._row(s); seq=c.execute('SELECT count(*) FROM mt_runs WHERE schedule=?',(s['id'],)).fetchone()[0]
 run=_mt._plan(c,s,now+(seq+1)*1e-3,'merge',now,revision=latest,overlay=ov or None)
 c.execute('INSERT INTO mq_tests(id,project,revision,combo,run,outcome,created) VALUES(?,?,?,?,?,?,?)',(tid,pid,latest,json.dumps(list(what)),run or '','pending' if run else 'error',now))
 if not run: c.execute('UPDATE mq_tests SET detail=?,finished=? WHERE id=?',('Could not plan a run',now,tid))
 return True

def mq_sweep(now=None):
 """The background look (the board's thread): for each project with queued changes, settle finished tests and plan the next ones."""
 now=time.time() if now is None else now; moved=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for pid in [r[0] for r in c.execute('SELECT DISTINCT project FROM mq_entries')]:
   for _ in range(MQ_STEPS):
    if not _step(c,pid,now): break
    moved+=1
   _step(c,pid,now)   # record the verdict when the last step settled everything
 return moved

# ---- reading it ---------------------------------------------------------------------------------------------------------------------------
def merge_queue_view(project_id: str):
 """Admin: a project's merge queue: its scheduled test, each queued change in order with its state, the change it is incompatible with and
 why, the tests run on the latest revision (each a temporary revision with the changes laid over it, and its result) and how many older
 results went stale when the project moved on."""
 mq_sweep()
 with connect() as c:
  p=project(c,project_id); st=_settings(c,project_id); latest=p['revision']
  titles={r['id']:r['title'] for r in c.execute('SELECT id,title FROM change_proposals WHERE project=?',(project_id,))}
  entries=[dict(proposal=_show(r['proposal']),title=titles.get(r['proposal'],''),state=r['state'],words=WORDS.get(r['state'],r['state']),partner=_show(r['partner']),
                why=r['detail'],revision=r['revision'],added=r['added']) for r in c.execute('SELECT * FROM mq_entries WHERE project=? ORDER BY position,added',(project_id,))]
  tests=[dict(id=r['id'],changes=[_show(x) for x in json.loads(r['combo'])],outcome=r['outcome'],run=r['run'],detail=r['detail'],created=r['created'],finished=r['finished'])
         for r in c.execute('SELECT * FROM mq_tests WHERE project=? AND revision=? ORDER BY created',(project_id,latest))]
  stale=c.execute('SELECT count(*) FROM mq_tests WHERE project=? AND revision<?',(project_id,latest)).fetchone()[0]
 return dict(project=project_id,revision=latest,on=bool(st and st['on_']),schedule=(st or {}).get('schedule',''),entries=entries,tests=tests,stale_results=stale,
             note='Every test is the latest revision with the changes laid over it; nothing is saved. Landing a change stays an approval in Approvals.')

def merge_queue_test(project_id: str,id: str):
 """Admin: one queue test as evidence: the changes it combined in order, the revision it ran on, the overlay of files it sent and the run's
 result and output, to reproduce the failure."""
 with connect() as c:
  t=c.execute('SELECT * FROM mq_tests WHERE id=? AND project=?',(id,project_id)).fetchone()
  if not t: raise ValueError('No such queue test')
  run=c.execute('SELECT state,detail,output,device,seconds,image_digest FROM mt_runs WHERE id=?',(t['run'],)).fetchone() if t['run'] else None
  latest=project(c,project_id)['revision']
 ch=[_show(x) for x in json.loads(t['combo'])]
 return dict(id=t['id'],changes=ch,revision=t['revision'],stale=t['revision']<latest,outcome=t['outcome'],detail=t['detail'],
             run=dict(run) if run else None,reproduce=f"Revision {t['revision']} with the edits of {', '.join(ch)} applied in that order, then the queue's scheduled test.")

# ---- Approvals: a queued change shows where it stands -----------------------------------------------------------------------------------
def _show(x):
 """Change ids as Approvals shows them (change:<id>); a group of them joined with +."""
 return '+'.join('change:'+p for p in str(x).split('+')) if x else ''
def _extras(c,row):
 try: r=c.execute('SELECT state,partner,detail FROM mq_entries WHERE proposal=?',(row['id'],)).fetchone()
 except Exception: return {}
 if not r: return {}
 return dict(merge_queue=dict(state=r['state'],words=WORDS.get(r['state'],r['state']),partner=_show(r['partner']),why=r['detail']))
def _hook():
 from hubstore import proposals as _cr
 if _extras not in _cr.ITEM_EXTRAS: _cr.ITEM_EXTRAS.append(_extras)
_hook()
