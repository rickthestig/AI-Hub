"""aihub-1.97.0 (hub 1.257.0): what a run uses, while it runs (aihubclient/run_cost.py), and stopping it at its task's price. The transcripts look like the
real ones; the agents are small programs that write them as Claude Code and Codex do; the hub is a stand-in. No network and no Docker."""
import json
import os
import re
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import project_worker as pw, run_cost, task_live, tasks, worker_plans
from test_prompt_handoffs import Base
from test_review_wrap import Hub as ReviewHub, _press
from test_token_backfill import BackfillBase, claude_msg, codex_count

SID = '11111111-2222-4333-8444-555555555555'
AGENT = r'''#!%(python)s
"""Works for as long as it is told, and writes down each answer with its tokens, as the agent it stands in for does."""
import json, os, re, sys, time, uuid
from pathlib import Path
name, args, cwd = Path(sys.argv[0]).name, sys.argv[1:], os.getcwd()
home = Path(os.environ['FAKE_HOME']); said = Path('TASK.md').read_text().split('---', 2)[1].strip()
with (home / 'argv.log').open('a') as f: f.write(json.dumps([name, *args]) + '\n')
def take(flag): return args[args.index(flag) + 1] if flag in args else ''
now = lambda: time.strftime('%%Y-%%m-%%dT%%H:%%M:%%S.000Z', time.gmtime())
if name == 'claude':
    box = home / '.claude' / 'projects' / re.sub(r'[^A-Za-z0-9]', '-', cwd); box.mkdir(parents=True, exist_ok=True); one = take('--resume')
    if one and not (box / (one + '.jsonl')).exists(): sys.exit('No conversation found with session ID: ' + one)
    path = box / ((one or str(uuid.uuid4())) + '.jsonl')
    if 'link' in said: Path(str(path) + '.real').write_text(''); path.symlink_to(str(path) + '.real')
else:
    box = home / '.codex' / 'sessions' / '2026' / '12' / '23'; box.mkdir(parents=True, exist_ok=True); one = args[args.index('resume') + 1] if 'resume' in args else str(uuid.uuid4())
    path = next(box.glob('*' + one + '*'), box / ('rollout-2026-12-23T10-00-00-' + one + '.jsonl'))
    if not path.exists(): path.write_text(json.dumps({'type': 'session_meta', 'payload': {'id': one, 'cwd': cwd}}) + '\n' + json.dumps({'type': 'turn_context', 'payload': {'model': 'gpt-5.5'}}) + '\n')
had = path.read_text().count('"Answer ') if path.exists() else 0
if 'silent' in said: time.sleep(60)
if 'slow' in said:   # the prompt is written down at once, the first answer takes its time
    with path.open('a') as f: f.write(json.dumps({'type': 'user', 'cwd': cwd, 'message': {'content': 'go on'}}) + '\n')
    time.sleep(float(os.environ['FAKE_SLOW']))
steps = int(re.search(r'steps (\d+)', said).group(1))
for i in range(had, had + steps):
    text = 'Answer %%d of the work' %% (i + 1)
    with path.open('a') as f:
        if name == 'claude':
            f.write(json.dumps({'type': 'assistant', 'cwd': cwd, 'requestId': 'r%%d' %% i, 'timestamp': now(), 'message': {'id': 'm%%s%%d' %% (path.stem[:8], i), 'model': 'claude-opus-5', 'content': [{'type': 'text', 'text': text}],
                'usage': {} if 'untold' in said else {'input_tokens': 100, 'output_tokens': 10, 'cache_read_input_tokens': 1000, 'cache_creation_input_tokens': 5}}}) + '\n')
        else:
            f.write(json.dumps({'type': 'event_msg', 'timestamp': now(), 'payload': {'type': 'agent_message', 'message': text}}) + '\n')
            f.write(json.dumps({'type': 'event_msg', 'timestamp': now(), 'payload': {'type': 'token_count', 'info': {'total_token_usage': {'input_tokens': 1100 * (i + 1), 'cached_input_tokens': 1000 * (i + 1), 'output_tokens': 10 * (i + 1)}}}}) + '\n')
    time.sleep(float(os.environ.get('FAKE_STEP', '0.05')))
if 'patch' in said: Path('hub-changes.patch').write_text('half' if 'half' in said else 'whole')
print(name + ' is done')
'''


