"""aihub-1.102.0: what Claude Code does as it does it (aihubclient/agent_stream.py), why a run failed in words, when a limit resets on a named day, what is left of a
plan after a run, and a worker's sign-in that is over. The agents are scripts; no real one is started and nothing leaves this machine."""
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import agent_stream, answers_go_on, project_worker as pw, run_failure, secrets_local, task_live, tasks, worker_plans as wp

HELP = '  -p, --print\n  --output-format <format>  "text", "json", or "stream-json"\n  --verbose  Override verbose mode\n'
AGENT = '''#!{py}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__)); me = os.path.basename(__file__); a = sys.argv[1:]
c = json.load(open(os.path.join(here, me + '.json')))
with open(os.path.join(here, 'ran'), 'a') as f: f.write(json.dumps([me, a]) + '\\n')
if '--help' in a: print(c.get('help', '')); sys.exit(0)
if 'stream-json' in a:
    if c.get('refuse'): sys.stderr.write(c['refuse']); sys.exit(1)
    for row in c.get('rows', []): print(row if isinstance(row, str) else json.dumps(row), flush=True)
else: print(c.get('text', ''))
sys.stderr.write(c.get('err', '')); sys.stderr.flush(); time.sleep(c.get('wait', 0)); sys.exit(c.get('end', 0))
'''


def says(text, **more):
    return dict(type='assistant', message={'content': [{'type': 'text', 'text': text}]}, **more)


def uses(name, **given):
    return dict(type='assistant', message={'content': [{'type': 'tool_use', 'name': name, 'input': given}]})


def result(text, **more):
    return dict(dict(type='result', subtype='success', is_error=False, result=text), **more)


SECRET = 'kept-secret-value-0123456789'
ROWS = [dict(type='system', subtype='init', cwd='/work/here', session_id='s1', tools=['Bash']), says('I look at the words first.'), uses('Read', file_path='/work/here/words.py'),
        dict(type='user', message={'content': [{'type': 'tool_result', 'content': 'CONTENT OF THE FILE'}]}), uses('Edit', file_path='/work/here/words.py', old_string='OLD TEXT', new_string='NEW TEXT'),
        uses('Bash', command='python3 -m unittest -q\necho SECOND LINE'), uses('Write', file_path='/tmp/x', content='WRITTEN TEXT'), uses('TodoWrite', todos=[]), uses('mcp__hub__patch_files', edits='EDITS'),
        dict(type='rate_limit_event', rate_limit_info=dict(status='allowed', rateLimitType='five_hour', utilization=0.42, resetsAt=2000000000)), says('All done.\nNEED FOLDER /srv/data'), result('All done.\nNEED FOLDER /srv/data')]


