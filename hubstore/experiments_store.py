"""Where experiments are kept (hub 1.324.0; hubstore/experiments.py makes them, docs/experiments.md says what they are). Loaded early, since the triggers that
keep a copy of what a legal hold covers (hubstore/data_rules.py) name the tables, and a project's deletion (hubstore/revisions.py) cleans them.

experiments: a row per experiment: the project, whose computers and plans it uses (owner: a person's id, '' for the hub's own account), its plan as written
(plan), the plan as it was fixed at the start with everything it named resolved (frozen) and the fingerprint of that, the limits in force, and a log of what
happened to it since (started, stopped, a limit changed, runs added). exp_trials: a row per run, made at the start, so that one that never ran is seen as
missing. tries: the earlier tries of a run that was asked for again. New tables only."""
import json
from hubstore.db import connect
from hubstore.holds import HELD_PROJECTS, _rt_conf

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS experiments(id TEXT PRIMARY KEY,project TEXT NOT NULL,owner TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,state TEXT NOT NULL,why TEXT NOT NULL DEFAULT '',
  plan TEXT NOT NULL,frozen TEXT NOT NULL DEFAULT '{}',fingerprint TEXT NOT NULL DEFAULT '',limits TEXT NOT NULL DEFAULT '{}',log TEXT NOT NULL DEFAULT '[]',wait TEXT NOT NULL DEFAULT '',
  wait_until REAL NOT NULL DEFAULT 0,stop_after INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL,started REAL,since REAL,finished REAL);
 CREATE INDEX IF NOT EXISTS experiments_project ON experiments(project,created);
 CREATE INDEX IF NOT EXISTS experiments_state ON experiments(state);
 CREATE TABLE IF NOT EXISTS exp_trials(id TEXT PRIMARY KEY,experiment TEXT NOT NULL,project TEXT NOT NULL,place INTEGER NOT NULL,combo INTEGER NOT NULL,round INTEGER NOT NULL,seed BIGINT NOT NULL,
  state TEXT NOT NULL,ref TEXT NOT NULL DEFAULT '',extra TEXT NOT NULL DEFAULT '{}',who TEXT NOT NULL DEFAULT '',facts TEXT NOT NULL DEFAULT '{}',vals TEXT NOT NULL DEFAULT '{}',
  seconds REAL,cost REAL,tokens INTEGER,why TEXT NOT NULL DEFAULT '',output TEXT NOT NULL DEFAULT '',tries TEXT NOT NULL DEFAULT '[]',sent REAL,started REAL,finished REAL,UNIQUE(experiment,combo,round));
 CREATE INDEX IF NOT EXISTS exp_trials_experiment ON exp_trials(experiment,place);
 CREATE INDEX IF NOT EXISTS exp_trials_ref ON exp_trials(ref);
 CREATE INDEX IF NOT EXISTS exp_trials_who ON exp_trials(who,finished);
 CREATE INDEX IF NOT EXISTS exp_trials_project ON exp_trials(project);
 ''')
XP_WORDS_GONE='[removed after the hub\'s retention time]'
def experiments_tidy(c,now):
 """Raw data stays as long as its experiment does, since a result without it can't be checked. An owner who set a retention time for replies wins: then the words
 of a run go after it (what a hold covers stays), and its numbers stay."""
 days=_rt_conf(c).get('replies')
 if not days: return
 old=now-days*86400
 for t in c.execute(f"SELECT id,output,why,tries,finished FROM exp_trials WHERE project NOT IN {HELD_PROJECTS} AND ((finished<? AND output<>? AND (output<>'' OR why<>'')) OR tries<>'[]')",(old,XP_WORDS_GONE)).fetchall():
  over=t['finished'] is not None and t['finished']<old; tries=json.loads(t['tries'])
  for x in tries:   # an earlier try goes by its own day; what it cost stays
   if (x.get('finished') or now)<old and (x.get('why') or x.get('output')): x['why']=XP_WORDS_GONE; x['output']=''
  text=json.dumps(tries,ensure_ascii=False)
  if over and t['output']!=XP_WORDS_GONE or text!=t['tries']: c.execute('UPDATE exp_trials SET output=?,why=?,tries=? WHERE id=?',(XP_WORDS_GONE if over else t['output'],XP_WORDS_GONE if over and t['why'] else t['why'],text,t['id']))
def experiments_person_gone(c,user):
 """A person left: an experiment is the project's and stays, without them. One that is under way can't go on: it used their computers and plans."""
 c.execute("UPDATE experiments SET state='paused',why='The person who started it is no longer on this hub. Copy it to run it on your own computers.' WHERE owner=? AND state='running'",(user,))
 c.execute("UPDATE experiments SET owner='gone' WHERE owner=?",(user,))
