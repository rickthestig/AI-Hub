"""PostgreSQL storage and the standby hub (hub 1.67.0).

The translator and wire-format cases always run. The rest need a PostgreSQL server: they use the one AIHUB_TEST_POSTGRES names, or start a
private one when the PostgreSQL server programs are installed (hub_tests/pg_server.py), each case in a new database dropped at the end, and
skip saying why when neither is there (the deploy gate's container has no PostgreSQL). Each runs the hub in its own process, so the suite's
own storage (SQLite, or PostgreSQL with AIHUB_TEST_POSTGRES) is never touched. The whole suite also runs on PostgreSQL:
AIHUB_TEST_POSTGRES=postgres://user:pass@host:5432/postgres python -m unittest discover -s . -p test_hub.py
"""
from hub_tests.fixtures import *  # noqa: F401,F403
import os, queue, signal, sqlite3, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from hubstore import pgsql, pgwire
from hub_tests import pg_server

__all__ = ['PgTranslatorTests', 'PgWireFormatTests', 'PgDriverTests', 'PgMoveTests', 'PgStandbyTests']

def tr(sql): return [s for s, _ in pgsql.translate(sql).stmts]

class PgTranslatorTests(unittest.TestCase):
 def test_parameters_and_comparisons(self):
  self.assertEqual(tr('SELECT a FROM t WHERE b=? AND c=?'), ['SELECT a FROM t WHERE b = $1 AND c = $2'])
  self.assertEqual(tr('SELECT a FROM t WHERE b IS ?'), ['SELECT a FROM t WHERE b IS NOT DISTINCT FROM $1'])
  self.assertEqual(tr('SELECT a FROM t WHERE b IS NOT NULL'), ['SELECT a FROM t WHERE b IS NOT NULL'])
  self.assertIn('COLLATE "C" ILIKE', tr("SELECT a FROM t WHERE b LIKE 'x%'")[0])
  self.assertIn('COLLATE "C" NOT ILIKE', tr("SELECT a FROM t WHERE b NOT LIKE 'x%'")[0])
  self.assertIn('COLLATE hub_nocase', tr('SELECT a FROM t WHERE b=? COLLATE NOCASE')[0])
  self.assertIn('LIMIT ALL', tr('SELECT a FROM t LIMIT -1')[0])

 def test_conditions_sqlite_takes_as_numbers(self):
  self.assertEqual(tr('UPDATE t SET a=? WHERE b=? AND 1'), ['UPDATE t SET a = $1 WHERE b = $2 AND TRUE'])
  self.assertIn('strpos ( ( a ) COLLATE "C" , $1 ) > 0', tr('SELECT * FROM t WHERE instr(a,?)')[0])
  self.assertIn('WHEN strpos ( ( a ) COLLATE "C" , b ) > 0 THEN', tr('SELECT CASE WHEN instr(a,b) THEN 1 END FROM t')[0])
  self.assertIn('BETWEEN 1 AND 5', tr('SELECT * FROM t WHERE x BETWEEN 1 AND 5 ORDER BY x')[0])   # BETWEEN's AND is not a condition
  self.assertIn("CASE x WHEN 1 THEN 'a'", tr("SELECT CASE x WHEN 1 THEN 'a' END FROM t")[0])     # nor a simple CASE's WHEN

 def test_cross_join_with_on(self):
  self.assertEqual(tr('SELECT k.a FROM p CROSS JOIN k ON k.p=p.id'), ['SELECT k . a FROM p JOIN k ON k . p = p . id'])
  self.assertEqual(tr('SELECT * FROM a CROSS JOIN b'), ['SELECT * FROM a CROSS JOIN b'])

 def test_ordering_puts_nulls_where_sqlite_does(self):
  self.assertEqual(tr('SELECT a FROM t ORDER BY a DESC, b'), ['SELECT a FROM t ORDER BY a DESC NULLS LAST , b NULLS FIRST'])

 def test_full_text_tables_and_triggers(self):
  ddl = tr('CREATE VIRTUAL TABLE IF NOT EXISTS s USING fts5(project UNINDEXED,body)')
  self.assertTrue(ddl[0].startswith('CREATE TABLE IF NOT EXISTS "s"'))
  self.assertIn("USING gin (to_tsvector('simple', regexp_replace(coalesce(\"body\",'')", ddl[1])
  trig = ' '.join(tr("CREATE TRIGGER IF NOT EXISTS keep BEFORE DELETE ON t BEGIN SELECT RAISE(ABORT,'held'); END"))
  self.assertIn('RAISE EXCEPTION', trig)
  self.assertIn("current_setting('hub.upsert', true) = '1'", trig)   # REPLACE fires no DELETE trigger in SQLite

 def test_every_statement_the_hub_makes_at_start_translates(self):
  # the schema of every module, as SQLite keeps it
  with store.connect() as c:
   if store.PG: self.skipTest('the suite runs on PostgreSQL: its own start already translated every statement')
   rows = c.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' AND name NOT LIKE 'search_files_%'").fetchall()
  self.assertGreater(len(rows), 100)
  for (sql,) in rows:
   try: pgsql.translate(sql)
   except pgsql.SqlError as e:   # REPLACE inside a trigger needs the live table's keys (the run on PostgreSQL has them)
    self.assertIn('no such table', str(e), sql)

