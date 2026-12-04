"""An install that is a Git clone: the update fast-forwards to the published commit; rollback checks out the old one."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from updater import flows
from updater.tests import helpers

ENV = dict(GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@localhost', GIT_COMMITTER_NAME='t',
           GIT_COMMITTER_EMAIL='t@localhost', GIT_CONFIG_NOSYSTEM='1')


def git(folder, *args):
    return subprocess.run(['git', '-C', str(folder), *args], check=True, capture_output=True, text=True,
                          env=dict(os.environ, **ENV)).stdout.strip()


@unittest.skipUnless(shutil.which('git'), 'git is not installed')
class GitInstallTests(unittest.TestCase):
    def setUp(self):
        os.environ.update(ENV)
        self.tmp = Path(tempfile.mkdtemp())
        self.remote = self.tmp / 'remote' / 'o' / 'r.git'
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(self.remote)], check=True)
        self.author = self.tmp / 'author'
        subprocess.run(['git', 'clone', '-q', str(self.remote), str(self.author)], check=True, capture_output=True)
        git(self.author, 'checkout', '-q', '-b', 'main')
        self.commit('1.0.0', 10, {'a.txt': 'old a\n'})
        self.root = self.tmp / 'install'
        subprocess.run(['git', 'clone', '-q', str(self.remote), str(self.root)], check=True, capture_output=True)
        self.old = git(self.root, 'rev-parse', 'HEAD')
        self.state = self.tmp / 'docker.json'
        self.state.write_text(json.dumps({'images': {'hubtest:local': '1.0.0'}, 'running': '1.0.0', 'migrate': True,
                                          'volumes': {'hubtest_data': {'db.txt': 'original'}, 'hubtest_secrets': {}}}))
        os.environ['FAKE_DOCKER_STATE'] = str(self.state)
        self.github = helpers.FakeGitHub()
        self.addCleanup(self.github.close)
        self.cfg = helpers.settings(self.root, self.github.url)

    def commit(self, version, revision, files):
        for old in self.author.glob('*'):
            if old.is_file():
                old.unlink()
        helpers.make_package(self.author, version, revision, files)
        git(self.author, 'add', '-A')
        git(self.author, 'commit', '-q', '-m', version)
        git(self.author, 'push', '-q', 'origin', 'main')
        return git(self.author, 'rev-parse', 'HEAD')

    def publish(self, version, revision, files):
        sha = self.commit(version, revision, files)
        self.github.json('/repos/o/r', {'default_branch': 'main'})
        self.github.json('/repos/o/r/commits/main', {'sha': sha})
        self.github.publish_files(sha, self.author)
        return sha

    def run_flow(self, name, **kw):
        return getattr(flows, name)(self.root, self.cfg, lambda line: None, sleep=lambda s: None, **kw)

    def test_update_fast_forwards_and_rollback_returns(self):
        sha = self.publish('1.1.0', 12, {'a.txt': 'new a\n'})
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual(git(self.root, 'rev-parse', 'HEAD'), sha)
        self.assertEqual(git(self.root, 'symbolic-ref', '--short', 'HEAD'), 'main')
        self.assertEqual((self.root / 'a.txt').read_text(), 'new a\n')
        self.assertEqual(self.run_flow('rollback'), flows.UP_TO_DATE)
        self.assertEqual(git(self.root, 'rev-parse', 'HEAD'), self.old)
        self.assertEqual(json.loads(self.state.read_text())['volumes']['hubtest_data'], {'db.txt': 'original'})

    def test_failed_update_returns_to_the_old_commit(self):
        self.publish('1.1.0', 12, {'a.txt': 'new a\n'})
        state = json.loads(self.state.read_text())
        self.state.write_text(json.dumps(dict(state, fail_up_version='1.1.0')))
        self.assertEqual(self.run_flow('apply'), flows.FAILED)
        self.assertEqual(git(self.root, 'rev-parse', 'HEAD'), self.old)
        self.assertEqual((self.root / 'a.txt').read_text(), 'old a\n')

    def test_uncommitted_edits_stop_the_update(self):
        self.publish('1.1.0', 12, {'a.txt': 'new a\n'})
        (self.root / 'a.txt').write_text('mine\n')
        with self.assertRaisesRegex(ValueError, 'uncommitted edits'):
            self.run_flow('apply')
        self.assertEqual(git(self.root, 'rev-parse', 'HEAD'), self.old)

    def local_commit(self, name, text):
        (self.root / name).write_text(text)
        git(self.root, 'add', name)
        git(self.root, 'commit', '-q', '-m', 'my change')
        return git(self.root, 'rev-parse', 'HEAD')

    def test_your_own_commits_are_merged_not_dropped(self):
        mine = self.local_commit('my_feature.py', 'print("mine")\n')
        sha = self.publish('1.1.0', 12, {'a.txt': 'new a\n'})
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'a.txt').read_text(), 'new a\n')
        self.assertEqual((self.root / 'my_feature.py').read_text(), 'print("mine")\n')
        for commit in (mine, sha):
            git(self.root, 'merge-base', '--is-ancestor', commit, 'HEAD')
        self.assertEqual(self.run_flow('rollback'), flows.UP_TO_DATE)
        self.assertEqual(git(self.root, 'rev-parse', 'HEAD'), mine)

    def test_a_commit_that_clashes_stops_before_anything_changes(self):
        mine = self.local_commit('a.txt', 'my a\n')
        self.publish('1.1.0', 12, {'a.txt': 'new a\n'})
        self.assertEqual(self.run_flow('apply'), flows.CONFLICTS)
        self.assertEqual(git(self.root, 'rev-parse', 'HEAD'), mine)
        self.assertEqual(git(self.root, 'status', '--porcelain', '--untracked-files=no'), '')
        self.assertEqual(json.loads(self.state.read_text())['running'], '1.0.0')
        self.assertEqual(self.run_flow('apply', prefer='mine'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'a.txt').read_text(), 'my a\n')
        self.assertIn("VERSION='1.1.0'", (self.root / 'server.py').read_text())

    def test_a_checkout_that_already_holds_the_commit_is_up_to_date(self):
        sha = self.publish('1.1.0', 12, {'a.txt': 'new a\n'})
        git(self.root, 'pull', '-q', 'origin', 'main')
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual(git(self.root, 'rev-parse', 'HEAD'), sha)
        self.assertNotIn('compose stop', ' | '.join(json.loads(self.state.read_text()).get('calls', [])))

    def test_a_checkout_of_another_repository_is_refused(self):
        self.publish('1.1.0', 12, {'a.txt': 'new a\n'})
        git(self.root, 'remote', 'set-url', 'origin', str(self.tmp / 'elsewhere.git'))
        with self.assertRaisesRegex(ValueError, 'origin is not o/r'):
            self.run_flow('apply')


if __name__ == '__main__':
    unittest.main()
