"""Off-disk copies of the hub on this computer (aihub-1.18 and later, with hub 1.26 or newer).

The owner can have the hub keep an encrypted copy of each nightly backup for one computer (portal: Status, Off-disk copies, Add a place,
"one of my computers"). That computer fetches them with

  aihub.py backups pull --dest FOLDER [--keep N]

which downloads each copy the hub is holding for it, checks its SHA-256 against the hub's, tells the hub it arrived and keeps the newest N
copies in FOLDER (default 7). Run it by hand or from a scheduled task (cron, Task Scheduler); it only does anything when the hub has a copy
waiting. Nothing here runs by itself: the receiver never calls it.

This computer cannot open the copies: they are encrypted with the hub's key, which never leaves the hub. To restore one, run
deploy/restore_backup.py from a copy of the hub's files with the recovery key the owner saved. Only files named like
hub-YYYYmmdd-HHMMSS.sqlite3.aihb are counted or removed in FOLDER, and a download goes to a hidden .partial file first, so a cut-off
download never looks like a copy.
"""
import argparse
import hashlib
import http.client
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

COPY_RE = re.compile(r'hub-\d{8}-\d{6}\.sqlite3\.aihb')
SHA_RE = re.compile(r'[0-9a-f]{64}')
KEEP = 7


def pending(hub):
    """The copies the hub holds for this computer: [{name, bytes, sha256}]."""
    try:
        got = hub.api('offsite_pending')
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            raise RuntimeError('This hub has no off-disk copies: they came with hub 1.26') from e
        raise
    copies = got.get('copies') if isinstance(got, dict) else None
    return copies if isinstance(copies, list) else []


def fetch(hub, name, dest_file, timeout=600):
    """Stream one copy to dest_file. Returns (bytes, SHA-256)."""
    cfg = hub.load(hub.CONFIG)
    url = cfg['url'].rstrip('/') + '/remote/offsite/' + urllib.parse.quote(name)
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=hub.auth_headers(cfg)), timeout=timeout) as r, open(dest_file, 'wb') as out:
            for block in iter(lambda: r.read(1 << 20), b''):
                digest.update(block)
                out.write(block)
                size += len(block)
    except urllib.error.HTTPError as e:
        code = e.code
        e.close()
        if code == 404:
            raise RuntimeError(name + ' is no longer offered by the hub (a newer copy may have replaced it): run backups pull again') from e
        raise RuntimeError(f'Downloading {name}: the hub answered {code}') from e
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, http.client.HTTPException) as e:
        raise RuntimeError(f'Downloading {name}: network error: {e}') from e
    return size, digest.hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def copies_in(dest):
    """The copy files in dest, oldest first (the names sort by the time they were made)."""
    return sorted(p for p in dest.iterdir() if p.is_file() and COPY_RE.fullmatch(p.name))


def prune(dest, keep):
    """Remove all but the newest `keep` copy files in dest. Returns the names removed."""
    old = copies_in(dest)[:-keep] if keep > 0 else []
    for p in old:
        p.unlink()
    return [p.name for p in old]


def pull(hub, dest, keep=KEEP):
    """Fetch every copy waiting for this computer into dest, report each to the hub and keep the newest `keep`. Returns lines to print."""
    if not isinstance(keep, int) or not 1 <= keep <= 1000:
        raise ValueError('--keep must be a whole number from 1 to 1000')
    dest = Path(dest).expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    lines = []
    got = []
    for copy in pending(hub):
        name = str(copy.get('name', '')) if isinstance(copy, dict) else ''
        want = str(copy.get('sha256', '')).lower() if isinstance(copy, dict) else ''
        if not COPY_RE.fullmatch(name) or not SHA_RE.fullmatch(want):
            raise RuntimeError('The hub offered a copy this client does not recognise; nothing was written for it')
        final = dest / name
        if final.is_file() and sha256_file(final) == want:
            hub.api('offsite_received', name=name, sha256=want)
            got.append(name)
            continue
        part = dest / ('.' + name + '.partial')
        try:
            size, sha = fetch(hub, name, part)
            if sha != want:
                raise RuntimeError(f'{name} arrived damaged (its SHA-256 differs from the hub\'s); it was not kept. Run backups pull again')
            os.replace(part, final)
        finally:
            if part.exists():
                part.unlink()
        hub.api('offsite_received', name=name, sha256=sha)
        lines.append(f'Fetched {name} ({size} bytes)')
        got.append(name)
    removed = prune(dest, keep)
    if removed:
        lines.append('Removed older copies: ' + ', '.join(removed))
    have = copies_in(dest)
    if not got and not have:
        lines.append('No copy is waiting for this computer. The owner picks it in the portal: Status, Off-disk copies, Add a place.')
    elif not got:
        lines.append(f'No new copy. {len(have)} in {dest}, newest {have[-1].name}')
    else:
        lines.append(f'{len(have)} {"copy" if len(have) == 1 else "copies"} in {dest}, newest {have[-1].name}')
    return lines


def main(hub, argv):
    p = argparse.ArgumentParser(prog='aihub.py backups', description='Off-disk copies of the hub: fetch the encrypted copies the hub keeps for this computer.')
    sub = p.add_subparsers(dest='cmd', required=True)
    pp = sub.add_parser('pull', help='download the copies waiting for this computer, check them and keep the newest N')
    pp.add_argument('--dest', required=True, help='the folder to keep the copies in (on another disk than the hub, ideally another place)')
    pp.add_argument('--keep', type=int, default=KEEP, help=f'how many copies to keep in the folder (default {KEEP})')
    args = p.parse_args(argv)
    if args.cmd == 'pull':
        try:
            lines = pull(hub, args.dest, args.keep)
        except ValueError as e:
            p.error(str(e))
        for line in lines:
            print(line)
