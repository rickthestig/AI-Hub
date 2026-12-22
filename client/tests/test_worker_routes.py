"""aihub-1.71.0 (hub 1.143.0, Docker P0 "Resume on the last working model" and its regression drill): the model that last worked for the
same work is remembered across attempts and receiver restarts and tried first after a provider failure; the chain is not replayed from the
top; a provider that ran out is not asked again during its cooldown, even after a restart; nothing leaks to another project, role or chain;
a code failure is not an outage; with every route out the task waits with a reason and a time. No provider, credentials or Docker."""
from pathlib import Path
import json
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import project_worker as pw, tasks
from aihubclient.worker_failures import WorkerExit

A, B = pw.MEDIUM   # Mistral Large 4, GLM 5.3 (both Vibe Bridge)
FLASH = pw.LOW
CODEX, SONNET, OPUS = pw.PLAN_MODELS


def plan(steps, on='provider'):
    return dict(on=on, chains={}, steps=steps, providers=dict(pw.PROVIDERS))


def board_task(steps, project='p1', **extra):
    return dict(dict(id='t1', prompt='Do it', worker_tier='medium', project=project,
                     environment=dict(medium=A, fallback=plan(steps))), **extra)


def refused(model, code='upstream 402'):
    error = WorkerExit(f'OpenCode task failed for {model} (1, worker exit). last diagnostic: {code}')
    error.provider_problem = code
    return error


def done(model):
    return (f'OpenCode {model} | source revision 3\nAll done', 'the patch', 3)


class RouteTests(unittest.TestCase):
    def setUp(self):
        for name in ('_report', '_check_lease'):
            stub = patch.object(tasks, name)
            stub.start()
            self.addCleanup(stub.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.hub = MagicMock()
        self.hub.CONFIG = self.dir / 'config.json'
        self.restart()
        self.addCleanup(self.restart)

    def restart(self):
        """What a receiver restart forgets: everything in memory."""
        pw._out.clear()
        pw._good.clear()
        pw._routes['file'] = None

    def attempt(self, task, results, review=None):
        with patch.object(pw, '_run', side_effect=results) as run:
            try:
                out = pw._run_falling_back(self.hub, task, self.dir, {}, review)
            except RuntimeError as e:
                out = e
        return out, [pw.model_for(c.args[1], {}) for c in run.call_args_list]

    def test_the_drill_a_fails_b_works_restart_b_fails_c_works(self):
        steps = [[B], [CODEX], [SONNET]]   # A (Mistral) is the selected model; B shares its provider, so Codex is "B" in effect
        t = board_task(steps)
        out, models = self.attempt(t, [refused(A), done(CODEX)])
        self.assertEqual(models, [A, CODEX])   # GLM 5.3 skipped: same provider as Mistral
        self.assertEqual(pw.last_good(pw.route_key(t, 'work', pw.fallback_providers(t))), CODEX)
        saved = json.loads((self.dir / 'worker-routes.json').read_text())
        self.assertIn('mistral', saved['out'])
        self.assertIn(CODEX, [g[0] for g in saved['good'].values()])
        self.restart()
        # after the restart: Mistral is still cooling down and is not asked; Codex worked last, so it goes first
        out, models = self.attempt(t, [refused(CODEX, 'plan limit reached'), done(SONNET)])
        self.assertEqual(models, [CODEX, SONNET])
        self.assertNotIn(A, models)
        self.assertIn('Fell back from', out[0])
        self.restart()
        out, models = self.attempt(t, [done(SONNET)])
        self.assertEqual(models, [SONNET])   # Mistral and Codex both cooling down; Sonnet worked last

    def test_a_flaky_model_is_not_replayed_from_the_top(self):
        """GLM 5.3 fails for a passing reason (503, not remembered as out), Codex works: the next attempt after Mistral runs out starts on
        Codex, not on GLM again."""
        t = board_task([[B], [FLASH], [CODEX]])
        pw._mark_out('deeprelay', 'upstream 402')
        out, models = self.attempt(t, [refused(A), refused(B, 'upstream 503'), done(CODEX)])
        self.assertEqual(models, [A, CODEX])   # B shares Mistral's provider; Flash is out
        out, models = self.attempt(t, [done(CODEX)])
        self.assertEqual(models, [CODEX])

    def test_after_the_cooldown_the_selected_model_is_tried_again(self):
        t = board_task([[FLASH], [CODEX]])
        self.attempt(t, [refused(A), done(FLASH)])
        with pw._out_lock:
            pw._out['mistral'] = time.time() - 1   # its cooldown is over
        out, models = self.attempt(t, [done(A)])
        self.assertEqual(models, [A])

    def test_no_leak_to_another_project_role_or_chain(self):
        t = board_task([[FLASH], [CODEX], [SONNET]])
        pw._mark_out('deeprelay', 'upstream 402')
        self.attempt(t, [refused(A), refused(CODEX, 'plan limit reached'), done(SONNET)])
        pw._out.pop('codex')   # Codex is back
        out, models = self.attempt(board_task([[FLASH], [CODEX], [SONNET]], project='p2'), [done(CODEX)])
        self.assertEqual(models, [CODEX])   # another project: the chain's first live model, not p1's Sonnet
        out, models = self.attempt(t, [done(CODEX)], review=(3, 'diff'))
        self.assertEqual(models, [CODEX])   # a review of p1 keeps its own memory
        out, models = self.attempt(board_task([[CODEX], [SONNET], [FLASH]]), [done(CODEX)])
        self.assertEqual(models, [CODEX])   # a changed chain starts fresh
        out, models = self.attempt(t, [done(SONNET)])
        self.assertEqual(models, [SONNET])   # p1's own work still prefers Sonnet

    def test_a_code_failure_is_not_an_outage(self):
        t = board_task([[FLASH]])
        failing = WorkerExit('OpenCode task failed: tests failed')
        out, models = self.attempt(t, [failing])
        self.assertIs(out, failing)
        self.assertEqual(pw.providers_out(), set())
        self.assertFalse((self.dir / 'worker-routes.json').exists() and json.loads((self.dir / 'worker-routes.json').read_text())['out'])

    def test_every_route_out_waits_with_a_reason_and_a_time(self):
        t = board_task([[FLASH]])
        out, models = self.attempt(t, [refused(A), refused(FLASH, 'upstream 429')])
        self.assertEqual(models, [A, FLASH])
        self.assertIn('out of usage', str(out))
        self.assertIn('The next try here is after', str(out))
        self.restart()
        out, models = self.attempt(t, [done(A)])
        self.assertEqual(models, [])   # still cooling down after a restart: nothing runs
        self.assertIsInstance(out, pw.RoutesOut)
        self.assertGreater(out.next_try, time.time())

    def test_a_broken_routes_file_is_ignored(self):
        (self.dir / 'worker-routes.json').write_text('{"out": {"mistral": "soon"}, "good": {"k": ["not a model", 1]}}')
        out, models = self.attempt(board_task([[FLASH]]), [done(A)])
        self.assertEqual(models, [A])
        (self.dir / 'worker-routes.json').write_text('not json')
        self.restart()
        out, models = self.attempt(board_task([[FLASH]]), [done(A)])
        self.assertEqual(models, [A])


if __name__ == '__main__':
    unittest.main()
