"""deploy/git_mirror.py: hub revisions become commits on hub/PROJECT in a bare repository's origin. test_hub.py runs these too (skipped where
git is not installed)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

from deploy.git_mirror import is_private, mirror

__all__ = ['MirrorTests', 'PrivatePathTests']


def _digest(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(shutil.which('git'), 'git is not installed')
class MirrorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.repo, self.origin = root / 'repo', root / 'origin'
        for path in (self.repo, self.origin):
            subprocess.run(['git', 'init', '--bare', '-q', path], check=True)
        subprocess.run(['git', '-C', self.repo, 'remote', 'add', 'origin', self.origin], check=True)
        self.database = root / 'fixture.sqlite'
        with sqlite3.connect(self.database) as db:
            db.executescript('''
                CREATE TABLE checkpoints(project, revision, manifest, PRIMARY KEY(project, revision));
                CREATE TABLE blobs(hash PRIMARY KEY, data);
                CREATE TABLE big_parts(hash, seq, data, PRIMARY KEY(hash, seq));
                CREATE TABLE big_blobs(hash PRIMARY KEY, complete);
            ''')   # the same keys as the hub's own tables (hubstore/db.py, hubstore/parts.py)
        db.close()

    def tearDown(self):
        self.tmp.cleanup()

    def store(self, revision, files, project='demo'):
        """Save one revision: files maps a path to its bytes (each kept as one blob)."""
        with sqlite3.connect(self.database) as db:
            for data in files.values():
                db.execute('INSERT OR IGNORE INTO blobs VALUES (?,?)', (_digest(data), data))
            db.execute('INSERT INTO checkpoints VALUES (?,?,?)',
                       (project, revision, json.dumps({name: _digest(data) for name, data in files.items()})))
        db.close()

    def show(self, spec):
        return subprocess.check_output(['git', '-C', self.origin, 'show', spec])

    def subjects(self):
        out = subprocess.check_output(['git', '-C', self.origin, 'log', '--format=%s', 'hub/demo'])
        return out.decode().split('\n')[:-1]

    def files(self, rev='hub/demo'):
        out = subprocess.check_output(['git', '-C', self.origin, 'ls-tree', '-r', '--name-only', rev])
        return sorted(out.decode().split())

    def test_mixed_blob_formats_in_a_bare_origin(self):
        small = _digest(b'small')
        large = _digest(b'firstsecond')
        with sqlite3.connect(self.database) as db:
            db.execute('INSERT INTO blobs VALUES (?,?)', (small, b'small'))
            db.execute('INSERT INTO big_blobs VALUES (?,1)', (large,))
            db.executemany('INSERT INTO big_parts VALUES (?,?,?)',
                           [(large, 1, b'second'), (large, 0, b'first')])
            db.execute('INSERT INTO checkpoints VALUES (?,?,?)',
                       ('demo', 1, json.dumps({'small': small, 'large': large})))
        db.close()
        mirror(self.database, 'demo', self.repo)
        for name, expected in [('small', b'small'), ('large', b'firstsecond')]:
            self.assertEqual(self.show('hub/demo:' + name), expected)

    def test_files_keep_their_own_folders_and_secrets_stay_out(self):
        self.store(1, {'server.py': b'print(1)\n', 'static/js/app.js': b'go()\n', 'docs/a.md': b'# a\n',
                       'web-token': b'x', 'client/KEY.txt': b'x', 'deploy/config.json': b'{}', '.env.local': b'x',
                       'backups/hub.zip': b'x', 'data/hub.sqlite3': b'x', 'certs/site.pem': b'x', '.git/config': b'x'})
        mirror(self.database, 'demo', self.repo)
        self.assertEqual(self.files(), ['docs/a.md', 'server.py', 'static/js/app.js'])
        self.assertEqual(self.show('hub/demo:static/js/app.js'), b'go()\n')

    def test_a_second_run_carries_on_from_the_last_mirrored_revision(self):
        self.store(1, {'a.txt': b'one'})
        self.store(2, {'a.txt': b'two', 'b.txt': b'bee'})
        mirror(self.database, 'demo', self.repo)
        self.assertEqual(self.subjects(), ['Hub checkpoint 2', 'Hub checkpoint 1'])
        self.store(3, {'b.txt': b'bee'})   # a.txt removed in revision 3
        mirror(self.database, 'demo', self.repo)
        self.assertEqual(self.subjects(), ['Hub checkpoint 3', 'Hub checkpoint 2', 'Hub checkpoint 1'])
        self.assertEqual(self.files(), ['b.txt'])
        self.assertEqual(self.show('hub/demo~1:a.txt'), b'two')
        mirror(self.database, 'demo', self.repo)   # nothing new: no new commit
        self.assertEqual(len(self.subjects()), 3)

    def test_a_branch_with_other_history_is_refused(self):
        self.store(1, {'a.txt': b'one'})
        mirror(self.database, 'demo', self.repo)
        tree = subprocess.check_output(['git', '-C', self.origin, 'rev-parse', 'hub/demo^{tree}']).decode().strip()
        other = subprocess.check_output(['git', '-C', self.origin, 'commit-tree', tree, '-m', 'Someone else'],
                                        env=dict(os.environ, GIT_AUTHOR_NAME='x', GIT_AUTHOR_EMAIL='x@x', GIT_COMMITTER_NAME='x',
                                                 GIT_COMMITTER_EMAIL='x@x')).decode().strip()
        subprocess.run(['git', '-C', self.origin, 'update-ref', 'refs/heads/hub/demo', other], check=True)
        self.store(2, {'a.txt': b'two'})
        with self.assertRaisesRegex(ValueError, 'unrelated history'):
            mirror(self.database, 'demo', self.repo)

    def test_bad_stored_content_and_bad_arguments_are_refused(self):
        with sqlite3.connect(self.database) as db:
            db.execute('INSERT INTO blobs VALUES (?,?)', (_digest(b'right'), b'wrong'))
            db.execute('INSERT INTO checkpoints VALUES (?,?,?)', ('demo', 1, json.dumps({'a.txt': _digest(b'right')})))
            db.execute('INSERT INTO checkpoints VALUES (?,?,?)', ('gone', 1, json.dumps({'a.txt': _digest(b'nowhere')})))
        db.close()
        with self.assertRaisesRegex(ValueError, 'failed verification'):
            mirror(self.database, 'demo', self.repo)
        with self.assertRaisesRegex(ValueError, 'missing'):
            mirror(self.database, 'gone', self.repo)
        with self.assertRaisesRegex(ValueError, 'Invalid project'):
            mirror(self.database, '../demo', self.repo)
        work = Path(self.tmp.name) / 'work'
        subprocess.run(['git', 'init', '-q', work], check=True)
        with self.assertRaisesRegex(ValueError, 'bare repository'):
            mirror(self.database, 'demo', work)


class PrivatePathTests(unittest.TestCase):
    def test_which_paths_are_left_out(self):
        for name in ('/etc/passwd', 'a//b', './a', 'a/../b', '.git/HEAD', 'x/.ssh/id_ed25519', 'web-token', 'Client/KEY.TXT',
                     'config.json', 'x/credentials.json', '.env', '.env.prod', 'backups/a.txt', 'a.zip', 'tls.key', 'tls.pem',
                     'hub.db', 'hub.sqlite3', 'x/.aihub/state'):
            self.assertTrue(is_private(name), name)
        for name in ('server.py', 'static/js/app.js', 'docs/config.md', 'client/aihub.py', 'environment.md', 'keys.md'):
            self.assertFalse(is_private(name), name)


if __name__ == '__main__':
    unittest.main()
