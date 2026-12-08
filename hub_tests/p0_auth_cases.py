"""Regression tests for P0 Auth, OAuth, Step-Up, Guard, and IP-Resolution fixes (P0.1, P0.2, P0.3, P0.4, P0.7)."""
from hub_tests.fixtures import *  # noqa: F401,F403
import asyncio, hashlib, importlib.util, io, json, sys, time, unittest, urllib.parse, zipfile
import store
from hubweb import audit_web, device_signin as ds, login_creds as lc, oauth_store as o, oidc, portal_login as portal
from hub_tests.oauth_cases import CB, pkce
from hub_tests.sso_cases import ISS, SSOBase, _cookie
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single

__all__ = [
    'P01OIDCStepUpTests',
    'P02OAuthCodeSingleUseTests',
    'P03StepUpCoverageTests',
    'P04GuardDownloadsAndBlobPutTests',
    'P07GatewayAndUnifiedIPTests',
]


def _send_asgi(app, method, path, headers=None, body=b'', client=('127.0.0.1', 54321)):
    async def run():
        scope = {
            'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1',
            'method': method, 'scheme': 'https', 'path': path, 'raw_path': path.encode(),
            'query_string': b'', 'client': client, 'server': ('hub.test', 443),
            'headers': [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        }
        sent_body = False
        done = asyncio.Event()

        async def receive():
            nonlocal sent_body
            if not sent_body:
                sent_body = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            await done.wait()
            return {'type': 'http.disconnect'}

        status = 0
        resp_headers = {}
        chunks = []

        async def send(msg):
            nonlocal status
            if msg['type'] == 'http.response.start':
                status = msg['status']
                resp_headers.update({k.decode().lower(): v.decode() for k, v in msg.get('headers', [])})
            elif msg['type'] == 'http.response.body':
                chunks.append(msg.get('body', b''))
                if not msg.get('more_body', False):
                    done.set()

        await app(scope, receive, send)
        return status, resp_headers, b''.join(chunks)

    return asyncio.run(run())


class P01OIDCStepUpTests(SSOBase):
    """P0.1: OIDC step-up requires max_age=0 + recent auth_time, and plain SSO never mints fresh sessions from stale/absent auth_time."""

    def setUp(self):
        super().setUp()
        self.addCleanup(self._clean_admins)

    def _clean_admins(self):
        with store.connect() as c:
            c.execute('DELETE FROM hub_admins')
            c.execute('DELETE FROM portal_sessions')
            c.execute('DELETE FROM login_secrets')

    def test_oidc_verify_enforces_recent_auth_time_when_max_age_set(self):
        cfg = dict(issuer=ISS, client_id='ai-hub', groups_claim='groups')
        doc = oidc.discover(ISS)
        start, _ = self.start()
        now = int(time.time())

        def tok(**over):
            code = self.idp.issue(start, 'u-verify', **over)
            return self.idp.codes[code]['id_token']

        self.assertEqual(oidc.verify(cfg, doc, tok(auth_time=now), start['nonce'], max_age=300)['sub'], 'u-verify')
        with self.assertRaisesRegex(oidc.OIDCError, 'auth_time'):
            oidc.verify(cfg, doc, tok(auth_time=None), start['nonce'], max_age=300)
        with self.assertRaisesRegex(oidc.OIDCError, 'auth_time'):
            oidc.verify(cfg, doc, tok(auth_time=True), start['nonce'], max_age=300)
        with self.assertRaisesRegex(oidc.OIDCError, 'not recent enough'):
            oidc.verify(cfg, doc, tok(auth_time=now - 600), start['nonce'], max_age=300)
        with self.assertRaisesRegex(oidc.OIDCError, 'future'):
            oidc.verify(cfg, doc, tok(auth_time=now + oidc.SKEW + 60), start['nonce'], max_age=300)

    def test_multi_user_stepup_sends_max_age_0_and_blocks_both_bypass_vectors(self):
        tok = self.session('alice-' + self.t, ('hub-members',))
        alice_id = self.person('alice-' + self.t)
        self.admin('admin_role_set', user=alice_id, role='owner')
        bob = store.person_add('Bob ' + self.t, 'member')

        # Make Alice's session stale
        with store.connect() as c:
            c.execute('UPDATE sso_sessions SET fresh_until=? WHERE user=?', (time.time() - 60, alice_id))
        r = self.me(tok, 'admin_role_set', user=bob['id'], role='auditor')
        self.assertEqual(r.status_code, 403)
        self.assertTrue(r.json().get('stepup'))

        # Vector B: stepup=1 sends prompt=login and max_age=0; stale or absent auth_time is rejected
        start, binding = self.start(tok, stepup='1')
        self.assertEqual((start.get('prompt'), start.get('max_age')), ('login', '0'))
        stale_cb = self.callback(start, binding, self.idp.issue(start, 'alice-' + self.t, ('hub-members',), auth_time=int(time.time()) - 7200))
        self.assertEqual(stale_cb.status_code, 502)
        self.assertEqual(self.me(tok, 'admin_role_set', user=bob['id'], role='auditor').status_code, 403)

        start2, binding2 = self.start(tok, stepup='1')
        missing_cb = self.callback(start2, binding2, self.idp.issue(start2, 'alice-' + self.t, ('hub-members',), auth_time=None))
        self.assertEqual(missing_cb.status_code, 502)
        self.assertEqual(self.me(tok, 'admin_role_set', user=bob['id'], role='auditor').status_code, 403)

        # Vector A: plain /oauth/sso-start (no stepup=1) with stale or absent auth_time mints a NON-fresh session
        for bad_at in (int(time.time()) - 7200, None):
            r_login = self.login('alice-' + self.t, ('hub-members',), auth_time=bad_at)
            self.assertEqual(r_login.status_code, 200, r_login.text)
            new_tok, _ = _cookie(r_login, portal.COOKIE)
            self.assertTrue(new_tok)
            self.assertEqual(self.me(new_tok, 'list_projects').status_code, 200)
            r_step = self.me(new_tok, 'admin_role_set', user=bob['id'], role='auditor')
            self.assertEqual(r_step.status_code, 403)
            self.assertTrue(r_step.json().get('stepup'))

        # Legitimate step-up with recent auth_time succeeds and refreshes session
        start3, binding3 = self.start(tok, stepup='1')
        ok_cb = self.callback(start3, binding3, self.idp.issue(start3, 'alice-' + self.t, ('hub-members',), auth_time=int(time.time())))
        self.assertEqual(ok_cb.status_code, 200, ok_cb.text)
        self.assertEqual(self.me(tok, 'admin_role_set', user=bob['id'], role='auditor').status_code, 200)

    def test_one_person_owner_oidc_blocks_stale_auth_time_on_stepup_and_plain_login(self):
        single()
        lc._put('portal_login', {'on': True})
        owner_tok = portal.create_session()
        start, binding = self.start(owner_tok, link='1')
        self.assertEqual(self.callback(start, binding, self.idp.issue(start, 'owner-sub')).status_code, 200)

        # Make owner session stale
        with store.connect() as c:
            c.execute('UPDATE portal_sessions SET fresh_until=0')
        self.assertEqual(portal.session(owner_tok), (True, False))

        # Vector B: owner stepup=1 sends prompt=login & max_age=0; rejects stale auth_time
        start_s, bind_s = self.start(owner_tok, stepup='1')
        self.assertEqual((start_s.get('prompt'), start_s.get('max_age')), ('login', '0'))
        self.assertEqual(self.callback(start_s, bind_s, self.idp.issue(start_s, 'owner-sub', auth_time=int(time.time()) - 3600)).status_code, 502)
        self.assertEqual(portal.session(owner_tok), (True, False))

        # Vector A: plain owner SSO with stale/absent auth_time yields valid but NON-fresh portal session
        for bad_at in (int(time.time()) - 3600, None):
            r_login = self.login('owner-sub', auth_time=bad_at)
            self.assertEqual(r_login.status_code, 200, r_login.text)
            new_tok, _ = _cookie(r_login, portal.COOKIE)
            self.assertEqual(portal.session(new_tok), (True, False))

        # Legitimate owner step-up with recent auth_time refreshes session
        start_ok, bind_ok = self.start(owner_tok, stepup='1')
        self.assertEqual(self.callback(start_ok, bind_ok, self.idp.issue(start_ok, 'owner-sub', auth_time=int(time.time()))).status_code, 200)
        self.assertEqual(portal.session(owner_tok), (True, True))


class P02OAuthCodeSingleUseTests(unittest.TestCase):
    """P0.2: Failed exchange_code() commits deletion of oauth_codes and oauth_person_codes before raising OAuthError."""

    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)

    def setUp(self):
        self.t = tag()
        portal.connector_window_open()
        self.c1 = o.register_client({'client_name': 'App1 ' + self.t, 'redirect_uris': [CB], 'token_endpoint_auth_method': 'none'})
        self.c2 = o.register_client({'client_name': 'App2 ' + self.t, 'redirect_uris': [CB], 'token_endpoint_auth_method': 'none'})

    def tearDown(self):
        with store.connect() as c:
            for tbl in ('oauth_requests', 'oauth_codes', 'oauth_person_codes', 'oauth_grants', 'oauth_clients'):
                c.execute(f'DELETE FROM {tbl}')
            c.execute("DELETE FROM login_secrets WHERE kind='register_window'")

    def _mint_code(self, person=''):
        verifier, challenge = pkce()
        rid, _ = o.begin_request({
            'client_id': self.c1['client_id'], 'redirect_uri': CB, 'response_type': 'code',
            'code_challenge': challenge, 'code_challenge_method': 'S256', 'state': 's1',
        })
        redir = o.approve(rid, person=person)
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(redir).query)['code'][0]
        return code, verifier

    def test_failed_pkce_client_redirect_and_resource_each_consume_the_code(self):
        # 1. Wrong PKCE verifier consumes code
        code, verifier = self._mint_code()
        r_bad = self.http.post('/oauth/token', data=dict(grant_type='authorization_code', client_id=self.c1['client_id'], code=code, redirect_uri=CB, code_verifier='x' * 50))
        self.assertEqual((r_bad.status_code, r_bad.json()['error']), (400, 'invalid_grant'))
        r_retry = self.http.post('/oauth/token', data=dict(grant_type='authorization_code', client_id=self.c1['client_id'], code=code, redirect_uri=CB, code_verifier=verifier))
        self.assertEqual((r_retry.status_code, r_retry.json()['error']), (400, 'invalid_grant'))

        # 2. Wrong client_id consumes code
        code, verifier = self._mint_code()
        self.assertEqual(self.http.post('/oauth/token', data=dict(grant_type='authorization_code', client_id=self.c2['client_id'], code=code, redirect_uri=CB, code_verifier=verifier)).status_code, 400)
        self.assertEqual(self.http.post('/oauth/token', data=dict(grant_type='authorization_code', client_id=self.c1['client_id'], code=code, redirect_uri=CB, code_verifier=verifier)).status_code, 400)

        # 3. Wrong redirect_uri consumes code
        code, verifier = self._mint_code()
        self.assertEqual(self.http.post('/oauth/token', data=dict(grant_type='authorization_code', client_id=self.c1['client_id'], code=code, redirect_uri='https://claude.com/api/mcp/auth_callback', code_verifier=verifier)).status_code, 400)
        self.assertEqual(self.http.post('/oauth/token', data=dict(grant_type='authorization_code', client_id=self.c1['client_id'], code=code, redirect_uri=CB, code_verifier=verifier)).status_code, 400)

        # 4. Wrong resource consumes code (and cleans oauth_person_codes)
        code, verifier = self._mint_code(person='u_fake')
        r_res = self.http.post('/oauth/token', data=dict(grant_type='authorization_code', client_id=self.c1['client_id'], code=code, redirect_uri=CB, code_verifier=verifier, resource='https://evil.example/mcp'))
        self.assertEqual((r_res.status_code, r_res.json()['error']), (400, 'invalid_target'))
        self.assertEqual(self.http.post('/oauth/token', data=dict(grant_type='authorization_code', client_id=self.c1['client_id'], code=code, redirect_uri=CB, code_verifier=verifier)).status_code, 400)
        with store.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM oauth_codes').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM oauth_person_codes').fetchone()[0], 0)


