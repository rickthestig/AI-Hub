"""Where the project lead keeps what it knows (hub 1.320.0; hubstore/project_lead.py runs it), and how long. Loaded early, since the triggers that keep a copy
of what a legal hold covers (hubstore/data_rules.py) name the tables, and a project's deletion (hubstore/revisions.py) cleans them. New tables only.

- pl_leads: one row per project that ever had one: on or off, how it stands (state: on, stopped by a person, paused after failures), who switched it on (a
  person's id, '' for the hub's own account), its settings, its own summary of where things stand, and when it thinks next (wake_at, wake_why).
- pl_says: the conversation: who is person, lead or hub (a line the hub wrote itself, such as "Done: ..."). about: the lead's question an answer belongs to, apart
  from the person's own words.
- pl_turns: every time it thought: the text run, the writer, the last message it read, how it ended, and what it read that looked planted (odd).
- pl_work: what it wants done, one row each: new (goes on the board as soon as there is room), asks (waits for a person's Start), added (on the board: task),
  no (a person said no), dropped. covers: the board tasks whose cost is its own, also once they are removed. A row becomes a board item once: the board's own transaction flips it from new to added.
- pl_notes: what was decided: by a person (says: the message it is quoted from) or by the lead itself.
- pl_asks: its questions, answered by a person only. pl_helps: what it tells an agent that is stuck. pl_stuck: work of its own that needs somebody, which it
  looks at before the person is alerted."""
from hubstore.db import connect
from hubstore.holds import HELD_PROJECTS, HELD_USERS, rt_days

PL_TABLES=('pl_leads','pl_says','pl_turns','pl_work','pl_notes','pl_asks','pl_helps','pl_stuck')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS pl_leads(project TEXT PRIMARY KEY,is_on INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL DEFAULT 'on',owner TEXT NOT NULL DEFAULT '',settings TEXT NOT NULL DEFAULT '{}',
  stand TEXT NOT NULL DEFAULT '',stand_at REAL,why TEXT NOT NULL DEFAULT '',fails INTEGER NOT NULL DEFAULT 0,wake_at REAL,wake_why TEXT NOT NULL DEFAULT '',made REAL NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS pl_says(id INTEGER PRIMARY KEY AUTOINCREMENT,project TEXT NOT NULL,who TEXT NOT NULL,by_user TEXT NOT NULL DEFAULT '',text TEXT NOT NULL,at REAL NOT NULL,
  turn TEXT NOT NULL DEFAULT '',once TEXT NOT NULL DEFAULT '',about TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS pl_says_project ON pl_says(project,id);
 CREATE TABLE IF NOT EXISTS pl_turns(id TEXT PRIMARY KEY,project TEXT NOT NULL,state TEXT NOT NULL,writer TEXT NOT NULL DEFAULT '{}',upto INTEGER NOT NULL DEFAULT 0,why TEXT NOT NULL DEFAULT '',
  odd TEXT NOT NULL DEFAULT '',at REAL NOT NULL,done REAL);
 CREATE INDEX IF NOT EXISTS pl_turns_project ON pl_turns(project,at);
 CREATE TABLE IF NOT EXISTS pl_work(id TEXT PRIMARY KEY,project TEXT NOT NULL,n INTEGER NOT NULL,turn TEXT NOT NULL DEFAULT '',title TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',why TEXT NOT NULL DEFAULT '',
  after_ TEXT NOT NULL DEFAULT '[]',priority INTEGER NOT NULL DEFAULT 2,small INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL,task TEXT NOT NULL DEFAULT '',usd REAL NOT NULL DEFAULT 0,
  seen TEXT NOT NULL DEFAULT '',covers TEXT NOT NULL DEFAULT '[]',note TEXT NOT NULL DEFAULT '',held TEXT NOT NULL DEFAULT '',at REAL NOT NULL,updated REAL NOT NULL,UNIQUE(project,n));
 CREATE INDEX IF NOT EXISTS pl_work_task ON pl_work(task);
 CREATE TABLE IF NOT EXISTS pl_notes(id TEXT PRIMARY KEY,project TEXT NOT NULL,n INTEGER NOT NULL,kind TEXT NOT NULL,text TEXT NOT NULL,quote TEXT NOT NULL DEFAULT '',says INTEGER NOT NULL DEFAULT 0,
  at REAL NOT NULL,gone REAL,UNIQUE(project,n));
 CREATE TABLE IF NOT EXISTS pl_asks(id TEXT PRIMARY KEY,project TEXT NOT NULL,n INTEGER NOT NULL,question TEXT NOT NULL,options TEXT NOT NULL DEFAULT '[]',why TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,
  answer TEXT NOT NULL DEFAULT '',at REAL NOT NULL,done REAL,UNIQUE(project,n));
 CREATE INDEX IF NOT EXISTS pl_asks_project ON pl_asks(project,state);
 CREATE TABLE IF NOT EXISTS pl_helps(id TEXT PRIMARY KEY,project TEXT NOT NULL,task TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',text TEXT NOT NULL,state TEXT NOT NULL,at REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS pl_helps_task ON pl_helps(task,state);
 CREATE TABLE IF NOT EXISTS pl_stuck(task TEXT PRIMARY KEY,project TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',at REAL NOT NULL,state TEXT NOT NULL);
 ''')
def lead_forget(c,project_id):
 """Everything of one project's lead: its project is deleted, or its owner asked for it."""
 for t in PL_TABLES: c.execute(f'DELETE FROM {t} WHERE project=?',(project_id,))
def lead_blank(c,project_id):
 """An owner deletes what a lead was told and decided. The board work it added stays on its list, without its words, and so do its turns: they count for the limits."""
 for t in PL_TABLES:
  if t not in ('pl_work','pl_turns'): c.execute(f'DELETE FROM {t} WHERE project=?',(project_id,))
 c.execute("DELETE FROM pl_work WHERE project=? AND state<>'added'",(project_id,)); c.execute("UPDATE pl_work SET detail='',why='',note='' WHERE project=?",(project_id,))
def lead_person_gone(c,user):
 """A person leaves the hub: their words in a conversation stay the project's, without who said them, and a lead they switched on goes off."""
 c.execute("UPDATE pl_says SET by_user='' WHERE by_user=?",(user,))
 c.execute("UPDATE pl_leads SET is_on=0,owner='',wake_at=NULL,why='Whoever switched it on left the hub' WHERE owner=?",(user,))
def lead_tidy(c,now):
 """The retention times (hubstore/holds.py): what was said goes as prompts do. What was decided, the summary and the list of work stay: they are its memory."""
 if not c.execute('SELECT 1 FROM pl_leads LIMIT 1').fetchone(): return
 old=now-rt_days(c,'prompts')*86400; free=f'project NOT IN {HELD_PROJECTS}'
 c.execute(f'DELETE FROM pl_says WHERE at<? AND by_user NOT IN {HELD_USERS} AND {free}',(old,)); c.execute(f"DELETE FROM pl_turns WHERE at<? AND state<>'out' AND {free}",(old,))
 c.execute(f"DELETE FROM pl_asks WHERE at<? AND state<>'open' AND {free}",(old,)); c.execute(f"DELETE FROM pl_helps WHERE at<? AND state<>'new' AND {free}",(old,))
 c.execute(f"DELETE FROM pl_work WHERE updated<? AND state IN ('no','dropped') AND {free}",(old,))
 c.execute('DELETE FROM pl_stuck WHERE NOT EXISTS (SELECT 1 FROM board_tasks t WHERE t.id=pl_stuck.task)')