class MeterTests(BackfillBase):
    """The numbers: the same as reading the transcripts later gives, each told once under the hand-off."""
    def setUp(self):
        super().setUp()
        self.folder = self.base / 'tasks' / 'bt_1'
        self.folder.mkdir(parents=True)
        self.slug = self.claude_dir / 'projects' / re.sub(r'[^A-Za-z0-9]', '-', str(self.folder))

    def meter(self, **more):
        return run_cost.Meter(aihub, dict({'id': 'bt_1', 'project': 'p1', 'count': True}, **more))

    def claude(self, i, **more):
        return claude_msg(f'm{i}', 'claude-opus-5', self.now, inp=10, out=5, cr=100, cw=7, req=f'r{i}', cwd=str(self.folder), **more)

    def test_claude_with_a_subagent_counts_as_a_later_backfill_does(self):
        m = self.meter()
        with m.during(run_cost.on_computer('claude', self.folder)):
            self.write(self.slug / (SID + '.jsonl'), [self.claude(1), self.claude(2)])
            m.glance()
            first = len(self.sent_entries)
            self.write(self.slug / (SID + '.jsonl'), [self.claude(3)], 'a')
            self.write(self.slug / SID / 'subagents' / 'agent-a.jsonl', [self.claude(4)])
        m.finish()
        self.assertEqual(first, 1)
        last = {e['event']: e for e in self.sent_entries}
        self.assertEqual(len(last), 2)
        self.assertEqual(sum(e['input'] for e in last.values()), 40)
        self.assertEqual(sum(e['cache_read'] for e in last.values()), 400)
        for e in last.values():
            self.assertEqual((e['handoff'], e['session'], e['project_id'], e['agent'], e['final']), ('bt_1', 'bt_1', 'p1', 'claude', True))
            self.assertNotIn('before', e)
        seqs = [e['seq'] for e in self.sent_entries]
        self.assertEqual(seqs, sorted(set(seqs)))
        live = {k: [e[x] for x in ('input', 'output', 'cache_read', 'cache_write')] for k, e in last.items()}
        self.sent_entries.clear()
        aihub.backfill_tokens(days=2)
        self.assertEqual({e['event']: [e[x] for x in ('input', 'output', 'cache_read', 'cache_write')] for e in self.sent_entries}, live)

    def test_codex_counts_as_a_later_backfill_does(self):
        # In today's folder: the backfill reads only the days it is asked for, so a fixed date passes for two days and then never again.
        roll = self.codex_dir / 'sessions' / time.strftime('%Y/%m/%d') / f'rollout-2026-12-23T10-00-00-{SID}.jsonl'
        other = roll.with_name(f'rollout-2026-12-23T09-00-00-{SID[:-1]}6.jsonl')
        meta = lambda cwd: [{'type': 'session_meta', 'payload': {'id': SID, 'cwd': str(cwd)}}, {'type': 'turn_context', 'payload': {'model': 'gpt-5.5'}}]
        self.write(other, meta(self.base) + [codex_count(self.now, 9000, 0, 9)])
        m = self.meter()
        with m.during(run_cost.on_computer('codex', self.folder)):
            self.write(roll, meta(self.folder) + [codex_count(self.now, 100, 40, 5)])
            m.glance()
            self.write(roll, [codex_count(self.now, 300, 140, 15)], 'a')
        m.finish()
        self.assertEqual({(e['event'], e['model']) for e in self.sent_entries}, {(self.sent_entries[0]['event'], 'gpt-5.5')})
        e = self.sent_entries[-1]
        self.assertEqual((e['input'], e['cache_read'], e['output'], e['final']), (160, 140, 15, True))
        event = e['event']
        self.sent_entries.clear()
        aihub.backfill_tokens(days=2)
        self.assertIn((event, 160, 140, 15), [(e['event'], e['input'], e['cache_read'], e['output']) for e in self.sent_entries])

    def test_what_the_conversation_had_used_before_is_told_apart(self):
        self.write(self.slug / (SID + '.jsonl'), [self.claude(1), self.claude(2)])
        m = self.meter()
        with m.during(run_cost.on_computer('claude', self.folder)):
            self.assertEqual(self.sent_entries, [])
            self.write(self.slug / (SID + '.jsonl'), [self.claude(3)], 'a')
        with m.during(run_cost.on_computer('claude', self.folder)):   # a second agent run of the same hand-off: the first one's stays its own
            self.write(self.slug / (SID + '.jsonl'), [self.claude(4)], 'a')
        m.finish()
        e = self.sent_entries[-1]
        self.assertEqual((e['input'], e['before']), (40, [20, 10, 200, 14]))

    def test_a_run_that_used_nothing_reports_nothing(self):
        m = self.meter()
        with m.during(run_cost.on_computer('claude', self.folder)):
            pass
        m.finish()
        self.assertEqual(self.calls, [])

    def test_a_report_that_failed_goes_with_the_next(self):
        down = [True]

        def api(op, _retries, _timeout, args):
            if down[0]:
                raise RuntimeError('the hub is away')
            self.sent_entries.extend(args['entries'])
            return {}
        self.api_override = api
        m = self.meter()
        with m.during(run_cost.on_computer('claude', self.folder)):
            self.write(self.slug / (SID + '.jsonl'), [self.claude(1)])
            m.glance()
            down[0] = False
            m.glance()
        self.assertEqual([e['input'] for e in self.sent_entries], [10])

    def test_a_folder_with_a_name_cut_short_is_found_by_what_its_transcripts_say(self):
        box = self.claude_dir / 'projects' / 'cut-short-1a2b'
        self.write(self.claude_dir / 'projects' / 'another' / 'x.jsonl', [dict(self.claude(9), cwd=str(self.base))])
        self.write(box / (SID + '.jsonl'), [self.claude(1)])
        src = run_cost.on_computer('claude', self.folder)
        self.assertEqual([p.parent.name for p in src.files()], ['cut-short-1a2b'])

    def test_in_docker_nothing_leads_out_of_the_sign_in_folder(self):
        home = self.base / 'plan-home'
        self.write(self.slug / (SID + '.jsonl'), [dict(self.claude(1), message={'content': [{'type': 'text', 'text': 'private'}]})])
        (home / 'claude' / 'projects').mkdir(parents=True)
        (home / 'claude' / 'projects' / 'x').symlink_to(self.slug)
        src = run_cost.in_docker('claude', home)
        with self.assertRaises(OSError):
            src.read(aihub, {})
        self.assertEqual(src.last_text(), '')
        (home / 'claude' / 'projects' / 'x').unlink()
        self.write(home / 'claude' / 'projects' / '-task-source' / (SID + '.jsonl'), [self.claude(1)])
        self.assertEqual([e['input'] for e in src.read(aihub, {})], [10])

    def test_the_gateway_s_lines_add_up(self):
        log = ['HUB_GATEWAY accepted\nHUB_GATEWAY upstream 200\nHUB_GATEWAY used 100 40 7\nHUB_GATEWAY used 50 0 3\nHUB_GATEWAY used x 1 1\n']
        src = run_cost.GatewayRun(lambda: log[0], 'huboc1', 'deeprelay/deepseek-v4.1-flash')
        e = src.read(aihub, {})[0]
        self.assertEqual((e['input'], e['cache_read'], e['output'], e['model'], e['event']), (110, 40, 10, 'deeprelay/deepseek-v4.1-flash', 'gateway:huboc1'))
        self.assertEqual(src.read(aihub, {}), [])
        silent = run_cost.GatewayRun(lambda: 'HUB_GATEWAY upstream 200\n' * 5, 'huboc2', 'm')
        self.assertEqual(silent.trouble(9e9), '')   # no answer yet is no reason, however long it takes
        silent.read(aihub, {})
        self.assertIn('does not say how much', silent.trouble(0))
        self.assertEqual(src.trouble(9e9), '')

    def meter_on_a_gateway(self, log, must=True):
        """One run of OpenCode in a container whose gateway says log(seconds since the run began)."""
        live = task_live.Live(aihub, 'bt_1')
        m = run_cost.Meter(aihub, {'id': 'bt_1', 'project': 'p1', 'count': True, 'count_must': must}, live)
        began = time.monotonic()
        with patch.object(run_cost, 'EVERY', 0.05), patch.object(run_cost, 'FIND', 0.1), m.during(run_cost.GatewayRun(lambda: log(time.monotonic() - began), 'huboc1', 'm/x')):
            m.started()
            time.sleep(0.8)
        m.finish()
        return m, [s['kind'] for s in live.take()]

    def test_a_container_that_is_slow_to_answer_is_not_ended_and_one_that_never_says_is(self):
        m, steers = self.meter_on_a_gateway(lambda t: None if t < 0.3 else 'HUB_GATEWAY accepted\n' if t < 0.6 else 'HUB_GATEWAY upstream 200\nHUB_GATEWAY used 100 0 10\n')
        self.assertEqual((m.problem, steers, self.sent_entries[-1]['input'], self.sent_entries[-1]['final']), ('', [], 100, True))
        m, steers = self.meter_on_a_gateway(lambda t: 'HUB_GATEWAY upstream 200\n' * 5)
        self.assertEqual((m.problem, steers), ('its provider does not say how much its answers took', ['halt']))

    def test_the_clock_of_a_container_starts_with_its_agent(self):
        live = task_live.Live(aihub, 'bt_1')
        m = run_cost.Meter(aihub, {'id': 'bt_1', 'count': True, 'count_must': True}, live)
        (self.base / 'plan-home').mkdir()
        with patch.object(run_cost, 'EVERY', 0.05), patch.object(run_cost, 'FIND', 0.3), m.during(run_cost.in_docker('codex', self.base / 'plan-home')):
            time.sleep(0.8)   # images, memory, a start slot
            self.assertEqual(m.problem, '')
            m.started()
            time.sleep(0.8)
        self.assertEqual(m.problem, 'nothing it wrote down says so')

    def test_a_run_nobody_asked_about_sends_nothing_until_the_hub_asks_and_then_counts_all_of_it(self):
        live = task_live.Live(aihub, 'bt_1')
        m = self.meter(count=False)
        m.live = live
        with m.during(run_cost.on_computer('claude', self.folder)):   # an agent that was out of usage, before the one that goes on
            self.write(self.slug / 'first.jsonl', [self.claude(1)])
        home = self.base / 'plan-home'
        with m.during(run_cost.in_docker('codex', home)):   # what a container wrote is gone after it, so it is read while it is there
            self.write(home / 'sessions' / '2026' / '12' / '23' / f'rollout-2026-12-23T10-00-00-{SID}.jsonl', [codex_count(self.now, 100, 40, 5)])
        import shutil
        shutil.rmtree(home)
        with m.during(run_cost.on_computer('claude', self.folder)):
            self.write(self.slug / 'second.jsonl', [self.claude(2)])
            m.glance()
            self.assertEqual(self.calls, [], 'not asked for')
            m.wake(True)
            end = time.monotonic() + 10
            while len({e['event'] for e in self.sent_entries}) < 3 and time.monotonic() < end:
                time.sleep(0.02)
            self.write(self.slug / 'second.jsonl', [self.claude(3)], 'a')
        m.finish()
        last = {e['event']: e for e in self.sent_entries}
        self.assertEqual(sorted((e['agent'], e['input'], e.get('before'), e['final']) for e in last.values()), [('claude', 10, None, True), ('claude', 20, None, True), ('codex', 60, None, True)])
        self.assertTrue(m.must)
        asleep = self.meter(count=False)
        self.sent_entries.clear()
        with asleep.during(run_cost.on_computer('claude', self.folder)):
            pass
        asleep.finish()
        self.assertEqual(self.sent_entries, [])


