"""A Codex sign-in of the worker's own (hub 1.140.0, client aihub-1.70.0; hubstore/plan_signins.py, docs/plan-signins.md): an owner asks a
Docker worker computer to run `codex login --device-auth`; the link and one-time code show in the portal; the auth.json that login wrote
becomes the next version of CODEX_AUTH_JSON and ends any task's hold on the old copy."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store, server
from hubstore import plan_signins as ps, access, admins
from hubstore.policy import Forbidden
from hubweb import operations, portal_login
from hub_tests.opencode_setup_cases import _Base
from hub_tests.plan_signins_cases import auth, clear_holds
__all__ = ['PlanLoginTests']

URL = 'https://auth.openai.com/codex/device'


def report(k, stack=True):
    store.prompt_handoffs_poll(k, capabilities=dict(ready=True, profiles=['python'], reason='ready', cpus=4, memory_mb=4096, load=1.0,
                                                    opencode_stack=stack))


def clear_logins():
    with store.connect() as c:
        c.execute('DELETE FROM plan_signin_logins')
        c.execute("DELETE FROM tasks WHERE kind='plan_login'")
        c.execute('DELETE FROM worker_status')


class PlanLoginTests(_Base):
    def setUp(self):
        super().setUp(); clear_holds(); clear_logins(); self.addCleanup(clear_logins); self.addCleanup(clear_holds)
        self.k = store.tokens_create('plan login ' + tag())['id']

    def start(self, **kw):
        report(self.k)
        return store.plan_signin_login_start(**kw)

    def test_needs_a_docker_worker(self):
        with self.assertRaisesRegex(ValueError, 'Docker worker'):
            store.plan_signin_login_start()
        report(self.k, stack=False)
        with self.assertRaisesRegex(ValueError, 'Docker worker'):
            store.plan_signin_login_start()
        with self.assertRaisesRegex(ValueError, 'device code'):
            store.plan_signin_login_start(engine='claude')

    def test_device_code_flow_saves_a_new_version(self):
        store.opencode_key_put('CODEX_AUTH_JSON', auth('old-refresh-0123456789'))
        got = self.start()
        self.assertEqual(got['state'], 'queued')
        claimed = store.tasks_claim(self.k)
        self.assertEqual([(t['kind'], t['name']) for t in claimed], [('plan_login', got['id'])])
        with self.assertRaisesRegex(ValueError, 'auth.openai.com'):
            store.plan_signin_login_report(self.k, got['id'], 'waiting', url='https://evil.example/x', code='ABCD-1234')
        with self.assertRaisesRegex(ValueError, 'one-time code'):
            store.plan_signin_login_report(self.k, got['id'], 'waiting', url=URL, code='not a code')
        self.assertEqual(store.plan_signin_login_report(self.k, got['id'], 'waiting', url=URL, code='ABCD-12345')['state'], 'waiting')
        view = store.plan_signin_login_get()['login']
        self.assertEqual((view['state'], view['url'], view['code']), ('waiting', URL, 'ABCD-12345'))
        with store.connect() as c:   # a task held the old copy: the new sign-in ends that hold so a late renewal is refused
            c.execute('INSERT INTO plan_signin_holds(account,name,handoff,device,since,until) VALUES(?,?,?,?,?,?)',
                      (':hub', 'CODEX_AUTH_JSON', 'h1', self.k, time.time(), time.time() + 600))
        with self.assertRaisesRegex(ValueError, 'auth.json'):
            store.plan_signin_login_report(self.k, got['id'], 'done', value='{"tokens":{}}')
        out = store.plan_signin_login_report(self.k, got['id'], 'done', value=auth('new-refresh-0123456789'))
        self.assertEqual(out, dict(saved=2))
        view = store.plan_signin_login_get(got['id'])['login']
        self.assertEqual((view['state'], view['version']), ('done', 2)); self.assertNotIn('code', view)
        with store.connect() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM plan_signin_holds WHERE name='CODEX_AUTH_JSON'").fetchone())
            note = c.execute("SELECT note,by FROM opencode_keys WHERE name='CODEX_AUTH_JSON' AND version=2").fetchone()
        self.assertIn('device code', note['note']); self.assertTrue(note['by'].startswith('computer:'))
        self.assertEqual(store.plan_signin_login_report(self.k, got['id'], 'waiting', url=URL, code='ABCD-1234')['state'], 'done')

    def test_cancel_expire_and_a_newer_one(self):
        first = self.start()
        second = store.plan_signin_login_start()
        self.assertEqual(store.plan_signin_login_get(first['id'])['login']['state'], 'cancelled')
        with store.connect() as c:
            self.assertEqual(c.execute("SELECT status FROM tasks WHERE kind='plan_login' AND name=?", (first['id'],)).fetchone()[0], 'skipped')
        store.plan_signin_login_cancel(second['id'])
        self.assertTrue(store.plan_signin_login_report(self.k, second['id'], 'waiting', url=URL, code='ABCD-1234')['cancelled'])
        with self.assertRaisesRegex(ValueError, 'not waiting'):
            store.plan_signin_login_cancel(second['id'])
        third = store.plan_signin_login_start()
        with store.connect() as c:
            c.execute('UPDATE plan_signin_logins SET expires=? WHERE id=?', (time.time() - 1, third['id']))
        self.assertEqual(store.plan_signin_login_get()['login']['state'], 'expired')
        fourth = store.plan_signin_login_start()
        self.assertEqual(store.plan_signin_login_report(self.k, fourth['id'], 'failed', message='Device code login is not enabled')['state'], 'failed')
        self.assertIn('not enabled', store.plan_signin_login_get()['login']['message'])

    def test_only_the_asked_computer_and_never_a_person_or_agent(self):
        got = self.start()
        other = store.tokens_create('plan login other ' + tag())['id']
        with self.assertRaises(Forbidden):
            store.plan_signin_login_report(other, got['id'], 'waiting', url=URL, code='ABCD-1234')
        with self.assertRaises(Forbidden):
            store.plan_signin_login_report('web', got['id'], 'done', value=auth())
        with self.assertRaisesRegex(ValueError, 'terminal'):
            store.plan_signin_login_report(self.k, '', 'waiting', url=URL, code='ABCD-1234')
        out = store.plan_signin_login_report(self.k, '', 'done', value=auth('terminal-refresh-0123456789'))   # aihub.py plan-login
        self.assertEqual(out['saved'], 1)
        with self.assertRaises(Forbidden):
            store.plan_signin_login_start(_actor=dict(role='security', user='u', name='n', key='k'))

    def test_registered(self):
        for op in ('plan_signin_login_start', 'plan_signin_login_get', 'plan_signin_login_cancel'):
            self.assertIn(op, operations.ADMIN); self.assertIn(op, admins.ADMIN_ACTOR_OPS)
            self.assertFalse(admins.admin_may('security', op))
        self.assertIn('plan_signin_login_start', portal_login.STEPUP)
        op = 'plan_signin_login_report'
        self.assertIn(op, operations.DEVICE); self.assertIn(op, server.COMPUTER_ONLY); self.assertIn(op, access.READ_OPS)
        self.assertNotIn(op, operations.ADMIN)
