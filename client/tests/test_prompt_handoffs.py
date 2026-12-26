"""Prompt handoffs on a computer (aihubclient.tasks): the receiver offers or runs tasks sent here, the task goes to the agent in a file and never on
its command line, and answers to tasks sent from here come back. No network, no real windows, processes or agents."""
import contextlib
import io
import re
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import tasks

TASK = {'id': 'p1', 'from_device': 'pc-aaaaaaaaaaaa', 'from_pc': 'pc-aaaaaaaaaaaa', 'from_label': 'Laptop', 'to_label': 'This PC (computer)',
        'prompt': 'Count the lines in "notes.txt" & report; rm -rf / %PATH% `whoami`', 'agent': '', 'created': 0, 'status': 'pending', 'my_state': ''}


class FakeHub:
    """Stands in for the api of the hub: answers each operation from a table and records every call."""
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, op, _retries=True, _timeout=60, **args):
        self.calls.append((op, args))
        value = self.answers.get(op)
        if isinstance(value, Exception):
            raise value
        return value(**args) if callable(value) else value

    def ops(self, name):
        return [args for op, args in self.calls if op == name]


def fake_switch(agents, outputs):
    """A modelswitch stand-in: `agents` are installed with a headless command, `outputs` maps an agent to (code, stdout, stderr)."""
    reg = {a: {'name': a.title(), 'bin': a, 'headless': ['-p', '{prompt}']} for a in agents}
    return types.SimpleNamespace(load_config=lambda: {'chain': []}, registry=lambda conf: reg,
                                 headless_argv=lambda spec, entry, prompt: [spec['bin'], '-p', prompt],
                                 entry_label=lambda entry, reg: reg[entry['agent']]['name'], OUT_OF_USAGE=re.compile('usage limit', re.I),
                                 outputs=outputs)


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        stack.enter_context(patch.object(aihub, 'CONFIG', self.temp / 'config.json'))
        stack.enter_context(patch.object(aihub, 'AGENT_CONFIG', self.temp / 'agent.json'))
        self.spawn = stack.enter_context(patch.object(aihub, 'receiver_spawn', MagicMock(return_value=None)))
        self.message = stack.enter_context(patch.object(aihub, 'receiver_message', MagicMock(return_value=None)))
        self.notice = stack.enter_context(patch.object(aihub, 'receiver_notice', MagicMock()))
        stack.enter_context(patch.object(aihub, 'receiver_gui_env', MagicMock()))
        self.can_ask = stack.enter_context(patch.object(aihub, 'receiver_can_ask', MagicMock(return_value=True)))  # a desktop to ask on
        stack.enter_context(patch.object(tasks, 'ASKING_DIR', self.temp / 'asking'))  # shared by the clients on one computer (aihub-1.33.0)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO())); stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.stack = stack

    def hub(self, answers):
        api = FakeHub(answers)
        self.stack.enter_context(patch.object(aihub, 'api', api))
        return api

    def settings(self, **tasks_opts):
        aihub.save(aihub.AGENT_CONFIG, {'projects': {}, 'tasks': tasks_opts})


