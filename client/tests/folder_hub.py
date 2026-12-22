"""A small hub in memory and a disk that ignores case, for test_folder_sync.py. The hub follows hubstore/revisions.py: a save on a stale base is
refused, and so is a file list with two spellings of a name or a file that is also a folder."""
import builtins
import contextlib
import hashlib
import io
import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub  # noqa: E402
from aihubclient import sync_rules  # noqa: E402


def sha(data): return hashlib.sha256(data).hexdigest()


class Hub:
    def __init__(self): self.revs, self.blobs = [{}], {}

    def get(self, revision=None):
        n = len(self.revs) - 1 if revision is None else revision
        if not 0 <= n < len(self.revs): raise RuntimeError('Revision not found')
        return {'id': 'p', 'revision': len(self.revs) - 1, 'selected_revision': n, 'manifest': dict(self.revs[n]), 'checkpoint': {'summary': str(n)}}

    def save(self, files, deleted=(), base=None):
        if base is not None and base != len(self.revs) - 1: raise RuntimeError(f'Conflict: server revision is {len(self.revs) - 1}; pull and reconcile before saving')
        manifest = dict(self.revs[-1])
        for n in deleted: manifest.pop(n, None)
        for n, data in files.items(): self.blobs[sha(data)] = data; manifest[n] = sha(data)
        names = {n.casefold() for n in manifest}
        if len(names) != len(manifest): raise RuntimeError('Case-colliding file paths are not supported')
        if any('/'.join(n.split('/')[:i]) in names for n in names for i in range(1, n.count('/') + 1)): raise RuntimeError('A file cannot also be a directory')
        self.revs.append(manifest)
        return len(self.revs) - 1

    def files(self): return {n: self.blobs[h] for n, h in self.revs[-1].items()}

    # what the client calls
    def api_opt(self, op, optional, **kw):
        assert op == 'get_project', op
        return self.get(kw.get('revision'))

    def api(self, op, **kw):
        if op == 'project_rule': return {'no_file_limit': False}
        if op == 'file_history': return {'complete': True, 'versions': [{'hash': m.get(kw['path'], '')} for m in self.revs]}
        raise RuntimeError('Unknown operation: ' + op)

    def fetch_file(self, project, name, h, revision, dest, caps, part=None, basis=None): Path(dest).write_bytes(self.blobs[h])

    def send_checkpoint(self, root, record):
        files = {n: (root / n).read_bytes() for n in record['changed']}
        return {'revision': self.save(files, record['deleted'], record['meta']['base_revision'])}

    @contextlib.contextmanager
    def connected(self):
        with mock.patch.multiple(aihub, api=self.api, api_opt=self.api_opt, fetch_file=self.fetch_file, send_checkpoint=self.send_checkpoint, secrets_guard=lambda *a: None, log=lambda *a: None), mock.patch.object(sync_rules, 'ASK_AGAIN', 0), \
                contextlib.redirect_stdout(io.StringIO()) as out: yield out


@contextlib.contextmanager
def ignoring_case(top):
    """Under `top` the disk answers to a name in any case, as Windows and macOS do: every os call first finds how the name is spelled there."""
    top = str(top); real = {n: getattr(os, n) for n in ('stat', 'lstat', 'open', 'unlink', 'rename', 'replace', 'mkdir', 'rmdir', 'listdir', 'scandir', 'chmod', 'utime', 'access', 'listxattr') if hasattr(os, n)}
    opened = builtins.open

    def spelled(path):
        if isinstance(path, int) or path is None: return path
        text = os.fspath(path)
        if not isinstance(text, str) or not text.startswith(top + os.sep): return path
        at = top
        for part in text[len(top) + 1:].split(os.sep):
            if not part: continue
            try: here = real['listdir'](at)
            except OSError: here = []
            at = os.path.join(at, part if part in here else next((n for n in here if n.casefold() == part.casefold()), part))
        return at

    def one(name): return lambda path=None, *a, **k: real[name](spelled('.' if path is None else path), *a, **k)

    def moved(name):
        def call(src, dst, **k):
            src, to = spelled(src), spelled(dst)
            if name == 'rename' and to == src: to = os.path.join(os.path.dirname(to), os.path.basename(os.fspath(dst)))   # only the case changes
            real[name](src, to, **k)
        return call
    fakes = {n: moved(n) if n in ('rename', 'replace') else one(n) for n in real}
    fake_open = lambda file, *a, **k: opened(spelled(file), *a, **k)  # noqa: E731
    with mock.patch.multiple(os, **fakes), mock.patch.object(builtins, 'open', fake_open), mock.patch.object(io, 'open', fake_open): yield
