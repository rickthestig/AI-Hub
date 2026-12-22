"""What a review of client aihub-1.90.0 found: a merged save taken for a restored hub, a retry with a used event id, files this user cannot read,
a finished job started again, a save with waiting files taken for a failed one, and paths no computer holds in checks and tasks."""
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from folder_hub import Hub, aihub, sha  # noqa: E402
from test_folder_sync import Folders, files, write  # noqa: E402
import modelswitch  # noqa: E402
from aihubclient import development, maint_tests, receiver, receiver_jobs as jobs, switch_back, switch_handoffs, sync_rules  # noqa: E402
from aihubclient.sync_conflicts import SyncConflict  # noqa: E402



class Base(Folders):
    def state(self, root): return aihub.load(root / '.aihub' / 'state.json')
    def kept(self, root): return {p.name: p.read_bytes() for p in (root / '.aihub').glob('kept/*/*')}

    def older(self, root, **manifest):
        """The folder as an older client left it: no fingerprint, and these files recorded otherwise."""
        s = self.state(root); s.pop('hub', None); s['manifest'].update(manifest); aihub.save(root / '.aihub' / 'state.json', s)


class RestoreTests(Base):
    def merged(self):
        """An older client's save that the hub merged onto its own start page revision: the folder recorded its own text, which the hub never had."""
        root = self.folder('a'); self.hub.save({'AI_CONTEXT.md': b'page', 'x': b'1'})
        with self.hub.connected(): aihub.pull(root)
        self.hub.save({'AI_CONTEXT.md': b'mine and the hub', 'notes.md': b'hub', 'x': b'2'}); write(root, 'AI_CONTEXT.md', b'mine'); write(root, 'x', b'2')
        s = self.state(root); s['revision'] = 2; aihub.save(root / '.aihub' / 'state.json', s); self.older(root, **{'AI_CONTEXT.md': sha(b'mine'), 'x': sha(b'2')})
        return root

    def test_a_save_the_hub_merged_onto_its_own_revision_is_no_restore(self):
        for how in ('pull', 'sync', 'push'):
            for more in (False, True):
                with self.subTest(how, more=more):
                    self.setUp(); root = self.merged(); want = {'AI_CONTEXT.md': b'mine and the hub', 'notes.md': b'hub', 'x': b'2'}
                    if more: self.hub.save({'y': b'y'}); want['y'] = b'y'
                    with self.hub.connected():
                        if how == 'push': write(root, 'z', b'z'); want['z'] = b'z'; aihub.push_merging(root, 'z'); how = 'sync'
                        getattr(aihub, how)(root)
                    self.assertEqual(files(root), want); self.assertEqual(self.hub.files(), want); self.assertEqual(self.kept(root), {'AI_CONTEXT.md': b'mine'})
                    self.assertEqual(self.state(root)['hub']['sha'], sync_rules.tree_sha(self.hub.revs[-1])); self.assertNotIn('unmatched', self.state(root))

    def test_what_is_not_certain_is_no_restore(self):
        def refused(op, **kw): raise RuntimeError('Unknown operation: ' + op)
        cases = {'an older hub': refused, 'history still filled in': lambda op, **kw: {'complete': False, 'versions': []}, 'the hub had it once': lambda op, **kw: {'complete': True, 'versions': [{'hash': ''}, {'hash': 'f' * 64}]}}
        for name, history in cases.items():
            with self.subTest(name):
                self.setUp(); root = self.merged(); write(root, 'gone', b'g'); self.older(root, gone=sha(b'g')); real = self.hub.api
                with self.hub.connected(), mock.patch.object(aihub, 'api', lambda op, **kw: history(op, **kw) if op == 'file_history' else real(op, **kw)): aihub.sync(root)
                self.assertNotIn('gone', files(root)); self.assertEqual(self.kept(root)['gone'], b'g')
        self.setUp(); root = self.merged(); self.hub.save({'y': b'y'}); get = self.hub.get

        def pruned(revision=None):
            if revision == 2: raise RuntimeError('Revision 2 was pruned')
            return get(revision)
        with self.hub.connected(), mock.patch.object(self.hub, 'get', pruned): aihub.sync(root)

    def lost(self):
        """A restored hub that used revision 2 again, seen from an older client's folder with a file the hub never had."""
        root = self.folder('a'); self.hub.save({'x': b'1'})
        with self.hub.connected(): aihub.pull(root)
        self.hub.save({'x': b'other'}); write(root, 'x', b'2'); write(root, 'tuesday', b'work')
        s = self.state(root); s['revision'] = 2; aihub.save(root / '.aihub' / 'state.json', s); self.older(root, x=sha(b'2'), tuesday=sha(b'work'))
        return root

    def test_a_file_the_hub_never_had_stops_everything_but_an_unattended_pull(self):
        for later in (False, True):
            with self.subTest(later=later):
                self.setUp(); root = self.lost(); before = files(root)
                if later: self.hub.save({'y': b'y'})
                hub = self.hub.files()
                with self.hub.connected():
                    for fn in (lambda: aihub.sync(root), lambda: aihub.push(root, 's')):
                        with self.assertRaisesRegex(sync_rules.HubRestored, 'tuesday'): fn()
                    write(root, 'edit', b'e'); self.assertEqual(self.hub.files(), hub); write(root, 'x', b'edited')
                    with self.assertRaisesRegex(sync_rules.HubRestored, 'put back'): aihub.pull(root)   # edits: somebody has to choose
                    write(root, 'x', b'2'); (root / 'edit').unlink(); self.assertEqual(files(root), before)
                    aihub.pull(root)
                self.assertEqual(files(root), self.hub.files()); self.assertEqual(self.kept(root), {'x': b'2', 'tuesday': b'work'})

    def test_after_restore_works_on_that_evidence_too(self):
        root = self.lost()
        with self.hub.connected(): aihub.pull(root, after_restore=True)
        self.assertEqual(self.kept(root), {'x': b'2', 'tuesday': b'work'})
        self.setUp(); root = self.lost()
        with self.hub.connected(): self.assertTrue(aihub.after_restore(root)); aihub.push(root, 'back')
        self.assertEqual(self.hub.files(), {'x': b'2', 'tuesday': b'work'})

    def test_a_fingerprint_and_a_lower_number_are_certain(self):
        root = self.folder('a'); self.hub.save({'x': b'1'}); self.hub.save({'x': b'2'})
        with self.hub.connected():
            aihub.pull(root); self.hub.revs[2] = {'x': self.hub.revs[1]['x']}
            for clear in (False, True):
                if clear: self.older(root); del self.hub.revs[2]   # without a fingerprint, and the hub is behind this folder
                for fn in (aihub.pull, aihub.sync):
                    with self.assertRaises(sync_rules.HubRestored) as e: fn(root)
                    self.assertTrue(e.exception.sure)


