"""Comprehensive unit and regression tests for Wave 2 (P1 + P2) client/modelswitch/opencode fixes."""
import contextlib
import errno
import hashlib
import http.client
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

CLIENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLIENT_DIR))
import aihub
import modelswitch
from aihubclient import (
    agents,
    delta,
    keep_changes,
    projects,
    receiver,
    skills,
    switch_back,
    switch_handoffs,
    switch_launch,
    switch_usage,
    tasks,
)


class PathValidationAndSaveTests(unittest.TestCase):
    """Security #20 (path/hash/ID validation), #23 (AI_CONTEXT symlink), #27 (save 0o600 atomic)."""

    def test_manifest_hash_validation_blocks_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / 'proj'
            (proj / '.aihub').mkdir(parents=True)
            aihub.save(proj / '.aihub' / 'state.json', {'project': 'p1', 'revision': 0, 'manifest': {}})
            victim = tmp / 'victim.txt'
            victim.write_text('keep-me', encoding='utf-8')
            cfg = tmp / 'config.json'
            aihub.save(cfg, {'url': 'https://example.invalid', 'token': 'aih_t'})
            with mock.patch.object(aihub, 'CONFIG', cfg), \
                 mock.patch.object(aihub, 'api_opt', return_value={'revision': 1, 'manifest': {'a.txt': '../../../victim.txt'}, 'checkpoint': {}}):
                with self.assertRaisesRegex(RuntimeError, 'Invalid blob hash'):
                    projects.pull(aihub.HERE, proj)
                with self.assertRaisesRegex(RuntimeError, 'Invalid blob hash'):
                    projects.sync(aihub.HERE, proj)
                with self.assertRaisesRegex(RuntimeError, 'Invalid blob hash'):
                    aihub._download({'url': 'https://example.invalid', 'token': 't'}, '../victim.txt', proj / 'a.txt')
            self.assertEqual(victim.read_text(encoding='utf-8'), 'keep-me')

    def test_skills_name_validation_blocks_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = tmp / 'config.json'
            acfg = tmp / 'agent.json'
            base_dir = tmp / 'skills'
            base_dir.mkdir()
            aihub.save(cfg, {'url': 'https://example.invalid', 'token': 't'})
            aihub.save(acfg, {'projects': {}, 'skills': {'dirs': [str(base_dir)]}})
            fake = {'skills': [{'name': '../escaped', 'version': 1, 'changed': True, 'files': {'SKILL.md': 'x'}}], 'remove': ['../escaped']}
            with mock.patch.object(aihub, 'CONFIG', cfg), mock.patch.object(aihub, 'AGENT_CONFIG', acfg), \
                 mock.patch.object(aihub, 'api', return_value=fake):
                lines = skills.sync(aihub.HERE, by_hand=True)
            self.assertFalse((tmp / 'escaped').exists())
            self.assertTrue(any('unsafe skill name' in l for l in lines))

    def test_tasks_id_validation_blocks_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = tmp / 'cfg' / 'config.json'
            aihub.save(cfg, {'url': 'https://example.invalid', 'token': 't'})
            with mock.patch.object(aihub, 'CONFIG', cfg):
                with self.assertRaisesRegex(ValueError, 'Unsafe task id'):
                    tasks.save_reply(aihub.HERE, {'id': '../../evil', 'status': 'answered', 'prompt': 'p', 'reply': 'r'})
                fake_ms = mock.MagicMock()
                fake_ms.load_config.return_value = {'chain': []}
                fake_ms.registry.return_value = {'claude': {'name': 'Claude', 'bin': 'claude', 'headless': ['-p', '{prompt}']}}
                fake_ms.headless_argv.return_value = ['claude', '-p', 'x']
                with self.assertRaisesRegex(ValueError, 'Unsafe task id'):
                    tasks.execute(aihub.HERE, {'id': '../evil', 'prompt': 'p'}, {}, ms=fake_ms)
            self.assertFalse((tmp / 'evil.md').exists())
            self.assertFalse((tmp / 'evil').exists())

    def test_pickup_project_and_handoff_id_validation(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = tmp / 'config.json'
            aihub.save(cfg, {'url': 'https://example.invalid', 'token': 't'})
            args = mock.MagicMock(id='h1', dir=None, agent=None, no_launch=True, background=True, headless=False, new_conversation=False)
            bad_h = {'id': 'h1', 'project': '../escaped', 'project_name': 'X', 'from_label': 'a', 'revision': 1, 'created': 1, 'note': '', 'agent': ''}
            with mock.patch.object(aihub, 'CONFIG', cfg), mock.patch.object(aihub, 'AGENT_CONFIG', tmp / 'agent.json'), \
                 mock.patch.object(modelswitch, 'SWITCH_CONFIG', tmp / 'switch.json'), mock.patch.object(modelswitch, 'PROJECTS_FILE', tmp / 'projects.json'), \
                 mock.patch.object(modelswitch, 'hub', return_value=[bad_h]):
                with self.assertRaisesRegex(RuntimeError, 'Unsafe project id'):
                    switch_handoffs.cmd_pickup(modelswitch.HERE, args)
            with self.assertRaisesRegex(RuntimeError, 'Unsafe handoff id'):
                switch_handoffs.run_headless(modelswitch.HERE, {}, modelswitch.registry(), tmp, '../bad', [], 'prompt')

    def test_cmd_send_and_cmd_back_skip_symlink_ai_context(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            secret = tmp / 'secret.txt'
            secret.write_text('TOP-SECRET', encoding='utf-8')
            proj = tmp / 'proj'
            (proj / '.aihub').mkdir(parents=True)
            aihub.save(proj / '.aihub' / 'state.json', {'project': 'p1', 'revision': 1, 'manifest': {}})
            (proj / 'AI_CONTEXT.md').symlink_to(secret)
            captured = []
            args = mock.MagicMock(dir=str(proj), to='other', note='hi', agent='', from_agent='')
            with mock.patch.object(aihub, 'push', side_effect=lambda root, s, p, nxt, m='': captured.append(nxt)), \
                 mock.patch.object(aihub, 'api_opt', return_value={'revision': 1}), \
                 mock.patch.object(modelswitch, 'remember'), \
                 mock.patch.object(modelswitch, 'hub', return_value={'project_name': 'P', 'revision': 1, 'to_label': 'other'}):
                switch_handoffs.cmd_send(modelswitch.HERE, args)
            self.assertEqual(captured, [''])

            # cmd_back also skips symlink AI_CONTEXT.md
            captured.clear()
            key = hashlib.sha256(str(proj.resolve()).encode()).hexdigest()[:16]
            state_file = tmp / 'switch-state.json'
            aihub.save(state_file, {key: {'root': str(proj), 'tried': ['codex:'], 'origin': {'agent': 'claude', 'since': 1, 'back_at': 2, 'revision': 1}}})
            bargs = mock.MagicMock(dir=str(proj), yes=True, new_window=False)
            with mock.patch.object(modelswitch, 'STATE_FILE', state_file), \
                 mock.patch.object(modelswitch, 'SWITCH_CONFIG', tmp / 'switch.json'), \
                 mock.patch.object(modelswitch, 'detect', return_value=[('claude', modelswitch.AGENTS['claude'], '/bin/claude')]), \
                 mock.patch.object(aihub, 'push', side_effect=lambda root, s, p, nxt, m='': captured.append(nxt)), \
                 mock.patch.object(modelswitch, 'start_agent', return_value=0):
                switch_back.cmd_back(modelswitch.HERE, bargs)
            self.assertEqual(captured, [''])

    @unittest.skipIf(os.name == 'nt', 'POSIX file permissions test')
    def test_save_creates_tmp_with_0600_before_replace(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'config.json'
            seen_modes = []
            orig_replace = os.replace
            def spy(src, dst):
                seen_modes.append(stat.S_IMODE(Path(src).stat().st_mode))
                return orig_replace(src, dst)
            old_umask = os.umask(0o022)
            try:
                with mock.patch('os.replace', side_effect=spy):
                    aihub.save(target, {'token': 'aih_secret'})
            finally:
                os.umask(old_umask)
            self.assertEqual(seen_modes, [0o600])
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)


class QuotingCliNotificationTests(unittest.TestCase):
    """Security #21, #22, #28; Bug #4, #20; Incomplete #1, #2."""

    def test_headless_pickup_uses_fixed_single_line_prompt(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / '.aihub').mkdir()
            aihub.save(tmp / '.aihub' / 'state.json', {'project': 'p1', 'revision': 1, 'manifest': {}})
            note = tmp / '.aihub' / 'handoff.md'
            note.write_text('note', encoding='utf-8')
            conf = {'chain': [{'agent': 'claude', 'model': ''}], 'handoff_models': {}}
            reg = modelswitch.registry(conf)
            h = {'id': 'h1', 'from_label': 'evil & calc.exe', 'note': 'do X', 'agent': 'claude'}
            captured = {}
            def fake_run(c, r, root, hid, entries, prompt):
                captured['prompt'] = prompt
                return entries[0], 'ok'
            with mock.patch.object(modelswitch, 'agent_bin', return_value='/bin/claude'), \
                 mock.patch.object(modelswitch, 'run_headless', side_effect=fake_run), \
                 mock.patch.object(aihub, 'push_merging'), \
                 mock.patch.object(aihub, 'handoff_report'):
                switch_handoffs.headless_pickup(modelswitch.HERE, conf, reg, tmp, h, 'p1', 1, note, mock.MagicMock(agent=None))
            self.assertNotIn('\n', captured['prompt'])
            self.assertNotIn('evil & calc.exe', captured['prompt'])
            self.assertIn('.aihub/handoff.md', captured['prompt'])

    def test_low_instruction_quotes_paths_transcript_and_allows_colon_session(self):
        with tempfile.TemporaryDirectory() as td:
            spaced = Path(td) / 'my tools'
            spaced.mkdir()
            fake_ms = mock.MagicMock()
            fake_ms.__file__ = str(spaced / 'modelswitch.py')
            fake_ms.aihub.__file__ = str(spaced / 'aihub.py')
            fake_ms.METER_NAMES = modelswitch.METER_NAMES
            fake_ms.SESSION_ID = modelswitch.SESSION_ID
            flag = {'kind': 'five_hour', 'left': 3.0, 'resets_at': None, 'session': 'sess:123', 'transcript': '/tmp/proj_$(id)/t.jsonl'}
            instr = switch_usage.low_instruction(fake_ms, flag, True, {'low_percent': 5})
            self.assertIn(shlex.quote(str(spaced / 'aihub.py')), instr)
            self.assertIn(shlex.quote(str(spaced / 'modelswitch.py')), instr)
            self.assertIn("--transcript '/tmp/proj_$(id)/t.jsonl'", instr)
            self.assertIn('--session sess:123', instr)

    def test_notify_send_and_kdialog_escape_markup_and_use_double_dash(self):
        calls = []
        def fake_run(argv, **kw):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, 'open\n', '')
        def fake_popen(argv, **kw):   # a question is started and watched (client aihub-1.33.0)
            calls.append(argv)
            return mock.Mock(stdout=io.StringIO('1\nopen\n'), returncode=0, wait=mock.Mock(return_value=0), poll=mock.Mock(return_value=0))
        with mock.patch.object(sys, 'platform', 'linux'), \
             mock.patch.object(shutil, 'which', side_effect=lambda x: '/usr/bin/' + x if x == 'notify-send' else None), \
             mock.patch.object(subprocess, 'run', side_effect=fake_run), mock.patch.object(subprocess, 'Popen', side_effect=fake_popen):
            receiver.receiver_message(aihub.HERE, '--bad <b>hi</b> & x', question=False)
            receiver.receiver_message(aihub.HERE, '<b>ask</b>', question=True)
            switch_launch.notify(modelswitch.HERE, '<i>T</i>', '--arg <a href="x">y</a>')
        self.assertEqual(calls[0][-3:], ['--', 'AI Hub handoff', '--bad &lt;b&gt;hi&lt;/b&gt; &amp; x'])
        self.assertEqual(calls[1][-3:], ['--', 'AI Hub handoff', '&lt;b&gt;ask&lt;/b&gt;'])
        self.assertEqual(calls[2][-3:], ['--', '&lt;i&gt;T&lt;/i&gt;', '--arg &lt;a href="x"&gt;y&lt;/a&gt;'])

    def test_opencode_interactive_omits_m_flag_while_headless_keeps_it(self):
        spec = modelswitch.AGENTS['opencode']
        argv, passed = switch_launch.build_argv(modelswitch.HERE, spec, {'agent': 'opencode', 'model': 'openai/gpt-5'}, 'hello')
        self.assertTrue(passed)
        self.assertNotIn('-m', argv)
        self.assertNotIn('--model', argv)
        with mock.patch.object(modelswitch, 'agent_bin', return_value='/bin/opencode'):
            hargv = switch_handoffs.headless_argv(modelswitch.HERE, spec, {'agent': 'opencode', 'model': 'openai/gpt-5'}, 'hello')
        self.assertEqual(hargv, ['/bin/opencode', 'run', '-m', 'openai/gpt-5', '--auto', 'hello'])

    def test_macos_applescript_preserves_non_ascii(self):
        with mock.patch.object(sys, 'platform', 'darwin'):
            cmd = switch_launch.terminal_command(modelswitch.HERE, {}, '/tmp/café', ['echo', 'hi'])
        self.assertIn('café', cmd[2])
        self.assertNotIn(r'\u00e9', cmd[2])

    def test_linux_install_agent_includes_config_and_escapes_percent(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fake_home = tmp / 'home'
            fake_home.mkdir()
            custom_cfg = tmp / 'cfg%1' / 'config.json'
            aihub.save(custom_cfg, {'url': 'https://example.invalid', 'token': 't'})
            with mock.patch.object(aihub, 'CONFIG', custom_cfg), mock.patch.object(aihub, 'AGENT_CONFIG', custom_cfg.with_name('agent.json')), \
                 mock.patch.object(Path, 'home', return_value=fake_home), mock.patch.object(sys, 'platform', 'linux'):
                receiver.install_agent(aihub.HERE, 'notify')
            unit = (fake_home / '.config' / 'systemd' / 'user' / 'aihub-agent.service').read_text(encoding='utf-8')
            self.assertIn('--config', unit)
            self.assertIn('cfg%%1', unit)

    def test_aihub_update_sh_defaults_to_local_share(self):
        text = (CLIENT_DIR / 'aihub-update.sh').read_text(encoding='utf-8')
        self.assertIn('$HOME/.local/share/ai-hub', text)
        self.assertIn('$HOME/.config/ai-hub', text)

    def test_agy_spec_tasks_builtin_and_install_mcp(self):
        spec = modelswitch.AGENTS['agy']
        self.assertEqual(spec['resume'], ['--resume', '{session}'])
        self.assertEqual(spec['continue_'], ['--continue'])
        self.assertEqual(spec['headless'], ['-p', '{prompt}', '--mode', 'accept-edits'])
        self.assertIn('agy', tasks.BUILTIN)
        with mock.patch.object(modelswitch, 'agent_bin', return_value='/bin/agy'):
            self.assertEqual(
                switch_handoffs.headless_argv(modelswitch.HERE, spec, {'agent': 'agy', 'model': 'gemini-4'}, 'do it'),
                ['/bin/agy', '--model', 'gemini-4', '-p', 'do it', '--mode', 'accept-edits'],
            )
        parsed = aihub.build_parser().parse_args(['install', 'agy'])
        self.assertEqual(parsed.client, 'agy')
        with mock.patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '', '')) as mrun, \
             mock.patch.object(aihub, 'enroll'):
            agents.install(aihub.HERE, 'agy')
        self.assertEqual(mrun.call_args.args[0][:4], ['agy', 'mcp', 'add', 'ai-workspace'])

    def test_opencode_plugin_in_update_files_and_skips_python_compile(self):
        self.assertIn('opencode-plugin.js', aihub.UPDATE_FILES)
        with tempfile.TemporaryDirectory() as td:
            here = Path(td)
            js_old = 'export default { id: "a" };\n// line 2\n'
            js_new = 'export default { id: "a" };\n// line 2\n// line 3\n'
            (here / 'opencode-plugin.js').write_text(js_old, encoding='utf-8')
            keep_changes.record(here, {'opencode-plugin.js': js_old.encode('utf-8')})
            (here / 'opencode-plugin.js').write_text('// local\n' + js_old, encoding='utf-8')
            write, kept, merged, conflicts = keep_changes.plan(here, {'opencode-plugin.js': js_new.encode('utf-8')})
            self.assertEqual(conflicts, [])
            self.assertEqual(merged, ['opencode-plugin.js'])
            self.assertIn(b'// local\n', write['opencode-plugin.js'])
            self.assertIn(b'// line 3\n', write['opencode-plugin.js'])
        # Verify opencode-plugin.js makeOnStatus handles properties.id and properties.info.id
        plugin_src = (CLIENT_DIR / 'opencode-plugin.js').read_text(encoding='utf-8')
        self.assertIn('event?.properties?.id', plugin_src)
        self.assertIn('event?.properties?.info?.id', plugin_src)


