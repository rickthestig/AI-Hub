"""Disconnected review and planning (hub 1.194.0; OFFLINE of the roadmap's longer-term features; hubstore/offline.py, docs/offline.md).
A task edited offline while the hub changes it: two reconnects, one conflict resolved once; revoked access discards drafts unsent; an
approval is never replayed."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time
import store
from hubweb import operations
__all__=['OfflineTests']


def did(): return 'd-' + tag() + tag()


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.t = tag()
        self.p = store.create_project('Roadmap ' + self.t)['id']; save(self.p, {'notes.md': 'hello\n'}, 'first notes')
        self.other = store.create_project('Elsewhere ' + self.t)['id']
        self.task = store.board_task_add('Write the launch email', 'Draft it for the list.', project_id=self.p, kind='task')['id']
        self.dev = store.offline_device_add('Laptop', [self.p])['id']

    def pack_task(self):
        pack = store.offline_pack(self.dev)
        self.assertEqual([p['id'] for p in pack['projects']], [self.p])
        return next(t for t in pack['projects'][0]['tasks'] if t['id'] == self.task)

    def test_pack_holds_summaries_only(self):
        pack = store.offline_pack(self.dev)
        text = str(pack)
        self.assertIn('Write the launch email', text); self.assertNotIn('hello', text)   # no file contents
        self.assertNotIn(self.other, text)

    def test_offline_edit_against_a_changed_task_reconnect_twice_resolve_once(self):
        mine = self.pack_task()
        time.sleep(0.01)
        store.board_task_set(self.task, title='Write the launch email (hub)')   # the hub changes it meanwhile
        q = [dict(id=did(), kind='task_edit', project=self.p, task=self.task, base_version=mine['version'], fields=dict(title='Launch email, offline edit')),
             dict(id=did(), kind='comment', project=self.p, text='Read on the train: looks good.'),
             dict(id=did(), kind='plan', project=self.p, title='Plan the follow-up post')]
        first = store.offline_sync(self.dev, q)['results']
        self.assertEqual([r['outcome'] for r in first], ['conflict', 'applied', 'applied'])
        again = store.offline_sync(self.dev, q)['results']   # a second reconnect sends the same queue
        self.assertEqual([r['outcome'] for r in again], ['conflict', 'applied', 'applied']); self.assertTrue(all(r.get('again') for r in again))
        cid = first[0]['detail']['conflict']; self.assertEqual(again[0]['detail']['conflict'], cid)
        open_ = [c for c in store.offline_devices()['conflicts'] if c['draft'] == q[0]['id']]
        self.assertEqual(len(open_), 1)
        store.offline_resolve(cid, 'mine')
        self.assertEqual(store.board_task_get('web', self.task)['title'], 'Launch email, offline edit')
        with self.assertRaises(ValueError): store.offline_resolve(cid, 'theirs')   # resolved once
        notes = [e for e in store.scratchpad_read(self.p)['entries'] if 'Read on the train' in e['text']]
        self.assertEqual(len(notes), 1)   # sent once, however often the queue was
        plan = next(x for x in store.offline_devices()['plans'] if x['project'] == self.p)
        self.assertEqual(store.board_task_get('web', store.offline_plan_start(plan['id'])['task'])['title'], 'Plan the follow-up post')

    def test_an_unchanged_task_takes_the_edit(self):
        mine = self.pack_task()
        r = store.offline_sync(self.dev, [dict(id=did(), kind='task_edit', project=self.p, task=self.task, base_version=mine['version'], fields=dict(priority=1))])['results'][0]
        self.assertEqual(r['outcome'], 'applied'); self.assertEqual(store.board_task_get('web', self.task)['priority'], 1)
        r = store.offline_sync(self.dev, [dict(id=did(), kind='task_edit', project=self.p, task=self.task, base_version=mine['version'], fields=dict(status='done'))])['results'][0]
        self.assertEqual(r['outcome'], 'refused')

    def test_revoked_access_discards_and_approvals_never_replay(self):
        q = [dict(id=did(), kind='comment', project=self.other, text='not allowed here')]
        self.assertEqual(store.offline_sync(self.dev, q)['results'][0]['outcome'], 'discarded')
        appr = store.offline_sync(self.dev, [dict(id=did(), kind='approval', project=self.p, target='change:1')])['results'][0]
        self.assertEqual(appr['outcome'], 'refused'); self.assertIn('not replayed', appr['detail'])
        mine = self.pack_task()
        store.offline_device_set(self.dev, revoke=True)
        q = [dict(id=did(), kind='task_edit', project=self.p, task=self.task, base_version=mine['version'], fields=dict(title='should not land'))]
        r = store.offline_sync(self.dev, q)['results'][0]
        self.assertEqual(r['outcome'], 'discarded'); self.assertIn('not sent', r['detail'])
        self.assertNotEqual(store.board_task_get('web', self.task)['title'], 'should not land')
        with self.assertRaises(ValueError): store.offline_pack(self.dev)

    def test_wiring(self):
        from hubweb.portal_login import STEPUP
        self.assertIn('offline_device_add', STEPUP)
        for op in ('offline_device_add', 'offline_device_set', 'offline_devices', 'offline_pack', 'offline_sync', 'offline_resolve', 'offline_plan_start'):
            self.assertIn(op, operations.ADMIN)
        with self.assertRaises(ValueError): store.offline_device_add('x', [])
        self.assertEqual(store.offline_sync(self.dev, [dict(id='short', kind='comment')])['results'][0]['outcome'], 'refused')
        with self.assertRaises(ValueError): store.offline_resolve('odc_none', 'mine')
