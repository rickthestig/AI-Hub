"""Text runs on a computer (client aihub-1.96.0, aihubclient/text_runs.py): exactly the writer the task names, with every tool shut off, or a failure that
says why; a service on this computer only, a model it lists only. Programs are stand-ins that write down how they were called; the service is a real
one on the loopback address."""
import http.server
import json
import os
import shutil
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import agent_catalog, local_ai, task_live, tasks, text_runs as tr
from test_prompt_handoffs import Base

CLAUDE_HELP = '  --tools <tools...>  x\n  --strict-mcp-config  x\n  --setting-sources <s>\n  --no-session-persistence\n  --system-prompt <p>\n  --output-format <f>\n'
CODEX_HELP = '      --sandbox <MODE>\n      --skip-git-repo-check\n      --ephemeral\n      --ignore-user-config\n      --disable <FEATURE>\n      --json\n'
PROGRAM = r'''#!%(python)s
import json, os, sys, time
from pathlib import Path
here, args, name = Path(sys.argv[0]).parent, sys.argv[1:], Path(sys.argv[0]).name
if '--help' in args or args[:2] in (['features', 'list'], ['debug', 'agent']):
    f = here / (name + ('.features' if args[0] == 'features' else '.agent' if args[0] == 'debug' else '.help'))
    if not f.exists(): sys.exit(2)
    print(f.read_text()); sys.exit(0)
(here / (name + '.got')).write_text(json.dumps(dict(args=args, stdin=sys.stdin.read(), cwd=os.getcwd(), files=os.listdir('.'), env=dict(os.environ))))
text = (here / (name + '.says')).read_text(); code, _, text = text.partition('\n'); print(text, flush=True)
if code == 'wait': time.sleep(600)
sys.exit(int(code))
'''


