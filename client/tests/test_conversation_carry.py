"""Conversation carrying (aihubclient/conversation_carry.py, docs/conversation-carry.md): the sealing (X25519 against RFC 7748's vectors), the
cleaning, `send --with-conversation`, and a pickup that opens the conversation and carries it on. No network, no real agents; the hub's side
is tested in hub_tests/conversation_carry_cases.py."""
import base64
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import conversation_carry as cc


class CryptoTests(unittest.TestCase):
    def test_x25519_matches_rfc_7748(self):
        k = bytes.fromhex('a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4')
        u = bytes.fromhex('e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c')
        self.assertEqual(cc.x25519(k, u).hex(), 'c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552')
        alice = bytes.fromhex('77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a')
        bob = bytes.fromhex('5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb')
        self.assertEqual(cc.public_of(alice).hex(), '8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a')
        self.assertEqual(cc.public_of(bob).hex(), 'de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f')
        shared = '4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742'
        self.assertEqual(cc.x25519(alice, cc.public_of(bob)).hex(), shared)
        self.assertEqual(cc.x25519(bob, cc.public_of(alice)).hex(), shared)

    def test_sealing_opens_only_with_the_right_key_and_unchanged(self):
        key = os.urandom(32)
        blob = cc.seal(key, b'secret words' * 1000)
        self.assertNotIn(b'secret words', blob)
        self.assertEqual(cc.unseal(key, blob), b'secret words' * 1000)
        self.assertNotEqual(cc.seal(key, b'x'), cc.seal(key, b'x'))   # a new nonce each time
        bad = bytearray(blob)
        bad[30] ^= 1
        for b, k in ((bytes(bad), key), (blob, os.urandom(32)), (b'nope', key)):
            with self.assertRaises(ValueError):
                cc.unseal(k, b)
        self.assertEqual(cc.unseal(key, cc.seal(key, b'')), b'')
        private = os.urandom(32)
        wrapped = cc.wrap_key(key, cc._b64(cc.public_of(private)))
        self.assertEqual(cc.unwrap_key(wrapped, private), key)
        with self.assertRaises(ValueError):
            cc.unwrap_key(wrapped, os.urandom(32))
        with self.assertRaises(ValueError):
            cc.wrap_key(key, cc._b64(bytes(32)))   # a low-order point gives an all-zero secret


class CleanerTests(unittest.TestCase):
    def test_every_string_is_cleaned_and_lines_stay_json(self):
        from aihubclient import carry_redact
        cl = cc._Cleaner(carry_redact.redact, {'DB_PASSWORD': 'correct horse battery', 'TINY': 'abc'})
        line = json.dumps({'a': ['Authorization: Bearer abcdefgh12345\\"', {'b': 'use correct horse battery now'}], 'n': 5})
        out = cl.lines(line + '\nnot json sk-' + 'Q' * 30 + '\n\n')
        first, second = out.splitlines()
        row = json.loads(first)
        self.assertNotIn('abcdefgh12345', first)
        self.assertEqual(row['a'][1]['b'], 'use [secret DB_PASSWORD] now')
        self.assertEqual(row['n'], 5)
        self.assertEqual(second, 'not json [redacted]')
        self.assertEqual(cl.counts.get('secret DB_PASSWORD'), 1)
        self.assertNotIn('secret TINY', cl.counts)   # values under 4 characters are not replaced


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.root = self.base / 'demo'
        (self.root / '.aihub').mkdir(parents=True)
        aihub.save(self.root / '.aihub' / 'state.json', {'project': 'demo', 'revision': 3, 'manifest': {}})
        for p in (patch.object(aihub, 'report_conversations'), patch.object(aihub, 'CONFIG', self.base / 'config.json'),
                  patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(self.base / 'claude'), 'CODEX_HOME': str(self.base / 'codex')})):
            p.start()
            self.addCleanup(p.stop)
        aihub.save(self.base / 'config.json', {'url': 'http://unused.invalid', 'token': 'aih_unused'})


