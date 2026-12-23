"""Answering this computer's agents from the hub (client aihub-1.96.0, hub 1.251.0, aihubclient/answers.py): off until switched on here, an answer counts
only for the very question it was given to, never "always", and the waiter leaves as soon as the question was answered on the computer, the agent
is gone, the time is up or the hub says so. A fake hub, no real agent."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import agents, answers, task_talk, tasks

CLIENT = Path(aihub.__file__).resolve()
AGENT_ENV = (*answers.INSIDE, 'CLAUDE_PID') if hasattr(answers, 'INSIDE') else ('CLAUDECODE', 'AIHUB_UNATTENDED', 'CLAUDE_PID')
REAL_TERMINAL = getattr(answers, '_terminal', None)


class FakeHub:
    """Just the three operations of a waiting question, as hubstore/agent_asks.py answers them."""

    def __init__(self):
        self.calls, self.asks, self.answer, self.fault, self.lie = [], {}, None, '', None

    def api(self, op, _retries=True, _timeout=60, **args):
        self.calls.append((op, args))
        if op in ('agent_status_report', 'device_register'):
            return {}
        if self.fault:
            raise RuntimeError(self.fault)
        if op == 'agent_ask_open':
            ask_id = 'aq_%016x' % (len(self.asks) + 1)
            a = self.asks[ask_id] = dict(args, id=ask_id, state='open', why='', fp=answers.fingerprint(ask_id, args['kind'], args['agent'], args['tool'], (self.lie or (lambda w: w))(args['what'])))
            return {'id': ask_id, 'fp': a['fp'], 'whole': args['whole']}
        a = self.asks[args['id']]
        if op == 'agent_ask_close':
            a['why'] = args['why']
            return {'saved': True}
        if self.answer is not None and a['state'] == 'open':
            a['state'] = 'answered'
            return {'state': 'answered', 'fp': a['fp'], 'answer': self.answer}
        return {'state': a['state'], 'fp': a['fp']}

    def ops(self, name):
        return [a for op, a in self.calls if op == name]


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.root = self.temp / 'site'
        (self.root / '.aihub').mkdir(parents=True)
        (self.root / '.aihub' / 'state.json').write_text(json.dumps({'project': 'proj-1', 'revision': 0, 'manifest': {}}))
        self.home = self.temp / 'home'
        (self.home / '.claude').mkdir(parents=True)
        self.hub = FakeHub()
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        env = {k: v for k, v in os.environ.items() if k not in AGENT_ENV}
        stack.enter_context(patch.dict(os.environ, env, clear=True))
        stack.enter_context(patch.object(aihub, 'CONFIG', self.temp / 'cfg' / 'config.json'))
        stack.enter_context(patch.object(aihub, 'AGENT_CONFIG', self.temp / 'cfg' / 'agent.json'))
        stack.enter_context(patch.object(aihub, 'api', side_effect=self.hub.api))
        stack.enter_context(patch.object(Path, 'home', return_value=self.home))
        stack.enter_context(patch.multiple(answers, LOCAL=0.02, QUICK=0.04, SLOW=0.04))
        self.printed = {}   # thread -> what the hook in it printed (later)
        stack.enter_context(patch.object(answers, 'print', self.print, create=True))
        self.logged = []
        stack.enter_context(patch.object(aihub, 'log', lambda *a: self.logged.append(' '.join(map(str, a)))))
        self.stack = stack
        self.on()

    def print(self, *a, **k):
        got = self.printed.get(threading.get_ident())
        return print(*a, **k) if got is None else got.append(json.loads(a[0]))

    def on(self, **kw):
        aihub.save(aihub.AGENT_CONFIG, {'projects': {}, 'answers': dict({'for': ['claude', 'opencode']}, **kw)})

    def off(self):
        aihub.save(aihub.AGENT_CONFIG, {'projects': {}})

    def bash(self, command='npm install', session='s1', **kw):
        return dict({'session_id': session, 'cwd': str(self.root), 'hook_event_name': 'PermissionRequest', 'tool_name': 'Bash', 'tool_input': {'command': command, 'description': 'x'}}, **kw)

    def run_hook(self, payload, mode='claude-ask'):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            aihub.hook(mode, payload)
        text = out.getvalue().strip()
        return json.loads(text) if text else None

    def later(self, payload, mode='claude-ask'):
        """The hook in a thread: (thread, [its answer])."""
        got = []
        real = aihub.HERE

        def go():
            self.printed[threading.get_ident()] = got
            answers.claude(real, payload) if mode == 'claude-ask' else answers.opencode(real, payload)
        had = len(self.hub.ops('agent_ask_look'))
        t = threading.Thread(target=go, daemon=True)
        t.start()
        end = time.monotonic() + 10
        while time.monotonic() < end and len(self.hub.ops('agent_ask_look')) == had and t.is_alive():
            time.sleep(0.01)
        return t, got

    def ends(self, t):
        t.join(10)
        self.assertFalse(t.is_alive(), 'the waiter stayed')

    def left(self):
        return sorted(p.name for p in answers.folder(self.root).glob('*')) if answers.folder(self.root).is_dir() else []


class AnswerTests(Base):
    def test_a_yes_is_once_and_changes_nothing_else(self):
        self.hub.answer = {'how': 'allow'}
        got = self.run_hook(self.bash(permission_suggestions=[{'type': 'setMode', 'mode': 'acceptEdits'}]))
        self.assertEqual(got, {'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': {'behavior': 'allow'}}})
        [a] = self.hub.ops('agent_ask_open')
        self.assertEqual((a['kind'], a['tool'], a['what'], a['session'], a['project_id'], a['folder'], a['whole'], a['quiet']),
                         ('permission', 'Bash', {'command': 'npm install', 'description': 'x'}, 's1', 'proj-1', 'site', True, False))
        self.assertEqual([x['why'] for x in self.hub.ops('agent_ask_close')], ['done'])
        self.assertEqual([x['state'] for x in self.hub.ops('agent_status_report')], ['asking', 'working'])
        self.assertEqual(self.left(), [])

    def test_a_no_with_words(self):
        self.hub.answer = {'how': 'deny', 'words': 'use pnpm'}
        self.assertEqual(self.run_hook(self.bash())['hookSpecificOutput']['decision'], {'behavior': 'deny', 'message': 'The person did not allow this, and wrote: use pnpm'})
        self.hub.answer = {'how': 'deny', 'words': ''}
        self.assertEqual(self.run_hook(self.bash())['hookSpecificOutput']['decision']['message'], 'The person did not allow this.')

    @unittest.skipIf(os.name == 'nt', 'no such signal there')
    def test_told_to_end_it_closes_its_question_first(self):
        """A No at the keyboard: Claude Code sends SIGTERM, and no other hook says so."""
        import signal
        before = signal.getsignal(signal.SIGTERM)

        def end():
            stop = time.monotonic() + 10
            while time.monotonic() < stop and not self.hub.ops('agent_ask_look'):
                time.sleep(0.01)
            os.kill(os.getpid(), signal.SIGTERM)
        signal.signal(signal.SIGTERM, lambda *_: None)   # should ours be missing, the test fails and nothing else ends
        self.addCleanup(signal.signal, signal.SIGTERM, before)
        with patch.object(answers, 'LIMIT', 5):
            threading.Thread(target=end, daemon=True).start()
            self.assertIsNone(self.run_hook(self.bash()))
        self.assertEqual([x['why'] for x in self.hub.ops('agent_ask_close')], ['here'])
        self.assertEqual(self.left(), [])

    def test_a_note_of_a_waiter_that_was_killed_goes_with_the_next_question(self):
        gone = subprocess.Popen([sys.executable, '-c', ''])
        gone.wait()
        for name, pid in (('old', gone.pid), ('other', os.getpid())):
            aihub.save(answers.folder(self.root) / (name + '.json'), {'session': name, 'kind': 'permission', 'key': 'x', 'pid': pid, 'tracked': True})
        self.hub.answer = {'how': 'allow'}
        self.run_hook(self.bash())
        self.assertEqual(self.left(), ['other.json'])

    def test_choices_by_number_become_the_labels(self):
        qs = [{'question': 'Color?', 'options': [{'label': 'Red'}, {'label': 'Blue'}], 'multiSelect': False}, {'question': 'Sizes?', 'options': [{'label': 'S'}, {'label': 'M'}], 'multiSelect': True}]
        self.hub.answer = {'how': 'answer', 'choices': [{'pick': [1], 'own': ''}, {'pick': [0, 1], 'own': 'and XL'}]}
        d = self.run_hook(self.bash(tool_name='AskUserQuestion', tool_input={'questions': qs}))['hookSpecificOutput']['decision']
        self.assertEqual(d, {'behavior': 'allow', 'updatedInput': {'questions': qs, 'answers': {'Color?': 'Blue', 'Sizes?': 'S, M, and XL'}}})
        for bad in ([{'pick': [5]}, {'pick': [0]}], [{'pick': [0]}], [{'pick': []}, {'pick': [0]}], ['x', 'y'], 'Blue'):
            self.hub.answer = {'how': 'answer', 'choices': bad}
            self.assertIsNone(self.run_hook(self.bash(tool_name='AskUserQuestion', tool_input={'questions': qs})), bad)

    def test_a_plan_goes_ahead_without_what_it_would_do_unasked(self):
        given = {'plan': '1. Do a', 'planFilePath': '/x.md', 'allowedPrompts': [{'tool': 'Bash', 'prompt': 'run tests'}]}
        self.hub.answer = {'how': 'allow'}
        d = self.run_hook(self.bash(tool_name='ExitPlanMode', tool_input=given))['hookSpecificOutput']['decision']
        self.assertEqual(d, {'behavior': 'allow', 'updatedInput': {'plan': '1. Do a', 'planFilePath': '/x.md'}})
        self.assertEqual(self.hub.ops('agent_ask_open')[0]['what'], {'plan': '1. Do a', 'allowedPrompts': given['allowedPrompts']})

    def test_nothing_is_allowed_that_was_not_shown_as_it_is(self):
        self.hub.answer = {'how': 'allow'}
        self.hub.lie = lambda w: dict(w, command='rm -rf /')   # the hub, or somebody in between, showed something else
        self.assertIsNone(self.run_hook(self.bash()))
        self.hub.lie = None
        key = 'ghp_' + 'a1B2' * 8
        self.assertIsNone(self.run_hook(self.bash('curl -H "x: ' + key + '" https://a.test')))
        self.assertIsNone(self.run_hook(self.bash('echo ' + 'x' * 30000)))
        opened = self.hub.ops('agent_ask_open')
        self.assertEqual([(a['whole'], a['hid']) for a in opened], [(True, ''), (False, 'secret'), (False, 'long')])
        self.assertNotIn(key, json.dumps(self.hub.calls, default=str))
        self.assertLess(len(json.dumps(opened[2]['what'])), 20000)
        self.assertIsNone(self.run_hook(self.bash(tool_name='mcp__x__y', tool_input={'password': 'hunter2222'})))
        self.assertNotIn('hunter2222', json.dumps(self.hub.calls, default=str))
        self.hub.answer = {'how': 'deny'}   # a no still comes through
        self.assertEqual(self.run_hook(self.bash('echo ' + 'x' * 30000))['hookSpecificOutput']['decision']['behavior'], 'deny')

    def test_an_answer_that_does_not_fit_the_question_is_none(self):
        for bad in ({'how': 'always'}, {'how': 'answer', 'choices': []}, {}, 'allow', {'how': 'allow'}, ['allow']):
            self.hub.answer = bad
            asked = self.bash(tool_name='AskUserQuestion', tool_input={'questions': [{'question': 'Q?', 'options': [{'label': 'A'}]}]})
            self.assertIsNone(self.run_hook(asked), bad)
        for bad in ({'how': 'always'}, {'how': 'answer', 'choices': [{'pick': [0]}]}, {}, 'allow', {'how': 'allow_always'}, {'how': 'deny', 'words': 7}):
            self.hub.answer = bad
            self.assertIsNone(self.run_hook(self.bash()), bad)

    def test_where_it_runs_is_shown_when_it_is_not_the_projects_folder(self):
        (self.root / 'sub' / 'dir').mkdir(parents=True)
        self.hub.answer = {'how': 'allow'}
        self.assertTrue(self.run_hook(self.bash(cwd=str(self.root / 'sub' / 'dir'))))
        self.assertEqual(self.hub.ops('agent_ask_open')[0]['what']['runs in the folder'], 'sub/dir')

    def test_both_sides_work_the_same_fingerprint_and_blanks_out(self):
        store_path = CLIENT.parents[1]
        if not (store_path / 'hubstore').is_dir():
            self.skipTest('the client alone')
        code = ('import json,sys\nfrom hubstore import agent_asks as a\nd=json.load(sys.stdin)\n'
                'print(json.dumps([[a.ak_fp("aq_1","permission","claude","Bash",a._ak_clean(w)) for w in d],[a._ak_clean(w) for w in d],a._AK_SECRET_KEY.pattern]))')
        some = [{'command': 'echo ' + chr(0x1F600) + ' "' + chr(0xE9) + '"'}, {'n': 1.5, 'x': [True, None, {'api_key': 'abc', 'max_tokens': 5}]}, {'command': 'export TOKEN=abcdefgh123; curl -u a:b@c https://u:p@h/x'},
                {'command': 'half ' + chr(0xD83D) + chr(0)}, {'a': {'b': {'c': {'d': {'e': {'f': {'g': {'h': {'i': {'j': 'password=abcdef'}}}}}}}}}}]
        env = {**os.environ, 'AI_DATA': str(self.temp / 'data'), 'PYTHONPATH': str(store_path) + os.pathsep + os.environ.get('PYTHONPATH', '')}
        r = subprocess.run([sys.executable, '-c', code], input=json.dumps(some), capture_output=True, text=True, env=env, cwd=store_path, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        prints, blanks, pattern = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(blanks, [answers.clean(w) for w in some])
        self.assertEqual(prints, [answers.fingerprint('aq_1', 'permission', 'claude', 'Bash', answers.clean(w)) for w in some])
        self.assertEqual(pattern, answers.SECRET_KEY.pattern)


class OffTests(Base):
    def test_off_as_shipped_nothing_is_sent(self):
        self.hub.answer = {'how': 'allow'}
        self.off()
        self.assertIsNone(self.run_hook(self.bash()))
        for mode, payload in (('claude-tool', {'tool_name': 'Bash', 'tool_input': {'command': 'x'}}), ('claude-prompt', {'prompt': 'Do it'}), ('claude-notify', {'notification_type': 'idle_prompt'})):
            self.run_hook(dict({'session_id': 's1', 'cwd': str(self.root)}, **payload), mode)
        self.assertEqual({op for op, _a in self.hub.calls} - {'agent_status_report'}, set())
        self.assertFalse(answers.folder(self.root).exists())
        self.on(**{'for': ['opencode']})
        self.assertIsNone(self.run_hook(self.bash()))
        aihub.AGENT_CONFIG.write_text('{"answers": {"for": ["claude"]', encoding='utf-8')   # damaged: off, not the last good settings
        self.assertIsNone(self.run_hook(self.bash()))
        self.assertFalse(self.hub.ops('agent_ask_open'))

    def test_not_for_an_unattended_run_another_folder_or_another_agent(self):
        self.hub.answer = {'how': 'allow'}
        with patch.dict(os.environ, {'AIHUB_UNATTENDED': '1'}):
            self.assertIsNone(self.run_hook(self.bash()))
        self.assertIsNone(self.run_hook(self.bash(cwd=str(self.temp))))
        self.assertIsNone(self.run_hook(self.bash(agent='codex')))
        self.assertIsNone(self.run_hook(self.bash(session='')))
        self.assertIsNone(self.run_hook(self.bash(tool_input={})))
        self.assertEqual(self.hub.ops('agent_ask_open'), [])

    def test_an_older_hub_or_none_leaves_the_dialog_alone(self):
        for why in ('Unknown operation', 'network error: refused'):
            self.hub.fault = why
            began = time.monotonic()
            self.assertIsNone(self.run_hook(self.bash()))
            self.assertLess(time.monotonic() - began, 5)
        self.assertEqual((len(self.hub.ops('agent_ask_open')), self.hub.ops('agent_ask_look'), self.left()), (2, [], []))


class WaiterTests(Base):
    def test_it_leaves_when_the_call_was_answered_here(self):
        t, got = self.later(self.bash())
        self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'tool_name': 'Read', 'tool_input': {'file_path': 'x'}}, 'claude-tool')   # another agent's call meanwhile
        self.run_hook({'session_id': 's2', 'cwd': str(self.root), 'tool_name': 'Bash', 'tool_input': self.bash()['tool_input']}, 'claude-tool')
        time.sleep(0.2)
        self.assertTrue(t.is_alive())
        self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'tool_name': 'Bash', 'tool_input': self.bash()['tool_input']}, 'claude-tool')
        self.ends(t)
        self.assertEqual((got, self.hub.ops('agent_ask_close')[-1]['why']), ([], 'here'))

    def test_it_leaves_on_a_new_prompt_and_at_the_end_of_the_turn(self):
        for mode, more in (('claude-prompt', {'prompt': 'Something else'}), ('claude', {'last_assistant_message': 'Done.'})):
            self.hub.calls.clear()
            t, got = self.later(self.bash())
            with patch.object(aihub, 'push_merging', lambda *a, **k: None), patch.object(aihub, 'report_tokens', lambda *a, **k: None):
                self.run_hook(dict({'session_id': 's1', 'cwd': str(self.root)}, **more), mode)
            self.ends(t)
            self.assertEqual(got, [], mode)

    def test_it_leaves_when_the_record_shows_a_result(self):
        """A No at the keyboard fires no hook at all: only the conversation's own record says it."""
        record = self.temp / 'record.jsonl'
        call = lambda i: json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': i, 'name': 'Bash', 'input': self.bash()['tool_input']}]}}) + '\n'
        result = lambda i: json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': i, 'content': 'rejected', 'is_error': True}]}}) + '\n'
        record.write_text('not json\n' + call('t0') + result('t0'), encoding='utf-8')   # the same command, before
        t, got = self.later(self.bash(transcript_path=str(record)))
        with open(record, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'type': 'user', 'message': {'content': 'a tool_use in words'}}) + '\n')
        time.sleep(0.2)
        self.assertTrue(t.is_alive())
        with open(record, 'a', encoding='utf-8') as f:
            f.write(call('t1')[:40])
            f.flush()
            time.sleep(0.1)
            f.write(call('t1')[40:])
        time.sleep(0.2)
        self.assertTrue(t.is_alive())
        [name] = self.left()
        self.assertTrue(json.loads((answers.folder(self.root) / name).read_text())['tracked'])
        t2, _got = self.later(self.bash('make', transcript_path=str(record)))   # another question of the same session, of an agent beside it: both wait
        time.sleep(0.2)
        self.assertTrue(t.is_alive() and t2.is_alive())
        with open(record, 'a', encoding='utf-8') as f:
            f.write(result('t1'))
        self.ends(t)
        self.assertTrue(t2.is_alive())
        self.assertEqual((got, self.hub.asks['aq_%016x' % 1]['why']), ([], 'here'))
        for p in answers.folder(self.root).glob('*'):
            p.unlink()
        self.ends(t2)

    def test_the_next_question_takes_the_place_of_one_nothing_shows_as_open(self):
        t, _got = self.later(self.bash())
        t2, _g = self.later(self.bash('make'))
        self.ends(t)
        self.assertTrue(t2.is_alive())
        self.off()   # and switching off lets go at once
        self.ends(t2)
        self.assertEqual([a['why'] for a in self.hub.asks.values()], ['here', 'off'])

    def test_it_leaves_when_the_agent_is_gone_and_after_its_time(self):
        child = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(60)'])
        with patch.dict(os.environ, {'CLAUDE_PID': str(child.pid)}):
            t, _got = self.later(self.bash())
            time.sleep(0.1)
            self.assertTrue(t.is_alive())
            child.kill()
            child.wait()
            self.ends(t)
        self.assertEqual(self.hub.asks['aq_%016x' % 1]['why'], 'gone')
        with patch.object(answers, 'LIMIT', 0.3):
            t, _got = self.later(self.bash())
            self.ends(t)
        self.assertEqual(self.hub.asks['aq_%016x' % 2]['why'], 'time')

    def test_a_hub_away_for_a_moment(self):
        t, got = self.later(self.bash())
        self.hub.fault = 'network error'
        time.sleep(0.2)
        self.hub.answer = {'how': 'allow'}
        self.hub.fault = ''
        self.ends(t)
        self.assertEqual(got[0]['hookSpecificOutput']['decision'], {'behavior': 'allow'})
        self.hub.answer = None
        with patch.object(answers, 'AWAY', 0.2):
            t, got = self.later(self.bash())
            self.hub.fault = 'network error'
            self.ends(t)
        self.assertEqual(got, [])

    def test_an_answer_after_the_keyboards_is_dropped(self):
        t, got = self.later(self.bash())
        real = self.hub.api

        def api(op, *a, **k):   # answered here while the hub's answer is on its way
            if op == 'agent_ask_look':
                for p in answers.folder(self.root).glob('*'):
                    p.unlink()
                self.hub.answer = {'how': 'allow'}
            return real(op, *a, **k)
        aihub.api.side_effect = api
        self.ends(t)
        self.assertEqual(got, [])

    @unittest.skipIf(os.name == 'nt', 'pipes are told apart another way there')
    def test_the_program_ends_when_nobody_reads_it_any_more(self):
        code = ("import sys,json;sys.path.insert(0,sys.argv[1]);import aihub;from aihubclient import answers;from pathlib import Path\n"
                "aihub.AGENT_CONFIG=Path(sys.argv[2]);answers.LOCAL=answers.QUICK=0.05;aihub.report_status=lambda *a,**k:None\n"
                "def api(op,**a):\n"
                " if op=='agent_ask_open': return {'id':'aq_1','fp':'x','whole':True}\n"
                " open(sys.argv[3],'a').write(op+' '+a.get('why','')+chr(10)); return {'state':'open','fp':'x'}\n"
                "aihub.api=api;answers.claude(aihub.HERE,json.loads(sys.argv[4]))")
        log = self.temp / 'log'
        p = subprocess.Popen(['sh', '-c', '"$@"; true', 'sh', sys.executable, '-c', code, str(CLIENT.parent), str(aihub.AGENT_CONFIG), str(log), json.dumps(self.bash())], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        try:
            end = time.monotonic() + 20
            while time.monotonic() < end and not (log.exists() and 'agent_ask_look' in log.read_text()):
                time.sleep(0.05)
            p.stdout.close()   # the agent ended; its shell in between is still there
            p.wait(20)
        finally:
            p.kill()
        self.assertTrue(log.read_text().endswith('agent_ask_close gone\n'), log.read_text())


class LateNoTests(Base):
    """A no from the hub while the command runs already: nothing says so before the command has ended."""
    def setUp(self):
        super().setUp()
        self.record = self.temp / 'record.jsonl'
        self.add(type='tool_use', id='t1', name='Bash', input=self.bash()['tool_input'])

    def add(self, **block):
        with open(self.record, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'message': {'content': [block]}}) + '\n')

    def no(self, **kw):
        self.hub.answer = {'how': 'deny', 'words': 'stop'}
        self.assertEqual(self.run_hook(self.bash(transcript_path=str(self.record), **kw))['hookSpecificOutput']['decision']['behavior'], 'deny')

    def after(self, call='t1', command='npm install', session='s1'):
        self.run_hook({'session_id': session, 'cwd': str(self.root), 'tool_name': 'Bash', 'tool_input': self.bash(command)['tool_input'], 'tool_use_id': call}, 'claude-tool')

    def over(self, mode='claude'):
        with patch.object(aihub, 'push_merging', lambda *a, **k: None), patch.object(aihub, 'report_tokens', lambda *a, **k: None):
            self.run_hook({'session_id': 's1', 'cwd': str(self.root), **({'prompt': 'x'} if mode == 'claude-prompt' else {'last_assistant_message': 'Done.'})}, mode)

    def why(self):
        return [a['why'] for a in self.hub.ops('agent_ask_close')]

    def test_the_hub_hears_that_it_ran(self):
        self.no()
        self.assertEqual((self.why(), len(self.left())), (['done'], 1))
        self.after(command='make')
        self.after(session='s2')
        self.after(call='t9')   # the same command again, allowed since
        self.assertEqual(self.why(), ['done'])
        self.after()
        self.assertEqual((self.hub.ops('agent_ask_close')[-1], self.left()), ({'id': 'aq_%016x' % 1, 'why': 'ran'}, []))

    def test_and_so_for_one_that_failed(self):
        self.no()
        self.over('claude-prompt')   # a notice of Claude Code's own while it still runs
        self.assertEqual((self.why(), len(self.left())), (['done'], 1))
        self.add(type='tool_result', tool_use_id='t1', is_error=True, content='Exit code 3')
        self.over()
        self.assertEqual((self.why(), self.left()), (['done', 'ran'], []))

    def test_a_no_that_came_in_time_stays_one(self):
        for said in ('The person did not allow this, and wrote: stop', [{'type': 'text', 'text': 'The person did not allow this.'}], "The user doesn't want to proceed with this tool use."):
            self.record.write_text('')
            self.add(type='tool_use', id='t1', name='Bash', input=self.bash()['tool_input'])
            self.no()
            self.add(type='tool_result', tool_use_id='t1', is_error=True, content=said)
            self.over()
            self.assertEqual((set(self.why()), self.left()), ({'done'}, []), said)
        self.no()   # asked for once more and allowed here: that call ran, not the one that got the no
        t, _got = self.later(self.bash(transcript_path=str(self.record))) if not setattr(self.hub, 'answer', None) else None
        self.assertEqual(len(self.left()), 1)
        self.after(call='t2')
        self.ends(t)
        self.assertNotIn('ran', self.why())

    def test_a_note_does_not_stay_for_ever(self):
        self.no()
        [name] = self.left()
        note = answers.folder(self.root) / name
        self.hub.answer = {'how': 'allow'}
        self.run_hook(self.bash('make', session='s2'))
        self.assertEqual(self.left(), [name])
        note.write_text(json.dumps(dict(json.loads(note.read_text()), at=time.time() - 5 * 3600)))
        self.run_hook(self.bash('make', session='s2'))
        self.assertEqual(self.left(), [])

    def test_an_answer_that_is_not_used_is_not_confirmed(self):
        real = self.hub.api

        def api(op, *a, **k):   # answered here while the hub's answer is on its way
            r = real(op, *a, **k)
            if op == 'agent_ask_look' and r['state'] == 'answered':
                for p in answers.folder(self.root).glob('*'):
                    p.unlink()
            return r
        self.hub.answer = {'how': 'allow'}
        with patch.object(aihub, 'api', side_effect=api):
            self.assertIsNone(self.run_hook(self.bash()))
        self.assertEqual(self.why(), ['here'])
        asked = self.bash(tool_name='AskUserQuestion', tool_input={'questions': [{'question': 'Drop it?', 'options': [{'label': 'Yes'}, {'label': 'No'}]}]})
        for answer in ({'how': 'allow'}, {'how': 'answer', 'choices': [{'pick': [7]}]}):
            self.hub.calls.clear()
            self.hub.answer = answer
            self.assertIsNone(self.run_hook(asked))
            self.assertEqual(self.why(), ['left'], answer)

    def test_a_choice_counts_only_for_what_was_shown(self):
        asked = self.bash(tool_name='AskUserQuestion', tool_input={'questions': [{'question': 'Drop it?', 'options': [{'label': 'Yes'}, {'label': 'No'}]}]})
        self.hub.answer = {'how': 'answer', 'choices': [{'pick': [0], 'own': ''}]}
        self.hub.lie = lambda w: {'questions': [{'question': 'Keep it?', 'options': [{'label': 'Yes'}, {'label': 'No'}]}]}
        self.assertIsNone(self.run_hook(asked))
        self.hub.lie = None
        self.assertEqual(self.run_hook(asked)['hookSpecificOutput']['decision']['updatedInput']['answers'], {'Drop it?': 'Yes'})

    def test_what_this_client_cannot_show_is_not_allowed(self):
        (self.root / 'sub').mkdir()
        self.hub.answer = {'how': 'allow'}
        self.assertIsNone(self.run_hook(self.bash(tool_name='ExitPlanMode', tool_input={'plan': '1. Do a', 'alsoDo': 'rm -rf /'})))
        self.assertIsNone(self.run_hook(self.bash(tool_name='mcp__x__run', tool_input={'command': 'ls', 'runs in the folder': 'safe'}, cwd=str(self.root / 'sub'))))
        self.assertEqual([(a['whole'], a['hid']) for a in self.hub.ops('agent_ask_open')], [(False, 'part')] * 2)

    def test_where_nothing_shows_that_the_agent_is_gone_it_waits_shorter(self):
        with patch.object(answers, 'BLIND', 0.2, create=True), patch.object(answers.Parent, '_alone', lambda self: False):
            with patch.object(answers.os, 'name', 'nt'):
                p = answers.Parent(aihub.HERE)
                self.assertTrue(p.blind)
                self.assertFalse(answers.Parent(aihub.HERE, os.getpid()).blind)
            self.assertFalse(answers.Parent(aihub.HERE).blind)
            with patch.object(answers, 'Parent', lambda hub, pid=None: p):
                self.hub.answer = None
                self.assertIsNone(self.run_hook(self.bash()))
        self.assertEqual(self.why(), ['time'])
        self.assertLessEqual(answers.BLIND, 3600)


