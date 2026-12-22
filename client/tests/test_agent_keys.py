"""aihub-1.56.0: each agent signs in with its own hub key (hub 1.115.0, hubstore/agent_keys.py). No network: the hub's answers are mocked."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


class AgentKeyTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        self.config = Path(self.dir.name) / 'config.json'
        self.config.write_text(json.dumps({'url': 'https://hub.test/ai', 'token': 'aih_computer', 'integrations': ['claude', 'codex']}))  # aihub:allow-secret (made-up test value)
        for name, value in (('CONFIG', self.config), ('AGENT_KEY_FOR', '')):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        p = patch.object(aihub, 'detected_agents', lambda: ['opencode:terminal']); p.start(); self.addCleanup(p.stop)
        p = patch.object(aihub, 'log', lambda *a, **k: None); p.start(); self.addCleanup(p.stop)

    def test_the_computer_key_is_used_until_the_agent_has_its_own(self):
        cfg = aihub.load(self.config)
        self.assertEqual(aihub.agent_token(cfg), 'aih_computer')
        self.assertEqual(aihub.agent_token(cfg, 'claude'), 'aih_computer')
        cfg['agent_keys'] = {'claude': {'id': 'ak_1', 'token': 'aih_claude'}}
        self.assertEqual(aihub.agent_token(cfg, 'claude'), 'aih_claude')
        self.assertEqual(aihub.agent_token(cfg, 'codex'), 'aih_computer')
        self.assertEqual(aihub.agent_token(cfg), 'aih_computer')
        with patch.object(aihub, 'AGENT_KEY_FOR', 'claude'), patch.object(aihub, 'fingerprint', lambda: 'f' * 64):
            self.assertEqual(aihub.auth_headers(cfg)['Authorization'], 'Bearer aih_claude')

    def test_which_agent_runs_this(self):
        self.assertEqual(aihub.hook_agent('claude-prompt'), 'claude'); self.assertEqual(aihub.hook_agent('opencode-status'), 'opencode'); self.assertEqual(aihub.hook_agent('codex'), 'codex')
        with patch.dict(os.environ, {'CLAUDECODE': '1'}, clear=True): self.assertEqual(aihub.agent_of_run(), 'claude')
        with patch.dict(os.environ, {'CLAUDECODE': '1', 'CODEX_THREAD_ID': 'x'}, clear=True): self.assertEqual(aihub.agent_of_run(), '')
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(aihub.agent_of_run('Codex'), 'codex'); self.assertEqual(aihub.agent_of_run('no way!'), ''); self.assertEqual(aihub.agent_of_run(), '')

    def test_ensure_asks_once_per_agent_and_keeps_the_keys(self):
        calls = []
        def api(op, **args):
            calls.append((op, args.get('agent')))
            return {'id': 'ak_' + args['agent'], 'agent': args['agent'], 'token': 'aih_' + args['agent']}
        with patch.object(aihub, 'api', api):
            self.assertEqual(aihub.agent_keys_ensure(), ['claude', 'codex', 'opencode'])
            self.assertEqual(aihub.agent_keys_ensure(), [])
        self.assertEqual([c[1] for c in calls], ['claude', 'codex', 'opencode'])
        keys = aihub.load(self.config)['agent_keys']
        self.assertEqual(keys['codex'], {'id': 'ak_codex', 'token': 'aih_codex'})
        self.assertEqual(aihub.load(self.config)['token'], 'aih_computer')

    def test_a_revoked_agent_waits_a_day_and_an_old_hub_is_left_alone(self):
        def refused(op, **args): raise RuntimeError("The owner revoked claude's key on this computer")
        with patch.object(aihub, 'api', refused):
            self.assertEqual(aihub.agent_keys_ensure(), [])
        later = aihub.load(self.config.with_name('agent-keys.json'))['later']
        self.assertEqual(sorted(later), ['claude', 'codex', 'opencode'])
        def old(op, **args): raise RuntimeError('Unknown operation')
        with patch.object(aihub, 'api', old):
            self.assertEqual(aihub.agent_keys_ensure(force=True), [])
        self.assertGreater(aihub.load(self.config.with_name('agent-keys.json'))['quiet_until'], 0)

    def test_an_agent_run_never_issues_keys(self):
        with patch.object(aihub, 'AGENT_KEY_FOR', 'claude'), patch.object(aihub, 'api', lambda *a, **k: self.fail('called the hub')):
            self.assertEqual(aihub.agent_keys_ensure(force=True), [])


if __name__ == '__main__':
    unittest.main()