class ReaderTests(unittest.TestCase):
    def read(self, rows, scrub=None, stopped=False):
        r = agent_stream.ClaudeReader(scrub)
        shown = ''.join(r.line((x if isinstance(x, str) else json.dumps(x)) + '\n') for x in rows)
        return shown, r.text(stopped), r

    def test_what_is_shown_and_what_the_answer_is(self):
        shown, text, r = self.read(ROWS)
        self.assertEqual(shown.splitlines(), ['I look at the words first.', 'Reads words.py', 'Changes words.py', 'Runs: python3 -m unittest -q', 'Writes /tmp/x', 'Uses patch_files (hub)', 'All done.', 'NEED FOLDER /srv/data'])
        self.assertEqual(text, 'All done.\nNEED FOLDER /srv/data\n')   # as `claude -p` prints it, and nothing of what went before
        self.assertEqual({k: round(v['left']) for k, v in r.meters.items()}, {'five_hour': 58})

    def test_a_run_without_a_result(self):
        self.assertEqual(self.read(ROWS[:-1])[1], '')   # it crashed: as before, nothing
        self.assertEqual(self.read(ROWS[:2], stopped=True)[1], 'I look at the words first.\n')   # a person or the time stopped it
        self.assertEqual(self.read([says('x'), dict(type='result', subtype='error_max_turns', is_error=True)])[1], 'Error: error max turns\n')
        shown, text, _ = self.read([says('Working.'), result("You've hit your limit " + chr(0xb7) + ' resets 3pm (UTC)', is_error=True)])
        self.assertTrue(modelswitch.OUT_OF_USAGE.search(text) or 'limit' in text); self.assertIn('resets 3pm', shown)

    def test_what_is_no_event_is_passed_on(self):
        self.assertEqual(self.read(['Plain answer', '{not json'])[:2], ('Plain answer\n{not json\n', 'Plain answer\n{not json\n'))
        shown, text, _ = self.read([says('Hi'), '{"type":"user","message":{"content":"CONTENT OF THE FI', dict(type='odd'), dict(type='assistant', message=7), result('Hi')])
        self.assertEqual((shown, text), ('Hi\n', 'Hi\n'))

    def test_secrets_go_before_a_line_is_cut_and_a_word_is_never_cut_in_two(self):
        scrub = lambda text: text.replace(SECRET, '[SECRET]')
        shown = self.read([uses('Bash', command='x ' * 80 + SECRET), uses('Bash', command='curl -H "A: ' + SECRET + '" x'), says(SECRET), uses('WebFetch', url='https://a.example/p?key=abc'),
                           uses('Grep', pattern='y ' * 85 + 'ghp_' + 'a' * 40)], scrub)[0]
        self.assertNotIn(SECRET[:9], shown); self.assertIn('[SECRET]', shown); self.assertNotIn('key=', shown); self.assertNotIn('ghp_', shown)
        self.assertTrue(all(len(x) < 220 for x in shown.splitlines()))
        self.assertIn('...', self.read([says('w ' * 3000)])[0])

    def test_a_helper_and_a_heredoc(self):
        shown = self.read([says('inner words', parent_tool_use_id='t1'), dict(uses('Read', file_path='a.py'), parent_tool_use_id='t1'), uses('Bash', command="cat > f <<'EOT'\nFILE TEXT\nEOT")])[0]
        self.assertEqual(shown.splitlines(), ['Helper: Reads a.py', 'Runs: cat > f'])


