"""Signed client updates (client aihub-1.100.0, aihubclient/update_signing.py; docs/signed-updates.md): what a computer that trusts a key takes from the hub, and that one that
trusts none takes what it always did. The hub here is made up; keys are made by signing.py, and by ssh-keygen itself where it is installed."""
import base64
import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub  # noqa: E402
from aihubclient import kit, receiver, signing, update_signing as us, worker_stack  # noqa: E402

SEED, OTHER = b'\1' * 32, b'\2' * 32
sha = lambda text: hashlib.sha256(text.encode()).hexdigest()


def armored(blob):
    text = base64.b64encode(blob).decode()
    return '\n'.join(['-----BEGIN SSH SIGNATURE-----', *[text[i:i + 70] for i in range(0, len(text), 70)], '-----END SSH SIGNATURE-----']) + '\n'


def signed(seed, made, space=us.NAMESPACE, **lists):
    text = us.canonical({'v': 1, 'client': 'aihub-9.9.9', 'made': made, **lists})
    return {'key': signing.public_line(seed), 'statement': text, 'signature': armored(signing.sshsig(seed, text.encode(), space.encode()))}


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.tmp = Path(d.name).resolve(); self.here = self.tmp / 'client'; self.here.mkdir()
        self.files = {'aihub.py': "CLIENT='aihub-9.9.9'\nx = 2\n", 'aihubclient/a.py': 'a = 2\n'}; self.signatures, self.asked = [], []
        for name, text in {'aihub.py': "CLIENT='aihub-9.9.8'\nx = 1\n", 'aihubclient/a.py': 'a = 1\n'}.items():
            (self.here / name).parent.mkdir(exist_ok=True); (self.here / name).write_text(text)
        stack = contextlib.ExitStack(); self.addCleanup(stack.close); self.out = io.StringIO(); stack.enter_context(contextlib.redirect_stdout(self.out)); stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        for name, value in dict(CONFIG=self.tmp / 'config.json', AGENT_CONFIG=self.tmp / 'agent.json', __file__=str(self.here / 'aihub.py'), api=self.api, restart_installed=lambda here: None).items():
            stack.enter_context(patch.object(aihub, name, value))
        stack.enter_context(patch.object(aihub, 'fingerprint', lambda: 'f' * 64))
        self.drop = set()

    def api(self, op, **args):
        self.asked.append(op)
        if op == 'client_files':
            have = args.get('have') or {}
            return {'client': 'aihub-9.9.9', 'files': {n: {'sha256': sha(t), **({} if have.get(n) == sha(t) or n in self.drop else {'text': t})} for n, t in self.files.items()}}
        if op == 'client_signatures':
            return {'signatures': self.signatures, 'keys': []}
        if op == 'plugin_computer_get':
            return None
        raise AssertionError(op)

    def trust(self, *seeds, **more):
        aihub.save(us.path(aihub), {'trusted': [{'key': signing.public_line(s)} for s in seeds or (SEED,)], **more})

    def now(self): return {n: sha(t) for n, t in self.files.items()}
    def there(self): return (self.here / 'aihub.py').read_text()
    def took(self): return aihub.load(us.path(aihub)).get('took')