class RepeatedEventTests(Base):
    """A hub that answers a used event id with the revision it was saved as."""
    def setUp(self):
        super().setUp(); self.events = {}; self.root = self.folder('a'); real = Hub.send_checkpoint.__get__(self.hub)

        def send(root, record):
            event = record['meta']['event_id']
            if event in self.events: return {'revision': self.events[event], 'duplicate': True}
            self.events[event] = real(root, record)['revision']; return {'revision': self.events[event]}
        self.hub.send_checkpoint = send

    def test_new_work_under_a_used_event_id_is_saved(self):
        with self.hub.connected():
            write(self.root, 'x', b'1'); aihub.push(self.root, 'one', event_id='turn-7')
            write(self.root, 'x', b'2'); write(self.root, 'new', b'n'); aihub.push(self.root, 'again', event_id='turn-7')
        self.assertEqual(self.hub.files(), files(self.root)); s = self.state(self.root)
        self.assertEqual((s['revision'], s['hub']), (2, {'revision': 2, 'sha': sync_rules.tree_sha(self.hub.revs[2])})); self.assertFalse((self.root / '.aihub' / 'pending.json').exists())

    def test_the_same_save_sent_twice_stays_one(self):
        with self.hub.connected():
            write(self.root, 'x', b'1'); aihub.push(self.root, 'one', event_id='t', offline=True); record = (self.root / '.aihub' / 'pending.json').read_bytes()
            self.events['t'] = self.hub.save({'x': b'1', 'dist/x': b'd'})   # taken, but the answer was lost; the hub's list holds more than this folder's
            aihub.finish_pending(self.root, self.state(self.root))
        self.assertIn(b'"t"', record); s = self.state(self.root); self.assertEqual((len(self.hub.revs) - 1, s['revision'], s['hub']['sha']), (1, 1, sync_rules.tree_sha(self.hub.revs[1])))


@contextlib.contextmanager
def without_rights(case, top):
    """Run as a user whom file permissions bind (root reads everything)."""
    if os.name != 'posix': case.skipTest('POSIX permissions')
    if os.geteuid(): yield; return
    for p in [top, *top.rglob('*')]: os.chown(p, 65534, 65534, follow_symlinks=False)
    try: os.seteuid(65534)
    except OSError: case.skipTest('cannot give up root here')
    try: yield
    finally: os.seteuid(0)