class SendTests(Base):
    def transcript(self, session='sess-1'):
        folder = self.base / 'claude' / 'projects' / cc.claude_folder_name(self.root)
        folder.mkdir(parents=True)
        path = folder / f'{session}.jsonl'
        path.write_text(json.dumps({'type': 'user', 'cwd': str(self.root), 'message': {'content': 'token=abcdefgh123'}}) + '\n', encoding='utf-8')
        aihub.save(self.root / '.aihub' / 'conversations.json', {'claude': {'session': session, 'at': time.time(), 'cwd': str(self.root), 'transcript': ''}})
        return path

    def run_send(self, argv, keys):
        calls = []
        def api(op, **kw):
            calls.append((op, kw))
            if op == 'get_project':
                return {'revision': 3}
            if op == 'handoff_create':
                return {'id': 'h1', 'project_name': 'Demo', 'revision': 3, 'to_label': 'Desk (computer)'}
            if op == 'handoff_conversation_keys':
                return keys
            if op == 'handoff_conversation_put':
                return {'saved': True, 'recipients': ['Desk']}
            return {}
        out = io.StringIO()
        with patch.object(aihub, 'api', side_effect=api), patch.object(aihub, 'api_opt', side_effect=lambda op, extra, **kw: api(op, **kw)), \
             patch.object(aihub, 'push'), patch.object(modelswitch, 'load_config', return_value={'chain': []}), contextlib.redirect_stdout(out):
            modelswitch.main(['send', '--to', 'desk', '--dir', str(self.root), *argv])
        return calls, out.getvalue()

    def test_send_without_the_flag_sends_no_conversation(self):
        self.transcript()
        calls, _ = self.run_send([], {})
        self.assertNotIn('handoff_conversation_keys', [c[0] for c in calls])

    def test_a_refusal_keeps_the_conversation_here(self):
        self.transcript()
        calls, out = self.run_send(['--with-conversation'], {'allowed': False, 'why': 'The project\'s owner has not turned on carrying', 'recipients': []})
        self.assertIn('stays here', out)
        self.assertNotIn('handoff_conversation_put', [c[0] for c in calls])

    def test_the_conversation_is_sealed_for_each_receiving_key(self):
        self.transcript()
        private = os.urandom(32)
        calls, out = self.run_send(['--with-conversation'], {'allowed': True, 'recipients': [{'device': 'k-desk', 'label': 'Desk', 'public': cc._b64(cc.public_of(private))}]})
        self.assertIn('goes with it', out)
        [put] = [kw for op, kw in calls if op == 'handoff_conversation_put']
        sealed = base64.b64decode(put['content'])
        self.assertEqual(hashlib.sha256(sealed).hexdigest(), put['sha256'])
        self.assertNotIn(b'abcdefgh123', sealed)
        import zlib
        payload = json.loads(zlib.decompress(cc.unseal(cc.unwrap_key(put['wrapped']['k-desk'], private), sealed)))
        self.assertEqual((payload['agent'], payload['session'], payload['root']), ('claude', 'sess-1', str(self.root)))
        self.assertNotIn('abcdefgh123', payload['text'])
        self.assertEqual(put['meta']['redacted'].get('password-like setting'), 1)

    def test_always_in_switch_json_sends_it_unless_told_not_to(self):
        self.transcript()
        keys = {'allowed': False, 'why': 'x', 'recipients': []}
        with patch.object(modelswitch, 'load_config', return_value={'chain': [], 'carry_conversations': 'always'}):
            calls = []
            def api(op, **kw):
                calls.append(op)
                return {'revision': 3} if op == 'get_project' else keys if op == 'handoff_conversation_keys' else {'id': 'h1', 'project_name': 'D', 'revision': 3, 'to_label': 'Desk'}
            with patch.object(aihub, 'api', side_effect=api), patch.object(aihub, 'api_opt', side_effect=lambda op, extra, **kw: api(op, **kw)), \
                 patch.object(aihub, 'push'), contextlib.redirect_stdout(io.StringIO()):
                modelswitch.main(['send', '--to', 'desk', '--dir', str(self.root)])
                self.assertIn('handoff_conversation_keys', calls)
                calls.clear()
                modelswitch.main(['send', '--to', 'desk', '--dir', str(self.root), '--without-conversation'])
                self.assertNotIn('handoff_conversation_keys', calls)


