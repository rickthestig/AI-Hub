"""Delegation between independent hubs (hub 1.192.0; PEER-JOBS of the roadmap's longer-term features; hubstore/peer_jobs.py,
docs/peer-jobs.md). Both hubs are this test hub; the partner reaches the source over the real /api/rpc route (a TestClient stands in for the
network), so the job key's limits are the real ones."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import peer_hubs as ph
from hubweb import operations
__all__=['PeerJobsTests']


class PeerJobsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.http = TestClient(server.app, raise_server_exceptions=False)

    def setUp(self):
        self.t = tag()
        self.src = store.create_project('Payments ' + self.t)['id']
        save(self.src, {'app.py': 'def pay(): return 1\n', 'tests/test_app.py': 'assert True\n', 'secrets.yaml': 'token: abc\n', 'notes/plan.md': 'private plan\n'}, 'first')
        self.other = store.create_project('Other ' + self.t)['id']; save(self.other, {'x.txt': 'other\n'}, 'other')
        p = unittest.mock.patch.object(ph, '_peer_http', side_effect=self.transport); p.start(); self.addCleanup(p.stop)

    def transport(self, method, url, headers, body, allow_local):
        self.assertTrue(url.startswith('https://hub.test/ai/'), url)
        r = self.http.request(method, url[len('https://hub.test/ai'):], content=body, headers=headers)
        return r.status_code, r.content

    def offer(self, hours=4):
        return store.peer_job_create(self.src, 'Lab hub', ['app.py', 'tests/test_app.py'], 'Run the tests and report.',
                                     dict(fields=['passed', 'failures', 'summary'], max_bytes=2048), hours)

    def key_call(self, job, op, args):
        d = __import__('hubstore.peer_jobs', fromlist=['x'])._parse(job['code'])
        with store.connect() as c: fp = c.execute('SELECT fingerprint FROM pj_inbound WHERE remote=?', (job['id'],)).fetchone()[0]
        r = self.http.post('/api/rpc', json=dict(op=op, args=args), headers={'Authorization': 'Bearer ' + d['k'], 'X-AIHub-Fingerprint': fp})
        return r.status_code, r.json()

    def test_a_partner_runs_only_the_approved_files_and_the_source_reviews(self):
        job = self.offer()
        got = store.peer_job_accept(job['code'])
        self.assertEqual(got['files'], ['app.py', 'tests/test_app.py'])
        files = store.get_project(got['project'], history=False)['manifest']
        self.assertEqual(sorted(files), ['app.py', 'tests/test_app.py'])   # nothing else of the project crossed
        # the job's key lists no project, reads no file and cannot queue a deploy
        st, body = self.key_call(job, 'list_projects', {})
        self.assertEqual(st, 200); self.assertEqual(body if isinstance(body, list) else body.get('projects', []), [])
        self.assertEqual(self.key_call(job, 'read_file', dict(project_id=self.src, path='notes/plan.md'))[0], 403)
        self.assertEqual(self.key_call(job, 'task_create', dict(project_id=self.src, target='x', kind='sync'))[0] in (400, 403), True)
        self.assertIn(self.key_call(job, 'read_file', dict(project_id=self.other, path='x.txt'))[0], (403,))
        with self.assertRaises(ValueError): store.peer_job_submit(got['id'], dict(passed=True, extra=1))   # outside the contract, refused here first
        sent = store.peer_job_submit(got['id'], dict(passed=True, failures=0, summary='2 tests ran'))
        self.assertEqual(sent['state'], 'sent')
        # a second (duplicate) result is refused at the source and recorded
        st, body = self.key_call(job, 'peer_job_result', dict(job_id=job['id'], result=dict(passed=False, failures=1, summary='again')))
        self.assertEqual(st, 400); self.assertIn('already received', body['error'])
        mine = next(j for j in store.peer_jobs_list(self.src) if j['id'] == job['id'])
        self.assertEqual(mine['state'], 'received'); self.assertEqual(mine['result']['summary'], '2 tests ran')
        self.assertIn('refused', [e['kind'] for e in mine['events']])
        before = store.get_project(self.src, history=False)['revision']
        out = store.peer_job_review(job['id'], True, 'looks right', 'reports/lab-tests.json')
        self.assertEqual(out['published_revision'], before + 1)
        self.assertIn('2 tests ran', store.read_file(self.src, 'reports/lab-tests.json')['text'])

    def test_late_results_and_revoke_explain_what_left(self):
        job = self.offer()
        with store.connect() as c: c.execute('UPDATE pj_jobs SET expires=? WHERE id=?', (time.time() - 1, job['id']))
        with self.assertRaises(ValueError): store.peer_job_accept(job['code'])   # ended: nothing is handed over
        self.assertIn('Nothing had been fetched', store.peer_job_revoke(job['id'])['explain'])
        job = self.offer()
        got = store.peer_job_accept(job['code'])
        rv = store.peer_job_revoke(job['id'])
        self.assertIn('app.py, tests/test_app.py', rv['explain']); self.assertIn('cannot take those back', rv['explain'])
        self.assertEqual(len(rv['transferred']), 1)
        with self.assertRaises(ValueError): store.peer_job_submit(got['id'], dict(passed=True, failures=0, summary='late'))
        job = self.offer()
        got = store.peer_job_accept(job['code'])
        with store.connect() as c: c.execute('UPDATE pj_jobs SET expires=? WHERE id=?', (time.time() - 1, job['id']))
        with self.assertRaisesRegex(ValueError, 'ended'): store.peer_job_submit(got['id'], dict(passed=True, failures=0, summary='too late'))
        self.assertEqual(next(j for j in store.peer_jobs_list(self.src) if j['id'] == job['id'])['result'], None)

    def test_limits_and_wiring(self):
        with self.assertRaises(ValueError): store.peer_job_create(self.src, 'Lab', ['nope.py'], 'x', dict(fields=['ok']), 4)
        with self.assertRaises(ValueError): store.peer_job_create(self.src, 'Lab', ['app.py'], 'x', dict(fields=['bad name']), 4)
        with self.assertRaises(ValueError): store.peer_job_create(self.src, 'Lab', ['app.py'], 'x', dict(fields=['ok']), 100)
        with self.assertRaises(ValueError): store.peer_job_accept('aihub-share-1.abc')
        from hubweb.portal_login import STEPUP
        self.assertIn('peer_job_create', STEPUP); self.assertIn('peer_job_accept', STEPUP)
        self.assertIn('peer_job_fetch', operations.DEVICE); self.assertIn('peer_job_result', operations.DEVICE)
        for op in ('peer_job_create', 'peer_job_revoke', 'peer_job_review', 'peer_jobs_list', 'peer_job_accept', 'peer_job_submit'):
            self.assertIn(op, operations.ADMIN)