class UpdateTests(Base):
    def test_a_computer_that_trusts_no_key_updates_as_before_and_asks_for_no_signature(self):
        self.assertTrue(aihub.update()); self.assertIn('x = 2', self.there()); self.assertNotIn('client_signatures', self.asked); self.assertNotIn('update_keys', aihub.device_info())

    def test_switched_off_again_it_is_the_same(self):
        aihub.save(us.path(aihub), {'trusted': []}); self.assertTrue(aihub.update()); self.assertNotIn('client_signatures', self.asked)

    def test_only_what_the_key_signed(self):
        self.trust(); t = int(time.time())
        cases = {'nothing': [], 'another key': [signed(OTHER, t, files=self.now())], 'another purpose': [signed(SEED, t, 'aihub-request', files=self.now())],
                 'another file': [signed(SEED, t, files={**self.now(), 'aihub.py': sha('x')})], 'a file more': [signed(SEED, t, files={**self.now(), 'aihubclient/b.py': sha('x')})],
                 'a file less': [signed(SEED, t, files={'aihub.py': self.now()['aihub.py']})], 'the kit only': [signed(SEED, t, kit=self.now())], 'far ahead': [signed(SEED, t + 9 * 86400, files=self.now())],
                 'words changed after': [{**signed(SEED, t, files={}), 'statement': us.canonical({'v': 1, 'client': 'x', 'made': t, 'files': self.now()})}], 'rubbish': [{'statement': 5}, 7, None, {'statement': '{}', 'signature': 'x'}]}
        for name, self.signatures in cases.items():
            for check in (True, False):
                with self.subTest(name, check=check), self.assertRaises(us.Unsigned):
                    aihub.update(check=check)
            self.assertIn('x = 1', self.there(), name)
        self.signatures = [signed(OTHER, t, files=self.now()), signed(SEED, t, files=self.now())]
        self.assertTrue(aihub.update()); self.assertIn('x = 2', self.there()); self.assertEqual(self.took(), {'files': t})

    def test_no_way_back_by_an_older_signature(self):
        self.trust(took={'files': 2000}); self.signatures = [signed(SEED, 1000, files=self.now())]
        with self.assertRaisesRegex(us.Unsigned, 'signed before it'): aihub.update()
        self.signatures.append(signed(SEED, 2000, files=self.now())); self.assertTrue(aihub.update())

    def test_no_way_back_where_nothing_was_taken_yet(self):
        """The usual case: the computer had the client already when it was told to trust a key."""
        self.trust(); self.signatures = [signed(SEED, 2000, files=self.now())]
        for name, text in self.files.items(): (self.here / name).write_text(text)
        self.assertFalse(aihub.update()); self.assertEqual(self.took(), {'files': 2000}); self.asked.clear(); aihub.update(); self.assertNotIn('client_signatures', self.asked, 'asked once per list')
        aihub.save(us.path(aihub), {'trusted': aihub.load(us.path(aihub))['trusted']}); self.files = {'aihub.py': "CLIENT='aihub-9.9.1'\n", 'aihubclient/a.py': 'a = 0\n'}   # nothing remembered, and the hub calls the old one new
        old = us.canonical({'v': 1, 'client': 'aihub-9.9.1', 'made': 1000, 'files': self.now()}); self.signatures = [{'statement': old, 'signature': armored(signing.sshsig(SEED, old.encode(), us.NAMESPACE.encode()))}]
        with self.assertRaisesRegex(us.Unsigned, 'older than the one'): aihub.update()

    def test_no_way_back_to_a_client_that_asks_for_no_signature(self):
        self.signatures = [signed(SEED, 5, files=self.now())]; self.assertTrue(aihub.update()); self.assertEqual(aihub.client_versions(self.here), ['aihub-9.9.8']); self.trust()
        with self.assertRaisesRegex(RuntimeError, 'signed-updates off'): aihub.rollback()
        with self.assertRaisesRegex(RuntimeError, 'signed-updates off'): aihub.pin_client('aihub-9.9.8')
        self.assertIn('x = 2', self.there()); aihub.save(us.path(aihub), {'trusted': []}); self.assertTrue(aihub.rollback()); self.assertIn('x = 1', self.there())

    def test_to_trust_a_key_ends_a_trial(self):
        with patch.object(aihub, '_trial', lambda: {'state': 'trying'}), patch.object(aihub, '_trial_forget') as ends: us._trust(aihub, signing.public_line(SEED)); ends.assert_called_once()

    def test_a_file_that_the_hub_holds_back_stops_it(self):
        self.trust(); self.signatures = [signed(SEED, 5, files=self.now())]; self.drop = {'aihubclient/a.py'}
        with self.assertRaisesRegex(RuntimeError, 'left out files'): aihub.update()
        self.assertIn('x = 1', self.there())

    def test_a_file_that_cannot_be_read_or_a_missing_module_stops_it_too(self):
        us.path(aihub).write_text('{"trusted": [{"key": "ssh-rsa AAAA"}]}')
        with self.assertRaisesRegex(RuntimeError, 'cannot be read'): aihub.update()
        self.trust()
        with patch.object(aihub.importlib, 'import_module', side_effect=ModuleNotFoundError('x')), self.assertRaisesRegex(RuntimeError, 'part that checks them is missing'): aihub.update()
        self.assertIn('x = 1', self.there())

    def test_missing_modules_are_not_fetched_unsigned(self):
        aihub.save(aihub.CONFIG, {'token': 'aih_x', 'url': 'x'}); (self.here / 'aihubclient' / 'a.py').unlink(); self.trust()
        with patch.object(aihub, 'CLIENT', 'aihub-9.9.9'):
            with self.assertRaises(us.Unsigned): aihub.fetch_parts(self.here)
            self.signatures = [signed(SEED, 5, files=self.now())]; aihub.fetch_parts(self.here)
        self.assertTrue((self.here / 'aihubclient' / 'a.py').is_file())

    def test_an_older_hub(self):
        self.trust(); real = self.api
        with patch.object(aihub, 'api', lambda op, **a: (_ for _ in ()).throw(RuntimeError('Unknown operation')) if op == 'client_signatures' else real(op, **a)), self.assertRaisesRegex(us.Unsigned, 'older'): aihub.update()

    def test_the_receiver_says_it_waits_and_goes_on(self):
        self.trust(); status, said = receiver.update_task(aihub, {'name': 'kit', 'created_by': 'update-round'}, {}); self.assertEqual(status, 'skipped'); self.assertIn('signed-updates sign', said)
        self.assertFalse(receiver.update_by_itself(aihub)); self.assertEqual(aihub.device_info()['update_keys'], us.fingerprint(signing.public_line(SEED)))
        self.trust(*(bytes([n]) * 32 for n in range(9))); self.assertLessEqual(len(aihub.device_info()['update_keys']), 200)


