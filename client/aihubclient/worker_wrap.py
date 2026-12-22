"""Move to review for a Docker OpenCode worker (client aihub-1.65.0, hub 1.134.0; task_live.py, wrap).

A worker writes its whole change to out/hub-changes.patch when it finishes. When a person moves its task to review early, the agent is stopped
before it gets there, but its edits are already in the checkout it was working in. checkout_patch turns that checkout into the same kind of
patch: each text file it changed, added or removed against the revision it started from (the originals come from the hub, checked against
their hashes), as one unified diff that hub_patch.split takes. Build output and tool folders are left out, and so are binary files, empty new
files and anything past the size limits; what was left out is listed so the reviewer knows."""
import difflib
import re
import tempfile
from pathlib import Path

MAX_BYTES = 2_000_000   # the same limit as a worker's own patch (project_worker._result)
MAX_FILES = 500
FILE_BYTES = 1_000_000
SKIP_DIRS = {'.git', '__pycache__', 'node_modules', '.pytest_cache', '.venv', 'venv', '.mypy_cache', '.ruff_cache', '.tox', 'dist', 'build',
             '.next', '.cache'}
SKIP_SUFFIXES = ('.pyc', '.pyo')


def _text(data):
    if b'\0' in data[:8192] or len(data) > FILE_BYTES:
        return None
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return None


def _skipped(rel):
    parts = rel.split('/')
    return any(p in SKIP_DIRS for p in parts[:-1]) or rel.endswith(SKIP_SUFFIXES)


def _lines(text):
    out = re.findall(r'[^\n]*\n|[^\n]+$', text)   # only \n ends a line, as in hub_patch
    if out and not out[-1].endswith('\n'):
        out[-1] += '\n\\ No newline at end of file\n'
    return out


def _diff(old, new, path):
    """One file's unified diff (a/ and b/ headers; /dev/null for a new or removed file), or '' when nothing changed."""
    a = _lines(old) if old is not None else []
    b = _lines(new) if new is not None else []
    if a == b:
        # aihub-1.80.0 (hub 1.154.0): an empty file removed or added has no lines to diff, so git's header says it, and hub_patch reads it
        # back as a delete (or an empty new file); before, a removed empty file was left out and stayed on the hub
        if old is not None and new is None:
            return 'diff --git a/' + path + ' b/' + path + '\ndeleted file mode 100644\n'
        if old is None and new is not None:
            return 'diff --git a/' + path + ' b/' + path + '\nnew file mode 100644\n'
        return ''
    body = ''.join(difflib.unified_diff(a, b, 'a/' + path if old is not None else '/dev/null', 'b/' + path if new is not None else '/dev/null', n=3))
    return ('diff --git a/' + path + ' b/' + path + '\n' + body) if body else ''


def checkout_patch(hub, project, revision, files, source):
    """(patch text, lines on what was left out) for the checkout at source against files ({path: sha256} at revision)."""
    source = Path(source)
    now = {}
    for p in sorted(source.rglob('*')):
        if p.is_symlink() or not p.is_file():
            continue
        rel = p.relative_to(source).as_posix()
        if rel in files or not _skipped(rel):   # a project's own file is always looked at, even in a folder like build/
            now[rel] = p
    changed = sorted(n for n, p in now.items() if n not in files or hub.sha256_file(p) != files[n])
    removed = sorted(n for n in files if n not in now)
    parts, left, size = [], [], 0
    with tempfile.TemporaryDirectory() as tmp:
        for name in changed + removed:
            if len(parts) >= MAX_FILES:
                left.append(name + ' (over ' + str(MAX_FILES) + ' files)')
                continue
            old = None
            if name in files:
                dest = Path(tmp) / 'orig'
                try:
                    hub.fetch_file(project, name, files[name], revision, dest, {'blob': True})
                    if hub.sha256_file(dest) != files[name]:
                        raise RuntimeError('hash')
                    old = _text(dest.read_bytes())
                finally:
                    dest.unlink(missing_ok=True)
                if old is None:
                    left.append(name + ' (binary or too big)')
                    continue
            new = None
            if name in now:
                new = _text(now[name].read_bytes())
                if new is None:
                    left.append(name + ' (binary or too big)')
                    continue
                if old is None and new == '':
                    left.append(name + ' (an empty new file)')
                    continue
            piece = _diff(old, new, name)
            if not piece:
                continue
            if size + len(piece.encode()) > MAX_BYTES:
                left.append(name + ' (the patch would pass ' + str(MAX_BYTES) + ' bytes)')
                continue
            parts.append(piece)
            size += len(piece.encode())
    return ''.join(parts), left
