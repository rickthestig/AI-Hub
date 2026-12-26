"""Receiver behavior without network, real notifications, or startup changes."""
import contextlib
import hashlib
import io
import os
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


HANDOFF = {'id': 'incoming-1', 'project': 'demo', 'project_name': 'Demo', 'from_label': 'Other PC'}


class FakePopen:
    """Stands in for subprocess.Popen in a desktop question (client aihub-1.33.0 starts the question and watches it). Each script entry is one
    process: (exit code, what it prints), ('hang', what it prints) for a question nobody answers, or an exception to raise on start."""
    def __init__(self, script):
        self.script, self.calls, self.killed = list(script), [], []

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return FakeProc(self, argv, step if isinstance(step, tuple) else (step, ''))


class FakeProc:
    def __init__(self, owner, argv, step):
        self.owner, self.argv, self.code = owner, argv, step[0]
        self.stdout, self.returncode = io.StringIO(step[1]), None

    def wait(self, timeout=None):
        if self.code == 'hang':
            import time
            time.sleep(min(timeout or 0, 0.01))
            raise subprocess.TimeoutExpired(self.argv, timeout)
        self.returncode = self.code
        return self.code

    def poll(self):
        return None if self.code == 'hang' else self.code

    def kill(self):
        self.owner.killed.append(self.argv)
        self.code = -9


