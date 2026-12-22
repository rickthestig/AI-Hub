"""Earlier versions of memories, the early part (hub 1.229.0; docs/memories.md): the tables and the few calls every place that replaces or removes
a memory makes first. hubstore/memory_history.py, loaded after memory, has the operations (list, read, restore, forget).

memory_versions holds what a memory said before it was saved over with other text or deleted, whoever did it (an agent's key, a person, the
portal, an approved change, an import, a restore from a backup): the text, when it was saved and by which key, and when, how and by which key it
went. scope is the project id, or '*' for a hub-wide memory, as in memory_marks. Saving the same text again keeps nothing.
- Bounded: the newest MV_KEEP versions of a memory; a memory that is gone keeps its versions for MV_DAYS days after it went (data_rules_tick).
- A rename takes the versions along. A move does not: they stay where the memory came from (as moved, for MV_DAYS days), because other people
  and agents may read the new place and only its present text was moved there.
- Legal holds: what a hold covers (a held project's, or a held person's keys') is never thinned out, and a trigger copies it to hold_copies if
  anything still removes it (hubstore/data_rules.py). A deleted project takes its versions with it (hubstore/revisions.py).
- They sit beside the memories in the same database, so its backups, their encryption and the disk's cover them the same way.

memory_writers says which key saved a project's memory last: the table memories never had an author (hub_memories does). Its `updated` must be the
memory's own, so a save by an older hub version after a rollback is "unknown", never the wrong key.
New tables only; plain SQL that runs on SQLite and PostgreSQL."""
import secrets, time
from hubstore.db import connect
from hubstore.holds import HELD_KEYS, HELD_PROJECTS

MV_KEEP=20    # earlier versions kept of one memory
MV_DAYS=30    # days the versions of a memory that is gone stay
MV_GONE="NOT EXISTS (SELECT 1 FROM hub_memories h WHERE v.scope='*' AND h.name=v.name) AND NOT EXISTS (SELECT 1 FROM memories m WHERE m.project=v.scope AND m.name=v.name)"
_FREE=f'scope NOT IN {HELD_PROJECTS} AND author NOT IN {HELD_KEYS} AND who NOT IN {HELD_KEYS}'   # what the tidies may remove
with connect() as c:
 # n orders them (the newest is the highest); id is what callers name, because a number can be used again once its row is gone.
 c.execute('''CREATE TABLE IF NOT EXISTS memory_versions(n INTEGER PRIMARY KEY,id TEXT NOT NULL UNIQUE,scope TEXT NOT NULL,name TEXT NOT NULL,body TEXT NOT NULL,
  saved REAL NOT NULL,author TEXT NOT NULL DEFAULT '',at REAL NOT NULL,who TEXT NOT NULL DEFAULT '',how TEXT NOT NULL)''')
 c.execute('CREATE INDEX IF NOT EXISTS memory_versions_of ON memory_versions(scope,name,n)')
 c.execute('CREATE TABLE IF NOT EXISTS memory_writers(scope TEXT NOT NULL,name TEXT NOT NULL,author TEXT NOT NULL,updated REAL NOT NULL,PRIMARY KEY(scope,name))')

def mv_wrote(c,scope,name,author,updated):
 """Inside a save's transaction: this key wrote a project's memory (a hub-wide one has its author in its own row)."""
 if scope!='*': c.execute('INSERT INTO memory_writers(scope,name,author,updated) VALUES(?,?,?,?) ON CONFLICT(scope,name) DO UPDATE SET author=excluded.author,updated=excluded.updated',
  (scope,name,str(author or 'web')[:64],updated))
def mv_author(c,scope,name,row):
 """The key that wrote the memory in `row` (its whole row), '' when the hub does not know."""
 if scope=='*': return row['author']
 r=c.execute('SELECT author FROM memory_writers WHERE scope=? AND name=? AND updated=?',(scope,name,row['updated'])).fetchone()
 return r[0] if r else ''
def mv_keep(c,scope,name,row,who,how):
 """Inside the caller's transaction, before the memory goes: keep it as an earlier version. row: its whole row; how: replaced, deleted or
 moved; who: the key that did it. Returns the version's id."""
 vid='mv_'+secrets.token_hex(8)
 c.execute('INSERT INTO memory_versions(id,scope,name,body,saved,author,at,who,how) VALUES(?,?,?,?,?,?,?,?,?)',
  (vid,scope,name,row['body'],row['updated'],mv_author(c,scope,name,row),time.time(),str(who or 'web')[:64],how))
 c.execute(f'DELETE FROM memory_versions WHERE scope=? AND name=? AND n NOT IN (SELECT n FROM memory_versions WHERE scope=? AND name=? ORDER BY n DESC LIMIT ?) AND {_FREE}',
  (scope,name,scope,name,MV_KEEP))
 return vid
def mv_gone(c,scope,name): c.execute('DELETE FROM memory_writers WHERE scope=? AND name=?',(scope,name))   # the memory's row went
def mv_rename(c,scope,name,new):
 """The versions follow a rename. Ones a deleted memory left under the new name join them: they were that name's before."""
 mv_gone(c,scope,new)
 for t in ('memory_versions','memory_writers'): c.execute(f'UPDATE {t} SET name=? WHERE scope=? AND name=?',(new,scope,name))
def mv_move(c,scope,name,row,to_scope,who):
 """The memory leaves for another scope: its writer goes along, its earlier versions stay (see above). With none, nothing is kept: the text moved."""
 author=mv_author(c,scope,name,row)
 if c.execute('SELECT 1 FROM memory_versions WHERE scope=? AND name=? LIMIT 1',(scope,name)).fetchone(): mv_keep(c,scope,name,row,who,'moved')
 mv_gone(c,scope,name)
 if author: mv_wrote(c,to_scope,name,author,row['updated'])
def mv_tidy(c,now=None):
 """Background (data_rules_tick, hourly): the versions of memories that went more than MV_DAYS days ago. What a legal hold covers stays."""
 cut=(now or time.time())-MV_DAYS*86400; n=0
 for r in c.execute(f'SELECT v.scope,v.name FROM memory_versions v WHERE {MV_GONE} GROUP BY v.scope,v.name HAVING MAX(v.at)<?',(cut,)).fetchall():
  n+=c.execute(f'DELETE FROM memory_versions WHERE scope=? AND name=? AND {_FREE}',(r[0],r[1])).rowcount
 return n
