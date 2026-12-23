"""Where the questions people ask the hub are kept (hub 1.252.0; hubstore/hub_answers.py asks and answers them), and how long. Loaded early, since the triggers
that keep a copy of what a legal hold covers (hubstore/data_rules.py) name the table, and a project's deletion (hubstore/revisions.py) cleans it.

hub_answers: a row per question: whose (a person's id, '' for the hub's own account), its thread (the first question and those that follow it up), the words, the
project it was asked in ('' for all), the sources with up to 300 characters of each, the text run that writes the answer, the answer, and marks: which
sources were sent to whom. New table only."""
import json
from hubstore.db import connect
from hubstore.holds import HELD_PROJECTS, HELD_USERS, RT_GONE, rt_days

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS hub_answers(id TEXT PRIMARY KEY,owner TEXT NOT NULL DEFAULT '',thread TEXT NOT NULL,question TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',
  sources TEXT NOT NULL DEFAULT '[]',handoff TEXT NOT NULL DEFAULT '',text TEXT NOT NULL DEFAULT '',marks TEXT NOT NULL DEFAULT '{}',created REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS hub_answers_owner ON hub_answers(owner,created);
 CREATE INDEX IF NOT EXISTS hub_answers_thread ON hub_answers(thread,created);
 CREATE INDEX IF NOT EXISTS hub_answers_handoff ON hub_answers(handoff);
 ''')

_AN_LAST=[0.0]; AN_EVERY=3600   # when it was last looked whether a project is gone
FIXED_LESS='A part of this answer was about a project that is gone, or that you can no longer read.'   # what stands for the hub's own answer (marks.fixed) then
def answers_tidy(c,now):
 """The retention times (hubstore/holds.py): question and sources as prompts, the answer as replies; what a hold covers stays."""
 _answers_gone(c,now); p,r=rt_days(c,'prompts'),rt_days(c,'replies'); free=f'owner NOT IN {HELD_USERS} AND project NOT IN {HELD_PROJECTS}'
 c.execute(f'DELETE FROM hub_answers WHERE created<? AND {free}',(now-max(p,r)*86400,))
 if p<r: c.execute(f"UPDATE hub_answers SET question='',sources='[]' WHERE created<? AND question<>'' AND {free}",(now-p*86400,))
 if r<p: c.execute(f"UPDATE hub_answers SET text='',marks='{{}}' WHERE created<? AND text<>'' AND {free}",(now-r*86400,))
def _answers_gone(c,now):
 """Once an hour, and first when the hub starts: what is left of projects that an older hub deleted, which does not know these tables."""
 if 0<=now-_AN_LAST[0]<AN_EVERY: return
 _AN_LAST[0]=now; named=set()
 for r in c.execute(f'SELECT project,sources,marks FROM hub_answers WHERE owner NOT IN {HELD_USERS}').fetchall():
  m=json.loads(r['marks']); named|={r['project'],*(s['project'] for s in json.loads(r['sources']) if s.get('title') or s.get('text')),*m.get('projects',[]),*(m.get('fixed') or {}).get('projects',[])}
 for r in c.execute(f'SELECT x.projects FROM text_runs x JOIN prompt_handoffs h ON h.id=x.handoff WHERE h.prompt<>? AND x.owner NOT IN {HELD_USERS}',(RT_GONE,)).fetchall(): named|=set(json.loads(r['projects']))
 here={r[0] for r in c.execute('SELECT id FROM projects')}
 for p in named-here-{'','?'}: answers_project_gone(c,p)   # ?: text_runs.TEXT_UNKNOWN
def answers_project_gone(c,project_id):
 """A project is deleted (hubstore/revisions.py): questions asked in it go, and with others its words among the sources, an answer written from them and the
 text that a writer was given."""
 c.execute('DELETE FROM hub_answers WHERE project=?',(project_id,))
 for r in c.execute(f"SELECT id,sources,marks FROM hub_answers WHERE instr(sources,?)>0 AND owner NOT IN {HELD_USERS}",(json.dumps(project_id),)).fetchall():
  c.execute('UPDATE hub_answers SET sources=? WHERE id=?',(json.dumps([dict(s,title='',text='',hits=[]) if s['project']==project_id else s for s in json.loads(r['sources'])],ensure_ascii=False),r['id']))
  m=json.loads(r['marks'])
  if project_id in m.get('projects',[]): c.execute("UPDATE hub_answers SET text='',marks=?,handoff='' WHERE id=?",(json.dumps({k:m[k] for k in ('fixed',) if k in m},ensure_ascii=False),r['id']))   # with no run, an answer still on its way finds nothing
 for r in c.execute(f"SELECT id,marks FROM hub_answers WHERE instr(marks,?)>0 AND owner NOT IN {HELD_USERS}",(json.dumps(project_id),)).fetchall():   # the hub's own answer, which names its tasks
  m=json.loads(r['marks']); f=m.get('fixed')
  if not f or project_id not in f.get('projects',[]): continue
  m['fixed']=dict(f,answer=FIXED_LESS,evidence=[e for e in f['evidence'] if e.get('project')!=project_id],projects=[p for p in f['projects'] if p!=project_id])
  if not m['fixed']['evidence']: m.pop('fixed')
  c.execute('UPDATE hub_answers SET marks=? WHERE id=?',(json.dumps(m,ensure_ascii=False),r['id']))
 for (h,) in c.execute(f"SELECT handoff FROM text_runs WHERE instr(projects,?)>0 AND owner NOT IN {HELD_USERS}",(json.dumps(project_id),)).fetchall():
  c.execute("UPDATE prompt_handoffs SET prompt=?,reply=CASE WHEN reply IS NULL THEN NULL ELSE ? END,status=CASE WHEN status='pending' THEN 'cancelled' ELSE status END WHERE id=?",(RT_GONE,RT_GONE,h))