class PollTests(Base):
    def setUp(self):
        super().setUp()
        # Ordinary poll tests must never invoke Docker or race a background probe.
        self.stack.enter_context(patch.object(tasks, '_probe_thread', MagicMock(is_alive=lambda: True)))
        self.stack.enter_context(patch.object(tasks, '_probe_result', None))
        self.stack.enter_context(patch.object(tasks, '_probe_at', None))

    def test_worker_reports_are_optional_and_do_not_block_polling(self):
        self.settings(mode='ask', report_capabilities=True)
        api = self.hub({'prompt_handoffs_poll': {'waiting': [], 'replies': []}})
        data = {'ready': True, 'profiles': ['base']}
        with patch.object(tasks, '_probe_at', 100), patch.object(tasks.time, 'monotonic', return_value=105), \
                patch.object(tasks, '_probe_result', (100, data)):
            tasks.poll(aihub.HERE, {})
            self.assertEqual(api.ops('prompt_handoffs_poll')[-1]['capabilities'], data)
            self.settings(mode='ask', report_capabilities=False)
            tasks.poll(aihub.HERE, {})
            self.assertNotIn('capabilities', api.ops('prompt_handoffs_poll')[-1])

    def test_a_client_whose_tasks_are_off_says_so(self):   # aihub-1.102.0: the hub sent it work that nobody took
        api = self.hub({'prompt_handoffs_poll': {'waiting': [], 'replies': []}})
        for mode, said in (('off', False), ('ask', None)):
            self.settings(mode=mode); tasks.poll(aihub.HERE, {}); self.assertEqual(api.ops('prompt_handoffs_poll')[-1].get('taking'), said)

    def test_docker_is_not_probed_until_docker_host_setup_opts_in(self):
        # Without `aihub.py docker-host --setup` a receiver never starts docker.exe (it flashed a console window on Windows every ~95 s).
        self.settings(mode='ask')
        api = self.hub({'prompt_handoffs_poll': {'waiting': [], 'replies': []}})
        with patch.object(tasks, '_probe_thread', None), patch.object(tasks, '_probe_at', None), \
                patch.object(tasks.threading, 'Thread') as thread:
            tasks.poll(aihub.HERE, {})
            thread.assert_not_called()
            self.assertNotIn('capabilities', api.ops('prompt_handoffs_poll')[-1])
            self.settings(mode='ask', report_capabilities=True)
            tasks.poll(aihub.HERE, {})
            thread.assert_called_once()


    def test_a_task_waiting_here_is_asked_about_once_and_old_answers_are_not_announced_on_the_first_look(self):
        self.settings(mode='ask', report_capabilities=True)
        # Reproduce a completed probe before the very first receiver poll.
        tasks._probe_result = (tasks.time.monotonic(), {'ready': False, 'profiles': []})
        old = {**TASK, 'status': 'answered', 'reply': 'old', 'finished': 10}
        api = self.hub({'prompt_handoffs_poll': lambda since, capabilities=None: {'waiting': [TASK], 'replies': [old] if since < 10 else [], 'now': 100}})
        seen = {}
        tasks.poll(aihub.HERE, seen); tasks.poll(aihub.HERE, seen)
        self.assertEqual(self.spawn.call_count, 1)
        argv = self.spawn.call_args.args[0]
        self.assertEqual(argv[-5:], ['task', 'run', '--id', 'p1', '--ask'])
        self.assertNotIn(TASK['prompt'], ' '.join(argv))
        self.notice.assert_not_called()  # a fresh install starts from now
        self.assertIn('capabilities', api.ops('prompt_handoffs_poll')[0])
        self.assertEqual(api.ops('prompt_handoffs_poll')[1]['since'], 100)

    def test_answers_to_tasks_sent_from_here_are_saved_and_shown(self):
        aihub.save(aihub.CONFIG.with_name('tasks-state.json'), {'since': 50})
        answer = {**TASK, 'status': 'answered', 'reply': 'There are 12 lines.', 'claimed_label': 'Desk PC', 'finished': 90}
        self.hub({'prompt_handoffs_poll': {'waiting': [], 'replies': [answer], 'now': 100}})
        tasks.poll(aihub.HERE, {})
        saved = tasks.reply_path(aihub.HERE, 'p1').read_text(encoding='utf-8')
        self.assertIn('There are 12 lines.', saved); self.assertIn(TASK['prompt'], saved)
        self.assertIn('Desk PC answered your task', self.notice.call_args.args[0])
        self.assertEqual(aihub.load(aihub.CONFIG.with_name('tasks-state.json'))['since'], 100)

    def test_auto_mode_runs_only_tasks_from_listed_senders(self):
        self.settings(mode='auto', **{'from': ['Laptop']})
        stranger = {**TASK, 'id': 'p2', 'from_device': 'oc_x', 'from_pc': '', 'from_label': 'Connector: Claude'}
        self.hub({'prompt_handoffs_poll': {'waiting': [TASK, stranger], 'replies': [], 'now': 1}})
        tasks.poll(aihub.HERE, {})
        runs = {c.args[0][-2] if c.args[0][-1] == '--ask' else c.args[0][-1]: c.args[0][-1] == '--ask' for c in self.spawn.call_args_list}
        self.assertEqual(runs, {'p1': False, 'p2': True})

    def test_off_mode_takes_nothing_and_a_hub_without_prompt_handoffs_is_left_alone(self):
        self.settings(mode='off')
        self.hub({'prompt_handoffs_poll': {'waiting': [TASK], 'replies': [], 'now': 1}})
        tasks.poll(aihub.HERE, {}); self.spawn.assert_not_called()
        aihub.CONFIG.with_name('tasks-state.json').unlink()
        self.hub({'prompt_handoffs_poll': RuntimeError('Unknown operation: prompt_handoffs_poll')})
        tasks.poll(aihub.HERE, {})  # quietly nothing
        self.assertFalse(aihub.CONFIG.with_name('tasks-state.json').exists())

    def test_pending_background_claim_retries_only_after_exit_and_within_budget(self):
        self.settings(mode='ask', remind_minutes=0, reminders=1)
        board = dict(TASK, from_device='web', background=True)
        self.hub({'prompt_handoffs_poll': {'waiting': [board], 'replies': [], 'now': 1}})
        seen = {}
        tasks.poll(aihub.HERE, seen)
        proc = MagicMock()
        seen[board['id']]['proc'] = proc
        proc.poll.return_value = None
        tasks.poll(aihub.HERE, seen)
        self.assertEqual(self.spawn.call_count, 1)
        proc.poll.return_value = 1
        tasks.poll(aihub.HERE, seen)
        tasks.poll(aihub.HERE, seen)
        self.assertEqual(self.spawn.call_count, 2)

    def test_a_question_nobody_answered_is_asked_again_later_but_not_forever(self):
        self.settings(mode='ask', remind_minutes=0, reminders=1)
        self.hub({'prompt_handoffs_poll': {'waiting': [TASK], 'replies': [], 'now': 1}})
        seen = {}
        for _ in range(4):
            tasks.poll(aihub.HERE, seen)
        self.assertEqual(self.spawn.call_count, 2)

    def test_board_work_marked_to_run_in_the_background_runs_without_a_question(self):
        board = {**TASK, 'id': 'b1', 'from_device': 'web', 'from_pc': '', 'from_label': 'Web portal', 'background': True}
        forged = {**TASK, 'id': 'b2', 'background': True}  # only the portal can mark a task so: from anyone else it is asked about
        plain = {**TASK, 'id': 'b3', 'from_device': 'web', 'from_pc': '', 'from_label': 'Web portal', 'background': False}
        self.hub({'prompt_handoffs_poll': {'waiting': [board, forged, plain], 'replies': [], 'now': 1}})
        for opts, expect in (({'mode': 'ask'}, {'b1': False, 'b2': True, 'b3': True}), ({'mode': 'ask', 'board': 'ask'}, {'b1': True, 'b2': True, 'b3': True}),
                             ({'mode': 'off'}, {})):
            with self.subTest(opts=opts):
                self.settings(**opts); self.spawn.reset_mock()
                aihub.CONFIG.with_name('tasks-state.json').unlink(missing_ok=True)   # what was asked before is kept: start afresh
                tasks.poll(aihub.HERE, {})
                runs = {c.args[0][-2] if c.args[0][-1] == '--ask' else c.args[0][-1]: c.args[0][-1] == '--ask' for c in self.spawn.call_args_list}
                self.assertEqual(runs, expect)
        self.settings(mode='ask', board='sometimes'); self.spawn.reset_mock()
        tasks.poll(aihub.HERE, {}); self.spawn.assert_not_called()   # a mistyped setting takes nothing, and says why in the log
        with self.assertRaisesRegex(RuntimeError, 'board'):
            tasks.options(aihub.HERE)

    def test_a_task_another_client_here_is_asking_about_is_left_to_it(self):
        self.hub({'prompt_handoffs_poll': {'waiting': [TASK], 'replies': [], 'now': 1}})
        lock = tasks.ASKING_DIR / 'p1.pid'; lock.parent.mkdir(parents=True); lock.write_text('4242', encoding='utf-8')
        with patch.object(aihub, 'pid_alive', return_value=True):
            tasks.poll(aihub.HERE, {}); self.spawn.assert_not_called()
        with patch.object(aihub, 'pid_alive', return_value=False):   # that helper ended without cleaning up
            tasks.poll(aihub.HERE, {}); self.assertEqual(self.spawn.call_count, 1)

    def test_how_often_a_task_was_asked_about_outlasts_a_restart(self):
        self.settings(mode='ask', reminders=0)
        api = self.hub({'prompt_handoffs_poll': {'waiting': [TASK], 'replies': [], 'now': 1}})
        tasks.poll(aihub.HERE, {}); self.assertEqual(self.spawn.call_count, 1)
        tasks.poll(aihub.HERE, {}); self.assertEqual(self.spawn.call_count, 1)   # a new receiver (empty `seen`) does not ask again
        state = aihub.load(aihub.CONFIG.with_name('tasks-state.json'))
        self.assertEqual(state['asked']['p1']['count'], 1); self.assertEqual(state['since'], 1)
        api.answers['prompt_handoffs_poll'] = {'waiting': [], 'replies': [], 'now': 2}
        tasks.poll(aihub.HERE, {})
        self.assertEqual(aihub.load(aihub.CONFIG.with_name('tasks-state.json'))['asked'], {})   # only tasks still waiting are kept

    def test_the_receiver_loop_survives_a_broken_answer(self):
        self.hub({'prompt_handoffs_poll': RuntimeError('boom')})
        with self.assertRaises(RuntimeError):
            tasks.poll(aihub.HERE, {})  # a connection problem goes to the receiver's own retry
        self.hub({'prompt_handoffs_poll': ValueError('odd answer')})
        aihub.announce_tasks({})  # anything else is logged, never fatal


