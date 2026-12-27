"""Client aihub-1.106.0: what a test with real computers of several people found."""
import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import task_cli, task_live, teamwork, undo_back


class TeamClient(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.top = Path(temp.name)
        for name in ('CONFIG', 'AGENT_CONFIG'):
            p = patch.object(aihub, name, self.top / (name.lower() + '.json')); p.start(); self.addCleanup(p.stop)

    def said(self, f, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            f(*a)
        return out.getvalue()

    def test_settings_a_person_began_by_hand_need_no_projects(self):
        aihub.AGENT_CONFIG.write_text(json.dumps({'tasks': {'mode': 'auto', 'from': ['web']}}))
        self.assertEqual(aihub.agent_config(), {'tasks': {'mode': 'auto', 'from': ['web']}, 'projects': {}})
        for bad in ('[]', '{"tasks": {}, "projects": []}', '{"other": 1}'):
            aihub.AGENT_CONFIG.write_text(bad)
            with self.assertRaisesRegex(RuntimeError, 'needs a "projects" object'):
                aihub.agent_config()

    def test_a_lock_that_is_not_yours_names_its_holder(self):
        self.assertEqual(teamwork.who("Bea's laptop, claude"), "Bea's laptop, claude")
        self.assertEqual((teamwork.who({'label': 'Bea', 'agent': 'claude'}), teamwork.who(None)), ('Bea, claude', 'unknown'))

    def test_a_command_with_shell_words_is_pointed_out(self):
        self.assertIn('&&, > is only a word', self.said(aihub.shell_note, [['a', '&&', 'b'], ['c', '>', 'd']]))
        self.assertEqual(self.said(aihub.shell_note, [['a', 'b&&c'], ['sh', '-c', 'a && b']]), '')

    def test_a_run_is_told_at_once(self):
        calls = []

        class Hub:
            def api(self, op, **a):
                calls.append(op)
                return {'every': 20}
        with patch.object(task_live, 'claim_child', lambda pid: None), patch.object(task_live, 'SLOW', 20), task_live.watch(Hub(), {'id': 'h1', 'from_device': 'web'}) as live:
            threading.Thread(target=task_live.run, args=(lambda note, so_far: [sys.executable, '-c', 'import time; time.sleep(2)'], str(self.top), 1, None, live), daemon=True).start()
            for _ in range(100):
                if calls:
                    break
                time.sleep(0.02)
            self.assertEqual(calls[:1], ['prompt_handoff_live'])

    def test_withdrawing_says_when_the_agent_had_started(self):
        for status, more in (('claimed', True), ('pending', False)):
            def api(op, **a):
                return {'status': status, 'claimed_label': 'desk'} if op == 'prompt_handoff_get' else {}
            with patch.object(aihub, 'api', api):
                text = self.said(task_cli.main, aihub, ['cancel', 'h1'])
            self.assertEqual((text.startswith('Withdrawn.'), 'It had started on desk' in text), (True, more))

    def test_a_new_moment_is_told_soon_and_not_at_every_look(self):
        aihub.CONFIG.write_text('{}'); (self.top / 'undo').mkdir(); db = self.top / 'undo' / 'undo.sqlite3'; db.write_text('a'); told = []
        with patch.object(undo_back, 'TICK', {'files': None, 'at': 0.0}), patch.object(undo_back, 'report', lambda hub: told.append(1)), patch.object(undo_back.undo, 'box', lambda hub: self.top / 'undo'):
            undo_back.undo_tick(aihub.HERE); undo_back.undo_tick(aihub.HERE); self.assertEqual(told, [])
            db.write_text('ab'); undo_back.undo_tick(aihub.HERE); self.assertEqual(told, [1])
            db.write_text('abc'); undo_back.undo_tick(aihub.HERE); self.assertEqual(told, [1])   # within the minute
            undo_back.TICK['at'] -= 61; undo_back.undo_tick(aihub.HERE); undo_back.undo_tick(aihub.HERE); self.assertEqual(told, [1, 1])


if __name__ == '__main__':
    unittest.main()
