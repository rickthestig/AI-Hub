"""Portal modes, hub alerts, unattended (headless) handoffs and the overflow route. No network, no real windows or processes."""
import contextlib
import io
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch

HANDOFF = {'id': 'h1', 'project': 'demo', 'project_name': 'Demo', 'from_label': 'Other PC', 'note': 'finish the parser', 'agent': '',
           'revision': 3, 'created': 0, 'my_state': ''}
MODELS = ['mistral/codestral-latest', 'mistral/mistral-large-4', 'mistral/mistral-large-4-0-8', 'mistral/deepseek-v4-1-flash-1017',
          'opencode/deepseek-v4.1-flash-free']


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        for target, name, value in ((aihub, 'CONFIG', self.temp / 'config.json'), (aihub, 'AGENT_CONFIG', self.temp / 'agent.json'),
                                    (modelswitch, 'SWITCH_CONFIG', self.temp / 'switch.json'), (modelswitch, 'STATE_DIR', self.temp / 'state'),
                                    (modelswitch, 'STATE_FILE', self.temp / 'state' / 'switch-state.json')):
            stack.enter_context(patch.object(target, name, value))
        stack.enter_context(patch.object(aihub, 'fingerprint', lambda: 'f' * 64))  # a container has no machine id and would read the device config
        self.spawn = stack.enter_context(patch.object(aihub, 'receiver_spawn', MagicMock()))  # never a real helper process
        self.message = stack.enter_context(patch.object(aihub, 'receiver_message', MagicMock(return_value=None)))  # never a real dialog
        stack.enter_context(contextlib.redirect_stdout(io.StringIO())); stack.enter_context(contextlib.redirect_stderr(io.StringIO()))


class ModeTests(Base):
    def test_portal_modes_are_applied_to_the_local_files_and_nothing_else_is_accepted(self):
        aihub.save(aihub.AGENT_CONFIG, {'projects': {'demo': {'dir': 'x'}}, 'handoffs': {'agent': 'codex'}})
        aihub.save(self.temp / 'switch.json', {'chain': [{'agent': 'codex', 'model': ''}]})
        self.assertEqual(len(aihub.apply_modes({'handoffs': 'auto', 'launch': 'terminal'})), 2)
        agent, switch = aihub.load(aihub.AGENT_CONFIG), aihub.load(self.temp / 'switch.json')
        self.assertEqual(agent['handoffs'], {'agent': 'codex', 'mode': 'auto'}); self.assertIn('demo', agent['projects'])
        self.assertEqual((switch['launch_mode'], switch['chain'][0]['agent']), ('terminal', 'codex'))
        self.assertEqual(aihub.apply_modes({'handoffs': 'auto', 'launch': 'terminal'}), [])  # already so: nothing rewritten
        self.assertEqual(aihub.apply_modes({'handoffs': 'run this', 'launch': ['x'], 'command': 'rm'}), [])
        self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['handoffs']['mode'], 'auto')
        info = aihub.device_info(); self.assertEqual((info['handoff_mode'], info['launch_mode']), ('auto', 'terminal'))

    def test_modes_work_without_any_local_files(self):
        self.assertEqual(len(aihub.apply_modes({'handoffs': 'off', 'launch': 'desktop'})), 2)
        self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['handoffs']['mode'], 'off')
        self.assertEqual(aihub.load(self.temp / 'switch.json'), {'launch_mode': 'desktop'})


