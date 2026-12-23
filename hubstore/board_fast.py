"""Move to review and skip review on the board (hub 1.134.0, client aihub-1.65.0; Erek, Dec 16: "Maybe a move to review button for tasks in the
underway queue, also an option to skip review and prioritize functionality"). docs/agent-board.md, Move to review and Skip review.

Move to review (board_task_set to_review=true, the Move to review button on an Underway task's card and in its pop-up):
- Work running on a computer whose client can wrap up (aihub-1.65.0 or newer: it says so with prompt_handoff_live can=['wrap']): the hub
  sends that computer a wrap steer (hubstore/board_live.py). The client stops the agent and hands back what it has so far as a finished run:
  its answer, a patch it already wrote, or (a Docker OpenCode worker that had not written one yet) a patch of its checkout as the agent left
  it. That answer then goes through the usual steps (the project's checks, a staged change landing), and the task goes to review on its own,
  marked as stopped early, even when the board's review is off or the task skips review, and even when it is part of an item whose other tasks
  are still going (it does not wait for them). The reviewer is told it was stopped early and may be unfinished.
- Work offered and not taken yet: refused, since nothing was done yet (Pause or Cancel it instead).
- Work running where the client cannot wrap up (older client, or no live view): when an earlier round left an answer (a task sent back with
  a fix), the run is withdrawn and that earlier answer goes to review; otherwise refused, with the client update that makes it possible.
- A leader's work through its API (no computer) is quick and is not wrapped up: refused.

Skip review (put working code first): a task's finished work goes straight to Done, with no leader or worker review, once its own checks have
passed (for a Docker project, the project's check preset and the client's own gates; a staged change still lands first). Set per task or
item (board_task_set skip_review 'skip', 'review' or '' to follow its item, then its project), when adding (board_task_add skip_review), or
per project (board_skip_project_set). It is off unless set. A project with required review (a dev_checks preset that starts with review-,
hubstore/environments.py) never skips: required review wins, and the task and the project's setting say so.

New tables only (board_early, board_skip); plain SQL (SQLite and PostgreSQL)."""
import time
from hubstore.db import connect

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_early(task TEXT PRIMARY KEY,handoff TEXT NOT NULL DEFAULT '',by_who TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL DEFAULT 'out',at REAL NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS board_skip(scope TEXT NOT NULL,id TEXT NOT NULL,choice TEXT NOT NULL,by_who TEXT NOT NULL DEFAULT '',at REAL NOT NULL DEFAULT 0,
  PRIMARY KEY(scope,id));
 ''')

EARLY_NOTE='Moved to review early: the agent was stopped before it said it was done'
WRAPPING='Moving to review: the agent is wrapping up and handing back what it has so far'
SKIP_CHOICES=('skip','review','')

# ---- Move to review ----
def to_review(c,r,now,by='you'):
 """board_task_set to_review: move an Underway task's work to review now (see the docstring above). Returns (hand-off to withdraw or '',
 what happened, for the history). Raises ValueError with what to do instead when it cannot."""
 from hubstore import board, board_live
 if r['kind']!='task': raise ValueError('Open one of its tasks to move it to review: an item is reviewed when its tasks are')
 if r['status']!='underway': raise ValueError('Only a task that is Underway moves to review')
 if r['stage'] not in ('','work','fix'): raise ValueError('It is not being worked on now')
 if not r['handoff']: raise ValueError('No work of it is out now: it goes out at the board\'s next look')
 if r['handoff']=='api': raise ValueError('A leader is doing it through its API, which takes only moments: wait for its answer')
 h=c.execute('SELECT status,worker_proposal,lease_saved FROM prompt_handoffs WHERE id=?',(r['handoff'],)).fetchone()
 if not h or h['status']=='pending': raise ValueError('No computer has started it yet, so there is nothing to review. Pause or cancel it instead')
 if h['status']!='claimed' or h['worker_proposal']: raise ValueError('Its run has already finished: its answer goes to review at the board\'s next look')
 from hubstore.cloud_agents import cloud_handoff
 if cloud_handoff(c,r['handoff']): raise ValueError('It works in the cloud: stop it, or wait and bring its result back')   # 1.247.0
 early=c.execute('SELECT * FROM board_early WHERE task=?',(r['id'],)).fetchone()
 if early and early['handoff']==r['handoff']: raise ValueError('It is already being moved to review')
 v=board_live.live_view(c,r)
 open_={x[0] for x in c.execute("SELECT kind FROM board_steers WHERE handoff=? AND state IN ('waiting','sent')",(r['handoff'],))}
 if 'takeover' in open_: raise ValueError('It is being stopped for you to take over')
 if v and v['steerable'] and board_live.can(c,r['handoff'],'wrap'):
  board_live.add_steer(c,r,'wrap','',by,now)
  c.execute('INSERT INTO board_early(task,handoff,by_who,state,at) VALUES(?,?,?,?,?) ON CONFLICT(task) DO UPDATE SET handoff=excluded.handoff,'
            'by_who=excluded.by_who,state=excluded.state,at=excluded.at',(r['id'],r['handoff'],by,'out',now))
  board._set(c,r['id'],now,note=WRAPPING)
  return '',None
 if r['result'] and not h['lease_saved']:   # an earlier round's answer (a task sent back with a fix): withdraw this run and review that one
  c.execute('INSERT INTO board_early(task,handoff,by_who,state,at) VALUES(?,?,?,?,?) ON CONFLICT(task) DO UPDATE SET handoff=excluded.handoff,'
            "by_who=excluded.by_who,state=excluded.state,at=excluded.at",(r['id'],'',by,'review',now))
  board._set(c,r['id'],now,status='review',stage='review',handoff='',reviewer='',note='')
  board._event(c,r['id'],('You' if by=='you' else by)+" moved it to review: this computer's client cannot wrap up a run, so the run was "
               'withdrawn and the answer from its last round goes to review',now)
  return r['handoff'],None
 why=v['why'] if v and not v['steerable'] else ''
 raise ValueError("This computer's AI Hub client cannot wrap up a running task and hand back what it has (it needs aihub-1.65.0 or later: "
                  'aihub.py update there)'+(' ('+why+')' if why else '')+'. Wait for it to finish, or Restart it')

def early_finished(c,t):
 """_collect: t's work came back. True when it was moved to review early (its wrap steer was sent to that run): it goes to review now."""
 e=c.execute('SELECT * FROM board_early WHERE task=?',(t['id'],)).fetchone()
 if not e or e['state']!='out' or e['handoff']!=t['handoff']: return False
 c.execute("UPDATE board_early SET state='review',handoff='' WHERE task=?",(t['id'],))
 return True

def early_tasks(c):
 """The tasks moved to review early whose review has not come back yet (for _plan: each is reviewed on its own, now)."""
 c.execute("DELETE FROM board_early WHERE task NOT IN (SELECT id FROM board_tasks WHERE status IN ('underway','review'))")
 c.execute("DELETE FROM board_early WHERE state='out' AND handoff NOT IN (SELECT handoff FROM board_tasks WHERE id=board_early.task)")
 return {x[0] for x in c.execute("SELECT task FROM board_early WHERE state='review'")}

def early_done(c,task):
 c.execute('DELETE FROM board_early WHERE task=?',(task,))

def early_line(c,t):
 """The reviewer's note for a task moved to review early, or ''."""
 e=c.execute("SELECT 1 FROM board_early WHERE task=? AND state='review'",(t['id'],)).fetchone()
 if not e: return ''
 return ('A person stopped this work early and moved it to review, so it may be unfinished. Say what is done and whether it works as far as '
         'it goes. PASS only when the task as written is done; otherwise FIX: with the steps that are left.')

def early_view(c,r):
 e=c.execute('SELECT state,by_who,at FROM board_early WHERE task=?',(r['id'],)).fetchone()
 return dict(state=e['state'],at=e['at']) if e else None

# ---- Skip review ----
def _skip_choice(c,scope,id):
 if not id: return ''
 r=c.execute('SELECT choice FROM board_skip WHERE scope=? AND id=?',(scope,id)).fetchone()
 return r[0] if r else ''

def skip_set(c,scope,id,choice,by='you',now=None):
 if choice not in SKIP_CHOICES: raise ValueError("skip_review is 'skip', 'review' or '' (follow its item, then its project)")
 if not choice: c.execute('DELETE FROM board_skip WHERE scope=? AND id=?',(scope,id)); return
 c.execute('INSERT INTO board_skip(scope,id,choice,by_who,at) VALUES(?,?,?,?,?) ON CONFLICT(scope,id) DO UPDATE SET choice=excluded.choice,'
           'by_who=excluded.by_who,at=excluded.at',(scope,id,choice,by,now or time.time()))

def skip_for(c,t):
 """Whether t's finished work skips review: (True, why) or (False, why or ''). Its own choice, else its item's, else its project's."""
 own=_skip_choice(c,'task',t['id']); item=_skip_choice(c,'task',t['product']) if t['product'] else ''; proj=_skip_choice(c,'project',t['project'])
 choice,where=next(((x,w) for x,w in ((own,'this task'),(item,'its item'),(proj,'its project')) if x),('',''))
 if choice!='skip': return False,''
 if t['project'] and _required(c,t['project']): return False,'Its project requires review, which wins over skip review'
 return True,f'skip review is on for {where}'

def _required(c,project):
 from hubstore import environments
 try: return bool(environments.describe(c,project).get('require_review'))
 except (ValueError,KeyError): return False

def skip_view(c,r,full=False):
 """For a task's or item's view: its own choice, and (full) whether its work skips review and why."""
 own=_skip_choice(c,'task',r['id'])
 if not full: return dict(choice=own)
 if r['kind']!='task':
  req=bool(r['project']) and _required(c,r['project'])
  return dict(choice=own,project=_skip_choice(c,'project',r['project']),required=req)
 on,why=skip_for(c,r)
 return dict(choice=own,on=on,why=why,required=bool(r['project']) and _required(c,r['project']),project=_skip_choice(c,'project',r['project']))

def board_skip_project_set(project_id: str,skip: bool):
 """Admin (portal): skip review for every task of a project (off by default). A task or item's own choice still wins, and a project with
 required review never skips."""
 if not isinstance(skip,bool): raise ValueError('skip is true or false')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('No such project')
  skip_set(c,'project',project_id,'skip' if skip else '',now=now)
  req=_required(c,project_id)
 return dict(project=project_id,skip=skip,required=req,
             note='This project requires review, which wins: its tasks are still reviewed' if skip and req else '')

def board_skip_projects():
 """Admin (portal): the projects with skip review on, and which of them require review (so it does not apply)."""
 with connect() as c:
  rows=c.execute("SELECT id FROM board_skip WHERE scope='project' AND choice='skip' ORDER BY id").fetchall()
  return dict(projects=[dict(project=x[0],required=_required(c,x[0])) for x in rows])

def forget(c,task):
 """board_task_remove: its rows here go with it."""
 c.execute('DELETE FROM board_early WHERE task=?',(task,)); c.execute("DELETE FROM board_skip WHERE scope='task' AND id=?",(task,))
