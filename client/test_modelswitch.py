"""Tests for modelswitch.py. No network, no real agents: the hub push, the terminal and PATH are faked.
Run: python3 -m unittest client/test_modelswitch.py   (or from client/: python3 -m unittest test_modelswitch)"""
import io, json, os, shlex, sys, tempfile, time, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aihub, modelswitch as ms


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name).resolve()
        self.home = base / 'home'; self.home.mkdir()
        self.project = base / 'proj'; (self.project / '.aihub').mkdir(parents=True)
        aihub.save(self.project / '.aihub' / 'state.json', {'project': 'demo-1', 'revision': 4, 'manifest': {}})
        self.pushes = []; self.windows = []; self.detached = []
        installed = {'claude', 'codex', 'opencode', 'kimi'}

        def fake_push(root, summary, prompt='', next_steps='', model='', event_id='', allow_empty=False):
            self.pushes.append(dict(root=root, summary=summary, prompt=prompt, next_steps=next_steps, model=model))
            state = aihub.load(root / '.aihub' / 'state.json'); state['revision'] += 1
            aihub.save(root / '.aihub' / 'state.json', state)

        for target, value in [
            (mock.patch.object(ms, 'SWITCH_CONFIG', self.home / 'switch.json'), None),
            (mock.patch.object(ms, 'STATE_DIR', self.home / 'state'), None),
            (mock.patch.object(ms, 'STATE_FILE', self.home / 'state' / 'switch-state.json'), None),
            (mock.patch.object(ms.aihub, 'push', fake_push), None),
            (mock.patch.object(ms.shutil, 'which', lambda name: '/bin/' + name if name in installed else None), None),
            (mock.patch.object(ms, 'spawn_window', lambda conf, cwd, inner: self.windows.append(inner) or True), None),
            (mock.patch.object(ms, 'notify', lambda *a: None), None),
            (mock.patch.object(ms, 'spawn_detached', lambda argv: self.detached.append(argv)), None),
            (mock.patch.object(ms, 'PROJECTS_FILE', self.home / 'projects.json'), None),
            (mock.patch.object(ms.Path, 'home', lambda: self.home), None),
        ]:
            target.start(); self.addCleanup(target.stop)

        # These existing tests exercise the explicit CLI/terminal mode.
        aihub.save(ms.SWITCH_CONFIG, {'launch_mode': 'terminal'})

    def chain(self, text):
        aihub.save(ms.SWITCH_CONFIG, {'chain': [ms.parse_entry(x) for x in text.split(',')], 'launch_mode': 'terminal'})

    def hook(self, payload):
        err = io.StringIO()
        with mock.patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))), redirect_stderr(err):
            ms.main(['hook', 'claude'])
        return err.getvalue()


class Choosing(Base):
    def test_skips_exhausted_missing_and_tried(self):
        conf = {'chain': [ms.parse_entry(x) for x in ('claude', 'gemini', 'codex', 'opencode:a/b')]}
        have = {'claude', 'codex', 'opencode'}
        self.assertEqual(ms.pick_next(conf, 'claude', set(), have)['agent'], 'codex')
        self.assertEqual(ms.pick_next(conf, 'claude', {'codex:'}, have), {'agent': 'opencode', 'model': 'a/b'})
        self.assertIsNone(ms.pick_next(conf, 'claude', {'codex:', 'opencode:a/b'}, have))

    def test_same_agent_with_another_model_is_allowed(self):
        conf = {'chain': [ms.parse_entry('claude:sonnet'), ms.parse_entry('codex')]}
        self.assertEqual(ms.pick_next(conf, 'claude', set(), {'claude', 'codex'}), {'agent': 'claude', 'model': 'sonnet'})

    def test_choose_set_saves_and_rejects_unknown(self):
        with redirect_stdout(io.StringIO()):
            ms.main(['choose', '--set', 'codex,opencode:x/y'])
        self.assertEqual(aihub.load(ms.SWITCH_CONFIG)['chain'], [{'agent': 'codex', 'model': ''}, {'agent': 'opencode', 'model': 'x/y'}])
        with self.assertRaises(RuntimeError):
            ms.main(['choose', '--set', 'nonsense'])

    def test_interactive_question(self):
        out = io.StringIO()
        with mock.patch('builtins.input', side_effect=['99', '2,3:x/y']), redirect_stdout(out):
            chain = ms.ask_chain(ms.load_config(), 'claude')
        self.assertEqual(chain, [{'agent': 'codex', 'model': ''}, {'agent': 'opencode', 'model': 'x/y'}])
        self.assertIn('the one that ran out', out.getvalue())


