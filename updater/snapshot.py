"""Snapshots taken before an update, under backups/updates/: the package files (or Git commit), each built
image kept under a rollback tag, and every named volume as a .tgz taken while the stack is stopped."""
import contextlib
import json
import os
import re
import shutil
import time
from pathlib import Path

FOLDER = Path('backups', 'updates')


def home(root):
    return Path(root) / FOLDER


@contextlib.contextmanager
def locked(root):
    """Only one update or rollback at a time in one install folder."""
    home(root).mkdir(parents=True, exist_ok=True)
    lock = home(root) / 'update.lock'
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError(f'Another update is running (or one stopped hard): if none is running, delete {lock}') from None
    try:
        os.write(fd, f'{os.getpid()} {time.time():.0f}\n'.encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


def rollback_tag(image, label):
    slash = image.rfind('/')
    colon = image.rfind(':')
    repository = image[:colon] if colon > slash else image
    return f"{repository}:rollback-{re.sub(r'[^A-Za-z0-9_.-]', '-', label)[:100]}"


def take(root, stack, source, installed, staged, cfg):
    """Record everything needed to undo the update; leaves the stack stopped."""
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    snapdir = home(root) / f"{stamp}-{installed['version']}"
    snapdir.mkdir(parents=True)
    meta = dict(created=stamp, installed=installed, target=staged.version, source=source.kind,
                images={}, volumes=[], complete=False, used=False)
    try:
        _take(stack, source, staged, cfg, snapdir, meta, snapdir.name)
    except BaseException:
        for tag in meta['images'].values():
            stack.untag(tag)
        shutil.rmtree(snapdir, ignore_errors=True)
        raise
    return snapdir


def _take(stack, source, staged, cfg, snapdir, meta, label):
    source.save(snapdir, staged)
    for image in stack.images():
        if stack.exists('image', image):
            stack.tag(image, rollback_tag(image, label))
            meta['images'][image] = rollback_tag(image, label)
    _write(snapdir, meta)
    stack.stop()
    if cfg['backup_volumes']:
        if not meta['images'] and stack.needs_image:
            raise ValueError('No built image is present to back up the volumes with')
        tool = next(iter(meta['images'].values()), '')
        for volume in stack.volumes():
            if stack.exists('volume', volume):
                stack.save_volume(volume, tool, snapdir / 'volumes', volume + '.tgz')
                meta['volumes'].append(volume)
    meta['complete'] = True
    _write(snapdir, meta)


def restore(stack, source, snapdir):
    """Put the folder, images and volumes back as `snapdir` recorded them, then start the stack again."""
    meta = read(snapdir)
    stack.stop()
    source.restore(snapdir)
    for image, tag in meta['images'].items():
        stack.tag(tag, image)
    if meta['volumes']:
        tool = next(iter(meta['images'].values()), '')
        for volume in meta['volumes']:
            stack.load_volume(volume, tool, Path(snapdir) / 'volumes', volume + '.tgz')
    stack.up(build=not meta['images'])
    meta['used'] = True
    _write(snapdir, meta)
    return meta


def read(snapdir):
    return json.loads((Path(snapdir) / 'snapshot.json').read_text(encoding='utf-8'))


def listed(root, usable=True):
    """Complete snapshots, newest first; with usable=True only those not yet restored. Unreadable ones are skipped."""
    found = []
    for path in home(root).glob('*/snapshot.json'):
        try:
            meta = read(path.parent)
        except (OSError, ValueError):
            continue
        if meta.get('complete') and not (usable and meta.get('used')):
            found.append(path.parent)
    return sorted(found, key=lambda p: p.name, reverse=True)


def prune(root, stack, keep):
    """Keep the newest `keep` snapshots; remove older ones and their rollback image tags."""
    for snapdir in listed(root, usable=False)[keep:]:
        for tag in read(snapdir)['images'].values():
            stack.untag(tag)
        shutil.rmtree(snapdir)


def record(root, entry):
    """Add one line to backups/updates/history.jsonl."""
    home(root).mkdir(parents=True, exist_ok=True)
    with open(home(root) / 'history.jsonl', 'a', encoding='utf-8') as file:
        file.write(json.dumps(dict(entry, time=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))) + '\n')


def history(root):
    path = home(root) / 'history.jsonl'
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def _write(snapdir, meta):
    """Replace snapshot.json in one step, so a crash never leaves it half written."""
    temp = Path(snapdir) / 'snapshot.json.tmp'
    temp.write_text(json.dumps(meta, indent=1), encoding='utf-8')
    os.replace(temp, Path(snapdir) / 'snapshot.json')
