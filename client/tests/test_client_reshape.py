"""Client aihub-1.57.0 reshaped the client into shorter parts (the code audit of Dec 15) without changing what it does: the same verbs and
options, every old name still found where it was, and a computer whose command-line module is missing can still update itself."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

CLIENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLIENT))
import aihub
import modelswitch
from aihubclient import task_agents, task_claims, task_cli, task_lease, task_replies, task_save, tasks, token_backfill, token_usage

AIHUB_VERBS = {'setup', 'enroll', 'computers', 'update', 'init', 'mcp', 'install', 'list', 'pull', 'retry', 'status', 'whoami', 'unlink',
               'rotate-key', 'agent', 'receive', 'link', 'checks', 'headless', 'docker-host', 'doctor', 'preview', 'push', 'sync', 'notice',
               'task', 'skills', 'backups', 'usage', 'lock', 'unlock', 'locks', 'scratchpad', 'secrets', 'hook',
               'worker-stack', 'plan-login', 'worker-timings', 'deploys', 'rehearse', 'repair', 'answers', 'wake', 'undo', 'unsaved', 'tools', 'find', 'signed-updates', 'project-settings', 'talks'}   # the last two aihub-1.100.0; unsaved aihub-1.99.0; tools and find aihub-1.99.0; undo aihub-1.98.0; wake aihub-1.97.0; answers aihub-1.96.0; aihub-1.66.0; plan-login aihub-1.70.0; worker-timings aihub-1.71.0; deploys aihub-1.78.0; rehearse aihub-1.83.0
MODELSWITCH_VERBS = {'detect', 'choose', 'install', 'hook', 'now', 'back', 'back-wait', 'sent', 'send', 'pickup', 'overflow', 'handoff-model',
                     'inbox', 'run', 'launch', 'statusline', 'guard', 'status', 'usage', 'carry'}


def verbs(parser):
    action = next(a for a in parser._actions if a.dest == 'cmd')
    return action.choices


class SameCommandLine(unittest.TestCase):
    def test_aihub_keeps_every_verb_and_option(self):
        found = verbs(aihub.build_parser())
        self.assertEqual(set(found), AIHUB_VERBS)
        args = aihub.build_parser().parse_args(['update', '--kit-project', 'p1', '--force-kit', '--take-hub'])
        self.assertEqual((args.kit_project, args.force_kit, args.take_hub, args.keep_mine), ('p1', True, True, False))
        args = aihub.build_parser().parse_args(['push', '--summary', 's', '--only', 'a', 'b', '--no-merge'])
        self.assertEqual((args.summary, args.only, args.no_merge, args.allow_empty), ('s', ['a', 'b'], True, False))
        self.assertEqual(aihub.build_parser().parse_args(['mcp', '--agent', 'codex']).agent, 'codex')
        self.assertEqual(aihub.split_verb(['--config', 'x', 'locks', '--mine']), (['--config', 'x', 'locks'], ['--mine']))

    def test_modelswitch_keeps_every_verb(self):
        self.assertEqual(set(verbs(modelswitch.build_parser())), MODELSWITCH_VERBS)
        for verb in MODELSWITCH_VERBS - {'launch'}:
            self.assertTrue(callable(getattr(modelswitch, modelswitch.COMMANDS[verb])), verb)

    def test_each_verb_has_one_handler(self):
        cli = aihub.client_part('cli')
        handled = set(cli.STANDALONE) | set(cli.OUTSIDE_FOLDER) | set(cli.FOLDER)
        self.assertEqual(handled, AIHUB_VERBS)
        self.assertFalse(set(cli.STANDALONE) & (set(cli.OUTSIDE_FOLDER) | set(cli.FOLDER)))

    def test_hook_and_mcp_still_choose_the_agent_key(self):
        seen = []
        with patch.object(aihub, 'hook', lambda client, payload: seen.append(aihub.AGENT_KEY_FOR)), patch.object(aihub, 'AGENT_KEY_FOR', ''), \
             patch.object(sys, 'argv', ['aihub.py', 'hook', 'claude-prompt', '{}']):
            aihub.main()
            self.assertEqual(seen, ['claude'])
        with patch.object(aihub, 'mcp_bridge', lambda: seen.append(aihub.AGENT_KEY_FOR)), patch.object(aihub, 'AGENT_KEY_FOR', ''), \
             patch.object(sys, 'argv', ['aihub.py', 'mcp', '--agent', 'opencode']):
            aihub.main()
            self.assertEqual(seen[-1], 'opencode')


class UpdateWithoutTheCommandLine(unittest.TestCase):
    def test_a_bare_update_runs_when_the_command_line_module_cannot_load(self):
        ran = []
        def missing(name): raise ModuleNotFoundError('no aihubclient here', name='aihubclient.cli')
        with patch.object(aihub, 'client_part', missing), patch.object(aihub, 'update', lambda *a, **k: ran.append(a)), patch.object(aihub, 'has_key', lambda: True), \
             patch.object(aihub, 'log', lambda *a: None), patch.object(sys, 'argv', ['aihub.py', 'update']):
            aihub.main()
        self.assertEqual(ran, [()])
        with patch.object(aihub, 'client_part', missing), patch.object(aihub, 'has_key', lambda: False), patch.object(sys, 'argv', ['aihub.py', 'update']):
            with self.assertRaises(ModuleNotFoundError): aihub.main()   # no key: nothing to fetch with
        with patch.object(aihub, 'client_part', missing), patch.object(sys, 'argv', ['aihub.py', 'whoami']):
            with self.assertRaises(ModuleNotFoundError):
                aihub.main()

    def test_a_missing_part_of_a_module_is_fetched_too(self):
        fetched = []
        real = aihub.importlib.import_module
        calls = {'n': 0}
        def flaky(name):
            calls['n'] += 1
            if calls['n'] == 1: raise ModuleNotFoundError('part missing', name='aihubclient.task_claims')
            return real(name)
        with patch.object(aihub.importlib, 'import_module', flaky), patch.object(aihub, 'fetch_parts', lambda here: fetched.append(here)):
            self.assertIs(aihub.client_part('tasks'), tasks)
        self.assertEqual(len(fetched), 1)
        def other(name): raise ModuleNotFoundError('not ours', name='yaml')
        with patch.object(aihub.importlib, 'import_module', other), patch.object(aihub, 'fetch_parts', lambda here: self.fail('fetched')):
            with self.assertRaises(ModuleNotFoundError):
                aihub.client_part('tasks')


class OldNamesStay(unittest.TestCase):
    def test_tasks_still_offers_what_moved_out(self):
        for part in (task_agents, task_claims, task_cli, task_lease, task_replies, task_save):
            for name, value in vars(part).items():
                if callable(value) and getattr(value, '__module__', '') == part.__name__:
                    self.assertIs(getattr(tasks, name), value, f'tasks.{name}')
        self.assertIs(token_usage.backfill_tokens, token_backfill.backfill_tokens)

    def test_a_patch_on_tasks_reaches_the_moved_code(self):
        # task_save._hub_save reports through tasks._report and reads tasks._hp, so a patch on tasks (a test's, or a caller's) still applies
        class FakePatch:
            PATCH_FILE = 'hub-changes.patch'
            @staticmethod
            def save(hub, project, patch, event_id, device): return {'revision': 5}
        said = []
        hub = type('Hub', (), {'log': staticmethod(lambda *a: None)})()
        with tempfile.TemporaryDirectory() as tmp, patch.object(tasks, '_check_lease', lambda t: None), \
             patch.object(tasks, '_hp', lambda hub: FakePatch), \
             patch.object(tasks, '_report', lambda hub, tid, state, detail='': said.append(state)):
            (Path(tmp) / 'hub-changes.patch').write_text('--- a\n+++ b\n', encoding='utf-8')
            answer = task_save._hub_save(hub, {'id': 't1', 'project': 'p1'}, Path(tmp))
        self.assertEqual(said, ['running'])
        self.assertIn('5', answer)

if __name__ == '__main__':
    unittest.main()