class CommandLines(Base):
    def test_argv_shapes(self):
        reg = ms.registry()
        self.assertEqual(ms.build_argv(reg['codex'], {'agent': 'codex', 'model': 'gpt'}, 'P'), (['codex', '-m', 'gpt', 'P'], True))
        self.assertEqual(ms.build_argv(reg['opencode'], {'agent': 'opencode', 'model': ''}, 'P'), (['opencode', '--prompt', 'P'], True))
        self.assertEqual(ms.build_argv(reg['devin'], {'agent': 'devin', 'model': 'm'}, 'P'), (['devin', '--model', 'm', '--', 'P'], True))
        self.assertEqual(ms.build_argv(reg['claude'], {'agent': 'claude', 'model': 'sonnet'}, 'P', 'sid'),
                         (['claude', '--model', 'sonnet', '--resume', 'sid', 'P'], True))
        self.assertEqual(ms.build_argv(reg['kimi'], {'agent': 'kimi', 'model': ''}, 'P'), (['kimi'], False))

    def test_prompt_is_one_argument_even_with_shell_characters(self):
        nasty = 'do `rm -rf` "$HOME"; echo'
        argv, _ = ms.build_argv(ms.registry()['codex'], {'agent': 'codex', 'model': ''}, nasty)
        self.assertEqual(argv[-1], nasty)

    def test_custom_agent_from_config(self):
        reg = ms.registry({'agents': {'mine': {'bin': 'mine-cli', 'prompt': ['-q', '{prompt}']}}})
        self.assertEqual(ms.build_argv(reg['mine'], {'agent': 'mine', 'model': ''}, 'P'), (['mine-cli', '-q', 'P'], True))