class UnreadableTests(Base):
    def setUp(self):
        super().setUp(); self.root = self.folder('a'); self.hub.save({'x': b'1', 'shut': b's1', 'pg/1': b'one', 'pg/sub/2': b'two', 'gone': b'g'})
        for name in ('cli', 'projects'): aihub.client_part(name)
        with self.hub.connected(): aihub.pull(self.root)

    def shut(self, on=True):
        for name, mode in (('shut', 0o644), ('gone', 0o644), ('pg', 0o755)): os.chmod(self.root / name, 0 if on else mode)

    def call(self, fn, *a, **kw):
        with self.hub.connected() as out: fn(*a, **kw)
        return out.getvalue()

    def test_status_push_sync_and_pull_go_on_and_leave_it_as_it_is(self):
        for how in ('sync', 'pull'):
            for mode in (0, 0o444):   # a folder that cannot be listed, and one that can be listed but not entered
                with self.subTest(how, mode=oct(mode)):
                    self.setUp()
                    with without_rights(self, self.top):
                        self.shut(); os.chmod(self.root / 'pg', mode); write(self.root, 'x', b'2'); args = types.SimpleNamespace()
                        out = self.call(aihub.client_part('cli').cmd_status, aihub.HERE, self.root, args); got = json.loads(out[:out.index('\n}') + 2])
                        self.assertEqual((got['changed_files'], got['deleted_files']), (['x'], [])); self.assertIn('shut', got['left_out'])
                        self.call(aihub.preview, self.root); self.assertIn('shut (cannot be read)', self.call(aihub.push, self.root, 'x'))
                        self.assertEqual(self.hub.files(), {'x': b'2', 'shut': b's1', 'pg/1': b'one', 'pg/sub/2': b'two', 'gone': b'g'})
                        self.hub.save({'shut': b's2', 'pg/1': b'ONE', 'pg/new': b'n', 'y': b'y'}, ['gone'])
                        out = self.call(getattr(aihub, how), self.root); self.assertIn('Cannot be read here', out)
                        for name in ('shut', 'pg/1', 'gone'): self.assertIn(name, out)
                        self.assertEqual((self.root / 'y').read_bytes(), b'y'); self.call(getattr(aihub, how), self.root); self.call(aihub.push, self.root, 'nothing')
                        self.assertEqual(set(self.hub.files()), {'x', 'y', 'shut', 'pg/1', 'pg/sub/2', 'pg/new'}); self.shut(False)
                        self.assertEqual({n: files(self.root)[n] for n in ('shut', 'pg/1', 'gone')}, {'shut': b's1', 'pg/1': b'one', 'gone': b'g'})
                        self.hub.save({'z': b'z'}); self.call(getattr(aihub, how), self.root); got = files(self.root)   # readable again: an ordinary file, based on what it was
                        self.assertEqual(got.pop('gone', b'g'), b'g'); self.assertEqual(got, self.hub.files())

    def test_an_edit_in_it_is_merged_once_it_can_be_read(self):
        write(self.root, 'shut', b'mine')
        with without_rights(self, self.top):
            self.shut(); self.hub.save({'shut': b's2'}); self.call(aihub.sync, self.root); self.shut(False)
            with self.assertRaises(SyncConflict) as e: self.call(aihub.push_merging, self.root, 'mine')
        self.assertEqual(e.exception.files, ['shut']); self.assertEqual((self.hub.files()['shut'], files(self.root)['shut']), (b's2', b'mine'))

    def test_a_file_that_waits_for_a_choice_goes_on_waiting(self):
        for how in ('sync', 'pull', 'push'):
            with self.subTest(how):
                self.setUp(); write(self.root, 'shut', b'mine'); self.hub.save({'shut': b's2'})
                with self.assertRaises(SyncConflict): self.call(aihub.sync, self.root)
                with without_rights(self, self.top):
                    self.shut(); self.hub.save({'y': b'y'}); write(self.root, 'w', b'w')
                    with contextlib.suppress(SyncConflict): self.call(getattr(aihub, 'push_merging' if how == 'push' else how), self.root, *(['s'] if how == 'push' else []))
                    self.assertIn('y', files_seen(self.root)); self.assertIn('shut', self.state(self.root)['conflicts'])
                    with self.assertRaisesRegex(RuntimeError, 'cannot be read'): self.call(aihub.sync, self.root, 'theirs', ['shut'])
                    self.shut(False)
                    with self.assertRaises(SyncConflict): self.call(aihub.push_merging, self.root, 's')
                self.assertEqual((self.hub.files()['shut'], files(self.root)['shut']), (b's2', b'mine'))

    def test_without_the_list_of_ignored_files_nothing_is_sent(self):
        write(self.root, '.aihubignore', b'private\n'); write(self.root, 'private', b'p'); hub = self.hub.files()
        with without_rights(self, self.top):
            os.chmod(self.root / '.aihubignore', 0)
            with self.assertRaisesRegex(RuntimeError, '.aihubignore cannot be read'): self.call(aihub.push, self.root, 's')
        self.assertEqual(self.hub.files(), hub)