class PgWireFormatTests(unittest.TestCase):
 def test_values_go_and_come_back_as_sqlite_gives_them(self):
  self.assertEqual(pgwire.encode_param(pgwire.OID_INT8, 3.0), (0, b'3'))
  self.assertEqual(pgwire.encode_param(pgwire.OID_BYTEA, 'é'), (1, 'é'.encode()))
  self.assertEqual(pgwire.encode_param(pgwire.OID_TEXT, b'\x00'), (1, b'\x00'))
  self.assertEqual(pgwire.encode_param(pgwire.OID_TEXT, None), (0, None))
  self.assertEqual(pgwire.decode_text(pgwire.OID_BYTEA, b'\\x00ff'), b'\x00\xff')
  self.assertEqual(pgwire.decode_text(pgwire.OID_BOOL, b't'), 1)
  self.assertEqual(pgwire.decode_text(pgwire.OID_NUMERIC, b'12'), 12)
  self.assertEqual(pgwire.decode_text(pgwire.OID_NUMERIC, b'1.5'), 1.5)

 def test_the_url_is_read_and_never_shown(self):
  url = 'postgres://hub:s%40cret@db.example:5433/hubdb?sslmode=require'
  s = pgwire.parse_url(url)
  self.assertEqual((s['host'], s['port'], s['user'], s['password'], s['database'], s['sslmode']), ('db.example', 5433, 'hub', 's@cret', 'hubdb', 'require'))
  self.assertNotIn('cret', pgwire.redact(url))

# ---- with a server ------------------------------------------------------------------------------------------------------------------------
_ADMIN, _WHY = None, ''
def _admin_url(case):
 """The server the cases use, or skip the case saying why there is none."""
 global _ADMIN, _WHY
 if _ADMIN is None and not _WHY:
  _ADMIN, _WHY = pg_server.available()
  _WHY = _WHY or ''
 if not _ADMIN: case.skipTest(_WHY or 'no PostgreSQL server')
 return _ADMIN

def _server(case):
 """A new, empty database for one case (dropped at the end)."""
 return pg_server.fresh_database(_admin_url(case))

def _env(data, url=None, **extra):
 env = {k: v for k, v in os.environ.items() if k not in ('AI_DB_URL', 'AI_DB_URL_FILE', 'AI_FAILOVER', 'AIHUB_TEST_POSTGRES')}
 env.update(AI_DATA=str(data), WEB_TOKEN_FILE=str(Path(data) / 'web-token'), AI_BACKGROUND='0', PYTHONPATH=str(ROOT))
 if url: env['AI_DB_URL'] = url
 env.update({k: str(v) for k, v in extra.items()})
 return env

