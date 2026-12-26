"""The runs the hub itself has out on a computer, for Agents now (hub 1.323.0; docs/agent-board.md).

Agents now lists the sessions that report themselves with their hooks. An agent that runs board work, a review, a breakdown, a quick task or a message
of a conversation works in a folder of its own, where no hook reports, so four busy agents showed as nobody. runs_add adds a row for each hand-off a
computer has claimed and not answered: the row goes with the answer. It has the shape of the others, with run true and, for board work, board (the
task's id) and the task's title; its session is run:<hand-off>. What a quick task or a conversation says is one person's own, so only its kind is told.
A run that also reports itself is listed once, by its own report. Runs that only write a text for a person's page (hubstore/text_runs.py) are left out."""
from hubstore.formats import _cut
from hubstore.settings import HANDOFF_DAYS

RUN_STARTS='A task was handed to this computer through AI Hub'   # how a client's own prompt for such a run begins (client tasks.py RUN_PROMPT)

def _what(r,talk):
 """(words, whether it is board work) for what this run does."""
 if not r['board']: return 'A message in a conversation' if talk else 'A quick task',False
 title=r['title']
 return ('Breaks down: ' if r['stage']=='breakdown' else 'Reviews: ' if r['stage']=='review' else '')+title,True
def _same(row,r,computer):
 """Whether a row that a session reported is this very run."""
 if row.get('run') or (row['computer'] or row['client'])!=computer or r['agent'] and row['agent']!=r['agent']: return False
 if r['id'] in (row['folder'],row['session']): return True
 if row['state']=='stopped' or row['updated']<(r['claimed'] or 0)-5: return False
 return row['task'].startswith(RUN_STARTS) or bool(r['project']) and row['project']==r['project']
def runs_add(c,out,now):
 """Add the runs to agent_status_list's rows (newest first)."""
 from hubstore.agent_status import STALE_MINUTES, TASK_CHARS, _computer
 from hubstore.circles import circle_view
 rows=c.execute("""SELECT h.id,h.agent,h.claimed_by,h.claimed,h.project AS hproject,h.lease_ttl,h.lease_until,k.label,k.fingerprint,u.name AS person,b.id AS board,b.title,b.stage,b.project AS bproject,
   l.updated AS live,l.state AS lstate,g.at AS printed,(SELECT 1 FROM talk_turns x WHERE x.handoff=h.id) AS talk FROM prompt_handoffs h JOIN tokens k ON k.id=h.claimed_by
   LEFT JOIN board_tasks b ON b.handoff=h.id LEFT JOIN board_live l ON l.handoff=h.id LEFT JOIN board_progress g ON g.handoff=h.id LEFT JOIN token_users m ON m.token=h.claimed_by LEFT JOIN users u ON u.id=m.user
   WHERE h.status='claimed' AND h.created>=? AND h.id NOT IN (SELECT handoff FROM text_runs) ORDER BY h.claimed DESC LIMIT 200""",(now-HANDOFF_DAYS*86400,)).fetchall()
 names={}; reported=list(out); added=[]
 for r in rows:
  r=dict(r,project=r['bproject'] or r['hproject'] or ''); key=r['fingerprint'] or 'key:'+r['claimed_by']
  if key not in names: names[key]=_computer(c,r['fingerprint'],r['label'])
  pc,name=names[key]
  mine=next((x for x in reported if _same(x,r,pc or r['claimed_by'])),None)
  if mine is not None: reported.remove(mine); continue   # one report stands for one run
  if r['project'] not in names: names[r['project']]=(c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone() or [''])[0] if r['project'] else ''
  text,board=_what(r,r['talk']); paused=r['lstate']=='paused'
  if board and not paused:
   circle=circle_view(c,c.execute('SELECT * FROM board_tasks WHERE id=?',(r['board'],)).fetchone()); paused=bool(circle and circle['waits'])
  seen=max(x for x in (r['claimed'],r['live'],r['printed'],r['lease_until']-r['lease_ttl'] if r['lease_until'] and r['lease_ttl'] else 0) if x is not None)
  added.append(dict(computer=pc,computer_name=name,client=r['claimed_by'],client_label=r['label'],agent=r['agent'] or 'agent',session='run:'+r['id'],project=r['project'],project_name=names[r['project']],
   folder='',state='asking' if paused else 'working',task=_cut(text,TASK_CHARS),updated=seen,stale=seen<now-STALE_MINUTES*60,run=True,**(dict(board=r['board']) if board else {}),**(dict(person=r['person']) if r['person'] else {})))
 if added: out+=added; out.sort(key=lambda x:-x['updated'])