class SyncDeltaSkillsTests(unittest.TestCase):
    """Bug #5 (skills), #6 (delta + receiver restart), #15 (projects sync/scan)."""

    def test_skills_edited_does_not_bump_version_and_new_dir_receives_skill(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg, acfg = tmp / 'config.json', tmp / 'agent.json'
            dir_a, dir_b = tmp / 'a', tmp / 'b'
            dir_a.mkdir(); dir_b.mkdir()
            aihub.save(cfg, {'url': 'https://example.invalid', 'token': 't'})
            aihub.save(acfg, {'projects': {}, 'skills': {'dirs': [str(dir_a)]}})
            with mock.patch.object(aihub, 'CONFIG', cfg), mock.patch.object(aihub, 'AGENT_CONFIG', acfg):
                v1 = {'skills': [{'name': 'demo', 'version': 1, 'changed': True, 'files': {'SKILL.md': 'v1'}}], 'remove': []}
                with mock.patch.object(aihub, 'api', return_value=v1):
                    skills.sync(aihub.HERE, by_hand=True)
                (dir_a / 'demo' / 'SKILL.md').write_text('edited', encoding='utf-8')
                v2 = {'skills': [{'name': 'demo', 'version': 2, 'changed': True, 'files': {'SKILL.md': 'v2'}}], 'remove': []}
                with mock.patch.object(aihub, 'api', return_value=v2):
                    lines = skills.sync(aihub.HERE, by_hand=True)
                self.assertEqual(skills.load_state(aihub.HERE)['skills']['demo']['version'], 1)
                self.assertFalse(any('demo: v2' in l for l in lines))

                # Add dir_b: client must not claim it already has demo everywhere, so dir_b gets installed
                aihub.save(acfg, {'projects': {}, 'skills': {'dirs': [str(dir_a), str(dir_b)]}})
                seen_have = {}
                def fake_api(op, **kw):
                    seen_have.update(kw.get('have', {}))
                    return v2
                with mock.patch.object(aihub, 'api', side_effect=fake_api):
                    skills.sync(aihub.HERE, by_hand=True)
                self.assertNotIn('demo', seen_have)
                self.assertEqual((dir_b / 'demo' / 'SKILL.md').read_text(encoding='utf-8'), 'v2')
                self.assertEqual((dir_a / 'demo' / 'SKILL.md').read_text(encoding='utf-8'), 'edited')

    def test_delta_caps_contiguous_ranges_and_handles_incomplete_read(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            B = 1024 * 1024
            sig = {'size': 200 * B, 'block': B, 'count': 200, 'weak': [0] * 200, 'strong': [b'0' * 8] * 200}
            found = [None] * 70 + [i * B for i in range(70, 200)]
            basis = tmp / 'basis.bin'
            basis.write_bytes(b'x' * (aihub.DELTA_MIN + 1))
            dest = tmp / 'dest.bin'
            totals = []
            def fake_urlopen(req, timeout=300):
                body = json.loads(req.data.decode())
                totals.append(sum(length for _, length in body['ranges']))
                raise RuntimeError('stop-after-check')
            with mock.patch.object(aihub, 'delta_signature', return_value=sig), \
                 mock.patch.object(aihub, 'delta_locate', return_value=found), \
                 mock.patch.object(urllib.request, 'urlopen', side_effect=fake_urlopen):
                ok = delta.delta_download(aihub.HERE, {'url': 'https://example.invalid', 'token': 't'}, '0' * 64, basis, dest, 'big.bin')
            self.assertFalse(ok)
            self.assertTrue(totals and all(t <= 64 * 1024 * 1024 for t in totals))

            # IncompleteRead caught, retried, cleans up .delta, returns False
            class BrokenResp:
                def read(self, n=-1):
                    raise http.client.IncompleteRead(b'abc', 1021)
                def close(self):
                    pass
            sig2 = {'size': 10 * 1024, 'block': 1024, 'count': 10, 'weak': [0] * 10, 'strong': [b'0' * 8] * 10}
            found2 = [None] + [i * 1024 for i in range(1, 10)]
            with mock.patch.object(aihub, 'RETRY_DELAYS', ()), \
                 mock.patch.object(aihub, 'delta_signature', return_value=sig2), \
                 mock.patch.object(aihub, 'delta_locate', return_value=found2), \
                 mock.patch.object(urllib.request, 'urlopen', return_value=BrokenResp()):
                ok2 = delta.delta_download(aihub.HERE, {'url': 'https://example.invalid', 'token': 't'}, '0' * 64, basis, dest, 'f.bin')
            self.assertFalse(ok2)
            self.assertFalse(dest.with_name(dest.name + '.delta').exists())

    def test_sync_nul_binary_blocking_dir_mid_delete_and_scan_symlinks(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1) NUL binary treated as conflict, never 3-way merged
            proj = tmp / 'p1'
            (proj / '.aihub').mkdir(parents=True)
            base_b, local_b, remote_b = b'A\x00\nB\n', b'A\x00\nB_L\n', b'A\x00\nB_R\n'
            hb, hr = hashlib.sha256(base_b).hexdigest(), hashlib.sha256(remote_b).hexdigest()
            (proj / 'd.bin').write_bytes(local_b)
            aihub.save(proj / '.aihub' / 'state.json', {'project': 'p1', 'revision': 1, 'manifest': {'d.bin': hb}})
            blobs = {hb: base_b, hr: remote_b}
            with mock.patch.object(aihub, 'api_opt', return_value={'revision': 2, 'manifest': {'d.bin': hr}, 'no_file_limit': False}), \
                 mock.patch.object(aihub, 'fetch_file', side_effect=lambda p, n, h, r, d, c, part=None, basis=None: d.write_bytes(blobs[h])):
                with self.assertRaisesRegex(RuntimeError, 'not mergeable text'):
                    projects.sync(aihub.HERE, proj)
            self.assertEqual((proj / 'd.bin').read_bytes(), local_b)

            # 2) A folder in the way of a file is checked before writing: that file waits, the others arrive
            proj2 = tmp / 'p2'
            (proj2 / '.aihub').mkdir(parents=True)
            (proj2 / 'b_dir').mkdir(); (proj2 / 'b_dir' / 'mine.txt').write_text('mine', encoding='utf-8')
            aihub.save(proj2 / '.aihub' / 'state.json', {'project': 'p2', 'revision': 1, 'manifest': {}})
            ha, hb2 = hashlib.sha256(b'AAA').hexdigest(), hashlib.sha256(b'BBB').hexdigest()
            blobs2 = {ha: b'AAA', hb2: b'BBB'}
            with mock.patch.object(aihub, 'api_opt', return_value={'revision': 2, 'manifest': {'a.txt': ha, 'b_dir': hb2}, 'no_file_limit': False}), \
                 mock.patch.object(aihub, 'fetch_file', side_effect=lambda p, n, h, r, d, c, part=None, basis=None: d.write_bytes(blobs2[h])):
                with self.assertRaisesRegex(RuntimeError, 'Local directory blocks file: b_dir'):
                    projects.sync(aihub.HERE, proj2)
            self.assertEqual(((proj2 / 'a.txt').read_bytes(), (proj2 / 'b_dir' / 'mine.txt').read_text(encoding='utf-8')), (b'AAA', 'mine'))

            # 3) File deleted mid-sync raises clean RuntimeError
            proj3 = tmp / 'p3'
            (proj3 / '.aihub').mkdir(parents=True)
            (proj3 / 'keep.txt').write_text('local', encoding='utf-8')
            hk = hashlib.sha256(b'local').hexdigest()
            aihub.save(proj3 / '.aihub' / 'state.json', {'project': 'p3', 'revision': 1, 'manifest': {'keep.txt': hk}})
            def fetch_and_delete(p, n, h, r, d, c, part=None, basis=None):
                (proj3 / 'keep.txt').unlink()
                d.write_bytes(b'AAA')
            with mock.patch.object(aihub, 'api_opt', return_value={'revision': 2, 'manifest': {'keep.txt': hk, 'new.txt': ha}, 'no_file_limit': False}), \
                 mock.patch.object(aihub, 'fetch_file', side_effect=fetch_and_delete):
                with self.assertRaisesRegex(RuntimeError, 'File changed during sync: keep.txt'):
                    projects.sync(aihub.HERE, proj3)

            # 4) scan skips symlink files instead of crashing
            proj4 = tmp / 'p4'
            (proj4 / '.aihub').mkdir(parents=True)
            (proj4 / 'real.txt').write_text('hello', encoding='utf-8')
            (proj4 / 'link.txt').symlink_to(proj4 / 'real.txt')
            scanned = projects.scan(aihub.HERE, proj4)
            self.assertEqual(list(scanned.keys()), ['real.txt'])


class ReceiverMcpTasksSwitchTests(unittest.TestCase):
    """Bug #6 (receiver restart), #14 (mcp_bridge), #16 (agent_bin, SystemExit, flock, empty chain, candidates, drift, parse_reset)."""

    def test_mcp_bridge_skips_blank_lines_and_parses_sse(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / 'config.json'
            aihub.save(cfg, {'url': 'https://example.invalid', 'token': 't'})
            class SseResp:
                headers = {'Content-Type': 'text/event-stream'}
                def read(self):
                    return b'event: message\ndata: {"jsonrpc":"2.0","id":7,"result":{"ok":true}}\n\n'
                def __enter__(self): return self
                def __exit__(self, *a): pass
            out, err = io.StringIO(), io.StringIO()
            stdin_data = '{"jsonrpc":"2.0","id":7,"method":"ping"}\n\n   \n'
            with mock.patch.object(aihub, 'CONFIG', cfg), \
                 mock.patch.object(sys, 'stdin', io.StringIO(stdin_data)), \
                 mock.patch.object(sys, 'stdout', out), mock.patch.object(sys, 'stderr', err), \
                 mock.patch.object(urllib.request, 'urlopen', return_value=SseResp()):
                agents.mcp_bridge(aihub.HERE)
            lines = [json.loads(l) for l in out.getvalue().splitlines() if l.strip()]
            self.assertEqual(lines, [{'jsonrpc': '2.0', 'id': 7, 'result': {'ok': True}}])

    def test_mcp_bridge_tags_a_task_workers_own_saves(self):
        # aihub-1.53.1: inside a task run the bridge tags patch_files/checkpoint saves worker-<task>/<n>, so the hub fences them by the lease.
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / 'config.json'
            aihub.save(cfg, {'url': 'https://example.invalid', 'token': 't'})
            folder = Path(td) / 'tasks' / 'h1'
            folder.mkdir(parents=True)
            sent = []
            class Resp:
                headers = {'Content-Type': 'application/json'}
                def __init__(self, req): sent.append(json.loads(req.data))
                def read(self): return b'{"jsonrpc":"2.0","id":1,"result":{}}'
                def __enter__(self): return self
                def __exit__(self, *a): pass
            calls = [{'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'patch_files', 'arguments': {'project_id': 'p', 'event_id': 'mine'}}},
                     {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'checkpoint', 'arguments': {'project_id': 'p'}}},
                     {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'read_file', 'arguments': {'event_id': 'x'}}}]
            with mock.patch.object(aihub, 'CONFIG', cfg), mock.patch.dict(os.environ, {'AIHUB_TASK_ID': 'h1'}), \
                 mock.patch.object(sys, 'stdin', io.StringIO(''.join(json.dumps(c) + '\n' for c in calls))), \
                 mock.patch.object(sys, 'stdout', io.StringIO()), mock.patch.object(urllib.request, 'urlopen', side_effect=lambda req, timeout: Resp(req)):
                agents.mcp_bridge(aihub.HERE)
            first, second, third = (m['params']['arguments'].get('event_id') for m in sent)
            self.assertEqual(first, 'worker-h1/' + hashlib.sha256(b'mine').hexdigest()[:16])   # a retry of one save keeps its tag
            self.assertRegex(second, r'^worker-h1/[0-9a-f]{16}$')
            self.assertEqual(third, 'x')   # only saves are tagged
            # Codex hands MCP servers only some of the environment; the task's own folder still names it. Outside a task: no tag.
            with mock.patch.object(aihub, 'CONFIG', cfg):
                self.assertEqual(agents.bridge_task_id(aihub.HERE, env={}, cwd=folder), 'h1')
                self.assertEqual(agents.bridge_task_id(aihub.HERE, env={}, cwd=Path(td)), '')
                self.assertEqual(agents.bridge_task_id(aihub.HERE, env={'AIHUB_TASK_ID': '../x'}), '')
            self.assertEqual(agents.tag_task_save(aihub.HERE, calls[0], ''), calls[0])

    def test_receiver_defers_restart_until_after_claimed_batch(self):
        claimed = [{'id': 't1', 'kind': 'update', 'name': '', 'project': ''}, {'id': 't2', 'kind': 'sync', 'name': '', 'project': 'p1', 'revision': 2}]
        handled, reported = [], []
        class Restarted(BaseException):
            pass
        def fake_api(op, **kw):
            if op == 'tasks_claim': return list(claimed)
            if op == 'tasks_report': reported.append(kw['task_id'])
            return {}
        def fake_handle(task, conf):
            handled.append(task['id'])
            if task['id'] == 't1': task['restart'] = True
            return 'done', 'ok'
        with mock.patch.object(aihub, 'api', side_effect=fake_api), \
             mock.patch.object(aihub, 'agent_config', return_value={'projects': {}}), \
             mock.patch.object(aihub, 'announce_handoffs'), mock.patch.object(aihub, 'announce_tasks'), \
             mock.patch.object(aihub, 'show_alerts'), mock.patch.object(aihub, 'sync_skills'), \
             mock.patch.object(aihub, 'handle_task', side_effect=fake_handle), \
             mock.patch.object(aihub, 'restart_receiver', side_effect=Restarted):
            with self.assertRaises(Restarted):
                receiver.agent_loop(aihub.HERE, once=False, interval=5)
        self.assertEqual(handled, ['t1', 't2'])
        self.assertEqual(reported, ['t1', 't2'])

    def test_receive_handoff_reports_failed_on_systemexit(self):
        reports = []
        with mock.patch.object(aihub, 'receiver_gui_env'), \
             mock.patch.object(aihub, 'api', return_value=[{'id': 'h1', 'project_name': 'P', 'from_label': 'A'}]), \
             mock.patch.object(aihub, 'receiver_options', return_value={}), \
             mock.patch.object(aihub, 'handoff_report', side_effect=lambda *a: reports.append(a)), \
             mock.patch.object(aihub, 'receiver_message'), \
             mock.patch.object(modelswitch, 'main', side_effect=SystemExit(2)):
            with self.assertRaises(SystemExit):
                receiver.receive_handoff(aihub.HERE, 'h1', ask=False, headless=False)
        self.assertEqual(reports, [('h1', 'failed', 'exit status 2')])

    @unittest.skipIf(sys.platform == 'win32', 'POSIX flock test')
    def test_linux_agent_single_instance_flock(self):
        import fcntl
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / 'config.json'
            lock_file = cfg.with_name('receiver.lock')
            f = open(lock_file, 'a+', encoding='utf-8')
            self.addCleanup(f.close)
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            with mock.patch.object(aihub, 'CONFIG', cfg), \
                 mock.patch.object(aihub, 'agent_loop') as mloop, \
                 mock.patch.object(aihub, 'log') as mlog:
                receiver.agent(aihub.HERE, once=False, interval=5)
            mloop.assert_not_called()
            self.assertTrue(any('already running' in str(c) for c in mlog.call_args_list))

    def test_agent_bin_used_in_start_agent_cmd_run_and_list_models(self):
        self.addCleanup(os.chdir, os.getcwd())   # 1.325.0: start_agent goes to a folder that is gone afterwards; the next file's tests stood in it
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            extra = fake_home / '.opencode' / 'bin'
            extra.mkdir(parents=True)
            fake_bin = extra / 'myfakeagent'
            fake_bin.write_text('#!/bin/sh\necho model-a\n', encoding='utf-8')
            fake_bin.chmod(0o755)
            spec = {'name': 'Fake', 'bin': 'myfakeagent', 'prompt': ['{prompt}'], 'model': None, 'list': ['myfakeagent', 'models']}
            with mock.patch.object(Path, 'home', return_value=fake_home), \
                 mock.patch.dict(os.environ, {'PATH': '/usr/bin:/bin'}):
                self.assertEqual(switch_usage.list_models(modelswitch.HERE, spec), ['model-a'])
                with mock.patch.object(modelswitch, 'load_config', return_value={'launch_mode': 'terminal'}), \
                     mock.patch.object(os, 'execvp') as mexec:
                    switch_launch.start_agent(modelswitch.HERE, spec, {'agent': 'fake', 'model': ''}, 'hi', fake_home)
                self.assertEqual(mexec.call_args.args[0], str(fake_bin))
                with mock.patch.object(modelswitch, 'registry', return_value={'fake': spec}), \
                     mock.patch.object(modelswitch, 'load_config', return_value={}), \
                     mock.patch.object(subprocess, 'call', return_value=0) as mcall, \
                     mock.patch.object(sys.stdin, 'isatty', return_value=False):
                    with self.assertRaises(SystemExit):
                        switch_back.cmd_run(modelswitch.HERE, mock.MagicMock(agent='fake', args=['--v']))
                self.assertEqual(mcall.call_args.args[0][0], str(fake_bin))

    def test_headless_pickup_falls_back_when_chain_empty(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / '.aihub').mkdir()
            aihub.save(tmp / '.aihub' / 'state.json', {'project': 'p1', 'revision': 1, 'manifest': {}})
            note = tmp / '.aihub' / 'handoff.md'
            note.write_text('hi', encoding='utf-8')
            conf = {'chain': [], 'handoff_models': {}}
            reg = modelswitch.registry(conf)
            h = {'id': 'h1', 'from_label': 'other', 'note': 'do X', 'agent': ''}
            seen_entries = []
            def fake_run(c, r, root, hid, entries, prompt):
                seen_entries.extend(entries)
                return entries[0], 'done'
            with mock.patch.object(modelswitch, 'agent_bin', side_effect=lambda s: '/usr/bin/claude' if s['bin'] == 'claude' else None), \
                 mock.patch.object(modelswitch, 'run_headless', side_effect=fake_run), \
                 mock.patch.object(aihub, 'push_merging'), mock.patch.object(aihub, 'handoff_report'):
                switch_handoffs.headless_pickup(modelswitch.HERE, conf, reg, tmp, h, 'p1', 1, note, mock.MagicMock(agent=None))
            self.assertEqual(seen_entries, [{'agent': 'claude', 'model': ''}])

    def test_tasks_candidates_keeps_multiple_models_and_claim_failure_safe(self):
        conf = {'chain': [{'agent': 'claude', 'model': 'opus'}, {'agent': 'claude', 'model': 'sonnet'}]}
        reg = modelswitch.registry(conf)
        with mock.patch.object(modelswitch, 'agent_bin', return_value='/usr/bin/claude'):
            out = tasks.candidates({'agent': ''}, {}, conf, reg, modelswitch.headless_argv)
        claude_models = [e['model'] for e in out if e['agent'] == 'claude']
        self.assertEqual(claude_models, ['opus', 'sonnet'])

        # prompt_handoff_claim RuntimeError returns False cleanly instead of crashing
        def fake_api(op, **kw):
            if op == 'prompt_handoff_get': return {'id': 'p1', 'status': 'pending', 'prompt': 'hi'}
            if op == 'prompt_handoff_claim': raise RuntimeError('already claimed')
            return {}
        with mock.patch.object(aihub, 'receiver_gui_env'), mock.patch.object(aihub, 'api', side_effect=fake_api), \
             mock.patch.object(aihub, 'agent_config', return_value={'projects': {}, 'tasks': {'mode': 'auto'}}):
            self.assertFalse(tasks.run(aihub.HERE, 'p1', ask=False))

    def test_statusline_tolerates_resets_at_drift(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            sw = tmp / 'switch.json'
            aihub.save(sw, {'low_percent': 5, 'watch': ['five_hour']})
            with mock.patch.object(modelswitch, 'LOW_DIR', tmp / 'low'), \
                 mock.patch.object(modelswitch, 'report_usage_left', return_value=False), \
                 mock.patch.object(modelswitch, 'SWITCH_CONFIG', sw):
                for resets_at in (1700000000, 1700000001, 1700000002):
                    payload = json.dumps({'session_id': 's1', 'cwd': str(tmp), 'rate_limits': {'five_hour': {'used_percentage': 96, 'resets_at': resets_at}}})
                    with mock.patch.object(sys, 'stdin', io.StringIO(payload)), mock.patch.object(sys, 'stdout', io.StringIO()):
                        switch_usage.cmd_statusline(modelswitch.HERE, mock.MagicMock())
                flags = list((tmp / 'low').glob('*.json'))
            self.assertEqual(len(flags), 1)

    def test_parse_reset_handles_utc_and_iana_timezones(self):
        import zoneinfo
        # 2026-12-04 12:00:00 UTC
        now = 1796385600
        ts = switch_back.parse_reset(modelswitch.HERE, "You've hit your limit · resets 5pm (UTC)", now)
        self.assertEqual(ts, 1796403600 + 120)
        ts_offset = switch_back.parse_reset(modelswitch.HERE, "resets at 19:00 (UTC+2)", now)
        self.assertEqual(ts_offset, 1796403600 + 120)
        # Explicit IANA zone (2026-11-10 10:00 CST = 16:00 UTC -> 15:00 CST = 21:00 UTC = 1794344400)
        try:
            zoneinfo.ZoneInfo('America/Chicago')
            has_tzdata = True
        except Exception:
            has_tzdata = False
        if has_tzdata:
            chi_now = 1794326400
            self.assertEqual(
                switch_back.parse_reset(modelswitch.HERE, 'resets 3pm (America/Chicago)', chi_now),
                1794344400 + 120,
            )
        # Missing tzdata / ZoneInfoNotFoundError and out-of-range offsets fall back gracefully to local time
        local_now = time.mktime((2026, 11, 10, 10, 0, 0, 0, 0, -1))
        local_3pm = time.mktime((2026, 11, 10, 15, 0, 0, 0, 0, -1)) + 120
        with mock.patch('zoneinfo.ZoneInfo', side_effect=zoneinfo.ZoneInfoNotFoundError('America/Chicago')):
            self.assertEqual(switch_back.parse_reset(modelswitch.HERE, 'resets 3pm (America/Chicago)', local_now), local_3pm)
        self.assertEqual(switch_back.parse_reset(modelswitch.HERE, 'resets 3pm (UTC+99)', local_now), local_3pm)


if __name__ == '__main__':
    unittest.main()
