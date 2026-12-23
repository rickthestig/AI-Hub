"""Files that came with a task (client aihub-1.93.0, hub 1.241.0; hubstore/ask_files.py on the hub): fetched one by one once this computer has
taken the task, checked against the hub's SHA-256 and put in the folder `files` of the task's own folder. TASK.md names them. A name is used as
one plain file name and nothing else, so no file can land outside that folder; a name that is there already gets a number. A file that cannot be
fetched fails the task and says which one, so nobody gets an answer that left it out without a word."""
import base64
import contextlib
import hashlib
import json
import os
import re
from pathlib import Path

FOLDER = 'files'
NOTE = '.aihub-files.json'   # what this client put there: name -> SHA-256 (receiver_tidy.py: these are not the agent's work)
MOST = 40
RESERVED = re.compile(r'(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?')


def plain_name(name):
    """One file name that is safe here, whatever the hub sent."""
    name = re.split(r'[\\/]', str(name or ''))[-1]
    name = re.sub(r'[<>:"|?*]', '_', ''.join(c for c in name if c.isprintable())).strip().rstrip('. ')[:150]
    return name if name and name not in ('.', '..') and not RESERVED.fullmatch(name) else 'file'


def _free(dest, name, digest, known):
    """The name to write to: `name`, or `name (2)` when another file is there; '' when this very file is there already."""
    stem, dot, ext = name.rpartition('.')
    stem, ext = (stem, dot + ext) if dot and stem else (name, '')
    for n in range(1, 200):
        got = name if n == 1 else f'{stem} ({n}){ext}'
        if not os.path.lexists(dest / got):
            return got
        if known.get(got) == digest and not (dest / got).is_symlink():
            with contextlib.suppress(OSError):
                if hashlib.sha256((dest / got).read_bytes()).hexdigest() == digest:
                    return ''
    raise RuntimeError(f'Too many files named {name}')


def known(folder):
    try:
        got = json.loads((Path(folder) / NOTE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def fetch(hub, t, folder):
    """Put the files of a taken task in folder/files. Returns [(name there, size)] in order."""
    rows = [f for f in t.get('files') or [] if isinstance(f, dict)][:MOST]
    if not rows:
        return []
    folder = Path(folder)
    dest = folder / FOLDER
    if dest.is_symlink() or (dest.exists() and not dest.is_dir()):
        dest.unlink()   # what an earlier run left there must not lead anywhere else
    dest.mkdir(exist_ok=True)
    have, out = known(folder), []
    for f in rows:
        name, digest = plain_name(f.get('name')), str(f.get('sha256') or '')
        try:
            local = _free(dest, name, digest, have)
            if not local:
                out.append((next(k for k, v in have.items() if v == digest), f.get('size')))
                continue
            raw = base64.b64decode(hub.api('prompt_handoff_file', _timeout=120, handoff_id=t['id'], file_id=f.get('id'))['data'], validate=True)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise RuntimeError('it arrived damaged')
            tmp = dest / f'.aihub-{os.getpid()}.part'
            tmp.write_bytes(raw)
            os.replace(tmp, dest / local)
        except (OSError, RuntimeError, KeyError, TypeError, ValueError) as e:
            raise RuntimeError(f'Could not fetch the file {name} that came with it: {e}') from e
        have[local] = digest
        (folder / NOTE).write_text(json.dumps(have), encoding='utf-8')
        out.append((local, len(raw)))
    return out


def unchanged(folder):
    """Whether folder/files holds only what this client put there, as it came."""
    have, dest = known(folder), Path(folder) / FOLDER
    try:
        with os.scandir(dest) as entries:
            return bool(have) and all(e.is_file(follow_symlinks=False) and hashlib.sha256(Path(e.path).read_bytes()).hexdigest() == have.get(e.name) for e in entries)
    except OSError:
        return False


def size_text(n):
    n = n if isinstance(n, int) else 0
    return f'{n} bytes' if n < 1024 else f'{n / 1024:.0f} KB' if n < 1048576 else f'{n / 1048576:.1f} MB'


def lines(got, where=FOLDER):
    """What TASK.md says about them, or ''."""
    if not got:
        return ''
    return '\n'.join(['', '---', '', 'Files that came with this (read the ones you need; look at a picture with your tool for reading images):', '',
                      *(f'- {where}/{name} ({size_text(size)})' for name, size in got), ''])
