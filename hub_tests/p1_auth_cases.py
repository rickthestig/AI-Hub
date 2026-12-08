"""Regression tests for Wave 2 (P1 + P2) Auth, Proxy, Server, and Deploy security fixes."""
from hub_tests.fixtures import *  # noqa: F401,F403
import asyncio, hashlib, importlib.util, json, os, re, stat, struct, sys, tempfile, time, unittest, urllib.parse
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
import store
from hubweb import login_creds as lc, oauth_store as o, portal_login as portal, recover
from hub_tests.oauth_cases import CB
from hub_tests.sso_cases import SSOBase
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single

__all__ = [
    'P1SecurityHeadersTests',
    'P1LoginCredsHardeningTests',
    'P1OAuthRegisterAndProxyTests',
    'P1SessionRevocationTests',
    'P1DeploySecretsPermsTests',
    'P1MultiUserSSONextTests',
]


def _load_mod(name, path):
    parent = str(path.parent)
    sys.path.insert(0, parent)
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(parent)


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


class P1SecurityHeadersTests(unittest.TestCase):
    """Security #14 & #25: CSP (frame-ancestors 'none', object-src 'none'), X-Frame-Options, X-Content-Type-Options, Referrer-Policy."""

    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)
        cls.web = {'Authorization': 'Bearer web-secret'}
        cls.gw = _load_mod('p1_gateway_app', ROOT / 'deploy' / 'host' / 'gateway_app.py')  # noqa: F405

    def _assert_html_headers(self, hdrs, label):
        low = {k.lower(): v for k, v in hdrs.items()}
        csp = low.get('content-security-policy', '')
        self.assertIn("frame-ancestors 'none'", csp, label)
        self.assertIn("object-src 'none'", csp, label)
        self.assertEqual(low.get('x-content-type-options'), 'nosniff', label)
        self.assertEqual(low.get('x-frame-options'), 'DENY', label)
        self.assertEqual(low.get('referrer-policy'), 'no-referrer', label)

    def test_server_portal_static_and_oauth_html_routes_emit_security_headers(self):
        for path in ('/', '/classic', '/me', '/static/login-setup.html', '/static/alerts.html', '/static/setup-guide.html', '/static/clashes.html'):
            r = self.http.get(path, headers=self.web)
            self.assertEqual(r.status_code, 200, path)
            self._assert_html_headers(r.headers, path)
        r_oauth = self.http.get('/oauth/portal')
        self.assertEqual(r_oauth.status_code, 200)
        self._assert_html_headers(r_oauth.headers, '/oauth/portal')

    def test_gateway_app_and_proxy_templates_emit_security_headers(self):
        st, hdrs, _ = _send_asgi(self.gw.app, 'GET', '/ai/', headers=self.web)
        self.assertEqual(st, 200)
        self._assert_html_headers(hdrs, 'gateway /ai/')

        for rel in (
            'deploy/ai-hub.subfolder.conf.template',
            'deploy/standalone/Caddyfile',
            'release/template/deploy/nginx.conf.template',
        ):
            text = (ROOT / rel).read_text(encoding='utf-8')  # noqa: F405
            self.assertIn("object-src 'none'", text, rel)
            self.assertIn("frame-ancestors 'none'", text, rel)
            self.assertIn('X-Content-Type-Options', text, rel)
            self.assertIn('X-Frame-Options', text, rel)
            self.assertIn('Referrer-Policy', text, rel)


