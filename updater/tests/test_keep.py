"""Whole updates that keep this folder's own changes, updates from pushed commits, and the timer pass that follows the
portal (fake GitHub, fake Docker, and a fake hub answering update_bridge.py)."""
import json
import os
import tempfile
import unittest
from pathlib import Path

import hashlib

from updater import auto_run, commands, config, flows, install_state, package, review, snapshot
from updater.tests import helpers

OLD = {'a.txt': 'line 1\nline 2\nline 3\n', 'tool.py': 'X = 1\nY = 2\nZ = 3\n', 'gone.txt': 'removed later\n',
       'steady.txt': 'never changes\n'}
NEW = {'a.txt': 'line 1\nline 2\nline 3 new\n', 'tool.py': 'X = 1\nY = 2\nZ = 30\n', 'added.txt': 'new file\n',
       'steady.txt': 'never changes\n'}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = helpers.make_package(self.tmp / 'install', '1.0.0', 10, OLD)
        self.state = self.tmp / 'docker.json'
        self.save_state(images={'hubtest:local': '1.0.0'}, running='1.0.0',
                        volumes={'hubtest_data': {'db.txt': 'original'}, 'hubtest_secrets': {}})
        os.environ['FAKE_DOCKER_STATE'] = str(self.state)
        self.github = helpers.FakeGitHub()
        self.addCleanup(self.github.close)
        self.cfg = helpers.settings(self.root, self.github.url)
        self.lines = []

    def save_state(self, **state):
        self.state.write_text(json.dumps(state))

    def docker(self):
        return json.loads(self.state.read_text())

    def publish(self, version='1.1.0', revision=12, files=NEW):
        folder = helpers.make_package(self.tmp / f'pub-{version}-{revision}', version, revision, files)
        self.github.publish_release(f'v{version}', helpers.zip_folder(folder, self.tmp / f'pub-{version}.zip'), folder)

    def push(self, sha, version, files):
        folder = helpers.make_package(self.tmp / f'push-{sha[:6]}', version, None, files)
        (folder / 'MANIFEST.sha256').write_text('0' * 64 + '  a.txt\n')  # a pushed commit's manifest may be stale
        self.github.publish_commit(sha, folder, self.tmp)

    def run_flow(self, name, **kw):
        return getattr(flows, name)(self.root, self.cfg, self.lines.append, sleep=lambda s: None, **kw)


    def record(self):
        """The install record an earlier update leaves behind."""
        installed = package.stage_checked(self.root, {'version': {'version': '1.0.0'}})
        install_state.save(self.root, installed, {'kind': 'release', 'ref': 'v1.0.0'})