class Handoff(Base):
    def test_rate_limit_backs_up_and_opens_next(self):
        self.chain('codex,opencode')
        (self.project / 'AI_CONTEXT.md').write_text('# Project handoff\n## State\nIN PROGRESS\n')
        aihub.save(self.project / '.aihub' / 'prompt.json', {'prompt': 'add the login page'})
        transcript = Path(self.tmp.name) / 't.jsonl'
        transcript.write_text('\n'.join(json.dumps(r) for r in [
            {'type': 'user', 'message': {'content': 'add the login page'}},
            {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Bash'}, {'type': 'text', 'text': 'editing login.py'}]}},
            {'type': 'assistant', 'isSidechain': True, 'message': {'content': 'subagent noise'}}]) + '\nnot json\n')
        out = self.hook({'cwd': str(self.project), 'error': 'rate_limit', 'last_assistant_message': 'half done',
                         'transcript_path': str(transcript), 'session_id': 's1'})
        self.assertIn('Continuing in Codex', out)
        self.assertEqual(len(self.pushes), 1)
        self.assertIn('AUTO HANDOFF - MODEL LIMIT', self.pushes[0]['summary'])
        self.assertEqual(self.pushes[0]['prompt'], 'add the login page')
        context = (self.project / 'AI_CONTEXT.md').read_text()
        self.assertTrue(context.startswith(ms.BLOCK_BEGIN))
        self.assertIn('HANDOFF - MODEL LIMIT', context); self.assertIn('IN PROGRESS', context)
        self.assertIn('HANDOFF - MODEL LIMIT', self.pushes[0]['next_steps'])  # the block is in what gets uploaded
        note = (self.project / '.aihub' / 'handoff.md').read_text()
        self.assertIn('editing login.py', note); self.assertIn('revision 5', note)
        self.assertNotIn('subagent noise', note)
        inner = self.windows[0]
        self.assertEqual(inner[2:], ['launch', '--dir', str(self.project), '--from', 'claude', '--entry', 'codex:'])

    def test_other_errors_do_nothing(self):
        self.chain('codex')
        for error in ('server_error', 'invalid_request', 'max_output_tokens', ''):
            self.hook({'cwd': str(self.project), 'error': error})
        self.assertEqual((self.pushes, self.windows), ([], []))

    def test_burst_is_debounced_then_cascade_moves_on(self):
        self.chain('codex,opencode')
        payload = {'cwd': str(self.project), 'error': 'rate_limit'}
        self.hook(payload)
        self.assertIn('less than a minute ago', self.hook(payload))
        self.assertEqual(len(self.windows), 1)
        state = aihub.load(ms.STATE_FILE); key = next(iter(state)); state[key]['at'] -= 120; aihub.save(ms.STATE_FILE, state)
        self.hook(payload)  # the fallback ran out as well: go one further, not back to the same one
        self.assertEqual(self.windows[1][-1], 'opencode:')

    def test_when_every_model_was_tried_the_task_goes_to_the_overflow_computer(self):
        aihub.save(ms.SWITCH_CONFIG, {'chain': [ms.parse_entry('codex')], 'launch_mode': 'terminal', 'overflow': {'to': 'CRINGEUS', 'agent': 'opencode'}})
        payload = {'cwd': str(self.project), 'error': 'rate_limit'}
        self.hook(payload)  # Claude out -> Codex
        state = aihub.load(ms.STATE_FILE); key = next(iter(state)); state[key]['at'] -= 120; aihub.save(ms.STATE_FILE, state)
        sent = []
        with mock.patch.object(ms.aihub, 'api', lambda op, **kw: sent.append((op, kw)) or {'to_label': 'CRINGEUS (computer)'}):
            with mock.patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))), redirect_stderr(io.StringIO()) as err:
                ms.main(['hook', 'codex'])  # Codex out too: nothing left on the list
        self.assertIn('sent to CRINGEUS', err.getvalue()); self.assertEqual(len(self.windows), 1)  # no second window here
        op, kw = sent[-1]; self.assertEqual((op, kw['to'], kw['agent']), ('handoff_create', 'CRINGEUS', 'opencode')); self.assertIn('out of usage', kw['note'])
        self.assertEqual(len(self.pushes), 2)  # the work was backed up before it was sent on
        # Without an overflow computer the list simply starts again, as before.
        self.chain('codex'); state = aihub.load(ms.STATE_FILE); state[key] = {**state[key], 'at': time.time() - 120, 'tried': ['codex:']}; aihub.save(ms.STATE_FILE, state)
        self.hook(payload); self.assertEqual(len(self.windows), 2)

    def test_context_block_is_replaced_not_stacked(self):
        self.chain('codex')
        info = dict(when='t', from_label='A', reason='r', to_label='B', prompt='p', last_message='m')
        ms.mark_context(self.project, info); ms.mark_context(self.project, {**info, 'reason': 'second'})
        text = (self.project / 'AI_CONTEXT.md').read_text()
        self.assertEqual(text.count(ms.BLOCK_BEGIN), 1); self.assertIn('second', text)

    def test_failed_backup_is_reported_not_hidden(self):
        self.chain('codex')
        with mock.patch.object(ms.aihub, 'push', side_effect=RuntimeError('network error: down')):
            out = self.hook({'cwd': str(self.project), 'error': 'rate_limit'})
        self.assertIn('BACKUP FAILED', out)
        self.assertIn('BACKUP FAILED', (self.project / '.aihub' / 'handoff.md').read_text())
        self.assertFalse(next(iter(aihub.load(ms.STATE_FILE).values()))['backup_ok'])
        self.assertEqual(len(self.windows), 1)  # still switches: the files are local

    def test_folder_that_is_not_a_project(self):
        self.chain('codex')
        plain = Path(self.tmp.name) / 'plain'; plain.mkdir()
        self.hook({'cwd': str(plain), 'error': 'billing_error', 'last_assistant_message': 'x'})
        self.assertEqual(self.pushes, [])
        self.assertFalse((plain / 'AI_CONTEXT.md').exists())
        note = Path(next(iter(aihub.load(ms.STATE_FILE).values()))['note'])
        self.assertIn('nothing backed up', note.read_text())

    def test_same_cli_other_model_keeps_the_session(self):
        self.chain('claude:sonnet')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit', 'session_id': 'abc'})
        self.assertEqual(self.windows[0][-4:], ['--entry', 'claude:sonnet', '--session', 'abc'])

    def test_launch_pulls_and_starts_agent_with_prompt(self):
        self.chain('codex')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit'})
        started = []
        with mock.patch.object(ms.aihub, 'pull') as pull, redirect_stdout(io.StringIO()), \
             mock.patch.object(ms, 'start_agent', lambda spec, entry, prompt, root, session='': started.append((spec['bin'], prompt)) or 0):
            ms.launch(self.project, 'claude', 'codex:')
        pull.assert_called_once()
        binary, prompt = started[0]
        self.assertEqual(binary, 'codex')
        for needle in ('handoff.md', 'AI_CONTEXT.md', 'demo-1', 'status', 'Claude Code'):
            self.assertIn(needle, prompt)

    def test_launch_does_not_pull_over_a_failed_backup(self):
        self.chain('codex')
        with mock.patch.object(ms.aihub, 'push', side_effect=RuntimeError('down')):
            self.hook({'cwd': str(self.project), 'error': 'rate_limit'})
        out = io.StringIO()
        with mock.patch.object(ms.aihub, 'pull') as pull, redirect_stdout(out), \
             mock.patch.object(ms, 'start_agent', lambda *a, **k: 0):
            ms.launch(self.project, 'claude', 'codex:')
        pull.assert_not_called()
        self.assertIn('did not complete', out.getvalue())