class _Service(http.server.BaseHTTPRequestHandler):
    models, asked, reply, wait = [], [], None, 0

    def log_message(self, *a):
        pass

    def _send(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({'models': type(self).models} if self.path == '/api/tags' else {'data': [{'id': m['name']} for m in type(self).models]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        type(self).asked.append((self.path, body))
        time.sleep(type(self).wait)
        said = type(self).reply
        self._send({'message': {'role': 'assistant', 'content': said}} if self.path == '/api/chat' else {'choices': [{'message': {'content': said}}]})


def service(case, *models, reply='From the sources [1].', wait=0):
    """A model service on a free port of the loopback address, in the place of Ollama and vLLM."""
    kind = type('Service', (_Service,), dict(models=[m if isinstance(m, dict) else {'name': m} for m in models], asked=[], reply=reply, wait=wait))
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), kind)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    case.addCleanup(srv.server_close)
    case.addCleanup(srv.shutdown)
    case.stack.enter_context(patch.object(tr, 'SERVICES', dict.fromkeys(tr.SERVICES, srv.server_address[1])))
    return kind


@unittest.skipIf(sys.platform == 'win32', 'the stand-ins are scripts')
class TextRunTests(Base):
    def setUp(self):
        super().setUp()
        self.settings()
        self.box = self.temp / 'bin'
        self.box.mkdir()
        for name in ('claude', 'codex', 'opencode'):
            (self.box / name).write_text(PROGRAM % {'python': sys.executable})
            (self.box / name).chmod(0o755)
        self.says('claude', help=CLAUDE_HELP, says='0\n' + json.dumps({'result': 'It is seven [1].', 'is_error': False, 'usage': {'input_tokens': 5, 'output_tokens': 3}, 'modelUsage': {'m-1': {}}}))
        self.says('codex', help=CODEX_HELP, features='shell_tool   stable   false\nunified_exec  stable  false\nweb   stable  true\n',
                  says='0\n' + '\n'.join(json.dumps(e) for e in ({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Seven [2].'}},
                                                                   {'type': 'turn.completed', 'usage': {'input_tokens': 9, 'cached_input_tokens': 4, 'output_tokens': 2}})))
        self.says('opencode', agent=json.dumps({'name': tr.OPENCODE_AGENT, 'tools': {'bash': False, 'read': False}}), says='0\nSeven [3].')
        self.stack.enter_context(patch.object(modelswitch, 'agent_bin', lambda spec: str(self.box / spec['bin']) if (self.box / spec['bin']).exists() else None))
        self.stack.enter_context(patch.object(modelswitch, 'load_config', lambda: {'chain': [{'agent': 'claude', 'model': 'opus'}]}))
        self.stack.enter_context(patch.dict(os.environ, {'HTTP_PROXY': 'http://127.0.0.1:9', 'http_proxy': 'http://127.0.0.1:9', 'NO_PROXY': '', 'no_proxy': ''}))
        self.api = self.hub({'usage_tokens_report': {'saved': 1}, 'prompt_handoff_report': {}})

    def says(self, name, **files):
        for kind, text in files.items():
            (self.box / f'{name}.{kind}').write_text(text)

    def got(self, name):
        return json.loads((self.box / (name + '.got')).read_text())

    def run_it(self, agent, model='', prompt='What is it?', opts=None, **run):
        t = {'id': 'x1', 'from_device': 'web', 'background': True, 'prompt': prompt, 'text_run': dict(agent=agent, model=model, kind='answer', **run)}
        return tasks.execute(aihub, t, opts or {}, modelswitch)

    # ---- agents ----
    def test_claude_runs_with_no_tool_no_settings_and_no_session(self):
        self.assertEqual(self.run_it('claude', 'sonnet', prompt='The text\nof it'), 'It is seven [1].')
        g = self.got('claude')
        a = g['args']
        self.assertEqual(a[a.index('--tools') + 1], '')
        self.assertEqual(a[a.index('--setting-sources') + 1], '')
        self.assertLessEqual({'-p', '--strict-mcp-config', '--no-session-persistence'}, set(a))
        self.assertFalse({'--permission-mode', '--dangerously-skip-permissions', '--mcp-config', '--add-dir', '--allowedTools'} & set(a))
        self.assertEqual(a[a.index('--model') + 1], 'sonnet')
        self.assertEqual(g['stdin'], 'The text\nof it')
        self.assertNotIn('The text', ' '.join(a))
        self.assertEqual((g['files'], g['env']['AIHUB_UNATTENDED'], g['env']['ENABLE_CLAUDEAI_MCP_SERVERS']), ([], '1', 'false'))
        self.assertFalse(Path(g['cwd']).exists())   # the folder goes
        self.assertEqual(self.api.ops('usage_tokens_report')[0]['entries'], [dict(input=5, output=3, cache_read=0, cache_write=0, model='m-1', agent='claude', event='text-x1')])

    def test_codex_runs_without_its_shell_and_reads_the_text_from_standard_input(self):
        self.assertEqual(self.run_it('codex'), 'Seven [2].')
        g = self.got('codex')
        a = g['args']
        self.assertEqual((a[0], a[-1], a[a.index('--sandbox') + 1]), ('exec', '-', 'read-only'))
        self.assertEqual([a[i + 1] for i, x in enumerate(a) if x == '--disable'], ['shell_tool', 'unified_exec'])
        self.assertLessEqual({'--ignore-user-config', '--ephemeral', 'web_search=disabled'}, set(a))
        self.assertEqual(g['stdin'], 'What is it?')
        self.assertEqual(self.api.ops('usage_tokens_report')[0]['entries'][0]['input'], 5)
        self.assertNotIn('-m', a)

    def test_opencode_runs_as_an_agent_whose_every_tool_is_denied(self):
        self.assertEqual(self.run_it('opencode', 'ollama/small'), 'Seven [3].')
        g = self.got('opencode')
        conf = json.loads(g['env']['OPENCODE_CONFIG_CONTENT'])
        self.assertEqual(g['args'][:5], ['run', '--agent', tr.OPENCODE_AGENT, '-m', 'ollama/small'])
        self.assertNotIn('--auto', g['args'])
        self.assertEqual(conf['agent'][tr.OPENCODE_AGENT]['permission'], {'*': 'deny'})
        self.assertEqual((conf['permission'], conf['small_model'], conf['share']), ({'*': 'deny'}, 'ollama/small', 'disabled'))

    def test_a_program_whose_tools_cannot_be_shut_off_is_not_offered_and_not_run(self):
        self.says('claude', help=CLAUDE_HELP.replace('--tools', '--allowed-tools'))
        self.says('codex', features='shell_tool   stable   true\n')
        self.says('opencode', agent=json.dumps({'tools': {'bash': True}}))
        for agent in tr.AGENTS:
            with self.assertRaisesRegex(RuntimeError, 'tools shut off'):
                self.run_it(agent, 'm')
            self.assertFalse((self.box / (agent + '.got')).exists())
            self.assertFalse(tr.can(modelswitch, agent, modelswitch.AGENTS[agent], {}))
        self.says('codex', features='shell_tool stable false\n', help=CODEX_HELP.replace('--ignore-user-config', ''))
        self.assertIn('update it', tr.cannot('codex', str(self.box / 'codex')))   # the person's own MCP servers would start
        (self.box / 'opencode.agent').write_text('no such command')
        self.assertIn('update it', tr.cannot('opencode', str(self.box / 'opencode')))
        with self.assertRaisesRegex(RuntimeError, 'cannot be run here'):
            self.run_it('agy')
        with self.assertRaisesRegex(RuntimeError, 'cannot be run here'):
            self.run_it('')

    def test_never_another_writer_than_the_one_named(self):
        (self.box / 'codex').unlink()
        with self.assertRaisesRegex(RuntimeError, 'Codex: it is not installed here'):
            self.run_it('codex')
        self.assertFalse((self.box / 'claude.got').exists())   # the chain's first is not asked instead
        self.says('claude', says='1\n' + json.dumps({'is_error': True, 'result': 'You have hit your usage limit'}))
        with patch.object(tasks, '_limit_hit') as limit, self.assertRaisesRegex(RuntimeError, 'Claude Code is out of usage there'):
            self.run_it('claude')
        self.assertEqual(limit.call_args.args[1], 'claude')

    def test_an_agent_that_says_nothing_or_fails(self):
        for said, want in (('0\nnot json', 'gave no answer'), ('0\n' + json.dumps({'result': '  '}), 'gave no answer'), ('0\n' + json.dumps({'is_error': True, 'result': 'Not logged in'}), 'Claude Code: Not logged in'),
                           ('3\noops', 'ended with status 3: oops')):
            self.says('claude', says=said)
            with self.assertRaisesRegex(RuntimeError, want):
                self.run_it('claude')
        self.says('claude', says='0\n' + json.dumps({'result': 'x' * 20000}))
        self.assertEqual(len(self.run_it('claude')), tr.MOST)
        with self.assertRaisesRegex(RuntimeError, 'no text to read'):
            self.run_it('claude', prompt=' ')

    def test_the_computer_can_say_no(self):
        with self.assertRaisesRegex(RuntimeError, 'says no'):
            self.run_it('claude', opts={'text': 'off'})
        self.assertFalse((self.box / 'claude.got').exists())
        self.assertFalse(tr.can(modelswitch, 'claude', modelswitch.AGENTS['claude'], {'text': 'off'}))

    def test_what_the_hub_is_told_about_the_agents(self):
        spec = dict(modelswitch.AGENTS['claude'])
        with patch.object(modelswitch, 'detect', lambda conf: [('claude', spec, ''), ('agy', dict(modelswitch.AGENTS['agy']), '')]), patch.object(modelswitch, 'list_models', lambda s: ['opus']):
            got = agent_catalog.agent_catalog(aihub)
            self.assertEqual((got['claude'].get('text'), 'text' in got['agy']), (True, False))
            self.settings(text='off')
            self.assertNotIn('text', agent_catalog.agent_catalog(aihub)['claude'])

    def test_a_program_that_does_not_answer_is_asked_again_soon_and_not_called_unable(self):
        """A computer that just started: asking a program about itself takes too long. That is no reason to say for an hour that nothing here can write."""
        spec, real, slow, now = dict(modelswitch.AGENTS['claude']), tr.subprocess.run, [True], [1e9]
        say = lambda *a, **k: (_ for _ in ()).throw(tr.subprocess.TimeoutExpired('claude', 25)) if slow[0] else real(*a, **k)
        told = lambda: [c['agents'].get('claude', {}).get('text') for c in self.api.ops('agent_models_report')]
        self.api = self.hub({'agent_models_report': {}})
        with patch.object(modelswitch, 'detect', lambda conf: [('claude', spec, '')]), patch.object(modelswitch, 'list_models', lambda s: ['opus']), patch.object(tr.subprocess, 'run', say), \
                patch.object(agent_catalog.time, 'time', lambda: now[0]):
            with self.assertRaisesRegex(RuntimeError, 'did not answer'):
                self.run_it('claude')
            aihub.report_agent_models()
            self.assertEqual(told(), [None])
            slow[0] = False
            now[0] += 600
            aihub.report_agent_models()
            self.assertEqual(told(), [None, True])   # at the next check-in
            slow[0] = True
            now[0] += 90000
            aihub.report_agent_models()
            self.assertEqual(told()[2:], [True])   # what it could the last time stands
            slow[0] = False
            now[0] += 600
            aihub.report_agent_models()
            now[0] += 600
            with patch.object(aihub, 'agent_catalog', side_effect=AssertionError('once an hour again')):
                aihub.report_agent_models()
            slow[0] = True
            now[0] += 4000
            for _ in range(4):
                aihub.report_agent_models()
                now[0] += 600
            with patch.object(aihub, 'agent_catalog', side_effect=AssertionError('and not for ever')):
                aihub.report_agent_models()

    def test_a_text_without_its_writer_is_not_done_with_tools(self):
        """A hub put back to a version that knows no text runs hands one out as an ordinary task."""
        with patch.object(modelswitch, 'load_config', side_effect=AssertionError('no agent')), self.assertRaisesRegex(RuntimeError, 'no tools'):
            tasks.execute(aihub, {'id': 'x1', 'from_device': 'web', 'background': True, 'prompt': tr.LINE + '\n\nWhat is it?'}, {}, modelswitch)

    def test_an_agent_that_lists_what_waits_here_is_not_shown_its_words(self):
        import contextlib
        import io
        from aihubclient import switch_handoffs, task_cli
        t = {'id': 'x1', 'status': 'pending', 'prompt': 'PRIVATE WORDS', 'text_run': True, 'from_label': 'Web portal', 'to_label': 'desk'}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            task_cli._print_task(t, whole=True)
        self.assertNotIn('PRIVATE', out.getvalue())
        self.assertIn('no tools', out.getvalue())
        self.assertEqual(switch_handoffs.tasks_waiting_note(types.SimpleNamespace(hub=lambda op, **a: {'waiting': [t], 'nearby': []})), '')

    def test_stop_ends_the_run_and_a_note_does_not(self):
        self.says('claude', says='wait\n')
        self.settings()
        live = task_live.Live(aihub, 'x1')
        live.off = True
        live.steers = [{'id': 's0', 'kind': 'nudge', 'text': 'more'}]
        with patch.object(task_live, 'current', lambda id: live):
            threading.Timer(1.0, lambda: live.steers.append({'id': 's1', 'kind': 'takeover'})).start()
            began = time.monotonic()
            with self.assertRaises(task_live.TakenOver):
                self.run_it('claude')
        self.assertLess(time.monotonic() - began, 20)
        self.assertEqual([(d['id'], d['result']) for d in live.done], [('s0', 'failed'), ('s1', 'taken_over')])
        with patch.object(tr, 'MINUTES', 0.01), self.assertRaisesRegex(RuntimeError, 'stopped after 0.01 minutes'):
            self.run_it('claude')

    # ---- a service on this computer ----
    def test_a_listed_model_of_a_service_here_answers(self):
        s = service(self, 'llama3.1:8b', reply='<think>\nhm\n</think>\nSeven [1].')
        self.assertEqual(self.run_it('ollama', 'llama3.1:8b', prompt='y' * 18000, limits={'keep_alive_minutes': 3}), 'Seven [1].')   # and the proxy in the environment was not asked
        path, body = s.asked[0]
        self.assertEqual((path, body['stream'], body['keep_alive'], body['messages'][1]['content']), ('/api/chat', False, '3m', 'y' * 18000))
        self.assertGreaterEqual(body['options']['num_ctx'], 6000 + tr.WORDS)
        self.assertNotIn('tools', body)
        self.assertEqual(self.run_it('vllm', 'llama3.1:8b', shape='json'), 'Seven [1].')
        self.assertEqual(s.asked[1][0], '/v1/chat/completions')
        self.run_it('ollama', 'llama3.1:8b', shape='json')
        self.assertEqual(s.asked[2][1]['format'], 'json')
        self.assertNotIn('seed', s.asked[0][1]['options'])

    def test_an_experiments_temperature_and_seed_reach_the_model_and_nothing_else_of_it(self):
        s = service(self, 'llama3.1:8b', reply='4')
        extra = {'tune': {'temperature': 0.2, 'seed': 7, 'num_predict': 9, 'top_p': 'x'}}
        self.run_it('ollama', 'llama3.1:8b', extra=extra)
        self.run_it('vllm', 'llama3.1:8b', extra=extra)
        a, b = s.asked[0][1]['options'], s.asked[1][1]
        self.assertEqual((a['temperature'], a['seed'], a['num_predict'], 'top_p' in a), (0.2, 7, tr.WORDS, False))
        self.assertEqual((b['temperature'], b['seed'], b['max_tokens']), (0.2, 7, tr.WORDS))
        self.run_it('ollama', 'llama3.1:8b', extra={'tune': {'temperature': True, 'seed': -1}})
        self.assertNotIn('temperature', s.asked[2][1]['options'])

    def test_a_model_that_is_not_listed_or_not_here_is_refused(self):
        s = service(self, 'llama3.1:8b', {'name': 'big', 'remote_host': 'https://ollama.com'}, 'gpt-oss:120b-cloud')
        for model, want in (('llama3.1', 'does not list'), ('', 'does not list'), ('big', 'cloud service'), ('gpt-oss:120b-cloud', 'cloud service')):
            with self.assertRaisesRegex(RuntimeError, want):
                self.run_it('ollama', model)
        with self.assertRaisesRegex(RuntimeError, 'not now'):
            self.run_it('ollama', 'llama3.1:8b', limits={'paused': True})
        self.assertEqual(s.asked, [])
        with patch.object(tr, 'SERVICES', dict(tr.SERVICES, ollama=9)), self.assertRaisesRegex(RuntimeError, 'does not answer'):
            self.run_it('ollama', 'llama3.1:8b')

    def test_stop_while_a_service_writes(self):
        service(self, 'm', wait=4)
        live = task_live.Live(aihub, 'x1')
        live.off = True
        live.steers = [{'id': 's1', 'kind': 'takeover'}]
        with patch.object(task_live, 'current', lambda id: live), self.assertRaises(task_live.TakenOver):
            self.run_it('ollama', 'm')

    def test_a_kind_may_put_the_text_together_here(self):
        s = service(self, 'm')
        with patch.dict(tr.FILL, answer=lambda hub, t, run: t['prompt'] + ' and ' + run['extra']['session']):
            self.run_it('ollama', 'm', prompt='Look at', extra={'session': 's9'})
        self.assertEqual(s.asked[0][1]['messages'][1]['content'], 'Look at and s9')

    def test_the_whole_way_through_the_receiver(self):
        service(self, 'm')
        t = {'id': 'x1', 'status': 'pending', 'from_device': 'web', 'from_label': 'Web portal', 'background': True, 'project': '', 'prompt': 'What?', 'text_run': {'agent': 'ollama', 'model': 'm', 'kind': 'answer'}}
        api = self.hub({'prompt_handoff_get': t, 'prompt_handoff_claim': dict(t, status='claimed'), 'prompt_handoff_reply': {}, 'prompt_handoff_report': {}, 'prompt_handoff_live': {'steers': []}})
        self.assertTrue(tasks.run(aihub, 'x1'))
        self.assertEqual([(r['reply'], r.get('failed', False)) for r in api.ops('prompt_handoff_reply')], [('From the sources [1].', False)])
        self.assertFalse((self.temp / 'tasks').exists())   # nothing of it stays here
        self.assertNotIn('What?', ''.join(p.read_text(errors='replace') for p in self.temp.rglob('*') if p.is_file() and p.parent != self.box))


if __name__ == '__main__':
    unittest.main()
