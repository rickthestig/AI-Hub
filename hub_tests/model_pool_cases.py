"""Shared local inference (hub 1.191.0; MODEL-POOL of the roadmap's longer-term features; hubstore/model_pool.py, docs/model-pool.md).
Two consenting GPU hosts: compatible requests reuse one loaded model, a lost host's private work moves to another allowed local host or
waits, maintenance gives way to interactive work, and nothing goes to a cloud service. No computer: the discovery reports are given by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import model_pool as mp
from hubweb import operations
__all__=['ModelPoolTests']


class ModelPoolTests(unittest.TestCase):
    def setUp(self):
        self.t = tag()
        self.a = store.tokens_create('GPU box A ' + self.t)['id']; self.b = store.tokens_create('GPU box B ' + self.t)['id']
        self.pid = store.create_project('Private notes ' + self.t)['id']
        store.setup_route_rules_set(self.pid, data='no_cloud', computers=[self.a, self.b])
        for k in (self.a, self.b): self.report(k, time.time())
        for k in (self.a, self.b): store.model_pool_host_set(k, True)
        store.model_pool_settings_set(True)
        with store.connect() as c:   # earlier tests' pools leave nothing behind
            c.execute("UPDATE mp_requests SET state='cancelled' WHERE state IN ('waiting','placed') AND project<>?", (self.pid,))
        self.addCleanup(self.off)

    def off(self):
        store.model_pool_settings_set(False)
        with store.connect() as c:
            c.execute("UPDATE mp_hosts SET consent=0 WHERE computer IN (?,?)", (self.a, self.b))

    def report(self, key, at, models=('llama3:8b',)):
        rep = dict(gpus=[dict(vendor='nvidia', name='RTX', memory_mb=8000, shared=False)], gpu_containers=True,
                   services=[dict(kind='ollama', port=11434, models=list(models))], os='linux', arch='x86_64', cpus=8, memory_mb=32000, disk_free_gb=200)
        with store.connect() as c:
            c.execute('INSERT INTO setup_found(device,observed,report) VALUES(?,?,?) ON CONFLICT(device) DO UPDATE SET observed=excluded.observed,report=excluded.report',
                      (key, at, json.dumps(rep)))

    def test_two_requests_reuse_one_loaded_model(self):
        r1 = store.model_pool_request(self.pid, 'llama3:8b', False)
        r2 = store.model_pool_request(self.pid, 'llama3:8b', False)
        self.assertEqual(r1['state'], 'placed'); self.assertEqual(r2['host'], r1['host'])
        self.assertTrue(r1['private'])
        v = store.model_pool_view()
        host = next(h for h in v['hosts'] if h['computer'] == r1['host'])
        self.assertIn('llama3:8b', host['loaded'])
        missing = store.model_pool_request(self.pid, 'mistral:7b', True)
        self.assertEqual(missing['state'], 'waiting'); self.assertIn('never sent to a cloud service', missing['reason'])
        store.model_pool_done(r1['id']); store.model_pool_done(r2['id'])
        store.model_pool_cancel(missing['id'])
        # the board prefers a local route on a computer where the model is loaded
        with store.connect() as c:
            e = dict(id='x', agent='ollama', model='llama3:8b', target=r1['host'])
            self.assertEqual(mp.board_rank(c, dict(project=self.pid), e), 0)
            self.assertEqual(mp.board_rank(c, dict(project=self.pid), dict(e, model='mistral:7b')), 1)

    def test_a_lost_host_moves_private_work_or_it_waits(self):
        r = store.model_pool_request(self.pid, 'llama3:8b', True)
        first = r['host']; other = self.b if first == self.a else self.a
        self.report(first, time.time() - 3 * 3600)   # its reports stop: the host is gone
        self.assertEqual(store.model_pool_tick()['moved'], 1)
        with store.connect() as c: got = mp._req(c.execute('SELECT * FROM mp_requests WHERE id=?', (r['id'],)).fetchone())
        self.assertEqual((got['state'], got['host'], got['moved']), ('placed', other, 1))
        store.model_pool_cancel(r['id'])
        # only the lost host is allowed: the work waits, it never leaves the allowed computers or goes to a cloud service
        store.setup_route_rules_set(self.pid, data='no_cloud', computers=[first])
        r = store.model_pool_request(self.pid, 'llama3:8b', True)
        self.assertEqual(r['state'], 'waiting'); self.assertEqual(r['host'], '')
        self.assertIn('offline', r['reason']); self.assertIn('never sent to a cloud service', r['reason'])
        self.report(first, time.time())
        store.model_pool_tick()
        with store.connect() as c: got = mp._req(c.execute('SELECT * FROM mp_requests WHERE id=?', (r['id'],)).fetchone())
        self.assertEqual((got['state'], got['host']), ('placed', first))
        store.model_pool_cancel(r['id'])

    def test_maintenance_gives_way_and_consent_and_pause_count(self):
        store.model_pool_host_set(self.b, False)
        live = store.model_pool_request(self.pid, 'llama3:8b', True)
        self.assertEqual(live['host'], self.a)
        maint = store.model_pool_request(self.pid, 'llama3:8b', False)
        self.assertEqual(maint['state'], 'waiting'); self.assertIn('busy with interactive work', maint['reason'])
        store.model_pool_done(live['id']); store.model_pool_tick()
        with store.connect() as c: got = mp._req(c.execute('SELECT * FROM mp_requests WHERE id=?', (maint['id'],)).fetchone())
        self.assertEqual(got['host'], self.a)
        store.model_pool_cancel(maint['id'])
        with store.connect() as c: c.execute('INSERT OR REPLACE INTO setup_limits(computer,paused,updated) VALUES(?,1,?)', (self.a, time.time()))
        try:
            r = store.model_pool_request(self.pid, 'llama3:8b', True)
            self.assertEqual(r['state'], 'waiting'); self.assertIn('paused', r['reason'])
            store.model_pool_cancel(r['id'])
        finally:
            with store.connect() as c: c.execute('DELETE FROM setup_limits WHERE computer=?', (self.a,))
        store.model_pool_settings_set(False)
        self.assertEqual(store.model_pool_request(self.pid, 'llama3:8b', True)['reason'], 'the pool is off')
        for op in ('model_pool_settings_set', 'model_pool_host_set', 'model_pool_request', 'model_pool_view', 'model_pool_tick'):
            self.assertIn(op, operations.ADMIN)
        from hubstore import route_rules
        self.assertIn(mp.board_rank, route_rules.RANK_HOOKS)