class KeepChangesTests(Base):
    def setUp(self):
        super().setUp()
        self.record()

    def test_your_changes_and_added_files_survive_an_update(self):
        self.publish()
        (self.root / 'tool.py').write_text('X = 100\nY = 2\nZ = 3\n')  # you changed line 1, the update changes line 3
        (self.root / 'steady.txt').write_text('my own wording\n')
        (self.root / 'my_feature.py').write_text('print("added here")\n')
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'tool.py').read_text(), 'X = 100\nY = 2\nZ = 30\n')
        self.assertEqual((self.root / 'steady.txt').read_text(), 'my own wording\n')
        self.assertEqual((self.root / 'my_feature.py').read_text(), 'print("added here")\n')
        self.assertEqual((self.root / 'a.txt').read_text(), 'line 1\nline 2\nline 3 new\n')
        self.assertFalse((self.root / 'gone.txt').exists())
        state = install_state.load(self.root)
        self.assertEqual((state['ref'], state['seeded']), ('v1.1.0', False))
        self.assertEqual((snapshot.home(self.root) / 'base' / 'tool.py').read_text(), 'X = 1\nY = 2\nZ = 30\n')
        self.assertTrue(any('kept' in line for line in self.lines))

    def test_the_next_update_merges_from_the_last_one(self):
        self.publish()
        self.run_flow('apply')
        (self.root / 'tool.py').write_text('X = 1\nY = 2\nZ = 30\nmine = True\n')
        self.publish('1.2.0', 13, dict(NEW, **{'tool.py': 'X = 2\nY = 2\nZ = 30\n'}))
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'tool.py').read_text(), 'X = 2\nY = 2\nZ = 30\nmine = True\n')

    def test_a_conflict_stops_before_anything_changes_and_resolve_answers_it(self):
        self.publish()
        (self.root / 'a.txt').write_text('line 1\nline 2\nline 3 mine\n')
        self.assertEqual(self.run_flow('apply'), flows.CONFLICTS)
        self.assertEqual((self.root / 'a.txt').read_text(), 'line 1\nline 2\nline 3 mine\n')
        self.assertTrue((self.root / 'gone.txt').exists())
        self.assertEqual(self.docker()['running'], '1.0.0')
        stopped = review.read(self.root)
        self.assertEqual([c['path'] for c in stopped['conflicts']], ['a.txt'])
        merged = snapshot.home(self.root) / 'review' / 'files' / 'a.txt.merged'
        self.assertIn('<<<<<<< yours', merged.read_text())
        self.assertEqual(commands.conflicts(self.root, self.cfg, self.lines.append), flows.CONFLICTS)
        with self.assertRaisesRegex(ValueError, 'conflict markers'):
            commands.resolve(self.root, self.cfg, 'a.txt', 'merged', self.lines.append)
        merged.write_text('line 1\nline 2\nline 3 mine and new\n')
        commands.resolve(self.root, self.cfg, 'a.txt', 'merged', self.lines.append)
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'a.txt').read_text(), 'line 1\nline 2\nline 3 mine and new\n')
        self.assertIsNone(review.read(self.root))

    def test_prefer_settles_every_conflict(self):
        self.publish()
        (self.root / 'a.txt').write_text('line 1\nline 2\nline 3 mine\n')
        self.assertEqual(self.run_flow('apply', prefer='mine'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'a.txt').read_text(), 'line 1\nline 2\nline 3 mine\n')
        self.assertTrue((self.root / 'added.txt').exists())

    def test_an_answer_stops_applying_when_your_file_changes_again(self):
        self.publish()
        (self.root / 'a.txt').write_text('mine 1\n')
        self.run_flow('apply')
        commands.resolve(self.root, self.cfg, 'a.txt', 'mine', self.lines.append)
        (self.root / 'a.txt').write_text('mine 2\n')
        self.assertEqual(self.run_flow('apply'), flows.CONFLICTS)

    def test_rollback_returns_the_install_record_too(self):
        self.publish()
        self.run_flow('apply')
        self.publish('1.2.0', 13, dict(NEW, **{'a.txt': 'newer\n'}))
        self.save_state(**dict(self.docker(), fail_up_version='1.2.0'))
        self.assertEqual(self.run_flow('apply'), flows.FAILED)
        self.assertEqual(install_state.load(self.root)['ref'], 'v1.1.0')
        self.assertEqual((snapshot.home(self.root) / 'base' / 'a.txt').read_text(), NEW['a.txt'])
        self.assertFalse((self.root / 'newer').exists())