@unittest.skipIf(sys.platform == 'win32', 'the stand-in agents are scripts')
class RunTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp()).resolve(); self.bin = self.temp / 'bin'; self.bin.mkdir()
        stack = contextlib.ExitStack(); self.addCleanup(stack.close)
        for target, name, value in ((aihub, 'CONFIG', self.temp / 'config.json'), (aihub, 'AGENT_CONFIG', self.temp / 'agent.json'), (modelswitch, 'SWITCH_CONFIG', self.temp / 'switch.json'),
                                    (modelswitch, 'STATE_DIR', self.temp / 'state')):
            stack.enter_context(patch.object(target, name, value))
        (self.temp / 'config.json').write_text('{}')
        stack.enter_context(patch.dict(os.environ, {'PATH': str(self.bin), 'HOME': str(self.temp), 'CODEX_HOME': str(self.temp / 'codex')}))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO())); stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.calls = []

        def api(op, _retries=True, _timeout=60, **args):
            self.calls.append((op, args)); return {}
        stack.enter_context(patch.object(aihub, 'api', api))

    def agent(self, name='claude', **more):
        path = self.bin / name
        (self.bin / (name + '.json')).write_text(json.dumps({'help': HELP, 'rows': ROWS, 'text': 'Plain answer', **more}))
        path.write_text(AGENT.format(py=sys.executable)); path.chmod(0o755)
        return path

    def ran(self):
        path = self.bin / 'ran'
        rows = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
        path.unlink(missing_ok=True)
        return rows

    def go(self, agent='claude', opts=None, live=True, **task):
        t = {'id': 'bt_1', 'prompt': 'Do it', 'from_label': 'Board', 'from_device': 'web' if live else 'pc-1', 'agent': agent, 'background': True, **task}
        with task_live.watch(aihub.HERE, t):
            return tasks.execute(aihub.HERE, t, opts or {}, modelswitch)

    def shown(self):
        return ''.join(a.get('chunk', '') for op, a in self.calls if op == 'prompt_handoff_live')

    def test_the_board_sees_the_run_and_gets_the_same_answer(self):
        self.agent()
        self.assertEqual(self.go(), 'All done.\nNEED FOLDER /srv/data')
        for line in ('I look at the words first.', 'Reads words.py', 'Runs: python3 -m unittest -q'):
            self.assertIn(line, self.shown())
        for hidden in ('CONTENT OF', 'OLD TEXT', 'NEW TEXT', 'WRITTEN TEXT', 'SECOND LINE', '"type"'):
            self.assertNotIn(hidden, self.shown())
        log = (self.temp / 'tasks' / 'bt_1' / 'run.log').read_text(); self.assertIn('All done.', log); self.assertNotIn('"type"', log)
        first, second = self.ran(); self.assertEqual(first[1], ['--help'])
        self.assertEqual(second[1], ['--output-format', 'stream-json', '--verbose', '-p', tasks.RUN_PROMPT, '--permission-mode', 'acceptEdits'])
        self.assertEqual([a['meters'] for op, a in self.calls if op == 'usage_left_report'], [{'five_hour': {'left': 58.0, 'resets_at': 2000000000.0}}])
        self.go(); self.assertEqual(len(self.ran()), 1)   # its help is asked once for each version

    def test_who_runs_as_before(self):
        self.agent(help='-p, --print\n--output-format <format> (text, json)')
        self.assertEqual(self.go(), 'Plain answer'); self.assertNotIn('stream-json', str(self.ran()))
        self.agent(); os.utime(self.bin / 'claude', (1, 1))
        self.assertEqual(self.go(live=False), 'Plain answer'); self.assertEqual(len(self.ran()), 1)   # nobody can watch it
        (self.temp / 'switch.json').write_text(json.dumps({'agents': {'claude': {'headless': ['-p', '{prompt}', '--permission-mode', 'plan']}}}))
        self.assertEqual(self.go(), 'Plain answer'); self.assertEqual(self.ran(), [['claude', ['-p', tasks.RUN_PROMPT, '--permission-mode', 'plan']]])   # a person's own command

    def test_a_version_that_refuses_after_all_runs_once_more_and_is_remembered(self):
        self.agent(refuse="error: unknown option '--output-format'")
        self.assertEqual(self.go(), 'Plain answer'); self.assertEqual(['stream-json' in x[1] for x in self.ran()], [False, True, False])
        self.assertEqual(self.go(), 'Plain answer'); self.assertEqual(len(self.ran()), 1)
        s = agent_stream.Stream(); s.reader = agent_stream.ClaudeReader(); s.reader.line(json.dumps(says('x')))
        self.assertFalse(s.refused(1, "unknown option '--output-format'"))   # it was at work: never paid for twice

    def test_a_failed_run_and_a_stopped_one(self):
        self.agent(rows=[says('Working.'), result('Claude usage limit reached', is_error=True)], end=1)
        with self.assertRaisesRegex(RuntimeError, r'Every agent here is out of usage \(Claude Code\)'):
            self.go()
        self.assertIn('usage_limit_hit', [op for op, _ in self.calls])
        self.agent(rows=[says('I got as far as this.')], wait=30)
        with self.assertRaisesRegex(RuntimeError, 'stopped after 0.02 minutes: I got as far as this.'):
            self.go(opts={'minutes': 0.02})

    def test_move_to_review_hands_back_what_it_said_last(self):
        self.agent(rows=[says('First.'), uses('Read', file_path='a.py'), says('Half of it is done.')], wait=30)
        task = {'id': 'bt_w', 'from_device': 'web'}
        with task_live.watch(aihub.HERE, task) as live:
            threading.Timer(1.5, lambda: live.steers.append({'id': 's1', 'kind': 'wrap', 'text': ''})).start()
            stream = agent_stream.start(aihub.HERE, modelswitch, 'claude', modelswitch.registry()['claude'])
            code, out, err = task_live.run(lambda note, so_far: stream.dress([str(self.bin / 'claude'), '-p', 'x']), self.temp, 1, None, live, stream=stream)
        self.assertEqual(code, 0); self.assertTrue(out.startswith('Half of it is done.')); self.assertIn('stopped this run early', out); self.assertNotIn('First.', out)

    def test_the_option_goes_before_words_behind_a_double_dash(self):
        self.agent(); spec = modelswitch.registry()['claude']
        line = agent_stream.Stream().dress(answers_go_on.argv(modelswitch, spec, {'agent': 'claude', 'model': ''}, 'my words', 'sess-1'))
        self.assertEqual((line[1:4], line[-2:]), (['--output-format', 'stream-json', '--verbose'], ['--', 'my words']))

    def test_the_first_cause_comes_first_and_without_colours(self):
        ESC = chr(27)
        self.agent('opencode', err='x')
        (self.bin / 'opencode').write_text('#!' + sys.executable + '''
import sys
if 'vibe/glm-5.3' in sys.argv:
    sys.exit('Your plan is used up . resets 2027-01-01 00:00 UTC. Enable pay-as-you-go: billing_vibe_budget_exhausted 402')
sys.exit(chr(27) + '[0m> build ' + chr(27) + '[91m' + chr(27) + '[1mError: ' + chr(27) + '[0mMissing or malformed Authorization header')
''')
        (self.temp / 'switch.json').write_text(json.dumps({'chain': [{'agent': 'opencode', 'model': 'vibe/glm-5.3'}, {'agent': 'opencode', 'model': 'deeprelay/flash'}]}))
        now = datetime(2026, 12, 26, tzinfo=timezone.utc).timestamp()
        with patch.object(modelswitch, 'parse_reset', lambda text, at: modelswitch.client_part('switch_return').parse_reset(modelswitch.HERE, text, now)), self.assertRaises(RuntimeError) as e:
            self.go('opencode')
        said = str(e.exception); self.assertNotIn(ESC, said); self.assertNotIn('[91m', said)
        self.assertRegex(said, r'^OpenCode \(vibe/glm-5\.3\) is out of usage until Jan 1(, 2027)?, 00:00 UTC\. Then OpenCode \(deeprelay/flash\) had no key: > build Error: Missing or malformed Authorization header$')
        self.assertEqual([a['resets_at'] for op, a in self.calls if op == 'usage_limit_hit'], [datetime(2027, 1, 1, 0, 2, tzinfo=timezone.utc).timestamp()])

    def test_what_codex_wrote_down_about_its_plan(self):
        self.agent('codex', text='Did it.'); work = (self.temp / 'tasks' / 'bt_1').resolve()
        box = self.temp / 'codex' / 'sessions' / '2026' / '12' / '26'; box.mkdir(parents=True)
        at = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        row = lambda **r: json.dumps(dict(timestamp=at, type='event_msg', payload=dict(type='token_count', rate_limits=dict(primary=dict(used_percent=30.0, window_minutes=300, resets_at=2000000000),
                                          secondary=dict(used_percent=81, window_minutes=10080, resets_in_seconds=1000), **r))))
        path = box / 'rollout-2026-12-26T10-00-00-abcdefgh.jsonl'
        path.write_text(json.dumps({'type': 'session_meta', 'payload': {'id': 'abcdefgh', 'cwd': str(work)}}) + '\n' + row() + '\n' + row(limit_id='codex_other') + '\n')
        self.assertEqual(self.go('codex'), 'Did it.')
        [sent] = [a for op, a in self.calls if op == 'usage_left_report']
        self.assertEqual((sent['agent'], sent['meters']['five_hour'], sent['meters']['seven_day']['left']), ('codex', {'left': 70.0, 'resets_at': 2000000000.0}, 19.0))
        self.assertEqual(agent_stream.codex_left(work, dict(os.environ), time.time() + 60), {})   # not of this run
        path.write_text(json.dumps({'type': 'session_meta', 'payload': {'id': 'abcdefgh', 'cwd': str(work)}}) + '\n' + json.dumps(dict(timestamp=at, payload=dict(rate_limits=None))) + '\n')
        self.assertEqual(agent_stream.codex_left(work, dict(os.environ), time.time() - 60), {})   # an API key has no plan


