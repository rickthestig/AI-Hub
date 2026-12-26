"""The agent board on a computer (client aihub-1.27.0, hub 1.61.0): the Stop hook sends what the agent last did, a quick task runs the model it
names when the agent here offers it, and the Claude status line tells the hub how much usage is left, now and then. Client aihub-1.29.0 (hub
1.64.0) reports the agents it finds and the models each offers. No network, no real agents."""
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import tasks


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        (self.root / '.aihub').mkdir()
        (self.root / '.aihub' / 'state.json').write_text(json.dumps({'project': 'proj-1', 'revision': 0, 'manifest': {}}))
        self.calls = []
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        stack.enter_context(patch.object(aihub, '_NO_ARG', set()))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stack = stack

    def fake(self, old_hub=False):
        def api(op, _retries=True, _timeout=60, **args):
            self.calls.append((op, args))
            if old_hub and 'result' in args:
                raise RuntimeError("agent_status_report() got an unexpected keyword argument 'result'")
            return {}
        return api

    def test_stopped_sends_the_result_and_only_then(self):
        with patch.object(aihub, 'api', side_effect=self.fake()):
            aihub.report_status(self.root, 'claude', 'working', 's-1', 'Fix the page', result='ignored while working')
            aihub.report_status(self.root, 'claude', 'stopped', 's-1', result='Changed app.py; tests pass.\n' + 'x' * 5000)
        working, stopped = (args for op, args in self.calls if op == 'agent_status_report')
        self.assertNotIn('result', working)
        self.assertTrue(stopped['result'].startswith('Changed app.py; tests pass.'))
        self.assertEqual(len(stopped['result']), 4000)

    def test_an_older_hub_still_gets_the_report_without_it(self):
        with patch.object(aihub, 'api', side_effect=self.fake(old_hub=True)):
            aihub.report_status(self.root, 'claude', 'stopped', 's-2', result='Done.')
        sent = [args for op, args in self.calls if op == 'agent_status_report']
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[1]['state'], 'stopped')
        self.assertNotIn('result', sent[1])

    def test_the_stop_hook_passes_the_final_answer(self):
        with patch.object(aihub, 'api', side_effect=self.fake()), patch.object(aihub, 'remember_folder'), \
             patch.object(aihub, 'push', lambda *a, **k: None), patch.object(aihub, 'report_tokens', lambda *a, **k: None):
            aihub.hook('claude', {'cwd': str(self.root), 'session_id': 'abc', 'last_assistant_message': 'Fixed the login bug.'})
        stopped = [args for op, args in self.calls if op == 'agent_status_report' and args['state'] == 'stopped']
        self.assertEqual(stopped[0]['result'], 'Fixed the login bug.')


def fake_ms(models):
    reg = {'claude': {'name': 'Claude Code', 'bin': 'claude', 'models': models, 'headless': ['-p', '{prompt}']},
           'codex': {'name': 'Codex', 'bin': 'codex', 'headless': ['exec', '{prompt}']}}
    return reg, (lambda spec, entry, prompt: [spec['bin'], prompt] + (['--model', entry['model']] if entry.get('model') else []))