class FirstUpdateTests(Base):
    """A folder installed before updates kept records: its originals come from the release it was installed from."""
    def publish_installed_release(self):
        folder = self.tmp / 'v1.0.0'
        helpers.make_package(folder, '1.0.0', 10, OLD)
        body = helpers.zip_folder(folder, self.tmp / 'v1.0.0.zip')
        url = self.github.url
        self.github.json('/repos/o/r/releases?per_page=100', [
            {'tag_name': 'v1.1.0', 'assets': []},
            {'tag_name': 'v1.0.0', 'assets': [{'name': 'ai-workspace-hub-test.zip', 'url': f'{url}/repos/o/r/releases/assets/11'},
                                              {'name': 'ai-workspace-hub-test.zip.sha256', 'url': f'{url}/repos/o/r/releases/assets/12'}]}])
        self.github.raw('/repos/o/r/releases/assets/11', body)
        self.github.raw('/repos/o/r/releases/assets/12', hashlib.sha256(body).hexdigest() + '  ai-workspace-hub-test.zip\n')
        self.github.publish_files('v1.0.0', folder)

    def test_both_changed_files_merge_with_the_original_from_github(self):
        self.publish()
        self.publish_installed_release()
        (self.root / 'tool.py').write_text('X = 100\nY = 2\nZ = 3\n')
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'tool.py').read_text(), 'X = 100\nY = 2\nZ = 30\n')

    def test_without_that_release_they_are_asked_about(self):
        self.publish()
        (self.root / 'tool.py').write_text('X = 100\nY = 2\nZ = 3\n')
        (self.root / 'steady.txt').write_text('mine\n')
        self.assertEqual(self.run_flow('apply'), flows.CONFLICTS)
        self.assertEqual([(c['path'], c['reason']) for c in review.read(self.root)['conflicts']], [('tool.py', 'no-base')])


class PushTests(Base):
    def setUp(self):
        super().setUp()
        self.cfg.update(source='branch')

    def test_a_pushed_commit_with_the_same_version_is_an_update(self):
        self.push('a' * 40, '1.0.0', dict(OLD, **{'a.txt': 'line 1\nline 2\nfixed\n'}))
        self.assertEqual(self.run_flow('check'), flows.AVAILABLE)
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'a.txt').read_text(), 'line 1\nline 2\nfixed\n')
        self.assertEqual(install_state.load(self.root)['commit'], 'a' * 40)
        self.assertEqual(self.run_flow('check'), flows.UP_TO_DATE)
        self.push('b' * 40, '1.0.0', dict(OLD, **{'a.txt': 'line 1\nline 2\nfixed again\n'}))
        self.github.compare('a' * 40, 'b' * 40, 'ahead')
        self.assertEqual(self.run_flow('check'), flows.AVAILABLE)
        self.github.compare('a' * 40, 'b' * 40, 'behind')
        self.assertEqual(self.run_flow('check'), flows.UP_TO_DATE)

    def test_an_unchanged_branch_is_up_to_date_on_first_check(self):
        folder = self.tmp / 'same'
        helpers.make_package(folder, '1.0.0', 10, OLD)
        self.github.publish_commit('c' * 40, folder, self.tmp)
        self.assertEqual(self.run_flow('check'), flows.UP_TO_DATE)

    def test_a_download_that_does_not_match_the_commit_is_refused(self):
        self.push('a' * 40, '1.0.0', dict(OLD, **{'a.txt': 'line 1\nline 2\nfixed\n'}))
        self.github.publish_tree('a' * 40, helpers.make_package(self.tmp / 'other', '1.0.0', None, OLD))
        with self.assertRaisesRegex(ValueError, 'does not match commit'):
            self.run_flow('apply')
        self.assertEqual((self.root / 'a.txt').read_text(), OLD['a.txt'])

    def test_configure_sets_the_branch(self):
        commands.configure(self.root, self.cfg, {'source': 'branch', 'branch': 'stable'}, self.lines.append)
        cfg = config.load(self.root)
        self.assertEqual((cfg['source'], cfg['branch']), ('branch', 'stable'))
        with self.assertRaisesRegex(ValueError, 'repo must look like'):
            commands.configure(self.root, cfg, {'repo': 'not a repo'}, self.lines.append)


