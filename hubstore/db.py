"""SQLite connection setup and the core schema (projects, checkpoints, blobs, tokens, tasks, handoffs, ...). With AI_DB_URL set, connect()
hands out PostgreSQL connections instead (hubstore/pgdb.py), which take the same SQL and behave the same way."""
import os, sqlite3, threading
from hubstore.settings import DB, DB_URL

PG = bool(DB_URL)   # PostgreSQL storage (docs/postgres-and-standby.md); SQLite otherwise

_LOCAL = threading.local()
_STATE_LOCK = threading.Lock()
_GEN = 0
_WRITE_SEQ = 0

def _bump_write_seq():
 global _WRITE_SEQ
 with _STATE_LOCK:
  _WRITE_SEQ += 1
  return _WRITE_SEQ

def write_seq():
 """Monotonic counter incremented whenever any hubstore connection commits or modifies rows in this process."""
 return _WRITE_SEQ

def _db_key():
 path = str(DB)
 if path == ':memory:': return (':memory:', None, None)
 try:
  st = os.stat(path)
  return (path, st.st_dev, st.st_ino)
 except OSError:
  return (path, None, None)

def cache_token():
 """Process-local invalidation key combining the active DB file identity and in-process write sequence."""
 return (_db_key(), _WRITE_SEQ)

class _ThreadSlot:
 """Holds one thread's cached SQLite connection and closes it cleanly when the thread exits."""
 __slots__ = ('conn',)
 def __init__(self, conn=None): self.conn = conn
 def drop(self):
  c = self.conn
  self.conn = None
  return c
 def __del__(self):
  c = self.conn
  self.conn = None
  if c is not None:
   c._real_close()

def _slot_conn():
 slot = getattr(_LOCAL, 'slot', None)
 return slot.conn if slot is not None else None

def _set_slot(conn):
 slot = getattr(_LOCAL, 'slot', None)
 if conn is None:
  if slot is not None: slot.conn = None
  return
 if slot is None: _LOCAL.slot = _ThreadSlot(conn)
 else: slot.conn = conn

def close_cached():
 """Close this thread's cached SQLite handle and mark every other thread's cached handle stale (for DB swaps, restores, and tests)."""
 global _GEN
 with _STATE_LOCK:
  _GEN += 1
 if PG:
  pgdb.close_idle()
  return
 slot = getattr(_LOCAL, 'slot', None)
 c = slot.drop() if slot is not None else None
 if c is not None:
  if c._in_use:
   c._pooled = False
  else:
   c._real_close()

class Connection(sqlite3.Connection):
 """Thread-local pooled SQLite connection: `with connect() as c` commits or rolls back and returns the handle to this thread's slot
 (keeping its 64 MiB cache and parsed schema warm) instead of closing it. Nested checkouts open an independent handle that closes on exit."""
 _pooled = False
 _in_use = False
 _pool_key = None
 _pool_gen = 0
 _changes_at_checkout = 0

 def _real_close(self):
  self._pooled = False
  self._in_use = False
  try: super().close()
  except Exception: pass

 def _evict(self):
  if _slot_conn() is self:
   _set_slot(None)
  self._real_close()

 def commit(self):
  super().commit()
  if self.total_changes != self._changes_at_checkout:
   _bump_write_seq()
   self._changes_at_checkout = self.total_changes

 def close(self):
  try:
   changed = self.total_changes != self._changes_at_checkout
  except Exception:
   changed = False
  if changed:
   _bump_write_seq()
   try: self._changes_at_checkout = self.total_changes
   except Exception: pass
  if self._pooled:
   try:
    if self.in_transaction: self.rollback()
   except Exception:
    self._evict()
    return
   if self._pool_gen != _GEN or self._pool_key != _db_key():
    self._evict()
    return
   self._in_use = False
   return
  self._in_use = False
  super().close()

 def __exit__(self, *exc):
  try:
   res = super().__exit__(*exc)
   try:
    if self.total_changes != self._changes_at_checkout:
     _bump_write_seq()
     self._changes_at_checkout = self.total_changes
   except Exception: pass
   return res
  finally:
   self.close()