def files_seen(root): return {p.name for p in root.iterdir()}


class JobsRunOnceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.top = Path(temp.name); self.spawned = []; self.ran = []
        spawn = lambda argv: self.spawned.append(argv[-1]) or types.SimpleNamespace(poll=lambda: 0)  # noqa: E731
        handle = lambda task, conf: self.ran.append(task['id']) or ('done', '')  # noqa: E731
        p = mock.patch.multiple(aihub, CONFIG=self.top / 'config.json', AGENT_CONFIG=self.top / 'agent.json', receiver_spawn=spawn, handle_task=handle, api=lambda *a, **k: {}, log=lambda *a: None)
        p.start(); self.addCleanup(p.stop); jobs._STARTED.clear(); self.addCleanup(jobs._STARTED.clear)
        self.job = {'id': 'act1', 'kind': 'run', 'name': 'migrate', 'project': 'p'}; jobs.add(aihub.HERE, self.job, 'k'); self.text = jobs._file(aihub.HERE, 'act1').read_text()

    def test_a_job_that_ends_while_the_receiver_looks_is_not_started_again(self):
        for name in ('listed', '_running'):
            with self.subTest(name):
                jobs.add(aihub.HERE, self.job, 'k'); self.ran.clear(); self.spawned.clear(); real = getattr(jobs, name)

                def late(*a):
                    out = real(*a)
                    if not self.ran and jobs._file(aihub.HERE, 'act1').exists(): jobs.run(aihub.HERE, 'act1')   # its process does it and clears up right now
                    return out
                with mock.patch.object(jobs, name, late): jobs.tick(aihub.HERE)
                self.assertEqual((self.ran, self.spawned, jobs.tick(aihub.HERE)), (['act1'], [], [])); self.assertFalse(jobs.run(aihub.HERE, 'act1')); self.assertEqual(self.ran, ['act1'])

    def test_one_written_back_by_an_older_receiver_is_not_run_again(self):
        self.assertTrue(jobs.run(aihub.HERE, 'act1')); jobs._file(aihub.HERE, 'act1').write_text(self.text)
        self.assertFalse(jobs.run(aihub.HERE, 'act1')); jobs._file(aihub.HERE, 'act1').write_text(self.text); self.assertEqual(jobs.tick(aihub.HERE), []); self.assertEqual((self.ran, self.spawned), (['act1'], []))
        jobs.add(aihub.HERE, self.job, 'k'); jobs.tick(aihub.HERE); self.assertEqual(self.spawned, ['act1']); self.assertTrue(jobs.run(aihub.HERE, 'act1'))   # offered again by the hub: a new round
        old = time.time() - 4000; os.utime(jobs._file(aihub.HERE, 'act1', '.done'), (old, old)); jobs.tick(aihub.HERE); self.assertEqual(list((self.top / 'jobs').iterdir()), [])


