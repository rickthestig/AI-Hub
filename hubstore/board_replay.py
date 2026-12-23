"""Replay, retry and compare board work (hub 1.156.0; Work Log P2, "replay a task from its original revision"; docs/work-log.md).

- replay_record: what one board task ran with: its original revision, its instructions (title, detail and the prompt its first agent got,
  with anything that looks like a secret taken out), the skill versions that prompt named, the files it referred to, its environment
  (runtime profile), its routing decisions (every hand-off: who, when, why another took over) and its checks (claim checks and checks
  before going live).
- board_replay_start: runs it again in an isolated preview, never in the project itself: a new project made from the original revision
  (mode replay) or from a revision the task saved (mode retry, retry from a checkpoint), with the recorded instructions, as a board task
  held to one agent. With up to three agents it compares them, one preview each. A preview has no home computer, so nothing is deployed,
  no deploy step is carried over, and the project's secrets are not copied; the prompt says so. Previews expire (1 to 168 hours, default
  24) and are deleted with their history when they do.
- board_replays: the replays of a task (or all), with each preview task's status, outcome, run time, revisions and claim check, side by side.
- board_replay_regression: adds a board task to the original project to write a regression test for what went wrong, with the evidence.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.redact import redact

RP_HOURS=(1,168); RP_COMPARE_MAX=3; RP_KEEP=200; RP_PROMPT_MAX=20000
RP_SECRET_LINE=re.compile(r'(?i)\b(?:api[_-]?key|access[_-]?key|token|password|passwd|secret|bearer|authorization)\b\s*[:=]|-----BEGIN [A-Z ]*PRIVATE KEY|\bssh-(?:rsa|ed25519) [A-Za-z0-9+/]{20,}|\b(?:AKIA|ghp_|gho_|github_pat_|sk-|xox[bp]-)[A-Za-z0-9_-]{8,}')
RP_PATH=re.compile(r'(?<![\w/.-])((?:[\w.-]+/)*[\w.-]+\.(?:py|js|ts|tsx|jsx|md|json|ya?ml|toml|css|html|sh|go|rs|java|kt|rb|php|sql|txt|cfg|ini))\b')
RP_NOTE=('Replay note: this is a replay in an isolated preview project made for comparison. Nothing here is deployed, no deploy step runs, '
 "and no credentials are provided: do not look for any in logs or old answers. Work only in this preview project.")

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_replays(id TEXT PRIMARY KEY,task TEXT NOT NULL,kind TEXT NOT NULL,project TEXT NOT NULL,preview TEXT NOT NULL,
  revision INTEGER NOT NULL,entry TEXT NOT NULL DEFAULT '',board_task TEXT NOT NULL DEFAULT '',created REAL NOT NULL,expires REAL NOT NULL,
  state TEXT NOT NULL,record TEXT NOT NULL DEFAULT '{}');
 CREATE INDEX IF NOT EXISTS board_replays_task ON board_replays(task,created);
 CREATE TABLE IF NOT EXISTS board_replay_pins(task TEXT PRIMARY KEY,entry TEXT NOT NULL);
 ''')

def rp_pinned(c,task_id):
 """The roster entry a replay's preview task is held to, or ''."""
 r=c.execute('SELECT entry FROM board_replay_pins WHERE task=?',(task_id,)).fetchone()
 return r[0] if r else ''

def _clean(text):
 """Text safe to hand to a replay: redacted, and lines that look like they carry a credential dropped."""
 lines=[l for l in redact(str(text or '')).splitlines() if not RP_SECRET_LINE.search(l)]
 return '\n'.join(lines)

def _base_revision(c,t,first_at):
 r=c.execute('SELECT max(revision) FROM checkpoints WHERE project=? AND created<=?',(t['project'],first_at)).fetchone()
 return int(r[0] or 0)