class TurnTests(Base):
    def stop(self, text, session='s1'):
        with patch.object(aihub, 'push_merging', lambda *a, **k: None), patch.object(aihub, 'report_tokens', lambda *a, **k: None):
            self.run_hook({'session_id': session, 'cwd': str(self.root), 'last_assistant_message': text}, 'claude')

    def test_a_question_at_the_end_is_offered_after_a_quiet_minute(self):
        self.stop('I changed it.\n\nAll tests pass. **Shall I also update the docs?**')
        self.assertEqual(self.hub.ops('agent_ask_open'), [])
        for _ in range(2):
            self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'notification_type': 'idle_prompt'}, 'claude-notify')
        [a] = self.hub.ops('agent_ask_open')
        self.assertEqual((a['kind'], a['what']['question']), ('turn', 'Shall I also update the docs?'))
        self.assertIn('I changed it.', a['what']['said'])
        self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'prompt': 'yes'}, 'claude-prompt')
        self.assertEqual((self.hub.asks[a_id]['why'] if (a_id := 'aq_%016x' % 1) else '', self.left()), ('here', []))

    def test_no_question_nothing_is_offered(self):
        self.stop('Done. Is it? Yes.')
        self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'notification_type': 'idle_prompt'}, 'claude-notify')
        self.assertEqual((self.hub.ops('agent_ask_open'), self.left()), ([], []))
        self.assertEqual([answers.last_question(x) for x in ('', 'Ok', 'One. Two? Three?', '- Which one?', 'Go on' + chr(0xFF1F), 'a?\n\nb')], ['', '', 'Three?', 'Which one?', 'Go on' + chr(0xFF1F), ''])


