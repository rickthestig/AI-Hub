"""Where Start from outside is kept (hub 1.261.0; hubstore/outside.py takes the calls and starts the work, docs/start-from-outside.md), and how long. Loaded
early, since the triggers that keep a copy of what a legal hold covers (hubstore/data_rules.py) name a table of it.

- outside_doors: a row per address an owner made. hash: SHA-256 of the token that opens it ('signed:<id>' where each call is signed instead). sealed: the
  signing secret, sealed with the web token (hubstore/sealed.py). owner: whose word it stands on ('' the hub's own account, else a co-owner's id). then_: task,
  person or alert; work: what the owner wrote, as JSON; fields: what of a message the work may use; only_: one condition, or ''. ask: each start waits for a
  yes. tools: the agents may use the project's tools. state: listen (shows what comes, starts nothing), on or off. seen: the names the last message held.
- outside_calls: a row per message. mark: a hash that tells a repeat. words: what of it may be used, as JSON, emptied once the work holds it. state: new, held,
  started, left, ignored, failed, dropped (the oldest of those held, once too many wait) or tried (came while the address listened). started: when it started,
  or was dropped. made: the task it became. asked: it started behind a yes, so what its work makes waits too, whatever its address says later.
New tables only; plain SQL (SQLite and PostgreSQL). An older hub ignores them: its addresses answer nothing."""
from hubstore.db import connect
from hubstore.holds import HELD_PROJECTS

OD_KEEP=30*86400   # how long what came is listed
OD_TRIED=3600      # how long a message that came while the address listened is kept, for its owner to look at
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS outside_doors(id TEXT PRIMARY KEY,project TEXT NOT NULL,name TEXT NOT NULL,owner TEXT NOT NULL DEFAULT '',by_name TEXT NOT NULL DEFAULT '',
  proof TEXT NOT NULL,hash TEXT NOT NULL UNIQUE,sealed TEXT NOT NULL DEFAULT '',then_ TEXT NOT NULL,work TEXT NOT NULL DEFAULT '{}',fields TEXT NOT NULL DEFAULT '[]',
  only_ TEXT NOT NULL DEFAULT '',ask INTEGER NOT NULL DEFAULT 1,tools INTEGER NOT NULL DEFAULT 0,max_day INTEGER NOT NULL DEFAULT 10,state TEXT NOT NULL DEFAULT 'listen',
  off_why TEXT NOT NULL DEFAULT '',fails INTEGER NOT NULL DEFAULT 0,seen TEXT NOT NULL DEFAULT '[]',seen_left INTEGER NOT NULL DEFAULT 0,last_at REAL,made REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS outside_doors_project ON outside_doors(project);
 CREATE TABLE IF NOT EXISTS outside_calls(id TEXT PRIMARY KEY,door TEXT NOT NULL,project TEXT NOT NULL,mark TEXT NOT NULL,at REAL NOT NULL,state TEXT NOT NULL,
  words TEXT NOT NULL DEFAULT '',made TEXT NOT NULL DEFAULT '',started REAL,why TEXT NOT NULL DEFAULT '',asked INTEGER NOT NULL DEFAULT 1);
 CREATE INDEX IF NOT EXISTS outside_calls_door ON outside_calls(door,at);
 CREATE INDEX IF NOT EXISTS outside_calls_state ON outside_calls(state,at);
 CREATE INDEX IF NOT EXISTS outside_calls_made ON outside_calls(made);
 ''')

def od_tidy(c,now):
 """What came goes after 30 days, a message that was only a try after an hour; what a legal hold covers stays."""
 c.execute(f"DELETE FROM outside_calls WHERE (at<? OR state='tried' AND at<?) AND project NOT IN {HELD_PROJECTS}",(now-OD_KEEP,now-OD_TRIED))
def od_person_gone(c,user,now):
 """In the transaction in which somebody stops being an owner, is turned off or leaves: the addresses that stood on their word are off, whether or not anything
 called one in between. Being an owner again does not open one: somebody turns it on."""
 c.execute("UPDATE outside_doors SET state='off',off_why=?,updated=? WHERE owner=? AND state<>'off'",('Who turned it on is no owner of this hub any more',now,user))
def od_one_person(c,now):
 """The hub is for one person now: what stood on anybody else's word is off, so that it does not answer again by itself when the hub is for several."""
 c.execute("UPDATE outside_doors SET state='off',off_why=?,updated=? WHERE owner<>'' AND state<>'off'",('The hub was switched to one person, and somebody else had turned it on',now))
def od_forget_person(c,user,now):
 """A person's data is deleted: their name goes, and what they made is off until somebody else turns it on."""
 od_person_gone(c,user,now); c.execute("UPDATE outside_doors SET owner='',by_name='' WHERE owner=?",(user,))
