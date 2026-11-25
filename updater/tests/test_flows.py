"""check / apply / rollback against a fake GitHub and a fake Docker: what changes, what is kept, what is undone."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from updater import flows, snapshot
from updater.tests import helpers

OLD = {'a.txt': 'old a\n', 'old_only.txt': 'removed by 1.1.0\n', 'client/aihub.py': "CLIENT='aihub-1.0'\n"}
NEW = {'a.txt': 'new a\n', 'new_only.txt': 'added by 1.1.0\n', 'client/aihub.py': "CLIENT='aihub-1.1'\n"}


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = helpers.make_package(self.tmp / 'install', '1.0.0', 10, OLD)
        (self.root / '.env').write_text('AI_HUB_PORT=9999\n')
        self.state = self.tmp / 'docker.json'
        self.save_state(images={'hubtest:local': '1.0.0', 'nginx:stable-alpine': 'n'}, running='1.0.0', migrate=True,
                        volumes={'hubtest_data': {'db.txt': 'original'}, 'hubtest_secrets': {'token': 't'}})
        os.environ['FAKE_DOCKER_STATE'] = str(self.state)
        self.github = helpers.FakeGitHub()
        self.addCleanup(self.github.close)
        self.cfg = helpers.settings(self.root, self.github.url)
        self.lines = []

    def save_state(self, **state):
        self.state.write_text(json.dumps(state))

    def docker(self):
        return json.loads(self.state.read_text())

    def publish(self, version='1.1.0', revision=12, files=NEW, checksum=None, tamper=False):
        folder = helpers.make_package(self.tmp / f'pub-{version}-{revision}', version, revision, files)
        if tamper:
            (folder / 'a.txt').write_text('changed after the manifest\n')
        archive = helpers.zip_folder(folder, self.tmp / f'pub-{version}.zip')
        self.github.publish_release(f'v{version}', archive, folder, checksum)

    def run_flow(self, name):
        return getattr(flows, name)(self.root, self.cfg, self.lines.append, sleep=lambda s: None)

    def assert_old_install(self):
        self.assertEqual((self.root / 'a.txt').read_text(), 'old a\n')
        self.assertTrue((self.root / 'old_only.txt').exists())
        self.assertFalse((self.root / 'new_only.txt').exists())
        self.assertIn("VERSION='1.0.0'", (self.root / 'server.py').read_text())

    def test_check_reports_a_newer_release(self):
        self.publish()
        self.assertEqual(self.run_flow('check'), flows.AVAILABLE)
        self.publish('1.0.0', 10, OLD)
        self.assertEqual(self.run_flow('check'), flows.UP_TO_DATE)

    def test_same_version_newer_revision_counts_as_newer(self):
        self.publish('1.0.0', 11, NEW)
        self.assertEqual(self.run_flow('check'), flows.AVAILABLE)

    def test_apply_installs_and_keeps_user_files(self):
        self.publish()
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'a.txt').read_text(), 'new a\n')
        self.assertTrue((self.root / 'new_only.txt').exists())
        self.assertFalse((self.root / 'old_only.txt').exists())
        self.assertEqual((self.root / '.env').read_text(), 'AI_HUB_PORT=9999\n')
        state = self.docker()
        self.assertEqual(state['running'], '1.1.0')
        self.assertTrue(any(k.startswith('hubtest:rollback-') and v == '1.0.0' for k, v in state['images'].items()))
        [snapdir] = snapshot.listed(self.root)
        self.assertTrue((snapdir / 'volumes' / 'hubtest_data.tgz').is_file())
        self.assertEqual(snapshot.history(self.root)[-1]['result'], 'updated')
        self.assertEqual(self.run_flow('check'), flows.UP_TO_DATE)

    def test_a_wrong_published_checksum_changes_nothing(self):
        self.publish(checksum='0' * 64)
        with self.assertRaisesRegex(ValueError, 'published SHA-256'):
            self.run_flow('apply')
        self.assert_old_install()
        self.assertNotIn('compose stop', ' | '.join(self.docker()['calls']))

    def test_a_file_that_differs_from_the_manifest_changes_nothing(self):
        self.publish(tamper=True)
        with self.assertRaisesRegex(ValueError, 'do not match the package checksums'):
            self.run_flow('apply')
        self.assert_old_install()

    def test_a_failed_start_rolls_back_files_image_and_data(self):
        self.publish()
        state = self.docker()
        self.save_state(**dict(state, fail_up_version='1.1.0'))
        self.assertEqual(self.run_flow('apply'), flows.FAILED)
        self.assert_old_install()
        state = self.docker()
        self.assertEqual((state['running'], state['images']['hubtest:local']), ('1.0.0', '1.0.0'))
        self.assertEqual(state['volumes']['hubtest_data'], {'db.txt': 'original'})
        self.assertEqual(snapshot.history(self.root)[-1]['result'], 'rolled_back')
        self.assertEqual(snapshot.listed(self.root), [])  # that snapshot is used up

    def test_an_unhealthy_new_version_rolls_back(self):
        self.publish()
        self.save_state(**dict(self.docker(), fail_health_version='1.1.0'))
        self.assertEqual(self.run_flow('apply'), flows.FAILED)
        self.assert_old_install()
        self.assertEqual(self.docker()['running'], '1.0.0')

    def test_local_edits_are_not_overwritten(self):
        self.publish()
        (self.root / 'a.txt').write_text('my edit\n')
        with self.assertRaisesRegex(ValueError, 'edited here'):
            self.run_flow('apply')
        self.assertEqual((self.root / 'a.txt').read_text(), 'my edit\n')

    def test_rollback_after_a_good_update(self):
        self.publish()
        self.run_flow('apply')
        self.assertEqual(self.run_flow('rollback'), flows.UP_TO_DATE)
        self.assert_old_install()
        state = self.docker()
        self.assertEqual((state['running'], state['volumes']['hubtest_data']), ('1.0.0', {'db.txt': 'original'}))
        with self.assertRaisesRegex(ValueError, 'no update snapshot'):
            self.run_flow('rollback')

    def test_old_snapshots_are_pruned(self):
        self.cfg['keep_snapshots'] = 1
        self.publish()
        self.run_flow('apply')
        self.publish('1.2.0', 13, dict(NEW, **{'a.txt': 'newer a\n'}))
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual(len(list(snapshot.home(self.root).glob('*/snapshot.json'))), 1)
        tags = [k for k in self.docker()['images'] if 'rollback' in k]
        self.assertEqual([self.docker()['images'][t] for t in tags], ['1.1.0'])

    def test_an_older_release_is_not_installed(self):
        self.publish('0.9.0', 5, NEW)
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assert_old_install()
        self.assertNotIn('compose stop', ' | '.join(self.docker().get('calls', [])))

    def test_one_update_at_a_time(self):
        self.publish()
        snapshot.home(self.root).mkdir(parents=True)
        (snapshot.home(self.root) / 'update.lock').write_text('1')
        with self.assertRaisesRegex(ValueError, 'Another update is running'):
            self.run_flow('apply')

    def test_default_branch_when_nothing_is_released(self):
        folder = helpers.make_package(self.tmp / 'branch', '1.1.0', 12, NEW)
        sha = 'a' * 40
        self.github.json('/repos/o/r', {'default_branch': 'main'})
        self.github.json('/repos/o/r/commits/main', {'sha': sha})
        self.github.publish_files(sha, folder)
        self.github.redirect(f'/repos/o/r/zipball/{sha}', f'{self.github.url}/codeload/{sha}')
        self.github.raw(f'/codeload/{sha}', helpers.zip_folder(folder, self.tmp / 'b.zip', top=f'o-r-{sha[:7]}'))
        self.assertEqual(self.run_flow('apply'), flows.UP_TO_DATE)
        self.assertEqual((self.root / 'a.txt').read_text(), 'new a\n')

    def test_status_lists_snapshots_and_history(self):
        self.publish()
        self.run_flow('apply')
        self.lines.clear()
        self.run_flow('status')
        self.assertTrue(any('can roll back to' in line for line in self.lines))
        self.assertTrue(any('updated' in line for line in self.lines))


if __name__ == '__main__':
    unittest.main()
