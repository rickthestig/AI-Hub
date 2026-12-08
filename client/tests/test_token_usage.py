"""Token reports (client aihub-1.24.0, aihubclient/token_usage.py): the Claude Code and Codex completion hooks read the turn's new transcript
lines and send running totals per transcript, model and day to usage_tokens_report, so a resend or a read from the start sends the same totals
under the same events (the hub replaces them); a message copied into a resumed conversation's transcript counts once; failures pause, an older hub
pauses a day, and the hook never prints or fails. No network: the hub is a stand-in."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


def stamp(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')


def assistant(mid, model, t, inp=0, out=0, cr=0, cw=0, req='r1'):
    return {'type': 'assistant', 'requestId': req, 'timestamp': stamp(t),
            'message': {'id': mid, 'model': model, 'usage': {'input_tokens': inp, 'output_tokens': out,
                                                              'cache_read_input_tokens': cr, 'cache_creation_input_tokens': cw}}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / 'proj'
        (self.root / '.aihub').mkdir(parents=True)
        (self.root / '.aihub' / 'state.json').write_text(json.dumps({'project': 'p1'}))
        self.calls = []
        self.answer = None   # an exception to raise, or None

        def api(op, _retries=True, _timeout=60, **args):
            self.calls.append((op, args))
            if self.answer: raise self.answer
            return {'saved': len(args.get('entries', []))}
        p = patch.object(aihub, 'api', side_effect=api)
        p.start(); self.addCleanup(p.stop)
        self.now = time.time()

    def write(self, path, lines, mode='w'):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, mode, encoding='utf-8') as f:
            for line in lines: f.write((line if isinstance(line, str) else json.dumps(line)) + '\n')

    def offsets(self):
        return json.loads((self.root / '.aihub' / 'usage-offsets.json').read_text())

    def run_hook(self, client, payload):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            aihub.report_tokens(self.root, client, payload, payload.get('session_id') or payload.get('thread-id') or '')
        self.assertEqual(out.getvalue() + err.getvalue(), '', 'a hook never prints')


class ClaudeTests(Base):
    def setUp(self):
        super().setUp()
        self.transcript = Path(self.tmp.name) / 'sessions' / 'abc-123.jsonl'
        self.payload = {'transcript_path': str(self.transcript), 'session_id': 'abc-123', 'cwd': str(self.root)}

    def entries(self, call=-1):
        op, args = self.calls[call]
        self.assertEqual(op, 'usage_tokens_report')
        return {e['model']: e for e in args['entries']}

    def test_a_message_written_in_several_lines_counts_once_and_models_stay_apart(self):
        t = self.now - 60
        self.write(self.transcript, [
            {'type': 'user', 'message': {'content': 'hi'}},
            assistant('m1', 'claude-opus-5-5', t, inp=10, out=1, cr=100, cw=5),
            assistant('m1', 'claude-opus-5-5', t + 1, inp=10, out=40, cr=100, cw=5),   # the same message, its last line wins
            assistant('m2', 'claude-haiku-5-5', t + 2, inp=3, out=4),
            assistant('m3', '<synthetic>', t + 3),   # not a model, nothing used
            'not json {"usage"',
        ])
        self.run_hook('claude', self.payload)
        got = self.entries()
        self.assertEqual(set(got), {'claude-opus-5-5', 'claude-haiku-5-5'})
        opus = got['claude-opus-5-5']
        self.assertEqual((opus['input'], opus['output'], opus['cache_read'], opus['cache_write']), (10, 40, 100, 5))
        self.assertEqual((opus['project_id'], opus['agent'], opus['session']), ('p1', 'claude', 'abc-123'))
        self.assertAlmostEqual(opus['at'], t + 1, delta=1)
        self.assertTrue(opus['event'].startswith('claude:') and len(opus['event']) <= 200)
        self.assertEqual(self.offsets()['files'][str(self.transcript)]['offset'], self.transcript.stat().st_size)

    def test_the_next_turn_reads_only_the_new_lines(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        self.run_hook('claude', self.payload)
        self.run_hook('claude', self.payload)   # nothing new: no call
        self.assertEqual(len(self.calls), 1)
        self.write(self.transcript, [assistant('m2', 'claude-opus-5-5', self.now, inp=7, out=2)], mode='a')
        self.run_hook('claude', self.payload)
        self.assertEqual(len(self.calls), 2)
        second = self.entries()['claude-opus-5-5']
        self.assertEqual((second['input'], second['output']), (17, 3))   # the day's running total, under the same event
        self.assertEqual(second['event'], self.entries(0)['claude-opus-5-5']['event'])

    def test_reading_again_from_the_start_sends_the_same_totals(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        self.run_hook('claude', self.payload)
        self.write(self.transcript, [assistant('m2', 'claude-opus-5-5', self.now, inp=7, out=2)], mode='a')
        self.run_hook('claude', self.payload)
        before = self.entries()['claude-opus-5-5']
        (self.root / '.aihub' / 'usage-offsets.json').unlink()
        self.run_hook('claude', self.payload)
        again = self.entries()['claude-opus-5-5']
        self.assertEqual((again['event'], again['input'], again['output']), (before['event'], 17, 3))

    def test_a_message_split_across_two_turns_counts_once(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1, cr=50)])
        self.run_hook('claude', self.payload)
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=40, cr=50),
                                     assistant('m2', 'claude-opus-5-5', self.now, inp=1, out=1)], mode='a')
        self.run_hook('claude', self.payload)
        got = self.entries()['claude-opus-5-5']
        self.assertEqual((got['input'], got['output'], got['cache_read']), (11, 41, 50))

    def test_a_resumed_conversation_does_not_count_copied_messages_again(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        self.run_hook('claude', self.payload)
        resumed = self.transcript.with_name('def-456.jsonl')
        self.write(resumed, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1),   # copied from the first conversation
                             assistant('m9', 'claude-opus-5-5', self.now, inp=4, out=5, req='r9')])
        self.run_hook('claude', dict(self.payload, transcript_path=str(resumed), session_id='def-456'))
        got = self.entries()['claude-opus-5-5']
        self.assertEqual((got['input'], got['output'], got['session']), (4, 5, 'def-456'))

    def test_a_line_still_being_written_waits_for_the_next_turn(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        with open(self.transcript, 'a', encoding='utf-8') as f: f.write(json.dumps(assistant('m2', 'claude-opus-5-5', self.now, inp=99))[:40])
        self.run_hook('claude', self.payload)
        self.assertEqual(self.entries()['claude-opus-5-5']['input'], 10)

    def test_a_failed_report_is_sent_again_whole_with_the_same_events_after_a_pause(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        self.answer = RuntimeError('The hub is busy')
        self.run_hook('claude', self.payload)
        first = self.entries()['claude-opus-5-5']['event']
        self.assertGreater(self.offsets()['paused_until'], time.time())
        self.assertNotIn('files', self.offsets())
        self.run_hook('claude', self.payload)   # paused: no call
        self.assertEqual(len(self.calls), 1)
        self.answer = None
        offsets = self.offsets(); offsets['paused_until'] = 0
        (self.root / '.aihub' / 'usage-offsets.json').write_text(json.dumps(offsets))
        self.write(self.transcript, [assistant('m2', 'claude-opus-5-5', self.now, inp=5, out=1)], mode='a')
        self.run_hook('claude', self.payload)
        again = self.entries()['claude-opus-5-5']
        self.assertEqual((again['event'], again['input']), (first, 15))   # the hub replaces the event it may already have
        self.assertNotIn('paused_until', self.offsets())

    def test_an_older_hub_pauses_reports_for_a_day(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        self.answer = RuntimeError('Unknown operation: usage_tokens_report')
        self.run_hook('claude', self.payload)
        self.assertGreater(self.offsets()['paused_until'], time.time() + 80000)

    def test_a_key_that_may_not_use_the_project_reports_without_it(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        calls = self.calls

        def api(op, _retries=True, _timeout=60, **args):
            calls.append((op, args))
            if any(e['project_id'] for e in args['entries']): raise RuntimeError('That project is not one this key may use')
            return {'saved': 1}
        with patch.object(aihub, 'api', side_effect=api):
            self.run_hook('claude', self.payload)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.entries()['claude-opus-5-5']['project_id'], '')
        self.assertIn('files', self.offsets())

    def test_subagent_transcripts_count_too(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        self.write(self.transcript.with_suffix('') / 'subagents' / 'agent-7.jsonl', [assistant('s1', 'claude-sonnet-5-5', self.now, inp=2, out=3)])
        self.run_hook('claude', self.payload)
        self.assertEqual(set(self.entries()), {'claude-opus-5-5', 'claude-sonnet-5-5'})
        self.assertEqual(len(self.offsets()['files']), 2)

    def test_old_lines_and_missing_transcripts_send_nothing(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now - 45 * 86400, inp=10, out=1)])
        self.run_hook('claude', self.payload)
        self.assertEqual(self.calls, [])   # older than the hub keeps, but the offset still moves on
        self.assertIn('files', self.offsets())
        self.run_hook('claude', dict(self.payload, transcript_path=str(self.transcript) + '.gone'))
        self.run_hook('claude', dict(self.payload, transcript_path=''))
        self.run_hook('opencode', self.payload)
        self.assertEqual(self.calls, [])

    def test_the_stop_hook_reports_after_the_status_and_before_the_push(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        order = []
        with patch.object(aihub, 'root_at', return_value=self.root), patch.object(aihub, 'remember_folder'), \
                patch.object(aihub, 'remember_conversation'), \
                patch.object(aihub, 'report_status', side_effect=lambda *a, **k: order.append('status')), \
                patch.object(aihub, 'report_tokens', side_effect=lambda *a, **k: order.append(('tokens', a[1]))), \
                patch.object(aihub, 'push', side_effect=lambda *a, **k: order.append('push')):
            aihub.hook('claude', dict(self.payload, last_assistant_message='done'))
            aihub.hook('opencode', {'cwd': str(self.root), 'session': 's'})
        self.assertEqual(order, ['status', ('tokens', 'claude'), 'push', 'status', 'push'])

    def test_a_broken_hub_answer_never_fails_the_hook(self):
        self.write(self.transcript, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        self.answer = ValueError('not a RuntimeError')
        self.run_hook('claude', self.payload)   # suppressed, prints nothing
        self.assertNotIn('files', json.loads((self.root / '.aihub' / 'usage-offsets.json').read_text()) if (self.root / '.aihub' / 'usage-offsets.json').exists() else {})

    def test_empty_transcript_path_falls_back_to_claude_config_dir(self):
        cfg = Path(self.tmp.name) / 'claude-cfg'
        session = '11112222-3333-4444-5555-666677778888'
        older = cfg / 'projects' / 'proj-a' / f'{session}.jsonl'
        newer = cfg / 'projects' / 'proj-b' / f'{session}.jsonl'
        self.write(older, [assistant('m1', 'claude-opus-5-5', self.now, inp=10, out=1)])
        self.write(newer, [assistant('m2', 'claude-sonnet-5-5', self.now, inp=25, out=7)])
        os.utime(older, (self.now - 100, self.now - 100))
        os.utime(newer, (self.now - 10, self.now - 10))
        # A directory or symlink with the same filename must be ignored even if newer.
        (cfg / 'projects' / 'proj-dir' / f'{session}.jsonl').mkdir(parents=True)
        sym_target = Path(self.tmp.name) / 'outside.jsonl'
        self.write(sym_target, [assistant('m3', 'claude-haiku-5-5', self.now, inp=999, out=999)])
        sym = cfg / 'projects' / 'proj-sym' / f'{session}.jsonl'
        sym.parent.mkdir(parents=True)
        sym.symlink_to(sym_target)
        with patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(cfg)}):
            self.run_hook('claude', {'transcript_path': '', 'session_id': session, 'cwd': str(self.root)})
        got = self.entries()
        self.assertEqual(set(got), {'claude-sonnet-5-5'})
        self.assertEqual((got['claude-sonnet-5-5']['input'], got['claude-sonnet-5-5']['output'], got['claude-sonnet-5-5']['agent']), (25, 7, 'claude'))
        # Invalid/short session id never falls back.
        self.calls.clear()
        with patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(cfg)}):
            self.run_hook('claude', {'transcript_path': '', 'session_id': '../escape', 'cwd': str(self.root)})
        self.assertEqual(self.calls, [])


class CodexTests(Base):
    def setUp(self):
        super().setUp()
        self.home = Path(self.tmp.name) / 'codex'
        day = time.localtime()
        self.rollout = self.home / 'sessions' / time.strftime('%Y/%m/%d', day) / 'rollout-2026-12-03T10-00-00-0199aaaa-bbbb-cccc.jsonl'
        p = patch.dict(os.environ, {'CODEX_HOME': str(self.home)})
        p.start(); self.addCleanup(p.stop)
        self.payload = {'thread-id': '0199aaaa-bbbb-cccc', 'turn-id': 't1', 'cwd': str(self.root)}

    def count(self, inp, cached, out):
        return {'timestamp': stamp(self.now), 'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
            'total_token_usage': {'input_tokens': inp, 'cached_input_tokens': cached, 'output_tokens': out, 'total_tokens': inp + out}}}}

    def test_the_running_total_grows_into_one_entry_per_turn(self):
        context = {'type': 'turn_context', 'payload': {'model': 'gpt-5-codex', 'cwd': str(self.root)}}
        self.write(self.rollout, [context, self.count(1000, 600, 50)])
        self.run_hook('codex', self.payload)
        e = self.calls[-1][1]['entries'][0]
        self.assertEqual((e['model'], e['input'], e['cache_read'], e['output'], e['agent']), ('gpt-5-codex', 400, 600, 50, 'codex'))
        self.run_hook('codex', self.payload)
        self.assertEqual(len(self.calls), 1)   # nothing new
        self.write(self.rollout, [self.count(1500, 900, 80)], mode='a')
        self.run_hook('codex', self.payload)
        e = self.calls[-1][1]['entries'][0]
        self.assertEqual((e['input'], e['cache_read'], e['output']), (600, 900, 80))   # the day so far, under the same event
        self.assertEqual(e['event'], self.calls[0][1]['entries'][0]['event'])
        self.assertEqual(list(self.offsets()['codex']['0199aaaa-bbbb-cccc']['days'].values())[-1][:3], [1500, 900, 80])

    def test_a_new_day_counts_from_the_last_total_before_it(self):
        yesterday = dict(self.count(1000, 600, 50), timestamp=stamp(self.now - 86400))
        context = {'type': 'turn_context', 'payload': {'model': 'gpt-5-codex'}}
        self.write(self.rollout, [context, yesterday, self.count(1500, 900, 80)])
        self.run_hook('codex', self.payload)
        got = sorted(self.calls[-1][1]['entries'], key=lambda e: e['at'])
        self.assertEqual([(e['input'], e['cache_read'], e['output']) for e in got], [(400, 600, 50), (200, 300, 30)])

    def test_no_rollout_sends_nothing(self):
        self.run_hook('codex', dict(self.payload, **{'thread-id': '0199ffff-0000-1111'}))
        self.run_hook('codex', dict(self.payload, **{'thread-id': '../x'}))
        self.assertEqual(self.calls, [])

    def test_codex_via_claude_hook_dispatches_to_codex_tokens(self):
        context = {'type': 'turn_context', 'payload': {'model': 'gpt-5-codex', 'cwd': str(self.root)}}
        self.write(self.rollout, [context, self.count(1200, 700, 60)])
        payload = {'agent': 'codex', 'session_id': '0199aaaa-bbbb-cccc', 'cwd': str(self.root), 'last_assistant_message': 'done'}
        self.run_hook('claude', payload)
        self.assertEqual(len(self.calls), 1)
        e = self.calls[-1][1]['entries'][0]
        self.assertEqual((e['model'], e['input'], e['cache_read'], e['output'], e['agent'], e['session']),
                         ('gpt-5-codex', 500, 700, 60, 'codex', '0199aaaa-bbbb-cccc'))
        # Non-claude/codex agent passed through hook claude reports nothing.
        self.calls.clear()
        self.run_hook('claude', {'agent': 'opencode', 'session_id': '0199aaaa-bbbb-cccc', 'cwd': str(self.root)})
        self.assertEqual(self.calls, [])

    def test_explicit_transcript_path_and_three_arg_compat(self):
        custom = Path(self.tmp.name) / 'anywhere' / 'rollout-2026-12-04T01-02-03-0199dddd-eeee-ffff.jsonl'
        context = {'type': 'turn_context', 'payload': {'model': 'gpt-5-codex'}}
        self.write(custom, [context, self.count(900, 300, 45)])
        # Explicit transcript_path without thread-id derives stable thread id from rollout filename.
        self.run_hook('claude', {'agent': 'codex', 'transcript_path': str(custom), 'cwd': str(self.root)})
        self.assertEqual(len(self.calls), 1)
        e = self.calls[-1][1]['entries'][0]
        self.assertEqual((e['model'], e['input'], e['cache_read'], e['output'], e['agent']), ('gpt-5-codex', 600, 300, 45, 'codex'))
        self.assertIn('0199dddd-eeee-ffff', self.offsets()['codex'])
        # Symlink transcript_path is ignored.
        sym = Path(self.tmp.name) / 'anywhere' / 'link.jsonl'
        sym.symlink_to(custom)
        self.calls.clear()
        self.run_hook('claude', {'agent': 'codex', 'transcript_path': str(sym), 'cwd': str(self.root)})
        self.assertEqual(self.calls, [])
        # Direct 3-arg call codex_tokens(thread, seen) remains backwards-compatible.
        self.write(self.rollout, [context, self.count(500, 200, 20)])
        entries, marks = aihub.codex_tokens('0199aaaa-bbbb-cccc', {})
        self.assertEqual(len(entries), 1)
        self.assertEqual((entries[0]['input'], entries[0]['cache_read'], entries[0]['output']), (300, 200, 20))
        self.assertIn('0199aaaa-bbbb-cccc', marks['codex'])

    def test_midnight_boundary_finds_tomorrow_rollout_folder(self):
        tomorrow = time.localtime(time.time() + 86400)
        tid = '0199bbbb-cccc-dddd'
        rollout = self.home / 'sessions' / time.strftime('%Y/%m/%d', tomorrow) / f'rollout-2026-12-05T00-01-00-{tid}.jsonl'
        context = {'type': 'turn_context', 'payload': {'model': 'gpt-5-codex'}}
        self.write(rollout, [context, self.count(800, 500, 40)])
        self.run_hook('codex', {'thread-id': tid, 'turn-id': 't1', 'cwd': str(self.root)})
        self.assertEqual(len(self.calls), 1)
        e = self.calls[-1][1]['entries'][0]
        self.assertEqual((e['model'], e['input'], e['cache_read'], e['output'], e['agent']), ('gpt-5-codex', 300, 500, 40, 'codex'))


class HelpersCompatTests(Base):
    def test_usage_entry_and_day_totals_parameterization(self):
        old = self.now - 100 * 86400
        sums = {'input': 10, 'output': 5, 'cache_read': 0, 'cache_write': 0}
        self.assertIsNone(aihub.usage_entry('claude-opus-5-5', sums, old, 'ev:1'))
        got = aihub.usage_entry('claude-opus-5-5', sums, old, 'ev:1', max_age_days=400)
        self.assertIsNotNone(got)
        self.assertEqual(got['input'], 10)
        self.assertIsNotNone(aihub.usage_entry('claude-opus-5-5', sums, old, 'ev:1', max_age_days=None))
        totals = {f'm|2026-01-{d:02d}': [1, 1, 0, 0, old] for d in range(1, 32)}
        totals.update({f'm|2026-02-{d:02d}': [1, 1, 0, 0, old] for d in range(1, 29)})
        totals.update({f'm|2026-03-{d:02d}': [1, 1, 0, 0, old] for d in range(1, 12)})
        self.assertEqual(len(totals), 70)
        self.assertEqual(len(aihub.day_totals(totals)), 60)
        self.assertEqual(len(aihub.day_totals(totals, keep=None)), 70)

    def test_send_tokens_keeps_valid_projects_when_one_project_in_batch_is_rejected(self):
        sent = []
        def api(op, _retries=True, _timeout=60, **args):
            self.calls.append((op, args))
            entries = args['entries']
            if any(e.get('project_id') == 'bad-proj' for e in entries):
                raise RuntimeError('That project is not one this key may use')
            sent.extend(entries)
            return {'saved': len(entries)}
        entries = [
            {'model': 'claude-opus-5-5', 'input': 10, 'output': 2, 'cache_read': 0, 'cache_write': 0, 'at': self.now, 'event': 'e1', 'project_id': 'good-proj'},
            {'model': 'claude-opus-5-5', 'input': 20, 'output': 3, 'cache_read': 0, 'cache_write': 0, 'at': self.now, 'event': 'e2', 'project_id': 'bad-proj'},
            {'model': 'claude-opus-5-5', 'input': 30, 'output': 4, 'cache_read': 0, 'cache_write': 0, 'at': self.now, 'event': 'e3', 'project_id': ''},
        ]
        with patch.object(aihub, 'api', side_effect=api):
            self.assertEqual(aihub.send_tokens(entries), '')
        by_event = {e['event']: e['project_id'] for e in sent}
        self.assertEqual(by_event, {'e1': 'good-proj', 'e2': '', 'e3': ''})


if __name__ == '__main__':
    unittest.main()