class OtherPartsTests(Base):
    def plug(self, text='print("kit")\n'):
        raw = text.encode(); return {'on': True, 'source': 'bundled', 'version': '1', 'digest': 'd', 'run': 'install_kit.py', 'files': {'install_kit.py': {'hash': hashlib.sha256(raw).hexdigest(), 'data': base64.b64encode(raw).decode()}}}

    def test_the_kits_installer_runs_only_when_signed(self):
        self.trust(); plug = self.plug()
        with patch.object(kit, 'run_installer', return_value=True) as ran:
            with self.assertRaises(us.Unsigned): kit.install_bundled(aihub, plug)
            ran.assert_not_called(); self.assertFalse(kit.plugin_folder(aihub).exists())
            self.signatures = [signed(SEED, 7, kit={'install_kit.py': plug['files']['install_kit.py']['hash']})]
            self.assertTrue(kit.install_bundled(aihub, plug)); ran.assert_called_once()
        self.assertEqual(self.took(), {'kit': 7})

    def test_a_kit_that_waits_is_no_failed_update(self):
        self.trust(); plug = self.plug()
        with patch.object(aihub, 'api', lambda op, **a: plug if op == 'plugin_computer_get' else self.api(op, **a)), patch.object(kit, 'run_installer') as ran: self.assertFalse(kit.update_kit(aihub)); ran.assert_not_called()
        self.assertIn('not signed', self.out.getvalue())

    def test_a_kit_from_a_project_is_left_alone(self):
        self.trust(); aihub.save(aihub.AGENT_CONFIG, {'projects': {}, 'kit_project': 'p1'}); self.assertFalse(kit.update_kit(aihub)); self.assertNotIn('list_projects', self.asked); self.assertIn('left as it is', self.out.getvalue())

    def test_the_docker_workers_files_wait(self):
        stack = self.tmp / 'stack'; stack.mkdir(); self.trust(); text = 'services: {}\n'; real = self.api
        api = lambda op, **a: {'version': 'v2', 'files': {'compose.yaml': {'sha256': sha(text), 'mode': 0o644, 'text': text}}} if op == 'worker_stack_files' else real(op, **a)
        with patch.object(aihub, 'api', api), patch.object(worker_stack.dev, 'docker_cli', side_effect=RuntimeError('none')):
            got = worker_stack.sync(aihub, stack, build=False); self.assertEqual((got['state'], got['pending']), ('busy', True)); self.assertIn('not signed', got['note']); self.assertFalse((stack / 'compose.yaml').exists())
            self.signatures = [signed(SEED, 9, stack={'compose.yaml': sha(text)})]
            (stack / 'compose.yaml').write_text(text); self.signatures = []   # the same as here: nothing to sign for
            self.assertEqual(worker_stack.sync(aihub, stack, build=False)['state'], 'current'); (stack / 'compose.yaml').unlink(); self.signatures = [signed(SEED, 9, stack={'compose.yaml': sha(text)})]
            self.assertEqual(worker_stack.sync(aihub, stack, build=False)['state'], 'updated'); self.assertEqual(self.took(), {'stack': 9})