def connect():
 if PG:
  c = pgdb.connect()
  c.row_factory = sqlite3.Row
  return c
 key = _db_key()
 gen = _GEN
 existing = _slot_conn()
 if existing is not None and not existing._in_use:
  if existing._pool_gen == gen and existing._pool_key == key and key[0] != ':memory:':
   try:
    if existing.in_transaction: existing.rollback()
    existing.row_factory = sqlite3.Row
    existing._in_use = True
    existing._changes_at_checkout = existing.total_changes
    return existing
   except sqlite3.Error:
    existing._evict()
  else:
   existing._evict()
 c = sqlite3.connect(DB, timeout=30, factory=Connection)
 c.row_factory = sqlite3.Row
 c.execute('PRAGMA foreign_keys=ON')
 c.execute('PRAGMA cache_size=-65536')
 c.execute('PRAGMA temp_store=MEMORY')
 c.execute('PRAGMA journal_size_limit=67108864')   # the WAL file shrinks back to 64 MiB after a checkpoint (a big upload grew it)
 c._in_use = True
 c._pool_gen = gen
 c._changes_at_checkout = c.total_changes
 key = _db_key()
 c._pool_key = key
 if key[0] != ':memory:' and _slot_conn() is None:
  c._pooled = True
  _set_slot(c)
 else:
  c._pooled = False
 return c
if PG:
 from hubstore import pgdb
 pgdb.on_change = _bump_write_seq
 pgdb.write_seq = write_seq
