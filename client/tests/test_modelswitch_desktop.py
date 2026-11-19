"""Desktop handoff contract without opening applications or touching user settings."""
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modelswitch as m


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='desktop & unicode é ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.spec = m.AGENTS['codex']
        self.entry = {'agent': 'codex', 'model': ''}

    def test_linux_uses_url_opener_and_keeps_full_prompt_local(self):
        prompt = 'Continue with literal & # ? Unicode é\n' * 200
        with patch.object(m, 'STATE_DIR', self.root / 'state'), \
             patch.object(m, 'desktop_available', return_value='app.desktop'), \
             patch.object(m.sys, 'platform', 'linux'), \
             patch.object(m.subprocess, 'run') as run, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.start_desktop(self.spec, self.entry, prompt, self.root), 0)
            argv = run.call_args.args[0]
            self.assertEqual(argv[0], 'xdg-open')
            parsed = urlsplit(argv[1])
            self.assertEqual((parsed.scheme, parsed.netloc, parsed.path), ('codex', 'new', ''))
            query = parse_qs(parsed.query)
            self.assertEqual(query['path'], [str(self.root)])
            files = list((self.root / 'state').rglob('handoff-prompt.txt'))
            self.assertEqual(files[0].read_text(encoding='utf-8'), prompt + '\n')
            self.assertIn(str(files[0]), query['prompt'][0])
            self.assertLess(len(argv[1]), 2000)

    def test_windows_uses_shell_execute_not_cmd_or_terminal(self):
        with patch.object(m, 'STATE_DIR', self.root / 'state'), \
             patch.object(m, 'desktop_available', return_value='codex://'), \
             patch.object(m.sys, 'platform', 'win32'), \
             patch.object(m.os, 'startfile', create=True) as startfile, \
             patch.object(m.subprocess, 'Popen') as popen, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.start_desktop(self.spec, self.entry, 'handoff', self.root), 0)
            self.assertTrue(startfile.call_args.args[0].startswith('codex://new?'))
            popen.assert_not_called()

    def test_claude_code_url_preserves_workspace_and_local_handoff_on_both_platforms(self):
        for platform in ('win32', 'linux'):
            with self.subTest(platform=platform), \
                 patch.object(m, 'STATE_DIR', self.root / 'state'), \
                 patch.object(m, 'desktop_available', return_value='claude://'), \
                 patch.object(m.sys, 'platform', platform), \
                 patch.object(m.os, 'startfile', create=True) as startfile, \
                 patch.object(m.subprocess, 'run') as run, \
                 patch.object(m.subprocess, 'Popen') as popen, contextlib.redirect_stdout(io.StringIO()):
                prompt = 'Full handoff & Unicode é\n' * 200
                m.start_desktop(m.AGENTS['claude'], {'agent': 'claude'}, prompt, self.root)
                url = startfile.call_args.args[0] if platform == 'win32' else run.call_args.args[0][1]
                parsed = urlsplit(url)
                self.assertEqual((parsed.scheme, parsed.netloc, parsed.path), ('claude', 'code', '/new'))
                query = parse_qs(parsed.query)
                self.assertEqual(query['folder'], [str(self.root)])
                saved = next((self.root / 'state').rglob('handoff-prompt.txt'))
                self.assertEqual(saved.read_text(encoding='utf-8'), prompt + '\n')
                self.assertIn(str(saved), query['q'][0])
                self.assertLess(len(url), 2000)
                popen.assert_not_called()

    def test_claude_detection_requires_its_own_protocol(self):
        registry = types.SimpleNamespace(HKEY_CLASSES_ROOT=1, OpenKey=unittest.mock.MagicMock())
        with patch.object(m.sys, 'platform', 'win32'), patch.dict(sys.modules, {'winreg': registry}):
            self.assertEqual(m.desktop_available(m.AGENTS['claude']), 'claude://')
            registry.OpenKey.assert_called_once_with(1, 'claude')
        with patch.object(m.sys, 'platform', 'linux'), \
             patch.object(m.shutil, 'which', return_value='/usr/bin/tool'), \
             patch.object(m, '_lines', return_value=[]) as lines:
            self.assertIsNone(m.desktop_available(m.AGENTS['claude']))
            self.assertEqual(lines.call_args.args[0][-1], 'x-scheme-handler/claude')

    def test_linux_detection_requires_registered_desktop_handler(self):
        with patch.object(m.sys, 'platform', 'linux'), \
             patch.object(m.shutil, 'which', return_value='/usr/bin/tool'), \
             patch.object(m, '_lines', return_value=[]):
            self.assertIsNone(m.desktop_available(self.spec))
        registry = types.SimpleNamespace(HKEY_CLASSES_ROOT=1, OpenKey=unittest.mock.MagicMock())
        with patch.object(m.sys, 'platform', 'win32'), patch.dict(sys.modules, {'winreg': registry}):
            self.assertEqual(m.desktop_available(self.spec), 'codex://')
            registry.OpenKey.assert_called_once_with(1, 'codex')

    def test_missing_desktop_saves_prompt_and_never_runs_cli(self):
        with patch.object(m, 'STATE_DIR', self.root / 'state'), \
             patch.object(m, 'desktop_available', return_value=None), \
             patch.object(m.subprocess, 'Popen') as popen:
            with self.assertRaisesRegex(RuntimeError, 'No terminal fallback'):
                m.start_desktop(self.spec, self.entry, 'saved handoff', self.root)
            popen.assert_not_called()
            self.assertEqual(next((self.root / 'state').rglob('handoff-prompt.txt')).read_text(), 'saved handoff\n')

    def test_platform_custom_app_command_preserves_literal_arguments(self):
        spec = {'name': 'Other App', 'desktop': {'command': {'linux': ['/opt/My App/app', '{path}', '{prompt_file}']}}}
        with patch.object(m, 'STATE_DIR', self.root / 'state'), \
             patch.object(m, 'desktop_available', return_value='/opt/My App/app'), \
             patch.object(m.sys, 'platform', 'linux'), \
             patch.object(m.subprocess, 'Popen') as popen:
            popen.return_value.wait.return_value = 0
            m.start_desktop(spec, self.entry, 'handoff', self.root)
            argv = popen.call_args.args[0]
            self.assertEqual(argv[:2], ['/opt/My App/app', str(self.root)])
            self.assertEqual(Path(argv[2]).read_text(), 'handoff\n')
            self.assertNotIn('shell', popen.call_args.kwargs)

    def test_desktop_switch_bypasses_terminal_and_settles_only_after_success(self):
        conf = {'chain': [self.entry], 'launch_mode': 'desktop', 'back_after_hours': 5}
        with patch.object(m, 'load_config', return_value=conf), \
             patch.object(m, 'detect', return_value=[('codex', self.spec, 'app.desktop')]), \
             patch.object(m, 'project_root', return_value=(self.root, False)), \
             patch.object(m, 'load_state', side_effect=lambda: {}), \
             patch.object(m, 'STATE_FILE', self.root / 'state.json'), \
             patch.object(m, 'STATE_DIR', self.root / 'state'), \
             patch.object(m, 'spawn_detached'), patch.object(m, 'spawn_window') as terminal, \
             patch.object(m, 'settle_low_flags') as settle, patch.object(m, 'launch', return_value=0) as launch:
            m.switch(self.root, 'claude', 'low usage', new_window=True)
            terminal.assert_not_called()
            launch.assert_called_once()
            settle.assert_called_once_with(self.root)
            settle.reset_mock()
            launch.side_effect = RuntimeError('app failed')
            with self.assertRaises(RuntimeError):
                m.switch(self.root, 'claude', 'low usage', new_window=True)
            settle.assert_not_called()


if __name__ == '__main__':
    unittest.main()
