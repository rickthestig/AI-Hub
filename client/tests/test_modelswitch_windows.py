"""Cross-platform window-launch regressions; Windows process calls are mocked."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modelswitch as m


class WindowLaunchTests(unittest.TestCase):
    def setUp(self):
        self.inner = [r'C:\Program Files\Python\python.exe',
                      r'C:\Work & Notes\modelswitch.py', 'launch', '--dir',
                      r'C:\Work & Notes']

    def test_windows_terminal_forces_new_window(self):
        with patch.object(m.sys, 'platform', 'win32'), \
             patch.object(m.shutil, 'which', return_value='wt.exe'), \
             patch.dict(m.os.environ, {}, clear=True):
            self.assertEqual(m.terminal_command({}, 'work', self.inner),
                             ['wt.exe', '-w', 'new', 'new-tab', '-d', 'work'] + self.inner)

    def test_windows_console_has_interactive_handles_and_no_shell(self):
        with patch.object(m.sys, 'platform', 'win32'), \
             patch.object(m.shutil, 'which', return_value=None), \
             patch.dict(m.os.environ, {}, clear=True), \
             patch.object(m.subprocess, 'Popen') as popen:
            popen.return_value.wait.return_value = 0
            self.assertTrue(m.spawn_window({}, 'work', self.inner))
            args, kwargs = popen.call_args
            self.assertEqual(args[0], self.inner)
            self.assertEqual(kwargs, {'cwd': 'work', 'creationflags': 0x10})

    def test_windows_custom_argv_preserves_spaces(self):
        with patch.object(m.sys, 'platform', 'win32'):
            custom = [r'C:\Program Files\Terminal\terminal.exe', '--']
            self.assertEqual(m.terminal_command({'terminal': custom}, 'work', self.inner),
                             custom + self.inner)
            with self.assertRaises(RuntimeError):
                m.terminal_command({'terminal': 'ambiguous command string'}, 'work', self.inner)

    def test_linux_prefers_desktop_window_even_inside_tmux(self):
        with patch.object(m.sys, 'platform', 'linux'), \
             patch.dict(m.os.environ, {'TMUX': 'session'}, clear=True), \
             patch.object(m.shutil, 'which', side_effect=lambda name: name if name in ('tmux', 'xdg-terminal-exec') else None):
            self.assertEqual(m.terminal_command({}, 'work', ['python3', 'helper.py']),
                             ['xdg-terminal-exec', 'python3', 'helper.py'])

    def test_missing_terminal_and_process_failure(self):
        with patch.object(m.sys, 'platform', 'linux'), \
             patch.dict(m.os.environ, {}, clear=True), \
             patch.object(m.shutil, 'which', return_value=None):
            self.assertFalse(m.spawn_window({}, 'work', self.inner))

    def test_immediate_launcher_failure_is_reported(self):
        with patch.object(m, 'terminal_command', return_value=['terminal']), \
             patch.object(m.subprocess, 'Popen') as popen, patch.object(m, 'say'):
            popen.return_value.wait.return_value = 230
            self.assertFalse(m.spawn_window({}, 'work', self.inner))
            popen.return_value.wait.side_effect = m.subprocess.TimeoutExpired('terminal', .5)
            self.assertTrue(m.spawn_window({}, 'work', self.inner))
        with patch.object(m, 'terminal_command', return_value=['terminal']), \
             patch.object(m.subprocess, 'Popen', side_effect=OSError('test failure')), \
             patch.object(m, 'say'):
            self.assertFalse(m.spawn_window({}, 'work', self.inner))


if __name__ == '__main__':
    unittest.main()
