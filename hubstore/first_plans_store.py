"""Where the plans of Say what you want to make are kept (hub 1.331.0; hubstore/first_plans.py makes them), and how long. Loaded early, since the triggers that
keep a copy of what a legal hold covers (hubstore/data_rules.py) name the table.

first_plans: a row per idea: whose it is (a person's id, '' for the hub's own account), what they answered, the text run that writes its plan, the plan, marks (who
wrote it, why it failed, what Make is about to do), and what came of it: the project and its item on the board. New table only."""
from hubstore.db import connect
from hubstore.holds import HELD_USERS, rt_days

FP_KEEP=20*86400   # an idea nothing was made of
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS first_plans(id TEXT PRIMARY KEY,owner TEXT NOT NULL DEFAULT '',answers TEXT NOT NULL DEFAULT '{}',handoff TEXT NOT NULL DEFAULT '',plan TEXT NOT NULL DEFAULT '',
  marks TEXT NOT NULL DEFAULT '{}',project TEXT NOT NULL DEFAULT '',item TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS first_plans_owner ON first_plans(owner,updated);
 CREATE INDEX IF NOT EXISTS first_plans_handoff ON first_plans(handoff);
 ''')
def first_plans_tidy(c,now):
 """An idea goes 20 days after its last change, or with the retention time of prompts when that is shorter; what a hold covers stays."""
 c.execute(f'DELETE FROM first_plans WHERE updated<? AND owner NOT IN {HELD_USERS}',(now-min(FP_KEEP,max(1,rt_days(c,'prompts'))*86400),))