class TimerTests(Base):
    def hub(self, **answer):
        state = self.docker()
        state['hub'] = dict(dict(settings={'check_hours': 6}, mode='single', check_now=False, approved=None), **answer)
        self.save_state(**state)

    def auto(self):
        return auto_run.auto(self.root, self.cfg, self.lines.append, sleep=lambda s: None)

    def calls(self, verb='report'):
        return [payload for name, payload in self.docker().get('hub_calls', []) if name == verb]

    def test_a_check_is_reported_and_nothing_installs_without_a_yes(self):
        self.publish()
        self.hub(check_now=True)
        self.assertEqual(self.auto(), flows.AVAILABLE)
        report = self.calls()[-1]
        self.assertEqual((report['event'], report['available'], report['target']['key']), ('checked', True, 'release:v1.1.0'))
        self.assertEqual(report['source']['repo'], 'o/r')
        self.assertEqual(self.docker()['running'], '1.0.0')
        self.assertEqual(self.auto(), flows.UP_TO_DATE)  # checked just now: nothing is due

    def test_an_approved_update_installs_and_reports_back(self):
        self.publish()
        self.hub(approved={'id': 'r1', 'target': 'release:v1.1.0'})
        self.assertEqual(self.auto(), flows.UP_TO_DATE)
        self.assertEqual(self.docker()['running'], '1.1.0')
        events = [(c['event'], c.get('request')) for c in self.calls()]
        self.assertIn(('installing', 'r1'), events)
        self.assertEqual(events[-1], ('installed', 'r1'))

    def test_an_approval_for_something_else_is_not_used(self):
        self.publish()
        self.hub(approved={'id': 'r1', 'target': 'release:v1.0.5'})
        self.assertEqual(self.auto(), flows.AVAILABLE)
        self.assertEqual(self.docker()['running'], '1.0.0')

    def test_the_answer_to_a_check_can_approve_it(self):
        self.publish()
        self.hub(check_now=True)
        state = self.docker()
        state['hub_after_check'] = {'approved': {'id': 'auto', 'target': 'release:v1.1.0'}}
        self.save_state(**state)
        self.assertEqual(self.auto(), flows.UP_TO_DATE)
        self.assertEqual(self.docker()['running'], '1.1.0')

    def test_conflicts_go_to_the_hub_and_its_choices_settle_them(self):
        self.publish()
        (self.root / 'a.txt').write_text('mine\n')
        self.hub(approved={'id': 'r1', 'target': 'release:v1.1.0'})
        self.assertEqual(self.auto(), flows.CONFLICTS)
        report = self.calls()[-1]
        self.assertEqual((report['event'], [c['path'] for c in report['conflicts']]), ('conflicts', ['a.txt']))
        self.hub(approved={'id': 'r1', 'target': 'release:v1.1.0', 'choices': {'a.txt': 'mine'}})
        self.assertEqual(self.auto(), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'a.txt').read_text(), 'mine\n')

    def test_the_install_window_is_kept(self):
        now = __import__('time').localtime()
        self.publish()
        self.hub(approved={'id': 'r1', 'target': 'release:v1.1.0'},
                 settings={'check_hours': 6, 'window_start': (now.tm_hour + 2) % 24, 'window_end': (now.tm_hour + 3) % 24})
        self.assertEqual(self.auto(), flows.AVAILABLE)
        self.assertEqual(self.docker()['running'], '1.0.0')
        self.assertTrue(auto_run.in_window({'window_start': 22, 'window_end': 4}, now=type('t', (), {'tm_hour': 1})()))
        self.assertFalse(auto_run.in_window({'window_start': 22, 'window_end': 4}, now=type('t', (), {'tm_hour': 12})()))

    def test_without_the_hub_only_auto_install_installs(self):
        self.publish()
        self.assertEqual(self.auto(), flows.AVAILABLE)  # no update_bridge.py in this hub
        self.cfg['auto_install'] = True
        (snapshot.home(self.root) / 'auto.json').unlink()
        self.assertEqual(self.auto(), flows.UP_TO_DATE)
        self.assertEqual(self.docker()['running'], '1.1.0')


if __name__ == '__main__':
    unittest.main()