def rp_record(c,task_id):
 t=c.execute('SELECT * FROM board_tasks WHERE id=?',(task_id,)).fetchone()
 if not t: raise ValueError('No such board task')
 if t['kind']!='task': raise ValueError('Replay works on one board task, not an item: replay its tasks')
 if not t['project']: raise ValueError('This task has no project, so there is no revision to replay it from')
 from hubstore import work_log
 attempts=[dict(r) for r in c.execute('SELECT * FROM board_attempts WHERE task=? ORDER BY id',(task_id,))]
 hs=work_log._handoff_rows(c,t)
 first=next((h for h in hs if h['prompt']),None)
 first_at=min([a['at'] for a in attempts]+[h['created'] for h in hs]+[t['created']])
 base=_base_revision(c,t,first_at)
 prompt=_cut(_clean(first['prompt']),RP_PROMPT_MAX) if first else ''
 names=[r[0] for r in c.execute('SELECT name FROM skills')]
 used=[n for n in names if n and re.search(r'(?<![\w-])'+re.escape(n)+r'(?![\w-])',first['prompt'] if first else '')][:20]
 skills=[]
 for n in used:
  v=c.execute('SELECT max(version) FROM skill_versions WHERE name=? AND created<=?',(n,first_at+1)).fetchone()[0]
  skills.append(dict(name=n,version=v))
 refs=sorted(set(RP_PATH.findall(' '.join((t['title'],t['detail'] or '',prompt)))))[:40]
 from hubstore import environments
 env=environments.describe(c,t['project'])
 routing=[dict(at=a['at'],stage=a['stage'],entry=a['entry'],agent=a['label'],handoff=a['handoff']) for a in attempts]
 routing+=[dict(at=e['at'],event=redact(e['text'])) for e in c.execute('SELECT at,text FROM board_events WHERE task=? ORDER BY id',(task_id,))
  if work_log.wl_kind(e['text']) in ('provider','dispatch','failure')]
 routing.sort(key=lambda x:x['at'])
 from hubstore.board_verify import bv_history
 checks=[dict(verdict=v['checked_verdict'],candidate=v['candidate'],at=v['at'],stale=v['stale']) for v in bv_history(c,task_id)]
 revs=sorted({r for h in hs for r in work_log._tagged_saves(c,t['project'],h)})
 live=[]
 try:
  for rev in revs[-3:]:
   live+=[dict(revision=rev,name=r['name'],state=r['state']) for r in c.execute('SELECT name,state FROM live_check_results WHERE project=? AND revision=?',(t['project'],rev))]
 except Exception: pass
 from hubstore.board import _intent
 return dict(task=task_id,title=t['title'],project=t['project'],size=t['size'],base_revision=base,saved_revisions=revs,
  instructions=dict(title=t['title'],detail=_clean(t['detail']),prompt=prompt),skills=skills,references=refs,
  environment=dict(profile=env.get('profile'),choice=env.get('choice'),containers=bool(env.get('active'))),routing=routing[:60],
  checks=dict(claims=checks[:5],live=live[:30]),deploy_intent=_intent(c,task_id)=='deploy',outcome=work_log.wl_outcome(c,t)['state'])

def board_replay_plan(id: str):
 """Admin: what a replay of this board task would run with, and from where (nothing is sent): its original revision and the revisions it
 saved (checkpoints a retry can start from), instructions with secrets taken out, skill versions, files it referred to, environment,
 routing decisions and checks."""
 with connect() as c: return rp_record(c,id)

def _preview(c_unused,rec,start,label,hours,now):
 """Make the preview project: the original's files at `start`, its runtime profile, no home, no secrets."""
 from hubstore.projects import create_project
 from hubstore.revisions import checkpoint
 from hubstore.lookups import _manifest
 name=_cut(f"Replay: {rec['title']} ({label})",110)
 p=create_project(name,f"An isolated preview made to replay board task {rec['task']} from revision {start} of {rec['project']}. It expires and is deleted by itself.")
 with connect() as c:
  files=_manifest(c,rec['project'],start)
  row=c.execute('SELECT * FROM dev_projects WHERE project=?',(rec['project'],)).fetchone()
  if row:
   r=dict(row); r['project']=p['id']; cols=list(r)
   c.execute(f"DELETE FROM dev_projects WHERE project=?",(p['id'],))
   c.execute(f"INSERT INTO dev_projects({','.join(cols)}) VALUES({','.join('?'*len(cols))})",[r[k] for k in cols])
 if files: checkpoint(p['id'],0,f"Replay preview: the files of {rec['project']} at revision {start}",hashes=files,device='AI Hub',event_id='replay-'+p['id'])
 return p['id']