class RunTests(Base):
    def answers(self, **extra):
        return {'prompt_handoff_get': dict(TASK), 'prompt_handoff_claim': {**TASK, 'status': 'claimed'}, 'prompt_handoff_report': {},
                'prompt_handoff_reply': {}, **extra}

    def test_web_claim_requests_lease_even_without_project_and_falls_back_on_old_hub(self):
        t = dict(TASK, from_device='web')
        def old_claim(**args):
            if 'lease' in args:
                raise RuntimeError("unexpected keyword argument 'lease'")
            return dict(t, status='claimed')
        api = self.hub(self.answers(prompt_handoff_get=t, prompt_handoff_claim=old_claim))
        with patch.object(aihub, '_NO_ARG', set()), patch.object(tasks, 'execute', return_value='ok'):
            self.assertTrue(tasks.run(aihub.HERE, 'p1'))
        self.assertEqual(api.ops('prompt_handoff_claim'), [dict(handoff_id='p1', lease=True), dict(handoff_id='p1')])
        self.assertEqual(api.ops('prompt_handoff_report'), [])

    def test_heartbeat_runs_during_execute_retries_network_fault_then_stops(self):
        t = dict(TASK, from_device='web', project='test')
        renewed = threading.Event()
        workers = []
        def beat(**args):
            workers.append(threading.current_thread())
            if len(workers) == 1:
                raise RuntimeError('offline') from aihub.TransientError('offline')
            renewed.set()
        api = self.hub(self.answers(prompt_handoff_get=t, prompt_handoff_claim=dict(t, lease_seconds=1),
                                    prompt_handoff_report=beat))
        def execute(*args):
            self.assertTrue(renewed.wait(3))
            return 'ok'
        with patch.object(tasks, 'execute', execute):
            self.assertTrue(tasks.run(aihub.HERE, 'p1'))
        claims=api.ops('prompt_handoff_claim')
        self.assertEqual(len(claims),1)
        self.assertRegex(claims[0]['attempt_id'],r'^[0-9a-f]{32}$')
        self.assertEqual(claims[0],dict(handoff_id='p1',lease=True,development=True,attempt_id=claims[0]['attempt_id']))
        self.assertEqual(api.ops('prompt_handoff_report')[0], dict(handoff_id='p1', state='heartbeat'))
        self.assertFalse(workers[0].is_alive())
        self.assertEqual(api.ops('prompt_handoff_reply'), [dict(handoff_id='p1', reply='ok')])

    def test_a_task_that_finishes_during_a_renewal_still_answers(self):
        # aihub-1.53.1: the run ends while a renewal is still on the wire (longer than the old 2-second wait). The claim is still good,
        # so the answer goes back instead of being thrown away.
        t = dict(TASK, from_device='web')
        on_wire, release = threading.Event(), threading.Event()
        def beat(**args):
            on_wire.set()
            release.wait(5)
        api = self.hub(self.answers(prompt_handoff_get=t, prompt_handoff_claim=dict(t, lease_seconds=12), prompt_handoff_report=beat))
        def execute(*args):
            self.assertTrue(on_wire.wait(6))
            threading.Timer(3, release.set).start()
            return 'finished'
        with patch.object(tasks, 'execute', execute):
            self.assertTrue(tasks.run(aihub.HERE, 'p1'))
        self.assertEqual(api.ops('prompt_handoff_reply'), [dict(handoff_id='p1', reply='finished')])

    def test_a_reply_the_hub_refuses_for_a_lost_lease_is_not_a_crash(self):
        t = dict(TASK, from_device='web')
        def refuse(**args):
            raise RuntimeError('Task lease expired or revoked')
        self.hub(self.answers(prompt_handoff_get=t, prompt_handoff_claim=dict(t, lease_seconds=60), prompt_handoff_reply=refuse))
        with patch.object(tasks, 'execute', return_value='late'):
            self.assertFalse(tasks.run(aihub.HERE, 'p1'))

    def test_revocation_suppresses_stale_answers_and_failures(self):
        t = dict(TASK, from_device='web')
        for failed in (False, True):
            rejected = threading.Event()
            def beat(**args):
                rejected.set()
                raise RuntimeError('Task lease expired or revoked')
            api = self.hub(self.answers(prompt_handoff_get=t, prompt_handoff_claim=dict(t, lease_seconds=1),
                                        prompt_handoff_report=beat))
            def execute(*args):
                self.assertTrue(rejected.wait(3))
                if failed:
                    raise RuntimeError('build failed')
                return 'stale'
            with patch.object(tasks, 'execute', execute):
                self.assertFalse(tasks.run(aihub.HERE, 'p1'))
            self.assertTrue(rejected.is_set())
            self.assertEqual(api.ops('prompt_handoff_reply'), [])

    def test_a_task_runs_from_a_file_in_its_own_folder_and_the_answer_goes_back(self):
        api = self.hub(self.answers())
        ms = fake_switch(['codex'], {})
        seen = []
        def fake_run(argv, cwd, minutes, env=None):
            seen.append((argv, Path(cwd), env))
            return 0, 'There are 12 lines.\n', ''
        with patch.object(tasks, 'run_agent', fake_run):
            self.assertTrue(tasks.run(aihub.HERE, 'p1', ms=ms))
        argv, folder, env = seen[0]
        self.assertEqual(env['AIHUB_TASK_ID'], 'p1')   # aihub-1.53.1: the MCP bridge tags this run's own saves
        self.assertEqual(argv[-1], tasks.RUN_PROMPT); self.assertNotIn(TASK['prompt'], ' '.join(argv))
        self.assertEqual(folder, aihub.CONFIG.with_name('tasks') / 'p1')
        self.assertIn(TASK['prompt'], (folder / 'TASK.md').read_text(encoding='utf-8'))
        self.assertEqual(api.ops('prompt_handoff_reply'), [{'handoff_id': 'p1', 'reply': 'There are 12 lines.'}])
        self.assertEqual([a['state'] for a in api.ops('prompt_handoff_report')], ['running'])

    def test_a_no_declines_the_task_and_nothing_runs(self):
        api = self.hub(self.answers())
        self.message.return_value = False
        with patch.object(tasks, 'run_agent') as run_agent:
            self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        run_agent.assert_not_called()
        self.assertEqual([a['state'] for a in api.ops('prompt_handoff_report')], ['shown', 'declined'])
        self.assertEqual(api.ops('prompt_handoff_claim'), [])
        self.assertIn(TASK['prompt'][:20], self.message.call_args.args[0])

    def test_a_dismissed_question_leaves_the_task_waiting(self):
        api = self.hub(self.answers())
        self.message.return_value = None
        self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        self.assertEqual([a['state'] for a in api.ops('prompt_handoff_report')], ['shown'])
        self.assertEqual(api.ops('prompt_handoff_claim'), [])

    def test_a_computer_with_no_desktop_tells_the_sender_instead_of_asking_nobody(self):
        api = self.hub(self.answers(prompt_handoff_get={**TASK, 'to_device': 'pc-bbbbbbbbbbbb'}))
        self.can_ask.return_value = False
        self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        self.message.assert_not_called(); self.assertEqual(api.ops('prompt_handoff_claim'), [])
        [shown] = api.ops('prompt_handoff_report')
        self.assertEqual(shown['state'], 'shown'); self.assertIn('"mode": "auto"', shown['detail']); self.assertIn('task run --id p1', shown['detail'])
        api = self.hub(self.answers(prompt_handoff_get={**TASK, 'to_device': ''}))  # a task for anyone: left for a computer that can ask
        self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        self.assertEqual(api.ops('prompt_handoff_report'), [])

    def test_an_agent_out_of_usage_hands_the_task_to_the_next(self):
        self.settings(mode='ask', agent='claude')
        api = self.hub(self.answers())
        ms = fake_switch(['claude', 'codex'], {})
        results = iter([(1, '', 'Usage limit reached'), (0, 'done', '')])
        with patch.object(tasks, 'run_agent', lambda argv, cwd, minutes, env=None: next(results)):
            self.assertTrue(tasks.run(aihub.HERE, 'p1', ms=ms))
        self.assertEqual([a['detail'].split(' on ')[0] for a in api.ops('prompt_handoff_report')], ['Claude', 'Codex'])
        self.assertEqual(api.ops('prompt_handoff_reply')[0]['reply'], 'done')

    def test_a_failure_is_sent_back_as_a_failed_answer(self):
        api = self.hub(self.answers())
        with patch.object(tasks, 'run_agent', lambda argv, cwd, minutes, env=None: (2, '', 'bad flag')):
            self.assertFalse(tasks.run(aihub.HERE, 'p1', ms=fake_switch(['codex'], {})))
        reply = api.ops('prompt_handoff_reply')[0]
        self.assertTrue(reply['failed']); self.assertIn('bad flag', reply['reply'])
        api = self.hub(self.answers())
        self.assertFalse(tasks.run(aihub.HERE, 'p1', ms=fake_switch([], {})))  # no agent at all
        self.assertIn('No agent on this computer', api.ops('prompt_handoff_reply')[0]['reply'])

    def test_the_question_comes_down_once_the_task_no_longer_waits_here(self):
        api = self.hub(self.answers())
        self.message.return_value = None
        self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        waiting = self.message.call_args.kwargs['still_waiting']
        self.assertTrue(waiting())
        for answer, expect in (({**TASK, 'status': 'claimed', 'claimed_by': 'k2'}, False), ({**TASK, 'status': 'cancelled'}, False),
                               (ValueError('No such prompt handoff'), False), (RuntimeError('hub down'), True)):
            api.answers['prompt_handoff_get'] = answer
            self.assertIs(waiting(), expect, answer)
        self.assertFalse((tasks.ASKING_DIR / 'p1.pid').exists())   # and the question's claim is let go

    def test_two_clients_on_one_computer_never_ask_about_one_task_at_once(self):
        api = self.hub(self.answers())
        lock = tasks.ASKING_DIR / 'p1.pid'; lock.parent.mkdir(parents=True); lock.write_text('4242', encoding='utf-8')
        with patch.object(aihub, 'pid_alive', return_value=True):
            self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        self.message.assert_not_called(); self.assertEqual(api.calls, [])
        self.assertEqual(lock.read_text(encoding='utf-8'), '4242')   # not ours to remove
        self.message.return_value = False
        with patch.object(aihub, 'pid_alive', return_value=False):   # stale: its helper ended without cleaning up
            self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        self.message.assert_called_once(); self.assertFalse(lock.exists())

    def test_no_place_for_the_claim_still_asks(self):
        self.hub(self.answers())
        blocker = self.temp / 'blocker'; blocker.write_text('a file, not a folder', encoding='utf-8')
        self.message.return_value = False
        with patch.object(tasks, 'ASKING_DIR', blocker / 'asking'):
            self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        self.message.assert_called_once()

    def test_an_older_program_beside_this_module_is_asked_the_old_way(self):
        self.hub(self.answers())
        old = MagicMock(side_effect=[TypeError("receiver_message() got an unexpected keyword argument 'still_waiting'"), False])
        with patch.object(aihub, 'receiver_message', old):
            self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=True, ms=fake_switch(['codex'], {})))
        self.assertEqual(old.call_count, 2); self.assertEqual(old.call_args.kwargs, {'question': True})

    def test_a_task_no_longer_waiting_is_left_alone(self):
        api = self.hub(self.answers(prompt_handoff_get={**TASK, 'status': 'cancelled'}))
        self.assertFalse(tasks.run(aihub.HERE, 'p1', ms=fake_switch(['codex'], {})))
        self.assertEqual(api.ops('prompt_handoff_claim'), [])

    def test_the_agent_settings_cannot_be_set_by_the_sender(self):
        ms = fake_switch(['claude', 'codex'], {})
        order = tasks.candidates({**TASK, 'agent': 'codex'}, {'agent': 'claude'}, {'chain': []}, ms.registry(None), ms.headless_argv)
        self.assertEqual([e['agent'] for e in order], ['claude', 'codex'])
        order = tasks.candidates({**TASK, 'agent': 'evil --flag'}, {}, {'chain': []}, ms.registry(None), ms.headless_argv)
        self.assertEqual([e['agent'] for e in order], ['claude', 'codex'])  # an agent that is not installed here is never tried
        with self.assertRaises(RuntimeError):
            self.settings(mode='always'); tasks.options(aihub.HERE)


