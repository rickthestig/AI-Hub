"""Where tasks for people are kept (hub 1.259.0; hubstore/people_tasks.py gives them, ticks them off and reminds, docs/tasks-for-people.md), and how long.
Loaded early, since the triggers that keep a copy of what a legal hold covers (hubstore/data_rules.py) name the table, and a project's deletion
(hubstore/revisions.py) cleans it.

They are not rows of board_tasks on purpose: much reads that table for agents and models (search, Ask the hub, start pages), and an older hub would hand such
a row to an agent. Nothing that a key or a model can reach reads these three.
- people_tasks: a row per task. who: '' the hub's own account, a person's id, or 'name' for somebody without an account (who_name). by_user: who gave it ('' the
  hub's own account, a co-owner's id, or 'outside:<id>'). due: the start of the day in the task's own zone, or with due_time the moment; due_set: when that
  date was set. state: open, done, back (they said they can't, or left the hub) or cancelled.
- people_waits: board work that waits for one, held on the board by a row of board_paused with by 'person', or by your own pause (by 'web'), which ends first. state: waits,
  done, cancelled (the task was cancelled and the work let go with it; Undo holds it again, as after done) or let_go (somebody resumed it: it went on without them).
- people_from (1.276.0): which flow's run and step, or which rule and event, a task came from (hubstore/person_steps.py). No words.
- people_told: which alert went out for which task, so none goes twice; and two marks: ticked (somebody else than the person said it is done), gone (why is the hub's
  own sentence, not the person's words).
New tables only; plain SQL (SQLite and PostgreSQL). An older hub leaves the work paused: it hands none of it out."""
from hubstore.db import connect
from hubstore.holds import HELD_PROJECTS, HELD_USERS

PT_KEEP=400*86400   # how long a finished or cancelled one is kept
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS people_tasks(id TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',words TEXT NOT NULL,more TEXT NOT NULL DEFAULT '',who TEXT NOT NULL DEFAULT '',
  who_name TEXT NOT NULL DEFAULT '',by_user TEXT NOT NULL DEFAULT '',by_name TEXT NOT NULL DEFAULT '',due REAL,due_time INTEGER NOT NULL DEFAULT 0,due_set REAL NOT NULL DEFAULT 0,
  tz TEXT NOT NULL DEFAULT '',utc_offset INTEGER,remind INTEGER NOT NULL DEFAULT 1,state TEXT NOT NULL DEFAULT 'open',answer TEXT NOT NULL DEFAULT '',why TEXT NOT NULL DEFAULT '',
  made REAL NOT NULL,updated REAL NOT NULL,finished REAL);
 CREATE INDEX IF NOT EXISTS people_tasks_state ON people_tasks(state,due);
 CREATE INDEX IF NOT EXISTS people_tasks_project ON people_tasks(project);
 CREATE TABLE IF NOT EXISTS people_waits(task TEXT NOT NULL,work TEXT NOT NULL,since REAL NOT NULL,state TEXT NOT NULL DEFAULT 'waits',PRIMARY KEY(task,work));
 CREATE INDEX IF NOT EXISTS people_waits_work ON people_waits(work,state);
 CREATE TABLE IF NOT EXISTS people_from(task TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',run TEXT NOT NULL,step TEXT NOT NULL,work TEXT NOT NULL DEFAULT '',mark TEXT NOT NULL DEFAULT '',at REAL NOT NULL,UNIQUE(run,step));
 CREATE TABLE IF NOT EXISTS people_told(task TEXT NOT NULL,what TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(task,what));
 ''')

def pt_forget(c,where,args):
 """Delete these tasks and what hangs on them. Work that still waited stays held, now as an ordinary pause of yours: it never goes out because a row went."""
 mine=f'(SELECT id FROM people_tasks WHERE {where})'
 c.execute(f"UPDATE board_paused SET by='web' WHERE by='person' AND task IN (SELECT work FROM people_waits WHERE state='waits' AND task IN {mine}) "
  f"AND task NOT IN (SELECT work FROM people_waits WHERE state='waits' AND task NOT IN {mine})",(*args,*args))
 for t in ('people_waits','people_told','people_from'): c.execute(f'DELETE FROM {t} WHERE task IN {mine}',args)
 return c.execute(f'DELETE FROM people_tasks WHERE {where}',args).rowcount
def pt_tidy(c,now):
 """Finished and cancelled ones go after 400 days; what a legal hold covers stays."""
 return pt_forget(c,f"state IN ('done','cancelled') AND updated<? AND project NOT IN {HELD_PROJECTS} AND who NOT IN {HELD_USERS} AND by_user NOT IN {HELD_USERS}",(now-PT_KEEP,))
def pt_forget_person(c,user):
 """A person's data is deleted (hubstore/data_rules.py): what they wrote and their name go, the task itself stays with who gave it."""
 c.execute("UPDATE people_tasks SET who='name',who_name='',answer='',why='' WHERE who=?",(user,))
 c.execute("UPDATE people_tasks SET by_user='',by_name='' WHERE by_user=?",(user,))
def pt_hub_says(c,id,now): c.execute("INSERT INTO people_told(task,what,at) VALUES(?,'gone',?) ON CONFLICT(task,what) DO UPDATE SET at=excluded.at",(id,now))
def pt_person_gone(c,user,name,now):
 """In the transaction in which a person leaves the hub or is turned off: their open tasks go back to who gave them. The work that waits stays waiting."""
 for r in c.execute("SELECT id FROM people_tasks WHERE who=? AND state='open'",(user,)).fetchall():
  c.execute("UPDATE people_tasks SET state='back',why=?,updated=? WHERE id=?",(f'{name} left the hub',now,r[0])); c.execute("DELETE FROM people_told WHERE task=? AND what='back'",(r[0],)); pt_hub_says(c,r[0],now)