def board_replay_start(id: str,mode: str='replay',revision: int | None=None,entries: list | None=None,hours: int=24):
 """Admin: run a board task again in an isolated, expiring preview. mode replay starts from its original revision; mode retry starts from a
 revision it saved (revision, default its last save: retry from a checkpoint). entries: up to 3 roster entries (Board, Sub agents) to
 compare, one preview each, the task held to that agent; left out, the board picks as usual. hours: when the previews expire and are deleted
 (1 to 168). Nothing deploys: a preview has no home computer, no deploy step and no secrets."""
 if mode not in ('replay','retry'): raise ValueError('mode is replay or retry')
 if isinstance(hours,bool) or not isinstance(hours,int) or not RP_HOURS[0]<=hours<=RP_HOURS[1]: raise ValueError(f'hours is {RP_HOURS[0]} to {RP_HOURS[1]}')
 entries=list(entries or [])
 if len(entries)>RP_COMPARE_MAX or not all(isinstance(e,str) and e for e in entries): raise ValueError(f'entries is a list of up to {RP_COMPARE_MAX} roster entry ids')
 now=time.time()
 with connect() as c:
  rec=rp_record(c,id)
  roster={r['id']:dict(r) for r in c.execute('SELECT * FROM board_agents')}
  for e in entries:
   if e not in roster: raise ValueError(f'{e} is not on the board roster (Board, Sub agents)')
   if roster[e]['agent'].endswith('-cloud'): raise ValueError('A cloud agent cannot replay a task: it works from GitHub, not from a copy on the hub')   # 1.247.0
 if mode=='replay': start=rec['base_revision']
 else:
  if not rec['saved_revisions']: raise ValueError('This task saved no revision to retry from: replay it from its original revision instead')
  start=rec['saved_revisions'][-1] if revision is None else revision
  if start not in rec['saved_revisions']: raise ValueError('revision is one this task saved: '+', '.join(map(str,rec['saved_revisions'])))
 from hubstore import board
 out=[]
 for e in entries or ['']:
  label=(roster[e]['label'] or roster[e]['agent']) if e else 'any agent'
  pid=_preview(None,rec,start,label,hours,now)
  detail='\n\n'.join(x for x in (rec['instructions']['detail'],
   f"Retry from a checkpoint: the files are as the original task saved them at revision {start}; carry its work on from there." if mode=='retry' else '',
   RP_NOTE) if x)
  bt=board.board_task_add(_cut(('Retry: ' if mode=='retry' else 'Replay: ')+rec['title'],200),detail,project_id=pid,size=rec['size'] or 'small',kind='task',
   use_tools=True)['id']
  rid='rp_'+secrets.token_hex(6)
  with connect() as c:
   if e: c.execute('INSERT INTO board_replay_pins(task,entry) VALUES(?,?) ON CONFLICT(task) DO UPDATE SET entry=excluded.entry',(bt,e))
   c.execute('INSERT INTO board_replays(id,task,kind,project,preview,revision,entry,board_task,created,expires,state,record) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
    (rid,id,'compare' if len(entries)>1 else mode,rec['project'],pid,start,e,bt,now,now+hours*3600,'running',json.dumps(rec,default=str)[:200000]))
   c.execute('DELETE FROM board_replays WHERE task=? AND id NOT IN (SELECT id FROM board_replays WHERE task=? ORDER BY created DESC LIMIT ?)',(id,id,RP_KEEP))
   board._event(c,id,f"{'Retried' if mode=='retry' else 'Replayed'} from revision {start} in a preview"+(f' on {label}' if e else ''),now)
  out.append(dict(id=rid,preview=pid,board_task=bt,entry=e,agent=label,revision=start))
 try: board.board_tick()
 except Exception: pass
 return dict(task=id,mode=mode,revision=start,expires=now+hours*3600,replays=out,
  note='Each preview is a project of its own with no home computer: nothing is deployed. It is deleted when it expires.')

