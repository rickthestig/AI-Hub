"""Retroactive token usage backfill (client aihub-1.26.0, aihubclient/token_usage.py & receiver.py):
tests Claude Code & Codex backfill across >40d and >60d, live-hook event-ID idempotency, multi-chunk >64 MiB EOF reads,
>50 subagents without truncation, cwd -> .aihub/state.json and projects.json/agent.json longest-prefix resolution,
list_projects validation, --dry-run, --enrolled-only, symlink skipping, pre-seeded usage-offsets.json message ownership,
older-hub fallback, CLI `aihub.py usage backfill`, and receiver `kind='usage_backfill'` + remote_backfill opt-out.
No network: the hub is a stand-in."""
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


def claude_msg(mid, model, t, inp=0, out=0, cr=0, cw=0, req='r1', cwd=''):
    obj = {'type': 'assistant', 'requestId': req, 'timestamp': stamp(t),
           'message': {'id': mid, 'model': model, 'usage': {'input_tokens': inp, 'output_tokens': out,
                                                             'cache_read_input_tokens': cr, 'cache_creation_input_tokens': cw}}}
    if cwd:
        obj['cwd'] = cwd
    return obj


def codex_count(t, inp, cached, out):
    return {'timestamp': stamp(t), 'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': inp, 'cached_input_tokens': cached, 'output_tokens': out, 'total_tokens': inp + out}}}}


class BackfillBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.cfg_dir = self.base / 'cfg'
        self.cfg_dir.mkdir(parents=True)
        self.config = self.cfg_dir / 'config.json'
        self.agent_cfg = self.cfg_dir / 'agent.json'
        self.config.write_text(json.dumps({'url': 'https://example.invalid', 'token': 'aih_test'}))
        self.claude_dir = self.base / 'claude'
        self.codex_dir = self.base / 'codex'
        self.now = time.time()

        self.projects = [{'id': 'p1', 'name': 'One'}, {'id': 'p2', 'name': 'Two'}]
        self.calls = []
        self.sent_entries = []
        self.api_override = None

        def api(op, _retries=True, _timeout=60, **args):
            self.calls.append((op, _retries, _timeout, args))
            if self.api_override:
                return self.api_override(op, _retries, _timeout, args)
            if op == 'list_projects':
                return list(self.projects)
            if op == 'usage_tokens_report':
                self.sent_entries.extend(args['entries'])
                return {'saved': len(args['entries'])}
            raise RuntimeError('Unexpected op: ' + op)

        patches = (
            patch.object(aihub, 'CONFIG', self.config),
            patch.object(aihub, 'AGENT_CONFIG', self.agent_cfg),
            patch.object(aihub, 'api', side_effect=api),
            patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(self.claude_dir), 'CODEX_HOME': str(self.codex_dir)}),
        )
        for p in patches:
            p.start(); self.addCleanup(p.stop)

    def write(self, path, lines, mode='w'):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, mode, encoding='utf-8') as f:
            for line in lines:
                f.write((line if isinstance(line, str) else json.dumps(line)) + '\n')

    def make_project(self, name, pid):
        root = self.base / name
        (root / '.aihub').mkdir(parents=True, exist_ok=True)
        (root / '.aihub' / 'state.json').write_text(json.dumps({'project': pid, 'revision': 1, 'manifest': {}}))
        return root

    def codex_path(self, back_days, tid):
        day = time.localtime(self.now - back_days * 86400)
        return (self.codex_dir / 'sessions' / time.strftime('%Y', day) / time.strftime('%m', day) / time.strftime('%d', day)
                / f'rollout-2026-01-01T10-00-00-{tid}.jsonl')