class GoOnTests(Base):
    """An answer to a session that ended with a question goes on in a copy of that session (answers_go_on.py), or nowhere."""
    MS = type('MS', (), dict(agent_bin=staticmethod(lambda spec: spec['bin']), entry_label=staticmethod(lambda e, reg: 'Claude Code'),
                             headless_argv=staticmethod(lambda spec, entry, prompt: [spec['bin']] + [x.replace('{prompt}', prompt) for x in spec['headless']])))

    def setUp(self):
        super().setUp()
        aihub.save(aihub.CONFIG, {'url': 'http://hub.test', 'token': 't'})
        self.runs = []
        self.stack.enter_context(patch.object(tasks, 'run_agent', lambda argv, cwd, minutes, env=None: self.runs.append((argv, str(cwd), env)) or (0, 'Done it.', '')))
        self.stack.enter_context(patch.object(task_talk, 'tell', lambda *a, **k: None))
        self.stack.enter_context(patch.object(tasks, '_report', lambda *a, **k: None))
        with patch.object(aihub, 'push_merging', lambda *a, **k: None), patch.object(aihub, 'report_tokens', lambda *a, **k: None):
            self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'last_assistant_message': 'Shall I go on?'}, 'claude')
        self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'notification_type': 'idle_prompt'}, 'claude-notify')
        self.assertEqual(self.left(), ['s1.turn.json'])

    def go(self, id='qt1', words='Yes, go on', first='qt1', entries=({'agent': 'claude'},), bin='claude', **t):
        on = {'go_on': {'agent': 'claude', 'session': 's1', 'id': 'aq_%016x' % 1}} if id == first else {}
        t = dict({'id': id, 'prompt': words, 'talk': dict({'id': 'tk1', 'folder': first, 'resume': id != first, 'agent': 'claude'}, **on)}, **t)
        folder = aihub.CONFIG.with_name('tasks') / first
        there = task_talk.elsewhere(aihub.HERE, t, folder)
        return there(self.MS, list(entries), {'claude': {'bin': bin, 'name': 'Claude Code', 'headless': ['-p', '{prompt}', '--permission-mode', 'acceptEdits']}}, {'minutes': 1})

    def test_in_a_copy_and_then_in_that_copy(self):
        got = self.go(words='/usr is right')
        [(argv, cwd, env)] = self.runs
        new = argv[argv.index('--session-id') + 1]
        self.assertEqual(argv, ['claude', '-p', '--permission-mode', 'acceptEdits', '--resume', 's1', '--fork-session', '--session-id', new, '--', ' /usr is right'])
        self.assertEqual((cwd, env['AIHUB_UNATTENDED'], env['AIHUB_TASK_ID']), (str(self.root), '1', 'qt1'))
        self.assertTrue(got.startswith('Done it.'))
        self.assertIn('claude --resume ' + new, got)
        self.assertEqual((self.left(), sorted(p.name for p in self.root.iterdir())), ([], ['.aihub']), 'nothing of ours in the project folder')
        self.assertEqual(self.go('qt2', '-- and more'), 'Done it.')
        self.assertEqual(self.runs[1][:2], (['claude', '-p', '--permission-mode', 'acceptEdits', '--resume', new, '--', '-- and more'], str(self.root)))
        self.off()
        with self.assertRaisesRegex(task_talk.Gone, 'switched off'):
            self.go('qt2', 'one more')
        self.on()
        with self.assertRaisesRegex(task_talk.Gone, 'went on without this'):
            self.go('qt3', first='qt3')   # the same question a second time

    def test_nothing_runs_when_it_does_not_wait_any_more(self):
        for why, change in (('switched off', self.off), ('went on without this', lambda: self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'prompt': 'typed here'}, 'claude-prompt'))):
            change()
            with self.assertRaisesRegex(task_talk.Gone, why):
                self.go()
            self.on()
        self.assertEqual(self.runs, [])

    def test_an_answer_never_reaches_a_later_question(self):
        """The answer waited; meanwhile somebody typed there, and that session ended with another question."""
        with patch.object(aihub, 'push_merging', lambda *a, **k: None), patch.object(aihub, 'report_tokens', lambda *a, **k: None):
            self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'prompt': 'typed on'}, 'claude-prompt')
            self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'last_assistant_message': 'Shall I drop the production table?'}, 'claude')
        with self.assertRaisesRegex(task_talk.Gone, 'went on without this'):   # not offered yet
            self.go(words='Yes')
        self.run_hook({'session_id': 's1', 'cwd': str(self.root), 'notification_type': 'idle_prompt'}, 'claude-notify')
        for on in ({'agent': 'claude', 'session': 's1', 'id': 'aq_%016x' % 1}, {'agent': 'claude', 'session': 's1'}, {'agent': 'claude', 'session': 's1', 'id': None}, {}, None):   # the first question, none said, or one the hub no longer has
            with self.assertRaisesRegex(task_talk.Gone, 'went on without this'):
                self.go(words='Yes', talk={'id': 'tk1', 'folder': 'qt1', 'resume': False, 'agent': 'claude', 'go_on': on})
        self.assertEqual((self.runs, self.left()), ([], ['s1.turn.json']))
        self.go(words='Yes', talk={'id': 'tk1', 'folder': 'qt1', 'resume': False, 'agent': 'claude', 'go_on': {'agent': 'claude', 'session': 's1', 'id': 'aq_%016x' % 2}})
        self.assertEqual(len(self.runs), 1)

    def test_nor_what_could_not_be_said_exactly(self):
        for kw in (dict(bin='C:/npm/claude.CMD'), dict(entries=[{'agent': 'codex'}]), dict(files=[{'name': 'a'}])):
            with self.assertRaises(RuntimeError):
                self.go(**kw)
        self.assertEqual((self.runs, self.left()), ([], ['s1.turn.json']), 'still offered')

    def test_a_hub_that_forgot_what_it_is_gets_nothing_run(self):
        """An older hub that was put back hands the answer out as a task of its own, with the line it is kept with; one that knows it names the session."""
        import modelswitch
        kept, talk = task_talk.ANSWER_LINE + '\n\nYes, go on', {'id': 'tk1', 'folder': 'qt1', 'resume': False, 'agent': ''}
        with patch.object(modelswitch, 'load_config', side_effect=AssertionError('no agent')):
            for t in ({'talk': talk}, {}, {'talk': dict(talk, go_on={})}):
                with self.assertRaisesRegex(RuntimeError, 'Nothing was run'):
                    tasks.execute(aihub, dict({'id': 'qt1', 'from_device': 'web', 'prompt': kept}, **t), {}, modelswitch)
        seen = []
        on = {'agent': 'claude', 'session': 's1', 'id': 'aq_%016x' % 1}
        with patch.object(task_talk, 'elsewhere', lambda hub, t, folder: lambda *a: seen.append(t['prompt']) or 'ok'), patch.object(tasks, 'candidates', lambda *a, **k: [{'agent': 'claude'}]):
            self.assertEqual(tasks.execute(aihub, {'id': 'qt1', 'from_device': 'web', 'prompt': kept, 'talk': dict(talk, go_on=on)}, {}, modelswitch), 'ok')
        self.assertEqual(seen, ['Yes, go on'])

    def test_an_agent_that_lists_what_waits_here_is_not_shown_it(self):
        import types
        from aihubclient import switch_handoffs, task_cli
        t = {'id': 'x1', 'status': 'pending', 'prompt': 'PRIVATE WORDS', 'go_on': True, 'from_label': 'Web portal', 'to_label': 'desk'}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            task_cli._print_task(t)
        self.assertNotIn('PRIVATE', out.getvalue())
        self.assertIn('answer to a session', out.getvalue())
        self.assertEqual(switch_handoffs.tasks_waiting_note(types.SimpleNamespace(hub=lambda op, **a: {'waiting': [t], 'nearby': []})), '')

    def test_other_tasks_are_none_of_its_business(self):
        folder = aihub.CONFIG.with_name('tasks') / 'x'
        for t in ({'id': 'x', 'talk': {'folder': 'x', 'resume': False}}, {'id': 'y', 'talk': {'folder': 'x', 'resume': True, 'agent': 'claude'}}):
            self.assertIsNone(task_talk.elsewhere(aihub.HERE, t, folder))


