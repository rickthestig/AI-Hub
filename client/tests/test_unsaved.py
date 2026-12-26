"""Not saved yet (client aihub-1.99.0, aihubclient/unsaved.py, docs/not-saved-yet.md): the counts are what a save would send, a look reads only what changed and
ends in time, the hub hears no name, and Save it now is the ordinary save, never by force and never in the middle of an agent's turn."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import aihub
from aihubclient import projects, receiver, receiver_jobs, undo, unsaved
from folder_hub import Hub, sha

H = aihub.HERE


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.top = Path(temp.name).resolve(); self.root = self.top / 'work' / 'shop'; self.logged, self.sent, self.want = [], [], True; self.request = {}
        self.hub = Hub()
        for name, value in (('CONFIG', self.top / 'cfg' / 'config.json'), ('AGENT_CONFIG', self.top / 'cfg' / 'agent.json')):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        p = patch.object(undo, 'FRESH', 0); p.start(); self.addCleanup(p.stop)
        unsaved._STATE.clear(); self.addCleanup(unsaved._STATE.clear)
        aihub.save(aihub.CONFIG, dict(url='https://hub.test', token='aih_x')); aihub.save(aihub.AGENT_CONFIG, dict(projects={'p': dict(dir=str(self.root))}))
        self.folder(self.root)

    def folder(self, root, **o): aihub.save(root / '.aihub' / 'state.json', dict(dict(project='p', revision=0, manifest={}), **o)); return root

    def put(self, name, data='x', root=None):
        p = (root or self.root) / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(data); return p

    def api(self, op, _retries=True, _timeout=60, **args):
        if op == 'unsaved_report':
            if isinstance(self.want, Exception): raise self.want
            self.sent.append(args['data']); return dict(want=self.want)
        if op == 'unsaved_request': return self.request
        return self.hub.api(op, **args)

    @contextlib.contextmanager
    def connected(self):
        with self.hub.connected() as out, patch.object(aihub, 'api', self.api), patch.object(aihub, 'log', lambda *a: self.logged.append(' '.join(map(str, a)))): yield out

    def look(self, root=None, seconds=30):
        with self.connected(): return unsaved.look(H, root or self.root, time.monotonic() + seconds)

    def tick(self):
        with self.connected(): return unsaved.tick(H)

    def push(self, root=None):
        with self.connected(): aihub.push(root or self.root, 'x')

    def counts(self, r): return r['changed'], r['added'], r['deleted']


class LookTests(Base):
    def test_what_counts_is_what_a_save_would_send(self):
        for n in ('a.txt', 'b.txt', 'c.txt'): self.put(n)
        self.push(); self.assertEqual(self.counts(self.look()), (0, 0, 0)); self.assertIsNone(self.look()['since'])
        self.put('a.txt', 'other'); (self.root / 'b.txt').unlink(); self.put('new.txt'); self.put('.env', 'SECRET=1'); self.put('node_modules/x.js'); self.put('.aihubignore', 'dist2/\n'); self.put('dist2/x'); self.put('.gitignore', '*.log\n'); self.put('x.log')
        r = self.look(); self.assertEqual(self.counts(r), (1, 3, 1)); self.assertEqual((r['project'], r['revision'], r['name'], r['clash'], r['part']), ('p', 1, 'shop', 0, False))
        with self.connected(): p = aihub.preview(self.root)
        self.assertEqual(self.counts(r), (len(p['modified']), len(p['added']), len(p['deleted']))); self.push(); self.assertEqual(self.counts(self.look()), (0, 0, 0))
        self.assertNotIn('looked.json', json.dumps(self.hub.revs))

    def test_only_what_changed_is_read_again(self):
        for n in range(30): self.put(f'd/{n}.txt', str(n))
        self.push(); self.look(); read = []
        real = open
        with patch('builtins.open', lambda p, *a, **k: (read.append(str(p)), real(p, *a, **k))[1]): self.put('d/3.txt', 'changed'); self.look()
        self.assertEqual([Path(p).name for p in read if Path(p).parent.name == 'd'], ['3.txt'])

    def test_since_is_when_it_was_first_seen(self):
        self.put('a.txt'); self.push(); self.look(); now = time.time(); p = self.put('a.txt', 'y'); r = self.look(); self.assertLess(abs(r['since'] - now), 3)
        mark = self.root / '.aihub' / 'looked.json'; d = aihub.load(mark); d['first'] = {'a.txt': now - 5000}; aihub.save(mark, d); self.put('b.txt'); self.assertAlmostEqual(self.look()['since'], now - 5000, places=1)
        p.write_text('x'); self.assertLess(abs(self.look()['since'] - now), 3)   # the older one is as the hub has it again
        os.utime(self.root / 'b.txt', (now + 9e6, now + 9e6)); d = aihub.load(mark); d['first'] = {}; aihub.save(mark, d); self.assertLessEqual(self.look()['since'], time.time())   # a file from the future
        old = self.put('old.txt', 'copied'); os.utime(old, (1000, 1000)); d = aihub.load(mark); d['first'] = {}; aihub.save(mark, d); self.assertGreater(self.look()['since'], now - 60)   # an old file copied in is not years old here

    def test_a_large_folder_ends_in_time_and_goes_on(self):
        for n in range(400): self.put(f'd/{n:03}.txt', str(n))
        with patch.object(unsaved._Eyes, 'late', autospec=True) as late:
            seen = []

            def stop(eyes):
                if len(eyes.files) - sum(k in eyes.known for k in eyes.files) >= 150: raise unsaved.Late()
            late.side_effect = stop; got = [self.look() for _ in range(4)]; seen = [(r['added'], r['part'], r['_more']) for r in got]
        self.assertEqual(seen[0], (150, True, True)); self.assertEqual(seen[1][0], 300); self.assertEqual(seen[2:], [(400, False, False)] * 2)

    def test_no_time_at_all(self):
        for n in range(50): self.put(f'd/{n}')
        r = self.look(seconds=-1); self.assertEqual((r['part'], r['_more'], r['deleted']), (True, False, 0))

    def test_a_file_too_large_to_read_is_no_change(self):
        self.put('big.bin', 'b' * 5000); self.push(); (self.root / '.aihub' / 'looked.json').unlink(missing_ok=True)
        with patch.object(unsaved, 'LARGE', 1000): r = self.look()
        self.assertEqual((self.counts(r), r['part']), ((0, 0, 0), True))

    def test_a_git_folder_and_one_inside_another(self):
        if not shutil.which('git'): self.skipTest('no git')
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True); self.put('.gitignore', 'out/\n'); self.put('out/x'); self.put('a'); self.assertEqual(self.counts(self.look()), (0, 2, 0))
        self.assertIsNone(self.look(self.folder(self.root / 'sub')))

    def test_a_clash_and_what_is_no_folder(self):
        self.put('a', 'mine'); self.folder(self.root, manifest={'a': sha(b'base')}, conflicts={'a': dict(base=None, hub=None, at=0, local=sha(b'mine'), why='x')}); r = self.look(); self.assertEqual((self.counts(r), r['clash']), ((0, 0, 0), 1))
        (self.root / '.aihub' / 'state.json').write_text('{'); self.assertIsNone(self.look())

    def test_a_save_meanwhile_ends_the_look(self):
        self.put('a'); real = projects.scan
        with patch.object(projects, 'scan') as s:
            s.side_effect = lambda *a, **k: (setattr(s, 'side_effect', real), real(*a, **k), self.push())[1]; self.assertIsNone(self.look())


class OldPythonTests(unittest.TestCase):
    def test_the_new_parts_load_without_tomllib(self):
        code = ("import sys\nclass No:\n def find_spec(self, name, path=None, target=None):\n  if name == 'tomllib': raise ModuleNotFoundError('no tomllib', name='tomllib')\nsys.meta_path.insert(0, No()); sys.path.insert(0, sys.argv[1])\n"
                "import aihub\naihub.CONFIG = __import__('pathlib').Path(sys.argv[2])\nfor n in ('unsaved', 'app_errors', 'tool_list', 'tool_files', 'tool_check', 'talk_find'): aihub.client_part(n)\nprint(aihub.report_tools())")
        with tempfile.TemporaryDirectory() as t: r = subprocess.run([sys.executable, '-c', code, str(Path(aihub.__file__).parent), str(Path(t) / 'config.json')], capture_output=True, text=True, timeout=60)   # Python 3.10: the receiver calls this at every check-in
        self.assertEqual(r.returncode, 0, r.stderr)


class TickTests(Base):
    def test_told_on_change_and_once_a_day_without_a_name(self):
        self.put('secret-name.txt'); self.assertEqual(len(self.tick()['folders']), 1); [d] = self.sent; self.assertNotIn('secret-name', json.dumps(d)); self.assertNotIn(str(self.top), json.dumps(d))
        f = d['folders'][0]; self.assertEqual({k: f[k] for k in ('name', 'project', 'revision', 'changed', 'added', 'deleted', 'clash', 'busy', 'part')}, dict(name='shop', project='p', revision=0, changed=0, added=1, deleted=0, clash=0, busy=False, part=False)); self.assertLess(f['age'], 60)
        self.assertIsNone(self.tick()); self.put('b.txt'); self.assertIsNone(self.tick(), 'nothing says that something happened')
        aihub.save(self.root / '.aihub' / 'agent-status.json', {'claude:s1': 'stopped'}); self.assertEqual(self.tick()['folders'][0]['added'], 2)   # the end of a turn
        unsaved._STATE['at'][str(self.root)]['next'] = time.time() - 1; self.put('c.txt'); self.assertEqual(self.tick()['folders'][0]['added'], 3)   # half an hour later
        mark = aihub.CONFIG.with_name('unsaved-told.json'); aihub.save(mark, dict(aihub.load(mark), when=time.time() - 90000)); self.assertIsNotNone(self.tick()); aihub.save(mark, dict(aihub.load(mark), when=time.time() + 90000)); self.assertIsNotNone(self.tick(), 'the clock went back')

    def test_an_agent_at_work_a_folder_that_moved_and_two_of_one_project(self):
        aihub.save(self.root / '.aihub' / 'agent-status.json', {'claude:s1': 'working'}); self.assertTrue(self.tick()['folders'][0]['busy'])
        two = self.folder(self.top / 'work' / 'copy'); self.put('x', root=two); real = unsaved.save_problems.folders
        with patch.object(unsaved.save_problems, 'folders', lambda hub: real(hub) + [two]):
            got = self.tick()['folders']; self.assertEqual([(f['name'], f['added'], f['project']) for f in got], [('shop', 0, 'p'), ('copy', 1, 'p')]); self.assertNotEqual(got[0]['id'], got[1]['id']); shutil.move(self.root, self.top / 'elsewhere')
            self.assertEqual([f['name'] for f in self.tick()['folders']], ['copy'])
        self.assertEqual(self.tick()['folders'], [])

    def test_a_folder_that_undo_knows(self):
        if undo.sqlite3 is None: self.skipTest('no sqlite3')
        two = self.folder(self.top / 'second'); self.put('x', root=two)
        with patch.object(undo, 'low', lambda p: False): undo.keep(H, two, 'claude', 'prompt', None)
        self.assertEqual([r.name for r in unsaved.folders(H)], ['shop', 'second'])

    def test_not_while_a_save_is_at_work(self):
        self.put('a')
        with aihub.Lock(self.root): self.assertIsNone(self.tick()); self.assertEqual(self.sent, [])
        self.assertIsNotNone(self.tick())

    def test_a_save_during_the_look_does_not_make_the_folder_vanish(self):
        self.put('a'); self.tick(); self.put('b'); aihub.save(self.root / '.aihub' / 'agent-status.json', {'claude:s1': 'stopped'}); real = projects.scan
        with patch.object(projects, 'scan') as s:
            s.side_effect = lambda *a, **k: (setattr(s, 'side_effect', real), real(*a, **k), self.push())[1]; self.assertIsNone(self.tick())   # what it said before stands
        self.assertEqual([(f['added'], f['revision']) for f in self.tick()['folders']], [(0, 1)])

    @unittest.skipIf(os.name == 'nt' or not shutil.which('git'), 'a git of this test')
    def test_a_git_that_takes_long_does_not_hold_the_receiver(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True); self.put('a'); self.assertEqual(self.tick()['folders'][0]['added'], 1); slow = self.top / 'bin'; slow.mkdir(); git = shutil.which('git')
        (slow / 'git').write_text(f'#!/bin/sh\n[ "$1" = ls-files ] && exec sleep 30\nexec {git} "$@"\n'); (slow / 'git').chmod(0o755); aihub.save(self.root / '.aihub' / 'agent-status.json', {'claude:s1': 'stopped'}); t = time.monotonic()
        with patch.object(unsaved, 'GIT_WAIT', 0.3), patch.dict(os.environ, PATH=f'{slow}{os.pathsep}' + os.environ['PATH']): [f] = self.tick()['folders']
        self.assertLess(time.monotonic() - t, 10); self.assertEqual((f['added'], f['part']), (1, True))

    def test_a_folder_at_the_top_of_a_drive(self):
        eyes = unsaved._Eyes(H, '/', {}, time.monotonic() + 30); f = self.put('x.txt'); eyes.sha256_file(f); self.assertEqual(list(eyes.seen), [str(f)[1:]])

    def test_off_here(self):
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, report_unsaved=False)); self.assertEqual(self.tick()['folders'], []); self.assertEqual((self.sent[0]['on'], self.sent[0]['folders']), (False, [])); unsaved._STATE.clear(); self.assertIsNone(self.tick())
        aihub.AGENT_CONFIG.write_text('{'); self.assertEqual(unsaved.settings(H), (False, False))

    def test_off_at_the_hub_and_on_again(self):
        self.put('a'); self.want = False; self.assertIsNotNone(self.tick()); self.assertEqual(self.tick()['folders'], []); self.assertIsNone(self.tick(), 'asked again after a while'); self.want = True
        unsaved._STATE['ask'] = time.time() - 1; self.assertEqual(self.tick()['folders'], []); unsaved._STATE.pop('ask'); self.assertEqual(len(self.tick()['folders']), 1)

    def test_an_older_hub_and_one_that_is_away(self):
        self.want = RuntimeError('Unknown operation'); self.assertIsNone(self.tick()); self.assertGreater(unsaved._STATE['ask'], time.time() + 3000); self.assertIsNone(self.tick()); self.assertEqual(self.logged, [])
        unsaved._STATE.pop('ask'); self.want = RuntimeError('Hub unreachable')
        with self.connected(): self.assertIsNone(unsaved.unsaved_tick(H))
        self.assertIn('Hub unreachable', self.logged[-1]); unsaved._STATE.pop('ask'); self.want = True; self.assertEqual(len(self.tick()['folders']), 1)

    def test_one_round_takes_no_longer_than_its_time(self):
        more = [self.folder(self.top / f'w{n}', project=f'p{n}') for n in range(6)]; real = unsaved.look

        def slow(hub, root, end): time.sleep(0.05); return real(hub, root, end)
        with patch.object(unsaved, 'BUDGET', 0.16), patch.object(unsaved, 'folders', lambda hub: [self.root, *more]), patch.object(unsaved, 'look', slow):
            self.assertIsNone(self.tick()); self.assertEqual(self.sent, [])   # a part of the list would say that the others are gone
            for _ in range(40):
                if self.tick(): break
        self.assertEqual(len(self.sent[-1]['folders']), 7)

    def test_the_command(self):
        self.put('a')
        with self.connected() as out: unsaved.main(H, []); unsaved.main(H, ['off']); unsaved.main(H, [])
        self.assertIn('revision 0: 1 new not saved since', out.getvalue()); self.assertIn('nothing (aihub.py unsaved on)', out.getvalue()); self.assertIs(aihub.agent_config()['report_unsaved'], False); self.assertRaises(RuntimeError, unsaved.main, H, ['x'])


class SaveTests(Base):
    def setUp(self): super().setUp(); self.request = dict(folder=unsaved.folder_id(self.root), project='p', anyway=False)

    def save(self, conf=None):
        with self.connected():
            how, text = receiver.handle_task(H, dict(id='t', kind='save_here', name='us_1', project='', revision=0), conf or aihub.agent_config())
        lines = text.splitlines(); return how, lines[0], json.loads(lines[1]) if len(lines) > 1 else {}

    def test_it_saves_as_the_end_of_a_turn_does(self):
        self.put('a', 'mine'); self.assertEqual(self.save(), ('done', 'Saved as revision 1.', dict(revision=1, waiting=0))); self.assertEqual(self.hub.files(), {'a': b'mine'}); [d] = self.sent; self.assertEqual((d['only'], d['folders'][0]['added'], d['folders'][0]['revision']), (True, 0, 1))
        self.assertEqual(self.save(), ('done', 'There was nothing left to save.', dict(revision=0, waiting=0)))

    def test_newer_work_on_the_hub_is_merged_and_never_written_over(self):
        self.put('a', 'one'); self.push(); self.hub.save({'b': b'theirs'}); self.put('c', 'mine'); self.assertEqual(self.save()[1], 'Saved as revision 3.'); self.assertEqual(self.hub.files(), {'a': b'one', 'b': b'theirs', 'c': b'mine'}); self.assertEqual((self.root / 'b').read_text(), 'theirs')
        self.hub.save({'a': b'hub'}); self.put('a', 'here'); self.put('d', 'd'); how, text, got = self.save(); self.assertEqual((how, got), ('done', dict(revision=5, waiting=1))); self.assertIn('1 file changed there and on the hub too, and waits for a choice', text); self.assertEqual(self.hub.files()['a'], b'hub'); self.assertEqual(self.sent[-1]['folders'][0]['clash'], 1)

    def test_nothing_is_called_saved_that_was_not(self):
        self.put('a', 'one'); self.push(); self.hub.save({'a': b'hub'}); self.put('a', 'here'); how, text, got = self.save(); self.assertEqual(len(self.hub.revs), 3); self.assertEqual((how, got), ('done', dict(revision=0, waiting=1))); self.assertTrue(text.startswith('Nothing was saved: 1 file changed there and on the hub too, and waits for a choice'), text)
        other = self.folder(self.top / 'work' / 'two'); self.put('n', 'x', root=other); self.hub.save({'n': b'x', 'b': b'theirs'}, deleted=['a']); self.request['folder'] = unsaved.folder_id(other)
        with patch.object(unsaved.save_problems, 'folders', lambda hub: [self.root, other]): self.assertEqual(self.save(), ('done', 'There was nothing left to save: the hub has it already. The folder stands at revision 3 now.', dict(revision=0, waiting=0)))
        self.assertEqual(len(self.hub.revs), 4)

    def test_not_in_the_middle_of_a_turn(self):
        self.put('a'); aihub.save(self.root / '.aihub' / 'agent-status.json', {'claude:s1': 'working'}); how, text, got = self.save(); self.assertEqual((how, got), ('failed', dict(busy=1))); self.assertEqual(self.hub.revs, [{}])
        self.request['anyway'] = True; self.assertEqual(self.save()[0], 'done')

    def test_what_is_refused(self):
        self.put('a'); self.assertEqual(self.save(dict(remote_save=False, projects={}))[0], 'skipped')
        with aihub.Lock(self.root): self.assertIn('Another save or sync', self.save()[1])
        self.request['folder'] = 'x'; self.assertIn('not there any more', self.save()[1]); self.request.update(folder=unsaved.folder_id(self.root), project='q'); self.assertIn('not there any more', self.save()[1]); self.assertEqual(self.hub.revs, [{}])

    def test_a_save_that_fails_says_why_without_a_path(self):
        self.put('a'); self.request['anyway'] = True
        with patch.object(aihub, 'push_merging', side_effect=RuntimeError(f'A secret is in {self.root}/a')): how, text, _ = self.save()
        self.assertEqual((how, text), ('failed', 'A secret is in a.'))

    def test_the_kept_secrets_are_looked_for(self):
        self.put('a'); seen = []
        with self.connected(), patch.object(aihub, 'secrets_guard', lambda root, paths: seen.append(list(paths))): unsaved.task(H, dict(name='us_1'), {})
        self.assertEqual(seen, [['a']])

    def test_it_runs_beside_the_loop(self):
        t = dict(id='abc', kind='save_here', name='us_1', project=''); self.assertTrue(receiver_jobs.is_long(H, t, {})); receiver_jobs.add(H, t, 'kind:save_here'); self.assertEqual(receiver_jobs.listed(H)[0]['lane'], 'watch')


if __name__ == '__main__': unittest.main()