class AlertTests(Base):
    def test_each_hub_alert_is_shown_once_and_again_after_it_cleared(self):
        alert = {'id': 'backup-failed', 'level': 'error', 'text': 'The last database backup failed', 'since': 1}
        with patch.object(aihub, 'api', return_value=[alert, {'broken': True}]) as api, patch.object(aihub, 'receiver_notice') as notice:
            aihub.show_alerts(); aihub.show_alerts()
            notice.assert_called_once(); self.assertIn('backup failed', notice.call_args.args[0])
            api.return_value = []; aihub.show_alerts(); api.return_value = [alert]; aihub.show_alerts()
            self.assertEqual(notice.call_count, 2)
            aihub.save(aihub.AGENT_CONFIG, {'projects': {}, 'alerts': {'mode': 'off'}}); api.reset_mock(); aihub.show_alerts(); api.assert_not_called()

    def test_older_hub_without_alerts_is_ignored(self):
        with patch.object(aihub, 'api', side_effect=RuntimeError('Unknown operation')), patch.object(aihub, 'receiver_notice') as notice:
            aihub.show_alerts(); notice.assert_not_called()

    def test_notice_never_blocks_the_loop(self):
        with patch.object(aihub.sys, 'platform', 'win32'):
            aihub.receiver_notice('hub down'); self.assertEqual(self.spawn.call_args.args[0][-3:], ['notice', '--text', 'hub down'])
        with patch.object(aihub.sys, 'platform', 'linux'), patch.object(aihub, 'receiver_gui_env'):
            aihub.receiver_notice('hub down'); self.message.assert_called_once_with('hub down')
        self.spawn.side_effect = OSError('no');
        with patch.object(aihub.sys, 'platform', 'win32'): aihub.receiver_notice('still fine')  # a failed notice is swallowed

    def test_hub_down_is_told_once_and_recovery_once(self):
        clock = [1000.0]; calls = {'n': 0}; notices = []
        def api(op, **kw):
            if op == 'device_register': return {}
            calls['n'] += 1
            if calls['n'] <= 30: raise RuntimeError('HTTP Error 530')
            if calls['n'] >= 34 and op == 'tasks_claim': raise KeyboardInterrupt  # end the loop
            return []
        def sleep(seconds): clock[0] += seconds
        with patch.object(aihub, 'api', side_effect=api), patch.object(aihub.time, 'time', lambda: clock[0]), patch.object(aihub.time, 'sleep', sleep), \
             patch.object(aihub, 'receiver_notice', notices.append), patch.object(aihub, 'show_alerts'):
            with self.assertRaises(KeyboardInterrupt): aihub.agent_loop(interval=30)
        self.assertEqual(len(notices), 2); self.assertIn('cannot be reached', notices[0]); self.assertIn('530', notices[0]); self.assertIn('reachable again', notices[1])


class HeadlessReceiverTests(Base):
    def test_marked_project_runs_unattended_without_a_question_and_only_once(self):
        aihub.save(aihub.AGENT_CONFIG, {'projects': {'demo': {'dir': str(self.temp), 'headless': True}}})
        with patch.object(aihub, 'api', return_value=[HANDOFF, {**HANDOFF, 'id': 'h2', 'project': 'other'}]), patch.object(aihub.sys, 'platform', 'linux'):
            seen = {}; aihub.announce_handoffs(seen); aihub.announce_handoffs(seen)
        tails = [c.args[0][-4:] for c in self.spawn.call_args_list]
        self.assertEqual(tails, [['receive', '--id', 'h1', '--headless'], ['receive', '--id', 'h2', '--ask']])

    def test_running_or_done_handoffs_are_not_started_again(self):
        aihub.save(aihub.AGENT_CONFIG, {'projects': {'demo': {'headless': True}}})
        for state in ('running', 'done'):
            with patch.object(aihub, 'api', return_value=[{**HANDOFF, 'my_state': state}]): aihub.announce_handoffs({})
        self.spawn.assert_not_called()

    def test_headless_receive_runs_the_headless_pickup_and_reports_only_failures(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]), patch.object(aihub, 'handoff_report') as report, patch.object(modelswitch, 'main') as main, \
             patch.object(aihub, 'receiver_notice') as notice:
            aihub.receive_handoff('h1', headless=True)
            main.assert_called_once_with(['pickup', '--id', 'h1', '--headless']); report.assert_not_called(); self.message.assert_not_called()
            main.side_effect = RuntimeError('Every model here is out of usage (Codex). Sent on to CRINGEUS.')
            with self.assertRaises(RuntimeError): aihub.receive_handoff('h1', headless=True)
            self.assertEqual(report.call_args.args[:2], ('h1', 'failed')); self.assertIn('Sent on to CRINGEUS', report.call_args.args[2]); notice.assert_called_once()

    def test_headless_command_marks_and_unmarks_the_project_without_claiming_home(self):
        aihub.save(self.temp / '.aihub' / 'state.json', {'project': 'demo', 'revision': 1, 'manifest': {}})
        with patch.object(aihub, 'api') as api:
            aihub.headless_set(self.temp, True)
            self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['projects']['demo'], {'dir': str(self.temp), 'headless': True})
            aihub.headless_set(self.temp, False); self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['projects']['demo'], {'dir': str(self.temp)})
            api.assert_not_called()