class P1LoginCredsHardeningTests(unittest.TestCase):
    """Security #16 (WebAuthn counter reset) & #17 (TOTP not burned on wrong password)."""

    def setUp(self):
        with store.connect() as c:
            for tbl in ('login_secrets', 'login_passkeys', 'login_failures', 'login_ip_failures'):
                c.execute(f'DELETE FROM {tbl}')

    def tearDown(self):
        self.setUp()

    def test_webauthn_counter_reset_to_zero_is_rejected_when_stored_counter_positive(self):
        priv = ec.generate_private_key(ec.SECP256R1())
        spki = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        cred_id = lc.b64u(b'p1-cred-' + tag().encode())
        opts = lc.passkey_options()
        cdj = json.dumps({'type': 'webauthn.create', 'challenge': opts['challenge'], 'origin': lc.ORIGIN}).encode()
        lc.passkey_add('Key', cred_id, lc.b64u(cdj), public_key=lc.b64u(spki))

        def assert_with(chal, count):
            c = json.dumps({'type': 'webauthn.get', 'challenge': chal, 'origin': lc.ORIGIN}).encode()
            auth = hashlib.sha256(lc.RP_ID.encode()).digest() + bytes([0x05]) + struct.pack('>I', count)
            sig = priv.sign(auth + hashlib.sha256(c).digest(), ec.ECDSA(hashes.SHA256()))
            return lc.passkey_verify(chal, cred_id, lc.b64u(c), lc.b64u(auth), lc.b64u(sig))

        # Synced passkey staying at 0 works while stored counter is 0
        self.assertTrue(assert_with('c0', 0))
        # Once counter advances to 10, equal (10), lower (5), and reset-to-zero (0) are all rejected
        self.assertTrue(assert_with('c1', 10))
        self.assertFalse(assert_with('c2', 10))
        self.assertFalse(assert_with('c3', 5))
        self.assertFalse(assert_with('c4', 0))
        # Strictly higher counter succeeds
        self.assertTrue(assert_with('c5', 11))

    def test_wrong_password_does_not_burn_totp_step(self):
        lc.password_set('correct-horse-battery-staple')
        secret = lc.totp_begin()['secret']
        now_step = int(time.time() // 30)
        lc.totp_confirm(lc._totp_code(secret, now_step - 1))

        cur_code = lc._totp_code(secret, now_step)
        self.assertFalse(lc.password_login('wrong-password-1234', cur_code, ip='203.0.113.10'))
        # Same valid TOTP code still works immediately with the right password
        self.assertTrue(lc.password_login('correct-horse-battery-staple', cur_code, ip='203.0.113.10'))
        # Replay after successful login is still blocked
        self.assertFalse(lc.password_login('correct-horse-battery-staple', cur_code, ip='203.0.113.10'))

        # Future step (now+1) also is not burned on wrong password
        next_code = lc._totp_code(secret, now_step + 1)
        self.assertFalse(lc.password_login('wrong-password-1234', next_code, ip='203.0.113.11'))
        self.assertTrue(lc.password_login('correct-horse-battery-staple', next_code, ip='203.0.113.11'))


class P1OAuthRegisterAndProxyTests(unittest.TestCase):
    """Security #18 (/oauth/register validates before consuming window) & Bug #7 (SWAG/Caddy preserve Authorization on /ai/oauth/token)."""

    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)

    def tearDown(self):
        with store.connect() as c:
            for tbl in ('oauth_clients', 'oauth_requests', 'oauth_codes', 'oauth_grants'):
                c.execute(f'DELETE FROM {tbl}')
            c.execute("DELETE FROM login_secrets WHERE kind='register_window'")

    def test_invalid_register_requests_do_not_consume_window_slots(self):
        portal.connector_window_open()
        for bad in ({}, {'redirect_uris': ['https://evil.example/cb']}, {'redirect_uris': [CB], 'token_endpoint_auth_method': 'bogus'}):
            r = self.http.post('/oauth/register', json=bad)
            self.assertEqual(r.status_code, 400, (bad, r.text))
        # Invalid JSON does not consume a slot either
        self.assertEqual(self.http.post('/oauth/register', content=b'{not-json', headers={'Content-Type': 'application/json'}).status_code, 400)
        self.assertGreater(portal.window_left(), 0)
        # All 3 window slots remain available for valid clients
        for i in range(portal.WINDOW_USES):
            r = self.http.post('/oauth/register', json={'client_name': f'Legit {i}', 'redirect_uris': [CB], 'token_endpoint_auth_method': 'none'})
            self.assertEqual(r.status_code, 201, (i, r.text))
        self.assertEqual(portal.window_left(), 0)

    def test_swag_and_caddy_preserve_authorization_on_oauth_token_only(self):
        swag = (ROOT / 'deploy' / 'ai-hub.subfolder.conf.template').read_text(encoding='utf-8')  # noqa: F405
        m_tok = re.search(r'location = /ai/oauth/token\s*\{([^}]*)\}', swag, re.S)
        m_other = re.search(r'location \^~ /ai/oauth/\s*\{([^}]*)\}', swag, re.S)
        self.assertIsNotNone(m_tok)
        self.assertIn('proxy_set_header Authorization $http_authorization;', m_tok.group(1))
        self.assertIsNotNone(m_other)
        self.assertIn('proxy_set_header Authorization "";', m_other.group(1))

        caddy = (ROOT / 'deploy' / 'standalone' / 'Caddyfile').read_text(encoding='utf-8')  # noqa: F405
        pos_tok = caddy.find('handle {$AI_HUB_PATH:/ai}/oauth/token')
        pos_wild = caddy.find('handle {$AI_HUB_PATH:/ai}/oauth/*')
        self.assertTrue(0 <= pos_tok < pos_wild, (pos_tok, pos_wild))
        tok_block = caddy[pos_tok:pos_wild]
        self.assertNotIn('header_up -Authorization', tok_block)
        self.assertIn('header_up -Authorization', caddy[pos_wild:pos_wild + 300])