class PickupTests(Base):
    def handoff(self, payload, private, state='waiting'):
        key = os.urandom(32)
        import zlib
        sealed = cc.seal(key, zlib.compress(json.dumps(payload).encode()))
        got = {'agent': payload['agent'], 'wrapped': cc.wrap_key(key, cc._b64(cc.public_of(private))), 'content': base64.b64encode(sealed).decode(),
               'sha256': hashlib.sha256(sealed).hexdigest(), 'sender': 'Laptop', 'meta': {}}
        h = {'id': 'incoming-1', 'project': 'demo', 'project_name': 'Demo', 'from_label': 'Laptop', 'revision': 3, 'agent': 'codex', 'note': '',
             'created': time.time(), 'conversation': {'agent': payload['agent'], 'state': state, 'size': len(sealed)}}
        return h, got

    def pickup(self, h, got, *extra):
        conf = {'launch_mode': 'terminal', 'chain': []}
        detect = [(a, modelswitch.AGENTS[a], a) for a in ('claude', 'codex')]
        def api(op, **kw):
            return [h] if op == 'handoffs_pending' else got if op == 'handoff_conversation_get' else h
        out = io.StringIO()
        with patch.object(modelswitch, 'load_config', return_value=conf), patch.object(modelswitch, 'detect', return_value=detect), \
             patch.object(modelswitch, 'launch_kind', return_value='terminal'), patch.object(modelswitch, 'remember'), \
             patch.object(aihub, 'api', side_effect=api), patch.object(aihub, 'pull'), \
             patch.object(modelswitch, 'start_agent', return_value=0) as start, contextlib.redirect_stdout(out):
            modelswitch.main(['pickup', '--id', 'incoming-1', '--dir', str(self.root), *extra])
        return start, out.getvalue()

    def payload(self, agent='claude', session='carried-1'):
        old = '/home/someone/laptop/demo'
        lines = [{'type': 'user', 'cwd': old, 'message': {'content': f'open {old}/web/app.py'}}]
        return dict(format=cc.FORMAT, agent=agent, kind='file', session=session, name=f'rollout-2026-12-21T07-00-00-{session}.jsonl' if agent == 'codex' else f'{session}.jsonl',
                    root=old, folder='web', text='\n'.join(json.dumps(x) for x in lines) + '\n', made=time.time())

    def test_a_computer_that_does_not_accept_starts_a_new_conversation(self):
        h, got = self.handoff(self.payload(), os.urandom(32))
        start, out = self.pickup(h, got)
        self.assertIn('does not accept conversations', out)
        self.assertEqual(start.call_args.kwargs['session'], '')

    def test_the_carried_conversation_is_opened_installed_and_carried_on(self):
        (self.root / 'web').mkdir()
        with patch.object(aihub, 'api', return_value={'accepting': True}):
            cc.accept(modelswitch.HERE, True)
        private = cc.load_key(modelswitch.HERE)[0]
        h, got = self.handoff(self.payload(), private)
        start, out = self.pickup(h, got)
        self.assertIn('Carried over the claude conversation from Laptop', out)
        self.assertEqual(start.call_args.kwargs['session'], 'carried-1')   # the carried agent wins over the handoff's own hint (codex)
        self.assertEqual(start.call_args.args[3], self.root / 'web')
        dest = self.base / 'claude' / 'projects' / cc.claude_folder_name(self.root / 'web') / 'carried-1.jsonl'
        row = json.loads(dest.read_text(encoding='utf-8'))
        self.assertEqual(row['cwd'], str(self.root))
        self.assertEqual(row['message']['content'], f'open {self.root}/web/app.py')
        self.assertEqual(modelswitch.LAST_OPENED, 'Claude Code (terminal, carried conversation)')

    def test_codex_goes_to_its_sessions_folder_and_a_new_conversation_skips_it(self):
        with patch.object(aihub, 'api', return_value={}):
            cc.accept(modelswitch.HERE, True)
        private = cc.load_key(modelswitch.HERE)[0]
        h, got = self.handoff(self.payload('codex', 'c0dex-1'), private)
        start, _ = self.pickup(h, got)
        self.assertEqual(start.call_args.kwargs['session'], 'c0dex-1')
        self.assertEqual(len(list((self.base / 'codex' / 'sessions').glob('*/*/*/rollout-*c0dex-1.jsonl'))), 1)
        h, got = self.handoff(self.payload('codex', 'c0dex-2'), private)
        start, _ = self.pickup(h, got, '--new-conversation')
        self.assertEqual(start.call_args.kwargs['session'], '')
        self.assertEqual(list((self.base / 'codex' / 'sessions').glob('*/*/*/rollout-*c0dex-2.jsonl')), [])

    def test_a_damaged_or_foreign_conversation_is_not_used(self):
        with patch.object(aihub, 'api', return_value={}):
            cc.accept(modelswitch.HERE, True)
        h, got = self.handoff(self.payload(), os.urandom(32))   # sealed for another key
        start, out = self.pickup(h, got)
        self.assertIn('could not be opened', out)
        self.assertEqual(start.call_args.kwargs['session'], '')


class ExportImportTests(Base):
    def test_an_agent_with_export_and_import_commands(self):
        script = self.base / 'agent.py'
        script.write_text('import sys, json, pathlib\n'
                          'if sys.argv[1] == "export": print(json.dumps({"id": sys.argv[2], "dir": "%s", "note": "key sk-%s"}))\n'
                          'else: pathlib.Path("%s").write_text(pathlib.Path(sys.argv[2]).read_text())\n'
                          % (str(self.root), 'K' * 30, str(self.base / 'imported.json')), encoding='utf-8')
        spec = {'carry': {'export': [sys.executable, str(script), 'export', '{session}'], 'import': [sys.executable, str(script), 'import', '{file}']}}
        aihub.save(self.root / '.aihub' / 'conversations.json', {'mine': {'session': 'ses_1', 'at': time.time(), 'cwd': str(self.root)}})
        ms = modelswitch.HERE
        with patch.object(modelswitch, 'registry', return_value={'mine': spec}), patch.object(modelswitch, 'load_config', return_value={}):
            _agent, rec = cc.latest_record(ms, self.root)
            payload, summary = cc.package(ms, self.root, 'demo', 'mine', rec)
            self.assertNotIn('KKKK', payload['text'])
            other = self.base / 'elsewhere'
            other.mkdir()
            payload['root'] = str(self.root)
            cc.install(ms, other, payload)
        self.assertEqual(json.loads((self.base / 'imported.json').read_text())['dir'], str(other))


if __name__ == '__main__':
    unittest.main()
