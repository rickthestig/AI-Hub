#!/usr/bin/env python3
"""Encrypt the deploy backups made before hub 1.102.0 (docs/encryption.md).

From 1.102.0 the home deploy script encrypts each new deploy backup's database with the hub's recovery key, inside the running hub's
container, so the key never leaves the hub. This script does the same once for the backups already kept: every <stamp>/hub.sqlite3 in the
backups folder becomes <stamp>/hub.sqlite3.aihb, checked to open to the same bytes before the plain copy is removed. A backup that cannot be
encrypted (encryption at rest off, a hub older than 1.102.0, no docker) is kept plain and named.

Run it on the computer that runs the hub, as the user that runs deploys:
  python3 deploy/encrypt_deploy_backups.py --backups /path/to/ai-hub-deploy-backups --dry-run
  python3 deploy/encrypt_deploy_backups.py --backups /path/to/ai-hub-deploy-backups

Open one later with: python3 deploy/restore_backup.py <stamp>/hub.sqlite3.aihb (it asks for the recovery key).
"""
import argparse, importlib.util, re, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
STAMP=re.compile(r'\d{8}-\d{6}-r\d+-[0-9a-f]{6}')   # the folders home-deploy.py names

def load_deploy():
    spec=importlib.util.spec_from_file_location('home_deploy',HERE/'home-deploy.py')
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

def plain_backups(root):
    """The plain databases in the backups folder, oldest first: only folders home-deploy.py named, never a link."""
    out=[]
    for d in sorted(root.iterdir(),key=lambda p:p.name):
        if not (STAMP.fullmatch(d.name) and d.is_dir() and not d.is_symlink()): continue
        db=d/'hub.sqlite3'
        if db.is_file() and not db.is_symlink(): out.append(db)
    return out

def main(argv=None):
    ap=argparse.ArgumentParser(description='Encrypt deploy backups made before hub 1.102.0 with the hub\'s recovery key.')
    ap.add_argument('--backups',required=True,help='the deploy backups folder (ai-hub-deploy-backups beside the deploy root)')
    ap.add_argument('--container',default='ai-hub-hub-1',help='the running hub container (default ai-hub-hub-1)')
    ap.add_argument('--dry-run',action='store_true',help='list what would be encrypted and change nothing')
    a=ap.parse_args(argv)
    root=Path(a.backups)
    if not root.is_dir(): print(f'No such folder: {root}',file=sys.stderr); return 2
    todo=plain_backups(root)
    if not todo: print('Nothing to encrypt: every deploy backup is already encrypted or there are none.'); return 0
    print(f'{len(todo)} plain deploy backup(s):'); [print('  '+str(p.parent.name)) for p in todo]
    if a.dry_run: return 0
    seal=load_deploy().seal_backup; kept=[]
    for db in todo:
        if seal(db,container=a.container).name!='hub.sqlite3.aihb': kept.append(db.parent.name)
    if kept:
        print(f'{len(kept)} kept plain: '+', '.join(kept)); return 1
    print(f'All {len(todo)} encrypted.'); return 0

if __name__=='__main__': sys.exit(main())