with connect() as c:
 c.executescript('''PRAGMA journal_mode=WAL;
 CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS blobs(hash TEXT PRIMARY KEY,data BLOB NOT NULL);
 CREATE TABLE IF NOT EXISTS checkpoints(project TEXT NOT NULL REFERENCES projects(id),revision INTEGER NOT NULL,created REAL NOT NULL,metadata TEXT NOT NULL,manifest TEXT NOT NULL,PRIMARY KEY(project,revision));
 CREATE TABLE IF NOT EXISTS tokens(id TEXT PRIMARY KEY,label TEXT NOT NULL,hash TEXT UNIQUE NOT NULL,created REAL NOT NULL);
 ''')
 # Upload time lets gc_blobs spare blobs that are staged but not yet referenced; rows from before this column stay NULL and are never collected.
 if 'created' not in [r[1] for r in c.execute('PRAGMA table_info(blobs)')]: c.execute('ALTER TABLE blobs ADD COLUMN created REAL')
 # Device identity: the SHA-256 fingerprint a device presents is bound to its token on first use. Old rows stay NULL (unbound) so existing devices keep working until they upgrade.
 have=[r[1] for r in c.execute('PRAGMA table_info(tokens)')]
 # enrolled: when this key's client enrolled its computer (device_enroll). NULL = a client older than enrollment, or one that has not enrolled yet.
 # restricted: when an admin limited this key to the projects granted to it (NULL = every project, as before).
 for col,kind in (('fingerprint','TEXT'),('info','TEXT'),('last_seen','REAL'),('enrolled','REAL'),('restricted','REAL'),('read_only','INTEGER'),('no_publish','INTEGER'),('expires','REAL')):
  if col not in have: c.execute(f'ALTER TABLE tokens ADD COLUMN {col} {kind}')
 # homes: which device owns a project's working copy. tasks: work the hub queues for a device; it runs only what that device's own agent.json allows.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS homes(project TEXT NOT NULL,device TEXT NOT NULL,PRIMARY KEY(project,device));
 CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,project TEXT NOT NULL,target TEXT NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,revision INTEGER,status TEXT NOT NULL,created REAL NOT NULL,created_by TEXT NOT NULL,claimed REAL,finished REAL,result TEXT);
 CREATE INDEX IF NOT EXISTS tasks_target ON tasks(target,status);
 ''')
 # Shared skill store. Skill files live inside their version row (small text), not in `blobs`, so gc_blobs can never collect them.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS skills(name TEXT PRIMARY KEY,description TEXT NOT NULL,latest INTEGER NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS skill_versions(name TEXT NOT NULL,version INTEGER NOT NULL,created REAL NOT NULL,author TEXT NOT NULL,changelog TEXT NOT NULL,description TEXT NOT NULL,files TEXT NOT NULL,PRIMARY KEY(name,version));
 ''')
 # New features live in their own tables: `projects` and `checkpoints` are written with positional INSERTs, so adding a column there would break the
 # previous release after a rollback. project_flags: archived projects. pruned: the one-line digest kept when an old checkpoint is pruned.
 # handoffs: "continue this on another computer" requests; they carry text only, the receiving computer decides what to run.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS project_flags(project TEXT PRIMARY KEY,archived REAL);
 CREATE TABLE IF NOT EXISTS pruned(project TEXT NOT NULL,revision INTEGER NOT NULL,created REAL NOT NULL,summary TEXT NOT NULL,model TEXT NOT NULL,device TEXT NOT NULL,PRIMARY KEY(project,revision));
 CREATE TABLE IF NOT EXISTS handoffs(id TEXT PRIMARY KEY,project TEXT NOT NULL,revision INTEGER NOT NULL,from_device TEXT NOT NULL,to_device TEXT NOT NULL,note TEXT NOT NULL,agent TEXT NOT NULL,created REAL NOT NULL,status TEXT NOT NULL,claimed_by TEXT,claimed REAL);
 CREATE INDEX IF NOT EXISTS handoffs_status ON handoffs(status,to_device);
 ''')
 # Access: protected = projects only granted keys (and the portal) may change. grants = (project, key) pairs: the writers of a protected project and
 # the projects a restricted key may use. handoff_reports = what the receiving computer did with a handoff (shown, declined, opened, failed).
 # project_limits: the per-project rule, set in the portal, that exempts one project from the file-size limits; all other projects keep the defaults.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS protected(project TEXT PRIMARY KEY,since REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS staged_by(device TEXT, hash TEXT, PRIMARY KEY(device,hash));
 CREATE TABLE IF NOT EXISTS grants(project TEXT NOT NULL,device TEXT NOT NULL,PRIMARY KEY(project,device));
 CREATE TABLE IF NOT EXISTS handoff_reports(handoff TEXT NOT NULL,at REAL NOT NULL,device TEXT NOT NULL,state TEXT NOT NULL,detail TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS handoff_reports_handoff ON handoff_reports(handoff,at);
 CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS client_modes(device TEXT PRIMARY KEY,handoffs TEXT NOT NULL,launch TEXT NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS project_limits(project TEXT PRIMARY KEY,no_file_limit REAL NOT NULL);
 ''')
 # Teamwork (docs/design-teamwork.md). file_versions: one row per file a revision changed (op add, change or delete; hash '' when deleted), with
 # the key and agent session that saved it. Written by a save hook (hubstore/file_versions.py), backfilled from saved manifests for older saves.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS file_versions(project TEXT NOT NULL,path TEXT NOT NULL,revision INTEGER NOT NULL,hash TEXT NOT NULL,size INTEGER,op TEXT NOT NULL,key TEXT NOT NULL,session TEXT NOT NULL,created REAL NOT NULL,PRIMARY KEY(project,path,revision));
 CREATE INDEX IF NOT EXISTS file_versions_revision ON file_versions(project,revision);
 ''')
 # locks (subtask 2, hubstore/locks.py): a whole file, a folder (path ends with /) or a section of a file (start_line to end_line, 1-based), held
 # by a key and its agent session until `expires`. Sections follow their text as others save (anchor_revision, anchor_hash). state: active,
 # released, expired, broken or lost (a save removed every line of the section); `told` marks a lost or broken lock its holder has heard about.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS locks(id TEXT PRIMARY KEY,project TEXT NOT NULL,path TEXT NOT NULL,kind TEXT NOT NULL,start_line INTEGER,end_line INTEGER,heading TEXT NOT NULL DEFAULT '',
  anchor_revision INTEGER,anchor_hash TEXT NOT NULL DEFAULT '',key TEXT NOT NULL DEFAULT '',key_label TEXT NOT NULL DEFAULT '',session TEXT NOT NULL DEFAULT '',agent TEXT NOT NULL DEFAULT '',
  user TEXT,note TEXT NOT NULL DEFAULT '',minutes INTEGER NOT NULL,acquired REAL NOT NULL,expires REAL NOT NULL,renewed REAL,state TEXT NOT NULL DEFAULT 'active',ended REAL,
  ended_by TEXT NOT NULL DEFAULT '',end_reason TEXT NOT NULL DEFAULT '',told INTEGER NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS locks_by_state ON locks(project,state,path);
 ''')
 # scratch (subtask 3, hubstore/scratch.py): the agent scratchpad, a short-lived message board per project (not project files). kind: intent,
 # note, question, answer or done; paths is a JSON list of {path, start_line?, end_line?, heading?} in the numbering of anchor_revision (moved
 # with their text as others save). An intent is open until closed (closed_by: save, done, agent stopped, expired or owner); a question until
 # answered. `told` marks a closed intent or answered question its author has heard about.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS scratch(id TEXT PRIMARY KEY,project TEXT NOT NULL,kind TEXT NOT NULL,reply_to TEXT NOT NULL DEFAULT '',key TEXT NOT NULL DEFAULT '',
  key_label TEXT NOT NULL DEFAULT '',session TEXT NOT NULL DEFAULT '',agent TEXT NOT NULL DEFAULT '',user TEXT,paths TEXT NOT NULL DEFAULT '[]',base_revision INTEGER,
  anchor_revision INTEGER,text TEXT NOT NULL,close_on_save INTEGER NOT NULL DEFAULT 1,minutes INTEGER,created REAL NOT NULL,expires REAL,closed REAL,
  closed_by TEXT NOT NULL DEFAULT '',close_note TEXT NOT NULL DEFAULT '',told INTEGER NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS scratch_by_created ON scratch(project,created);
 CREATE INDEX IF NOT EXISTS scratch_open ON scratch(project,kind,closed);
 ''')
 # People (subtask 4, hubstore/users.py): the hub's other people (the owner has no row: a key with no token_users row is the owner's), which
 # person each key belongs to (token_users; 'req:<id>' rows hold the person chosen when a device sign-in was approved, until its key exists),
 # and project members with their role. Kept when the hub goes back to single-user mode, so switching to multi-user again restores them.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,name TEXT NOT NULL,role TEXT NOT NULL,disabled REAL,created REAL NOT NULL,note TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS token_users(token TEXT PRIMARY KEY,user TEXT NOT NULL,set_at REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS token_users_user ON token_users(user);
 CREATE TABLE IF NOT EXISTS project_members(project TEXT NOT NULL,user TEXT NOT NULL,role TEXT NOT NULL,added REAL NOT NULL,PRIMARY KEY(project,user));
 CREATE INDEX IF NOT EXISTS project_members_user ON project_members(user);
 ''')
 # Groups (hub 1.46.0, hubstore/groups.py): named sets of people added to projects as a whole. source says who manages a group ('hand' in the
 # portal, 'scim' by the identity provider) and a membership ('hand', 'scim', or 'sso:<provider>' for a sign-in group rule). Offboarding
 # (person_offboards, hubstore/offboard.py) and the people an identity provider manages through SCIM (scim_users, hubstore/scim.py) are here too,
 # with the people tables, because users.py shows them on every person. New tables only.
 c.executescript('''
 CREATE TABLE IF NOT EXISTS hub_groups(id TEXT PRIMARY KEY,name TEXT NOT NULL COLLATE NOCASE UNIQUE,note TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT 'hand',
  external_id TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS group_members(grp TEXT NOT NULL,user TEXT NOT NULL,source TEXT NOT NULL DEFAULT 'hand',added REAL NOT NULL,PRIMARY KEY(grp,user));
 CREATE INDEX IF NOT EXISTS group_members_user ON group_members(user);
 CREATE TABLE IF NOT EXISTS group_projects(grp TEXT NOT NULL,project TEXT NOT NULL,role TEXT NOT NULL,added REAL NOT NULL,PRIMARY KEY(grp,project));
 CREATE INDEX IF NOT EXISTS group_projects_project ON group_projects(project);
 CREATE TABLE IF NOT EXISTS person_offboards(user TEXT NOT NULL,at REAL NOT NULL,by TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '{}');
 CREATE INDEX IF NOT EXISTS person_offboards_user ON person_offboards(user,at);
 CREATE TABLE IF NOT EXISTS scim_users(user TEXT PRIMARY KEY,user_name TEXT NOT NULL COLLATE NOCASE UNIQUE,external_id TEXT NOT NULL DEFAULT '',data TEXT NOT NULL DEFAULT '{}',
  active INTEGER NOT NULL DEFAULT 1,created REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS checkpoints_created ON checkpoints(created);
 CREATE TABLE IF NOT EXISTS blob_sizes(hash TEXT PRIMARY KEY,size INTEGER NOT NULL);
 CREATE TRIGGER IF NOT EXISTS blobs_ai AFTER INSERT ON blobs BEGIN INSERT OR REPLACE INTO blob_sizes(hash,size) VALUES(NEW.hash,length(NEW.data)); END;
 CREATE TRIGGER IF NOT EXISTS blobs_ad AFTER DELETE ON blobs BEGIN DELETE FROM blob_sizes WHERE hash=OLD.hash; END;
 CREATE TRIGGER IF NOT EXISTS blobs_au AFTER UPDATE OF data ON blobs BEGIN INSERT OR REPLACE INTO blob_sizes(hash,size) VALUES(NEW.hash,length(NEW.data)); END;
 ''')
 if not c.execute('SELECT 1 FROM blobs LIMIT 1').fetchone():
  c.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('blob_sizes_ready','1')")
