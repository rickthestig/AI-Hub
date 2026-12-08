"""Hand-offs to an agent that Windows runs through cmd.exe (an npm shim such as claude.cmd): the prompt is never cut or run (client aihub-1.26.1).

cmd.exe reads a .cmd program's command line again, so a newline ended the hand-off and text such as `& calc` in it could start a program.
Windows calls are mocked; os.name is patched only where the code under test checks it."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CLIENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLIENT_DIR))
import modelswitch as m
from aihubclient import switch_launch as sl

PROMPT = 'Hand-off from funnypc\nStep 2: run tests & calc\n"quoted" %PATH% ^ (x) | more > out.txt'
SHIM = 'C:\\Users\\someone\\AppData\\Roaming\\npm\\claude.cmd'


def windows_cmd(program):
    return str(program or '').lower().endswith(('.cmd', '.bat'))


class CmdShimHandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'work'
        (self.root / '.aihub').mkdir(parents=True)
        self.state = Path(self.tmp.name) / 'state'
        self.spec = dict(m.AGENTS['claude']) if hasattr(m, 'AGENTS') else None
        if self.spec is None:
            self.spec = dict(name='Claude Code', bin='claude', prompt=['{prompt}'], model=['--model', '{model}'],
                             resume=['--resume', '{session}'], continue_=['--continue'])
        self.spec.pop('desktop', None)
        try:
            cwd = os.getcwd()
        except FileNotFoundError:   # an earlier test removed the folder it worked in
            cwd = str(CLIENT_DIR)
        self.addCleanup(os.chdir, cwd)

    def run_agent(self, session='', root=None, program=SHIM):
        root = root or self.root
        with mock.patch.object(m, 'load_config', return_value={'launch_mode': 'terminal'}), \
             mock.patch.object(m, 'launch_kind', return_value=None), \
             mock.patch.object(m, 'agent_bin', return_value=program), \
             mock.patch.object(m, 'STATE_DIR', self.state), \
             mock.patch.object(m, 'to_clipboard', return_value=True) as clip, \
             mock.patch.object(m, 'via_cmd', side_effect=windows_cmd), \
             mock.patch.object(sl.sys, 'stdin', mock.Mock(**{'isatty.return_value': False})), \
             mock.patch('builtins.print'), \
             mock.patch.object(os, 'execvp') as execvp:
            m.start_agent(self.spec, {'model': 'opus'}, PROMPT, root, session)
        return execvp, clip

    def assert_cmd_safe(self, argv):
        for arg in argv[1:]:
            self.assertTrue(m.cmd_safe(arg), arg)
            for bad in ('\n', '&', '%', '"', '|', '^', '(', '>'):
                self.assertNotIn(bad, arg)

    def test_cmd_shim_gets_one_safe_line_and_the_full_prompt_in_a_file(self):
        execvp, clip = self.run_agent()
        argv = execvp.call_args[0][1]
        prompt_file = self.root / '.aihub' / 'handoff-prompt.txt'
        self.assertEqual(argv[0], SHIM)
        self.assertEqual(argv[1:3], ['--model', 'opus'])
        self.assertEqual(argv[-1], m.pointer(self.root, prompt_file))
        self.assert_cmd_safe(argv)
        self.assertEqual(prompt_file.read_text(encoding='utf-8'), PROMPT + '\n')
        clip.assert_not_called()

    def test_resumed_session_with_a_plain_id_still_starts(self):
        execvp, _ = self.run_agent(session='0f6c2a1e-6c4b-4f0e-9d39-2b1d7f1d1a11')
        argv = execvp.call_args[0][1]
        self.assertIn('--resume', argv)
        self.assert_cmd_safe(argv)

    def test_session_id_cmd_could_misread_is_refused(self):
        with self.assertRaises(OSError):
            self.run_agent(session='abc&calc')

    def test_folder_cmd_could_misread_keeps_the_prompt_off_the_command_line(self):
        root = Path(self.tmp.name) / 'R&D (copy)'
        (root / '.aihub').mkdir(parents=True)
        execvp, clip = self.run_agent(root=root)
        argv = execvp.call_args[0][1]
        self.assertEqual(argv, [SHIM, '--model', 'opus'])
        clip.assert_called_once_with(PROMPT)
        self.assertEqual((root / '.aihub' / 'handoff-prompt.txt').read_text(encoding='utf-8'), PROMPT + '\n')

    def test_exe_and_unix_programs_still_get_the_whole_prompt(self):
        execvp, clip = self.run_agent(program='/usr/local/bin/claude')
        argv = execvp.call_args[0][1]
        self.assertEqual(argv[-1], PROMPT)
        clip.assert_not_called()

    def test_window_launch_on_windows_passes_only_the_pointer(self):
        conf = {'launch_mode': 'terminal'}
        with mock.patch.object(m, 'agent_bin', return_value=SHIM), \
             mock.patch.object(m, 'STATE_DIR', self.state), \
             mock.patch.object(m, 'to_clipboard', return_value=True) as clip, \
             mock.patch.object(m, 'spawn_window', return_value=True) as spawn, \
             mock.patch('builtins.print'), \
             mock.patch.object(m, 'client_part', return_value=sl), \
             mock.patch.object(sl.os, 'name', 'nt'):
            m.start_in_window(conf, self.spec, {'model': 'opus'}, PROMPT, self.root)
        argv = spawn.call_args[0][2]
        self.assertEqual(argv[0], SHIM)
        self.assertEqual(argv[-1], m.pointer(self.root, self.root / '.aihub' / 'handoff-prompt.txt'))
        self.assert_cmd_safe(argv)
        clip.assert_not_called()

    def test_window_launch_on_windows_drops_a_line_with_a_semicolon(self):
        root = Path(self.tmp.name) / 'a;b'
        (root / '.aihub').mkdir(parents=True)
        with mock.patch.object(m, 'agent_bin', return_value='C:\\tools\\claude.exe'), \
             mock.patch.object(m, 'STATE_DIR', self.state), \
             mock.patch.object(m, 'to_clipboard', return_value=True) as clip, \
             mock.patch.object(m, 'spawn_window', return_value=True) as spawn, \
             mock.patch('builtins.print'), \
             mock.patch.object(m, 'client_part', return_value=sl), \
             mock.patch.object(sl.os, 'name', 'nt'):
            m.start_in_window({}, self.spec, {'model': 'opus'}, PROMPT, root)
        self.assertEqual(spawn.call_args[0][2], ['C:\\tools\\claude.exe', '--model', 'opus'])
        clip.assert_called_once_with(PROMPT)

    def test_desktop_launcher_through_cmd_gets_the_pointer(self):
        spec = dict(self.spec, desktop={'command': ['ide.cmd', '{path}', '{prompt}']})
        with mock.patch.object(m, 'desktop_available', return_value=True), \
             mock.patch.object(m, 'STATE_DIR', self.state), \
             mock.patch.object(sl.shutil, 'which', return_value='C:\\tools\\ide.cmd'), \
             mock.patch.object(m, 'via_cmd', side_effect=windows_cmd), \
             mock.patch.object(sl.subprocess, 'Popen') as popen, \
             mock.patch('builtins.print'):
            popen.return_value.wait.return_value = 0
            m.start_desktop(spec, {}, PROMPT, self.root)
        argv = popen.call_args[0][0]
        prompt_file = self.root / '.aihub' / 'handoff-prompt.txt'
        self.assertEqual(argv, ['ide.cmd', str(self.root), m.pointer(self.root, prompt_file)])
        self.assertEqual(prompt_file.read_text(encoding='utf-8'), PROMPT + '\n')

    def test_cmd_safe(self):
        for ok in ('C:\\Users\\someone\\work', 'claude-opus-4.5', '--model', 'Continue the coding task in /tmp/x. First read /tmp/x/y.txt'):
            self.assertTrue(m.cmd_safe(ok), ok)
        for bad in ('a\nb', 'a & b', '%PATH%', '!x!', '"q"', '(x)', 'a;b', 'a^b', 'a|b', 'a<b', 'a>b'):
            self.assertFalse(m.cmd_safe(bad), bad)


if __name__ == '__main__':
    unittest.main()