class P03StepUpCoverageTests(unittest.TestCase):
    """P0.3: Security-critical portal mutations require a fresh session (portal_login.STEPUP)."""

    REQUIRED_OPS = (
        'deploy_rule_set', 'key_policy', 'device_restrict', 'access_grant', 'device_mode_set',
        'project_protect', 'project_delete', 'audit_trail_settings_set', 'agents_resume',
        'guardrails_default_set', 'guardrail_key_set', 'removal_guard_set', 'secret_check_settings_set',
        'person_set', 'person_add', 'group_member_set', 'group_project_set', 'hub_mode_set',
    )

    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)

    def setUp(self):
        self.t = tag()
        lc.password_set('correct horse battery')
        secret = lc.totp_begin()['secret']
        lc.totp_confirm(lc._totp_code(secret, int(time.time() // 30)))
        lc._put('portal_login', {'on': True})
        self.proj = store.create_project('StepUp ' + self.t)['id']
        self.key = store.tokens_create('Key ' + self.t)['id']
        store.hub_mode_set('multi')
        self.bob = store.person_add('Bob ' + self.t, 'viewer')
        store.agents_stop('pause', 'drill')

    def tearDown(self):
        store.deploy_rule_set(self.proj, '')
        store.agents_resume()
        with store.connect() as c:
            c.execute('DELETE FROM portal_sessions')
            c.execute('DELETE FROM login_secrets')
        single()

    def _rpc(self, tok, op, **args):
        return self.http.post('/api/rpc', json=dict(op=op, args=args), headers={'Cookie': f'{portal.COOKIE}={tok}', 'X-AI-Request': '1', 'Origin': lc.ORIGIN})

    def test_stale_portal_session_is_blocked_from_all_added_stepup_ops(self):
        for op in self.REQUIRED_OPS:
            self.assertIn(op, portal.STEPUP, op)
        tok = portal.create_session()
        with store.connect() as c:
            c.execute('UPDATE portal_sessions SET fresh_until=?', (time.time() - 60,))
        for op in self.REQUIRED_OPS:
            r = self._rpc(tok, op)
            self.assertEqual(r.status_code, 403, (op, r.text))
            self.assertTrue(r.json().get('stepup'), (op, r.text))

        # Fresh session succeeds on representative operations
        fresh_tok = portal.create_session()
        self.assertEqual(self._rpc(fresh_tok, 'deploy_rule_set', project_id=self.proj, mode='approve').status_code, 200)
        self.assertEqual(self._rpc(fresh_tok, 'agents_resume').status_code, 200)


class P04GuardDownloadsAndBlobPutTests(AdminBase):
    """P0.4: Guard enforces person['refused'] on downloads/uploads, enables co-owner PUT /api/blob/{h}, and scopes narrower-admin downloads."""

    def test_paused_coowner_blocked_from_zip_blob_and_put(self):
        own, own_u = self.make_admin('own-p04-' + self.t, 'owner')
        rev = store.get_project(self.q)['revision']
        q_hash = hashlib.sha256(b'q\n').hexdigest()
        new_bytes = b'new-coowner-upload\n'
        new_hash = hashlib.sha256(new_bytes).hexdigest()
        post_hdrs = {'Cookie': f'{portal.COOKIE}={own}', 'X-AI-Request': '1', 'Origin': lc.ORIGIN}

        # Active co-owner can download ZIP, GET blob, and PUT blob (with CSRF headers)
        self.assertEqual(self.page(own, f'/api/project/{self.q}/{rev}/zip').status_code, 200)
        self.assertEqual(self.page(own, f'/api/blob/{q_hash}').status_code, 200)
        self.assertEqual(self.http.put(f'/api/blob/{new_hash}', content=new_bytes, headers={'Cookie': f'{portal.COOKIE}={own}'}).status_code, 403)
        r_put = self.http.put(f'/api/blob/{new_hash}', content=new_bytes, headers=post_hdrs)
        self.assertEqual(r_put.status_code, 200, r_put.text)
        self.assertTrue(r_put.json()['stored'])

        # Pause co-owner portal key -> blocked on /api/rpc AND all DOWNLOADS (ZIP, GET blob, PUT blob)
        store.guardrail_key_set(self.ps(own_u), {'paused': True})
        self.assertEqual(self.me(own, 'list_projects').status_code, 403)
        self.assertEqual(self.page(own, f'/api/project/{self.q}/{rev}/zip').status_code, 403)
        self.assertEqual(self.page(own, f'/api/blob/{q_hash}').status_code, 403)
        self.assertEqual(self.http.put(f'/api/blob/{new_hash}', content=new_bytes, headers=post_hdrs).status_code, 403)

    def test_narrower_admin_downloads_follow_project_read_authorization(self):
        aud, aud_u = self.make_admin('aud-p04-' + self.t, 'auditor', groups=('hub-members', 'proj-a'))
        rev_p = store.get_project(self.p)['revision']
        rev_q = store.get_project(self.q)['revision']
        p_hash = hashlib.sha256(b'a\n').hexdigest()
        q_hash = hashlib.sha256(b'q\n').hexdigest()

        # Authorized project self.p -> ZIP and blob GET allowed
        r_zip = self.page(aud, f'/api/project/{self.p}/{rev_p}/zip')
        self.assertEqual(r_zip.status_code, 200, r_zip.text)
        self.assertEqual(zipfile.ZipFile(io.BytesIO(r_zip.content)).read('a.txt'), b'a\n')
        r_blob = self.page(aud, f'/api/blob/{p_hash}')
        self.assertEqual((r_blob.status_code, r_blob.content), (200, b'a\n'))

        # Unauthorized project self.q -> ZIP 403, blob 404, PUT blob 403
        self.assertEqual(self.page(aud, f'/api/project/{self.q}/{rev_q}/zip').status_code, 403)
        self.assertEqual(self.page(aud, f'/api/blob/{q_hash}').status_code, 404)
        self.assertEqual(self.http.put(f'/api/blob/{p_hash}', content=b'a\n', headers={'Cookie': f'{portal.COOKIE}={aud}', 'X-AI-Request': '1', 'Origin': lc.ORIGIN}).status_code, 403)

        # Pausing narrower admin's portal key blocks even authorized ZIP & blob downloads
        store.guardrail_key_set(self.ps(aud_u), {'paused': True})
        self.assertEqual(self.page(aud, f'/api/project/{self.p}/{rev_p}/zip').status_code, 403)
        self.assertEqual(self.page(aud, f'/api/blob/{p_hash}').status_code, 403)


class P07GatewayAndUnifiedIPTests(unittest.TestCase):
    """P0.7: Host gateway preserves proxy X-Real-IP/CF-Connecting-IP from loopback, and oauth_web/audit_web unify on store.key_request_ip."""

    @classmethod
    def setUpClass(cls):
        host = ROOT / 'deploy' / 'host'  # noqa: F405
        sys.path.insert(0, str(host))
        try:
            spec = importlib.util.spec_from_file_location('p07_gateway_app', host / 'gateway_app.py')
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            cls.gw = mod
        finally:
            sys.path.remove(str(host))
        import server
        cls.server = server

    def setUp(self):
        self.t = tag()
        lc.password_set('correct horse battery')
        self.secret = lc.totp_begin()['secret']
        lc.totp_confirm(lc._totp_code(self.secret, int(time.time() // 30)))
        lc._put('portal_login', {'on': True})
        lc.clear_failures()
        with store.connect() as c:
            c.execute('DELETE FROM device_requests')

    def tearDown(self):
        lc.clear_failures()
        with store.connect() as c:
            for tbl in ('device_requests', 'oauth_requests', 'portal_sessions', 'login_secrets'):
                c.execute(f'DELETE FROM {tbl}')

    def test_gateway_preserves_upstream_real_ip_only_from_loopback(self):
        for loop in ('127.0.0.1', '::1', '::ffff:127.0.0.1'):
            sc = self.gw._with_real_ip({'client': (loop, 5000), 'headers': [(b'x-real-ip', b'198.51.100.77')]}, '/x')
            self.assertEqual([v for k, v in sc['headers'] if k == b'x-real-ip'], [b'198.51.100.77'])
        sc_cf = self.gw._with_real_ip({'client': ('127.0.0.1', 5000), 'headers': [(b'cf-connecting-ip', b'203.0.113.5')]}, '/x')
        self.assertEqual([v for k, v in sc_cf['headers'] if k == b'x-real-ip'], [b'203.0.113.5'])
        sc_direct = self.gw._with_real_ip({'client': ('127.0.0.1', 5000), 'headers': []}, '/x')
        self.assertEqual([v for k, v in sc_direct['headers'] if k == b'x-real-ip'], [b'127.0.0.1'])
        sc_spoof = self.gw._with_real_ip({'client': ('203.0.113.9', 5000), 'headers': [(b'x-real-ip', b'127.0.0.1')]}, '/x')
        self.assertEqual([v for k, v in sc_spoof['headers'] if k == b'x-real-ip'], [b'203.0.113.9'])

    def _fresh_code(self):
        with store.connect() as c:
            c.execute("UPDATE login_secrets SET data=json_set(data,'$.last_step',0) WHERE kind='totp'")
        return lc._totp_code(self.secret, int(time.time() // 30))

    def test_gateway_enforces_local_key_nets_and_per_ip_lockout_behind_proxy(self):
        key = store.tokens_create('lan-only-' + self.t)
        store.key_nets_set(key['id'], ['local'], confirm=True)
        self.addCleanup(store.key_nets_set, key['id'], [])
        st, _, _ = _send_asgi(
            self.gw.app, 'POST', '/ai/remote/rpc',
            headers={'Authorization': f"Bearer {key['token']}", 'X-Real-IP': '198.51.100.77', 'Content-Type': 'application/json'},
            body=json.dumps({'op': 'list_projects', 'args': {}}).encode(),
            client=('127.0.0.1', 50001),
        )
        self.assertEqual(st, 403)

        rid = o.begin_portal()
        for _ in range(5):
            st, _, _ = _send_asgi(
                self.gw.app, 'POST', '/ai/oauth/signin/password',
                headers={'X-Real-IP': '198.51.100.77', 'Origin': lc.ORIGIN, 'Content-Type': 'application/json'},
                body=json.dumps({'req': rid, 'password': 'wrong-password', 'code': '000000'}).encode(),
                client=('127.0.0.1', 50002),
            )
            self.assertEqual(st, 403)
        code = self._fresh_code()
        st, _, body = _send_asgi(
            self.gw.app, 'POST', '/ai/oauth/signin/password',
            headers={'X-Real-IP': '203.0.113.5', 'Origin': lc.ORIGIN, 'Content-Type': 'application/json'},
            body=json.dumps({'req': rid, 'password': 'correct horse battery', 'code': code}).encode(),
            client=('127.0.0.1', 50003),
        )
        self.assertEqual(st, 200, body)

    def test_oauth_web_and_audit_web_ignore_spoofed_real_ip_and_respect_cloudflare(self):
        # 1. audit_web.Call ignores spoofed X-Real-IP from non-local peer, respects CF-Connecting-IP behind Cloudflare
        c_spoof = audit_web.Call({'client': ('198.51.100.10', 4444), 'headers': [(b'x-real-ip', b'10.0.0.1')]})
        self.assertEqual(c_spoof.address, '198.51.100.10')
        c_cf = audit_web.Call({'client': ('172.18.0.2', 4444), 'headers': [(b'x-real-ip', b'104.16.0.1'), (b'cf-connecting-ip', b'198.51.100.1')]})
        self.assertEqual(c_cf.address, '198.51.100.1')

        # 2. Non-local peer spoofing X-Real-IP hits device_signin PER_ADDRESS=5 on the 6th call
        fp = hashlib.sha256(b'bot-' + self.t.encode()).hexdigest()
        for i in range(ds.PER_ADDRESS):
            st, _, _ = _send_asgi(
                self.server.app, 'POST', '/oauth/device/code',
                headers={'X-Real-IP': f'192.0.2.{i+1}', 'Content-Type': 'application/json'},
                body=json.dumps({'info': {'hostname': f'bot-{i}'}, 'fingerprint': fp}).encode(),
                client=('198.51.100.10', 44444),
            )
            self.assertEqual(st, 200)
        st6, _, _ = _send_asgi(
            self.server.app, 'POST', '/oauth/device/code',
            headers={'X-Real-IP': '192.0.2.99', 'Content-Type': 'application/json'},
            body=json.dumps({'info': {'hostname': 'bot-6'}, 'fingerprint': fp}).encode(),
            client=('198.51.100.10', 44444),
        )
        self.assertEqual(st6, 429)

        # 3. Non-local peer spoofing X-Real-IP hits per-IP password lockout after 5 fails (never reaches global 30)
        rid = o.begin_portal()
        for i in range(5):
            st, _, _ = _send_asgi(
                self.server.app, 'POST', '/oauth/signin/password',
                headers={'X-Real-IP': f'198.18.0.{i+1}', 'Origin': lc.ORIGIN, 'Content-Type': 'application/json'},
                body=json.dumps({'req': rid, 'password': 'wrong-password', 'code': '000000'}).encode(),
                client=('198.51.100.10', 44444),
            )
            self.assertEqual(st, 403)
        st_lock, _, _ = _send_asgi(
            self.server.app, 'POST', '/oauth/signin/password',
            headers={'X-Real-IP': '198.18.0.99', 'Origin': lc.ORIGIN, 'Content-Type': 'application/json'},
            body=json.dumps({'req': rid, 'password': 'wrong-password', 'code': '000000'}).encode(),
            client=('198.51.100.10', 44444),
        )
        self.assertEqual(st_lock, 429)

        # 4. Behind Cloudflare edge (104.16.0.1), 5 failed attempts from CF-Connecting-IP 198.51.100.1 do NOT lock out 203.0.113.2
        lc.clear_failures()
        for _ in range(5):
            st, _, _ = _send_asgi(
                self.server.app, 'POST', '/oauth/signin/password',
                headers={'X-Real-IP': '104.16.0.1', 'CF-Connecting-IP': '198.51.100.1', 'Origin': lc.ORIGIN, 'Content-Type': 'application/json'},
                body=json.dumps({'req': rid, 'password': 'wrong-password', 'code': '000000'}).encode(),
                client=('172.18.0.2', 12345),
            )
            self.assertEqual(st, 403)
        code = self._fresh_code()
        st_ok, _, body = _send_asgi(
            self.server.app, 'POST', '/oauth/signin/password',
            headers={'X-Real-IP': '104.16.0.1', 'CF-Connecting-IP': '203.0.113.2', 'Origin': lc.ORIGIN, 'Content-Type': 'application/json'},
            body=json.dumps({'req': rid, 'password': 'correct horse battery', 'code': code}).encode(),
            client=('172.18.0.2', 12346),
        )
        self.assertEqual(st_ok, 200, body)