class ModelTests(unittest.TestCase):
    def test_the_model_a_task_names_goes_first_when_the_agent_offers_it(self):
        reg, argv = fake_ms(['opus', 'sonnet', 'haiku'])
        conf = {'chain': [{'agent': 'claude', 'model': 'opus'}]}
        resolve = lambda agent: modelswitch.resolve_model(reg[agent], ['sonnet'])
        with patch.object(modelswitch, 'list_models', lambda spec: spec.get('models')):
            out = tasks.candidates({'agent': 'claude', 'model': 'sonnet'}, {}, conf, reg, argv, resolve=resolve)
        self.assertEqual(out[:2], [{'agent': 'claude', 'model': 'sonnet'}, {'agent': 'claude', 'model': 'opus'}])

    def test_an_unknown_model_or_none_keeps_the_old_order(self):
        reg, argv = fake_ms(['opus'])
        conf = {'chain': [{'agent': 'claude', 'model': 'opus'}]}
        before = tasks.candidates({'agent': 'claude'}, {}, conf, reg, argv)
        with patch.object(modelswitch, 'list_models', lambda spec: spec.get('models')):
            after = tasks.candidates({'agent': 'claude', 'model': 'gpt nine'}, {}, conf, reg, argv,
                                     resolve=lambda agent: modelswitch.resolve_model(reg[agent], ['gpt nine']))
        self.assertEqual(before, after)
        broken = tasks.candidates({'agent': 'claude', 'model': 'x'}, {}, conf, reg, argv, resolve=lambda agent: 1 / 0)
        self.assertEqual(before, broken)   # a listing that fails never stops the task

    def test_execute_runs_the_model_the_board_asked_for(self):
        reg, argv = fake_ms(['opus', 'sonnet'])
        ran, envs = [], []
        ms = types.SimpleNamespace(load_config=lambda: {'chain': []}, registry=lambda conf: reg, headless_argv=argv,
                                   resolve_model=lambda spec, hints: next((m for m in spec.get('models') or [] if m in hints), ''),
                                   entry_label=lambda entry, reg: entry['agent'] + ':' + entry['model'], OUT_OF_USAGE=tasks.re.compile('usage limit'))
        temp = Path(tempfile.mkdtemp())
        with patch.object(aihub, 'CONFIG', temp / 'config.json'), patch.object(tasks, '_report', lambda *a, **k: None), \
             patch.object(tasks, 'run_agent', lambda a, cwd, minutes, env=None: (ran.append(a), envs.append(env), (0, 'answer', ''))[2]), \
             patch.dict('os.environ', {'ENABLE_CLAUDEAI_MCP_SERVERS': ''}):
            tasks.os.environ.pop('ENABLE_CLAUDEAI_MCP_SERVERS')
            answer = tasks.execute(aihub.HERE, {'id': 't1', 'agent': 'claude', 'model': 'sonnet', 'prompt': 'Do it', 'from_label': 'Board'}, {}, ms)
        self.assertTrue(answer.startswith('answer'))
        self.assertEqual(ran[0][-2:], ['--model', 'sonnet'])
        self.assertEqual(envs[0]['ENABLE_CLAUDEAI_MCP_SERVERS'], 'false')   # client aihub-1.40.1: not the claude.ai account's connectors


class UsageLeftTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        (self.temp / 'config.json').write_text('{}')
        self.sent = []
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        stack.enter_context(patch.object(aihub, 'CONFIG', self.temp / 'config.json'))
        stack.enter_context(patch.object(modelswitch, 'STATE_DIR', self.temp / 'state'))
        self.answer = None
        def api(op, _retries=True, _timeout=60, **args):
            self.sent.append((op, args, _retries, _timeout))
            if self.answer: raise self.answer
            return {'saved': True}
        stack.enter_context(patch.object(aihub, 'api', side_effect=api))

    def metrics(self, used, resets=2000000000):
        return modelswitch.usage_metrics({'rate_limits': {'five_hour': {'used_percentage': used, 'resets_at': resets},
                                                          'seven_day': {'used_percentage': 120}}, 'context_window': {'remaining_percentage': 50}})

    def test_reports_now_and_then_and_when_a_meter_moves(self):
        self.assertTrue(modelswitch.report_usage_left(self.metrics(40), now=1000))
        op, args, retries, timeout = self.sent[0]
        self.assertEqual((op, args['agent'], retries, timeout), ('usage_left_report', 'claude', False, 2))
        self.assertEqual(args['meters'], {'five_hour': {'left': 60.0, 'resets_at': 2000000000.0}, 'seven_day': {'left': 0.0, 'resets_at': None}})
        self.assertFalse(modelswitch.report_usage_left(self.metrics(45), now=1200))    # small change, too soon
        self.assertFalse(modelswitch.report_usage_left(self.metrics(70), now=1030))    # big change, but within a minute
        self.assertTrue(modelswitch.report_usage_left(self.metrics(55), now=1200))     # moved 15 points
        self.assertTrue(modelswitch.report_usage_left(self.metrics(56), now=1200 + modelswitch.USAGE_LEFT_EVERY))
        self.assertEqual(len(self.sent), 3)

    def test_an_older_hub_is_left_alone_for_a_day_and_offline_is_quiet(self):
        self.answer = RuntimeError('Unknown operation: usage_left_report')
        self.assertTrue(modelswitch.report_usage_left(self.metrics(40), now=1000))
        self.assertFalse(modelswitch.report_usage_left(self.metrics(90), now=1000 + 3600))
        self.answer = OSError('offline')
        self.assertTrue(modelswitch.report_usage_left(self.metrics(90), now=1000 + 86401))
        self.assertEqual(len(self.sent), 2)

    def test_nothing_without_a_hub_key_or_meters(self):
        (self.temp / 'config.json').unlink()
        self.assertFalse(modelswitch.report_usage_left(self.metrics(40), now=1000))
        (self.temp / 'config.json').write_text('{}')
        self.assertFalse(modelswitch.report_usage_left({'context': {'left': 50, 'resets_at': None}}, now=1000))
        self.assertEqual(self.sent, [])

    def test_the_status_line_reports_and_still_prints_when_it_fails(self):
        self.answer = RuntimeError('boom')
        payload = json.dumps({'session_id': 's', 'cwd': str(self.temp), 'rate_limits': {'five_hour': {'used_percentage': 30}}})
        out = io.StringIO()
        with patch.object(modelswitch, 'LOW_DIR', self.temp / 'low'), patch.object(modelswitch, 'load_config', return_value={'low_percent': 5, 'watch': []}), \
             patch.object(sys, 'stdin', io.StringIO(payload)), contextlib.redirect_stdout(out):
            modelswitch.cmd_statusline(types.SimpleNamespace())
        self.assertIn('5h 70% left', out.getvalue())
        self.assertEqual(self.sent[0][0], 'usage_left_report')


