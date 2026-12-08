"""Move a hub between SQLite and PostgreSQL storage (hub 1.67.0). Run it with the hub stopped, in the hub's container or folder:

  python -m hubstore.pg_move                       copy /data/hub.sqlite3 into the PostgreSQL database AI_DB_URL names (it must be empty)
  python -m hubstore.pg_move --from FILE           copy another SQLite hub file instead (a backup, hub-YYYYMMDD-HHMMSS.sqlite3)
  python -m hubstore.pg_move --replace             first remove the hub tables the PostgreSQL database already holds (asks unless --yes)
  python -m hubstore.pg_move --to-sqlite FILE      the other way: write the PostgreSQL database as a SQLite hub file (back to SQLite)

The SQLite file is only read, never changed, so going back is always possible: unset AI_DB_URL and the hub uses hub.sqlite3 as it was.
Every table's rows are counted on both sides before it reports success. Steps and compose examples: docs/postgres-and-standby.md.
"""
import argparse, os, sqlite3, sys, time
from pathlib import Path
from hubstore import settings

def _say(name, n): print(f'  {name}: {n} row{"" if n == 1 else "s"}', flush=True)

def main(argv=None):
 a = argparse.ArgumentParser(prog='python -m hubstore.pg_move', description='Move a hub between SQLite and PostgreSQL storage (stop the hub first).')
 a.add_argument('--from', dest='src', default=str(settings.DB), help='the SQLite hub file to copy (default: %(default)s)')
 a.add_argument('--replace', action='store_true', help='remove the hub tables the PostgreSQL database already holds before copying')
 a.add_argument('--yes', action='store_true', help='do not ask before --replace removes them')
 a.add_argument('--to-sqlite', dest='out', metavar='FILE', help='write the PostgreSQL database to a new SQLite hub file instead')
 o = a.parse_args(argv)
 if not settings.DB_URL:
  print('Set AI_DB_URL (or AI_DB_URL_FILE) to the PostgreSQL database first; docs/postgres-and-standby.md says how.', file=sys.stderr); return 2
 from hubstore import pg_copy
 started = time.monotonic()
 try:
  if o.out:
   out = Path(o.out)
   if out.exists(): print(f'{out} already exists: name a new file.', file=sys.stderr); return 2
   part = out.with_name('.partial-' + out.name)
   try:
    print(f'Writing the PostgreSQL database to {out} ...', flush=True)
    live = pg_copy.export_sqlite(part, progress=_say)
    c = sqlite3.connect(part)
    try:
     if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': raise ValueError('the new file failed SQLite\'s integrity check')
    finally: c.close()
    os.replace(part, out)
   finally:
    if part.exists(): part.unlink()
   print(f'Done in {time.monotonic() - started:.0f} s: {live[0]} projects, {live[1]} revisions. To run on it, put it in the data folder as hub.sqlite3 and unset AI_DB_URL.')
   return 0
  src = Path(o.src)
  if not src.is_file(): print(f'No SQLite hub file at {src}.', file=sys.stderr); return 2
  have = pg_copy.hub_tables()
  if have:
   if not o.replace:
    print(f'The PostgreSQL database already holds a hub ({len(have)} tables). Pass --replace to remove them and copy {src} in their place.', file=sys.stderr)
    return 2
   if not o.yes:
    if input(f'Remove the {len(have)} hub tables in the PostgreSQL database and everything in them? Type yes: ').strip().lower() != 'yes':
     print('Nothing changed.'); return 1
   pg_copy.drop_hub_tables()
   print(f'Removed {len(have)} hub tables.', flush=True)
  print(f'Copying {src} into PostgreSQL ...', flush=True)
  counts = pg_copy.import_sqlite(src, progress=_say)
 except (ValueError, sqlite3.Error, OSError) as e:
  print(f'Stopped: {e}', file=sys.stderr); return 1
 total = sum(counts.values())
 print(f'Done in {time.monotonic() - started:.0f} s: {len(counts)} tables, {total} rows, every count matches. Start the hub with AI_DB_URL set; '
  f'{src} is unchanged and is your way back.')
 return 0

if __name__ == '__main__':
 sys.exit(main())
