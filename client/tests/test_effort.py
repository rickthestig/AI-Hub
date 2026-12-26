"""aihub-1.98.0 (hub 1.268.0): how hard an agent thinks (aihubclient/effort.py): the command line of each agent and version, what an agent can do by its own help,
a step the model does not have, and an agent that says no: one more run without it, once. The agents are scripts that print what they were started with; no real
one is asked and nothing leaves this machine."""
import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import effort, project_worker as pw, task_live, tasks, worker_plans

HELP = {'claude': '''
  --debug-file <path>                   Write debug logs, max size 5 MB
  --effort <level>                      Effort level for the current session
                                        (low, medium, high, xhigh, max)
  --environment <environment_id>        Create a new session, low latency
''', 'codex': '''
  -c, --config <key=value>
          Override a configuration value
''', 'opencode': '''
  -m, --model    model to use in the format of provider/model
      --variant  model variant (provider-specific reasoning effort, e.g., high, max, minimal)
'''}
MODELS = '''opencode/plain-1
{
  "id": "plain-1",
  "variants": {}
}
openai/gpt-5.5
{
  "id": "gpt-5.5",
  "nested": {"a/b": "}"},
  "variants": {"none": {}, "low": {"reasoningEffort": "low"}, "medium": {}, "high": {}, "xhigh": {}}
}
anthropic/opus-5
{
  "id": "opus-5",
  "variants": {"high": {}, "max": {}, "low": {"disabled": true}}
}
'''
AGENT = '''#!{py}
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__)); me = os.path.basename(__file__); a = sys.argv[1:]
c = json.load(open(os.path.join(here, me + '.json')))
if '--help' in a: print(c['help']); sys.exit(0)
if 'models' in a: print(c.get('models', '')); sys.exit(0)
with open(os.path.join(here, 'ran'), 'a') as f: f.write(json.dumps([me, a, os.environ.get('CLAUDE_CODE_EFFORT_LEVEL')]) + '\\n')
for flag, text in c.get('no', {{}}).items():
    if any(flag in x for x in a): sys.stderr.write(text + '\\n'); sys.exit(c.get('code', 2))
sys.stderr.write(c.get('warn', '')); print('Did it.'); sys.exit(c.get('end', 0))
'''


@unittest.skipIf(sys.platform == 'win32', 'the stand-in agents are scripts')
class Base(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp()).resolve()
        self.bin = self.temp / 'bin'
        self.bin.mkdir()
        stack = contextlib.ExitStack(); self.addCleanup(stack.close); self.stack = stack
        stack.enter_context(patch.object(aihub, 'CONFIG', self.temp / 'config.json'))
        stack.enter_context(patch.object(aihub, 'AGENT_CONFIG', self.temp / 'agent.json'))
        stack.enter_context(patch.object(modelswitch, 'SWITCH_CONFIG', self.temp / 'switch.json'))
        stack.enter_context(patch.object(modelswitch, 'STATE_DIR', self.temp / 'state'))
        stack.enter_context(patch.dict(os.environ, {'PATH': str(self.bin), 'HOME': str(self.temp), 'CLAUDE_CODE_EFFORT_LEVEL': 'max'}))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO())); stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.calls = []
        def api(op, _retries=True, _timeout=60, **args):
            self.calls.append((op, args))
            return {}
        stack.enter_context(patch.object(aihub, 'api', api))

    def agent(self, name, **more):
        path = self.bin / name
        (self.bin / (name + '.json')).write_text(json.dumps({'help': HELP[name], **({'models': MODELS} if name == 'opencode' else {}), **more}))
        path.write_text(AGENT.format(py=sys.executable))
        path.chmod(0o755)
        return path

    def run_task(self, agent, step=None, model='', **task):
        t = {'id': 'bt_1', 'prompt': 'Do it', 'from_label': 'Board', 'agent': agent, 'model': model, 'background': True, **({'effort': step} if step else {}), **task}
        return tasks.execute(aihub.HERE, t, {}, modelswitch)

    def ran(self):
        path = self.bin / 'ran'
        rows = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
        path.unlink(missing_ok=True)
        return rows

    def said(self):
        out = [(a['agent'], a['state'], a['used']) for op, a in self.calls if op == 'thinking_report']
        self.calls.clear()
        return out


