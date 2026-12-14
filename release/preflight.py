#!/usr/bin/env python3
"""Inspect a local Git checkout before release. No network or repository updates."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def git(root, *args):
    # Ignore inherited checkout overrides, avoid index refresh writes and prevent
    # partial clones from fetching missing objects during a local check.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='', GIT_TERMINAL_PROMPT='0')
    result = subprocess.run(
        ['git', '--no-pager', '--no-optional-locks', '-c', 'core.fsmonitor=false', *args],
        cwd=root, env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    if result.returncode == 1 and args[0] == 'symbolic-ref':
        return ''  # detached HEAD, or no cached origin/HEAD
    result.check_returncode()
    return result.stdout.decode('utf-8', 'surrogateescape')


# Load the pure rules without initializing a Hub database on the checkout machine.
import runpy
_git_private = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'hubstore/git_paths.py'))['private_path']


def private_path(path):
    parts = path.lower().split('/')
    if parts[-1] in {'.env.example', '.env.sample', '.env.template'}:
        return _git_private('/'.join(parts[:-1]+['template']))
    return (_git_private(path) or parts[-1].endswith(('.sqlite-wal','.sqlite-shm','.sqlite3-wal','.sqlite3-shm'))
            or (len(parts)>1 and parts[-2] in {'client','ai-hub','host'} and parts[-1] in {'agent.json','switch.json'}))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        'Exit 0 for no blockers, 1 for findings, 2 for inspection errors. '
        'Branch warnings are advisory. Remote policies and file contents are not checked.'))
    parser.add_argument('checkout', type=Path)
    parser.add_argument('--tag', help='Proposed release tag to check against local tags')
    parser.add_argument('--protected', action='append', default=[], metavar='BRANCH',
                        help='Additional protected branch name (repeatable)')
    parser.add_argument('--default-branch', help='Override the cached origin/HEAD branch')
    args = parser.parse_args(argv)
    root = args.checkout
    try:
        head = git(root, 'rev-parse', '--short', '--verify', 'HEAD').strip()
        branch = git(root, 'symbolic-ref', '--quiet', 'HEAD').strip().removeprefix('refs/heads/')
        default = args.default_branch or git(root, 'symbolic-ref', '--quiet', 'refs/remotes/origin/HEAD'
                                              ).strip().removeprefix('refs/remotes/origin/')
        dirty = bool(git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=normal'))
        tags = git(root, 'tag', '--list', '--points-at', 'HEAD').splitlines()
        present = args.tag and args.tag in git(root, 'tag', '--list').splitlines()
        paths = git(root, 'ls-files', '--full-name', '-z', '--', ':/').split('\0')
    except (OSError, subprocess.SubprocessError):
        print('Cannot inspect checkout. Check Git, repository permissions and an existing HEAD commit.',
              file=sys.stderr)
        return 2

    print('Branch:', ascii(branch) if branch else '(detached)')
    print('HEAD:', head)
    print('Working tree:', 'dirty' if dirty else 'clean')
    print('Local tags at HEAD:', ', '.join(map(ascii, tags)) or 'none')
    if args.tag:
        print('Proposed tag:', ascii(args.tag), 'already exists locally' if present else 'unused locally')
    if branch and branch in {'main', 'master', default, *args.protected}:
        print('Warning: default or protected branch. Confirm the required review and release policy.')
    flagged = sorted({path for path in paths if path and private_path(path)})
    for path in flagged:
        print('Review private or archived tracked path:', ascii(path))
    return int(bool(dirty or not branch or present or flagged))


if __name__ == '__main__':
    raise SystemExit(main())
