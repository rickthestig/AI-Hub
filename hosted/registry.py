"""The control plane's own database (docs/hosted-hub.md, What the service keeps): SQLite in AI_HOSTED_DATA, never a team's hub database.

It keeps no team's work, only what running the service needs. Secrets are kept as SHA-256 only (sign-up links, invite codes, the operator
token); a team's web token and setup code live only in that team's own folder (provision.py)."""
import hashlib, json, sqlite3, time
from contextlib import contextmanager
from hosted import config

SCHEMA='''
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS teams(id TEXT PRIMARY KEY,slug TEXT UNIQUE NOT NULL,name TEXT NOT NULL,owner_email TEXT NOT NULL,plan TEXT NOT NULL,
 state TEXT NOT NULL,state_note TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL,port INTEGER UNIQUE,origin TEXT NOT NULL DEFAULT '',
 folder TEXT NOT NULL,billing_customer TEXT NOT NULL DEFAULT '',billing_subscription TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS team_limits(team TEXT PRIMARY KEY,limits TEXT NOT NULL,updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS team_usage(team TEXT PRIMARY KEY,at REAL NOT NULL,storage_bytes INTEGER NOT NULL,projects INTEGER,people INTEGER,keys INTEGER,error TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS signups(id TEXT PRIMARY KEY,email TEXT NOT NULL,team_name TEXT NOT NULL,slug TEXT NOT NULL,token_hash TEXT UNIQUE NOT NULL,
 ip TEXT NOT NULL DEFAULT '',created REAL NOT NULL,expires REAL NOT NULL,used REAL,invite TEXT NOT NULL DEFAULT '',team TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS invites(code_hash TEXT PRIMARY KEY,note TEXT NOT NULL DEFAULT '',plan TEXT NOT NULL DEFAULT '',created REAL NOT NULL,expires REAL,uses_left INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT,at REAL NOT NULL,to_addr TEXT NOT NULL,subject TEXT NOT NULL,body TEXT NOT NULL,kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS billing_events(id TEXT PRIMARY KEY,at REAL NOT NULL,team TEXT NOT NULL,provider TEXT NOT NULL,kind TEXT NOT NULL,
 amount_cents INTEGER NOT NULL DEFAULT 0,currency TEXT NOT NULL DEFAULT 'usd',detail TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS attempts(bucket TEXT NOT NULL,at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_bucket ON attempts(bucket,at);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,at REAL NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,target TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '{}');
'''

@contextmanager
def connect():
 """A connection to the control plane's database, committed on success. The schema is made on first use."""
 c=sqlite3.connect(config.db_path(),timeout=30); c.row_factory=sqlite3.Row
 try:
  c.execute('PRAGMA journal_mode=WAL'); c.executescript(SCHEMA)
  yield c; c.commit()
 except BaseException: c.rollback(); raise
 finally: c.close()
def sha(text): return hashlib.sha256(str(text).encode()).hexdigest()
def audit(c,actor,action,target,detail=None):
 """One line in the control plane's audit log (who, what, to which team or setting). Never holds a secret."""
 c.execute('INSERT INTO audit(at,actor,action,target,detail) VALUES(?,?,?,?,?)',(time.time(),str(actor)[:80],action[:60],str(target)[:120],json.dumps(detail or {})[:2000]))
def audit_list(limit=200):
 with connect() as c:
  return [dict(r)|{'detail':json.loads(r['detail'])} for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ?',(max(1,min(int(limit),1000)),))]
def setting(c,key,default=None):
 r=c.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
 return json.loads(r[0]) if r else default
def setting_set(c,key,value):
 c.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,json.dumps(value)))