class CatalogTests(unittest.TestCase):
    """Client aihub-1.29.0 (hub 1.64.0): the computer tells the hub which agents it has and the models each offers, so the board can pick its
    leader and its workers from them and send work only where the agent (and the model) is. It no longer reports developer tools."""
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp()).resolve()
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        stack.enter_context(patch.object(aihub, 'CONFIG', self.temp / 'config.json'))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.sent = []

    def found(self, *agents):
        reg = modelswitch.registry({})
        return [(k, reg[k], '/usr/bin/' + k) for k in agents]

    def test_installed_agents_go_with_their_models_and_whether_they_run_unattended(self):
        reg = modelswitch.registry({})
        def models(spec):
            return {'OpenCode': ['opencode/deepseek-v4-flash-free', 'vibe/mistral-large-4', 'vibe/glm-5.3']}.get(spec['name'], spec.get('models'))
        with patch.object(modelswitch, 'load_config', return_value={}), patch.object(modelswitch, 'detect', return_value=self.found('claude', 'opencode', 'kimi')), \
             patch.object(modelswitch, 'list_models', side_effect=models), patch.object(modelswitch, 'agent_bin', side_effect=lambda spec: '/usr/bin/' + spec['bin']):
            got = aihub.agent_catalog()
        self.assertEqual(got['claude'], {'name': 'Claude Code', 'models': ['opus', 'sonnet', 'haiku', 'fable', 'mythos'], 'unattended': True})
        self.assertEqual(got['opencode']['models'], ['opencode/deepseek-v4-flash-free', 'vibe/mistral-large-4', 'vibe/glm-5.3'])
        self.assertEqual(got['kimi'], {'name': 'Kimi Code', 'models': [], 'unattended': False})   # no headless command: it cannot take a task alone
        with patch.object(aihub, 'fingerprint', return_value='0' * 64):   # a test computer may have no machine id and no config.json
            self.assertNotIn('tools', aihub.device_info())
        self.assertFalse(hasattr(aihub, 'found_tools'))

    def test_the_catalog_stays_within_what_the_hub_takes(self):
        with patch.object(modelswitch, 'load_config', return_value={}), patch.object(modelswitch, 'detect', return_value=self.found('opencode')), \
             patch.object(modelswitch, 'list_models', return_value=['m%d' % n for n in range(600)] + ['x' * 200, 'bad\nname', 'm1']):
            got = aihub.agent_catalog()
        self.assertEqual(len(got['opencode']['models']), 400)
        self.assertTrue(all(len(m) <= 120 and m.isprintable() for m in got['opencode']['models']))
        bad = {'Upper': {'name': 'X', 'bin': 'x', 'prompt': None, 'model': None}}
        with patch.object(modelswitch, 'load_config', return_value={}), patch.object(modelswitch, 'detect', return_value=[('Upper', bad['Upper'], '/x')]):
            self.assertEqual(aihub.agent_catalog(), {})   # a name the hub would refuse is left out, not sent
        with patch.object(modelswitch, 'detect', side_effect=OSError('no')):
            self.assertEqual(aihub.agent_catalog(), {})

    def test_report_sends_on_change_or_daily_and_goes_quiet_on_an_older_hub(self):
        cat = {'claude': {'name': 'Claude Code', 'models': ['opus'], 'unattended': True}}
        def api(op, _retries=True, _timeout=60, **args):
            self.sent.append((op, args)); return {'saved': 1}
        clock = [1000000.0]
        with patch.object(aihub, 'agent_catalog', side_effect=lambda: json.loads(json.dumps(cat))), patch.object(aihub, 'api', side_effect=api), \
             patch.object(aihub.time, 'time', side_effect=lambda: clock[0]):
            self.assertEqual(aihub.report_agent_models(), cat)
            self.assertEqual(self.sent, [('agent_models_report', {'agents': cat})])
            self.assertIsNone(aihub.report_agent_models())          # looked less than an hour ago
            clock[0] += 3700
            self.assertIsNone(aihub.report_agent_models())          # looked again, nothing changed: not sent
            self.assertEqual(len(self.sent), 1)
            cat['codex'] = {'name': 'Codex', 'models': [], 'unattended': True}
            clock[0] += 3700
            self.assertIn('codex', aihub.report_agent_models())     # changed: sent
            clock[0] += 90000
            self.assertIsNotNone(aihub.report_agent_models())       # a day later: sent again
            self.assertEqual(len(self.sent), 3)
            self.assertIsNotNone(aihub.report_agent_models(force=True))
        def old(op, _retries=True, _timeout=60, **args):
            raise RuntimeError('Unknown operation: agent_models_report')
        with patch.object(aihub, 'agent_catalog', return_value={'x': {}}), patch.object(aihub, 'api', side_effect=old), \
             patch.object(aihub.time, 'time', side_effect=lambda: clock[0]):
            clock[0] += 4000
            self.assertIsNone(aihub.report_agent_models())
            clock[0] += 4000
            with patch.object(aihub, 'agent_catalog', side_effect=AssertionError('quiet for a day')):
                self.assertIsNone(aihub.report_agent_models())
        def down(op, _retries=True, _timeout=60, **args):
            raise RuntimeError('Hub unreachable')
        with patch.object(aihub, 'agent_catalog', return_value={'y': {}}), patch.object(aihub, 'api', side_effect=down):
            self.assertIsNone(aihub.report_agent_models(force=True))   # never raises; tries again at the next check-in
            self.assertEqual(json.loads((self.temp / 'agent-models.json').read_text())['looked'], 0)

    def test_a_hub_that_changed_is_told_anew(self):
        """Client aihub-1.98.0: a hub drops what it does not know yet (`thinks` before 1.268.0), so the newer one is told at once, not a day later."""
        clock = [1000000.0]; api = lambda op, _retries=True, _timeout=60, **args: self.sent.append(op) or {'saved': 1}
        with patch.object(aihub, 'agent_catalog', return_value={'claude': {'thinks': True}}), patch.object(aihub, 'api', side_effect=lambda *a, **k: api(*a, **k)), patch.object(aihub.time, 'time', side_effect=lambda: clock[0]):
            for version, sent in (('1.265.0', 1), ('1.265.0', 1), ('1.268.0', 2), ('1.268.0', 2), ('', 2), ('1.268.0', 2), ('1.265.0', 3)):
                clock[0] += 60; aihub.report_agent_models(version=version); self.assertEqual(len(self.sent), sent, version)
            with patch.object(aihub, 'api', side_effect=RuntimeError('Hub unreachable')): clock[0] += 60; self.assertIsNone(aihub.report_agent_models(version='1.268.0'))
            clock[0] += 60; self.assertIsNotNone(aihub.report_agent_models(version='1.268.0'))   # it is told when it is back

    def test_codex_models_come_from_its_own_settings(self):
        home = self.temp / 'codex'; home.mkdir()
        (home / 'config.toml').write_text('model = "gpt-5.5"\nmodel_provider = "openai"\n# model = "commented"\n[profiles.sol]\nmodel = "gpt-sol"\n'
                                          'review_model = "x"\n', encoding='utf-8')
        (home / 'models_cache.json').write_text(json.dumps({'models': [{'slug': 'gpt-5.5'}, {'slug': 'gpt-5.5-mini', 'other': {'slug': 'o9'}}]}))
        self.assertEqual(modelswitch.codex_models(home), ['gpt-5.5', 'gpt-sol', 'gpt-5.5-mini', 'o9'])
        self.assertEqual(modelswitch.codex_models(self.temp / 'none'), [])
        with patch.dict('os.environ', {'CODEX_HOME': str(home)}), patch.object(modelswitch, 'load_config', return_value={'discover_models': False}):
            self.assertEqual(modelswitch.list_models(modelswitch.registry({})['codex'])[:2], ['gpt-5.5', 'gpt-sol'])   # never this computer's codex

    def test_a_task_names_an_exact_model_for_an_agent_without_a_full_list(self):
        reg = modelswitch.registry({})
        with patch.object(modelswitch, 'list_models', return_value=['gpt-5.5']):
            self.assertEqual(tasks.wanted_model(modelswitch, reg['codex'], 'gpt sol'), '')          # a hint it cannot match: its usual model
            self.assertEqual(tasks.wanted_model(modelswitch, reg['codex'], 'gpt-sol'), 'gpt-sol')   # an exact id goes through as given
            self.assertEqual(tasks.wanted_model(modelswitch, reg['codex'], '5.5'), 'gpt-5.5')
        with patch.object(modelswitch, 'list_models', return_value=['opencode/deepseek-v4-flash-free']):
            self.assertEqual(tasks.wanted_model(modelswitch, reg['opencode'], 'deepseek flash free'), 'opencode/deepseek-v4-flash-free')
            self.assertEqual(tasks.wanted_model(modelswitch, reg['opencode'], 'qwen-coder'), '')   # OpenCode lists every model: no guessing
        self.assertEqual(tasks.wanted_model(modelswitch, reg['claude'], 'fable'), 'fable')
        self.assertEqual(tasks.wanted_model(modelswitch, reg['claude'], 'claude-sonnet-4-5'), 'claude-sonnet-4-5')
        self.assertEqual(tasks.wanted_model(modelswitch, reg['amp'], 'x-1'), '')   # no --model flag at all


if __name__ == '__main__':
    unittest.main()