class SwitchBack(Base):
    def test_reset_time_is_read_from_the_message(self):
        from datetime import datetime, timezone
        now = time.mktime((2026, 11, 10, 10, 0, 0, 0, 0, -1))
        at = lambda h, m=0: time.mktime((2026, 11, 10, h, m, 0, 0, 0, -1)) + 120
        try:
            from zoneinfo import ZoneInfo
            chi = ZoneInfo('America/Chicago')
        except Exception:
            chi = None
        if chi is not None:
            chi_now = datetime(2026, 11, 10, 10, 0, tzinfo=chi).timestamp()
            chi_3pm = datetime(2026, 11, 10, 15, 0, tzinfo=chi).timestamp() + 120
            self.assertEqual(ms.parse_reset('Usage limit reached. Your limit resets 3pm (America/Chicago)', chi_now), chi_3pm)
        else:
            self.assertEqual(ms.parse_reset('Usage limit reached. Your limit resets 3pm (America/Chicago)', now), at(15))
        utc_now = datetime(2026, 11, 10, 10, 0, tzinfo=timezone.utc).timestamp()
        utc_3pm = datetime(2026, 11, 10, 15, 0, tzinfo=timezone.utc).timestamp() + 120
        self.assertEqual(ms.parse_reset('Usage limit reached. Your limit resets 3pm (UTC)', utc_now), utc_3pm)
        self.assertEqual(ms.parse_reset('Usage limit reached. Your limit resets 3pm', now), at(15))
        self.assertEqual(ms.parse_reset('resets at 15:30', now), at(15, 30))
        self.assertEqual(ms.parse_reset('limit resets 9am', now), at(9) + 86400)  # already past today: tomorrow
        self.assertEqual(ms.parse_reset('try again in 45 minutes', now), now + 45 * 60 + 120)
        self.assertEqual(ms.parse_reset(f'rate limited|{int(now) + 600}', now), int(now) + 720)
        self.assertEqual(ms.parse_reset('resets Nov 14', now), time.mktime((2026, 11, 14, 0, 0, 0, 0, 0, -1)) + 120)   # aihub-1.102.0: a day is read too
        for text in ('', 'rate_limit', 'request 1234567890 failed', 'error 429'):
            self.assertIsNone(ms.parse_reset(text, now), text)

    def test_limit_schedules_the_way_back_and_cascade_keeps_the_first_agent(self):
        self.chain('codex,opencode')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit', 'session_id': 's1', 'error_details': 'resets in 2 hours'})
        key, record = next(iter(aihub.load(ms.STATE_FILE).items()))
        self.assertEqual(record['origin']['agent'], 'claude'); self.assertEqual(record['origin']['session'], 's1')
        self.assertEqual(record['origin']['revision'], 5)
        self.assertAlmostEqual(record['origin']['back_at'] - record['at'], 2 * 3600 + 120, delta=5)
        self.assertEqual(self.detached, [[sys.executable, str(Path(ms.__file__).resolve()), 'back-wait', '--key', key]])
        state = aihub.load(ms.STATE_FILE); state[key]['at'] -= 120; aihub.save(ms.STATE_FILE, state)
        with mock.patch.object(sys, 'stdin', io.StringIO(json.dumps({'cwd': str(self.project), 'error': 'rate_limit'}))), redirect_stderr(io.StringIO()):
            ms.main(['hook', 'codex'])  # the stand-in runs out too
        record = aihub.load(ms.STATE_FILE)[key]
        self.assertEqual(record['origin']['agent'], 'claude')  # still returns to the first one
        self.assertEqual(len(self.detached), 1)                # and no second timer

    def test_default_wait_when_the_message_gives_no_time(self):
        self.chain('codex')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit'})
        record = next(iter(aihub.load(ms.STATE_FILE).values()))
        self.assertAlmostEqual(record['origin']['back_at'] - record['at'], 5 * 3600, delta=5)

    def test_waiter_opens_the_question_when_due_and_stops_if_cancelled(self):
        self.chain('codex')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit'})
        state = aihub.load(ms.STATE_FILE); key = next(iter(state))
        self.windows.clear()
        with mock.patch.object(ms.time, 'sleep', side_effect=AssertionError('should not sleep when due')):
            state[key]['origin']['back_at'] = 1; aihub.save(ms.STATE_FILE, state)
            ms.main(['back-wait', '--key', key])
        self.assertEqual(self.windows[0][2:], ['back', '--dir', str(self.project)])
        del state[key]['origin']; aihub.save(ms.STATE_FILE, state); self.windows.clear()
        ms.main(['back-wait', '--key', key])
        self.assertEqual(self.windows, [])

    def test_waiter_does_not_ask_when_the_agent_already_continued_by_itself(self):
        self.chain('codex')
        transcript = self.home / 'session.jsonl'; transcript.write_text('{}\n', encoding='utf-8')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit', 'transcript_path': str(transcript)})
        state = aihub.load(ms.STATE_FILE); key = next(iter(state))
        self.assertEqual(state[key]['origin']['transcript'], str(transcript))
        self.windows.clear()
        # The limit reset and the app resumed its own conversation: its transcript was written around the reset time.
        state[key]['origin']['back_at'] = time.time() - 1; aihub.save(ms.STATE_FILE, state)
        ms.main(['back-wait', '--key', key])
        self.assertEqual(self.windows, [])                              # no "switch back?" window
        self.assertNotIn('origin', aihub.load(ms.STATE_FILE)[key])      # and nothing left to switch back to
        # A transcript that has been quiet since the limit hit still gets the question.
        self.hook({'cwd': str(self.project), 'error': 'rate_limit', 'transcript_path': str(transcript)})
        state = aihub.load(ms.STATE_FILE); os.utime(transcript, (1000, 1000))
        state[key]['origin']['back_at'] = time.time() - 1; aihub.save(ms.STATE_FILE, state); self.windows.clear()
        ms.main(['back-wait', '--key', key])
        self.assertEqual(self.windows[0][2:], ['back', '--dir', str(self.project)])

    def test_back_saves_the_stand_in_work_and_reopens_the_same_conversation(self):
        self.chain('codex')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit', 'session_id': 's1'})
        started = []; calls = []
        def api(op, **args):
            calls.append((op, args)); return {'added': ['new.py'], 'removed': [], 'changed': ['login.py']}
        with mock.patch.object(ms.aihub, 'api', api), redirect_stdout(io.StringIO()), \
             mock.patch.object(ms, 'start_agent', lambda spec, entry, prompt, root, session='': started.append((spec['bin'], entry, prompt, session)) or 0):
            ms.main(['back', '--dir', str(self.project), '--yes'])
        self.assertEqual(len(self.pushes), 2); self.assertIn('Switching back to Claude Code', self.pushes[1]['summary'])
        self.assertEqual(calls, [('diff_revisions', {'project_id': 'demo-1', 'a': 5, 'b': 6})])
        binary, entry, prompt, session = started[0]
        self.assertEqual((binary, entry['agent'], session), ('claude', 'claude', 's1'))
        self.assertIn('Codex continued it', prompt)
        note = (self.project / '.aihub' / 'handoff.md').read_text()
        self.assertIn('changed: login.py', note); self.assertIn('added: new.py', note)
        record = next(iter(aihub.load(ms.STATE_FILE).values()))
        self.assertNotIn('origin', record); self.assertEqual(record['tried'], [])
        with self.assertRaises(RuntimeError):
            ms.main(['back', '--dir', str(self.project), '--yes'])  # nothing left to go back to

    def test_declining_keeps_the_stand_in(self):
        self.chain('codex')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit'})
        with mock.patch('builtins.input', return_value='n'), mock.patch.object(ms.sys.stdin, 'isatty', lambda: True), \
             redirect_stdout(io.StringIO()), mock.patch.object(ms, 'start_agent', side_effect=AssertionError):
            ms.main(['back', '--dir', str(self.project)])
        self.assertEqual(len(self.pushes), 1)
        self.assertNotIn('origin', next(iter(aihub.load(ms.STATE_FILE).values())))


