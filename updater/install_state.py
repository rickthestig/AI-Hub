"""What was installed last, kept beside the snapshots in backups/updates/:

- installed.json: where it came from (a release tag or a branch commit), its version, and every file the package carries
  with its SHA-256 as published ({path: sha256}, or null for a file whose original is not known);
- base/: an untouched copy of those files, the common ancestor for the next update's three-way merge.

With both, an update tells your own edits apart from the update's changes, keeps yours, and merges the two when they touch
the same file. A folder installed before this existed has neither: seed() takes the published checksums from
MANIFEST.sha256, and a file edited since then gets its original from the matching release on GitHub when there is one
(ArchiveSource.prepare); without it, a file both you and the update changed is left for you to decide."""
import json
import os
import shutil
from pathlib import Path

from . import package, snapshot

# Never part of a download: what a hub, its setup, an earlier update or this computer adds to the folder.
OWN_FILES = ('.env', 'update.json', 'web-token', 'KEY.txt', 'deploy/host/config.json', 'deploy/host/aihub-host.cmd')
OWN_FOLDERS = ('.git', '.aihub', '.venv', 'venv', 'backups', '__pycache__', 'node_modules')
OWN_ENDINGS = ('.pyc', '.zip', '.updating', '.sqlite3', '.sqlite3-wal', '.sqlite3-shm')
STATE = 'installed.json'
BASE = 'base'


def _home(root):
    return snapshot.home(root)


def load(root):
    """The record of the last install, or None when there is none yet."""
    path = _home(root) / STATE
    if not path.is_file():
        return None
    state = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(state, dict) or not isinstance(state.get('files'), dict):
        raise ValueError(f'{path} is damaged: delete it and the next update makes it again from MANIFEST.sha256')
    return state


def seed(root):
    """A record made from MANIFEST.sha256 for a folder installed before records were kept (files edited since then have
    no known original). Nothing is written: save() writes it once an update succeeds."""
    files = dict(package.read_manifest(root))
    if files:
        files[package.MANIFEST] = package.sha256_file(Path(root) / package.MANIFEST)
    return dict(kind='', ref='', commit='', version={}, files=files, seeded=True)


def missing_originals(root, state):
    """Files whose original bytes are not here (edited before records were kept): {path: sha256 of the original}."""
    return {name: digest for name, digest in state['files'].items() if digest and original(root, state, name) is None}


def add_originals(root, folder, wanted):
    """Copy into base/ the files of an unpacked package in `folder` that match `wanted` ({path: sha256}); returns how many."""
    found = 0
    for name, digest in wanted.items():
        path = Path(folder) / name
        if path.is_file() and package.sha256_file(path) == digest:
            dest = _home(root) / BASE / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            found += 1
    return found


def current(root, layout='package'):
    """The record of the last install, or one seeded from MANIFEST.sha256. The hub's source carries no such list (one in it is from an old
    package): its record is made by setup.py (begin), or from the release it came from (ArchiveSource.prepare)."""
    return load(root) or (seed(root) if layout == 'package' else dict(kind='', ref='', commit='', version={}, files={}, seeded=True))


def downloaded(root):
    """The files of a folder just unpacked from GitHub's source ZIP: {path: sha256}, without what is this computer's own."""
    root, found = Path(root), {}
    for folder, folders, names in os.walk(root):
        folders[:] = sorted(d for d in folders if d not in OWN_FOLDERS)
        for name in sorted(names):
            path = Path(folder) / name
            key = path.relative_to(root).as_posix()
            if key not in OWN_FILES and not key.endswith(OWN_ENDINGS) and not path.is_symlink():
                found[key] = package.sha256_file(path)
    return found


def begin(root, version):
    """Record a folder of the hub's source as it is now, at setup: what later updates compare with, so files nobody touched are not taken for
    your changes. Nothing happens in a Git clone (Git knows) or where a record exists already."""
    if (Path(root) / '.git').exists() or load(root):
        return False
    files = downloaded(root)
    save(root, package.Staged(root, files, version, '', files), dict(kind='', ref='', name=''))
    return True


def original(root, state, name):
    """The published bytes of `name` as last installed, or None when not known."""
    digest = state['files'].get(name)
    if not digest:
        return None
    for path in (_home(root) / BASE / name, Path(root) / name):  # a seeded record has no base copy: the file itself is original
        if path.is_file() and package.sha256_file(path) == digest:
            return path.read_bytes()
    return None


def save(root, staged, target):
    """Record `staged` as installed: copy its files to base/ (replacing the old copy in one step) and write installed.json."""
    home = _home(root)
    home.mkdir(parents=True, exist_ok=True)
    fresh = home / (BASE + '.new')
    shutil.rmtree(fresh, ignore_errors=True)
    for name in staged.files:
        (fresh / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staged.root / name, fresh / name)
    old = home / (BASE + '.old')
    shutil.rmtree(old, ignore_errors=True)
    if (home / BASE).exists():
        os.replace(home / BASE, old)
    os.replace(fresh, home / BASE)
    shutil.rmtree(old, ignore_errors=True)
    write(root, record(staged, target))


def record(staged, target):
    return dict(kind=target.get('kind', ''), ref=target.get('ref', ''), commit=target.get('commit') or '',
                name=target.get('name', ''), version=staged.version, files=dict(staged.files), seeded=False)


def write(root, state):
    home = _home(root)
    home.mkdir(parents=True, exist_ok=True)
    temp = home / (STATE + '.tmp')
    temp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding='utf-8')
    os.replace(temp, home / STATE)


def keep(root, snapdir):
    """Copy the record and base/ into a snapshot, so a rollback returns to them too."""
    home, dest = _home(root), Path(snapdir) / 'install-state'
    dest.mkdir(parents=True, exist_ok=True)
    if (home / STATE).is_file():
        shutil.copyfile(home / STATE, dest / STATE)
    if (home / BASE).is_dir():
        shutil.copytree(home / BASE, dest / BASE)


def bring_back(root, snapdir):
    """Put back the record and base/ a snapshot kept (or none, when the snapshot had none)."""
    home, kept = _home(root), Path(snapdir) / 'install-state'
    if not kept.is_dir():
        return
    (home / STATE).unlink(missing_ok=True)
    shutil.rmtree(home / BASE, ignore_errors=True)
    if (kept / STATE).is_file():
        shutil.copyfile(kept / STATE, home / STATE)
    if (kept / BASE).is_dir():
        shutil.copytree(kept / BASE, home / BASE)
