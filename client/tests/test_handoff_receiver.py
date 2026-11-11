"""Receiver behavior without network, real notifications, or startup changes."""
import contextlib
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch


HANDOFF = {'id': 'incoming-1', 'project': 'demo', 'project_name': 'Demo', 'from_label': 'Other PC'}


class ReceiverTests(unittest.TestCase):
    def test_windows_popup_is_detached_and_deduplicated(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]), \
             patch.object(aihub, 'receiver_options', return_value={'mode': 'notify'}), \
             patch.object(aihub.sys, 'platform', 'win32'), \
             patch.object(aihub, 'receiver_spawn') as spawn:
            seen = set()
            aihub.announce_handoffs(seen)
            aihub.announce_handoffs(seen)
            spawn.assert_called_once()
            self.assertEqual(spawn.call_args.args[0][-4:], ['receive', '--id', 'incoming-1', '--ask'])

    def test_auto_opens_without_question_and_off_does_not_poll(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]) as api, \
             patch.object(aihub, 'receiver_options', return_value={'mode': 'auto'}) as options, \
             patch.object(aihub, 'receiver_spawn') as spawn:
            aihub.announce_handoffs(set())
            self.assertEqual(spawn.call_args.args[0][-3:], ['receive', '--id', 'incoming-1'])
            api.reset_mock(); options.return_value = {'mode': 'off'}
            aihub.announce_handoffs(set())
            api.assert_not_called()

    def test_spawn_failure_does_not_suppress_retry(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]), \
             patch.object(aihub, 'receiver_options', return_value={'mode': 'auto'}), \
             patch.object(aihub, 'receiver_spawn', side_effect=OSError('cannot launch')):
            seen = set()
            with self.assertRaises(OSError): aihub.announce_handoffs(seen)
            self.assertEqual(seen, set())

    def test_accept_popup_opens_background_pickup_with_local_agent_choice(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]), \
             patch.object(aihub, 'receiver_message', return_value=True) as popup, \
             patch.object(aihub, 'receiver_options', return_value={'agent': 'codex'}), \
             patch.object(modelswitch, 'load_config', return_value={'launch_mode': 'desktop'}), \
             patch.object(modelswitch, 'main') as pickup:
            aihub.receive_handoff('incoming-1', ask=True)
            popup.assert_called_once()
            pickup.assert_called_once_with(['pickup', '--id', 'incoming-1', '--background', '--agent', 'codex'])

    def test_decline_or_already_claimed_does_not_open(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]) as api, \
             patch.object(aihub, 'receiver_message', return_value=False), \
             patch.object(modelswitch, 'main') as pickup:
            aihub.receive_handoff('incoming-1', ask=True)
            api.return_value = []
            aihub.receive_handoff('incoming-1')
            pickup.assert_not_called()

    def test_open_failure_shows_windows_error(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]), \
             patch.object(aihub.sys, 'platform', 'win32'), \
             patch.object(modelswitch, 'load_config', return_value={'launch_mode': 'terminal'}), \
             patch.object(aihub, 'receiver_message') as popup:
            with self.assertRaisesRegex(RuntimeError, 'desktop launch mode'):
                aihub.receive_handoff('incoming-1')
            self.assertIn('Could not open', popup.call_args.args[0])

    def test_windows_install_preserves_local_actions_and_registers_login(self):
        registry = types.SimpleNamespace(HKEY_CURRENT_USER=1, REG_SZ=1,
                                         CreateKey=MagicMock(), SetValueEx=MagicMock())
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(aihub, 'AGENT_CONFIG', Path(temp) / 'agent.json'), \
             patch.object(aihub, 'CONFIG', Path(temp) / 'config.json'), \
             patch.object(aihub.sys, 'platform', 'win32'), \
             patch.dict(sys.modules, {'winreg': registry}), \
             patch.object(aihub, 'receiver_python', return_value='pythonw.exe'), \
             patch.object(aihub, 'receiver_spawn') as spawn, \
             contextlib.redirect_stdout(io.StringIO()):
            aihub.save(aihub.AGENT_CONFIG, {'projects': {'demo': {'dir': temp}}, 'other': 'preserved'})
            aihub.install_agent('auto')
            conf = aihub.load(aihub.AGENT_CONFIG)
            self.assertEqual(conf['handoffs']['mode'], 'auto')
            self.assertEqual(conf['other'], 'preserved')
            self.assertIn('demo', conf['projects'])
            registry.SetValueEx.assert_called_once()
            self.assertIn('agent --background', registry.SetValueEx.call_args.args[-1])
            spawn.assert_called_once()

    def test_popup_flags_and_yes_response(self):
        user32 = types.SimpleNamespace(MessageBoxW=MagicMock(return_value=6))
        import ctypes
        with patch.object(ctypes, 'windll', types.SimpleNamespace(user32=user32), create=True):
            self.assertTrue(aihub.receiver_message('Ready?', question=True))
            self.assertEqual(user32.MessageBoxW.call_args.args[-1], 0x10024)

    def test_windows_single_instance_guard_releases_handle(self):
        import ctypes
        kernel = types.SimpleNamespace(CreateMutexW=MagicMock(return_value=123), CloseHandle=MagicMock())
        with patch.object(aihub.sys, 'platform', 'win32'), \
             patch.object(ctypes, 'WinDLL', return_value=kernel, create=True), \
             patch.object(ctypes, 'get_last_error', return_value=183, create=True) as error, \
             patch.object(aihub, 'agent_loop') as loop:
            aihub.agent()
            loop.assert_not_called()
            kernel.CloseHandle.assert_called_once_with(123)
            error.return_value = 0
            aihub.agent(once=True)
            loop.assert_called_once_with(True, 30)

    def test_background_pickup_works_without_console_or_known_folder(self):
        handoff = {**HANDOFF, 'revision': 1, 'agent': 'codex', 'note': 'continue', 'created': 1794000000.0}
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(modelswitch, 'PROJECTS_FILE', Path(temp) / 'projects.json'), \
             patch.object(modelswitch.Path, 'home', return_value=Path(temp)), \
             patch.object(modelswitch, 'known_folder', return_value=None), \
             patch.object(sys, 'stdin', None), \
             patch.object(modelswitch, 'load_config', return_value={'launch_mode': 'desktop', 'chain': []}), \
             patch.object(modelswitch, 'detect', return_value=[('codex', modelswitch.AGENTS['codex'], 'codex://')]), \
             patch.object(aihub, 'api', side_effect=lambda op, **kw: [handoff] if op=='handoffs_pending' else handoff), \
             patch.object(aihub, 'pull'), patch.object(modelswitch, 'start_agent', return_value=0) as start, \
             patch('builtins.input', side_effect=AssertionError('must not prompt')), contextlib.redirect_stdout(io.StringIO()):
            modelswitch.main(['pickup', '--id', 'incoming-1', '--background'])
            start.assert_called_once()
            self.assertEqual(start.call_args.args[3], Path(temp) / 'ai-hub-projects' / 'demo')

    def test_windowless_worker_preserves_config_and_captures_diagnostics(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(aihub, 'CONFIG', Path(temp) / 'other config.json'), \
             patch.object(aihub.sys, 'platform', 'win32'), \
             patch.object(aihub, 'receiver_python', return_value='pythonw.exe'), \
             patch.object(aihub.subprocess, 'Popen') as popen:
            argv = aihub.receiver_argv('receive', '--id', 'incoming-1')
            self.assertEqual(argv[2:4], ['--config', str(aihub.CONFIG.resolve())])
            aihub.receiver_spawn(argv)
            kwargs = popen.call_args.kwargs
            self.assertEqual(kwargs['creationflags'], 0x08000200)
            self.assertEqual(Path(kwargs['stderr'].name), Path(temp) / 'receiver.log')

    def test_missing_background_target_does_not_claim_request(self):
        handoff = {**HANDOFF, 'agent': 'codex'}
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(modelswitch, 'known_folder', return_value=Path(temp)), \
             patch.object(sys, 'stdin', None), \
             patch.object(modelswitch, 'load_config', return_value={'launch_mode': 'desktop', 'chain': []}), \
             patch.object(modelswitch, 'detect', return_value=[]), \
             patch.object(aihub, 'api', return_value=[handoff]) as api:
            with self.assertRaisesRegex(RuntimeError, 'request remains pending'):
                modelswitch.main(['pickup', '--id', 'incoming-1', '--background'])
            self.assertEqual([call.args[0] for call in api.call_args_list], ['handoffs_pending'])


if __name__ == '__main__':
    unittest.main()