class SameConversation(Base):
    """An agent that ran out of usage gets its own conversation back when the limit resets, not a new one."""
    def back(self):
        started = []
        with mock.patch.object(ms.aihub, 'api', lambda op, **kw: {'added': [], 'removed': [], 'changed': []}), redirect_stdout(io.StringIO()), \
             mock.patch.object(ms, 'start_agent', lambda spec, entry, prompt, root, session='': started.append((spec['bin'], session)) or 0):
            ms.main(['back', '--dir', str(self.project), '--yes'])
        return started[0]

    def test_resume_and_continue_command_lines(self):
        reg = ms.registry(); last = ms.LAST_SESSION
        self.assertEqual(ms.build_argv(reg['codex'], {'agent': 'codex', 'model': 'gpt'}, 'P', 'id1')[0], ['codex', '-m', 'gpt', 'resume', 'id1', 'P'])
        self.assertEqual(ms.build_argv(reg['opencode'], {'agent': 'opencode', 'model': ''}, 'P', 'ses_1')[0], ['opencode', '--session', 'ses_1', '--prompt', 'P'])
        self.assertEqual(ms.build_argv(reg['claude'], {'agent': 'claude', 'model': ''}, 'P', last)[0], ['claude', '--continue', 'P'])
        self.assertEqual(ms.build_argv(reg['codex'], {'agent': 'codex', 'model': ''}, 'P', last)[0], ['codex', 'resume', '--last', 'P'])
        self.assertEqual(ms.build_argv(reg['opencode'], {'agent': 'opencode', 'model': ''}, 'P', last)[0], ['opencode', '--continue', '--prompt', 'P'])
        self.assertEqual(ms.build_argv(reg['devin'], {'agent': 'devin', 'model': ''}, 'P', last)[0], ['devin', '--', 'P'])  # cannot: new conversation

    def test_low_usage_instruction_names_the_conversation(self):
        flag = {'kind': 'five_hour', 'left': 3, 'session': 'abc-123', 'transcript': '/t/abc-123.jsonl'}
        text = ms.low_instruction(flag, True, ms.load_config())
        self.assertIn('--session abc-123 --transcript /t/abc-123.jsonl', text)
        self.assertNotIn('--session', ms.low_instruction({**flag, 'session': 'x; rm -rf ~'}, True, ms.load_config()))

    def test_low_usage_switch_keeps_the_session_and_switching_back_resumes_it(self):
        self.chain('codex')
        transcript = self.home / 'abc.jsonl'; transcript.write_text('{}\n', encoding='utf-8')
        with redirect_stdout(io.StringIO()):
            ms.main(['now', '--from', 'claude', '--dir', str(self.project), '--new-window', '--reason', '5-hour usage at 3% left',
                     '--back-in', '2', '--session', 'abc', '--transcript', str(transcript)])
        origin = next(iter(aihub.load(ms.STATE_FILE).values()))['origin']
        self.assertEqual((origin['agent'], origin['session'], origin['transcript']), ('claude', 'abc', str(transcript)))
        self.assertEqual(self.back(), ('claude', 'abc'))

    def test_a_limit_switch_without_new_window_still_plans_the_way_back(self):
        self.chain('codex')
        with mock.patch.object(ms, 'launch', lambda *a, **k: 0), redirect_stdout(io.StringIO()):
            ms.main(['now', '--from', 'claude', '--dir', str(self.project), '--reason', 'weekly usage at 3% left'])
        self.assertEqual(next(iter(aihub.load(ms.STATE_FILE).values()))['origin']['agent'], 'claude')
        aihub.save(ms.STATE_FILE, {})
        with mock.patch.object(ms, 'launch', lambda *a, **k: 0), redirect_stdout(io.StringIO()):
            ms.main(['now', '--from', 'claude', '--dir', str(self.project)])  # a switch by choice: nothing to return to
        self.assertNotIn('origin', next(iter(aihub.load(ms.STATE_FILE).values())))

    def test_the_stand_in_never_gets_the_conversation_id_of_the_agent_that_ran_out(self):
        self.chain('codex'); started = []
        with mock.patch.object(ms, 'start_agent', lambda spec, entry, prompt, root, session='': started.append((spec['bin'], session)) or 0), \
             redirect_stdout(io.StringIO()):
            ms.main(['now', '--from', 'claude', '--dir', str(self.project), '--session', 'abc', '--reason', '5-hour usage at 3% left'])
        self.assertEqual(started, [('codex', '')])  # `codex resume abc` would fail: abc is Claude's
        self.assertEqual(next(iter(aihub.load(ms.STATE_FILE).values()))['origin']['session'], 'abc')

    def test_back_reopens_in_the_folder_the_conversation_ran_in_and_a_stand_in_can_ask_for_it(self):
        self.chain('codex'); sub = self.project / 'src'; sub.mkdir()
        self.hook({'cwd': str(sub), 'error': 'rate_limit', 'session_id': 's1'})
        self.windows.clear()
        with redirect_stdout(io.StringIO()):
            ms.main(['back', '--dir', str(self.project), '--new-window', '--yes'])  # what the stand-in runs
        self.assertEqual(self.windows[0][2:], ['back', '--dir', str(self.project), '--yes'])
        self.assertIn('origin', next(iter(aihub.load(ms.STATE_FILE).values())))  # nothing switched yet: the window does it
        where = []
        with mock.patch.object(ms.aihub, 'api', lambda op, **kw: {'added': [], 'removed': [], 'changed': []}), redirect_stdout(io.StringIO()), \
             mock.patch.object(ms, 'start_agent', lambda spec, entry, prompt, root, session='': where.append((root, session)) or 0):
            ms.main(['back', '--dir', str(self.project), '--yes'])
        self.assertEqual(where, [(sub, 's1')])

    def test_without_a_usable_id_the_most_recent_conversation_is_reopened(self):
        self.chain('codex')
        self.hook({'cwd': str(self.project), 'error': 'rate_limit'})  # no session id recorded
        self.assertEqual(self.back(), ('claude', ms.LAST_SESSION))
        self.hook({'cwd': str(self.project), 'error': 'rate_limit', 'session_id': 's9', 'transcript_path': str(self.home / 'gone.jsonl')})
        self.assertEqual(self.back(), ('claude', ms.LAST_SESSION))  # its transcript was deleted: --resume would fail

    def test_work_sent_to_another_computer_comes_back_to_the_same_conversation(self):
        aihub.save(ms.SWITCH_CONFIG, {'chain': [ms.parse_entry('codex')], 'launch_mode': 'terminal', 'overflow': {'to': 'CRINGEUS', 'agent': 'opencode'}})
        self.hook({'cwd': str(self.project), 'error': 'rate_limit', 'session_id': 's1'})  # Claude out -> Codex here
        state = aihub.load(ms.STATE_FILE); key = next(iter(state)); state[key]['at'] -= 120; aihub.save(ms.STATE_FILE, state)
        with mock.patch.object(ms.aihub, 'api', lambda op, **kw: {'to_label': 'CRINGEUS (computer)'}), \
             mock.patch.object(sys, 'stdin', io.StringIO(json.dumps({'cwd': str(self.project), 'error': 'rate_limit'}))), redirect_stderr(io.StringIO()):
            ms.main(['hook', 'codex'])  # Codex out too: sent to the other computer
        origin = aihub.load(ms.STATE_FILE)[key]['origin']
        self.assertEqual((origin['agent'], origin['session'], origin['sent_to']), ('claude', 's1', 'CRINGEUS (computer)'))
        pulls = []
        with mock.patch.object(ms.aihub, 'sync', lambda root: pulls.append(root)):
            self.assertEqual(self.back(), ('claude', 's1'))
        self.assertEqual(pulls, [self.project]); self.assertEqual(len(self.pushes), 2)  # fetched the other computer's work, pushed nothing
        self.assertIn('Worked meanwhile: another computer (CRINGEUS (computer))', (self.project / '.aihub' / 'handoff.md').read_text())


