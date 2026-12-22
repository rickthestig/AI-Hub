"""Recovery objectives by project (hub 1.190.0; CONTINUITY of the roadmap's longer-term features; hubstore/continuity.py, docs/continuity.md).
Losing the hub's host is rehearsed from the newest backup in a folder of its own: time to the first verified task and the last recoverable
save are measured, a stale controller's save is refused, and projects that would miss their targets are listed. Production is untouched."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import subprocess, time
import store
from hubstore import continuity
from hubweb import operations
__all__=['ContinuityTests']


class ContinuityTests(unittest.TestCase):
    def mine(self, st, pid): return next(p for p in st['projects'] if p['project'] == pid)

    def test_rehearse_measure_and_report_misses(self):
        t = tag()
        a = store.create_project('Billing ' + t)['id']; save(a, {'app.py': 'v1\n'}, 'first')
        b = store.create_project('Wiki ' + t)['id']; save(b, {'page.md': 'hi\n'}, 'first')
        store.continuity_set(a, 60, 2880); store.continuity_set(b, 60, 30)
        with unittest.mock.patch('subprocess.run', side_effect=subprocess.TimeoutExpired('python', 30)):
            store.backup_now(); failed = store.continuity_rehearse(30)
        self.assertFalse(failed['ok'])
        self.assertIn('the last rehearsal failed', self.mine(store.continuity_status(), a)['misses'])
        before = len(store.list_projects()) if hasattr(store, 'list_projects') else None
        r = store.continuity_rehearse(300)
        self.assertTrue(r['ok'], r['steps'])
        self.assertEqual([s['step'] for s in r['steps']], list(continuity.STEPS))
        self.assertTrue(r['stale_refused'])
        self.assertLess(r['first_task_seconds'], 300); self.assertGreaterEqual(r['first_task_seconds'], r['restore_seconds'])
        if before is not None: self.assertEqual(len(store.list_projects()), before)   # this hub's own data is never touched
        st = store.continuity_status()
        pa, pb = self.mine(st, a), self.mine(st, b)
        self.assertEqual(pa['state'], 'meets', pa)
        self.assertEqual(pa['measured']['recoverable_revision'], 1)
        self.assertIn('backups run every 24 h, longer than the 30 minute target', pb['misses'])
        self.assertIn('Wiki ' + t, st['at_risk'])
        save(a, {'app.py': 'v2\n'}, 'after the backup')   # a save the backup does not hold
        old = dict(store.backups_list()[0]); old['created'] = time.time() - 3 * 86400
        with unittest.mock.patch('hubstore.backups.backups_list', return_value=[old]):
            with store.connect() as c: c.execute('UPDATE checkpoints SET created=? WHERE project=? AND revision=1', (old['created'] - 60, a))
            pa = self.mine(store.continuity_status(), a)
        self.assertEqual(pa['measured']['revisions_at_risk'], 1)
        self.assertEqual(pa['state'], 'misses'); self.assertTrue(any('work at risk' in m for m in pa['misses']))
        store.continuity_clear(b)
        self.assertNotIn(b, [p['project'] for p in store.continuity_status()['projects']])

    def test_limits_and_wiring(self):
        p = store.create_project('Limits ' + tag())['id']
        for rto, rpo in ((0, 10), (10, 0), (20000, 10), (10, 50000), (True, 10), ('5', 10)):
            with self.assertRaises(ValueError): store.continuity_set(p, rto, rpo)
        for bad in (10, 2000, True):
            with self.assertRaises(ValueError): store.continuity_rehearse(bad)
        with self.assertRaises(ValueError): store.continuity_clear(p)
        from hubweb.portal_login import STEPUP
        self.assertIn('continuity_rehearse', STEPUP)
        for op in ('continuity_set', 'continuity_clear', 'continuity_status', 'continuity_rehearse'):
            self.assertIn(op, operations.ADMIN)
        self.assertIn('continuity_status', operations.UNAUDITED); self.assertNotIn('continuity_rehearse', operations.UNAUDITED)