class CommandTests(Base):
    def test_without_a_step_every_command_is_what_it_was(self):
        for name in HELP:
            self.agent(name)
        for name, argv in (('claude', ['-p', tasks.RUN_PROMPT, '--permission-mode', 'acceptEdits']), ('codex', ['exec', '--sandbox', 'workspace-write', '--skip-git-repo-check', tasks.RUN_PROMPT]),
                           ('opencode', ['run', '--auto', tasks.RUN_PROMPT])):
            for wrong in (None, 'xhigh', 3, ''):   # no step, or none this client knows
                self.assertTrue(self.run_task(name, wrong).startswith('Did it.'))
                self.assertEqual(self.ran(), [[name, argv, 'max']])
        self.assertEqual(self.said(), [])
        self.assertFalse((self.temp / 'thinking.json').exists())

    def test_each_agent_is_told_in_its_own_words(self):
        for name in HELP:
            self.agent(name)
        (self.temp / 'switch.json').write_text(json.dumps({'agents': {'claude': {'models': ['opus', 'haiku', 'claude-haiku-4-5', 'claude-haiku-5', 'claude-sonnet-4-20250514', 'claude-sonnet-4-6']}}}))
        cases = [('claude', 'opus', 'low', ['--model', 'opus', '--effort', 'low', '-p'], 'low'), ('claude', 'opus', 'highest', ['--model', 'opus', '--effort', 'xhigh', '-p'], 'highest'),
                 ('claude', '', 'medium', ['--effort', 'medium', '-p'], 'medium'), ('claude', 'claude-haiku-5', 'high', ['--model', 'claude-haiku-5', '--effort', 'high', '-p'], 'high'),
                 ('claude', 'claude-haiku-4-5', 'high', ['--model', 'claude-haiku-4-5', '-p'], ''), ('claude', 'haiku', 'high', ['--model', 'haiku', '--effort', 'high', '-p'], 'high'), ('claude', 'claude-sonnet-4-20250514', 'low', ['--model', 'claude-sonnet-4-20250514', '-p'], ''), ('claude', 'claude-sonnet-4-6', 'low', ['--model', 'claude-sonnet-4-6', '--effort', 'low', '-p'], 'low'),
                 ('codex', 'gpt-5.5', 'high', ['exec', '-m', 'gpt-5.5', '-c', 'model_reasoning_effort=high', '--sandbox'], 'high'), ('codex', '', 'highest', ['exec', '-c', 'model_reasoning_effort=xhigh', '--sandbox'], 'highest'),
                 ('opencode', 'openai/gpt-5.5', 'highest', ['run', '-m', 'openai/gpt-5.5', '--variant', 'xhigh', '--auto'], 'highest'), ('opencode', 'anthropic/opus-5', 'highest', ['run', '-m', 'anthropic/opus-5', '--variant', 'max', '--auto'], 'highest'),
                 ('opencode', 'anthropic/opus-5', 'medium', ['run', '-m', 'anthropic/opus-5', '--auto'], ''),   # nothing at or below: never a higher one
                 ('opencode', 'opencode/plain-1', 'high', ['run', '-m', 'opencode/plain-1', '--auto'], ''), ('opencode', '', 'high', ['run', '--auto'], '')]
        for name, model, step, argv, used in cases:
            with self.subTest(agent=name, model=model, step=step):
                self.run_task(name, step, model)
                [(who, got, env)] = self.ran()
                self.assertEqual((who, got[:len(argv)]), (name, argv))
                self.assertEqual(env, None if used and name == 'claude' else 'max')   # it would win over the option
                self.assertEqual(self.said(), [(name, 'ran' if used else 'none', used)])

    def test_an_older_version_goes_as_it_is_set_and_a_newer_one_is_seen(self):
        self.agent('claude', help='  --model <model>')
        self.assertFalse(effort.can(aihub.HERE, modelswitch, 'claude', modelswitch.registry()['claude']))
        self.run_task('claude', 'high'); self.assertNotIn('--effort', self.ran()[0][1]); self.assertEqual(self.said(), [('claude', 'none', '')])
        path = self.agent('claude', help='  --effort <level>  Effort (low, medium, high, max)\n  --x'); os.utime(path, (1, 1))
        self.run_task('claude', 'highest'); self.assertIn('--effort high', ' '.join(self.ran()[0][1])); self.assertEqual(self.said(), [('claude', 'ran', 'high')])   # it has no xhigh, and max is more than was asked

    def test_a_command_that_says_so_itself_is_left_alone(self):
        self.agent('codex')
        (self.temp / 'switch.json').write_text(json.dumps({'agents': {'codex': {'headless': ['exec', '-c', 'model_reasoning_effort=low', '{prompt}']}}}))
        self.assertFalse(effort.can(aihub.HERE, modelswitch, 'codex', modelswitch.registry(modelswitch.load_config())['codex']))
        self.run_task('codex', 'high'); self.assertEqual(self.ran()[0][1][:4], ['exec', '-c', 'model_reasoning_effort=low', tasks.RUN_PROMPT]); self.assertEqual(self.said(), [('codex', 'own', '')])

    def test_the_catalog_says_which_agents_can_and_asks_each_version_once(self):
        for name in HELP:
            self.agent(name, **({'help': 'nothing of it'} if name == 'opencode' else {}))
        with patch.object(aihub, 'agent_config', lambda: {}):
            got = aihub.agent_catalog()
            self.assertEqual({k: v.get('thinks') for k, v in got.items() if k in HELP}, {'claude': True, 'codex': True, 'opencode': None})
            with patch.object(effort, '_ask', side_effect=AssertionError('it is known')):
                self.assertTrue(aihub.agent_catalog()['claude']['thinks'])

    def test_a_program_that_gives_no_answer_is_not_offered_and_asked_again(self):
        self.agent('claude'); spec = modelswitch.registry()['claude']
        with patch.object(effort, '_ask', return_value=None):
            self.assertFalse(effort.can(aihub.HERE, modelswitch, 'claude', spec))
        self.assertTrue(effort.can(aihub.HERE, modelswitch, 'claude', spec))
        with patch.object(effort, 'KEEP', -1), patch.object(effort, '_ask', return_value=None):   # a week later, on a busy computer: what it said the last time stands
            self.assertTrue(effort.can(aihub.HERE, modelswitch, 'claude', spec))

    def test_opencodes_models_are_looked_at_again_after_a_day(self):
        path = self.agent('opencode'); spec = modelswitch.registry()['opencode']; self.assertTrue(effort.can(aihub.HERE, modelswitch, 'opencode', spec))
        (self.bin / 'opencode.json').write_text(json.dumps({'help': HELP['opencode'], 'models': 'x/y\n{"variants": {"high": {}}}\n'}))
        self.run_task('opencode', 'high', 'x/y'); self.assertNotIn('--variant', self.ran()[0][1])
        with patch.object(effort, 'MODELS_KEEP', -1):
            self.run_task('opencode', 'high', 'x/y'); self.assertIn('--variant', self.ran()[0][1])
        self.assertTrue(path.exists())


