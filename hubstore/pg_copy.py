"""Copies between the hub's PostgreSQL database and a SQLite file (hub 1.67.0).

- export_sqlite(path): the whole PostgreSQL database as a SQLite file, from one consistent snapshot. Backups on a PostgreSQL hub are made
  this way (hubstore/backups.py), so every backup is the same self-contained hub.sqlite3 a SQLite hub keeps: it is checked, copied off the
  machine and restored by the same tools, and it can bring a hub back on either kind of storage.
- import_sqlite(path): a SQLite hub (its hub.sqlite3 or any backup) into an empty PostgreSQL database: the tables as the file defines them,
  then the rows, then the indexes and triggers, then the id counters, then a count of every table on both sides.
  `python -m hubstore.pg_move` is the command around both (docs/postgres-and-standby.md).

The SQLite side always uses the definitions SQLite itself keeps (sqlite_master), and the PostgreSQL side the original SQLite definitions
pghub_ddl records (hubstore/pgdb.py), so a copy carries exactly the schema the hub made, columns added by later versions included.
"""
import sqlite3
from hubstore import pgdb, pgsql, pgwire

FTS_SHADOW = ('_data', '_idx', '_content', '_docsize', '_config')   # FTS5 keeps its index in these tables: rebuilt, never copied
BATCH_ROWS = 1000
BATCH_BLOB_ROWS = 16   # rows holding stored files can be large

def _q(name): return '"' + str(name).replace('"', '""') + '"'

def _blobby(types): return any('BLOB' in (t or '').upper() or not (t or '').strip() for t in types)

# ---- PostgreSQL to SQLite ---------------------------------------------------------------------------------------------------------------
def export_sqlite(path, progress=None):
 """Write the PostgreSQL database to a new SQLite file at path; returns the (projects, checkpoints) counts of the snapshot it copied."""
 p = pgdb.pool(); w = p.take(); keep = False
 try:
  w.simple('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY')
  live = tuple(w.simple('SELECT (SELECT count(*) FROM projects), (SELECT count(*) FROM checkpoints)')[0].rows[0])
  ddl = w.simple('SELECT kind, name, tbl, sql FROM pghub_ddl ORDER BY seq')[0].rows
  out = sqlite3.connect(path)
  try:
   tables = [(name, sql) for kind, name, tbl, sql in ddl if kind == 'table']
   for name, sql in tables: out.execute(sql)
   for kind, name, tbl, sql in ddl:
    if kind == 'column':
     have = {r[1].lower() for r in out.execute(f'PRAGMA table_info({_q(tbl)})')}
     col = pgsql._unquote(pgsql.tokenize(sql)[0])
     if col.lower() not in have: out.execute(f'ALTER TABLE {_q(tbl)} ADD COLUMN {sql}')
   for kind, name, tbl, sql in ddl:
    if kind == 'other' and sql.lstrip().upper().startswith('CREATE VIEW'): out.execute(sql)
   for name, _ in tables:
    info = out.execute(f'PRAGMA table_info({_q(name)})').fetchall()
    cols = [r[1] for r in info]
    if not cols: continue
    insert = f'INSERT INTO {_q(name)}(' + ','.join(_q(c) for c in cols) + ') VALUES(' + ','.join('?' * len(cols)) + ')'
    batch = BATCH_BLOB_ROWS if _blobby([r[2] for r in info]) else BATCH_ROWS
    w.simple(f'DECLARE hub_export NO SCROLL CURSOR FOR SELECT ' + ','.join(_q(c) for c in cols) + f' FROM {_q(name)}')
    n = 0
    while True:
     rows = w.simple(f'FETCH {batch} FROM hub_export')[0].rows
     if not rows: break
     out.executemany(insert, rows); n += len(rows)
    w.simple('CLOSE hub_export')
    if progress: progress(name, n)
   for kind, name, tbl, sql in ddl:
    if kind == 'index': out.execute(sql)
   for kind, name, tbl, sql in ddl:
    if kind == 'trigger': out.execute(sql)
   out.commit()
  finally:
   out.close()
  w.simple('ROLLBACK'); keep = True
  return live
 except pgwire.PgError as e:
  raise pgdb.map_error(e) from None
 except (ConnectionError, pgwire.PgConnectionError) as e:
  raise sqlite3.OperationalError(f'The database cannot be reached: {e}') from None
 finally:
  p.give(w, keep=keep)

# ---- SQLite to PostgreSQL ---------------------------------------------------------------------------------------------------------------
def _source_objects(src):
 """The SQLite file's own tables, views, indexes and triggers in the order they were made, leaving out SQLite's and FTS5's internal ones."""
 rows = src.execute("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY rowid").fetchall()
 virtual = [r[1] for r in rows if r[0] == 'table' and r[3].lstrip().upper().startswith('CREATE VIRTUAL TABLE')]
 shadow = {v + s for v in virtual for s in FTS_SHADOW}
 return [r for r in rows if not r[1].startswith('sqlite_') and r[1] not in shadow and r[2] not in shadow]