@unittest.skipIf(sys.platform == 'win32', 'stand-in agents are scripts')
class PriceStopTests(Base):
    """Whole tasks, through tasks.run: the hub says count, hears the reports, and says stop."""
    def setUp(self):
        super().setUp()
        self.home, self.bin = self.temp / 'home', self.temp / 'bin'
        self.home.mkdir(); self.bin.mkdir()
        for name in ('claude', 'codex', 'opencode'):
            p = self.bin / name
            p.write_text(AGENT % {'python': sys.executable})
            p.chmod(p.stat().st_mode | stat.S_IXUSR)
        env = {'FAKE_HOME': str(self.home), 'HOME': str(self.home), 'PATH': str(self.bin), 'CLAUDE_CONFIG_DIR': str(self.home / '.claude'), 'CODEX_HOME': str(self.home / '.codex')}
        self.stack.enter_context(patch.dict(os.environ, env))
        self.stack.enter_context(patch.object(modelswitch, 'load_config', lambda: {'chain': []}))
        self.stack.enter_context(patch.object(run_cost, 'EVERY', 0.2))
        self.settings(mode='ask')
        self.reports, self.steers, self.done, self.can, self.live, self.stop_after = [], [], [], [], '', None
        self.refuse, self.ask_after, self.lived, self.turned = '', None, 0, ''

    def go(self, said, id, agent='claude', late=False, **more):
        def report(entries, **_):
            self.reports.extend(entries)
            if self.refuse:
                raise RuntimeError(self.refuse)
            if self.stop_after is not None and entries[-1]['input'] >= self.stop_after and (entries[-1]['final'] or not late):
                self.steers.append({'id': 'st_1', 'kind': 'wrap', 'text': 'price'}); self.stop_after = None
            return {}

        def live(handoff_id, chunk='', done=(), can=(), **_):
            self.live += chunk or ''; self.done.extend(done or []); self.can = list(can or self.can)
            out, self.steers = self.steers, []
            self.lived += 1
            asked = {'count': True, 'count_must': True} if self.ask_after is not None and self.lived > self.ask_after and 'count' in self.can else {}
            return {'steers': out, 'watching': True, 'every': 2, 'pause_hours': 2, **asked}
        t = dict({'id': id, 'from_device': 'web', 'from_label': 'Web portal', 'prompt': said, 'agent': agent, 'created': 0, 'status': 'pending', 'background': True, 'count': True}, **more)
        api = self.hub({'prompt_handoff_get': t, 'prompt_handoff_claim': dict(t, status='claimed'), 'prompt_handoff_report': {}, 'prompt_handoff_reply': {}, 'prompt_handoff_live': live, 'usage_tokens_report': report})
        tasks.run(aihub, id, ms=modelswitch)
        self.asked = api
        said = api.ops('prompt_handoff_reply')
        self.assertEqual(len(said), 1, said)
        return said[0]['reply'], 'failed' if said[0].get('failed') else ''

    def argv(self):
        return [json.loads(x) for x in (self.home / 'argv.log').read_text().splitlines()]

    def test_a_run_is_counted_and_its_answer_is_as_before(self):
        text, state = self.go('steps 3', 'bt_a')
        self.assertTrue(text.startswith('claude is done'), text)
        self.assertEqual((self.reports[-1]['input'], self.reports[-1]['final'], self.reports[-1]['handoff']), (300, True, 'bt_a'))
        self.assertIn('price', self.can)

    def test_not_asked_for_it_nothing_is_counted(self):
        self.go('steps 2', 'bt_b', count=False)
        self.assertEqual(self.reports, [])

    def test_stopped_at_its_price_then_on_in_the_same_conversation(self):
        for agent in ('claude', 'codex'):
            with self.subTest(agent):
                self.reports.clear(); self.done.clear(); self.live, self.stop_after = '', 200
                with patch.dict(os.environ, {'FAKE_STEP': '0.3'}):
                    text, state = self.go('steps 200', 'bt_c' + agent, agent, count_must=True)
                self.assertRegex(text, r'^Answer \d+ of the work\n\n\(AI Hub stopped this run because of the price limit')
                self.assertEqual({d['id']: d['result'] for d in self.done}, {'st_1': 'done'})
                self.assertIn('the price limit of this task is reached', self.live)
                self.assertTrue(self.reports[-1]['final'])
                used = [self.reports[-1][k] for k in ('input', 'output', 'cache_read', 'cache_write')]
                self.reports.clear()
                text, _ = self.go('steps 2', 'bt_d' + agent, agent, count_must=True, carry_on={'folder': 'bt_c' + agent, 'agent': agent})
                self.assertIn(agent + ' is done', text)
                self.assertIn('--resume' if agent == 'claude' else 'resume', self.argv()[-1])
                self.assertEqual([p.name for p in (aihub.CONFIG.with_name('tasks') / ('bt_d' + agent)).iterdir() if p.name != '.aihub-end.json'], ['.aihub-folder.json'])   # only where it ran
                last = self.reports[-1]
                self.assertEqual(last['before'], used)
                self.assertEqual(last['input'] - used[0], 200)

    def test_when_the_conversation_is_gone_it_starts_again(self):
        self.go('steps 1', 'bt_e')
        for p in (self.home / '.claude').rglob('*.jsonl'):
            p.unlink()
        text, state = self.go('steps 2', 'bt_f', carry_on={'folder': 'bt_e', 'agent': 'claude'})
        self.assertIn('claude is done', text)
        self.assertTrue((aihub.CONFIG.with_name('tasks') / 'bt_f' / 'TASK.md').is_file())
        self.assertEqual(tasks.run_folder(aihub, 'bt_f').name, 'bt_f')   # not where the first one ran any more
        text, state = self.go('steps 1', 'bt_g', carry_on={'folder': '../../out', 'agent': 'claude'})
        self.assertIn('claude is done', text)

    def test_a_stop_that_comes_too_late_says_so(self):
        self.stop_after = 100
        text, _ = self.go('steps 1', 'bt_h', late=True)
        self.assertTrue(text.startswith('claude is done'), text)
        self.assertEqual([(d['id'], d['result']) for d in self.done], [('st_1', 'failed')])

    def test_with_a_limit_only_an_agent_that_can_be_counted_runs(self):
        text, state = self.go('steps 1', 'bt_i0', 'opencode', count_must=True)   # as ever, another agent here takes over from one that cannot
        self.assertIn('claude is done', text)
        (self.home / 'argv.log').unlink()
        for name in ('claude', 'codex'):
            (self.bin / name).unlink()
        text, state = self.go('steps 1', 'bt_i', 'opencode', count_must=True)
        self.assertEqual(state, 'failed')
        self.assertIn('price limit', text)
        self.assertFalse((self.home / 'argv.log').exists())

    def test_with_a_limit_a_run_nobody_can_count_ends(self):
        text, state = self.go('link steps 400', 'bt_j', count_must=True)
        self.assertEqual(state, 'failed')
        self.assertIn('its transcript is a link', text)
        with patch.object(run_cost, 'FIND', 1):
            text, state = self.go('silent steps 1', 'bt_k', count_must=True)
        self.assertEqual(state, 'failed')
        self.assertIn('nothing it wrote down says so', text)
        with patch.object(run_cost, 'FIND', 1), patch.dict(os.environ, {'FAKE_STEP': '9'}):
            text, state = self.go('untold steps 9', 'bt_k2', count_must=True)
        self.assertEqual(state, 'failed')
        self.assertIn('does not say how much its answers took', text)

    def test_a_slow_first_answer_is_waited_for(self):
        self.go('steps 1', 'bt_o', count_must=True)
        with patch.object(run_cost, 'FIND', 0.6), patch.dict(os.environ, {'FAKE_SLOW': '2.5'}):
            text, state = self.go('slow steps 1', 'bt_p', count_must=True, carry_on={'folder': 'bt_o', 'agent': 'claude'})
        self.assertEqual((state, text[:14]), ('', 'claude is done'))
        self.assertIn('--resume', self.argv()[-1])

    def test_a_limit_nobody_hears_of_ends_the_run(self):
        self.refuse = 'at must be a time in the last 40 days (seconds since 1970)'
        with patch.object(run_cost, 'UNSENT', 1), patch.dict(os.environ, {'FAKE_STEP': '0.3'}):
            text, state = self.go('steps 200', 'bt_q', count_must=True)
            self.assertEqual(state, 'failed')
            self.assertIn('have not reached the hub for some minutes: at must be a time', text)
            text, state = self.go('steps 8', 'bt_q2')   # counted, but no limit: it goes on
        self.assertEqual((state, text[:14]), ('', 'claude is done'))

    def test_a_limit_set_while_it_runs_is_kept_with_what_it_had_used(self):
        for agent in ('claude', 'codex'):
            with self.subTest(agent):
                self.reports.clear(); self.done.clear(); self.ask_after, self.lived, self.stop_after, self.can = 2, 0, 300, []
                with patch.dict(os.environ, {'FAKE_STEP': '0.3'}), patch.object(task_live, 'SLOW', 0.4), patch.object(task_live, 'FAST', 0.3):
                    text, state = self.go('steps 200', 'bt_r' + agent, agent, count=False)
                self.assertIn('AI Hub stopped this run because of the price limit', text)
                self.assertGreaterEqual(self.reports[0]['input'], 200, 'the first report has the answers from before it was asked')
                self.assertNotIn('before', self.reports[-1])
                self.assertEqual({d['id']: d['result'] for d in self.done}, {'st_1': 'done'})
        self.ask_after, self.lived, self.can = 0, 0, []
        for name in ('claude', 'codex'):
            (self.bin / name).unlink()
        self.reports.clear()
        text, state = self.go('steps 3', 'bt_s', 'opencode', count=False)   # it cannot be counted, so the hub is told so and nobody ends it
        self.assertEqual((state, self.reports, self.can), ('', [], ['wrap', 'price']))

    def test_a_run_that_goes_on_can_be_taken_over_and_saved_by_hand_and_its_answer_is_never_lost(self):
        self.go('steps 1', 'bt_t1')
        self.go('patch steps 1', 'bt_t2', carry_on={'folder': 'bt_t1', 'agent': 'claude'})
        base = aihub.CONFIG.with_name('tasks')
        opened, saved = [], []
        with patch('subprocess.call', side_effect=lambda argv, cwd, env: opened.append(cwd) or 0), patch.object(modelswitch, 'agent_bin', lambda spec: 'claude'):
            tasks.takeover(aihub, 'bt_t2', 'claude')
        self.assertEqual(opened, [str((base / 'bt_t1').resolve())])
        with patch.object(tasks.hub_patch, 'save', side_effect=lambda h, project, p, **k: saved.append((project, p.read_text(), k['event_id'])) or {'revision': 3}):
            tasks.save_left(aihub, 'bt_t2', 'p1')
        self.assertEqual(saved, [('p1', 'whole', 'task-bt_t2')])
        from aihubclient import receiver_outbox, receiver_tidy

        def no(op, **_):
            raise RuntimeError('That prompt handoff already has an answer')
        with patch.object(aihub, 'api', no):
            self.assertEqual(receiver_outbox.send(aihub, receiver_outbox.keep(aihub, 'answer', 'bt_t2', 'the paid work')), 'refused')
        self.assertEqual((base / 'bt_t2' / 'answer.txt').read_text(), 'the paid work')
        self.assertFalse(receiver_tidy.holds_work(base / 'bt_t2'), 'it is cleared away like any other')
        with self.assertRaises(SystemExit):
            tasks.takeover(aihub, 'bt_nowhere', 'claude')

    def test_what_a_stopped_run_had_written_down_is_never_taken_for_the_next_one_s(self):
        saved = []

        def save(hub, project, p, **_):
            saved.append(p.read_text())
            return {'revision': 8}
        base = aihub.CONFIG.with_name('tasks')
        (base / 'bt_u').mkdir(parents=True)
        (base / 'bt_u' / 'hub-changes.patch').write_text('HALF')
        (base / 'bt_u' / 'hub-changes.json').write_text('{}')
        for p in (base / 'bt_u').iterdir():
            os.utime(p, (1, 1))
        with patch.object(tasks.hub_patch, 'save', side_effect=save):
            self.stop_after = 100
            with patch.dict(os.environ, {'FAKE_STEP': '0.3'}):
                self.go('steps 200', 'bt_u', project='p1', count_must=True)
            text, state = self.go('steps 1', 'bt_v', project='p1', count_must=True, carry_on={'folder': 'bt_u', 'agent': 'claude'})
            self.assertEqual((saved, state), ([], ''))
            self.assertNotIn('hub-changes', text)
            self.assertEqual(sorted(p.name for p in (base / 'bt_u').glob('hub-changes*')), ['hub-changes.stopped.json', 'hub-changes.stopped.patch'])
            self.assertIn('is in hub-changes.stopped.patch now', ' '.join(self.argv()[-1]))
            text, state = self.go('patch steps 1', 'bt_w', project='p1', count_must=True, carry_on={'folder': 'bt_u', 'agent': 'claude'})
            self.assertEqual(saved, ['whole'])
            self.go('patch steps 1', 'bt_x', project='p1', count_must=True, carry_on={'folder': 'bt_u', 'agent': 'claude'})
        self.assertEqual((base / 'bt_u' / 'hub-changes.stopped.patch').read_text(), 'HALF')
        self.assertEqual((base / 'bt_u' / 'hub-changes.stopped-2.patch').read_text(), 'whole')

    def test_nothing_unfinished_is_saved_by_itself(self):
        saved = []
        self.stop_after = 100
        with patch.dict(os.environ, {'FAKE_STEP': '0.3'}), patch.object(tasks, '_hub_save', side_effect=lambda *a: saved.append(a) or ''):
            folder = aihub.CONFIG.with_name('tasks') / 'bt_l'
            folder.mkdir(parents=True)
            (folder / 'hub-changes.patch').write_text('half')
            text, _ = self.go('steps 200', 'bt_l', project='p1')
        self.assertEqual(saved, [])
        self.assertIn('hub-changes.patch', text)
        self.assertIn('That was not saved', text)


