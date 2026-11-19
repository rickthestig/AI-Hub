"""Mirror retained Hub checkpoints to a dedicated branch in a configured bare Git repository."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import subprocess
import tempfile


def mirror(database, project, repository):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', project):
        raise ValueError('Invalid project ID')
    repository = repository.resolve()
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_AUTHOR_NAME='AI Hub',
               GIT_AUTHOR_EMAIL='hub@localhost', GIT_COMMITTER_NAME='AI Hub',
               GIT_COMMITTER_EMAIL='hub@localhost')

    def git(*args, data=None):
        return subprocess.run(['git', *args], cwd=repository, env=env, input=data,
                              stdout=subprocess.PIPE, check=True).stdout.strip()

    if git('rev-parse', '--is-bare-repository') != b'true':
        raise ValueError('Supply a dedicated bare repository with a private origin')
    branch = 'refs/heads/hub/' + project
    remote = git('ls-remote', '--refs', 'origin', branch)
    parent = ''
    previous = 0
    if remote:
        git('fetch', '--no-tags', 'origin', branch)
        parent = git('rev-parse', 'FETCH_HEAD').decode()
        match = re.fullmatch(r'Hub checkpoint (\d+)', git('show', '-s', '--format=%s', parent).decode())
        if not match:
            raise ValueError('The destination branch already contains unrelated history')
        previous = int(match[1])
    db = sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            env['GIT_INDEX_FILE'] = str(Path(tmp) / 'index')
            revisions = db.execute('SELECT revision FROM checkpoints WHERE project=? AND revision>? ORDER BY revision',
                                   (project, previous)).fetchall()
            for (revision,) in revisions:
                db.execute('BEGIN')
                row = db.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',
                                 (project, revision)).fetchone()
                if row is None:
                    db.rollback()
                    continue
                git('read-tree', '--empty')
                for name, digest in json.loads(row[0]).items():
                    path = PurePosixPath(name)
                    parts = name.lower().split('/')
                    private = {'.git', '.aihub', '.ssh', 'web-token', 'key.txt', 'client-config.json',
                               'credentials.json', 'config.json', 'backups', 'id_rsa', 'id_ed25519'}
                    if (path.is_absolute() or any(p in private or p in ('', '.', '..') or p.startswith('.env')
                        or p.endswith(('.zip', '.key', '.pem', '.db')) or '.sqlite' in p for p in parts)):
                        continue
                    rows = db.execute('SELECT rowid FROM blobs WHERE hash=?', (digest,)).fetchall()
                    table = 'blobs'
                    if not rows:
                        table = 'big_parts'
                        rows = db.execute('SELECT p.rowid FROM big_parts p JOIN big_blobs b ON b.hash=p.hash '
                                          'WHERE p.hash=? AND b.complete IS NOT NULL ORDER BY p.seq', (digest,)).fetchall()
                    if not rows:
                        raise ValueError('Stored content is missing')
                    check = hashlib.sha256()
                    with tempfile.TemporaryFile() as file:
                        for (rowid,) in rows:
                            with db.blobopen(table, 'data', rowid, readonly=True) as source:
                                while block := source.read(1024 * 1024):
                                    check.update(block)
                                    file.write(block)
                        if check.hexdigest() != digest:
                            raise ValueError('Stored content failed verification')
                        file.seek(0)
                        oid = subprocess.run(['git', 'hash-object', '-w', '--stdin'], cwd=repository, env=env,
                                             stdin=file, stdout=subprocess.PIPE, check=True).stdout.strip().decode()
                    git('update-index', '--add', '--cacheinfo', '100644', oid, name)
                db.commit()
                tree = git('write-tree').decode()
                args = ['commit-tree', tree]
                if parent:
                    args.extend(['-p', parent])
                parent = git(*args, '-m', f'Hub checkpoint {revision}').decode()
                git('push', 'origin', parent + ':' + branch)
    finally:
        db.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('project')
    parser.add_argument('repository', type=Path)
    args = parser.parse_args()
    mirror(args.database, args.project, args.repository)