class BackfillCoreTests(BackfillBase):
    def test_claude_and_codex_across_more_than_40_and_60_days(self):
        p1 = self.make_project('proj1', 'p1')
        # Claude transcript spanning 75 distinct days (oldest 120 days ago, plus one 450 days ago outside default 400d).
        claude_file = self.claude_dir / 'projects' / '-proj1' / 'sess-multi-day.jsonl'
        lines = [{'type': 'user', 'cwd': str(p1 / 'nested' / 'dir'), 'message': {'content': 'hi'}}]
        (p1 / 'nested' / 'dir').mkdir(parents=True)
        for idx in range(75):
            t = self.now - (50 + idx) * 86400   # 50..124 days ago (all >40d, >60 distinct days!)
            lines.append(claude_msg(f'm{idx}', 'claude-opus-5-5', t, inp=10, out=5, req=f'r{idx}'))
        lines.append(claude_msg('m_ancient', 'claude-opus-5-5', self.now - 450 * 86400, inp=99, out=99, req='r_old'))
        self.write(claude_file, lines)

        # Codex rollout started 90 days ago with 65 distinct days (from 90 days ago to 26 days ago).
        tid = '0199aaaa-bbbb-cccc'
        codex_file = self.codex_path(90, tid)
        clines = [{'type': 'session_meta', 'payload': {'cwd': str(p1)}},
                  {'type': 'turn_context', 'payload': {'model': 'gpt-5-codex', 'cwd': str(p1)}}]
        cum_in = 0; cum_cache = 0; cum_out = 0
        for idx in range(65):
            t = self.now - (90 - idx) * 86400
            cum_in += 100; cum_cache += 40; cum_out += 10
            clines.append(codex_count(t, cum_in, cum_cache, cum_out))
        self.write(codex_file, clines)

        res = aihub.backfill_tokens(days=400)
        self.assertEqual(res['errors'], [])
        self.assertEqual(res['files_scanned'], 2)
        self.assertEqual(res['entries_found'], 75 + 65)
        self.assertEqual(res['entries_sent'], 75 + 65)
        self.assertEqual(res['projects_matched'], 1)
        self.assertEqual(res['skipped_old'], 1)   # the 450-day-old Claude entry

        # Verify list_projects called once, and usage_tokens_report called with backfill=True, _retries=True, _timeout=30.
        lp_calls = [c for c in self.calls if c[0] == 'list_projects']
        rep_calls = [c for c in self.calls if c[0] == 'usage_tokens_report']
        self.assertEqual(len(lp_calls), 1)
        self.assertEqual(len(rep_calls), 1)
        self.assertEqual((rep_calls[0][1], rep_calls[0][2], rep_calls[0][3].get('backfill')), (True, 30, True))

        claude_sent = [e for e in self.sent_entries if e['agent'] == 'claude']
        codex_sent = [e for e in self.sent_entries if e['agent'] == 'codex']
        self.assertEqual(len(claude_sent), 75)
        self.assertEqual(len(codex_sent), 65)
        self.assertTrue(all(e['project_id'] == 'p1' for e in self.sent_entries))
        self.assertTrue(all((e['input'], e['cache_read'], e['output']) == (60, 40, 10) for e in codex_sent))

    def test_idempotency_matches_live_hook_event_ids_exactly(self):
        p1 = self.make_project('proj1', 'p1')
        t = self.now - 3600
        # Claude main + subagent
        cmain = self.claude_dir / 'projects' / '-proj1' / '11112222-3333-4444-5555-666677778888.jsonl'
        csub = cmain.with_suffix('') / 'subagents' / 'agent-7.jsonl'
        self.write(cmain, [claude_msg('m1', 'claude-opus-5-5', t, inp=10, out=4, cr=20, cw=5, cwd=str(p1))])
        self.write(csub, [claude_msg('s1', 'claude-sonnet-5-5', t, inp=3, out=2, req='rs1')])
        # Codex rollout
        tid = '0199cccc-dddd-eeee'
        croll = self.codex_path(0, tid)
        self.write(croll, [{'type': 'turn_context', 'payload': {'model': 'gpt-5-codex', 'cwd': str(p1)}},
                           codex_count(t, 500, 200, 30)])

        # Run live hooks first
        aihub.report_tokens(p1, 'claude', {'transcript_path': str(cmain), 'session_id': cmain.stem, 'cwd': str(p1)}, cmain.stem)
        aihub.report_tokens(p1, 'codex', {'thread-id': tid, 'cwd': str(p1)}, tid)
        live = {e['event']: (e['model'], e['input'], e['output'], e['cache_read'], e['cache_write'], e['project_id'], e['agent'], e['session'])
                for e in self.sent_entries}
        self.assertEqual(len(live), 3)

        # Now run backfill
        self.sent_entries.clear()
        res = aihub.backfill_tokens(days=400)
        self.assertEqual(res['errors'], [])
        backfilled = {e['event']: (e['model'], e['input'], e['output'], e['cache_read'], e['cache_write'], e['project_id'], e['agent'], e['session'])
                      for e in self.sent_entries}
        self.assertEqual(backfilled, live)

    def test_multi_chunk_full_read_handles_large_transcripts_to_eof(self):
        p1 = self.make_project('proj1', 'p1')
        # Local noon ten days ago, so t, t + 60 and t + 86400 never straddle a midnight (the deploy check once ran at 23:59)
        t = time.mktime(time.localtime(self.now - 10 * 86400)[:3] + (12, 0, 0, 0, 0, -1))
        # Claude transcript where streaming message m2 is split across small read chunks
        cfile = self.claude_dir / 'projects' / '-proj1' / 'big-claude.jsonl'
        self.write(cfile, [
            claude_msg('m1', 'claude-opus-5-5', t, inp=10, out=1, req='r1', cwd=str(p1)),
            claude_msg('m2', 'claude-opus-5-5', t + 1, inp=20, out=2, req='r2', cwd=str(p1)),
            claude_msg('m2', 'claude-opus-5-5', t + 2, inp=20, out=50, req='r2', cwd=str(p1)),
            claude_msg('m3', 'claude-opus-5-5', t + 3, inp=5, out=6, req='r3', cwd=str(p1)),
        ])
        # Codex transcript also spanning multiple small chunks
        tid = '0199eeee-ffff-1111'
        rfile = self.codex_path(10, tid)
        self.write(rfile, [
            {'type': 'turn_context', 'payload': {'model': 'gpt-5-codex', 'cwd': str(p1)}},
            codex_count(t, 100, 20, 10),
            codex_count(t + 60, 250, 50, 25),
            codex_count(t + 86400, 400, 100, 40),
        ])

        real_read = aihub.read_new_lines
        chunk_calls = [0]
        def small_read(file, start, limit=64 * 1024 * 1024):
            chunk_calls[0] += 1
            return real_read(file, start, limit=300)

        with patch.object(aihub, 'read_new_lines', side_effect=small_read):
            res = aihub.backfill_tokens(days=400)
        self.assertGreater(chunk_calls[0], 4)   # genuinely read across multiple chunks
        self.assertEqual(res['errors'], [])
        c_entries = [e for e in self.sent_entries if e['agent'] == 'claude']
        self.assertEqual(len(c_entries), 1)
        # m1(10,1) + m2_final(20,50) + m3(5,6) = (35, 57) — m2 NOT double-counted across chunk boundary!
        self.assertEqual((c_entries[0]['input'], c_entries[0]['output']), (35, 57))
        x_entries = sorted((e for e in self.sent_entries if e['agent'] == 'codex'), key=lambda e: e['at'])
        self.assertEqual([(e['input'], e['cache_read'], e['output']) for e in x_entries], [(200, 50, 25), (100, 50, 15)])

    def test_all_subagents_scanned_without_50_cap(self):
        p1 = self.make_project('proj1', 'p1')
        t = self.now - 5 * 86400
        main_file = self.claude_dir / 'projects' / '-proj1' / 'sess-many-subs.jsonl'
        self.write(main_file, [claude_msg('m0', 'claude-opus-5-5', t, inp=1, out=1, req='r0', cwd=str(p1))])
        sub_dir = main_file.with_suffix('') / 'subagents'
        for i in range(55):
            self.write(sub_dir / f'agent-{i:02d}.jsonl',
                       [claude_msg(f'sm{i}', 'claude-haiku-5-5', t + i, inp=2, out=1, req=f'sr{i}')])
        res = aihub.backfill_tokens(days=400)
        self.assertEqual(res['files_scanned'], 56)
        self.assertEqual(res['entries_sent'], 56)
        self.assertTrue(all(e['project_id'] == 'p1' for e in self.sent_entries))

    def test_project_resolution_state_json_projects_json_agent_json_and_list_projects(self):
        # 1. Existing dir with .aihub/state.json (p1)
        p1 = self.make_project('proj1', 'p1')
        # 2. Deleted dir recorded in projects.json (p2) + nested subfolder + prefix collision trap (/delproj2)
        del_p2 = self.base / 'delproj'
        del_p2_sub = del_p2 / 'sub' / 'pkg'
        trap_dir = self.base / 'delproj2'
        # 3. Deleted dir recorded in agent.json (p1)
        agent_dir = self.base / 'linked-only'
        # 4. Existing dir enrolled in ungranted project (p_secret not in list_projects)
        p_secret = self.make_project('secret', 'p_secret')
        # 5. Unmapped existing dir
        unmapped = self.base / 'scratch'
        unmapped.mkdir()

        (self.cfg_dir / 'projects.json').write_text(json.dumps({'p2': str(del_p2)}))
        self.agent_cfg.write_text(json.dumps({'projects': {'p1': {'dir': str(agent_dir)}}}))

        t = self.now - 2 * 86400
        self.write(self.claude_dir / 'projects' / 'a' / 's1.jsonl', [claude_msg('m1', 'claude-opus-5-5', t, inp=1, out=1, cwd=str(p1))])
        self.write(self.claude_dir / 'projects' / 'a' / 's2.jsonl', [claude_msg('m2', 'claude-opus-5-5', t, inp=2, out=1, cwd=str(del_p2_sub))])
        self.write(self.claude_dir / 'projects' / 'a' / 's3.jsonl', [claude_msg('m3', 'claude-opus-5-5', t, inp=3, out=1, cwd=str(trap_dir))])
        self.write(self.claude_dir / 'projects' / 'a' / 's4.jsonl', [claude_msg('m4', 'claude-opus-5-5', t, inp=4, out=1, cwd=str(agent_dir / 'child'))])
        self.write(self.claude_dir / 'projects' / 'a' / 's5.jsonl', [claude_msg('m5', 'claude-opus-5-5', t, inp=5, out=1, cwd=str(p_secret))])
        self.write(self.claude_dir / 'projects' / 'a' / 's6.jsonl', [claude_msg('m6', 'claude-opus-5-5', t, inp=6, out=1, cwd=str(unmapped))])

        res = aihub.backfill_tokens(days=400)
        self.assertEqual((res['files_scanned'], res['entries_sent'], res['projects_matched']), (6, 6, 2))
        by_sess = {e['session']: e['project_id'] for e in self.sent_entries}
        self.assertEqual(by_sess, {'s1': 'p1', 's2': 'p2', 's3': '', 's4': 'p1', 's5': '', 's6': ''})

        # --enrolled-only skips s3, s5, s6 (unmapped / prefix trap / ungranted)
        self.sent_entries.clear()
        res_enr = aihub.backfill_tokens(days=400, enrolled_only=True)
        self.assertEqual((res_enr['files_scanned'], res_enr['entries_found'], res_enr['entries_sent'], res_enr['projects_matched']), (6, 3, 3, 2))
        self.assertEqual({e['session']: e['project_id'] for e in self.sent_entries}, {'s1': 'p1', 's2': 'p2', 's4': 'p1'})

    def test_dry_run_sends_nothing(self):
        p1 = self.make_project('proj1', 'p1')
        t = self.now - 3 * 86400
        self.write(self.claude_dir / 'projects' / 'a' / 's1.jsonl', [claude_msg('m1', 'claude-opus-5-5', t, inp=10, out=5, cwd=str(p1))])
        res = aihub.backfill_tokens(days=400, dry_run=True)
        self.assertEqual(res, {'files_scanned': 1, 'entries_found': 1, 'entries_sent': 0, 'projects_matched': 1, 'skipped_old': 0, 'errors': []})
        self.assertEqual([c for c in self.calls if c[0] == 'usage_tokens_report'], [])

    def test_symlinks_are_skipped_for_claude_and_codex(self):
        p1 = self.make_project('proj1', 'p1')
        t = self.now - 86400
        outside = self.base / 'outside.jsonl'
        self.write(outside, [claude_msg('m_out', 'claude-opus-5-5', t, inp=999, out=999, cwd=str(p1))])
        outside_dir = self.base / 'outside-dir'
        self.write(outside_dir / 's_dir.jsonl', [claude_msg('m_dir', 'claude-opus-5-5', t, inp=888, out=888, cwd=str(p1))])

        # Real Claude file + symlinked file + symlinked project dir + symlinked subagent
        real_c = self.claude_dir / 'projects' / 'real' / 'ok.jsonl'
        self.write(real_c, [claude_msg('m_ok', 'claude-opus-5-5', t, inp=10, out=5, cwd=str(p1))])
        (self.claude_dir / 'projects' / 'real' / 'link.jsonl').symlink_to(outside)
        (self.claude_dir / 'projects' / 'symproj').symlink_to(outside_dir)
        sub_dir = real_c.with_suffix('') / 'subagents'
        sub_dir.mkdir(parents=True)
        (sub_dir / 'agent-sym.jsonl').symlink_to(outside)

        # Codex symlinked rollout
        outside_codex = self.base / 'outside-codex.jsonl'
        self.write(outside_codex, [{'type': 'turn_context', 'payload': {'model': 'gpt-5-codex', 'cwd': str(p1)}}, codex_count(t, 777, 0, 77)])
        codex_sym = self.codex_path(1, '0199aaaa-bbbb-9999')
        codex_sym.parent.mkdir(parents=True, exist_ok=True)
        codex_sym.symlink_to(outside_codex)

        res = aihub.backfill_tokens(days=400)
        self.assertEqual((res['files_scanned'], res['entries_sent']), (1, 1))
        self.assertEqual(self.sent_entries[0]['input'], 10)

    def test_preseeded_usage_offsets_prevents_stealing_message_ownership(self):
        p1 = self.make_project('proj1', 'p1')
        t = self.now - 3600
        # Live hook already reported 'newer.jsonl' owning message m_shared!
        older = self.claude_dir / 'projects' / 'a' / 'older.jsonl'
        newer = self.claude_dir / 'projects' / 'a' / 'newer.jsonl'
        self.write(older, [
            claude_msg('m_shared', 'claude-opus-5-5', t, inp=100, out=10, req='rs', cwd=str(p1)),
            claude_msg('m_only_old', 'claude-opus-5-5', t, inp=7, out=2, req='ro', cwd=str(p1)),
        ])
        self.write(newer, [
            claude_msg('m_shared', 'claude-opus-5-5', t, inp=100, out=10, req='rs', cwd=str(p1)),
            claude_msg('m_only_new', 'claude-opus-5-5', t, inp=3, out=1, req='rn', cwd=str(p1)),
        ])
        os.utime(older, (self.now - 500, self.now - 500))
        os.utime(newer, (self.now - 100, self.now - 100))

        # Live hook runs on newer.jsonl first, writing .aihub/usage-offsets.json claiming m_shared -> newer
        aihub.report_tokens(p1, 'claude', {'transcript_path': str(newer), 'session_id': 'newer', 'cwd': str(p1)}, 'newer')
        offsets_before = (p1 / '.aihub' / 'usage-offsets.json').read_text()
        self.sent_entries.clear()

        # Backfill scans older.jsonl FIRST, then newer.jsonl: because usage-offsets.json was pre-seeded,
        # older.jsonl MUST NOT steal m_shared; newer.jsonl keeps m_shared (100+3=103), older gets only m_only_old (7)!
        res = aihub.backfill_tokens(days=400)
        self.assertEqual(res['errors'], [])
        by_sess = {e['session']: (e['input'], e['output']) for e in self.sent_entries}
        self.assertEqual(by_sess, {'older': (7, 2), 'newer': (103, 11)})
        # Backfill must not modify .aihub/usage-offsets.json!
        self.assertEqual((p1 / '.aihub' / 'usage-offsets.json').read_text(), offsets_before)

    def test_resumed_conversations_without_offsets_scan_oldest_first(self):
        p1 = self.make_project('proj1', 'p1')
        t = self.now - 60 * 86400
        first = self.claude_dir / 'projects' / 'a' / 'first.jsonl'
        resumed = self.claude_dir / 'projects' / 'a' / 'resumed.jsonl'
        self.write(first, [claude_msg('m1', 'claude-opus-5-5', t, inp=50, out=5, req='r1', cwd=str(p1))])
        self.write(resumed, [
            claude_msg('m1', 'claude-opus-5-5', t, inp=50, out=5, req='r1', cwd=str(p1)),
            claude_msg('m2', 'claude-opus-5-5', t + 60, inp=12, out=3, req='r2', cwd=str(p1)),
        ])
        os.utime(first, (self.now - 1000, self.now - 1000))
        os.utime(resumed, (self.now - 100, self.now - 100))

        res = aihub.backfill_tokens(days=400)
        self.assertEqual(res['errors'], [])
        by_sess = {e['session']: (e['input'], e['output']) for e in self.sent_entries}
        self.assertEqual(by_sess, {'first': (50, 5), 'resumed': (12, 3)})

    def test_older_hub_without_backfill_arg_falls_back_to_39_day_window(self):
        p1 = self.make_project('proj1', 'p1')
        self.write(self.claude_dir / 'projects' / 'a' / 's1.jsonl', [
            claude_msg('m_old', 'claude-opus-5-5', self.now - 80 * 86400, inp=100, out=10, req='r1', cwd=str(p1)),
            claude_msg('m_new', 'claude-opus-5-5', self.now - 10 * 86400, inp=25, out=5, req='r2', cwd=str(p1)),
        ])

        def old_hub(op, _retries, _timeout, args):
            if op == 'list_projects':
                return list(self.projects)
            if op == 'usage_tokens_report':
                if 'backfill' in args:
                    raise RuntimeError("usage_tokens_report() got an unexpected keyword argument 'backfill'")
                self.sent_entries.extend(args['entries'])
                return {'saved': len(args['entries'])}
            raise RuntimeError('Unexpected op: ' + op)

        self.api_override = old_hub
        res = aihub.backfill_tokens(days=400)
        self.assertEqual(res['errors'], [])
        self.assertEqual((res['entries_found'], res['entries_sent'], res['skipped_old']), (2, 1, 1))
        self.assertEqual(len(self.sent_entries), 1)
        self.assertEqual(self.sent_entries[0]['input'], 25)
        rep_calls = [c for c in self.calls if c[0] == 'usage_tokens_report']
        self.assertEqual(len(rep_calls), 2)
        self.assertIn('backfill', rep_calls[0][3])
        self.assertNotIn('backfill', rep_calls[1][3])

    def test_hub_with_shorter_keep_days_clamps_and_retries(self):
        p1 = self.make_project('proj1', 'p1')
        self.write(self.claude_dir / 'projects' / 'a' / 's1.jsonl', [
            claude_msg('m_old', 'claude-opus-5-5', self.now - 120 * 86400, inp=100, out=10, req='r1', cwd=str(p1)),
            claude_msg('m_mid', 'claude-opus-5-5', self.now - 50 * 86400, inp=40, out=8, req='r2', cwd=str(p1)),
        ])

        def short_keep(op, _retries, _timeout, args):
            if op == 'list_projects':
                return list(self.projects)
            if op == 'usage_tokens_report':
                cutoff = time.time() - 90 * 86400
                if any(e['at'] < cutoff for e in args['entries']):
                    raise RuntimeError('at must be a time in the last 90 days (seconds since 1970)')
                self.sent_entries.extend(args['entries'])
                return {'saved': len(args['entries'])}
            raise RuntimeError('Unexpected op: ' + op)

        self.api_override = short_keep
        res = aihub.backfill_tokens(days=400)
        self.assertEqual(res['errors'], [])
        self.assertEqual((res['entries_found'], res['entries_sent'], res['skipped_old']), (2, 1, 1))
        self.assertEqual(self.sent_entries[0]['input'], 40)

    def test_cli_usage_backfill_subcommand(self):
        p1 = self.make_project('proj1', 'p1')
        self.write(self.claude_dir / 'projects' / 'a' / 's1.jsonl', [
            claude_msg('m1', 'claude-opus-5-5', self.now - 50 * 86400, inp=15, out=3, cwd=str(p1)),
        ])
        out = io.StringIO()
        with patch.object(sys, 'argv', ['aihub.py', '--config', str(self.config), 'usage', 'backfill', '--days', '120', '--dry-run']), \
             contextlib.redirect_stdout(out):
            aihub.main()
        self.assertIn('Dry run: would send 1 token usage entries across 1 project(s) from 1 transcript file(s)', out.getvalue())
        self.assertEqual(self.sent_entries, [])

        out = io.StringIO()
        with patch.object(sys, 'argv', ['aihub.py', '--config', str(self.config), 'usage', 'backfill', '--days', '120', '--enrolled-only']), \
             contextlib.redirect_stdout(out):
            aihub.main()
        self.assertIn('Backfilled 1 token usage entries across 1 project(s) from 1 transcript file(s)', out.getvalue())
        self.assertEqual(len(self.sent_entries), 1)

    def test_receiver_handle_task_usage_backfill_and_opt_out(self):
        p1 = self.make_project('proj1', 'p1')
        self.write(self.claude_dir / 'projects' / 'a' / 's1.jsonl', [
            claude_msg('m1', 'claude-opus-5-5', self.now - 60 * 86400, inp=11, out=2, cwd=str(p1)),
            claude_msg('m2', 'claude-opus-5-5', self.now - 120 * 86400, inp=22, out=4, req='r2', cwd=str(p1)),
        ])

        # Opt-out via agent.json remote_backfill: false
        status, output = aihub.handle_task({'id': 't1', 'kind': 'usage_backfill', 'name': '90', 'project': ''},
                                           {'projects': {}, 'remote_backfill': False})
        self.assertEqual(status, 'skipped')
        self.assertIn('Remote token backfill disabled in agent.json', output)
        self.assertEqual(self.sent_entries, [])

        # Enabled: runs backfill with days=90 (keeps 60d entry, skips 120d entry)
        status, output = aihub.handle_task({'id': 't2', 'kind': 'usage_backfill', 'name': '90', 'project': ''},
                                           {'projects': {}})
        self.assertEqual(status, 'done')
        self.assertIn('Backfilled 1 token usage entries', output)
        self.assertIn('last 90 days', output)
        self.assertIn('1 older entries skipped', output)
        self.assertEqual(len(self.sent_entries), 1)

        # Clamping & default days when name is empty/huge
        with patch.object(aihub, 'backfill_tokens', return_value={'files_scanned': 0, 'entries_found': 0, 'entries_sent': 0,
                                                                   'projects_matched': 0, 'skipped_old': 0, 'errors': []}) as bf:
            aihub.handle_task({'id': 't3', 'kind': 'usage_backfill', 'name': '', 'project': ''}, {'projects': {}})
            self.assertEqual(bf.call_args.kwargs['days'], 400)
            aihub.handle_task({'id': 't4', 'kind': 'usage_backfill', 'name': '99999', 'project': ''}, {'projects': {}})
            self.assertEqual(bf.call_args.kwargs['days'], 3650)
            aihub.handle_task({'id': 't5', 'kind': 'usage_backfill', 'name': '0', 'project': ''}, {'projects': {}})
            self.assertEqual(bf.call_args.kwargs['days'], 1)

        # Errors from backfill_tokens fail the receiver task
        with patch.object(aihub, 'backfill_tokens', return_value={'files_scanned': 1, 'entries_found': 1, 'entries_sent': 0,
                                                                   'projects_matched': 0, 'skipped_old': 0, 'errors': ['hub down']}):
            status, output = aihub.handle_task({'id': 't6', 'kind': 'usage_backfill', 'name': '90', 'project': ''}, {'projects': {}})
        self.assertEqual(status, 'failed')
        self.assertIn('hub down', output)


if __name__ == '__main__':
    unittest.main()