class OtherComputer(Base):
    HANDOFF = {'id': 'h1', 'project': 'demo-1', 'project_name': 'Demo', 'revision': 9, 'from_label': 'home pc', 'to_label': 'lab pc',
               'note': 'finish the parser', 'agent': 'opencode', 'created': 1794000000.0}

    def test_send_checkpoints_then_leaves_a_request(self):
        calls = []
        def api(op, **args):
            calls.append((op, args)); return self.HANDOFF
        out = io.StringIO()
        with mock.patch.object(ms.aihub, 'api', api), mock.patch.object(ms.aihub, 'api_opt', lambda op, opt, **a: {'revision': 5}), redirect_stdout(out):
            ms.main(['send', '--to', 'lab pc', '--note', 'finish the parser', '--dir', str(self.project)])
        self.assertEqual(len(self.pushes), 1)
        self.assertEqual(calls, [('handoff_create', {'project_id': 'demo-1', 'to': 'lab pc', 'note': 'finish the parser', 'agent': ''})])
        self.assertIn('pickup', out.getvalue())

    def test_send_refuses_when_the_hub_is_ahead_or_folder_is_not_a_project(self):
        with mock.patch.object(ms.aihub, 'api', side_effect=AssertionError('must not create a handoff')), \
             mock.patch.object(ms.aihub, 'api_opt', lambda op, opt, **a: {'revision': 99}), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'reconcile'):
                ms.main(['send', '--dir', str(self.project)])
            plain = Path(self.tmp.name) / 'plain'; plain.mkdir()
            with self.assertRaisesRegex(RuntimeError, 'not an AI Hub project'):
                ms.main(['send', '--dir', str(plain)])

    def test_old_hub_is_explained(self):
        with mock.patch.object(ms.aihub, 'api', side_effect=RuntimeError('Unknown operation')):
            with self.assertRaisesRegex(RuntimeError, 'older than the handoff feature'):
                ms.main(['inbox'])
            with self.assertRaisesRegex(RuntimeError, 'older than the handoff feature'):
                ms.main(['sent'])

    def test_send_prints_the_warning_of_the_hub(self):
        out = io.StringIO()
        answer = {**self.HANDOFF, 'warning': 'lab pc has no receiver running: nobody will be asked there'}
        with mock.patch.object(ms.aihub, 'api', lambda op, **a: answer), mock.patch.object(ms.aihub, 'api_opt', lambda op, opt, **a: {'revision': 5}), \
             redirect_stdout(out):
            ms.main(['send', '--to', 'lab pc', '--dir', str(self.project)])
        self.assertIn('lab pc has no receiver running', out.getvalue())
        self.assertIn('pickup', out.getvalue())

    def test_sent_lists_each_handoff_with_status_and_what_the_receivers_reported(self):
        calls = []; out = io.StringIO()
        rows = [{**self.HANDOFF, 'status': 'pending', 'reports': [
                    {'at': 1794000100.0, 'label': 'lab pc', 'state': 'shown', 'detail': ''},
                    {'at': 1794000200.0, 'label': 'lab laptop', 'state': 'opened', 'detail': 'codex (desktop app)'}]},
                {**self.HANDOFF, 'id': 'h2', 'project_name': 'Other', 'to_label': 'any computer', 'status': 'claimed', 'reports': []}]
        def api(op, **args):
            calls.append((op, args)); return rows
        with mock.patch.object(ms.aihub, 'api', api), redirect_stdout(out):
            ms.main(['sent'])
        self.assertEqual(calls, [('handoffs_sent', {})])
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 4)
        for word in ('Demo', 'lab pc', 'pending'): self.assertIn(word, lines[0])
        self.assertTrue(lines[1].startswith('  ') and lines[2].startswith('  '))
        for word in ('lab pc', 'shown'): self.assertIn(word, lines[1])
        for word in ('lab laptop', 'opened', 'codex (desktop app)'): self.assertIn(word, lines[2])
        for word in ('Other', 'any computer', 'claimed'): self.assertIn(word, lines[3])
        self.assertEqual(len(self.pushes), 0)  # looking is not a checkpoint

    def pickup(self, *argv, pull=None):
        calls = []; started = []
        def api(op, **args):
            calls.append(op); return [self.HANDOFF] if op == 'handoffs_pending' else self.HANDOFF
        def fake_pull(root):
            state = aihub.load(root / '.aihub' / 'state.json'); state['revision'] = 9; aihub.save(root / '.aihub' / 'state.json', state)
        with mock.patch.object(ms.aihub, 'api', api), mock.patch.object(ms.aihub, 'pull', pull or fake_pull), redirect_stdout(io.StringIO()), \
             mock.patch.object(ms.sys.stdin, 'isatty', return_value=False), \
             mock.patch.object(ms, 'start_agent', lambda spec, entry, prompt, root, session='', background=False: started.append((spec['bin'], prompt, root)) or 0):
            ms.main(['pickup', *argv])
        return calls, started

    def test_pickup_creates_the_folder_fetches_claims_and_opens_the_requested_agent(self):
        self.chain('codex')
        calls, started = self.pickup()
        root = self.home / 'ai-hub-projects' / 'demo-1'
        self.assertEqual(calls, ['handoffs_pending', 'handoff_claim'])
        self.assertEqual(aihub.load(root / '.aihub' / 'state.json')['project'], 'demo-1')
        binary, prompt, where = started[0]
        self.assertEqual((binary, where), ('opencode', root))  # the sender's preference, since it is installed here
        self.assertIn('home pc', prompt); self.assertIn('handoff.md', prompt)
        self.assertIn('finish the parser', (root / '.aihub' / 'handoff.md').read_text())
        self.assertEqual(aihub.load(ms.PROJECTS_FILE), {'demo-1': str(root)})
        calls, started = self.pickup('--agent', 'codex')  # second time: the remembered folder, explicit agent
        self.assertEqual((started[0][0], started[0][2]), ('codex', root))

    def test_pickup_does_not_claim_when_the_fetch_fails(self):
        self.chain('codex')
        def bad_pull(root): raise RuntimeError('Local edits would be overwritten: a.py')
        with self.assertRaisesRegex(RuntimeError, 'Local edits'):
            self.pickup('--dir', str(self.project), pull=bad_pull)

    def test_pickup_refuses_a_folder_of_another_project_and_the_home_directory(self):
        other = Path(self.tmp.name) / 'other'; (other / '.aihub').mkdir(parents=True)
        aihub.save(other / '.aihub' / 'state.json', {'project': 'something-else', 'revision': 1, 'manifest': {}})
        with self.assertRaisesRegex(RuntimeError, 'different AI Hub project'):
            self.pickup('--dir', str(other))
        with self.assertRaisesRegex(RuntimeError, 'dedicated project folder'):
            self.pickup('--dir', str(self.home))


class Install(Base):
    def test_install_is_idempotent_and_keeps_other_hooks(self):
        settings = self.home / '.claude' / 'settings.json'; settings.parent.mkdir()
        settings.write_text(json.dumps({'theme': 'dark', 'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'x'}]}]}}))
        with redirect_stdout(io.StringIO()):
            ms.main(['install', 'claude']); ms.main(['install', 'claude'])
        conf = json.loads(settings.read_text())
        self.assertEqual(len(conf['hooks']['StopFailure']), 1)
        self.assertEqual(shlex.split(conf['hooks']['StopFailure'][0]['hooks'][0]['command'])[-2:], ['hook', 'claude'])
        self.assertEqual(conf['hooks']['Stop'][0]['hooks'][0]['command'], 'x'); self.assertEqual(conf['theme'], 'dark')
        with redirect_stdout(io.StringIO()):
            ms.main(['install', 'claude', '--uninstall'])
        conf = json.loads(settings.read_text())
        self.assertNotIn('StopFailure', conf['hooks']); self.assertIn('Stop', conf['hooks'])


if __name__ == '__main__':
    unittest.main()

