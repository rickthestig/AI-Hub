"""Off-disk copies of the hub on this computer (aihub-1.18 and later, with hub 1.26 or newer).

The owner can have the hub keep an encrypted copy of each nightly backup for one computer (portal: Settings, Data, Off-disk copies, Add a place,
"one of my computers"). That computer fetches them with

  aihub.py backups pull --dest FOLDER [--keep N]

which downloads each copy the hub is holding for it, checks its SHA-256 against the hub's, tells the hub it arrived and keeps the newest N
copies in FOLDER (default 7). Run it by hand or from a scheduled task (cron, Task Scheduler); it only does anything when the hub has a copy
waiting.

aihub-1.54.0 (hub 1.104.0): the person at this computer can have the receiver do it by itself:

  aihub.py backups auto --dest FOLDER [--keep N] [--check-days N]    fetch new copies about every 15 minutes, re-check kept ones every N days
  aihub.py backups auto --off                                        stop (the copies already here stay)
  aihub.py backups status                                            what is set here and what is kept
  aihub.py backups check [--dest FOLDER]                             re-hash every kept copy now against the SHA-256 it arrived with

That choice is kept in this computer's agent.json ("backups"); the hub can never set it. The SHA-256 each copy arrived with is kept beside
the copies (.aihub-copies.json), so a later check finds a copy damaged on this disk. After each pull or check the hub is told what is kept
here: how many copies, the newest one's name, how many were re-checked, which are damaged and the free space (never the folder's path).

This computer cannot open the copies: they are encrypted with the hub's key, which never leaves the hub. To restore one, run
deploy/restore_backup.py from a copy of the hub's files with the recovery key the owner saved. Only files named like
hub-YYYYmmdd-HHMMSS.sqlite3.aihb are counted or removed in FOLDER, and a download goes to a hidden .partial file first, so a cut-off
download never looks like a copy.
"""
import argparse
import hashlib
import http.client
import json
import os
import shutil
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

COPY_RE = re.compile(r'hub-\d{8}-\d{6}\.sqlite3\.aihb')
SHA_RE = re.compile(r'[0-9a-f]{64}')
KEEP = 7
LEDGER = '.aihub-copies.json'   # beside the copies: {"arrived": {name: sha256}, "checked": time, "damaged": [names]}
AUTO_EVERY = 900                # seconds between automatic pulls by the receiver
CHECK_DAYS = 7                  # days between automatic re-checks of the kept copies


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
    ledger = load_ledger(dest)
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
            ledger['arrived'][name] = want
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
        ledger['arrived'][name] = sha
        lines.append(f'Fetched {name} ({size} bytes)')
        got.append(name)
    removed = prune(dest, keep)
    save_ledger(dest, ledger)
    report(hub, dest, checked=0)
    if removed:
        lines.append('Removed older copies: ' + ', '.join(removed))
    have = copies_in(dest)
    if not got and not have:
        lines.append('No copy is waiting for this computer. The owner picks it in the portal: Settings, Data, Off-disk copies, Add a place.')
    elif not got:
        lines.append(f'No new copy. {len(have)} in {dest}, newest {have[-1].name}')
    else:
        lines.append(f'{len(have)} {"copy" if len(have) == 1 else "copies"} in {dest}, newest {have[-1].name}')
    return lines