def board_replays(task: str=''):
 """Admin: replays (of one task, or the latest 50), with each preview task's status, outcome, run time, revisions it saved and its claim
 check, side by side. Expired previews are deleted first."""
 rp_sweep()
 from hubstore import work_log
 with connect() as c:
  rows=c.execute('SELECT * FROM board_replays WHERE task=? ORDER BY created DESC' if task else 'SELECT * FROM board_replays ORDER BY created DESC LIMIT 50',(task,) if task else ()).fetchall()
  out=[]
  for r in rows:
   t=c.execute('SELECT * FROM board_tasks WHERE id=?',(r['board_task'],)).fetchone()
   view=dict(id=r['id'],task=r['task'],kind=r['kind'],preview=r['preview'],revision=r['revision'],entry=r['entry'],created=r['created'],expires=r['expires'],state=r['state'])
   if t:
    hs=work_log._handoff_rows(c,t)
    secs=[h['finished']-h['claimed'] for h in hs if h['finished'] and h['claimed']]
    from hubstore.board_verify import bv_view
    v=bv_view(c,t['id'])
    view.update(status=t['status'],outcome=work_log.wl_outcome(c,t)['state'],seconds=round(sum(secs),1) if secs else None,
     agent=next((a['label'] for a in c.execute('SELECT label FROM board_attempts WHERE task=? ORDER BY id LIMIT 1',(t['id'],))),''),
     revisions=sorted({x for h in hs for x in work_log._tagged_saves(c,t['project'],h)}),claims=(v or {}).get('checked_verdict'),note=t['note'])
   out.append(view)
 return dict(replays=out)

def rp_sweep(now=None):
 """Delete expired previews (the project and its history) and mark their replays expired."""
 now=now or time.time()
 with connect() as c:
  rows=c.execute("SELECT * FROM board_replays WHERE state='running' AND expires<=?",(now,)).fetchall()
 from hubstore.revisions import project_delete
 for r in rows:
  try: project_delete(r['preview'],r['preview'])
  except Exception: pass
  with connect() as c:
   c.execute("UPDATE board_replays SET state='expired' WHERE id=?",(r['id'],))
   c.execute("UPDATE board_tasks SET status='cancelled',note='The replay preview expired',updated=? WHERE id=? AND status NOT IN ('done','cancelled')",(now,r['board_task']))
   c.execute('DELETE FROM board_replay_pins WHERE task=?',(r['board_task'],))
 return len(rows)

def board_replay_regression(id: str):
 """Admin: add a board task to the original project that writes a regression test for what went wrong in this task: its failure, its
 failure cause, claims that did not match and review findings, from the Work Log. It goes through the board like any task (review included)."""
 from hubstore import board, work_log
 with connect() as c:
  t=c.execute('SELECT * FROM board_tasks WHERE id=?',(id,)).fetchone()
  if not t or t['kind']!='task': raise ValueError('No such board task')
  if not t['project']: raise ValueError('This task has no project to add a test to')
  s=work_log._summary(c,t); out=work_log.wl_outcome(c,t)
  fixes=[redact(e[0]) for e in c.execute('SELECT text FROM board_events WHERE task=? ORDER BY id',(id,)) if 'FIX' in e[0]][-3:]
 evidence=[f"Original task: {t['title']} ({id}), outcome {out['label'].lower()}."]
 if s['failure']: evidence.append('Its failure: '+_clean(s['failure']))
 if s.get('cause'): evidence.append('Failure cause: '+s['cause'])
 evidence+=['Claim that did not match: '+f['claim']+' ('+f['evidence']+')' for f in out['unresolved']]
 evidence+=['Review asked: '+_cut(_clean(f),400) for f in fixes]
 if len(evidence)==1: raise ValueError('Nothing went wrong in this task to write a regression test for')
 detail=('Write a regression test that fails on the problem below and passes once it is fixed. Put it with the project\'s other tests, '
  'run it, and say which file it is in. Do not change the code under test in this task.\n\n'+'\n'.join('- '+_cut(x,600) for x in evidence))
 got=board.board_task_add(_cut('Regression test: '+t['title'],200),detail,project_id=t['project'],size='small',kind='task')
 with connect() as c: board._event(c,id,'A regression test was asked for in a new task',time.time())
 return dict(task=got['id'],title=got.get('title'),evidence=evidence)