class P1SessionRevocationTests(unittest.TestCase):
    """Security #19: recover.disable clears sso_sessions/sso_owner, and login_password_set revokes portal sessions."""

    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)

    def setUp(self):
        self.t = tag()
        lc.password_set('correct-horse-battery-staple')
        secret = lc.totp_begin()['secret']
        lc.totp_confirm(lc._totp_code(secret, int(time.time() // 30)))
        lc._put('portal_login', {'on': True})

    def tearDown(self):
        with store.connect() as c:
            for tbl in ('portal_sessions', 'sso_sessions', 'sso_requests', 'sso_owner', 'sso_providers', 'login_secrets', 'login_passkeys', 'break_glass_sessions'):
                c.execute(f'DELETE FROM {tbl}')
        single()

    def test_password_change_revokes_existing_portal_sessions(self):
        sess_owner = portal.create_session()
        sess_other = portal.create_session()
        r = self.http.post(
            '/api/rpc',
            headers={'X-AI-Request': '1', 'Origin': lc.ORIGIN, 'Cookie': f'{portal.COOKIE}={sess_owner}'},
            json={'op': 'login_password_set', 'args': {'password': 'brand-new-strong-password-99'}},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(portal.session(sess_other), (False, False))
        self.assertEqual(portal.session(sess_owner), (False, False))

    def test_recover_disable_clears_sso_sessions_and_reset_factors_clears_sso_owner(self):
        prov = store.sso_provider_set(name='IdP ' + self.t, issuer='https://idp.example', client_id='c1', auth='none', enabled=True)
        store.sso_owner_link(prov['id'], {'sub': 'owner-sub', 'email': 'owner@example.com', 'email_verified': True})
        self.assertTrue(store.sso_owner_linked(prov['id']))
        recover.disable(reset_factors=True)
        self.assertFalse(store.sso_owner_linked(prov['id']))

        store.hub_mode_set('multi')
        lc._put('portal_login', {'on': True})
        alice = store.person_add('Alice ' + self.t, 'maintainer')
        sso_tok, _ = store.sso_session_create(alice['id'], prov['id'])
        self.assertIsNotNone(store.sso_session(sso_tok))
        recover.disable(reset_factors=False)
        lc._put('portal_login', {'on': True})
        self.assertIsNone(store.sso_session(sso_tok))


class P1DeploySecretsPermsTests(unittest.TestCase):
    """Security #26: atomic 0o600/0o700 secrets in secrets_files.py, no unused secrets mount in compose.standalone.yaml, no 0o444 in init.py."""

    def test_host_secrets_files_creates_0700_dir_and_0600_files_atomically(self):
        if os.name == 'nt':
            self.skipTest('POSIX file modes only')
        sf = _load_mod('p1_secrets_files', ROOT / 'deploy' / 'host' / 'secrets_files.py')  # noqa: F405
        old_umask = os.umask(0o022)
        try:
            tmp = Path(tempfile.mkdtemp(prefix='p1-sec-'))
            cfg = {'data_dir': tmp / 'data', 'secrets_dir': tmp / 'secrets'}
            sf.ensure(cfg)
            self.assertEqual(stat.S_IMODE((tmp / 'secrets').stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(sf.token_path(cfg).stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(sf.code_path(cfg).stat().st_mode), 0o600)
        finally:
            os.umask(old_umask)

    def test_compose_standalone_and_release_init_least_privilege(self):
        comp = (ROOT / 'compose.standalone.yaml').read_text(encoding='utf-8')  # noqa: F405
        gw_section = comp.split('  gateway:', 1)[1].split('\nvolumes:', 1)[0]
        self.assertNotIn('secrets:/secrets', gw_section)

        init_py = (ROOT / 'release' / 'template' / 'deploy' / 'init.py').read_text(encoding='utf-8')  # noqa: F405
        self.assertNotIn('0o444', init_py)
        self.assertIn('os.open', init_py)
        self.assertIn('0o400', init_py)


class P1MultiUserSSONextTests(AdminBase):
    """Bug #19: Preserve safe `next` parameter through multi-user SSO sign-in while rejecting unsafe redirects."""

    def test_portal_page_and_sso_callback_preserve_safe_next_for_admins_and_members(self):
        # 1. Portal sign-in page includes &next=... on multi-user SSO buttons
        nxt = o.PREFIX + '/#approvals'
        page = self.http.get('/oauth/portal', params={'next': nxt}).text
        self.assertIn(f"sso-start?p={self.prov['id']}&amp;next={urllib.parse.quote(nxt, safe='/')}", page)

        # 2. Admin signing in with safe next lands on that destination
        _, admin_u = self.make_admin('adm-nxt-' + self.t, 'security')
        r_adm = self.login('adm-nxt-' + self.t, ('hub-members',), start_q={'next': nxt})
        self.assertEqual(r_adm.status_code, 200, r_adm.text)
        self.assertIn(f'url={o.ORIGIN}{nxt}', r_adm.text)

        # 3. Non-admin member with safe /me#alerts next lands on /me#alerts, but portal-only next falls back to /me
        me_nxt = o.PREFIX + '/me#alerts'
        r_mem = self.login('mem-nxt-' + self.t, ('hub-members',), start_q={'next': me_nxt})
        self.assertEqual(r_mem.status_code, 200, r_mem.text)
        self.assertIn(f'url={o.ORIGIN}{me_nxt}', r_mem.text)

        r_mem_portal = self.login('mem-nxt-' + self.t, ('hub-members',), start_q={'next': nxt})
        self.assertEqual(r_mem_portal.status_code, 200, r_mem_portal.text)
        self.assertIn(f'url={o.ISSUER}/me', r_mem_portal.text)

        # 4. Unsafe external next URL is ignored
        r_evil = self.login('adm-nxt-' + self.t, ('hub-members',), start_q={'next': 'https://evil.example/phish'})
        self.assertEqual(r_evil.status_code, 200, r_evil.text)
        self.assertNotIn('evil.example', r_evil.text)
        self.assertIn(f'url={o.ISSUER}/', r_evil.text)