class RefusalTests(Base):
    def test_an_agent_that_does_not_know_the_option_runs_once_more_without_it(self):
        self.agent('codex', no={'model_reasoning_effort': 'error: unknown configuration key `model_reasoning_effort`'})
        spec = modelswitch.registry()['codex']; self.assertTrue(effort.can(aihub.HERE, modelswitch, 'codex', spec))
        self.assertTrue(self.run_task('codex', 'high').startswith('Did it.'))
        first, second = self.ran(); self.assertIn('model_reasoning_effort=high', first[1]); self.assertNotIn('-c', second[1]); self.assertEqual(self.said(), [('codex', 'ran', 'high'), ('codex', 'refused', '')])
        self.assertFalse(effort.can(aihub.HERE, modelswitch, 'codex', spec))   # not offered for this version any more
        self.run_task('codex', 'low'); self.assertEqual(len(self.ran()), 1); self.assertEqual(self.said(), [('codex', 'none', '')])
        os.utime(self.bin / 'codex', (1, 1)); self.assertTrue(effort.can(aihub.HERE, modelswitch, 'codex', spec))   # another version

    def test_a_step_one_model_does_not_have_is_left_out_for_that_model_only(self):
        self.agent('codex', no={'effort=xhigh': '{"error":{"message":"Unsupported value: \'xhigh\' is not supported with the \'gpt-5-mini\' model.","param":"reasoning.effort"}}'}, code=1)
        self.run_task('codex', 'highest', 'gpt-5-mini'); self.assertEqual(len(self.ran()), 2); self.assertEqual(self.said(), [('codex', 'ran', 'highest'), ('codex', 'refused_step', '')])
        self.run_task('codex', 'highest', 'gpt-5-mini'); [(_, argv, _)] = self.ran(); self.assertIn('model_reasoning_effort=high', argv); self.assertEqual(self.said(), [('codex', 'ran', 'high')])
        self.assertTrue(effort.can(aihub.HERE, modelswitch, 'codex', modelswitch.registry()['codex']))

    def test_the_second_run_is_the_last_one_and_its_failure_is_the_tasks(self):
        self.agent('claude', no={'-p': "error: unknown option '--effort'"}, code=1)
        with self.assertRaisesRegex(RuntimeError, 'ended with status 1'):
            self.run_task('claude', 'high')
        self.assertEqual([('--effort' in x[1]) for x in self.ran()], [True, False])

    def test_an_ordinary_failure_is_not_a_refusal(self):
        for text in ('The build failed: unknown option -Wfoo', 'It took a lot of effort, and then the disk was full', 'invalid argument'):
            self.agent('claude', no={'-p': text}, code=1)
            with self.assertRaises(RuntimeError):
                self.run_task('claude', 'high')
            self.assertEqual(len(self.ran()), 1, text)
        self.assertEqual(effort.said_no('claude', 'high', 1, '', "error: unknown option '--effort'", effort.QUICK + 1), '')   # it was at work
        for line in ('best-effort locking is not supported on this filesystem', 'Best effort: invalid value', 'warning: unsupported setting, best-effort only'):
            self.assertEqual(effort.said_no('claude', 'high', 1, '', line, 1), '', line)
        self.assertEqual(effort.said_no('claude', 'high', 1, '', "best-effort run: invalid value 'high' for '--effort'", 1), 'refused_step')
        self.assertEqual(effort.said_no('claude', 'high', 'stopped after 30 minutes', '', "error: unknown option '--effort'", 1), '')
        for line, why in (("error: unexpected argument '--variant' found", 'refused'), ('Error loading config.toml: unknown variant `xhigh`, expected one of `low`, `high`', 'refused_step')):
            agent = 'opencode' if 'variant\'' in line else 'codex'; self.assertEqual(effort.said_no(agent, 'xhigh', 1, '', line, 1), why, line)

    def test_a_step_claude_passes_over_with_a_warning_is_not_said_to_have_run(self):
        self.agent('claude', warn="Warning: Unknown --effort value 'high' " + chr(0x2014) + ' ignoring it and using the default effort. Valid values: low.\n')
        self.run_task('claude', 'high'); self.assertEqual(len(self.ran()), 1); self.assertEqual(self.said(), [('claude', 'ran', 'high'), ('claude', 'none', '')])
        self.run_task('claude', 'high'); self.assertIn('medium', self.ran()[0][1])

    def test_a_hub_that_does_not_answer_or_know_the_call_is_not_in_the_way(self):
        self.agent('claude')
        def api(op, **kw):
            raise RuntimeError('Unknown operation: ' + op)
        with patch.object(aihub, 'api', api):
            self.assertTrue(self.run_task('claude', 'high').startswith('Did it.'))
        with patch.object(effort, '_load', side_effect=OSError('broken')):
            self.assertTrue(self.run_task('claude', 'high').startswith('Did it.'))

    def test_watched_from_the_portal_a_run_told_no_starts_once_more_and_a_stopped_one_does_not(self):
        self.agent('claude', no={'--effort': "error: unknown option '--effort'"}, code=1)
        live = task_live.Live(aihub.HERE, 'bt_1')
        with patch.object(task_live, 'current', lambda id: live):
            self.assertTrue(self.run_task('claude', 'high').startswith('Did it.')); self.assertEqual(len(self.ran()), 2)
            self.assertIn('Did it.', live.text)
            os.utime(self.bin / 'claude', (1, 1)); live.wrapped = True   # Move to review stopped it: nothing starts again
            with contextlib.suppress(RuntimeError):
                self.run_task('claude', 'high')
            self.assertEqual(len(self.ran()), 1)


