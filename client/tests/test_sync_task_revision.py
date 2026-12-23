"""A home computer's sync task brings the folder to the revision it names, not to whatever the hub has by then (client aihub-1.94.0): a save that
still waits (for its other parts, for checks, for a yes) must not go live with the task before it. Through a real hub:
hub_tests/worklog_cases.py, ReleasePartsTests."""
import contextlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from folder_hub import aihub  # noqa: E402
from test_folder_sync import Folders, files, write  # noqa: E402
from aihubclient import sync_rules  # noqa: E402


class SyncTaskRevisionTests(Folders):
    def setUp(self):
        super().setUp(); self.root = self.folder('home'); self.ran = []; self.ok = True
        for n in range(1, 4): self.hub.save({'app.py': b'%d' % n, f'only{n}.txt': b'x'}, [f'only{n - 1}.txt'] if n > 1 else [])

    def at(self, n): return {'app.py': b'%d' % n, f'only{n}.txt': b'x'}
    def state(self): return aihub.load(self.root / '.aihub' / 'state.json')

    def task(self, revision, **entry):
        def commands(cmds, cwd, **kw): self.ran.append((cwd / 'app.py').read_bytes()); return self.ok, 'out'
        entry = {'dir': str(self.root), 'after_pull': [['deploy']], **entry}
        with self.hub.connected(), mock.patch.object(aihub, 'run_commands', commands):
            return aihub.handle_task({'id': 't', 'kind': 'sync', 'name': '', 'project': 'p', 'revision': revision}, {'projects': {'p': entry}})

    def is_at(self, n):
        s = self.state(); self.assertEqual(files(self.root), self.at(n)); self.assertEqual((s['revision'], s['manifest']), (n, self.hub.revs[n]))
        self.assertEqual(s['hub'], {'revision': n, 'sha': sync_rules.tree_sha(self.hub.revs[n])})
        self.assertIn(f'"summary": "{n}"', (self.root / '.aihub' / 'resume.md').read_text())

    def test_a_task_stops_at_its_own_revision_and_the_next_one_goes_on(self):
        status, out = self.task(1); self.assertEqual((status, out.splitlines()[0]), ('done', 'Pulled revision 0 -> 1')); self.is_at(1)
        self.assertTrue(self.task(2)[1].startswith('Pulled revision 1 -> 2')); self.is_at(2)
        self.assertTrue(self.task(3)[1].startswith('Pulled revision 2 -> 3')); self.is_at(3); self.assertEqual(self.ran, [b'1', b'2', b'3'])
        self.assertEqual(self.task(2), ('done', 'Already at revision 3')); self.is_at(3)   # never backwards

    def test_by_hand_and_without_a_revision_it_is_the_newest(self):
        for revision in (None, 0):
            with self.subTest(revision): self.setUp(); self.task(revision); self.is_at(3)
        for how in ('pull', 'sync'):
            with self.subTest(how):
                self.setUp(); self.task(1)
                with self.hub.connected(): getattr(aihub, how)(self.root)
                self.assertEqual((files(self.root), self.state()['revision']), (self.at(3), 3)); self.assertEqual(self.task(2)[1], 'Already at revision 3')

    def test_commands_still_owed_run_on_what_the_folder_has(self):
        self.ok = False; self.assertEqual(self.task(2)[0], 'failed'); self.ok = True
        self.assertIn('Pulled revision 2 -> 2', self.task(2)[1]); self.is_at(2); self.assertEqual(self.ran, [b'2', b'2'])
        self.setUp(); self.ok = False; self.task(2); self.ok = True
        self.assertIn('Pulled revision 2 -> 2', self.task(1)[1]); self.is_at(2)   # an older task: neither back to it nor on to what waits

    def test_a_docker_stack_deploys_the_revision_pulled(self):
        docker = aihub.client_part('docker_deploy'); seen = []
        with mock.patch.object(docker, 'deploy', lambda hub, root, entry, project, revision: seen.append(revision) or (True, 'live')):
            for revision in (2, 1): self.task(revision, after_pull=None, docker_stack={'stack': 'p', 'mode': 'new'}); self.is_at(2)   # the second: this revision is not live here yet
        self.assertEqual(seen, [2, 2])

    def test_a_hub_put_back_or_an_old_one_is_as_before(self):
        self.task(1); self.task(9); self.is_at(3)   # the task names a revision this hub no longer has: its newest
        self.hub.revs = self.hub.revs[:2]
        with self.assertRaisesRegex(sync_rules.HubRestored, 'at revision 1, but this folder already had revision 3'): self.task(9)
        self.assertEqual(files(self.root), self.at(3)); self.setUp(); real = self.hub.get   # an old hub answers without saying which revision it chose
        with mock.patch.object(self.hub, 'get', lambda revision=None: {k: v for k, v in real().items() if k != 'selected_revision'}): self.task(1)
        self.is_at(3)

    def test_a_revision_whose_files_are_gone_changes_nothing(self):
        real = self.hub.get

        def get(revision=None):
            if revision == 1: raise RuntimeError('Revision was pruned: only its summary is kept')
            return real(revision)
        with mock.patch.object(self.hub, 'get', get), self.assertRaisesRegex(RuntimeError, 'pruned'): self.task(1)
        self.assertEqual((files(self.root), self.ran, self.state()['revision']), ({}, [], 0)); self.task(2); self.is_at(2)

    def test_a_pull_of_the_newest_that_was_cut_off_does_not_stay_in_it(self):
        self.task(1); real = os.replace

        def replace(a, b, **kw):
            real(a, b, **kw)
            if str(b).endswith('only3.txt'): raise KeyboardInterrupt
        with self.hub.connected(), mock.patch.object(os, 'replace', replace), contextlib.suppress(KeyboardInterrupt): aihub.pull(self.root)
        self.assertEqual((self.state()['revision'], files(self.root)), (1, self.at(3))); self.task(2); self.is_at(2)

    def test_local_edits_are_still_refused(self):
        self.task(1); write(self.root, 'app.py', b'mine')
        with self.assertRaisesRegex(RuntimeError, 'Local edits would be overwritten: app.py'): self.task(2)
        self.assertEqual((files(self.root), self.state()['revision']), ({**self.at(1), 'app.py': b'mine'}, 1))


if __name__ == '__main__':
    unittest.main()
