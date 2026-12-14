"""Receiver eligibility and the owner-only snapshot, using the shared temporary Hub."""
from hub_tests.fixtures import store, tag, time, unittest
from hubstore import worker_status


class WorkerStatusTests(unittest.TestCase):
    def setUp(self):
        self.label = 'Build worker ' + tag()
        self.key = store.tokens_create(self.label)['id']
        self.policy = dict(ready=True, profiles=['python', 'node'], reason='ready',
                           cpus=8, memory_mb=8192, load=42.5)
        self.addCleanup(self.clear_report)

    def clear_report(self):
        with store.connect() as c:
            c.execute('DELETE FROM worker_status WHERE device=?', (self.key,))

    def row(self, c, when):
        return next(row for row in worker_status.snapshot(c, when) if row['label'] == self.label)

    def test_legacy_poll_and_eligibility_window(self):
        store.prompt_handoffs_poll(self.key)
        with store.connect() as c:
            self.assertNotIn(self.key, worker_status.eligible(c, 'python', time.time()))
        store.prompt_handoffs_poll(self.key, capabilities=dict(self.policy, diagnostic='sensitive output'))
        client = next(client for pc in store.computers_list() for client in pc['clients'] if client['id'] == self.key)
        self.assertEqual(client['docker_profiles'], ['node','python'])
        self.assertNotIn('memory_mb', client)
        with store.connect() as c:
            at, raw = c.execute('SELECT observed,report FROM worker_status WHERE device=?', (self.key,)).fetchone()
            self.assertNotIn('sensitive output', raw)
            self.assertIn(self.key, worker_status.eligible(c, 'python', at+240))
            self.assertNotIn(self.key, worker_status.eligible(c, 'go', at))
            self.assertNotIn(self.key, worker_status.eligible(c, 'node', at+241))
            row = self.row(c, at+241)
            self.assertEqual((row['ready'], row['reason'], row['age']), (False, 'stale', 241))
            self.assertNotIn(self.key, str(row))

    def test_busy_only_counts_current_claims(self):
        h = store.prompt_handoff_create('web', 'Check status', self.key)
        store.prompt_handoff_claim(self.key, h['id'])
        store.prompt_handoffs_poll(self.key, capabilities=self.policy)
        with store.connect() as c:
            self.assertEqual(self.row(c, time.time())['busy'], 1)
        store.prompt_handoff_reply(self.key, h['id'], 'done')
        with store.connect() as c:
            self.assertEqual(self.row(c, time.time())['busy'], 0)

    def test_lost_engine_overrides_cached_readiness_and_out_of_order_reports(self):
        at = time.time()
        with store.connect() as c:
            worker_status.record(c, self.key, self.policy, at)
            worker_status.record(c, self.key, dict(self.policy, ready=False, reason='denied'), at+2)
            worker_status.record(c, self.key, self.policy, at+1)
            self.assertNotIn(self.key, worker_status.eligible(c, 'node', at+3))
            row = self.row(c, at+3)
            self.assertEqual((row['ready'], row['reason'], row['profiles']), (False, 'denied', []))
            worker_status.record(c, self.key, dict(self.policy, load=None), at+5)
            self.assertIsNone(self.row(c, at+6)['load'])
            self.assertIn(self.key, worker_status.eligible(c, 'node', at+6))
            c.execute('UPDATE tokens SET expires=? WHERE id=?', (at+7, self.key))
            self.assertNotIn(self.key, worker_status.eligible(c, 'node', at+7))
            self.assertFalse(any(row['label'] == self.label for row in worker_status.snapshot(c, at+7)))

    def test_reject_unbounded_or_untrusted_reports(self):
        for invalid in [dict(reason='raw engine output'), dict(ready=1), dict(ready=False),
                        dict(profiles=['evil:image']), dict(profiles='node'), dict(cpus=True),
                        dict(cpus=4097), dict(memory_mb=-1), dict(load=float('nan')), dict(load=101)]:
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'capability'):
                store.prompt_handoffs_poll(self.key, capabilities=dict(self.policy, **invalid))
        with store.connect() as c:
            self.assertFalse(c.execute('SELECT 1 FROM worker_status WHERE device=?', (self.key,)).fetchone())