class DockerTests(Base):
    def worker(self, model, review=None, **task):
        w = types.SimpleNamespace(hub=aihub.HERE, model=model, session='s' * 40, review=review, folder=self.temp, out=self.temp, allow=[], limit=5, checkpoint=None, key_values=[], opts={},
                                  task={'id': 'bt_1', **task}, plan=types.SimpleNamespace(engine=model.split('/')[0]) if model.startswith(('claude/', 'codex/')) else None)
        w.went = []
        def run(args, left):
            w.went.append(args[args.index('-c') + 1])
            return w.answers.pop(0)
        w.run, w.run_live, w.answers = run, None, [(0, 'Done.', '')]
        self.stack.enter_context(patch.object(pw, '_start', lambda w: 600)); self.stack.enter_context(patch.object(pw, '_monitor', lambda *a: contextlib.nullcontext()))
        return w

    def test_claude_code_and_codex_in_the_image_are_told_and_the_rest_is_not(self):
        w = self.worker('claude/opus', effort='highest'); pw._work(w); self.assertIn('claude -p "$1" --model "$2" --effort xhigh --dangerously-skip-permissions', w.went[0]); self.assertEqual(self.said(), [('claude', 'ran', 'highest')])
        w = self.worker('codex/default', effort='low'); pw._work(w); self.assertIn('--dangerously-bypass-approvals-and-sandbox -c model_reasoning_effort=low "$1"', w.went[0]); self.assertEqual(self.said(), [('codex', 'ran', 'low')])
        w = self.worker('codex/default'); pw._work(w); self.assertNotIn('effort', w.went[0]); self.assertEqual(self.said(), [])
        w = self.worker('claude/opus', review=(1, 'diff'), effort='low'); pw._work(w); self.assertNotIn('effort', w.went[0]); self.assertEqual(self.said(), [])   # the review of its own work
        w = self.worker('deeprelay/x', effort='high'); pw._work(w); self.assertNotIn('--variant', w.went[0]); self.assertEqual(self.said(), [('opencode', 'none', '')])
        self.assertTrue(all(a.get('docker') for op, a in self.calls))

    def test_an_image_whose_agent_says_no_runs_once_more_and_is_not_told_again(self):
        w = self.worker('claude/opus', effort='high'); w.answers = [(1, '', "error: unknown option '--effort'"), (0, 'Done.', '')]
        self.assertEqual(pw._work(w)[0], 'Done.'); self.assertEqual(['--effort' in x for x in w.went], [True, False]); self.assertEqual(self.said(), [('claude', 'ran', 'high'), ('claude', 'refused', '')])
        w = self.worker('claude/opus', effort='high'); pw._work(w); self.assertNotIn('--effort', w.went[0]); self.assertEqual(self.said(), [('claude', 'none', '')])

    def test_only_words_of_the_table_get_into_the_shell_command(self):
        for step in ('high; rm -rf /', '$(id)', ['high']):
            w = self.worker('codex/default', effort=step); pw._work(w); self.assertNotIn('effort', w.went[0])


if __name__ == '__main__':
    unittest.main()