def load_ledger(dest):
    """The SHA-256 each kept copy arrived with, the last check's time and the copies it found damaged."""
    try:
        data = json.loads((Path(dest) / LEDGER).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = {}
    arrived = data.get('arrived') if isinstance(data, dict) else None
    out = {'arrived': {n: s for n, s in (arrived or {}).items() if COPY_RE.fullmatch(str(n)) and SHA_RE.fullmatch(str(s))},
           'checked': data.get('checked', 0) if isinstance(data, dict) and isinstance(data.get('checked'), (int, float)) else 0,
           'damaged': [n for n in (data.get('damaged') or []) if isinstance(n, str) and COPY_RE.fullmatch(n)] if isinstance(data, dict) else []}
    return out


def save_ledger(dest, ledger):
    """Write the ledger, keeping only the copies still in dest."""
    have = {p.name for p in copies_in(Path(dest))}
    ledger = {'arrived': {n: s for n, s in ledger['arrived'].items() if n in have}, 'checked': ledger.get('checked', 0),
              'damaged': sorted(n for n in ledger.get('damaged', []) if n in have)}
    path = Path(dest) / LEDGER
    tmp = path.with_name(path.name + '.' + str(os.getpid()) + '.tmp')
    tmp.write_text(json.dumps(ledger, indent=1, sort_keys=True), encoding='utf-8')
    os.replace(tmp, path)
    return ledger


def check(dest):
    """Re-hash every kept copy that has a recorded SHA-256. Returns (checked, damaged names). A copy kept before aihub-1.54.0 has no
    record and is not counted."""
    dest = Path(dest).expanduser()
    ledger = load_ledger(dest)
    checked = 0
    damaged = []
    for p in copies_in(dest):
        want = ledger['arrived'].get(p.name)
        if not want:
            continue
        checked += 1
        if sha256_file(p) != want:
            damaged.append(p.name)
    ledger.update(checked=time.time(), damaged=damaged)
    save_ledger(dest, ledger)
    return checked, damaged


def report(hub, dest, checked=0):
    """Tell the hub what this computer keeps (offsite_held). Silent on a hub older than 1.104.0; any other fault is the caller's to log."""
    dest = Path(dest).expanduser()
    have = copies_in(dest)
    ledger = load_ledger(dest)
    try:
        free = shutil.disk_usage(dest).free
    except OSError:
        free = -1
    try:
        hub.api('offsite_held', count=min(len(have), 1000), newest=have[-1].name if have else '', checked=min(checked, len(have)),
                damaged=ledger['damaged'][:len(have)], dest_free=free)
    except RuntimeError as e:
        if 'Unknown operation' not in str(e) and 'does not hold off-disk copies' not in str(e):
            raise


def auto_settings(hub):
    """This computer's own choice (agent.json "backups"), or None."""
    conf = hub.agent_config().get('backups')
    if not isinstance(conf, dict) or not isinstance(conf.get('dest'), str) or not conf['dest'].strip():
        return None
    keep = conf.get('keep', KEEP)
    days = conf.get('check_days', CHECK_DAYS)
    return {'dest': conf['dest'], 'keep': keep if isinstance(keep, int) and not isinstance(keep, bool) and 1 <= keep <= 1000 else KEEP,
            'check_days': days if isinstance(days, int) and not isinstance(days, bool) and 0 <= days <= 90 else CHECK_DAYS}


def auto_tick(hub, now=None):
    """Receiver: when this computer chose `backups auto`, fetch new copies, and re-check the kept ones every check_days. Returns lines to log
    (only when something happened)."""
    conf = auto_settings(hub)
    if not conf:
        return []
    now = time.time() if now is None else now
    lines = [line for line in pull(hub, conf['dest'], conf['keep']) if line.startswith(('Fetched', 'Removed'))]
    dest = Path(conf['dest']).expanduser()
    if conf['check_days'] and now - load_ledger(dest)['checked'] >= conf['check_days'] * 86400:
        checked, damaged = check(dest)
        report(hub, dest, checked=checked)
        if damaged:
            lines.append(f'{len(damaged)} kept copies no longer match what arrived: ' + ', '.join(damaged))
    return lines


def set_auto(hub, dest=None, keep=KEEP, check_days=CHECK_DAYS, off=False):
    """`backups auto`: save or remove this computer's choice in agent.json. Returns lines to print."""
    conf = hub.agent_config()
    if off:
        was = conf.pop('backups', None)
        hub.save(hub.AGENT_CONFIG, conf)
        return ['Automatic fetching is off. The copies already here stay.' if was else 'Automatic fetching was not on.']
    if not isinstance(keep, int) or not 1 <= keep <= 1000:
        raise ValueError('--keep must be a whole number from 1 to 1000')
    if not isinstance(check_days, int) or not 0 <= check_days <= 90:
        raise ValueError('--check-days must be a whole number from 0 to 90')
    path = Path(dest).expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    conf['backups'] = {'dest': str(path), 'keep': keep, 'check_days': check_days}
    hub.save(hub.AGENT_CONFIG, conf)
    return [f'This computer will fetch new off-disk copies into {path} by itself (the receiver must be running), keep the newest {keep}'
            + (f' and re-check them every {check_days} days.' if check_days else '.'),
            'The hub sends copies here only if the owner picked this computer (portal: Settings, Data, Off-disk copies).']


def status(hub):
    conf = auto_settings(hub)
    if not conf:
        return ['Automatic fetching is off here (aihub.py backups auto --dest FOLDER turns it on).']
    dest = Path(conf['dest'])
    have = copies_in(dest) if dest.is_dir() else []
    ledger = load_ledger(dest) if dest.is_dir() else {'checked': 0, 'damaged': []}
    lines = [f"Fetching by itself into {dest}, keeping {conf['keep']}, re-checking every {conf['check_days']} days.",
             f"{len(have)} copies here" + (f', newest {have[-1].name}.' if have else '.')]
    if ledger['checked']:
        lines.append('Last re-check ' + time.strftime('%Y-%m-%d %H:%M', time.localtime(ledger['checked']))
                     + (': damaged ' + ', '.join(ledger['damaged']) if ledger['damaged'] else ': all matched.'))
    return lines


def main(hub, argv):
    p = argparse.ArgumentParser(prog='aihub.py backups', description='Off-disk copies of the hub: fetch the encrypted copies the hub keeps for this computer.')
    sub = p.add_subparsers(dest='cmd', required=True)
    pp = sub.add_parser('pull', help='download the copies waiting for this computer, check them and keep the newest N')
    pp.add_argument('--dest', required=True, help='the folder to keep the copies in (on another disk than the hub, ideally another place)')
    pp.add_argument('--keep', type=int, default=KEEP, help=f'how many copies to keep in the folder (default {KEEP})')
    pa = sub.add_parser('auto', help='have the receiver fetch new copies by itself (this computer\'s choice, kept in agent.json)')
    pa.add_argument('--dest', help='the folder to keep the copies in')
    pa.add_argument('--keep', type=int, default=KEEP, help=f'how many copies to keep (default {KEEP})')
    pa.add_argument('--check-days', type=int, default=CHECK_DAYS, help=f're-hash the kept copies every N days, 0 never (default {CHECK_DAYS})')
    pa.add_argument('--off', action='store_true', help='stop fetching by itself; the copies already here stay')
    sub.add_parser('status', help='what is set here and what is kept')
    pc = sub.add_parser('check', help='re-hash every kept copy now against the SHA-256 it arrived with, and tell the hub')
    pc.add_argument('--dest', help='the folder (default: the one set with backups auto)')
    args = p.parse_args(argv)
    if args.cmd == 'pull':
        try:
            lines = pull(hub, args.dest, args.keep)
        except ValueError as e:
            p.error(str(e))
    elif args.cmd == 'auto':
        if not args.off and not args.dest:
            p.error('give --dest FOLDER, or --off')
        try:
            lines = set_auto(hub, args.dest, args.keep, args.check_days, off=args.off)
        except ValueError as e:
            p.error(str(e))
    elif args.cmd == 'status':
        lines = status(hub)
    else:
        dest = args.dest or (auto_settings(hub) or {}).get('dest')
        if not dest:
            p.error('give --dest FOLDER (no folder is set with backups auto here)')
        checked, damaged = check(dest)
        report(hub, dest, checked=checked)
        lines = [f'Re-checked {checked} copies: ' + ('damaged ' + ', '.join(damaged) if damaged else 'all match what arrived.')]
    for line in lines:
        print(line)
