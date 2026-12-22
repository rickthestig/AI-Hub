"""aihub-1.58.0 (hub 1.120.0): an OpenCode attempt whose model's provider fails (Vibe Bridge answering 402 when out of credits, a limit,
an outage) tries the project's fallback models in order, from Settings, Infrastructure. No provider, credentials or Docker."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from aihubclient import project_worker as pw, tasks
from aihubclient.worker_failures import WorkerExit, _provider_trouble, _plan_trouble, _stall_trouble
import threading, time

FLASH, MISTRAL, GLM = pw.LOW, *pw.MEDIUM
CODEX, SONNET, OPUS = pw.PLAN_MODELS
DEFAULT = dict(on='provider', chains={MISTRAL: [FLASH], GLM: [FLASH]})


def board_task(plan=DEFAULT, **extra):
    env = dict(medium=GLM)
    if plan is not None:
        env['fallback'] = plan
    return dict(dict(id='t1', prompt='Do it', worker_tier='medium', environment=env), **extra)


def refused(code='upstream 402', model=GLM):
    error = WorkerExit(f'OpenCode task failed for {model} (1, worker exit). 2 provider responses, last diagnostic: {code}')
    error.provider_problem = code
    return error


DONE = ('OpenCode deeprelay/deepseek-v4.1-flash | source revision 3\nWorker report (unverified)\nAll done', 'the patch', 3)


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.hub = MagicMock()
        for name in ('_report', '_check_lease'):
            stub = patch.object(tasks, name)
            stub.start()
            self.addCleanup(stub.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        pw._out.clear()   # aihub-1.69.0: providers remembered as out stay in the process
        self.addCleanup(pw._out.clear)
        pw._good.clear()   # aihub-1.71.0: and the model that last worked
        self.addCleanup(pw._good.clear)

    def attempt(self, task, results, review=None):
        with patch.object(pw, '_run', side_effect=results) as run:
            try:
                out = pw._run_falling_back(self.hub, task, self.folder, {}, review)
            except RuntimeError as e:
                out = e
        return out, [pw.model_for(c.args[1], {}) for c in run.call_args_list], run

    def test_vibe_out_of_credits_falls_back_to_deepseek_flash(self):
        out, models, run = self.attempt(board_task(), [refused(), DONE])
        self.assertEqual(models, [GLM, FLASH])
        answer, patch_text, revision = out
        self.assertEqual((patch_text, revision), ('the patch', 3))
        self.assertTrue(answer.startswith('OpenCode deeprelay/deepseek-v4.1-flash | source revision 3\n'
                                          'Fell back from vibe/glm-5.3 (upstream 402) to deeprelay/deepseek-v4.1-flash.\n'))
        self.assertIn('All done', answer)
        self.assertIs(run.call_args_list[1].args[2], self.folder)   # the same task folder, so the patch is where the save looks

    def test_a_review_falls_back_too(self):
        review = (3, 'the diff')
        out, models, run = self.attempt(board_task(model=''), [refused('upstream 503'), DONE], review)
        self.assertEqual(models, [GLM, FLASH])
        self.assertEqual(run.call_args_list[1].args[4], review)

    def test_older_hub_or_off_does_not_fall_back(self):
        for plan in (None, dict(on='off', chains={GLM: [FLASH]}), 'yes', dict(on='provider', chains='all')):
            out, models, _ = self.attempt(board_task(plan), [refused(), DONE])
            self.assertIsInstance(out, WorkerExit, msg=plan)
            self.assertEqual(models, [GLM], msg=plan)

    def test_only_provider_trouble_falls_back_by_default(self):
        limit = WorkerExit('OpenCode task failed for vibe/glm-5.3 (1, worker exit). gateway request limit reached')
        limit.provider_problem = ''
        for error in (limit, RuntimeError('Worker output included a session credential.'), RuntimeError('Task lease expired or revoked')):
            out, models, _ = self.attempt(board_task(), [error, DONE])
            self.assertIs(out, error)
            self.assertEqual(models, [GLM])

    def test_any_failed_run_falls_back_when_asked(self):
        plan = dict(on='any', chains={GLM: [FLASH]})
        plain = WorkerExit('OpenCode task failed for vibe/glm-5.3 (1, worker exit). 3 provider responses, last diagnostic: upstream 200')
        for error in (plain, RuntimeError('OpenCode stack failed to start (exit 1). Check local images.')):
            out, models, _ = self.attempt(board_task(plan), [error, DONE])
            self.assertEqual(models, [GLM, FLASH])
            self.assertIn('Fell back from vibe/glm-5.3 (failed)', out[0])
        out, models, _ = self.attempt(board_task(plan), [RuntimeError('Worker output included a session credential.'), DONE])
        self.assertEqual(models, [GLM])

    def test_a_chain_goes_in_order_and_the_last_error_names_the_earlier_ones(self):
        plan = dict(on='provider', chains={GLM: [MISTRAL, FLASH]})
        out, models, _ = self.attempt(board_task(plan), [refused(), refused('upstream 429', MISTRAL), refused('transport', FLASH)])
        self.assertEqual(models, [GLM, MISTRAL, FLASH])
        self.assertIsInstance(out, WorkerExit)
        self.assertEqual(out.provider_problem, 'transport')
        self.assertIn('Tried before it: vibe/glm-5.3 (upstream 402); vibe/mistral-large-4 (upstream 429).', str(out))

    def test_chains_are_cleaned(self):
        task = board_task(dict(on='provider', chains={GLM: ['gpt-5', GLM, FLASH, FLASH, MISTRAL, 'x']}))
        self.assertEqual(pw.fallback_models(task, GLM), [FLASH, MISTRAL])
        self.assertEqual(pw.fallback_models(board_task(), FLASH), [])   # DeepSeek Flash falls back to nothing by default

    def test_an_explicit_model_falls_back_too(self):
        out, models, _ = self.attempt(board_task(model='glm-5.3', worker_tier='low'), [refused(), DONE])
        self.assertEqual(models, [GLM, FLASH])

    def test_a_bad_model_setting_raises_the_first_error(self):
        error = RuntimeError('Invalid Vibe Bridge medium model')
        with patch.object(pw, '_run', side_effect=[error, DONE]) as run:
            with self.assertRaises(RuntimeError) as caught:
                pw._run_falling_back(self.hub, dict(board_task(), environment=dict(medium='x', fallback=DEFAULT)), self.folder, {})
        self.assertIs(caught.exception, error)
        self.assertEqual(run.call_count, 1)

    # aihub-1.68.0 (hub 1.139.0): one chain by provider, with Codex and Claude Code in it
    def chain(self, steps, on='provider'):
        return dict(on=on, chains={GLM: [FLASH]}, steps=steps, providers=dict(pw.PROVIDERS))

    def test_one_chain_skips_a_provider_that_already_failed(self):
        plan = self.chain([[MISTRAL], [CODEX], [SONNET, OPUS, FLASH]])
        self.assertEqual(pw.fallback_models(board_task(plan), GLM), [MISTRAL, CODEX, SONNET, OPUS, FLASH])
        # GLM 5.3 ran out of Vibe credits, so Mistral Large 4 (also Vibe Bridge) is skipped; Codex hits its limit; Claude Sonnet works
        out, models, _ = self.attempt(board_task(plan), [refused(), refused('plan limit reached', CODEX), DONE])
        self.assertEqual(models, [GLM, CODEX, SONNET])
        self.assertIn('Fell back from vibe/glm-5.3 (upstream 402), then codex/default (plan limit reached) to claude/sonnet.', out[0])

    def test_the_last_step_tries_each_of_its_models(self):
        plan = self.chain([[CODEX], [SONNET, OPUS, FLASH]])
        out, models, _ = self.attempt(board_task(plan), [refused(), refused('no sign-in available', CODEX),
                                                         refused('plan service failed', SONNET), refused('transport', FLASH)])
        self.assertEqual(models, [GLM, CODEX, SONNET, FLASH])   # Opus is Claude too, and Claude already failed
        self.assertIn('Tried before it: vibe/glm-5.3 (upstream 402); codex/default (no sign-in available); claude/sonnet '
                      '(plan service failed).', str(out))
        tasks._report.assert_any_call(self.hub, 't1', 'running', 'Codex failed (no sign-in available); trying Claude Sonnet')

    def test_any_mode_does_not_skip_a_provider_for_a_plain_failure(self):
        plain = WorkerExit('OpenCode task failed for vibe/glm-5.3 (1, worker exit). 3 provider responses, last diagnostic: upstream 200')
        out, models, _ = self.attempt(board_task(self.chain([[MISTRAL], [FLASH]], 'any')), [plain, DONE])
        self.assertEqual(models, [GLM, MISTRAL])

    def test_the_selected_model_is_left_out_of_the_chain(self):
        plan = self.chain([[FLASH], [GLM]])
        self.assertEqual(pw.fallback_models(board_task(plan), GLM), [FLASH])
        self.assertEqual(pw.fallback_models(board_task(dict(plan, on='off')), GLM), [])
        self.assertEqual(pw.fallback_models(board_task(dict(plan, steps=['gpt-5', [CODEX, 'x'], 3])), GLM), [CODEX])

    def test_plan_trouble_from_the_end_of_a_run(self):
        self.assertEqual(_plan_trouble("ERROR: You've hit your usage limit. Try again in 3 hours."), 'plan limit reached')
        self.assertEqual(_plan_trouble('API Error: 429 {"type":"rate_limit_error"}'), 'plan limit reached')
        self.assertEqual(_plan_trouble('Invalid API key · Please run /login'), 'plan sign-in refused')
        self.assertEqual(_plan_trouble('', 'unexpected status 401 Unauthorized'), 'plan sign-in refused')
        self.assertEqual(_plan_trouble('API Error: 529 {"type":"overloaded_error"}'), 'plan service failed')
        self.assertEqual(_plan_trouble('stream disconnected before completion'), 'plan service failed')
        self.assertEqual(_plan_trouble('FAILED tests/test_api.py::test_500 - assert 500 == 200'), '')
        self.assertEqual(_plan_trouble(None), '')

    def test_a_provider_that_ran_out_is_skipped_by_the_next_attempts(self):
        """aihub-1.69.0: GLM 5.3 got a Vibe 402; the next attempt here starts on DeepSeek Flash instead of asking Vibe again."""
        plan = self.chain([[FLASH], [CODEX]])
        out, models, _ = self.attempt(board_task(plan), [refused(), DONE])
        self.assertEqual(models, [GLM, FLASH])
        self.assertEqual(pw.providers_out(), {'mistral'})
        out, models, _ = self.attempt(board_task(plan), [DONE])
        self.assertEqual(models, [FLASH])
        self.assertIn('Fell back from vibe/glm-5.3 (ran out earlier) to deeprelay/deepseek-v4.1-flash.', out[0])
        # DeepSeek Flash fails too: Mistral is not asked again, Codex is
        out, models, _ = self.attempt(board_task(plan), [refused('upstream 429', FLASH), DONE])
        self.assertEqual(models, [FLASH, CODEX])
        self.assertEqual(pw.providers_out(), {'mistral', 'deeprelay'})

    def test_with_every_provider_out_nothing_runs_and_it_says_when(self):
        """aihub-1.71.0 (hub 1.143.0): with every route out, no provider known to refuse is asked; the error says when to try again."""
        plan = self.chain([[FLASH]])
        for provider in ('mistral', 'deeprelay'):
            pw._mark_out(provider, 'upstream 402')
        out, models, _ = self.attempt(board_task(plan), [DONE])
        self.assertEqual(models, [])
        self.assertIsInstance(out, pw.RoutesOut)
        self.assertIn('out of usage', str(out))
        self.assertIn('The next try here is after', str(out))

    def test_only_lasting_trouble_is_remembered_and_only_for_a_while(self):
        pw._mark_out('mistral', 'upstream 503')
        pw._mark_out('claude', 'plan service failed')
        self.assertEqual(pw.providers_out(), set())
        pw._mark_out('mistral', 'upstream 402', now=time.time() - pw.OUT_FOR - 1)
        self.assertEqual(pw.providers_out(), set())
        pw._mark_out('codex', 'plan limit reached')
        self.assertEqual(pw.providers_out(), {'codex'})
        # an older hub's per-model chains: nothing is skipped up front
        pw._mark_out('mistral', 'upstream 402')
        out, models, _ = self.attempt(board_task(), [DONE])
        self.assertEqual(models, [GLM])

    def test_when_opencode_sits_after_the_provider_refused(self):
        log = lambda *lines: '\n'.join('HUB_GATEWAY '+line for line in lines)
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 402', 'local 402')), ('upstream 402', 60))
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 503', 'local 503')), ('upstream 503', 180))
        self.assertEqual(_stall_trouble(log(*['accepted', 'upstream 429', 'local 429'] * 6)), ('upstream 429', 0))
        # aihub-1.70.1: a 429 is a refusal; a lone one stops the run after 20 seconds, two in a row at once (no eleven retries)
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 429', 'local 429')), ('upstream 429', 20))
        self.assertEqual(_stall_trouble(log(*['accepted', 'upstream 429', 'local 429'] * 2)), ('upstream 429', 0))
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 402', 'local 402', 'accepted', 'upstream 403')), ('upstream 403', 0))
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 503', 'accepted', 'upstream 429')), ('upstream 429', 20))
        self.assertEqual(_stall_trouble(log(*['accepted', 'upstream 503'] * 2)), ('upstream 503', 180))
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 429', 'accepted', 'upstream 200', 'accepted', 'upstream 429')),
                         ('upstream 429', 20))
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 402', 'local 402', 'accepted')), ('', 0))   # asked again
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 402', 'accepted', 'upstream 200')), ('', 0))
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 402', 'budget', 'local 429')), ('', 0))
        self.assertEqual(_stall_trouble(log('accepted', 'upstream 400', 'local 400')), ('', 0))
        self.assertEqual(_stall_trouble(''), ('', 0))

    def test_the_monitor_stops_a_run_that_sits_after_a_refusal(self):
        logs = '\n'.join('HUB_GATEWAY '+x for x in ['accepted', 'upstream 402', 'local 402'] * 6)
        calls, done = [], threading.Event()
        def run(args, deadline):
            calls.append(args[0])
            if args[0] == 'kill':
                done.set()
            return 0, logs, ''
        stalled = []
        with patch.object(pw, 'MONITOR_EVERY', 0.01):
            with pw._monitor(self.hub, dict(id='t1'), run, GLM, 40, None, None, stalled):
                self.assertTrue(done.wait(5))
        self.assertEqual(stalled, ['upstream 402'])
        self.assertIn('kill', calls)
        # a run whose last request is still out, or a plan run, is left alone
        for model, text in ((GLM, logs + '\nHUB_GATEWAY accepted'), (CODEX, logs)):
            calls, stalled = [], []
            def quiet(args, deadline, text=text):
                calls.append(args[0])
                return 0, text, ''
            with patch.object(pw, 'MONITOR_EVERY', 0.01):
                with pw._monitor(self.hub, dict(id='t1'), quiet, model, 40, None, None, stalled):
                    time.sleep(0.2)
            self.assertEqual(stalled, [])
            self.assertNotIn('kill', calls)

    def test_provider_trouble_from_the_gateway_log(self):
        log = lambda *lines: '\n'.join('HUB_GATEWAY '+line for line in lines)
        self.assertEqual(_provider_trouble(log('accepted', 'upstream 402')), 'upstream 402')
        # aihub-1.61.1: what the gateway really prints, its own "local" line after each failed provider answer
        self.assertEqual(_provider_trouble(log('accepted', 'upstream 402', 'local 402')), 'upstream 402')
        self.assertEqual(_provider_trouble(log('accepted', 'upstream 200', 'accepted', 'upstream 402', 'local 402')), 'upstream 402')
        self.assertEqual(_provider_trouble(log('upstream 402', 'local 402', 'upstream 200')), '')
        self.assertEqual(_provider_trouble(log('accepted', 'transport', 'local 502')), 'transport')
        self.assertEqual(_provider_trouble(log('upstream 400', 'local 400')), '')
        self.assertEqual(_provider_trouble(log('upstream 429', 'local 429', 'budget', 'local 403')), '')
        self.assertEqual(_provider_trouble(log('upstream 402', 'upstream 200')), '')
        self.assertEqual(_provider_trouble(log('upstream 429', 'budget')), '')
        self.assertEqual(_provider_trouble(log('transport')), 'transport')
        self.assertEqual(_provider_trouble(log('upstream 503')), 'upstream 503')
        self.assertEqual(_provider_trouble(log('upstream 400')), '')
        self.assertEqual(_provider_trouble(log('local 403')), '')
        self.assertEqual(_provider_trouble(''), '')
        self.assertEqual(_provider_trouble(None), '')


if __name__ == '__main__':
    unittest.main()