class ReceiverTests(unittest.TestCase):
    def test_windows_popup_is_detached_and_deduplicated(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]), \
             patch.object(aihub, 'receiver_options', return_value={'mode': 'notify'}), \
             patch.object(aihub.sys, 'platform', 'win32'), \
             patch.object(aihub, 'receiver_spawn') as spawn:
            seen = {}
            aihub.announce_handoffs(seen)
            aihub.announce_handoffs(seen)
            spawn.assert_called_once()
            self.assertEqual(spawn.call_args.args[0][-4:], ['receive', '--id', 'incoming-1', '--ask'])

    def test_auto_opens_without_question_and_off_does_not_poll(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]) as api, \
             patch.object(aihub, 'receiver_options', return_value={'mode': 'auto'}) as options, \
             patch.object(aihub, 'receiver_spawn') as spawn:
            aihub.announce_handoffs({})
            self.assertEqual(spawn.call_args.args[0][-3:], ['receive', '--id', 'incoming-1'])
            api.reset_mock(); options.return_value = {'mode': 'off'}
            aihub.announce_handoffs({})
            api.assert_not_called()

    def test_spawn_failure_does_not_suppress_retry(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]), \
             patch.object(aihub, 'receiver_options', return_value={'mode': 'auto'}), \
             patch.object(aihub, 'receiver_spawn', side_effect=OSError('cannot launch')):
            seen = {}
            with self.assertRaises(OSError): aihub.announce_handoffs(seen)
            self.assertEqual(seen, {})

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
             patch.object(modelswitch, 'main', side_effect=RuntimeError('request remains pending')), \
             patch.object(aihub, 'receiver_message') as popup:
            with self.assertRaisesRegex(RuntimeError, 'remains pending'):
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
        with patch.object(ctypes, 'windll', types.SimpleNamespace(user32=user32), create=True), \
             patch.object(aihub.sys, 'platform', 'win32'):
            self.assertTrue(aihub.receiver_message('Ready?', question=True))
            self.assertEqual(user32.MessageBoxW.call_args.args[-1], 0x10024)

    def test_linux_notification_asks_and_opens_instead_of_only_notifying(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]), \
             patch.object(aihub, 'receiver_options', return_value={'mode': 'notify'}), \
             patch.object(aihub.sys, 'platform', 'linux'), \
             patch.object(aihub, 'receiver_spawn') as spawn:
            seen = {}
            aihub.announce_handoffs(seen)
            aihub.announce_handoffs(seen)
            spawn.assert_called_once()
            self.assertEqual(spawn.call_args.args[0][-4:], ['receive', '--id', 'incoming-1', '--ask'])

    def test_linux_question_uses_notification_action_then_dialog(self):
        with patch.object(aihub.sys, 'platform', 'linux'), \
             patch.object(aihub.shutil, 'which', side_effect=lambda name: '/usr/bin/' + name), \
             patch.object(aihub.subprocess, 'run', return_value=types.SimpleNamespace(returncode=0, stdout='')) as run:
            with patch.object(aihub.subprocess, 'Popen', FakePopen([(0, '7\nopen\n')])) as popen:
                self.assertTrue(aihub.receiver_message('Ready?', question=True))
                self.assertIn('--action=open=Open', popen.calls[0])
                self.assertEqual(popen.calls[0][:2], ['notify-send', '-p'])  # prints its id, so it can be taken down
            with patch.object(aihub.subprocess, 'Popen', FakePopen([(0, '7\n')])):  # dismissed
                self.assertFalse(aihub.receiver_message('Ready?', question=True))
            # notify-send without -p, then without --action, then zenity Yes
            with patch.object(aihub.subprocess, 'Popen', FakePopen([(1, ''), (1, ''), (0, '')])) as popen:
                self.assertTrue(aihub.receiver_message('Ready?', question=True))
                self.assertNotIn('-p', popen.calls[1])
                self.assertEqual(popen.calls[-1][0], 'zenity')
            with patch.object(aihub.subprocess, 'Popen', FakePopen([(1, ''), (1, ''), (1, '')])):  # zenity No
                self.assertFalse(aihub.receiver_message('Ready?', question=True))
            run.reset_mock()
            self.assertFalse(aihub.receiver_message('Broken'))  # error message: one plain notification
            self.assertNotIn('--wait', run.call_args.args[0])

    def test_a_click_on_the_notification_itself_says_yes(self):
        """mako (Omarchy, Sway) shows no buttons: a click on the notification is its "default" action, and it must count as Open (aihub-1.23.0)."""
        with patch.object(aihub.sys, 'platform', 'linux'), \
             patch.object(aihub.shutil, 'which', side_effect=lambda name: '/usr/bin/' + name):
            with patch.object(aihub.subprocess, 'Popen', FakePopen([(0, '3\ndefault\n')])) as popen:
                self.assertTrue(aihub.receiver_message('Ready?', question=True))
                self.assertIn('--action=default=Open', popen.calls[0])
            with patch.object(aihub.subprocess, 'Popen', FakePopen([(0, '3\nlater\n')])):
                self.assertFalse(aihub.receiver_message('Ready?', question=True))

    def test_whether_a_question_can_reach_a_screen(self):
        with patch.object(aihub.sys, 'platform', 'linux'), patch.object(aihub, 'receiver_gui_env'), \
             patch.object(aihub.shutil, 'which', side_effect=lambda name: '/usr/bin/' + name if name == 'zenity' else None):
            with patch.dict(aihub.os.environ, {'DISPLAY': '', 'WAYLAND_DISPLAY': ''}):
                self.assertFalse(aihub.receiver_can_ask())  # a server: no desktop session
            with patch.dict(aihub.os.environ, {'DISPLAY': '', 'WAYLAND_DISPLAY': 'wayland-0'}):
                self.assertTrue(aihub.receiver_can_ask())
        with patch.object(aihub.sys, 'platform', 'linux'), patch.object(aihub, 'receiver_gui_env'), \
             patch.object(aihub.shutil, 'which', return_value=None), patch.dict(aihub.os.environ, {'DISPLAY': ':0'}):
            self.assertFalse(aihub.receiver_can_ask())  # a desktop, but nothing to ask with
        with patch.object(aihub.sys, 'platform', 'win32'):
            self.assertTrue(aihub.receiver_can_ask())

    def test_linux_open_failure_is_shown_and_service_borrows_session_display(self):
        shown = types.SimpleNamespace(returncode=0, stdout='DISPLAY=:1\nPATH=/bin\nWAYLAND_DISPLAY=wayland-0\n')
        with patch.object(aihub, 'api', return_value=[HANDOFF]), \
             patch.object(aihub.sys, 'platform', 'linux'), \
             patch.dict(aihub.os.environ, {'PATH': '/usr/bin'}, clear=True), \
             patch.object(aihub.shutil, 'which', return_value='/usr/bin/systemctl'), \
             patch.object(aihub.subprocess, 'run', return_value=shown), \
             patch.object(modelswitch, 'main', side_effect=RuntimeError('request remains pending')), \
             patch.object(aihub, 'receiver_message') as popup:
            with self.assertRaisesRegex(RuntimeError, 'remains pending'):
                aihub.receive_handoff('incoming-1')
            self.assertIn('Could not open', popup.call_args.args[0])
            self.assertEqual((aihub.os.environ['DISPLAY'], aihub.os.environ['WAYLAND_DISPLAY'], aihub.os.environ['PATH']), (':1', 'wayland-0', '/usr/bin'))

    def test_linux_install_saves_handoff_mode(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(aihub, 'AGENT_CONFIG', Path(temp) / 'agent.json'), \
             patch.object(aihub.sys, 'platform', 'linux'), \
             patch.object(aihub.Path, 'home', return_value=Path(temp)), \
             contextlib.redirect_stdout(io.StringIO()):
            aihub.save(aihub.AGENT_CONFIG, {'projects': {}, 'other': 'preserved'})
            aihub.install_agent('auto')
            conf = aihub.load(aihub.AGENT_CONFIG)
            self.assertEqual((conf['handoffs']['mode'], conf['other']), ('auto', 'preserved'))
            self.assertTrue((Path(temp) / '.config' / 'systemd' / 'user' / 'aihub-agent.service').exists())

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

    def test_auto_mode_prefers_the_desktop_app_and_falls_back_to_the_cli(self):
        codex, opencode = modelswitch.AGENTS['codex'], modelswitch.AGENTS['opencode']
        cli = lambda spec: '/usr/bin/' + spec['bin']
        with patch.object(modelswitch, 'desktop_available', side_effect=lambda spec: 'chatgpt.desktop' if spec['bin'] == 'codex' else None), \
             patch.object(modelswitch, 'agent_bin', side_effect=cli):
            self.assertEqual(modelswitch.launch_kind({}, codex), 'desktop')            # eg-server: the app
            self.assertEqual(modelswitch.launch_kind({}, opencode), 'terminal')        # always a terminal agent
            self.assertEqual(modelswitch.launch_kind({'launch_mode': 'terminal'}, codex), 'terminal')
            self.assertIsNone(modelswitch.launch_kind({'launch_mode': 'desktop'}, opencode))
            found = {k: p for k, _, p in modelswitch.detect({'launch_mode': 'auto'})}
            self.assertEqual((found['codex'], found['opencode']), ('chatgpt.desktop', '/usr/bin/opencode'))
        with patch.object(modelswitch, 'desktop_available', return_value=None), patch.object(modelswitch, 'agent_bin', side_effect=cli):
            self.assertEqual(modelswitch.launch_kind({}, codex), 'terminal')           # a PC with only the Codex CLI

    def test_cli_is_found_outside_a_short_service_path(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(modelswitch.Path, 'home', return_value=Path(temp)), \
             patch.object(modelswitch.shutil, 'which', return_value=None):
            (Path(temp) / '.opencode' / 'bin').mkdir(parents=True)
            (Path(temp) / '.opencode' / 'bin' / 'opencode').write_text('#!/bin/sh\n'); (Path(temp) / '.opencode' / 'bin' / 'opencode').chmod(0o755)
            self.assertEqual(modelswitch.agent_bin(modelswitch.AGENTS['opencode']), str(Path(temp) / '.opencode' / 'bin' / 'opencode'))
            self.assertIsNone(modelswitch.agent_bin(modelswitch.AGENTS['codex']))

    def test_background_pickup_opens_a_terminal_agent_in_its_own_window(self):
        handoff = {**HANDOFF, 'revision': 1, 'note': '', 'created': 0}
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(modelswitch, 'known_folder', return_value=Path(temp)), \
             patch.object(modelswitch, 'remember'), patch.object(sys, 'stdin', None), \
             patch.object(modelswitch, 'load_config', return_value={'launch_mode': 'auto', 'chain': []}), \
             patch.object(modelswitch, 'desktop_available', return_value=None), \
             patch.object(modelswitch, 'agent_bin', side_effect=lambda spec: '/usr/bin/opencode' if spec['bin'] == 'opencode' else None), \
             patch.object(aihub, 'api', side_effect=lambda op, **kw: [handoff] if op == 'handoffs_pending' else handoff), \
             patch.object(aihub, 'pull'), patch.object(modelswitch, 'spawn_window', return_value=True) as window, \
             patch.object(modelswitch.os, 'execvp', side_effect=AssertionError('must not take over the service process')), \
             contextlib.redirect_stdout(io.StringIO()):
            aihub.save(Path(temp) / '.aihub' / 'state.json', {'project': 'demo', 'revision': 1, 'manifest': {}})
            modelswitch.main(['pickup', '--id', 'incoming-1', '--background'])  # nothing chosen: the only installed agent is used
            argv = window.call_args.args[2]
            self.assertEqual(argv[:2], ['/usr/bin/opencode', '--prompt'])
            self.assertNotIn('\n', argv[2]); self.assertNotIn(';', argv[2])
            self.assertIn('handed over', (Path(temp) / '.aihub' / 'handoff-prompt.txt').read_text(encoding='utf-8'))


def hub_file(text, sha=None):
    return {'sha256': sha or hashlib.sha256(text.encode('utf-8')).hexdigest(), 'text': text}


class UpdateTests(unittest.TestCase):
    """update() writes next to aihub.__file__: every test points that at a temporary folder, never at the real client."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.here = Path(self.tmp.name).resolve()
        (self.here / 'aihub.py').write_bytes(b'OLD = 1\n')
        (self.here / 'modelswitch.py').write_bytes(b'OLD = 2\n')
        self.out = io.StringIO()
        started = []
        for p in (patch.object(aihub, '__file__', str(self.here / 'aihub.py')),
                  patch.object(aihub, 'CONFIG', self.here / 'config.json'),
                  patch.object(aihub, 'AGENT_CONFIG', self.here / 'agent.json'),   # never the real computer's pin
                  patch.object(aihub, 'machine_id', lambda: 'test-machine'),   # test containers have no /etc/machine-id
                  patch.object(aihub.subprocess, 'run')):
            started.append(p.start()); self.addCleanup(p.stop)
        self.run_mock = started[-1]
        redirect = contextlib.redirect_stdout(self.out); redirect.__enter__(); self.addCleanup(redirect.__exit__, None, None, None)
        self.assertEqual(Path(aihub.__file__).resolve().parent, self.here)  # the guard this whole class relies on

    def files(self):
        return {p.name: p.read_bytes().decode('utf-8') for p in sorted(self.here.iterdir()) if p.is_file()}

    def test_installs_verified_files_keeps_bak_and_sends_own_hashes(self):
        answer = {'client': 'aihub-9.9', 'files': {'aihub.py': hub_file('NEW = 1\n'), 'modelswitch.py': {'sha256': 'same'}}}
        with patch.object(aihub, 'api', return_value=answer) as api:
            self.assertTrue(aihub.update(restart=False))
        self.assertEqual(api.call_args.args, ('client_files',))
        self.assertEqual(api.call_args.kwargs, {'have': {'aihub.py': hashlib.sha256(b'OLD = 1\n').hexdigest(),
                                                         'modelswitch.py': hashlib.sha256(b'OLD = 2\n').hexdigest()}})
        self.assertEqual(self.files(), {'aihub.py': 'NEW = 1\n', 'aihub.py.bak': 'OLD = 1\n', 'modelswitch.py': 'OLD = 2\n'})
        self.assertIn('aihub-9.9', self.out.getvalue())
        self.run_mock.assert_not_called()

    def test_first_install_of_a_missing_file_needs_no_bak(self):
        (self.here / 'modelswitch.py').unlink()
        with patch.object(aihub, 'api', return_value={'files': {'modelswitch.py': hub_file('NEW = 2\n')}}) as api:
            self.assertTrue(aihub.update(restart=False))
        self.assertEqual(sorted(api.call_args.kwargs['have']), ['aihub.py'])
        self.assertEqual(self.files(), {'aihub.py': 'OLD = 1\n', 'modelswitch.py': 'NEW = 2\n'})

    def test_restart_enrolls_again_with_the_new_program_and_restarts_the_linux_service(self):
        answer = {'client': 'aihub-9.9', 'files': {'aihub.py': hub_file('NEW = 1\n')}}
        with patch.object(aihub, 'api', return_value=answer), patch.object(aihub.sys, 'platform', 'linux'), \
             patch.object(aihub.shutil, 'which', return_value='/usr/bin/systemctl'):
            self.assertTrue(aihub.update())
        commands = [call.args[0] for call in self.run_mock.call_args_list]
        self.assertEqual(commands[0][1:], [str(self.here / 'aihub.py'), '--config', str(aihub.CONFIG), 'enroll'])
        self.assertEqual(commands[1:], [['systemctl', '--user', 'try-restart', 'aihub-agent.service']])

    def test_damaged_file_is_refused_and_nothing_changes(self):
        before = self.files()
        answer = {'files': {'aihub.py': hub_file('NEW = 1\n'), 'modelswitch.py': hub_file('NEW = 2\n', sha='0' * 64)}}
        with patch.object(aihub, 'api', return_value=answer):
            with self.assertRaisesRegex(RuntimeError, 'modelswitch.py arrived damaged; nothing was changed'):
                aihub.update()
        self.assertEqual(self.files(), before)
        self.run_mock.assert_not_called()

    def test_file_that_does_not_compile_is_refused_and_nothing_changes(self):
        before = self.files()
        answer = {'files': {'aihub.py': hub_file('NEW = 1\n'), 'modelswitch.py': hub_file('def broken(:\n')}}
        with patch.object(aihub, 'api', return_value=answer):
            with self.assertRaisesRegex(RuntimeError, 'modelswitch.py from the hub does not compile'):
                aihub.update()
        self.assertEqual(self.files(), before)
        self.run_mock.assert_not_called()

    def test_file_names_the_hub_made_up_are_ignored(self):
        before = self.files()
        answer = {'files': {'evil.py': hub_file('import os\n'), '../escape.py': hub_file('X = 1\n'), 'sub/aihub.py': hub_file('X = 2\n')}}
        with patch.object(aihub, 'api', return_value=answer):
            self.assertFalse(aihub.update())
        self.assertEqual(self.files(), before)
        self.assertFalse((self.here.parent / 'escape.py').exists())
        self.assertIn('up to date', self.out.getvalue())
        answer['files']['aihub.py'] = hub_file('NEW = 1\n')
        with patch.object(aihub, 'api', return_value=answer):
            self.assertTrue(aihub.update(restart=False))
        self.assertEqual(sorted(self.files()), ['aihub.py', 'aihub.py.bak', 'modelswitch.py'])
        self.assertFalse((self.here.parent / 'escape.py').exists())

    def test_package_modules_install_and_hash_into_the_request(self):
        (self.here / 'aihubclient').mkdir(); (self.here / 'aihubclient' / 'a.py').write_bytes(b'A = 1\n')
        answer = {'files': {'aihubclient/a.py': hub_file('A = 2\n'), 'aihubclient/sub/b.py': hub_file('B = 1\n')}}
        with patch.object(aihub, 'api', return_value=answer) as api:
            self.assertTrue(aihub.update(restart=False))
        self.assertEqual(api.call_args.kwargs['have']['aihubclient/a.py'], hashlib.sha256(b'A = 1\n').hexdigest())
        self.assertEqual((self.here / 'aihubclient' / 'a.py').read_text(), 'A = 2\n')
        self.assertEqual((self.here / 'aihubclient' / 'sub' / 'b.py').read_text(), 'B = 1\n')
        self.assertEqual((self.here / '.client-versions' / 'unknown' / 'aihubclient' / 'a.py').read_text(), 'A = 1\n')

    def test_package_names_must_be_plain_relative_python_files(self):
        for bad in ('aihubclient/../x.py', 'aihubclient//x.py', '/aihubclient/x.py', 'aihubclient/x.txt', 'aihubclient', 'other/x.py', 'aihubclient/C:/x.py', 'aihubclient'+chr(92)+'x.py'):
            self.assertFalse(aihub.package_name_ok(bad), bad)
        self.assertTrue(aihub.package_name_ok('aihubclient/sub/x.py'))
        before = self.files()
        with patch.object(aihub, 'api', return_value={'files': {'aihubclient/../escape.py': hub_file('X = 1\n')}}):
            self.assertFalse(aihub.update())
        self.assertEqual(self.files(), before)

    def test_update_saves_the_old_version_and_rollback_restores_it(self):
        (self.here / 'aihub.py').write_bytes(b"CLIENT='aihub-1.0'\nOLD = 1\n")
        with patch.object(aihub, 'api', return_value={'files': {'aihub.py': hub_file("CLIENT='aihub-2.0'\nNEW = 1\n")}}):
            self.assertTrue(aihub.update(restart=False))
        self.assertEqual(aihub.client_versions(self.here), ['aihub-1.0'])
        aihub.rollback()
        self.assertEqual((self.here / 'aihub.py').read_text(), "CLIENT='aihub-1.0'\nOLD = 1\n")
        self.assertEqual(aihub.client_versions(self.here), ['aihub-2.0', 'aihub-1.0'])  # the rollback itself can be undone
        with self.assertRaisesRegex(RuntimeError, 'there is no aihub-9'):
            aihub.rollback('aihub-9')

    def test_rollback_without_saved_versions_and_with_a_bad_saved_file(self):
        with self.assertRaisesRegex(RuntimeError, 'No earlier client version'):
            aihub.rollback()
        saved = self.here / '.client-versions' / 'v1'; saved.mkdir(parents=True); (saved / 'aihub.py').write_text('def broken(:\n')
        with self.assertRaisesRegex(RuntimeError, 'does not compile'):
            aihub.rollback('v1')
        (saved / 'aihub.py').unlink(); (saved / 'evil.py').write_text('X = 1\n')
        with self.assertRaisesRegex(RuntimeError, 'unexpected file'):
            aihub.rollback('v1')
        self.assertEqual(self.files()['aihub.py'], 'OLD = 1\n')

    def test_only_the_newest_three_versions_are_kept(self):
        for i in range(5):
            (self.here / 'aihub.py').write_bytes(f"CLIENT='aihub-1.{i}'\n".encode())
            with patch.object(aihub, 'api', return_value={'files': {'aihub.py': hub_file(f"CLIENT='aihub-1.{i + 1}'\n")}}):
                aihub.update(restart=False)
            os.utime(self.here / '.client-versions' / f'aihub-1.{i}', (1000 + i, 1000 + i))
        self.assertEqual(aihub.client_versions(self.here), ['aihub-1.4', 'aihub-1.3', 'aihub-1.2'])

    def test_up_to_date_returns_false(self):
        before = self.files()
        answer = {'client': 'aihub-1.4', 'files': {'aihub.py': {'sha256': 'a'}, 'modelswitch.py': {'sha256': 'b'}}}
        with patch.object(aihub, 'api', return_value=answer):
            self.assertFalse(aihub.update())
        self.assertEqual(self.files(), before)
        self.assertIn('up to date (aihub-1.4)', self.out.getvalue())
        self.run_mock.assert_not_called()

    def test_check_reports_without_changing_anything(self):
        before = self.files()
        with patch.object(aihub, 'api', return_value={'client': 'aihub-9.9', 'files': {'aihub.py': hub_file('NEW = 1\n')}}):
            self.assertTrue(aihub.update(check=True))
        self.assertEqual(self.files(), before)
        self.assertIn('Update available (aihub-9.9): aihub.py', self.out.getvalue())
        self.run_mock.assert_not_called()

    def test_a_pinned_computer_keeps_its_client_until_unpinned(self):
        (self.here / 'aihub.py').write_bytes(b"CLIENT='aihub-1.0'\nOLD = 1\n")
        newer = {'client': 'aihub-2.0', 'files': {'aihub.py': hub_file("CLIENT='aihub-2.0'\nNEW = 1\n")}}
        with patch.object(aihub, 'api', return_value={}) as api:
            self.assertEqual(aihub.pin_client(), 'aihub-1.0')
        self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['pin_client'], 'aihub-1.0')
        self.assertEqual(api.call_args.args, ('device_register',)); self.assertEqual(api.call_args.kwargs['info']['client_pin'], 'aihub-1.0')   # the hub hears at once
        self.assertEqual(aihub.device_info()['client_pin'], 'aihub-1.0')
        before = self.files()
        with patch.object(aihub, 'api', return_value=newer):
            self.assertFalse(aihub.update(restart=False)); self.assertFalse(aihub.update(check=True))
        self.assertEqual(self.files(), before); self.assertIn('stays on aihub-1.0', self.out.getvalue())
        with patch.object(aihub, 'api', return_value={}):
            self.assertTrue(aihub.unpin_client())
        self.assertNotIn('client_pin', aihub.device_info())
        with patch.object(aihub, 'api', return_value=newer):
            self.assertTrue(aihub.update(restart=False))
        self.assertIn('NEW = 1', self.files()['aihub.py'])

    def test_pin_to_a_saved_version_puts_it_back_first(self):
        (self.here / 'aihub.py').write_bytes(b"CLIENT='aihub-1.0'\nOLD = 1\n")
        with patch.object(aihub, 'api', return_value={'files': {'aihub.py': hub_file("CLIENT='aihub-2.0'\nNEW = 1\n")}}):
            aihub.update(restart=False)
        with patch.object(aihub, 'api', return_value={}):
            with self.assertRaisesRegex(RuntimeError, 'no saved aihub-0.9'): aihub.pin_client('aihub-0.9')
            with self.assertRaisesRegex(RuntimeError, 'looks like'): aihub.pin_client('../x')
            self.assertEqual(aihub.pin_client('aihub-1.0'), 'aihub-1.0')
        self.assertEqual(self.files()['aihub.py'], "CLIENT='aihub-1.0'\nOLD = 1\n")
        self.assertEqual(aihub.client_pin(), 'aihub-1.0')
        aihub.save(aihub.AGENT_CONFIG, {'projects': {}, 'pin_client': 'bad value!'}); self.assertEqual(aihub.client_pin(), '')   # an odd value is no pin

    def test_older_hub_is_explained_and_other_errors_pass_through(self):
        with patch.object(aihub, 'api', side_effect=RuntimeError('Unknown operation')):
            with self.assertRaisesRegex(RuntimeError, 'older than client updates'): aihub.update()
        with patch.object(aihub, 'api', side_effect=RuntimeError('hub unreachable')):
            with self.assertRaisesRegex(RuntimeError, 'hub unreachable'): aihub.update()


class UpdateKitTests(unittest.TestCase):
    """update_kit() pulls the Agent Kit project and runs its installer. Home, config and the kit folder all point into a temporary folder."""
    KIT = {'id': 'ai-hub-agent-kit-test01', 'name': 'AI Hub Agent Kit', 'revision': 16, 'archived': False, 'protected': True}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.kit_home = self.home / 'ai-hub-agent-kit'
        self.out = io.StringIO()
        self.pulled = []
        def fake_pull(root):
            self.pulled.append(root)
            (root / 'install_kit.py').write_text('print(1)\n')
            state = aihub.load(root / '.aihub' / 'state.json'); state['revision'] = self.KIT['revision']; aihub.save(root / '.aihub' / 'state.json', state)
        started = []
        for p in (patch.object(aihub.Path, 'home', return_value=self.home),
                  patch.object(aihub, 'KIT_HOME', self.kit_home),
                  patch.object(aihub, 'CONFIG', self.home / 'cfg' / 'config.json'),
                  patch.object(aihub, 'AGENT_CONFIG', self.home / 'cfg' / 'agent.json'),
                  patch.object(aihub, 'pull', side_effect=fake_pull),
                  patch.object(aihub.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, 'write /x/CLAUDE.md\nskip codex (not detected)\n', ''))):
            started.append(p.start()); self.addCleanup(p.stop)
        self.pull_mock, self.run_mock = started[-2], started[-1]
        redirect = contextlib.redirect_stdout(self.out); redirect.__enter__(); self.addCleanup(redirect.__exit__, None, None, None)

    def projects(self, **kit):
        return patch.object(aihub, 'api', return_value=[{'id': 'other-1', 'name': 'Other', 'revision': 3}, dict(self.KIT, **kit)])

    def enrol(self, folder, revision):
        aihub.save(folder / '.aihub' / 'state.json', {'project': self.KIT['id'], 'revision': revision, 'manifest': {}})

    def test_first_run_downloads_into_home_installs_from_home_and_remembers_the_folder(self):
        with self.projects():
            self.assertTrue(aihub.update_kit())
        self.assertEqual(self.pulled, [self.kit_home])
        cmd, kw = self.run_mock.call_args.args[0], self.run_mock.call_args.kwargs
        self.assertEqual(cmd[1:], [str(self.kit_home / 'install_kit.py')])  # no --aihub: hooks are left alone
        self.assertEqual(kw['cwd'], str(self.home))
        self.assertEqual(aihub.load(self.home / 'cfg' / 'projects.json'), {self.KIT['id']: str(self.kit_home)})
        self.assertIn('Agent Kit installed: /x/CLAUDE.md', self.out.getvalue())

    def test_existing_folder_under_projects_is_found_and_updated(self):
        folder = self.home / 'Projects' / 'ai-hub-agent-kit'; self.enrol(folder, 9)
        with self.projects():
            self.assertTrue(aihub.update_kit())
        self.assertEqual(self.pulled, [folder])
        self.assertFalse(self.kit_home.exists())

    def test_up_to_date_does_nothing(self):
        self.enrol(self.kit_home, 16)
        with self.projects():
            self.assertFalse(aihub.update_kit())
        self.pull_mock.assert_not_called(); self.run_mock.assert_not_called()
        self.assertIn('up to date (revision 16', self.out.getvalue())

    def test_check_reports_without_changing_anything(self):
        with self.projects():
            self.assertTrue(aihub.update_kit(check=True))
        self.pull_mock.assert_not_called(); self.run_mock.assert_not_called()
        self.assertFalse(self.kit_home.exists())
        self.assertIn('revision 0 -> 16', self.out.getvalue())

    def test_local_edits_stop_the_update_and_the_installer(self):
        self.enrol(self.kit_home, 9)
        self.pull_mock.side_effect = RuntimeError('Local edits would be overwritten: rules/ai-hub-rules.md')
        with self.projects():
            self.assertFalse(aihub.update_kit())
        self.run_mock.assert_not_called()
        self.assertIn('not updated (Local edits', self.out.getvalue())

    def test_unrelated_folder_in_the_way_is_left_alone(self):
        self.kit_home.mkdir(); (self.kit_home / 'mine.txt').write_text('x')
        with self.projects():
            self.assertFalse(aihub.update_kit())
        self.pull_mock.assert_not_called(); self.run_mock.assert_not_called()
        self.assertFalse((self.kit_home / '.aihub').exists())

    def test_missing_or_archived_kit_is_reported(self):
        with self.projects(archived=True):
            self.assertFalse(aihub.update_kit())
        self.assertIn('not on this hub', self.out.getvalue())

    def test_failed_installer_is_reported(self):
        self.run_mock.return_value = subprocess.CompletedProcess([], 1, '', 'Traceback: boom')
        with self.projects():
            self.assertTrue(aihub.update_kit())
        self.assertIn('installer failed (exit 1)', self.out.getvalue())
        self.assertIn('boom', self.out.getvalue())


class UpdateTaskTests(unittest.TestCase):
    """An 'update' task from the portal: client update, optional Agent Kit step in the new program, restart flag, local opt-out."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p = patch.object(aihub, 'CONFIG', Path(self.tmp.name) / 'config.json'); p.start(); self.addCleanup(p.stop)
        p = patch.object(aihub, 'AGENT_CONFIG', Path(self.tmp.name) / 'agent.json'); p.start(); self.addCleanup(p.stop)

    def task(self, name=''):
        return {'id': 't1', 'kind': 'update', 'name': name, 'project': '', 'revision': None}

    def test_client_only_sets_restart_when_replaced(self):
        task = self.task()
        with patch.object(aihub, 'update', side_effect=lambda **k: print('Updated to aihub-9.9') or True) as up, \
             patch.object(aihub.subprocess, 'run') as run:
            self.assertEqual(aihub.handle_task(task, {'projects': {}}), ('done', 'Updated to aihub-9.9'))
        up.assert_called_once_with(restart=False, trial=True, newer=False); run.assert_not_called()
        self.assertTrue(task['restart'])

    def test_kit_step_runs_in_the_new_program_and_up_to_date_needs_no_restart(self):
        task = self.task('kit')
        done = subprocess.CompletedProcess([], 0, 'Agent Kit is up to date (revision 16)\n', '')
        with patch.object(aihub, 'update', return_value=False), patch.object(aihub.subprocess, 'run', return_value=done) as run:
            status, output = aihub.handle_task(task, {'projects': {}})
        self.assertEqual(status, 'done'); self.assertIn('Agent Kit is up to date', output)
        self.assertEqual(run.call_args.args[0][1:], [str(Path(aihub.__file__).resolve()), '--config', str(aihub.CONFIG), 'update', '--kit-only'])
        self.assertFalse(task['restart'])

    def test_failed_kit_step_fails_the_task(self):
        with patch.object(aihub, 'update', return_value=False), \
             patch.object(aihub.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', 'boom')):
            self.assertEqual(aihub.handle_task(self.task('kit'), {'projects': {}})[0], 'failed')

    def test_a_pinned_computer_skips_the_client_but_runs_the_kit_step(self):
        aihub.save(aihub.AGENT_CONFIG, {'projects': {}, 'pin_client': 'aihub-1.0'})
        done = subprocess.CompletedProcess([], 0, 'Agent Kit is up to date (revision 16)\n', '')
        with patch.object(aihub, 'update') as up, patch.object(aihub.subprocess, 'run', return_value=done) as run:
            status, output = aihub.handle_task(self.task(), {'projects': {}})
            self.assertEqual(status, 'skipped'); self.assertIn('stays on aihub-1.0', output); run.assert_not_called()
            task = self.task('kit'); status, output = aihub.handle_task(task, {'projects': {}})
        self.assertEqual(status, 'done'); self.assertIn('kept at aihub-1.0', output); self.assertIn('Agent Kit is up to date', output)
        up.assert_not_called(); self.assertNotIn('restart', task)

    def test_computer_can_refuse_remote_updates(self):
        with patch.object(aihub, 'update') as up:
            status, output = aihub.handle_task(self.task('kit'), {'projects': {}, 'remote_update': False})
        self.assertEqual(status, 'skipped'); self.assertIn('remote_update', output); up.assert_not_called()


class RememberFolderTests(unittest.TestCase):
    """remember_folder() keeps projects.json pointing at the folder each project was last used in."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        p = patch.object(aihub, 'CONFIG', self.base / 'cfg' / 'config.json'); p.start(); self.addCleanup(p.stop)
        self.known = self.base / 'cfg' / 'projects.json'

    def folder(self, name, project):
        root = self.base / name; aihub.save(root / '.aihub' / 'state.json', {'project': project, 'revision': 1, 'manifest': {}}); return root

    def test_records_and_moves_with_the_last_folder_used(self):
        a, b, c = self.folder('a', 'p1'), self.folder('b', 'p1'), self.folder('c', 'p2')
        aihub.remember_folder(a); aihub.remember_folder(c)
        self.assertEqual(aihub.load(self.known), {'p1': str(a), 'p2': str(c)})
        aihub.remember_folder(b)
        self.assertEqual(aihub.load(self.known), {'p1': str(b), 'p2': str(c)})

    def test_never_fails_the_command(self):
        aihub.remember_folder(self.base / 'not-enrolled')  # no state.json
        self.assertFalse(self.known.exists())
        self.known.parent.mkdir(parents=True); self.known.write_text('not json')
        aihub.remember_folder(self.folder('a', 'p1'))  # unreadable registry: left alone, no exception
        self.assertEqual(self.known.read_text(), 'not json')

    def test_hook_remembers_the_folder_it_runs_in(self):
        root = self.folder('proj', 'p9')
        aihub.hook('claude-prompt', {'cwd': str(root), 'prompt': 'hi'})
        self.assertEqual(aihub.load(self.known), {'p9': str(root)})


class ReportTests(unittest.TestCase):
    def receive(self, answer=None, pickup=None, ask=True):
        """Run receive_handoff with everything faked; the (state, detail) reports sent to the hub are kept in self.reports."""
        self.reports = []
        def api(op, **args):
            if op == 'handoff_report': self.reports.append((args['state'], args['detail'])); return {}
            return [HANDOFF]
        with patch.object(aihub, 'api', side_effect=api), \
             patch.object(aihub, 'receiver_gui_env'), patch.object(aihub, 'log'), \
             patch.object(aihub, 'receiver_options', return_value={}), \
             patch.object(aihub, 'receiver_message', return_value=answer) as popup, \
             patch.object(modelswitch, 'LAST_OPENED', 'codex (desktop app)', create=True), \
             patch.object(modelswitch, 'main', side_effect=pickup) as main:
            self.popup, self.pickup = popup, main
            aihub.receive_handoff('incoming-1', ask=ask)
        return self.reports

    def test_accept_reports_shown_then_opened_with_what_was_opened(self):
        self.assertEqual(self.receive(True), [('shown', ''), ('opened', 'codex (desktop app)')])
        self.pickup.assert_called_once()

    def test_auto_open_reports_only_opened(self):
        self.assertEqual(self.receive(ask=False), [('opened', 'codex (desktop app)')])
        self.popup.assert_not_called()

    def test_real_no_reports_declined(self):
        self.assertEqual(self.receive(False), [('shown', ''), ('declined', '')])
        self.pickup.assert_not_called()

    def test_dismissed_question_is_not_reported_as_declined(self):
        self.assertEqual(self.receive(None), [('shown', '')])
        self.pickup.assert_not_called()

    def test_failure_reports_failed_with_the_error_and_shows_it(self):
        with self.assertRaisesRegex(RuntimeError, 'remains pending'):
            self.receive(True, pickup=RuntimeError('request remains pending'))
        self.assertEqual(self.reports, [('shown', ''), ('failed', 'request remains pending')])
        self.assertIn('Could not open', self.popup.call_args.args[0])

    def test_no_longer_pending_reports_nothing(self):
        with patch.object(aihub, 'api', return_value=[]) as api, patch.object(aihub, 'receiver_gui_env'), patch.object(aihub, 'log'):
            aihub.receive_handoff('incoming-1', ask=True)
        self.assertEqual([call.args[0] for call in api.call_args_list], ['handoffs_pending'])

    def test_report_never_breaks_the_receiver_and_is_short(self):
        with patch.object(aihub, 'api', side_effect=RuntimeError('Unknown operation')) as api:
            aihub.handoff_report('incoming-1', 'opened', 'x' * 900)
        sent = api.call_args.kwargs
        self.assertEqual(api.call_args.args, ('handoff_report',))
        self.assertEqual((sent['handoff_id'], sent['state'], len(sent['detail']), sent['_retries']), ('incoming-1', 'opened', 500, False))


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0; self.options = {'mode': 'notify'}; self.rows = [{**HANDOFF, 'my_state': ''}]
        self.helper = MagicMock(); self.helper.poll.return_value = 0  # the earlier question has gone
        for p in (patch.object(aihub, 'api', side_effect=lambda op, **kw: self.rows),
                  patch.object(aihub, 'receiver_options', side_effect=lambda: self.options),
                  patch.object(aihub.time, 'time', side_effect=lambda: self.now),
                  patch.object(aihub.sys, 'platform', 'linux'), patch.object(aihub, 'log'),
                  patch.object(aihub, 'receiver_spawn', return_value=self.helper)):
            self.spawn = p.start(); self.addCleanup(p.stop)
        self.seen = {}

    def poll(self, minutes=0, state=None):
        """Let time pass, optionally change what the hub says about this computer, poll once; returns how often it asked so far."""
        self.now += minutes * 60
        if state is not None: self.rows = [{**HANDOFF, 'my_state': state}]
        aihub.announce_handoffs(self.seen)
        return self.spawn.call_count

    def test_first_question_records_time_count_and_helper(self):
        self.assertEqual(self.poll(), 1)
        self.assertEqual(self.seen, {'incoming-1': {'at': 1000.0, 'count': 1, 'proc': self.helper}})
        self.assertEqual(self.spawn.call_args.args[0][-4:], ['receive', '--id', 'incoming-1', '--ask'])

    def test_not_asked_again_before_the_interval_then_asked_after_it(self):
        self.poll()
        self.assertEqual(self.poll(9.9), 1)
        self.assertEqual(self.poll(0.2), 2)           # unanswered ('') after 10 minutes
        self.assertEqual(self.seen['incoming-1']['count'], 2)
        self.assertEqual(self.poll(9), 2)             # the interval starts again at the reminder
        self.assertEqual(self.poll(2, 'shown'), 3)    # shown but not answered
        self.assertEqual(self.spawn.call_args.args[0][-1], '--ask')

    def test_interval_and_count_come_from_the_options(self):
        self.options = {'mode': 'notify', 'remind_minutes': 1, 'reminders': 1}
        self.poll()
        self.assertEqual(self.poll(0.5), 1)
        self.assertEqual(self.poll(0.6), 2)
        self.assertEqual(self.poll(5), 2)             # one reminder only
        self.options = {'mode': 'notify', 'reminders': 0}; self.seen = {}
        self.assertEqual(self.poll(), 3)
        self.assertEqual(self.poll(60), 3)            # asked once, never reminded

    def test_stops_after_the_default_three_reminders(self):
        self.assertEqual([self.poll(11) for _ in range(8)], [1, 2, 3, 4, 4, 4, 4, 4])

    def test_never_again_after_a_final_state(self):
        for state in ('declined', 'failed', 'opened'):
            with self.subTest(state=state):
                self.seen = {}; self.spawn.reset_mock(); self.rows = [{**HANDOFF, 'my_state': ''}]
                self.poll()
                self.assertEqual(self.poll(11, state), 1)
                self.assertEqual(self.poll(60, state), 1)
        self.seen = {}; self.spawn.reset_mock()
        self.assertEqual(self.poll(0, 'declined'), 0)  # e.g. after the receiver restarted: a No stays a No
        self.assertEqual(self.seen, {})

    def test_older_hub_without_my_state_asks_once(self):
        self.rows = [dict(HANDOFF)]
        self.assertEqual([self.poll(11) for _ in range(4)], [1, 1, 1, 1])

    def test_not_while_the_previous_question_is_still_on_screen(self):
        self.poll(); self.helper.poll.return_value = None
        self.assertEqual(self.poll(30), 1)
        self.assertEqual(self.seen['incoming-1'], {'at': 1000.0, 'count': 1, 'proc': self.helper})
        self.helper.poll.return_value = 0
        self.assertEqual(self.poll(1), 2)

    def test_auto_mode_opens_once(self):
        self.options = {'mode': 'auto'}
        self.assertEqual([self.poll(11) for _ in range(4)], [1, 1, 1, 1])
        self.assertEqual(self.spawn.call_args.args[0][-3:], ['receive', '--id', 'incoming-1'])

    def test_platform_without_a_helper_logs_only_and_keeps_no_process(self):
        with patch.object(aihub.sys, 'platform', 'darwin'):
            self.assertEqual(self.poll(), 0)
            self.assertEqual(self.seen['incoming-1'], {'at': 1000.0, 'count': 1, 'proc': None})
            self.assertEqual(self.poll(11), 0)
            self.assertEqual(self.seen['incoming-1']['count'], 2)

    def test_each_handoff_is_tracked_separately(self):
        self.poll()
        self.rows = [{**HANDOFF, 'my_state': 'shown'}, {**HANDOFF, 'id': 'incoming-2', 'my_state': ''}]
        self.assertEqual(self.poll(1), 2)
        self.assertEqual(self.spawn.call_args.args[0][-2:], ['incoming-2', '--ask'])
        self.assertEqual({k: v['count'] for k, v in self.seen.items()}, {'incoming-1': 1, 'incoming-2': 1})


class QuestionAnswerTests(unittest.TestCase):
    def ask(self, tools, script, wait=900, **kw):
        with patch.object(aihub.sys, 'platform', 'linux'), patch.object(aihub, 'log') as log, \
             patch.object(aihub.shutil, 'which', side_effect=lambda name: '/usr/bin/' + name if name in tools else None), \
             patch.object(aihub, 'QUESTION_WAIT', wait), \
             patch.object(aihub.subprocess, 'run', return_value=types.SimpleNamespace(returncode=0, stdout='')) as runner, \
             patch.object(aihub.subprocess, 'Popen', FakePopen(script)) as popen:
            self.popen, self.run_mock, self.log = popen, runner, log
            return aihub.receiver_message('Ready?', question=True, **kw)

    def test_dismissed_notification_is_no_answer(self):
        self.assertIsNone(self.ask({'notify-send', 'zenity'}, [(0, '5\n')]))         # closed without a button
        self.assertEqual(len(self.popen.calls), 1)                                     # and no second dialog
        self.assertIs(self.ask({'notify-send'}, [(0, '5\nlater\n')]), False)          # "Not now" is a real no
        self.assertIs(self.ask({'notify-send'}, [(0, '5\nopen\n')]), True)
        self.assertIs(self.ask({'notify-send'}, [(1, ''), (0, 'open\n')]), True)       # a notify-send too old for -p is asked without it
        self.assertNotIn('-p', self.popen.calls[1])

    def test_timeout_is_no_answer_and_the_question_comes_down(self):
        for tools in ({'notify-send', 'zenity', 'gdbus'}, {'zenity'}, {'kdialog'}):
            with self.subTest(tools=tools):
                self.assertIsNone(self.ask(tools, [('hang', '9\n')], wait=0.05))
                self.assertEqual(len(self.popen.calls), 1)
                self.assertEqual(self.popen.killed, self.popen.calls)                 # the dialog or notify-send is ended
                self.assertIn('nobody answered', self.log.call_args.args[0])
                if 'notify-send' in tools:                                             # and the notification closed by its id
                    self.assertEqual(self.run_mock.call_args.args[0][0], 'gdbus')
                    self.assertEqual(self.run_mock.call_args.args[0][-1], '9')

    def test_a_question_comes_down_once_what_it_asks_about_no_longer_waits(self):
        checks = []
        def waiting():
            checks.append(1)
            return len(checks) < 2
        self.assertIsNone(self.ask({'notify-send', 'gdbus'}, [('hang', '42\n')], still_waiting=waiting))
        self.assertEqual(len(checks), 2)
        self.assertEqual(self.popen.killed, self.popen.calls)
        self.assertIn('org.freedesktop.Notifications.CloseNotification', self.run_mock.call_args.args[0])
        self.assertEqual(self.run_mock.call_args.args[0][-1], '42')
        self.assertIn('no longer waits', self.log.call_args.args[0])
        # a check that fails counts as still waiting: the question then comes down only when nobody answers in time
        self.assertIsNone(self.ask({'kdialog'}, ['hang'], wait=0.05, still_waiting=MagicMock(side_effect=RuntimeError('hub down'))))
        self.assertEqual(self.popen.killed, self.popen.calls)
        self.assertIn('nobody answered', self.log.call_args.args[0])

    def test_no_way_to_ask_is_no_answer(self):
        self.assertIsNone(self.ask(set(), []))
        self.assertEqual(self.popen.calls, [])
        self.assertIn('No way to ask', self.log.call_args.args[0])
        self.assertIsNone(self.ask({'zenity'}, [OSError('cannot start')]))              # the only tool cannot run

    def test_dialog_no_is_a_real_no(self):
        self.assertIs(self.ask({'kdialog'}, [(1, '')]), False)


class CloseNoteTests(unittest.TestCase):
    def test_close_note_uses_whichever_dbus_tool_is_here(self):
        for tool, last in (('gdbus', '42'), ('busctl', '42'), ('dbus-send', 'uint32:42')):
            with self.subTest(tool=tool), \
                 patch.object(aihub.shutil, 'which', side_effect=lambda name, t=tool: '/usr/bin/' + name if name == t else None), \
                 patch.object(aihub.subprocess, 'run', return_value=types.SimpleNamespace(returncode=0)) as run:
                self.assertTrue(aihub.close_note('42'))
                self.assertEqual(run.call_args.args[0][0], tool)
                self.assertEqual(run.call_args.args[0][-1], last)
        with patch.object(aihub.shutil, 'which', return_value='/usr/bin/gdbus'), patch.object(aihub.subprocess, 'run') as run:
            self.assertFalse(aihub.close_note('42; rm -rf ~'))   # only a number ever reaches the command
            self.assertFalse(aihub.close_note(''))
            run.assert_not_called()

    def test_a_project_handoff_question_comes_down_once_it_is_taken(self):
        with patch.object(aihub, 'api', return_value=[HANDOFF]):
            self.assertTrue(aihub.handoff_waiting('incoming-1'))
        with patch.object(aihub, 'api', return_value=[dict(HANDOFF, my_state='opened')]):
            self.assertFalse(aihub.handoff_waiting('incoming-1'))
        with patch.object(aihub, 'api', return_value=[]):
            self.assertFalse(aihub.handoff_waiting('incoming-1'))   # taken elsewhere, cancelled or expired
        with patch.object(aihub, 'api', side_effect=RuntimeError('hub down')):
            self.assertTrue(aihub.handoff_waiting('incoming-1'))    # cannot tell: leave it up


class DetectedAgentsTests(unittest.TestCase):
    def test_each_agent_is_listed_with_how_it_opens_here(self):
        found = [('opencode', {'bin': 'opencode'}, '/usr/bin/opencode'), ('codex', {'bin': 'codex'}, 'codex://'),
                 ('kimi', {'bin': 'kimi'}, '/usr/bin/kimi')]
        kinds = {'codex': 'desktop', 'opencode': 'terminal', 'kimi': None}
        with patch.object(modelswitch, 'load_config', return_value={'launch_mode': 'auto'}), \
             patch.object(modelswitch, 'detect', return_value=found), \
             patch.object(modelswitch, 'launch_kind', side_effect=lambda conf, spec: kinds[spec['bin']]):
            before = list(sys.path)
            self.assertEqual(aihub.detected_agents(), ['codex:desktop', 'kimi:terminal', 'opencode:terminal'])
            self.assertEqual(len(sys.path), len(before))  # the import path it borrowed is given back

    def test_best_effort_when_detection_fails(self):
        with patch.object(modelswitch, 'load_config', side_effect=RuntimeError('broken switch.json')):
            self.assertEqual(aihub.detected_agents(), [])


if __name__ == '__main__':
    unittest.main()
