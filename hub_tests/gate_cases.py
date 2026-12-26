"""The suite's own parallel runner (hub 1.159.0; hub_tests/parallel.py, docs/test-gate.md): every test runs and is counted as in one
process, a stuck test is named and stopped, the budget ends the run with a reason, and the long classes go out first."""
import io, os, sys, tempfile, textwrap, unittest, unittest.mock
from pathlib import Path

from hub_tests import parallel

FAKE = '''
import os, time, unittest
class Fine(unittest.TestCase):
    def test_a(self): pass
    def test_b(self): self.skipTest('not here')
    def test_c(self):
        with self.subTest(n=1): self.assertEqual(1, 2)
class Broken(unittest.TestCase):
    def test_fails(self): self.assertEqual('worker', 'parent')
    def test_errors(self): raise KeyError('lost')
class Setup(unittest.TestCase):
    @classmethod
    def setUpClass(cls): raise RuntimeError('no fixture')
    def test_never(self): pass
class Stuck(unittest.TestCase):
    def test_first(self): pass
    def test_hangs(self):
        if os.environ.get('GATE_FAKE_HANG'): time.sleep(60)
    def test_after(self): pass
'''


class ParallelRunnerTests(unittest.TestCase):
    def run_fake(self, hang=False, budget=None, stall=None, workers=2):
        root = tempfile.mkdtemp(); mod = 'gate_fake_' + os.urandom(3).hex()
        Path(root, mod + '.py').write_text(textwrap.dedent(FAKE))
        sys.path.insert(0, root); self.addCleanup(sys.path.remove, root)
        if hang: os.environ['GATE_FAKE_HANG'] = '1'; self.addCleanup(os.environ.pop, 'GATE_FAKE_HANG', None)
        module = __import__(mod); loader = unittest.TestLoader()
        tests = loader.loadTestsFromModule(module)
        suite = parallel.ParallelSuite(tests, parallel.module_classes(module, loader), workers, budget=budget, stall=stall, module=mod, path=root)
        result = unittest.TestResult(); err = io.StringIO(); real = sys.stderr; sys.stderr = err
        try: suite.run(result)
        finally: sys.stderr = real
        return result, err.getvalue()

    def test_every_outcome_comes_back_as_in_one_process(self):
        result, said = self.run_fake()
        fails = [t.id() for t, _ in result.failures]
        self.assertTrue(any(i.endswith('Broken.test_fails') for i in fails)); self.assertTrue(any('test_c' in i for i in fails))
        self.assertTrue(any("'worker' != 'parent'" in text for _, text in result.failures))
        errors = [t.id() for t, _ in result.errors]
        self.assertTrue(any(i.endswith('Broken.test_errors') for i in errors))
        self.assertTrue(any('setUpClass' in i and 'no fixture' in text for (t, text), i in zip(result.errors, errors)))
        self.assertFalse(any(i.endswith('test_never') for i in errors))   # a class whose setUpClass failed: its tests are not run, as before
        self.assertEqual([r for _, r in result.skipped], ['not here'])
        self.assertIn('done in', said); self.assertIn('Slowest classes', said)

    def test_a_stuck_test_is_named_stopped_and_the_rest_of_its_class_still_runs(self):
        result, said = self.run_fake(hang=True, stall=3)
        stuck = [(t.id(), text) for t, text in result.errors if t.id().endswith('Stuck.test_hangs')]
        self.assertEqual(len(stuck), 1); self.assertIn('No progress for', stuck[0][1])
        self.assertIn('no progress for', said)
        ran = {t for t, _ in result.errors + result.failures}
        self.assertFalse(any(t.id().endswith('Stuck.test_after') for t in ran))   # test_after ran on another worker and passed
        self.assertGreaterEqual(result.testsRun, 8)

    def test_a_class_starts_from_the_database_as_it_was(self):
        import types, store
        clean = parallel._CleanStart(types.SimpleNamespace(store=store))
        if clean.saved is None: self.skipTest('PostgreSQL: the classes share one database')
        names = lambda: {p['name'] for p in store.list_projects()}
        before = names(); left = 'Left behind ' + os.urandom(3).hex(); store.create_project(left); self.assertIn(left, names())
        clean.again(); self.assertEqual(names(), before)
        kept = store.create_project(left)['id']; self.assertEqual(store.get_project(kept)['name'], left)   # and it goes on working
        clean.again(); self.assertEqual(names(), before)

    def test_a_failed_class_setup_is_named(self):
        self.assertEqual(str(parallel._Reported('setUpClass (hub_tests.x_cases.XTests)', 'error', '', 0)), 'setUpClass (hub_tests.x_cases.XTests)')
        self.assertEqual(str(parallel._Reported('hub_tests.x_cases.XTests.test_a', 'ok', '', 0)), 'test_a (hub_tests.x_cases.XTests)')

    def test_the_budget_ends_the_run_with_what_never_ran(self):
        result, said = self.run_fake(hang=True, budget=4, stall=100, workers=1)
        budget = [text for t, text in result.errors if t.id().endswith('parallel.budget')]
        self.assertEqual(len(budget), 1); self.assertIn('ran out of its 4 s budget', budget[0]); self.assertIn('Still running', budget[0])
        self.assertIn('budget of 4 s used up', said)

    def test_order_and_worker_count(self):
        classes = {'Alpha': ['a'], 'Many': ['a'] * 9, 'Suite': ['a'], 'Zed': ['a'], 'Big': ['a']}   # one-process order: by name
        self.assertEqual(parallel.plan(classes, {'Suite': 50, 'Big': 90}), ['Big', 'Suite', 'Alpha', 'Many', 'Zed'])
        self.assertEqual(parallel.workers_wanted({'AIHUB_TEST_SERIAL': '1'}), 1)
        self.assertEqual(parallel.workers_wanted({'AIHUB_TEST_WORKERS': '3'}), 3)
        self.assertEqual(parallel.workers_wanted({'AIHUB_TEST_WORKERS': 'lots'}), max(2, min(6, os.cpu_count() or 2)))
        self.assertEqual(parallel.workers_wanted({'AIHUB_TEST_WORKERS': '99'}), 16)

    def test_test_hub_hands_the_run_to_the_workers_unless_told_not_to(self):
        import test_hub
        loader = unittest.TestLoader(); empty = unittest.TestSuite()
        with unittest.mock.patch.dict(os.environ, {'AIHUB_TEST_IN_WORKER': '', 'AIHUB_TEST_WORKERS': '3'}):
            got = test_hub.load_tests(loader, empty, 'test_hub.py')
        self.assertIsInstance(got, parallel.ParallelSuite); self.assertEqual(got.workers, 3); self.assertIn('EndToEnd', got.classes)
        with unittest.mock.patch.dict(os.environ, {'AIHUB_TEST_WORKERS': '1'}):
            self.assertIs(test_hub.load_tests(loader, empty, 'test_hub.py'), empty)


