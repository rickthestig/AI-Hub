"""Desired and actual environments (hub 1.189.0; DRIFT of the roadmap's longer-term features; hubstore/drift.py, docs/drift.md).
A changed network rule and an out-of-date worker are found, an exception is respected until it expires, secret text is left out, and the
corrected state is verified after the fix. No computer: its reports are given by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import worker_status
from hubstore import environments as env
from hubweb import operations
from hubweb.clients import client_version
__all__=['DriftTests']


def _leave_others(plan, mine):
    return {s['id']: (mine[s['subject'], s['kind']] if (s['subject'], s['kind']) in mine else 'leave') for s in plan['steps']}


class DriftTests(unittest.TestCase):
    def setUp(self):
        self.t = tag()
        self.pid = store.create_project('Drift app ' + self.t)['id']
        env.project_egress_set(self.pid, True, ['npm'], [])

    def mine(self, view, key='open'):
        return [f for f in view[key] if f['subject'] in (self.pid, 'box-' + self.t)]

    def test_a_changed_network_rule_with_an_expiring_exception(self):
        store.drift_baseline_set(self.pid)
        self.assertEqual(self.mine(store.drift_check()), [])
        env.project_egress_set(self.pid, True, ['npm'], ['files.example.com'])
        f = self.mine(store.drift_check())
        self.assertEqual([x['kind'] for x in f], ['network'])
        self.assertIn('now allows files.example.com', f[0]['text'])
        e = store.drift_exception_add('network', self.pid, 'a mirror for this week', 1)
        v = store.drift_check()
        self.assertEqual(self.mine(v), [])
        self.assertEqual([x['kind'] for x in self.mine(v, 'excepted')], ['network'])
        with store.connect() as c: c.execute('UPDATE dr_exceptions SET until=? WHERE id=?', (time.time() - 1, e['id']))
        self.assertEqual([x['kind'] for x in self.mine(store.drift_check())], ['network'])   # expired: it counts again
        plan = store.drift_plan()
        step = next(s for s in plan['steps'] if s['subject'] == self.pid)
        self.assertEqual(step['suggested'], 'restore')
        with store.connect() as c: self.assertIn('files.example.com', env.project_egress(c, self.pid)['allow'])
        done = store.drift_plan_decide(plan['id'], True, _leave_others(plan, {(self.pid, 'network'): 'restore'}))
        self.assertIn('put back', next(s for s in done['steps'] if s['subject'] == self.pid)['result'])
        with store.connect() as c: self.assertNotIn('files.example.com', env.project_egress(c, self.pid)['allow'])
        v = store.drift_check()
        self.assertEqual(self.mine(v), [])
        self.assertEqual([x['kind'] for x in self.mine(v, 'verified')], ['network'])
        with self.assertRaises(ValueError): store.drift_plan_decide(plan['id'], True)

    def test_an_out_of_date_worker_is_updated_and_verified(self):
        box = store.tokens_create('Docker worker ' + self.t)['id']
        now = time.time()
        with store.connect() as c:
            c.execute('UPDATE tokens SET info=?,last_seen=? WHERE id=?', (json.dumps(dict(hostname='box-' + self.t, client='aihub-1.10.0')), now, box))
            worker_status.record(c, box, dict(ready=True, reason='ready', profiles=['base'], cpus=4, memory_mb=8000, load=0.1, opencode_stack=True,
                                              worker_image=dict(tools=3, wanted=4, up_to_date=False),
                                              stack=dict(state='failed', version='abc', at=int(now), note='build failed: OPENAI_API_KEY=sk-live-SECRETVALUE123')), now)
        v = store.drift_check()
        kinds = sorted(x['kind'] for x in self.mine(v))
        self.assertIn('client', kinds); self.assertIn('worker_image', kinds)
        self.assertNotIn('SECRETVALUE', json.dumps(v))
        plan = store.drift_plan()
        mine = {('box-' + self.t, k): 'update' for k in kinds}
        store.drift_plan_decide(plan['id'], True, _leave_others(plan, mine))
        with store.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM tasks WHERE target=? AND kind='update' AND status='pending'", (box,)).fetchone()[0], 1)
        # no newer report yet: the findings stay open; after the update and rebuild the computer reports again
        self.assertTrue(self.mine(store.drift_check()))
        later = time.time() + 5
        with store.connect() as c:
            c.execute('UPDATE tokens SET info=?,last_seen=? WHERE id=?', (json.dumps(dict(hostname='box-' + self.t, client=client_version())), later, box))
            c.execute('DELETE FROM worker_status WHERE device=?', (box,))
            worker_status.record(c, box, dict(ready=True, reason='ready', profiles=['base'], cpus=4, memory_mb=8000, load=0.1, opencode_stack=True,
                                              worker_image=dict(tools=4, wanted=4, up_to_date=True)), later)
        v = store.drift_check()
        self.assertEqual(self.mine(v), [])
        self.assertEqual(sorted(x['kind'] for x in self.mine(v, 'verified')), kinds)

    def test_accept_decline_and_wiring(self):
        store.drift_baseline_set(self.pid)
        env.project_environment_set(self.pid, 'python')
        f = self.mine(store.drift_check())
        self.assertEqual([x['kind'] for x in f], ['profile'])
        plan = store.drift_plan()
        self.assertEqual(store.drift_plan_decide(plan['id'], False)['state'], 'declined')
        plan = store.drift_plan()
        store.drift_plan_decide(plan['id'], True, _leave_others(plan, {(self.pid, 'profile'): 'accept'}))
        self.assertEqual(self.mine(store.drift_check()), [])
        self.assertEqual(next(b for b in store.drift_get()['baselines'] if b['project'] == self.pid)['baseline']['profile'], 'python')
        with self.assertRaises(ValueError): store.drift_exception_add('network', self.pid, 'x', 1)
        with self.assertRaises(ValueError): store.drift_exception_add('network', self.pid, 'too long a wait', 31)
        from hubweb.portal_login import STEPUP
        self.assertIn('drift_plan_decide', STEPUP)
        for op in ('drift_baseline_set', 'drift_check', 'drift_get', 'drift_exception_add', 'drift_plan', 'drift_plan_decide'):
            self.assertIn(op, operations.ADMIN)
