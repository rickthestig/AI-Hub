"""Mirror retained Hub checkpoints to a dedicated branch in a configured bare Git repository.

Each hub revision of the project becomes one commit, "Hub checkpoint N", on refs/heads/hub/PROJECT, pushed to the repository's origin. A run
picks up after the last revision already on that branch. Secrets and data files (keys, tokens, client config, databases, backups, ZIPs) are
never copied. Every file is checked against its SHA-256 before it is written.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import subprocess
import tempfile

# Path parts that are never mirrored, whatever folder they sit in.
PRIVATE_PARTS = {'.git', '.aihub', '.ssh', 'web-token', 'key.txt', 'client-config.json',
                 'credentials.json', 'config.json', 'backups', 'id_rsa', 'id_ed25519'}
PRIVATE_SUFFIXES = ('.zip', '.key', '.pem', '.db')
COMMIT_SUBJECT = re.compile(r'Hub checkpoint (\d+)')
BLOCK = 1024 * 1024


def is_private(name):
    """True for a path the mirror must leave out: absolute, with an empty, . or .. part, or naming a secret or data file."""
    if PurePosixPath(name).is_absolute():
        return True
    return any(_private_part(part) for part in name.lower().split('/'))


def _private_part(part):
    return (part in PRIVATE_PARTS or part in ('', '.', '..') or part.startswith('.env')
            or part.endswith(PRIVATE_SUFFIXES) or '.sqlite' in part)


class Repo:
    """git in the dedicated bare repository, as the hub's own author, never asking for a password."""

    def __init__(self, path):
        self.path = path
        self.env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_AUTHOR_NAME='AI Hub',
                        GIT_AUTHOR_EMAIL='hub@localhost', GIT_COMMITTER_NAME='AI Hub',
                        GIT_COMMITTER_EMAIL='hub@localhost')

    def __call__(self, *args, data=None, stdin=None):
        return subprocess.run(['git', *args], cwd=self.path, env=self.env, input=data, stdin=stdin,
                              stdout=subprocess.PIPE, check=True).stdout.strip()

    def text(self, *args):
        return self(*args).decode()


def _branch_start(git, branch):
    """The branch's last commit and the hub revision it holds, or ('', 0) for a new branch."""
    if not git('ls-remote', '--refs', 'origin', branch):
        return '', 0
    git('fetch', '--no-tags', 'origin', branch)
    parent = git.text('rev-parse', 'FETCH_HEAD')
    match = COMMIT_SUBJECT.fullmatch(git.text('show', '-s', '--format=%s', parent))
    if not match:
        raise ValueError('The destination branch already contains unrelated history')
    return parent, int(match[1])


def _content_rows(db, digest):
    """Where a file's bytes are stored: one row in blobs, or the parts of a completed big file in order."""
    rows = db.execute('SELECT rowid FROM blobs WHERE hash=?', (digest,)).fetchall()
    if rows:
        return 'blobs', rows
    rows = db.execute('SELECT p.rowid FROM big_parts p JOIN big_blobs b ON b.hash=p.hash '
                      'WHERE p.hash=? AND b.complete IS NOT NULL ORDER BY p.seq', (digest,)).fetchall()
    if not rows:
        raise ValueError('Stored content is missing')
    return 'big_parts', rows


def _write_object(db, git, digest):
    """Copy one stored file into the repository as a blob, checking its SHA-256 on the way. Returns the blob id."""
    table, rows = _content_rows(db, digest)
    check = hashlib.sha256()
    with tempfile.TemporaryFile() as file:
        for (rowid,) in rows:
            with db.blobopen(table, 'data', rowid, readonly=True) as source:
                while block := source.read(BLOCK):
                    check.update(block)
                    file.write(block)
        if check.hexdigest() != digest:
            raise ValueError('Stored content failed verification')
        file.seek(0)
        return git('hash-object', '-w', '--stdin', stdin=file).decode()


def _commit_revision(db, git, project, revision, parent):
    """Commit one hub revision on top of parent. Returns the new commit, or None when the revision is gone."""
    db.execute('BEGIN')
    try:
        row = db.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?', (project, revision)).fetchone()
        if row is None:
            return None
        git('read-tree', '--empty')
        for name, digest in json.loads(row[0]).items():
            if not is_private(name):
                git('update-index', '--add', '--cacheinfo', '100644', _write_object(db, git, digest), name)
    finally:
        db.rollback()   # a read-only snapshot: nothing to keep
    tree = git.text('write-tree')
    return git.text('commit-tree', tree, *(['-p', parent] if parent else []), '-m', f'Hub checkpoint {revision}')


def mirror(database, project, repository):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', project):
        raise ValueError('Invalid project ID')
    git = Repo(repository.resolve())
    if git('rev-parse', '--is-bare-repository') != b'true':
        raise ValueError('Supply a dedicated bare repository with a private origin')
    branch = 'refs/heads/hub/' + project
    parent, previous = _branch_start(git, branch)
    db = sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            git.env['GIT_INDEX_FILE'] = str(Path(tmp) / 'index')
            revisions = db.execute('SELECT revision FROM checkpoints WHERE project=? AND revision>? ORDER BY revision',
                                   (project, previous)).fetchall()
            for (revision,) in revisions:
                commit = _commit_revision(db, git, project, revision, parent)
                if commit is None:
                    continue
                parent = commit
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
