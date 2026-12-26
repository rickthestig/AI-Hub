"""Where the drafts of Write it up are kept (hub 1.297.0; hubstore/write_ups.py makes them), and how long. Loaded early, since the triggers that keep a copy
of what a legal hold covers (hubstore/data_rules.py) name the table, and a project's deletion (hubstore/revisions.py) cleans it.

write_ups: a row per draft: the project, whose it is (a person's id, '' for the hub's own account), its kind, ask (for whom, how long, since when), the facts
that went to the writer as they were then, numbered, the text run that writes it, the text, and marks (who wrote it, why it failed). New table only."""
from hubstore.db import connect
from hubstore.holds import HELD_PROJECTS, HELD_USERS, rt_days

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS write_ups(id TEXT PRIMARY KEY,project TEXT NOT NULL,owner TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,ask TEXT NOT NULL DEFAULT '{}',facts TEXT NOT NULL DEFAULT '[]',
  handoff TEXT NOT NULL DEFAULT '',text TEXT NOT NULL DEFAULT '',marks TEXT NOT NULL DEFAULT '{}',created REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS write_ups_project ON write_ups(project,owner,created);
 CREATE INDEX IF NOT EXISTS write_ups_handoff ON write_ups(handoff);
 ''')
def write_ups_tidy(c,now):
 """The retention times (hubstore/holds.py): the facts and what was asked as prompts, the draft as replies; what a hold covers stays."""
 p,r=rt_days(c,'prompts'),rt_days(c,'replies'); free=f'owner NOT IN {HELD_USERS} AND project NOT IN {HELD_PROJECTS}'
 c.execute(f'DELETE FROM write_ups WHERE updated<? AND {free}',(now-max(p,r)*86400,))
 if p<r: c.execute(f"UPDATE write_ups SET ask='{{}}',facts='[]' WHERE updated<? AND facts<>'[]' AND {free}",(now-p*86400,))
 if r<p: c.execute(f"UPDATE write_ups SET text='' WHERE updated<? AND text<>'' AND {free}",(now-r*86400,))