class WaitingFilesTests(unittest.TestCase):
    """A push that saved everything but the files that wait for a choice (SyncConflict with .saved) is a save."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.top = Path(temp.name).resolve(); self.root = self.top / 'p'
        aihub.save(self.root / '.aihub' / 'state.json', {'project': 'p', 'revision': 3, 'manifest': {}}); self.saved = 4

    def push(self, root, *a, **kw):
        if self.saved: s = aihub.load(root / '.aihub' / 'state.json'); s['revision'] = self.saved; aihub.save(root / '.aihub' / 'state.json', s)
        raise SyncConflict('choose', ['x.py'], self.saved)

    def test_the_backup_before_a_switch(self):
        info = {'from_label': 'Claude', 'reason': 'limit', 'to_label': 'Codex', 'prompt': 'p', 'from': 'claude'}
        with mock.patch.object(aihub, 'push', self.push):
            ok, line = switch_back.backup(modelswitch.HERE, self.root, info); self.assertTrue(ok); self.assertIn('revision 4 saved', line); self.assertIn('x.py', line); self.assertNotIn('FAILED', line)
            self.saved = 0; ok, line = switch_back.backup(modelswitch.HERE, self.root, info); self.assertFalse(ok); self.assertIn('FAILED', line)

    def test_a_handoff_goes_out_and_names_them(self):
        args = types.SimpleNamespace(dir=str(self.root), to='other', note='hi', agent='', from_agent='', without_conversation=True); made = []
        hub = lambda op, **kw: made.append(op) or {'project_name': 'P', 'revision': 4, 'to_label': 'other'}  # noqa: E731
        with mock.patch.object(aihub, 'push', self.push), mock.patch.object(aihub, 'api_opt', return_value={'revision': 4}), mock.patch.multiple(modelswitch, remember=mock.DEFAULT, hub=hub), contextlib.redirect_stdout(io.StringIO()) as out:
            switch_handoffs.cmd_send(modelswitch.HERE, args); self.assertEqual(made, ['handoff_create']); self.assertIn('x.py', out.getvalue()); self.saved = 0
            with self.assertRaises(SyncConflict): switch_handoffs.cmd_send(modelswitch.HERE, args)

    def test_switching_back_after_a_stand_in(self):
        key = hashlib.sha256(str(self.root).encode()).hexdigest()[:16]; state = self.top / 'switch-state.json'
        for sent_to in ('', 'other'):
            with self.subTest(sent_to=sent_to):
                aihub.save(state, {key: {'root': str(self.root), 'tried': ['codex:'], 'origin': {'agent': 'claude', 'since': 1, 'back_at': 2, 'revision': 4, 'sent_to': sent_to}}})
                with mock.patch.multiple(modelswitch, STATE_FILE=state, SWITCH_CONFIG=self.top / 'switch.json', detect=mock.Mock(return_value=[('claude', modelswitch.AGENTS['claude'], '/bin/claude')]), start_agent=mock.Mock(return_value=0)), \
                        mock.patch.multiple(aihub, push=self.push, sync=self.push), contextlib.redirect_stdout(io.StringIO()) as out:
                    switch_back.cmd_back(modelswitch.HERE, types.SimpleNamespace(dir=str(self.root), yes=True, new_window=False))
                note = (self.root / '.aihub' / 'handoff.md').read_text(); self.assertIn('revision 4; ', note); self.assertIn('x.py', note); self.assertNotIn('WARNING', out.getvalue())


class PathsNoComputerHoldsTests(unittest.TestCase):
    """dist/x can be on the hub (an agent saved it), and no computer ever holds it: a check, a test or a board task goes on without it and says so."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.top = Path(temp.name).resolve(); self.hub = Hub(); self.hub.save({'app.py': b'a', 'dist/x': b'd'}); self.logged = []
        p = mock.patch.multiple(aihub, api=self.api, fetch_file=self.hub.fetch_file, log=lambda *a: self.logged.append(' '.join(map(str, a)))); p.start(); self.addCleanup(p.stop)

    def api(self, op, **kw):
        if op == 'file_sizes': return {'sizes': {n: len(b) for n, b in self.hub.files().items()}}
        return self.hub.get(kw.get('revision'))

    def test_a_check_before_going_live(self):
        conf = {'projects': {'p': {'checks': {'tests': [[sys.executable, '-c', 'import os; print(sorted(os.listdir()))']]}}}}
        status, out = receiver.check_task(aihub.HERE, {'project': 'p', 'name': 'tests', 'revision': 1}, conf)
        self.assertEqual(status, 'done', out); self.assertIn("['app.py']", out); self.assertIn('(1 files)', out); self.assertIn('dist/', out)

    def test_a_scheduled_test_and_a_repair_laid_over_it(self):
        commands = [[sys.executable, '-c', 'import os; print(sorted(os.listdir()))']]; self.hub.blobs[sha(b'new')] = b'new'
        for overlay in ({}, {'fix.py': sha(b'new'), 'build/y': sha(b'new')}):
            with self.subTest(overlay=bool(overlay)):
                task = {'id': 't1', 'project': 'p', 'revision': 1, 'name': json.dumps({'run': 'r', 'check': 'tests', 'minutes': 1, 'overlay': overlay})}; task['job'] = json.loads(task['name'])
                status, out = maint_tests.task(aihub.HERE, task, {'projects': {'p': {'checks': {'tests': commands}}}})
                self.assertEqual(status, 'done', out); self.assertIn('fix.py' if overlay else "['app.py']", out); self.assertIn('dist/', out); self.assertEqual('build/' in out, bool(overlay))

    def test_a_board_tasks_checkout(self):
        revision, got = development.checkout(aihub.HERE, 'p', self.top, 1); self.assertEqual((revision, set(got)), (1, {'app.py'})); self.assertEqual(files(self.top), {'app.py': b'a'}); self.assertIn('dist/', ' '.join(self.logged))


if __name__ == '__main__':
    unittest.main()
