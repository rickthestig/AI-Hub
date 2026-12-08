#!/usr/bin/env python3
"""Open an off-disk backup copy of the AI Hub (a file named hub-YYYYmmdd-HHMMSS.sqlite3.aihb) with its recovery key.

    python deploy/restore_backup.py COPY.aihb [--out hub.sqlite3] [--key-file FILE]

It asks for the recovery key (the 52 letters and digits shown in the portal under Status, Off-disk copies), unless --key-file names a file
that holds it. It writes the hub's database next to the copy (or to --out), checks it, and prints how to put it back. It needs Python 3 and
the cryptography package (pip install cryptography); nothing else from the hub, and no network.

To restore: stop the hub, move the old hub.sqlite3 (and any hub.sqlite3-wal and hub.sqlite3-shm beside it) out of the data folder, put the
restored hub.sqlite3 in its place, and start the hub. Every project, memory, skill and setting comes back as it was when the backup was made;
computers keep working with their keys. A hub on PostgreSQL (hub 1.67.0) takes the restored file with python -m hubstore.pg_move --from FILE
--replace instead (docs/postgres-and-standby.md).
"""
import argparse, getpass, sqlite3, sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))   # the repository root: hubstore/offsite_crypt.py imports nothing else from the hub
from hubstore.offsite_crypt import decrypt_file, parse_recovery  # noqa: E402

def check(path):
    """The restored database must pass SQLite's integrity check. Returns (projects, checkpoints)."""
    c=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('the restored database failed the integrity check')
        return tuple(c.execute('SELECT (SELECT count(*) FROM projects),(SELECT count(*) FROM checkpoints)').fetchone())
    finally: c.close()
def main(argv=None):
    ap=argparse.ArgumentParser(description='Open an off-disk AI Hub backup copy (.aihb) with its recovery key.')
    ap.add_argument('copy',type=Path); ap.add_argument('--out',type=Path,help='where to write the database (default: next to the copy, without .aihb)')
    ap.add_argument('--key-file',type=Path,help='a file holding the recovery key, instead of typing it')
    args=ap.parse_args(argv)
    out=args.out or args.copy.with_name(args.copy.name[:-5] if args.copy.name.endswith('.aihb') else args.copy.name+'.sqlite3')
    if out.exists(): print(f'{out} already exists: move it away or pick another --out',file=sys.stderr); return 2
    text=args.key_file.read_text() if args.key_file else getpass.getpass('Recovery key: ')
    tmp=out.with_name(out.name+'.partial')
    try:
        decrypt_file(args.copy,tmp,parse_recovery(text))
        projects,checkpoints=check(tmp); tmp.replace(out)
    except (OSError,ValueError,sqlite3.Error) as e:
        print('Could not restore: '+str(e),file=sys.stderr); return 1
    finally:
        if tmp.exists(): tmp.unlink()
    print(f'Restored {out}: {projects} projects, {checkpoints} saves, integrity check ok.')
    print('To use it: stop the hub, move the old hub.sqlite3 (and hub.sqlite3-wal, hub.sqlite3-shm) out of the data folder, put this file there as hub.sqlite3, and start the hub.')
    print(f'On a hub that stores its data in PostgreSQL (AI_DB_URL): stop the hub and run python -m hubstore.pg_move --from {out} --replace instead (docs/postgres-and-standby.md).')
    return 0

if __name__=='__main__': sys.exit(main())
