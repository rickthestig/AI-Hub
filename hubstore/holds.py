"""Legal holds and retention settings, the early part (hub 1.55.0). hubstore/data_rules.py, loaded last, has the portal operations, the
exports and deletes, the background tick and the triggers that keep a copy of anything a hold covers; this module only makes the tables and the
pieces the older modules' tidies need, so it imports nothing but the database.

A legal hold (table legal_holds) covers one project, or on a multi-user hub one person, until someone ends it. While it is open nothing it covers
is pruned or deleted: the built-in tidies skip it (quick tasks, handoffs, task logs, Agents now, locks, the scratchpad, token reports, the audit
trail), pruning a project's history and deleting the project or the person are refused, and anything a code path still removes (a revoked key's
Agents now rows, a memory saved over or deleted) is first copied to hold_copies. A person's hold covers the keys they hold and every key they held
while it was open (hold_keys), so their quick tasks stay covered after their keys are revoked.

Retention (meta 'retention') sets how long the built-in tidies keep three kinds of record; an unset kind keeps its built-in time, so nothing is
removed sooner than before unless the owner says so:
- prompts: the text of quick tasks (prompt handoffs) and project handoffs after they finish (built in: 30 days),
- replies: what a computer answered to a quick task and what a deploy task printed (built in: 30 days for replies, 14 for deploy tasks),
- activity: Agents now rows and ended locks (built in: 7 days).
The audit trail's own keep_days (hubstore/audit_trail.py) is the fourth, changed through the same panel."""
import json
from hubstore.db import connect

HOLD_SCOPES=('project','person')
HOLD_REASON_MAX=300
RT_KINDS=('prompts','replies','activity')
RT_BUILTIN=dict(prompts=30,replies=30,activity=7)
RT_TASKS_BUILTIN=14          # deploy tasks and their logs, when replies is not set
RT_LIMITS=(1,3650)
RT_GONE='[removed after the hub\'s retention time]'
# The open holds as SQL, for the tidies: each is a subquery, so a tidy needs no arguments for it.
HELD_PROJECTS="(SELECT target FROM legal_holds WHERE scope='project' AND ended IS NULL)"
HELD_USERS="(SELECT target FROM legal_holds WHERE scope='person' AND ended IS NULL)"
HELD_KEYS=f"(SELECT key FROM hold_keys WHERE user IN {HELD_USERS} UNION SELECT token FROM token_users WHERE user IN {HELD_USERS})"

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS legal_holds(id TEXT PRIMARY KEY,scope TEXT NOT NULL,target TEXT NOT NULL,name TEXT NOT NULL DEFAULT '',reason TEXT NOT NULL DEFAULT '',
  placed REAL NOT NULL,placed_by TEXT NOT NULL DEFAULT '',ended REAL,ended_by TEXT NOT NULL DEFAULT '',end_reason TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS legal_holds_open ON legal_holds(scope,target,ended);
 CREATE TABLE IF NOT EXISTS hold_keys(user TEXT NOT NULL,key TEXT NOT NULL,PRIMARY KEY(user,key));
 CREATE TABLE IF NOT EXISTS hold_copies(id INTEGER PRIMARY KEY,at REAL NOT NULL,tbl TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',user TEXT NOT NULL DEFAULT '',
  row TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS hold_copies_project ON hold_copies(project,id);
 ''')

class Held(ValueError):
 """Refused because a legal hold covers it."""

def project_held(c,project_id):
 return bool(project_id) and bool(c.execute("SELECT 1 FROM legal_holds WHERE scope='project' AND target=? AND ended IS NULL",(project_id,)).fetchone())
def person_held(c,user):
 return bool(user) and bool(c.execute("SELECT 1 FROM legal_holds WHERE scope='person' AND target=? AND ended IS NULL",(user,)).fetchone())
def hold_refuse(c,project_id,what):
 """Raise Held when an open legal hold covers the project. what: what was asked, in words ('pruned', 'deleted')."""
 if project_held(c,project_id): raise Held(f'A legal hold covers this project, so its data cannot be {what}. Settings, Data shows the hold; ending it is an owner\'s call')

def _rt_conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='retention'").fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 return {k:v for k,v in (saved if isinstance(saved,dict) else {}).items()
  if k in RT_KINDS and isinstance(v,int) and not isinstance(v,bool) and RT_LIMITS[0]<=v<=RT_LIMITS[1]}
def rt_days(c,kind):
 """How many days the tidies keep a kind of record: the owner's setting, or the built-in time."""
 return _rt_conf(c).get(kind) or RT_BUILTIN[kind]
def rt_task_days(c):
 """Deploy tasks and their logs: the replies setting when the owner set one, else the built-in 14 days."""
 return _rt_conf(c).get('replies') or RT_TASKS_BUILTIN
