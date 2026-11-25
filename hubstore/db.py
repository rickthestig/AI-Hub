"""SQLite connection setup and the core schema (projects, checkpoints, blobs, tokens, tasks, handoffs, ...)."""
import sqlite3
from hubstore.settings import DB

class Connection(sqlite3.Connection):
 """`with connect() as c` already commits or rolls back; it now also closes, so requests do not leave open connections for the garbage collector."""
 def __exit__(self, *exc):
  try: return super().__exit__(*exc)
  finally: self.close()
def connect():
 c = sqlite3.connect(DB, timeout=30, factory=Connection)
 c.row_factory = sqlite3.Row
 c.execute('PRAGMA foreign_keys=ON')
 return c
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