class DeployStepsTests(unittest.TestCase):
    """Saved, pulled, tested and live for each home, and the step that failed (hub 1.159.0, hubstore/deploy_steps.py)."""
    def setUp(self):
        from hub_tests.fixtures import store, save, tag
        self.store, self.save, self.tag = store, save, tag

    def homed(self):
        st = self.store; p = st.create_project('Steps ' + self.tag())['id']; self.save(p, {'a.txt': '1'})
        d = st.tokens_create('home-' + self.tag())['id']; st.home_set(p, d); return p, d

    def run_task(self, d, status, out):
        t = self.store.tasks_claim(d)[0]; self.store.tasks_report(d, t['id'], status, out)

    def test_an_older_gate_out_of_time_shows_tests_failed_with_why(self):
        p, d = self.homed()
        out = ('Pulled revision 0 -> 1\n....\nTraceback (most recent call last):\nsubprocess.TimeoutExpired: Command \'(\'docker\', \'run\', \'--rm\', '
               '\'ai-hub-test-runtime\', \'python\', \'-m\', \'unittest\', \'discover\')\' timed out after 600 seconds\nexit status 1')
        self.run_task(d, 'failed', out)
        st = self.store.deploy_status(p); [h] = st['homes']
        self.assertEqual([(x['step'], x['state']) for x in h['steps']], [('saved', 'done'), ('pulled', 'done'), ('tested', 'failed'), ('live', 'failed')])
        self.assertEqual(h['failed_step'], 'tests: out of time after 600 s'); self.assertIn('Failed at tests: out of time after 600 s.', st['message'])
        got = self.store.deploy_pipelines()['projects']; mine = [x for x in got if x['project'] == p][0]
        self.assertEqual((mine['state'], mine['homes'][0]['failed_step']), ('failed', 'tests: out of time after 600 s'))

    def test_the_new_gate_lines_and_a_documentation_only_save(self):
        p, d = self.homed()
        self.run_task(d, 'done', 'Pulled revision 0 -> 1\nAIHUB-STEP snapshot done revision 1\nAIHUB-STEP tests skipped documentation only\n'
                                 'AIHUB-STEP live done revision 1, documentation only\n')
        [h] = self.store.deploy_status(p)['homes']
        self.assertEqual([(x['step'], x['state'], x['detail']) for x in h['steps']][2:],
                         [('tested', 'skipped', 'documentation only'), ('live', 'done', '')])
        self.assertEqual(h['failed_step'], '')

    def test_staging_failure_names_staging_and_tests_passed(self):
        from hubstore import deploy_steps
        log = 'AIHUB-STEP tests running\nAIHUB-STEP tests passed 212 s\nAIHUB-STEP image built\nAIHUB-STEP staging running\nAIHUB-STEP staging failed\n'
        got = deploy_steps.pipeline(5, dict(state='failed', pulled_revision=5), log)
        self.assertEqual([x['state'] for x in got['steps']], ['done', 'done', 'passed', 'failed']); self.assertEqual(got['failed_step'], 'staging')
        old = deploy_steps.pipeline(5, dict(state='live', live_revision=5), 'Ran 2109 tests in 546.3s\n\nOK\nStaging passed: health\nDeployed revision 5')
        self.assertEqual([x['state'] for x in old['steps']], ['done', 'done', 'passed', 'done'])
        noisy = ('AIHUB-STEP snapshot done revision 1\nAIHUB-STEP staging failed\nRan 30 tests in 0.4s\n\nOK\n'   # the gate's own tests print these
                 'AIHUB-STEP snapshot done revision 9\nAIHUB-STEP tests passed 57 s\nAIHUB-STEP staging failed\n')
        got = deploy_steps.pipeline(9, dict(state='failed', pulled_revision=9), noisy, 9)
        self.assertEqual(got['failed_step'], 'staging'); self.assertEqual(got['steps'][2]['detail'], '57 s')
        got = deploy_steps.pipeline(9, dict(state='live', live_revision=9), 'AIHUB-STEP snapshot done revision 1\nAIHUB-STEP staging failed\n', 9)
        self.assertEqual(got['failed_step'], '')   # step lines from tests before the gate's own snapshot line are not read
        waiting = deploy_steps.pipeline(6, dict(state='waiting', pulled_revision=5), '')
        self.assertEqual([x['state'] for x in waiting['steps']], ['done', 'waiting', 'waiting', 'waiting'])

    def test_a_deploy_under_way_runs_one_step_and_what_comes_after_waits(self):
        from hubstore import deploy_steps
        at = 'AIHUB-STEP snapshot done revision 6\n'
        for pulled, log, want in (
                (5, '', ['done', 'running', 'waiting', 'waiting']),   # it has only just started
                (6, '', ['done', 'done', 'running', 'waiting']),
                (6, at + 'AIHUB-STEP tests running\n', ['done', 'done', 'running', 'waiting']),
                (5, at + 'AIHUB-STEP tests running\n', ['done', 'done', 'running', 'waiting']),   # its tests run, so it has it
                (6, at + 'AIHUB-STEP tests failed\n', ['done', 'done', 'failed', 'waiting']),
                (6, at + 'AIHUB-STEP tests passed 57 s\n', ['done', 'done', 'passed', 'running']),
                (6, at + 'AIHUB-STEP tests skipped documentation only\n', ['done', 'done', 'skipped', 'running'])):
            got = deploy_steps.pipeline(6, dict(state='deploying', pulled_revision=pulled), log, 6)
            self.assertEqual(([x['state'] for x in got['steps']], got['failed_step']), (want, ''), log)
        p, d = self.homed(); self.store.tasks_claim(d); st = self.store.deploy_status(p); [h] = st['homes']   # as Home reads it, the computer at work
        self.assertEqual((st['state'], [(x['step'], x['state']) for x in h['steps']]),
                         ('deploying', [('saved', 'done'), ('pulled', 'running'), ('tested', 'waiting'), ('live', 'waiting')]))