def _py(code, env, timeout=180, args=()):
 return subprocess.run([sys.executable, '-c', code, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)

_DRIVER = r'''
import json, sqlite3, store
out = {}
with store.connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS pg_case(id INTEGER PRIMARY KEY, name TEXT COLLATE NOCASE UNIQUE, n INTEGER, data BLOB)')
 out['lastrowid'] = c.execute("INSERT INTO pg_case(name,n) VALUES('Alpha',1)").lastrowid
 c.execute('INSERT OR REPLACE INTO pg_case(id,name,n) VALUES(?,?,?)', (out['lastrowid'], 'Alpha', 2))
try:
 with store.connect() as c: c.execute("INSERT INTO pg_case(name) VALUES('ALPHA')")
except sqlite3.IntegrityError as e: out['unique'] = str(e)
try:
 with store.connect() as c:
  c.execute("INSERT INTO pg_case(name) VALUES('gamma')"); raise RuntimeError('undo')
except RuntimeError: pass
with store.connect() as c:
 c.execute("INSERT INTO pg_case(name) VALUES('delta')")
 try: c.execute("INSERT INTO pg_case(name) VALUES('DELTA')")
 except sqlite3.IntegrityError: out['second_failed'] = True
with store.connect() as c:
 c.row_factory = sqlite3.Row
 out['rows'] = [dict(r) for r in c.execute("SELECT name, n FROM pg_case WHERE name LIKE 'a%' OR name='DELTA' ORDER BY name")]
 out['gamma'] = c.execute("SELECT count(*) FROM pg_case WHERE name='gamma'").fetchone()[0]
 out['columns'] = [r[1] for r in c.execute('PRAGMA table_info(pg_case)')]
 out['listed'] = c.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='pg_case'").fetchone()[0]
 out['julian'] = c.execute("SELECT julianday('now') > 2460000").fetchone()[0]
 out['storage'] = store.hub_status()['storage']['storage']
 out['backup'] = bool(store.backup_now()['name'])
print(json.dumps(out))
'''

class PgDriverTests(unittest.TestCase):
 def test_the_hub_runs_on_postgres_as_on_sqlite(self):
  url = _server(self)
  with tempfile.TemporaryDirectory() as d:
   r = _py(_DRIVER, _env(d, url))
   self.assertEqual(r.returncode, 0, r.stderr[-3000:])
   out = json.loads(r.stdout.strip().splitlines()[-1])
  self.assertGreater(out['lastrowid'], 0)
  self.assertIn('UNIQUE constraint failed', out['unique'])          # NOCASE: 'ALPHA' is 'Alpha'
  self.assertEqual(out['gamma'], 0)                                 # an exception in the with block undoes it
  self.assertTrue(out['second_failed'])
  self.assertEqual(out['rows'], [{'name': 'Alpha', 'n': 2}, {'name': 'delta', 'n': None}])   # a failed statement undid only itself
  self.assertEqual(out['columns'], ['id', 'name', 'n', 'data'])
  self.assertEqual((out['listed'], out['julian'], out['storage'], out['backup']), (1, 1, 'postgres', True))

 def test_a_database_that_is_not_utf8_is_refused_with_the_fix(self):
  _admin_url(self)
  name = 'hubascii_' + os.urandom(4).hex()
  pg_server._admin(_ADMIN, f"CREATE DATABASE {name} ENCODING 'SQL_ASCII' LC_COLLATE 'C' LC_CTYPE 'C' TEMPLATE template0")
  try:
   base, _, q = _ADMIN.partition('?'); url = base.rpartition('/')[0] + '/' + name + (('?' + q) if q else '')
   with tempfile.TemporaryDirectory() as d:
    r = _py('import store', _env(d, url))
   self.assertNotEqual(r.returncode, 0)
   self.assertIn("must use UTF8", r.stderr)
  finally:
   pg_server._admin(_ADMIN, f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')

_MAKE_SQLITE_HUB = r'''
import base64, os, store
enc = lambda v: base64.b64encode(v if isinstance(v, bytes) else v.encode()).decode()
for i in range(3):
 p = store.create_project(f'Moved {i}')['id']
 store.checkpoint(p, 0, 'first', files={'notes.txt': enc(f'quarterly plan number {i}'), 'data.bin': enc(os.urandom(5000))})
 store.checkpoint(p, 1, 'second', files={'notes.txt': enc(f'migration checklist {i}')})
print(store.create_project('Deleted later')['id'])
'''

class PgMoveTests(unittest.TestCase):
 def test_a_sqlite_hub_moves_to_postgres_and_back_unchanged(self):
  url = _server(self)
  with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as pgdata:
   r = _py(_MAKE_SQLITE_HUB, _env(src))
   self.assertEqual(r.returncode, 0, r.stderr[-3000:])
   gone = r.stdout.strip().splitlines()[-1]
   r = _py(f"import store; store.project_delete({gone!r}, confirm={gone!r})", _env(src))   # leaves a gap in the ids
   self.assertEqual(r.returncode, 0, r.stderr[-3000:])
   db = Path(src) / 'hub.sqlite3'
   before = db.read_bytes()
   move = [sys.executable, '-m', 'hubstore.pg_move', '--from', str(db)]
   r = subprocess.run(move, cwd=ROOT, env=_env(pgdata, url), capture_output=True, text=True, timeout=300)
   self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
   self.assertIn('every count matches', r.stdout)
   self.assertEqual(db.read_bytes(), before)   # the SQLite file is only read
   r = subprocess.run(move, cwd=ROOT, env=_env(pgdata, url), capture_output=True, text=True, timeout=300)
   self.assertEqual(r.returncode, 2); self.assertIn('--replace', r.stderr)   # never over a hub already there
   check = ("import json, store; ps = sorted(p['name'] for p in store.list_projects()); hits = store.search_files('migration checklist');"
    "new = store.create_project('After the move')['id']; print(json.dumps([ps, len(hits), new]))")
   r = _py(check, _env(pgdata, url))
   self.assertEqual(r.returncode, 0, r.stderr[-3000:])
   names, hits, new = json.loads(r.stdout.strip().splitlines()[-1])
   self.assertEqual((names, hits), (['Moved 0', 'Moved 1', 'Moved 2'], 3))
   r = subprocess.run(move + ['--replace', '--yes'], cwd=ROOT, env=_env(pgdata, url), capture_output=True, text=True, timeout=300)
   self.assertEqual(r.returncode, 0, r.stderr[-2000:])
   back = Path(pgdata) / 'back.sqlite3'
   r = subprocess.run([sys.executable, '-m', 'hubstore.pg_move', '--to-sqlite', str(back)], cwd=ROOT, env=_env(pgdata, url), capture_output=True, text=True, timeout=300)
   self.assertEqual(r.returncode, 0, r.stderr[-2000:])
   a, b = sqlite3.connect(db), sqlite3.connect(back)
   try:
    tables = lambda c: {n for (n,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    self.assertEqual(tables(a), tables(b))
    for t in sorted(tables(a)):
     if t.startswith('search_files_'): continue   # FTS5's own index tables, rebuilt from search_files
     self.assertEqual(sorted(map(repr, a.execute(f'SELECT * FROM "{t}"'))), sorted(map(repr, b.execute(f'SELECT * FROM "{t}"'))), t)
    self.assertEqual(b.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
   finally: a.close(); b.close()

_INSTANCE = r'''
import os, sys
from hubstore import ha
ha._exit = lambda: (print('LOST', flush=True), os._exit(75))
ha.start()
print('ACTIVE', ha.EPOCH, flush=True)
import store
print('READY', flush=True)
for line in sys.stdin:
 if line.strip() == 'quit': break
'''

class _Instance:
 def __init__(self, env, name):
  self.p = subprocess.Popen([sys.executable, '-c', _INSTANCE], cwd=ROOT, env=dict(env, AI_NODE_NAME=name), stdin=subprocess.PIPE,
   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
  self.lines = queue.Queue()
  threading.Thread(target=lambda: [self.lines.put(l.strip()) for l in self.p.stdout], daemon=True).start()
 def wait_for(self, word, seconds):
  end = time.monotonic() + seconds
  while time.monotonic() < end:
   try: line = self.lines.get(timeout=max(0.05, end - time.monotonic()))
   except queue.Empty: break
   if line.startswith(word): return line
  return None
 def stop(self):
  if self.p.poll() is None:
   try: self.p.stdin.write('quit\n'); self.p.stdin.flush(); self.p.wait(10)
   except Exception: self.p.kill()
 def kill(self):
  self.p.send_signal(signal.SIGKILL); self.p.wait(10)

class PgStandbyTests(unittest.TestCase):
 def test_a_standby_waits_takes_over_when_the_active_hub_dies_and_the_old_one_can_never_write(self):
  url = _server(self)
  with tempfile.TemporaryDirectory() as d:
   env = _env(d, url, AI_FAILOVER='1', AI_FAILOVER_LEASE='5')
   a = _Instance(env, 'hub-a'); self.addCleanup(a.stop)
   self.assertEqual(a.wait_for('ACTIVE', 60), 'ACTIVE 1')
   self.assertTrue(a.wait_for('READY', 120))
   b = _Instance(env, 'hub-b'); self.addCleanup(b.stop)
   self.assertIsNone(b.wait_for('ACTIVE', 7))   # waits while hub-a holds the lease
   r = subprocess.run([sys.executable, '-m', 'hubstore.ha', 'status'], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
   st = json.loads(r.stdout)
   self.assertEqual((st['storage'], st['active']), ('postgres', 'hub-a'))
   self.assertEqual(sorted((i['node'], i['role']) for i in st['instances']), [('hub-a', 'active'), ('hub-b', 'standby')])
   self.assertTrue(all(i['version'].count('.') == 2 for i in st['instances']))   # each instance's version, for mixed versions mid-update
   def check(node, **extra):
    return subprocess.run([sys.executable, '-m', 'hubstore.ha', 'check'], cwd=ROOT, env=dict(env, AI_NODE_NAME=node, **extra),
     capture_output=True, text=True, timeout=60)
   r = check('hub-b'); self.assertEqual((r.returncode, r.stdout.strip()), (0, 'standby'))   # the healthcheck passes while waiting
   self.assertEqual(check('hub-x').returncode, 1)
   self.assertEqual(check('hub-a', AI_HEALTH_URL='http://127.0.0.1:9/healthz').returncode, 1)   # active, but nothing answers its /healthz
   started = time.monotonic(); a.kill()
   self.assertEqual(b.wait_for('ACTIVE', 30), 'ACTIVE 2')
   self.assertLess(time.monotonic() - started, 20)   # the lease (5 s) plus one look (under 2 s)
   self.assertTrue(b.wait_for('READY', 120))
   # an instance still writing under the old epoch is refused by the database itself
   r = _py("from hubstore import ha; ha.EPOCH = 1\nimport store\nstore.create_project('stale')", env)
   self.assertNotEqual(r.returncode, 0); self.assertIn('no longer the active instance', r.stderr)
   # a hand-over on purpose: the active one stops at its next renewal, and a new instance starts at once
   r = subprocess.run([sys.executable, '-m', 'hubstore.ha', 'step-down'], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
   self.assertIn('hub-b', r.stdout)
   self.assertEqual(b.wait_for('LOST', 15), 'LOST'); b.p.wait(10); self.assertEqual(b.p.returncode, 75)
   c = _Instance(env, 'hub-c'); self.addCleanup(c.stop)
   self.assertEqual(c.wait_for('ACTIVE', 15), 'ACTIVE 4')
   self.assertTrue(c.wait_for('READY', 120))
   c.stop()   # a clean stop gives the lease up: the next instance needs no wait
   started = time.monotonic()
   e = _Instance(env, 'hub-e'); self.addCleanup(e.stop)
   self.assertEqual(e.wait_for('ACTIVE', 15), 'ACTIVE 5')
   self.assertLess(time.monotonic() - started, 5)

 def test_without_postgres_failover_is_off_and_says_why(self):
  with tempfile.TemporaryDirectory() as d:
   r = _py("import logging; logging.basicConfig()\nfrom hubstore import ha, settings\nha.start()\nprint(ha.ROLE, settings.FAILOVER)", _env(d, None, AI_FAILOVER='1'))
  self.assertEqual(r.returncode, 0, r.stderr)
  self.assertEqual(r.stdout.split(), ['single', 'False'])
  self.assertIn('needs AI_DB_URL', r.stderr)