class ResetTests(unittest.TestCase):
    def test_named_days(self):
        now = datetime(2026, 12, 26, 12, tzinfo=timezone.utc).timestamp(); at = lambda *a: datetime(*a, tzinfo=timezone.utc).timestamp() + 120
        read = lambda text: modelswitch.parse_reset(text, now)
        for text, want in (('used up . resets 2027-01-01 00:00 UTC. Enable', at(2027, 1, 1)), ('resets at 2027-01-01T06:30:00Z', at(2027, 1, 1, 6, 30)), ('resets 2027-01-01 02:00:00+02:00', at(2027, 1, 1)),
                           ('resets Jan 1, 2027 at 3:30pm (UTC)', at(2027, 1, 1, 15, 30)), ('resets Dec 30, 3pm (UTC)', at(2026, 12, 30, 15)), ('try again at Dec 28th, 2026 3:04 PM (UTC).', at(2026, 12, 28, 15, 4)),
                           ('resets January 2, 00:00 UTC', at(2027, 1, 2)), ('resets 5pm (UTC)', at(2026, 12, 26, 17)), ('resets 2026-01-01 00:00 UTC', None), ('resets Dec 26, 11am UTC', None),
                           ('resets marching 5', None), ('resets 2027-13-45', None), ('resets 2099-01-01', None)):
            self.assertEqual(read(text), want, text)
        for text in ('resets 2027-01-01', 'resets Jan 1, 2027'):   # no time, no zone: the start of that day here
            self.assertEqual(read(text), datetime(2027, 1, 1).timestamp() + 120, text)

    def test_why_a_run_failed(self):
        self.assertEqual(run_failure.failure([], 'A', 2, '', 'boom'), 'A ended with status 2: boom')
        text = run_failure.failure([('A', None)], 'B', 1, '', 'the build failed')
        self.assertEqual(text, 'A has nothing left. Then B ended with status 1: the build failed'); self.assertNotIn('out of usage', text)   # B's failure is a failure of the task


