#!/usr/bin/env python3
"""Rehearse a Hub backup restore offline. Only the temporary directory receives writes.

Use a completed, standalone SQLite backup or an encrypted .aihb copy. Allow space
for one database in a trusted temporary directory. This checks file integrity
and optional minimum row counts without opening the live Hub or starting services.
With --full it also runs the hub's full restore test (hub 1.104.0, docs/full-backups.md):
the backup's label must match, every file of each project's newest revision must be in
the copy, and a sample of stored files must hash to their SHA-256.
"""
import argparse
import getpass
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
import warnings

if __package__:
    from . import restore_backup
else:
    import restore_backup


def _read_key(key_file):
    if key_file:
        return key_file.read_text(encoding='utf-8')
    # getpass otherwise falls back to echoing the secret on unsupported terminals.
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        return getpass.getpass('Recovery key: ')


class FullCheckFailed(ValueError):
    """The full restore test found a problem; its message names it without file names."""


def _full_check(staged):
    """The hub's own full restore test (hubstore/backup_check.py opens no hub database)."""
    from hubstore import backup_check
    try:
        return backup_check.deep_check(staged)
    except ValueError as e:
        # Keep the reason, but not the file and project it names.
        raise FullCheckFailed(str(e).split(' (first:')[0]) from None


def verify(copy, key_file=None, full=False):
    """Return project and checkpoint counts after removing the isolated database,
    and with full=True also what the full restore test checked."""
    if not copy.is_file():
        raise ValueError('Expected a backup file')
    with TemporaryDirectory(prefix='aihub-verify-') as folder:
        staged = Path(folder) / 'backup.sqlite3'
        if copy.suffix.lower() == '.aihb':
            key = restore_backup.parse_recovery(_read_key(key_file))
            restore_backup.decrypt_file(copy, staged, key)
        else:
            if key_file or any(copy.with_name(copy.name + suffix).exists()
                               for suffix in ('-wal', '-journal')):
                raise ValueError('Expected a standalone SQLite backup')
            # Even a read-only SQLite connection can create WAL sidecars.
            shutil.copyfile(copy, staged)
        counts = restore_backup.check(staged)
        return (*counts, _full_check(staged)) if full else counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('copy', type=Path, help='standalone SQLite backup or .aihb copy')
    ap.add_argument('--key-file', type=Path, help='recovery key file for .aihb (otherwise prompted)')
    ap.add_argument('--min-projects', type=int, default=0)
    ap.add_argument('--min-checkpoints', type=int, default=0)
    ap.add_argument('--full', action='store_true',
                    help="also run the hub's full restore test (label, every newest file, sample hashes)")
    args = ap.parse_args(argv)
    if min(args.min_projects, args.min_checkpoints) < 0:
        ap.error('Minimum counts must be nonnegative')
    full = None
    try:
        if args.full:
            projects, checkpoints, full = verify(args.copy, args.key_file, full=True)
        else:
            projects, checkpoints = verify(args.copy, args.key_file)
    except FullCheckFailed as e:
        print(f'Full restore test failed: {e}.', file=sys.stderr)
        return 1
    except (OSError, ValueError, EOFError, sqlite3.Error, getpass.GetPassWarning):
        # SQLite errors may quote database content, and decryption errors can include key IDs.
        print('Verification failed. Check the backup, recovery key and temporary storage.', file=sys.stderr)
        return 1
    counts = f"{projects} project{'s' if projects != 1 else ''} and {checkpoints} checkpoint{'s' if checkpoints != 1 else ''}"
    if projects < args.min_projects or checkpoints < args.min_checkpoints:
        print(f'Below required counts. Found {counts}.', file=sys.stderr)
        return 1
    print(f'Integrity check passed. Found {counts}.')
    if full:
        made = f" Made by hub {full['hub']}." if full['hub'] else ' No label (made before hub 1.104.0).'
        print(f"Full restore test passed: {full['files_checked']} newest files present, {full['rehashed']} read back and hashed.{made}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