class HeadlessRunTests(Base):
    def setUp(self):
        super().setUp()
        self.root = self.temp / 'project'; aihub.save(self.root / '.aihub' / 'state.json', {'project': 'demo', 'revision': 3, 'manifest': {}})
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        stack.enter_context(patch.object(modelswitch, 'agent_bin', side_effect=lambda spec: '/bin/' + spec['bin'] if spec['bin'] in ('codex', 'claude', 'opencode') else None))
        stack.enter_context(patch.object(modelswitch, 'list_models', side_effect=lambda spec: MODELS if spec['bin'] == 'opencode' else None))
        stack.enter_context(patch.object(modelswitch, 'known_folder', return_value=self.root)); stack.enter_context(patch.object(modelswitch, 'remember'))
        stack.enter_context(patch.object(aihub, 'pull'))
        self.push = stack.enter_context(patch.object(aihub, 'push_merging'))
        self.report = stack.enter_context(patch.object(aihub, 'handoff_report'))
        self.sent = []
        def api(op, **kw):
            if op == 'handoffs_pending': return [HANDOFF]
            if op == 'handoff_create': self.sent.append(kw); return {'to_label': 'CRINGEUS (computer)'}
            return HANDOFF
        stack.enter_context(patch.object(aihub, 'api', side_effect=api))
        # Only count agent launches. Background probes share Python's subprocess module.
        from aihubclient import switch_handoffs
        self.run = MagicMock()
        runner = types.SimpleNamespace(**dict(vars(subprocess), run=self.run))
        stack.enter_context(patch.object(switch_handoffs, 'subprocess', runner))

    def conf(self, **extra):
        aihub.save(modelswitch.SWITCH_CONFIG, {'chain': [{'agent': 'codex', 'model': ''}, {'agent': 'claude', 'model': 'sonnet'}], **extra})

    def done(self, code, out=''): return types.SimpleNamespace(returncode=code, stdout=out)

    def test_model_names_are_resolved_loosely_in_order(self):
        spec = modelswitch.AGENTS['opencode']
        self.assertEqual(modelswitch.resolve_model(spec, ['mistral large 4', 'deepseek 4.1 flash']), 'mistral/mistral-large-4')
        self.assertEqual(modelswitch.resolve_model(spec, ['gpt 9', 'deepseek 4.1 flash']), 'opencode/deepseek-v4.1-flash-free')
        self.assertEqual(modelswitch.resolve_model(spec, ['mistral/codestral-latest']), 'mistral/codestral-latest')
        self.assertEqual(modelswitch.resolve_model(spec, ['nothing like it', '']), ''); self.assertEqual(modelswitch.resolve_model(modelswitch.AGENTS['codex'], ['x']), '')

    def test_command_lines(self):
        a = modelswitch.AGENTS
        self.assertEqual(modelswitch.headless_argv(a['opencode'], {'agent': 'opencode', 'model': 'mistral/mistral-large-4'}, 'P'),
                         ['/bin/opencode', 'run', '-m', 'mistral/mistral-large-4', '--auto', 'P'])
        self.assertEqual(modelswitch.headless_argv(a['codex'], {'agent': 'codex', 'model': ''}, 'P'), ['/bin/codex', 'exec', '--sandbox', 'workspace-write', '--skip-git-repo-check', 'P'])
        self.assertEqual(modelswitch.headless_argv(a['claude'], {'agent': 'claude', 'model': 'sonnet'}, 'P')[:4], ['/bin/claude', '--model', 'sonnet', '-p'])
        self.assertEqual(modelswitch.headless_argv(a['codex'], {'agent': 'codex', 'model': 'gpt-5'}, 'P')[:4], ['/bin/codex', 'exec', '-m', 'gpt-5'])
        self.assertIsNone(modelswitch.headless_argv(a['aider'], {'agent': 'aider'}, 'P'))  # no headless form, or not installed

    def test_run_saves_the_result_and_tells_the_sender(self):
        self.conf(); self.run.return_value = self.done(0, 'parser finished\nall tests pass\n')
        modelswitch.main(['pickup', '--id', 'h1', '--headless'])
        argv = self.run.call_args.args[0]; self.assertEqual(argv[:5], ['/bin/codex', 'exec', '--sandbox', 'workspace-write', '--skip-git-repo-check']); self.assertIn('unattended', argv[5])
        self.assertIn('AI Hub saves this folder to the hub by itself when you stop: do not push, sync or upload it yourself', argv[5])
        self.assertEqual(Path(self.run.call_args.kwargs['cwd']), self.root); self.assertEqual(self.run.call_args.kwargs['stdin'], subprocess.DEVNULL)
        self.assertEqual([c.args[1] for c in self.report.call_args_list], ['running', 'done']); self.assertIn('all tests pass', self.report.call_args.args[2])
        self.push.assert_called_once(); self.assertIn('Unattended handoff run by Codex', self.push.call_args.args[1]); self.assertEqual(self.push.call_args.args[2], 'finish the parser')
        self.assertIn('parser finished', (self.root / '.aihub' / 'headless-h1.log').read_text(encoding='utf-8')); self.assertEqual(self.sent, [])

    def test_out_of_usage_moves_to_the_next_model_and_a_real_failure_stops(self):
        self.conf(); self.run.side_effect = [self.done(1, 'Error: usage limit reached, try again at 5pm'), self.done(0, 'done by claude')]
        modelswitch.main(['pickup', '--id', 'h1', '--headless'])
        self.assertEqual([c.args[0][0] for c in self.run.call_args_list], ['/bin/codex', '/bin/claude']); self.assertEqual(self.report.call_args.args[1], 'done')
        self.run.reset_mock(); self.run.side_effect = [self.done(2, 'SyntaxError in parser.py')]
        with self.assertRaisesRegex(RuntimeError, 'ended with status 2'): modelswitch.main(['pickup', '--id', 'h1', '--headless'])
        self.assertEqual(self.run.call_count, 1); self.assertEqual(self.sent, [])  # the task failed: other models are not burned on it
        self.run.reset_mock(); self.run.side_effect = subprocess.TimeoutExpired('codex', 5, output='half way')
        with self.assertRaisesRegex(RuntimeError, 'stopped after'): modelswitch.main(['pickup', '--id', 'h1', '--headless'])

    def test_all_models_out_sends_the_task_to_the_overflow_computer(self):
        self.conf(overflow={'to': 'CRINGEUS', 'agent': 'opencode'}); self.run.return_value = self.done(1, '429 Too Many Requests: rate limit')
        with self.assertRaisesRegex(RuntimeError, 'out of usage.*Sent on to CRINGEUS'): modelswitch.main(['pickup', '--id', 'h1', '--headless'])
        self.assertEqual(self.run.call_count, 2); self.assertEqual(len(self.sent), 1)
        self.assertEqual((self.sent[0]['to'], self.sent[0]['agent'], self.sent[0]['project_id']), ('CRINGEUS', 'opencode', 'demo')); self.assertIn('finish the parser', self.sent[0]['note'])
        self.conf(); self.sent.clear()
        with self.assertRaises(modelswitch.OutOfUsage): modelswitch.main(['pickup', '--id', 'h1', '--headless'])
        self.assertEqual(self.sent, [])  # no overflow computer set: nothing is sent anywhere

    def test_receiving_computer_tries_its_preferred_models_in_order(self):
        self.conf(handoff_models={'opencode': ['mistral large 4', 'deepseek 4.1 flash']})
        self.run.side_effect = [self.done(1, 'quota exceeded'), self.done(0, 'done')]
        with patch.object(aihub, 'api', side_effect=lambda op, **kw: [{**HANDOFF, 'agent': 'opencode'}] if op == 'handoffs_pending' else {**HANDOFF, 'agent': 'opencode'}):
            modelswitch.main(['pickup', '--id', 'h1', '--headless'])
        self.assertEqual([c.args[0][:4] for c in self.run.call_args_list], [['/bin/opencode', 'run', '-m', 'mistral/mistral-large-4'], ['/bin/opencode', 'run', '-m', 'opencode/deepseek-v4.1-flash-free']])
        self.assertIn('deepseek-v4.1-flash-free', self.report.call_args.args[2])

    def test_overflow_and_handoff_model_commands(self):
        self.conf(); modelswitch.main(['overflow', '--to', 'CRINGEUS'])
        self.assertEqual(aihub.load(modelswitch.SWITCH_CONFIG)['overflow'], {'to': 'CRINGEUS', 'agent': 'opencode'})
        modelswitch.main(['handoff-model', 'opencode', 'mistral large 4', 'deepseek 4.1 flash'])
        self.assertEqual(aihub.load(modelswitch.SWITCH_CONFIG)['handoff_models'], {'opencode': ['mistral large 4', 'deepseek 4.1 flash']})
        modelswitch.main(['overflow', '--off']); modelswitch.main(['handoff-model', 'opencode'])
        saved = aihub.load(modelswitch.SWITCH_CONFIG); self.assertNotIn('overflow', saved); self.assertEqual(saved['handoff_models'], {})
        with self.assertRaisesRegex(RuntimeError, 'Unknown agent'): modelswitch.main(['handoff-model', 'nope', 'x'])


if __name__ == '__main__':
    unittest.main()