class EndedSigninTests(unittest.TestCase):
    REVOKED = 'ERROR: Your access token could not be refreshed because your refresh token was revoked. Please log out and sign in again.'

    def setUp(self):
        wp._over.clear(); self.addCleanup(wp._over.clear)
        self.calls = []

    def hub(self, answer=None):
        def api(op, **args):
            self.calls.append((op, args))
            if isinstance(answer, Exception):
                raise answer
            return answer if answer is not None else {'ended': True}
        return types.SimpleNamespace(api=api, log=lambda *a: None)

    def plan(self, **more):
        return types.SimpleNamespace(**dict(dict(engine='codex', kind='plan', source='hub', version=4), **more))

    def test_only_a_sign_in_that_is_over_is_told_and_only_the_hubs(self):
        self.assertTrue(wp.tell_ended(self.hub(), {'id': 'h1'}, self.plan(), 'x\n' + self.REVOKED, ''))
        self.assertEqual(self.calls, [('plan_signin_failed', dict(handoff_id='h1', engine='codex', version=4))])
        self.assertEqual(wp.ended_here(self.hub(), {}), {'codex'})   # the review of the same task does not try it again
        self.calls.clear()
        for plan, text in ((self.plan(source='local'), self.REVOKED), (self.plan(kind='api_key'), self.REVOKED), (self.plan(version=None), self.REVOKED), (self.plan(), "You've hit your usage limit"),
                           (self.plan(), 'unexpected status 401 Unauthorized'), (self.plan(), self.REVOKED + '\nline' * 8), (self.plan(engine='claude'), self.REVOKED)):
            self.assertFalse(wp.tell_ended(self.hub(), {'id': 'h1'}, plan, text, ''), text)
        self.assertEqual(self.calls, [])
        self.assertTrue(wp.tell_ended(self.hub(), {'id': 'h1'}, self.plan(engine='claude'), '', 'API Error: 401 OAuth token has expired. Please run /login'))
        self.assertFalse(wp.tell_ended(self.hub(RuntimeError('Unknown operation')), {'id': 'h1'}, self.plan(), self.REVOKED, ''))   # an older hub: as before

    def test_the_model_is_passed_over_until_there_is_a_new_sign_in(self):
        steps = dict(on='provider', chains={}, steps=['codex/default', ['claude/opus', 'claude/sonnet']])
        task = dict(id='t1', model='codex/default', environment=dict(fallback=steps, plan_ended=['codex', 'evil']))
        hub, tried = self.hub(), []

        def one(hub_, t, folder, opts, *extra):
            tried.append(t['model']); return f"OpenCode {t['model']} | source revision 1\nDone", 'patch', 1
        with patch.object(pw, '_run', one), patch.object(tasks, '_report', lambda *a, **k: None), patch.object(tasks, '_check_lease', lambda *a: None), patch.object(pw, '_out', {}), patch.object(pw, '_good', {}):
            answer = pw._run_falling_back(hub, task, Path('.'), {})[0]
            self.assertEqual(tried, ['claude/opus']); self.assertIn('codex/default (sign-in ended)', answer)
            tried.clear(); pw._run_falling_back(hub, dict(task, environment=dict(fallback=steps)), Path('.'), {}); self.assertEqual(tried, ['codex/default'])
            tried.clear(); pw._run_falling_back(hub, dict(task, environment=dict(fallback=dict(steps, steps=[]), plan_ended=['codex'])), Path('.'), {}); self.assertEqual(tried, ['codex/default'])   # nothing else: its own answer says what to do
            tried.clear()
            with patch.object(secrets_local, 'load', lambda hub: {'names': {'CODEX_AUTH_JSON': dict(source='stored', projects=['*'], agents=[])}}):   # this computer has one of its own
                pw._run_falling_back(hub, task, Path('.'), {}); self.assertEqual(tried, ['codex/default'])

    def test_what_a_task_with_no_other_model_says(self):
        hub = self.hub(dict(engine='codex', ended=True, name='CODEX_AUTH_JSON', version=4, missing=['CODEX_AUTH_JSON']))
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack, patch.object(secrets_local, 'load', lambda hub: {'names': {'OPENAI_API_KEY': dict(source='stored', projects=['*'], agents=[])}}):
            with self.assertRaisesRegex(wp.SignInEnded, 'Sign in again in Settings, Infrastructure'):   # and never on an API key instead
                wp.prepare(hub, dict(id='h1', model='codex/default', project='p'), tmp, stack)

    def test_the_containers_claude_shows_what_it_does_when_somebody_may_watch(self):
        w = types.SimpleNamespace(model='claude/opus', plan=types.SimpleNamespace(engine='claude'), stream=True, task={})
        line = wp.command(w)[0]; self.assertIn('*stream-json*) f="--output-format stream-json --verbose"', line); self.assertTrue(line.endswith(' $f'))
        w.stream = False; self.assertTrue(wp.command(w)[0].endswith('--dangerously-skip-permissions --output-format text'))
        if sys.platform == 'win32':
            return
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            for has in (True, False):
                Path(tmp, 'claude').write_text('#!/bin/sh\n[ "$1" = --help ] && { echo "' + ('stream-json' if has else 'text') + '"; exit 0; }\nprintf "%s|" "$@"\n'); Path(tmp, 'claude').chmod(0o755)
                w.stream = True; part = line[line.index('f="--output-format text"'):]
                out = subprocess.run(['sh', '-c', part, 'worker', 'my prompt', 'opus'], env={'PATH': tmp + ':/usr/bin:/bin'}, capture_output=True, text=True).stdout
                self.assertEqual(out, '-p|my prompt|--model|opus|--dangerously-skip-permissions|--output-format|' + ('stream-json|--verbose|' if has else 'text|'))


if __name__ == '__main__':
    unittest.main()