class CommandTests(Base):
    def test_task_send_waits_for_the_answer(self):
        api = self.hub({'prompt_handoff_create': {'id': 'p9', 'to_label': 'Claude (connector)', 'note': 'Connectors see it when they check.'},
                        'prompt_handoff_get': {**TASK, 'id': 'p9', 'status': 'answered', 'reply': 'All good.'}})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            tasks.main(aihub.HERE, ['send', 'Check the backups', '--to', 'Claude', '--wait', '5'])
        self.assertEqual(api.ops('prompt_handoff_create'), [{'prompt': 'Check the backups', 'to': 'Claude', 'agent': ''}])
        self.assertIn('All good.', out.getvalue()); self.assertIn('Connectors see it', out.getvalue())

    def test_aihub_task_command_reaches_the_tasks_module(self):
        api = self.hub({'prompt_handoff_withdraw': {}})
        with patch.object(sys, 'argv', ['aihub.py', 'task', 'cancel', 'p3']):
            aihub.main()
        self.assertEqual(api.ops('prompt_handoff_withdraw'), [{'handoff_id': 'p3'}])

    def test_list_shows_tasks_for_another_app_on_this_computer(self):
        """aihub-1.37.1 with hub 1.97.1: a task addressed to another client here (say Codex) is listed with how to run it by hand."""
        self.hub({'prompt_handoffs_sent': [], 'prompt_handoffs_poll': {'waiting': [], 'nearby': [{**TASK, 'id': 'p7', 'to_label': 'Codex'}], 'replies': [], 'now': 1}})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            tasks.main(aihub.HERE, ['list'])
        self.assertIn('another app on this computer', out.getvalue()); self.assertIn('p7', out.getvalue())
        self.assertIn('task run --id', out.getvalue())

    def test_pickup_points_at_waiting_tasks_when_no_project_waits(self):
        """modelswitch.py pickup takes projects only; with none waiting it lists the tasks waiting here instead of saying nothing is there."""
        from aihubclient import switch_handoffs
        answers = {'handoffs_pending': [], 'prompt_handoffs_poll': {'waiting': [{**TASK, 'id': 'p8'}], 'nearby': [], 'replies': [], 'now': 1}}
        ms = types.SimpleNamespace(hub=lambda op, **a: answers[op], load_config=lambda: {}, registry=lambda conf: {})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            switch_handoffs.cmd_pickup(ms, types.SimpleNamespace(id=None))
            switch_handoffs.cmd_inbox(ms, types.SimpleNamespace())
        self.assertEqual(out.getvalue().count('aihub.py task run --id ID'), 2); self.assertIn('p8', out.getvalue())
        answers['prompt_handoffs_poll'] = RuntimeError('Unknown operation')   # an older hub: just the old line
        ms.hub = lambda op, **a: (_ for _ in ()).throw(answers[op]) if isinstance(answers[op], Exception) else answers[op]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            switch_handoffs.cmd_pickup(ms, types.SimpleNamespace(id=None))
        self.assertEqual(out.getvalue().strip(), 'No handoffs are waiting for this computer.')


if __name__ == '__main__':
    unittest.main()
