"""Local release checks use simulated Git output and never touch an actual repository."""
import contextlib
import io
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from release import preflight

__all__ = ['PreflightTests']


class PreflightTests(unittest.TestCase):
    def check(self, *options, branch='feature', default='trunk', dirty=False,
              files='README.md\0', failure=None):
        def run(cmd, **opts):
            self.assertEqual(cmd[:5], ['git', '--no-pager', '--no-optional-locks', '-c', 'core.fsmonitor=false'])
            self.assertEqual(opts['cwd'], Path('test checkout'))
            self.assertFalse(opts.get('shell'))
            self.assertEqual(opts['env']['GIT_ALLOW_PROTOCOL'], '')
            self.assertNotIn('GIT_DIR', opts['env'])
            args = tuple(cmd[5:])
            if failure:
                return subprocess.CompletedProcess(cmd, 128, b'', b'sensitive diagnostic')
            data = {
                ('rev-parse', '--short', '--verify', 'HEAD'): 'abc1234\n',
                ('symbolic-ref', '--quiet', 'HEAD'): 'refs/heads/'+branch+'\n' if branch else None,
                ('symbolic-ref', '--quiet', 'refs/remotes/origin/HEAD'):
                    'refs/remotes/origin/'+default+'\n' if default else None,
                ('status', '--porcelain=v1', '-z', '--untracked-files=normal'): '?? untracked\0' if dirty else '',
                ('tag', '--list', '--points-at', 'HEAD'): 'v1.0\n',
                ('tag', '--list'): 'v0.9\nv1.0\n',
                ('ls-files', '--full-name', '-z', '--', ':/'): files,
            }[args]
            return subprocess.CompletedProcess(cmd, int(data is None), (data or '').encode(), b'')

        output = io.StringIO()
        with patch.object(preflight.subprocess, 'run', side_effect=run), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = preflight.main(['test checkout', *options])
        return code, output.getvalue()

    def test_clean_checkout_and_local_tags(self):
        code, output = self.check('--tag', 'v1.1', default='', files='src/app.py\0.env.example\0')
        self.assertEqual(code, 0)
        for text in ('feature', 'abc1234', 'clean', 'v1.0', 'unused locally'):
            self.assertIn(text, output)
        self.assertNotIn('Warning', output)
        self.assertEqual(self.check('--tag', 'v0.9')[0], 1)

    def test_branch_warnings_are_advisory(self):
        for branch in ('main', 'master', 'trunk', 'release/stable'):
            code, output = self.check('--protected', 'release/stable', branch=branch)
            self.assertEqual(code, 0)
            self.assertIn('Warning', output)
        self.assertIn('Warning', self.check('--default-branch', 'feature')[1])

    def test_dirty_detached_and_failed_git(self):
        self.assertEqual(self.check(dirty=True)[0], 1)
        self.assertEqual(self.check(branch='')[0], 1)
        code, output = self.check(failure=True)
        self.assertEqual(code, 2)
        self.assertNotIn('sensitive diagnostic', output)

    def test_tracked_private_paths_block_even_with_clean_status(self):
        paths = ['keys/KEY.txt', 'web-token', '.aihub/state.json', 'client/config.json',
                 'client/agent.json', 'db.sqlite3-wal', 'client-config.json', 'server.pem', 'kit\ncopy.zip', '.env.production']
        code, output = self.check(files='\0'.join(paths + ['docs/guide.md', '']))
        self.assertEqual(code, 1)
        for path in paths:
            self.assertIn(ascii(path), output)
        self.assertNotIn('docs/guide.md', output)
