"""A handoff picked up on a computer carries on that computer's own latest conversation on the project (modelswitch pickup), and the agents'
hooks record which conversation that is (aihub.py hook). No network, no real agents or windows."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch

HANDOFF = {'id': 'incoming-1', 'project': 'demo', 'project_name': 'Demo', 'from_label': 'Other PC', 'revision': 3, 'agent': 'claude',
           'note': 'carry on', 'created': 1794000000.0}


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve() / 'demo'
        (self.root / '.aihub').mkdir(parents=True)
        aihub.save(self.root / '.aihub' / 'state.json', {'project': 'demo', 'revision': 3, 'manifest': {}})
        quiet = patch.object(aihub, 'report_conversations')   # never a real report to this computer's hub (aihub-1.31.0)
        quiet.start()
        self.addCleanup(quiet.stop)

    def record(self, agent='claude', **fields):
        known = {agent: {'session': 'abc-123', 'at': time.time(), 'cwd': str(self.root), 'transcript': '', **fields}}
        aihub.save(self.root / '.aihub' / 'conversations.json', known)

    def recorded(self):
        return json.loads((self.root / '.aihub' / 'conversations.json').read_text(encoding='utf-8'))

    def pickup(self, *extra, conf=None, kind='terminal'):
        conf = {'launch_mode': kind, 'chain': [], **(conf or {})}
        with patch.object(modelswitch, 'load_config', return_value=conf), \
             patch.object(modelswitch, 'detect', return_value=[('claude', modelswitch.AGENTS['claude'], 'claude')]), \
             patch.object(modelswitch, 'launch_kind', return_value=kind), \
             patch.object(modelswitch, 'remember'), \
             patch.object(aihub, 'api', side_effect=lambda op, **kw: [HANDOFF] if op == 'handoffs_pending' else HANDOFF), \
             patch.object(aihub, 'pull'), patch.object(modelswitch, 'start_agent', return_value=0) as start, \
             contextlib.redirect_stdout(io.StringIO()):
            modelswitch.main(['pickup', '--id', 'incoming-1', '--dir', str(self.root), *extra])
        return start, None


class PickupTests(Base):
    def test_the_recorded_conversation_is_carried_on_in_its_own_folder(self):
        (self.root / 'web').mkdir()
        self.record(cwd=str(self.root / 'web'))
        start, _ = self.pickup()
        self.assertEqual(start.call_args.kwargs['session'], 'abc-123')
        self.assertEqual(start.call_args.args[3], self.root / 'web')
        self.assertIn('carrying on your own earlier conversation', start.call_args.args[2])
        self.assertIn('revision 3', start.call_args.args[2])
        self.assertEqual(self.recorded()['claude']['session'], 'abc-123')

    def test_a_gone_transcript_or_a_missing_id_falls_back_to_the_latest_conversation_there(self):
        self.record(transcript=str(self.root / 'gone.jsonl'))
        start, _ = self.pickup()
        self.assertEqual(start.call_args.kwargs['session'], modelswitch.LAST_SESSION)
        self.record(session='')
        start, _ = self.pickup()
        self.assertEqual(start.call_args.kwargs['session'], modelswitch.LAST_SESSION)
        self.record(session='bad id; rm -rf /')
        start, _ = self.pickup()
        self.assertEqual(start.call_args.kwargs['session'], modelswitch.LAST_SESSION)

    def test_a_folder_outside_the_project_opens_the_project_itself(self):
        self.record(cwd=str(self.root.parent))
        start, _ = self.pickup()
        self.assertEqual(start.call_args.args[3], self.root)

    def test_a_new_conversation_when_asked_switched_off_too_old_or_never_recorded(self):
        cases = [((), {}, None), (('--new-conversation',), {}, {}), ((), {'handoff_resume_days': 0}, {}),
                 ((), {'handoff_resume_days': 1}, {'at': time.time() - 3 * 86400}), ((), {}, {'session': 'abc'})]
        for extra, conf, fields in cases:
            with self.subTest(extra=extra, conf=conf, fields=fields):
                path = self.root / '.aihub' / 'conversations.json'
                if fields is None:
                    path.unlink(missing_ok=True)
                elif 'session' in fields:  # recorded for another agent only
                    self.record(agent='codex', **fields)
                else:
                    self.record(**fields)
                start, _ = self.pickup(*extra, conf=conf)
                self.assertEqual(start.call_args.kwargs['session'], '')
                self.assertEqual(start.call_args.args[3], self.root)
                self.assertNotIn('carrying on your own earlier conversation', start.call_args.args[2])

    def test_a_desktop_launch_opens_a_new_conversation_and_records_nothing(self):
        self.record()
        before = self.recorded()
        start, _ = self.pickup(kind='desktop')
        self.assertEqual((start.call_args.kwargs['session'], start.call_args.args[3]), ('', self.root))
        self.assertEqual(self.recorded(), before)

    def test_a_pickup_records_its_conversation_for_the_next_one(self):
        start, _ = self.pickup()
        self.assertEqual(start.call_args.kwargs['session'], '')
        known = self.recorded()['claude']
        self.assertEqual((known['session'], known['cwd']), ('', str(self.root)))
        start, _ = self.pickup()  # the hook never filled in an id: the agent's most recent conversation there
        self.assertEqual(start.call_args.kwargs['session'], modelswitch.LAST_SESSION)

    def test_a_window_launch_passes_the_conversation_on(self):
        spec = modelswitch.AGENTS['claude']
        with patch.object(modelswitch, 'spawn_window', return_value=True) as spawn, \
             patch.object(modelswitch, 'agent_bin', return_value='claude'), contextlib.redirect_stdout(io.StringIO()):
            modelswitch.start_in_window({'launch_mode': 'terminal'}, spec, {'agent': 'claude', 'model': ''}, 'the task', self.root, 'abc-123')
        inner = spawn.call_args.args[2]
        self.assertEqual(inner[inner.index('--resume') + 1], 'abc-123')
        argv, _ = modelswitch.build_argv(spec, {'agent': 'claude', 'model': ''}, 'go', modelswitch.LAST_SESSION)
        self.assertIn('--continue', argv)


class HookTests(Base):
    def hook(self, client, payload):
        with patch.object(aihub, 'push'), patch.object(aihub, 'report_status'), patch.object(aihub, 'remember_folder'):
            aihub.hook(client, {'cwd': str(self.root), **payload})

    def test_the_agents_hooks_record_their_conversation(self):
        transcript = self.root / 't.jsonl'
        self.hook('claude-prompt', {'session_id': 'claude-1', 'transcript_path': str(transcript), 'prompt': 'hi'})
        self.hook('codex', {'thread-id': 'codex-1', 'input-messages': ['hi']})
        known = self.recorded()
        self.assertEqual((known['claude']['session'], known['claude']['transcript']), ('claude-1', str(transcript)))
        self.assertEqual((known['codex']['session'], known['codex']['cwd']), ('codex-1', str(self.root)))

    def test_unattended_runs_odd_ids_and_tool_calls_are_left_out(self):
        with patch.dict(os.environ, {'AIHUB_UNATTENDED': '1'}):
            self.hook('claude', {'session_id': 'headless-1'})
        self.hook('claude', {'session_id': 'handoff-7'})
        self.hook('claude', {'session_id': '../../etc'})
        self.hook('claude-tool', {'session_id': 'tool-1', 'tool_name': 'Bash'})
        self.assertFalse((self.root / '.aihub' / 'conversations.json').exists())

    def test_the_same_conversation_is_written_at_most_once_a_minute(self):
        with patch.object(aihub, 'save', wraps=aihub.save) as save:
            aihub.remember_conversation(self.root, 'claude', 'claude-1')
            aihub.remember_conversation(self.root, 'claude', 'claude-1')
            aihub.remember_conversation(self.root, 'claude', 'claude-2')
        self.assertEqual(save.call_count, 2)
        self.assertEqual(self.recorded()['claude']['session'], 'claude-2')

    def test_a_broken_record_never_fails_the_hook(self):
        (self.root / '.aihub' / 'conversations.json').write_text('[not json', encoding='utf-8')
        self.hook('claude', {'session_id': 'claude-1'})
        self.assertEqual(self.recorded()['claude']['session'], 'claude-1')


if __name__ == '__main__':
    unittest.main()