class DockerPriceTests(unittest.TestCase):
    """project_worker.py: what a stopped worker leaves is staged at most, and the limit never throws finished work away."""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.task = {'id': 'bt_p1', 'from_device': 'web', 'project': 'p1', 'prompt': 'Add the search page.'}
        p = patch.object(tasks, '_check_lease', lambda *a, **k: None); p.start(); self.addCleanup(p.stop)
        self.runs, self.stages = [], []

    def execute(self, hub, run, mode='medium', task=None):
        def stage(h, t, rev, label, edits, report, checked):
            self.stages.append(checked)
            return {'id': 'prop_1'}, report
        with patch.object(pw, '_run_falling_back', side_effect=run), patch('aihubclient.hub_patch.split', return_value=[]), patch.object(pw, '_stage', side_effect=stage), \
                patch.object(tasks, '_hub_save', side_effect=AssertionError('saved')), patch.object(pw, '_integration', side_effect=AssertionError('checked')):
            return pw.execute(hub, task or self.task, self.folder, dict(opencode_review=mode))

    def test_a_stopped_run_is_staged_and_not_reviewed_in_every_mode(self):
        for mode in ('direct', 'proposal', 'medium'):
            hub = ReviewHub()
            with task_live.watch(hub, self.task) as live:
                def run(h, t, folder, opts, review=None):
                    self.runs.append(review)
                    live.wrapped = live.priced = True
                    return 'So far.', 'diff --git a/x b/x\n', 7
                out = self.execute(hub, run, mode)
            self.assertIn('Staged prop_1', out)
            self.assertIn('Nothing checked or reviewed it', out)
        self.assertEqual(self.runs, [None] * 3)

    def test_a_required_review_keeps_it_out(self):
        hub = ReviewHub()
        task = dict(self.task, environment={'review_floor': 'required', 'check_preset': 'python', 'profile': 'python'})
        with task_live.watch(hub, task) as live:
            def run(h, t, folder, opts, review=None):
                live.wrapped = live.priced = True
                return 'So far.', 'diff --git a/x b/x\n', 7
            out = self.execute(hub, run, task=task)
        self.assertEqual(self.stages, [])
        self.assertIn('It was not staged', out)

    def test_a_stop_during_the_repair_hands_back_the_first_change(self):
        for half in ('', 'diff --git a/x b/x\nhalf'):
            with self.subTest(half=half):
                hub, runs, staged = ReviewHub(), [], []
                task = dict(self.task, environment={'check_preset': 'python', 'profile': 'python', 'check_repair': True})
                hub.secrets_in = lambda text: set()
                real = hub.api
                hub.api = lambda op, *a, **k: {'check': 'c', 'proposals': []} if op == 'propose_change' else real(op, *a, **k)
                with task_live.watch(hub, task) as live:
                    def run(h, t, folder, opts, review=None):
                        runs.append(folder)
                        if len(runs) == 1:
                            return 'The whole first answer.', 'diff --git a/x b/x\nfirst', 7
                        live.wrapped = live.priced = True
                        if half:
                            (Path(folder) / 'hub-changes.patch').write_text(half)
                        return 'So far.', half, 7
                    with patch.object(pw, '_run_falling_back', side_effect=run), patch('aihubclient.hub_patch.split', side_effect=lambda p: [p]), patch.object(pw, '_integration', return_value=1), \
                            patch.object(pw, '_stage', side_effect=lambda h, t, rev, label, edits, report, checked: staged.append((edits, report)) or ({'id': 'prop_1'}, report)):
                        out = pw.execute(hub, task, self.folder, dict(opencode_review='proposal'))
                self.assertEqual([e for e, _ in staged], [['diff --git a/x b/x\nfirst']])
                self.assertIn('The project check failed and its repair was not finished', staged[0][1])
                self.assertIn('The whole first answer.', out)
                self.assertIn('failed with status 1', out)
                self.assertEqual('the unfinished repair is in ' + str(runs[1] / 'hub-changes.patch') in out, bool(half))

    def test_what_can_be_counted_in_the_middle_of_a_container_s_run(self):
        from types import SimpleNamespace as N
        stack = self.folder / 'stack'; stack.mkdir()
        (stack / 'gateway.py').write_text('HUB_GATEWAY used')
        with task_live.watch(ReviewHub(), self.task) as live:
            w = lambda engine: N(task=dict(self.task), plan=engine and N(engine=engine, home=str(self.folder)), root=stack, group='g', model='m/x', run=lambda *a: (0, '', ''))
            self.assertEqual([getattr(pw._counted(w(e))[1], 'agent', None) for e in ('codex', '', 'claude')], ['codex', 'opencode', None])   # Claude Code's transcripts stay in its container then
            live.meter.wake(True)   # asked for before the container starts
            late = w('claude')
            self.assertEqual(pw._counted(late)[1].agent, 'claude')
            self.assertIn('CLAUDE_CONFIG_DIR', worker_plans.command(N(plan=late.plan, model='claude/opus', task=late.task))[0])

    def test_a_stop_after_the_agent_was_done_leaves_the_review_out_and_the_work_whole(self):
        hub = ReviewHub()
        with task_live.watch(hub, self.task) as live:
            def run(h, t, folder, opts, review=None):
                self.assertIsNone(review)
                _press(live, 'st_1', text='price')
                return 'Work done.', 'diff --git a/x b/x\n', 7
            out = self.execute(hub, run)
        self.assertIn('left out: the price limit', out)
        self.assertEqual(hub.results()['st_1']['result'], 'failed')

    @unittest.skipIf(sys.platform == 'win32', 'process groups')
    def test_a_stop_during_the_review_ends_the_review_only(self):
        hub = ReviewHub()
        reviewer = [sys.executable, '-c', 'import time\nfor i in range(400):\n print("finding", i, flush=True); time.sleep(0.05)\n']
        with task_live.watch(hub, self.task) as live:
            def run(h, t, folder, opts, review=None):
                if review is None:
                    return 'Work done.', 'diff --git a/x b/x\n', 7
                threading.Timer(0.4, _press, (live, 'st_2'), {'text': 'price'}).start()
                code, answer, _ = task_live.run(lambda note, so_far: reviewer, folder, 1, None, task_live.review_live(t['id']))
                return answer, '', 7
            out = self.execute(hub, run)
        self.assertIn('stopped: the price limit', out)
        self.assertEqual(hub.results()['st_2']['result'], 'failed')
        self.assertFalse(live.priced)

    def test_claude_code_writes_its_transcripts_where_this_computer_can_read_them_only_when_counted(self):
        from types import SimpleNamespace as N
        w = lambda **t: N(plan=N(engine='claude'), model='claude/opus', task=t)
        self.assertIn('CLAUDE_CONFIG_DIR=/task/plan-home/claude', worker_plans.command(w(count=True))[0])
        self.assertNotIn('CLAUDE_CONFIG_DIR', worker_plans.command(w())[0])

    def test_with_a_limit_an_old_gateway_is_not_used(self):
        root = self.folder / 'stack'; root.mkdir()
        for f in ('compose.yaml', 'gateway.py'):
            (root / f).write_text('REQUEST_LIMIT')
        with self.assertRaisesRegex(RuntimeError, 'price limit') as got:
            pw._plan(ReviewHub(), dict(self.task, model=pw.LOW, count_must=True), self.folder, {'opencode_stack': str(root)}, None)
        self.assertEqual(got.exception.provider_problem, 'not set up on this computer')


if __name__ == '__main__':
    unittest.main()