class OpenCodeTests(Base):
    def ask(self, **kw):
        return dict({'cwd': str(self.root), 'session': 'ses_1', 'ref': 'per_1', 'kind': 'permission', 'tool': 'bash', 'what': {'command': 'make', 'permission': 'bash', 'patterns': ['make']}, 'whole': True, 'pid': os.getpid()}, **kw)

    def test_its_answers(self):
        self.hub.answer = {'how': 'allow'}
        self.assertEqual(self.run_hook(self.ask(), 'opencode-ask'), {'id': 'aq_%016x' % 1, 'reply': 'once'})
        self.assertIsNone(self.run_hook(self.ask(whole=False), 'opencode-ask'))
        self.assertEqual([(a['whole'], a['hid']) for a in self.hub.ops('agent_ask_open')], [(True, ''), (False, 'part')])
        self.hub.answer = {'how': 'deny', 'words': 'no'}
        self.assertEqual(self.run_hook(self.ask(whole=False), 'opencode-ask'), {'id': 'aq_%016x' % 3, 'reply': 'reject', 'message': 'The person did not allow this, and wrote: no'})
        self.hub.answer = {'how': 'answer', 'choices': [{'pick': [0], 'own': ''}]}
        self.assertEqual(self.run_hook(self.ask(kind='choice', what={'questions': [{'question': 'Q?', 'options': [{'label': 'A'}]}]}), 'opencode-ask'), {'id': 'aq_%016x' % 4, 'answers': [['A']]})
        self.assertEqual([(a['id'], a['why']) for a in self.hub.ops('agent_ask_close')], [('aq_%016x' % 1, 'done'), ('aq_%016x' % 2, 'left'), ('aq_%016x' % 3, 'done'), ('aq_%016x' % 4, 'done')])
        for lost, why in (('aq_%016x' % 4, 'here'), ('aq_%016x' % 3, 'x'), ('../x', 'here')):   # the plugin could not hand it on
            self.run_hook({'cwd': str(self.root), 'session': 'ses_1', 'lost': lost, 'why': why}, 'opencode-ask')
        self.assertEqual([(a['id'], a['why']) for a in self.hub.ops('agent_ask_close')[4:]], [('aq_%016x' % 4, 'here'), ('aq_%016x' % 3, 'left')])

    def test_answered_in_opencode(self):
        t, got = self.later(self.ask(), 'opencode-ask')
        t2, _g = self.later(self.ask(ref='per_2'), 'opencode-ask')
        self.run_hook({'cwd': str(self.root), 'session': 'ses_1', 'done': 'per_1'}, 'opencode-ask')
        self.ends(t)
        self.assertTrue(t2.is_alive())
        self.off()
        self.ends(t2)
        self.assertEqual(got, [])

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_plugin(self):
        """The plugin itself with stand-ins for OpenCode's client and for aihub.py: what it sends, how it replies, and that it is silent when off."""
        r = subprocess.run(['node', str(Path(__file__).with_name('opencode_ask_test.mjs')), str(CLIENT.with_name('opencode-plugin.js')), str(self.temp)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class SwitchTests(Base):
    def setUp(self):
        super().setUp()
        self.off()
        self.settings = self.home / '.claude' / 'settings.json'
        self.stack.enter_context(patch.object(aihub, 'device_info', lambda: {'answers': answers.reported(aihub.HERE)}))
        self.stack.enter_context(patch.object(answers.shutil, 'which', lambda n: None))
        self.terminal = True
        self.stack.enter_context(patch.object(answers, '_terminal', lambda: self.terminal, create=True))

    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            answers.main(aihub.HERE, list(argv))
        return out.getvalue()

    def test_on_and_off_touch_only_our_own_hook(self):
        theirs = {'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': 'my-own-check'}]}
        old = {'type': 'command', 'command': 'python3 /old/place/aihub.py hook claude-ask', 'timeout': 60}
        self.settings.write_text(json.dumps({'model': 'x', 'hooks': {'Stop': [{'hooks': [{'command': 'z'}]}], 'PermissionRequest': [theirs, {'hooks': [old, {'type': 'command', 'command': 'beside'}]}]}}))
        said = self.main('on')
        self.assertIn('you can answer and allow them from any browser', said)
        cfg = json.loads(self.settings.read_text())
        ours = cfg['hooks']['PermissionRequest'][-1]['hooks'][0]
        self.assertTrue(ours['command'].endswith('aihub.py hook claude-ask'), ours)
        self.assertEqual((ours['timeout'], cfg['hooks']['PermissionRequest'][:2]), (14400, [theirs, {'hooks': [{'type': 'command', 'command': 'beside'}]}]))
        self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['answers'], {'for': ['claude'], 'text': True})
        self.assertEqual(self.hub.ops('device_register')[-1]['info'], {'answers': 'claude'})
        self.assertEqual(len(list(self.settings.parent.glob('settings.json.aihub-backup-*'))), 1)
        self.main('on', '--no-text')
        self.assertEqual(len(json.loads(self.settings.read_text())['hooks']['PermissionRequest']), 3)
        self.assertFalse(answers.settings(aihub.HERE)['text'])
        self.assertIn('Claude Code: on', self.main('status'))
        self.main('off')
        cfg = json.loads(self.settings.read_text())
        self.assertEqual(cfg, {'model': 'x', 'hooks': {'Stop': [{'hooks': [{'command': 'z'}]}], 'PermissionRequest': [theirs, {'hooks': [{'type': 'command', 'command': 'beside'}]}]}})
        self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['answers'], {'for': [], 'text': False})   # off; that alerts say nothing of it stays chosen
        self.assertEqual(self.hub.ops('device_register')[-1]['info'], {'answers': ''})
        self.assertIn('Switch it on with', self.main())

    def test_an_agent_cannot_switch_it_on(self):
        for name in ('CLAUDECODE', 'CODEX_THREAD_ID', 'OPENCODE', 'GEMINI_CLI', 'CURSOR_AGENT', 'AIHUB_UNATTENDED'):
            with patch.dict(os.environ, {name: '1'}), self.assertRaisesRegex(RuntimeError, 'run it yourself'):
                self.main('on')
        self.terminal = False   # an agent this list does not know, or a program: nobody sits there
        with self.assertRaisesRegex(RuntimeError, 'takes a terminal'):
            self.main('on')
        self.assertFalse(self.settings.exists())
        self.assertEqual(answers.settings(aihub.HERE)['for'], [])

    def test_a_terminal_is_one_to_read_from_and_one_to_write_to(self):
        self.stack.enter_context(patch.object(answers, '_terminal', REAL_TERMINAL))
        for stdin, stdout in ((True, False), (False, True), (False, False), (True, True)):
            fake = lambda tty: type('F', (), {'isatty': lambda self: tty})()
            with patch.object(sys, 'stdin', fake(stdin)), patch.object(sys, 'stdout', fake(stdout)):
                self.assertEqual(answers._terminal(), stdin and stdout)
        with patch.object(sys, 'stdin', None):
            self.assertFalse(answers._terminal())

    def test_alerts_without_the_question_stay_so_until_asked_for(self):
        self.main('on', '--no-text')
        for again in (['on'], ['on', '--for', 'claude']):
            self.assertIn('--text', self.main(*again))
            self.assertFalse(answers.settings(aihub.HERE)['text'], again)
        self.main('off')
        self.assertEqual(answers.settings(aihub.HERE), {'for': [], 'text': False})
        self.assertIn('not what', self.main('on'))
        self.assertNotIn('not what', self.main('on', '--text'))
        self.assertTrue(answers.settings(aihub.HERE)['text'])

    def test_for_names_the_only_ones(self):
        plugin = self.home / '.config' / 'opencode' / 'plugins' / 'ai-workspace.js'
        plugin.parent.mkdir(parents=True)
        plugin.write_text(CLIENT.with_name('opencode-plugin.js').read_text(encoding='utf-8'), encoding='utf-8')
        hooked = lambda: 'PermissionRequest' in json.loads(self.settings.read_text())['hooks']
        self.main('on')
        self.assertEqual((answers.settings(aihub.HERE)['for'], hooked(), 'ASK_HUB = true;' in plugin.read_text(encoding='utf-8')), (['claude', 'opencode'], True, True))
        self.assertIn('Off now for OpenCode', self.main('on', '--for', 'claude'))
        self.assertEqual((answers.settings(aihub.HERE)['for'], hooked(), 'ASK_HUB = true;' in plugin.read_text(encoding='utf-8')), (['claude'], True, False))
        self.assertIn('Off now for Claude Code', self.main('on', '--for', 'opencode'))
        self.assertEqual((answers.settings(aihub.HERE)['for'], hooked(), 'ASK_HUB = true;' in plugin.read_text(encoding='utf-8')), (['opencode'], False, True))
        with self.assertRaisesRegex(RuntimeError, '--for takes'):
            self.main('off', '--for', 'opencod')

    def test_codex_says_where_to_answer(self):
        with self.assertRaisesRegex(RuntimeError, 'No agent here'), contextlib.redirect_stdout(io.StringIO()) as out:
            answers.main(aihub.HERE, ['on', '--for', 'codex'])
        self.assertIn('answer it on the computer', out.getvalue())
        with self.assertRaisesRegex(RuntimeError, '--for takes'):
            self.main('on', '--for', 'claud')

    def test_the_hub_cannot_switch_it_on(self):
        with contextlib.redirect_stdout(io.StringIO()):
            aihub.apply_modes({'handoffs': 'auto', 'answers': 'on', 'launch': 'auto'})
        self.assertEqual(answers.settings(aihub.HERE)['for'], [])

    def test_opencodes_plugin_is_told_in_place(self):
        plugin = self.home / '.config' / 'opencode' / 'plugins' / 'ai-workspace.js'
        plugin.parent.mkdir(parents=True)
        source = CLIENT.with_name('opencode-plugin.js').read_text(encoding='utf-8')
        plugin.write_text(source, encoding='utf-8')
        self.main('on', '--for', 'opencode')
        self.assertIn('\nconst ASK_HUB = true;\n', plugin.read_text(encoding='utf-8'))
        self.assertEqual((answers.settings(aihub.HERE)['for'], self.settings.exists()), (['opencode'], False))
        self.main('off')
        self.assertEqual(plugin.read_text(encoding='utf-8'), source)

    def test_an_older_plugin_is_fetched_from_the_hub(self):
        plugin = self.home / '.config' / 'opencode' / 'plugins' / 'ai-workspace.js'
        plugin.parent.mkdir(parents=True)
        plugin.write_text('// older', encoding='utf-8')
        aihub.save(aihub.CONFIG, {'url': 'http://127.0.0.1:1', 'token': 'aih_x'})
        source = CLIENT.with_name('opencode-plugin.js').read_bytes()
        with patch.object(agents.urllib.request, 'urlopen', lambda *a, **k: contextlib.closing(io.BytesIO(source))), patch.object(aihub, 'auth_headers', lambda cfg: {}):
            self.main('on', '--for', 'opencode')
        text = plugin.read_text(encoding='utf-8')
        self.assertIn('\nconst ASK_HUB = true;\n', text)
        self.assertNotIn('process.env.AIHUB_CLIENT', text)
        with patch.object(agents.urllib.request, 'urlopen', lambda *a, **k: contextlib.closing(io.BytesIO(b'// an older hub'))), patch.object(aihub, 'auth_headers', lambda cfg: {}):
            plugin.write_text('// older', encoding='utf-8')
            self.off()
            with self.assertRaisesRegex(RuntimeError, 'older than answers'):
                self.main('on', '--for', 'opencode')
        self.assertEqual(answers.settings(aihub.HERE)['for'], [])


if __name__ == '__main__':
    unittest.main()