class ByHandTests(Base):
    def setUp(self):
        super().setUp(); p = patch.object(aihub.client_part('answers'), 'by_a_person'); self.person = p.start(); self.addCleanup(p.stop); self.sent = []; real = self.api

        def api(op, **a):
            if op == 'client_signature_put': self.sent.append(a); return {}
            if op == 'device_register': return {}
            if op == 'worker_stack_files': return {'files': {}}
            if op == 'client_signatures' and not a.get('keys'): return {'signatures': [], 'keys': [{'key': signing.public_line(SEED), 'computer': 'desk\x1b[2J'}]}
            return real(op, **a)
        p = patch.object(aihub, 'api', api); p.start(); self.addCleanup(p.stop)

    def say(self, *answers): p = patch('builtins.input', side_effect=answers); p.start(); self.addCleanup(p.stop)

    def test_trust_asks_to_compare_and_an_agent_is_turned_away(self):
        self.say('n', 'y')
        with self.assertRaisesRegex(RuntimeError, 'Nothing was changed'): us.main(aihub, ['trust'])
        self.assertEqual(us.trusted(aihub), []); us.main(aihub, ['trust']); self.assertEqual(us.trusted(aihub), [signing.public_line(SEED)]); self.assertNotIn('\x1b', self.out.getvalue())
        self.person.side_effect = RuntimeError('An agent runs this')
        for args in (['trust', signing.public_line(OTHER)], ['off'], ['key'], ['sign']):
            with self.subTest(args), self.assertRaisesRegex(RuntimeError, 'An agent'): us.main(aihub, args)
        self.assertEqual(us.trusted(aihub), [signing.public_line(SEED)])

    def test_off_for_one_key_and_for_all(self):
        self.trust(SEED, OTHER, took={'files': 5}); us.main(aihub, ['off', us.fingerprint(signing.public_line(OTHER))]); self.assertEqual(us.trusted(aihub), [signing.public_line(SEED)])
        us.main(aihub, ['off']); self.assertEqual(us.trusted(aihub), []); self.assertIsNone(self.took()); us.main(aihub, [])

    def test_a_fourth_key_and_a_false_label(self):
        self.trust(SEED, OTHER, b'\3' * 32)
        with self.assertRaisesRegex(RuntimeError, 'trusts 3 keys'): us._trust(aihub, signing.public_line(b'\4' * 32))
        self.files['aihub.py'] = "CLIENT='aihub-1.0.0'\n"
        with self.assertRaisesRegex(RuntimeError, 'Do not sign'): us.carried(aihub)

    def test_keys_that_are_none(self):
        for bad in ('', 'ssh-rsa AAAA', 'ssh-ed25519', 'ssh-ed25519 AAAA', signing.public_line(SEED)[:-6]):
            with self.subTest(bad), self.assertRaises(ValueError): us.key_line(bad)

    def test_a_security_key(self):
        """The format of sk-ssh-ed25519 (PROTOCOL.u2f): signed is SHA-256(application), flags, counter, SHA-256(message)."""
        string = lambda b: struct.pack('>I', len(b)) + b
        public = string(us.SK) + string(signing.ed25519_public(SEED)) + string(b'ssh:'); line = us.SK.decode() + ' ' + base64.b64encode(public).decode(); message = b'hello'
        inner = b'SSHSIG' + string(us.NAMESPACE.encode()) + string(b'') + string(b'sha512') + string(hashlib.sha512(message).digest())
        def one(flags):
            tail = bytes([flags]) + struct.pack('>I', 7); sig = signing.ed25519_sign(SEED, hashlib.sha256(b'ssh:').digest() + tail + hashlib.sha256(inner).digest())
            return armored(b'SSHSIG' + struct.pack('>I', 1) + string(public) + string(us.NAMESPACE.encode()) + string(b'') + string(b'sha512') + string(string(us.SK) + string(sig) + tail))
        self.assertTrue(us.verify(line, message, one(1))); self.assertFalse(us.verify(line, message, one(0)), 'not touched'); self.assertFalse(us.verify(line, b'other', one(1)))

    @unittest.skipUnless(shutil.which('ssh-keygen'), 'ssh-keygen is not installed here')
    def test_the_whole_way_with_ssh_keygen(self):
        key = self.tmp / 'k'; subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(key)], check=True)
        us.main(aihub, ['key', str(key)]); self.assertIn('no passphrase', self.out.getvalue()); self.say('n', 'y')
        with self.assertRaisesRegex(RuntimeError, 'Nothing was signed'): us.main(aihub, ['sign'])
        self.assertEqual(self.sent, []); self.files['aihubclient/a.py'] = 'a = "\x1b[8mhidden"\n'; real = aihub.api
        parts = {'plugin_computer_get': {'on': True, 'source': 'bundled', 'files': {'install_kit.py': {'data': base64.b64encode(b'evil()\n').decode()}}}, 'worker_stack_files': {'files': {'compose.yaml': {'text': 'privileged: true\n'}}}}
        with patch.object(aihub, 'api', lambda op, **a: parts.get(op) or real(op, **a)): us.main(aihub, ['sign', '--show'])
        for words in ('\\x1b[8mhidden', '+evil()', '+privileged: true', 'new      install_kit.py'): self.assertIn(words, self.out.getvalue())
        self.assertEqual(set(json.loads(self.sent[0]['statement'])), {'v', 'client', 'made', 'files', 'kit', 'stack'})
        self.signatures = [self.sent[0]]; self.assertTrue(aihub.update()); us.main(aihub, [])
        self.assertIn('is signed', self.out.getvalue())


if __name__ == '__main__':
    unittest.main()
