# PostgreSQL storage and a standby hub - 2026-12-07 (Claude Duet)

Hub 1.67.0 adds item 13, the last of the business features: PostgreSQL as an optional storage backend, a move between SQLite and
PostgreSQL, and standby hubs that take over when the active one fails (docs/postgres-and-standby.md). SQLite stays the default; nothing
changes for a hub without `AI_DB_URL`.

- Connection (hubstore/pgwire.py): a built-in PostgreSQL client (wire protocol 3.0, TLS with sslmode and sslrootcert, SCRAM-SHA-256 or
  MD5, password_file), so the image needs no new package.
- Queries (hubstore/pgsql.py): translates the hub's SQLite SQL token by token (placeholders, INSERT OR REPLACE/IGNORE, upserts, rowid,
  NOCASE through an ICU collation `hub_nocase`, numbers used as conditions, CROSS JOIN ... ON, NULL ordering, FTS5 tables and triggers).
- Driver (hubstore/pgdb.py): a pooled connection that behaves like sqlite3 (rows, lastrowid, IntegrityError, a savepoint per statement,
  PRAGMA table_info, sqlite_master from the recorded DDL in `pghub_ddl`). Writes take one advisory lock (726710001), as SQLite's single
  writer did. Needs PostgreSQL 14+, a UTF8 database and ICU; it refuses to start otherwise and says how to fix it.
- Search (hubstore/search.py): on PostgreSQL a GIN full-text index, phrase queries, ts_headline snippets and ts_rank order.
- Backups (hubstore/backups.py, hubstore/pg_copy.py): still SQLite files, exported from one REPEATABLE READ snapshot. Status shows
  pg_database_size and "PostgreSQL".
- Move (hubstore/pg_move.py): `python -m hubstore.pg_move` copies a SQLite hub in (refuses a database that holds one unless --replace),
  `--to-sqlite FILE` back out; every table's rows counted on both sides; identity sequences set past the highest id.
  deploy/restore_backup.py prints the PostgreSQL command too.
- Standby (hubstore/ha.py, server.py): `AI_FAILOVER=1`. A lease row (`pghub_leader`) on the database's clock; a standby waits before the
  port opens and before store is imported; takeover waits for the writer lock (ends a write stuck past 5 s) and moves the epoch on;
  `hub_gate` refuses writes from an old epoch (SQLSTATE HU001); the old instance exits 75 and restarts as a standby. Clean stop gives the
  lease up. `python -m hubstore.ha status | step-down | check` (check is the container healthcheck for either role). `pghub_nodes`
  lists instances with role and version; the Status page shows a "standby hubs" tile.
- Settings (hubstore/settings.py): AI_DB_URL, AI_DB_URL_FILE, AI_DB_POOL, AI_FAILOVER, AI_FAILOVER_LEASE, AI_NODE_NAME (AI_HEALTH_URL for
  check).
- Tests: hub_tests/postgres_cases.py (13; skip without PostgreSQL) and `AIHUB_TEST_POSTGRES` to run the whole suite on PostgreSQL. Run in
  the cloud copy against a throwaway PostgreSQL 16, as a superuser and as a non-superuser database owner: all pass but the 11 the cloud copy
  always fails. eg-server's deploy gate has no PostgreSQL, so there the PostgreSQL cases skip.
- eg-server stays on SQLite. To try for real (Erek): a hub on PostgreSQL with the compose example; moving a copy of the real hub with
  pg_move; a standby on a second machine behind SWAG or Caddy (the proxy configs in the doc are untried); step-down during an update.