def hub_tables():
 """Names of the hub tables already in the PostgreSQL database."""
 c = pgdb.connect()
 try: return [r[0] for r in c.execute("SELECT name FROM pghub_ddl WHERE kind = 'table' ORDER BY seq").fetchall()]
 finally: c.close()

def drop_hub_tables():
 """Remove every hub table (and with it its indexes, triggers and rows) from the PostgreSQL database: --replace."""
 c = pgdb.connect()
 try:
  names = [r[0] for r in c.execute("SELECT name FROM pghub_ddl WHERE kind = 'table' ORDER BY seq DESC").fetchall()]
  for name in names:
   c._simple(f'BEGIN; SELECT hub_gate({pgdb.gate_epoch()}); DROP TABLE IF EXISTS {_q(name)} CASCADE; '
    f"DELETE FROM pghub_ddl WHERE (kind = 'table' AND name = {pgdb._lit(name)}) OR (kind <> 'table' AND tbl = {pgdb._lit(name)}); COMMIT")
  pgdb.schema_changed()
  return names
 finally: c.close()

def import_sqlite(path, progress=None):
 """Copy a SQLite hub file into the (empty) PostgreSQL database. Returns {table: rows}. Raises ValueError when a count does not match."""
 src = sqlite3.connect(path); src.text_factory = str
 try:
  src.execute('BEGIN')   # one snapshot of the file, even if something still writes to it
  if src.execute('PRAGMA quick_check').fetchone()[0] != 'ok': raise ValueError(f'{path} failed SQLite\'s integrity check')
  objects = _source_objects(src)
  seqs = {}
  if src.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'").fetchone():
   seqs = {r[0]: r[1] for r in src.execute('SELECT name, seq FROM sqlite_sequence')}
  c = pgdb.connect()
  try:
   # tables (and views) first, as the file defines them
   for kind, name, tbl, sql in objects:
    if kind in ('table', 'view'): c.execute(sql); c.commit()
   counts = {}
   for kind, name, tbl, sql in objects:
    if kind != 'table': continue
    info = src.execute(f'PRAGMA table_info({_q(name)})').fetchall()
    cols = [r[1] for r in info]
    if not cols: continue
    insert = f'INSERT INTO {_q(name)}(' + ','.join(_q(x) for x in cols) + ') VALUES(' + ','.join('?' * len(cols)) + ')'
    batch = BATCH_BLOB_ROWS if _blobby([r[2] for r in info]) else BATCH_ROWS
    cur = src.execute('SELECT ' + ','.join(_q(x) for x in cols) + f' FROM {_q(name)}')
    n = 0
    while True:
     rows = cur.fetchmany(batch)
     if not rows: break
     try: c.executemany(insert, rows)
     except sqlite3.Error as e: raise ValueError(f'Copying {name} stopped near row {n + 1}: {e}') from None
     c.commit(); n += len(rows)
    counts[name] = n
    if progress: progress(name, n)
   # then what reads or guards the rows: indexes, then triggers (made last so copying fires none of them)
   for kind, name, tbl, sql in objects:
    if kind == 'index': c.execute(sql); c.commit()
   for kind, name, tbl, sql in objects:
    if kind == 'trigger': c.execute(sql); c.commit()
   # id counters continue after the highest id the file used (AUTOINCREMENT's own counter included)
   for name, col in _identities(c):
    top = max(int(c.execute(f'SELECT coalesce(max({_q(col)}), 0) FROM {_q(name)}').fetchone()[0] or 0), int(seqs.get(name) or 0))
    c._simple(f"SELECT setval(pg_get_serial_sequence({pgdb._lit(_q(name))}, {pgdb._lit(col)}), {top + 1}, false)")
   # every table holds as many rows as the file did
   wrong = []
   for name, n in counts.items():
    got = c.execute(f'SELECT count(*) FROM {_q(name)}').fetchone()[0]
    if got != n: wrong.append(f'{name}: {n} in the file, {got} in PostgreSQL')
   if wrong: raise ValueError('The copy does not match the file: ' + '; '.join(wrong))
   return counts
  finally:
   try: c.rollback()
   except Exception: pass
   c.close()
 finally:
  src.close()

def _identities(c):
 """(table, column) of every identity column of the hub's tables."""
 return [tuple(r) for r in c._query(
  "SELECT c.relname, a.attname FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace "
  "WHERE n.nspname = current_schema() AND c.relkind = 'r' AND a.attidentity <> '' AND a.attnum > 0 AND NOT a.attisdropped "
  "AND c.relname NOT LIKE 'pghub\\_%'")]
