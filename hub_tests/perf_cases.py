"""Tier 1 portal speed optimization tests: thread-local SQLite pooling, portal_login cache, GZip & static bundling, project_activity_summary, and fast hub_status."""
from hub_tests.fixtures import *  # noqa: F401,F403
import gzip
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import store
from hubstore import blobs as _blobs, db as _db, status as _status
from hubweb import login_creds as lc, portal_login as portal, recover
from hub_tests.teamwork_users_cases import single

__all__ = [
    'DbConnectionPoolTests',
    'PortalLoginCacheTests',
    'StaticBundleAndCacheTests',
    'ProjectActivitySummaryTests',
    'FastHubStatusTests',
]


@unittest.skipIf(_db.PG, 'SQLite connection cache: on PostgreSQL the pool in hubstore/pgdb.py hands out connections (hub_tests/postgres_cases.py)')
class DbConnectionPoolTests(unittest.TestCase):
    def test_thread_local_reuse_commit_rollback_and_nested_checkout(self):
        store.close_cached()
        with store.connect() as c1:
            id1 = id(c1)
            self.assertEqual(c1.execute('SELECT 1').fetchone()[0], 1)
        with store.connect() as c2:
            self.assertEqual(id(c2), id1)
            # Nested checkout on the same thread gets an independent handle
            with store.connect() as inner:
                self.assertNotEqual(id(inner), id1)
                self.assertEqual(inner.execute('SELECT 1').fetchone()[0], 1)
        # Exception rolls back without closing or discarding the pooled connection
        k = 'perf_rollback_' + tag()
        with self.assertRaises(RuntimeError):
            with store.connect() as c3:
                self.assertEqual(id(c3), id1)
                c3.execute('INSERT INTO meta(key,value) VALUES(?,?)', (k, 'nope'))
                raise RuntimeError('abort')
        with store.connect() as c4:
            self.assertEqual(id(c4), id1)
            self.assertIsNone(c4.execute('SELECT value FROM meta WHERE key=?', (k,)).fetchone())
        # Clean exit commits and bumps write_seq
        seq0 = _db.write_seq()
        with store.connect() as c5:
            c5.execute('INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)', (k, 'yes'))
        self.assertGreater(_db.write_seq(), seq0)
        with store.connect() as c6:
            self.assertEqual(c6.execute('SELECT value FROM meta WHERE key=?', (k,)).fetchone()[0], 'yes')
            c6.execute('DELETE FROM meta WHERE key=?', (k,))

    def test_db_path_swap_inode_replace_and_close_cached(self):
        tmp = Path(tempfile.mkdtemp(prefix='perf-db-'))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        db_a = tmp / 'a.sqlite3'
        db_b = tmp / 'b.sqlite3'
        for path, val in ((db_a, 'alpha'), (db_b, 'beta')):
            raw = sqlite3.connect(path)
            raw.execute('CREATE TABLE marker(v TEXT)')
            raw.execute('INSERT INTO marker VALUES(?)', (val,))
            raw.commit()
            raw.close()

        orig_db = store.DB
        try:
            store.DB = db_a
            with store.connect() as ca:
                id_a = id(ca)
                self.assertEqual(ca.execute('SELECT v FROM marker').fetchone()[0], 'alpha')

            # 1. Rebinding store.DB swaps connection immediately
            store.DB = db_b
            with store.connect() as cb:
                self.assertNotEqual(id(cb), id_a)
                self.assertEqual(cb.execute('SELECT v FROM marker').fetchone()[0], 'beta')
                id_b = id(cb)

            # 2. Replacing the file at the SAME path (inode change, e.g. restore) evicts stale handle
            db_c = tmp / 'c.sqlite3'
            raw = sqlite3.connect(db_c)
            raw.execute('CREATE TABLE marker(v TEXT)')
            raw.execute('INSERT INTO marker VALUES(?)', ('gamma',))
            raw.commit()
            raw.close()
            os.replace(db_c, db_b)
            with store.connect() as cc:
                self.assertNotEqual(id(cc), id_b)
                self.assertEqual(cc.execute('SELECT v FROM marker').fetchone()[0], 'gamma')
                id_c = id(cc)

            # 3. close_cached() forces fresh connection on current thread and other threads
            other_ids = []
            ready = threading.Event()
            go = threading.Event()

            def worker():
                with store.connect() as w1:
                    other_ids.append(id(w1))
                ready.set()
                go.wait(5)
                with store.connect() as w2:
                    other_ids.append(id(w2))
                store.close_cached()

            t = threading.Thread(target=worker)
            t.start()
            ready.wait(5)
            store.close_cached()
            with store.connect() as cd:
                self.assertNotEqual(id(cd), id_c)
            go.set()
            t.join(5)
            self.assertEqual(len(other_ids), 2)
            self.assertNotEqual(other_ids[0], other_ids[1])
        finally:
            store.DB = orig_db
            store.close_cached()


class PortalLoginCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.server = server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)
        cls.web = {'Authorization': 'Bearer web-secret'}

    def setUp(self):
        with store.connect() as c:
            for tbl in ('portal_sessions', 'login_secrets', 'login_passkeys', 'login_failures', 'login_ip_failures', 'break_glass_sessions'):
                c.execute(f'DELETE FROM {tbl}')
        portal.invalidate_cache()

    def tearDown(self):
        self.setUp()

    def test_required_and_session_use_cache_and_invalidate_immediately(self):
        from hubstore import signin_rules
        for where, name in ((portal, '_CACHE_TTL'), (signin_rules, '_SR_TTL')):   # five seconds may pass between two lines on a busy computer
            p = patch.object(where, name, 600.0); p.start(); self.addCleanup(p.stop)
        lc.password_set('copper-lantern-meadow-staple')
        secret = lc.totp_begin()['secret']
        lc.totp_confirm(lc._totp_code(secret, int(time.time() // 30)))
        tok = portal.create_session()
        portal.set_required(True, _session_fresh=True)

        # Warm caches
        self.assertTrue(portal.required())
        self.assertEqual(portal.session(tok), (True, True))

        # Cached hits make ZERO DB queries
        with patch.object(store, 'connect', side_effect=AssertionError('should hit cache')):
            self.assertTrue(portal.required())
            self.assertEqual(portal.session(tok), (True, True))
            hdrs = {b'cookie': f'{portal.COOKIE}={tok}'.encode()}
            self.assertEqual(portal.web_auth_cached(hdrs, False), (True, True, True))

        # end_session invalidates immediately
        portal.end_session(tok)
        self.assertEqual(portal.session(tok), (False, False))

        # revoke_all invalidates immediately
        tok2 = portal.create_session()
        self.assertEqual(portal.session(tok2), (True, True))
        portal.revoke_all()
        self.assertEqual(portal.session(tok2), (False, False))

        # recover.disable() invalidates required() and sessions immediately
        tok3 = portal.create_session()
        self.assertTrue(portal.required())
        self.assertEqual(portal.session(tok3), (True, True))
        recover.disable(reset_factors=False)
        self.assertFalse(portal.required())
        self.assertEqual(portal.session(tok3), (False, False))

        # Direct SQL DELETE invalidates automatically via write_seq
        tok4 = portal.create_session()
        self.assertEqual(portal.session(tok4), (True, True))
        with store.connect() as c:
            c.execute('DELETE FROM portal_sessions')
        self.assertEqual(portal.session(tok4), (False, False))

    def test_guard_static_fast_path_skips_break_glass_and_enforces_auth(self):
        tok = portal.create_session()
        lc._put('portal_login', {'on': True})
        cookie_hdrs = {'Cookie': f'{portal.COOKIE}={tok}', 'X-Real-IP': '10.0.0.1'}
        # Warm cache
        self.assertEqual(self.http.get('/static/app.js', headers=cookie_hdrs).status_code, 200)

        with patch.object(store, 'break_glass_session', wraps=store.break_glass_session) as bg_mock:
            r = self.http.get('/static/app.js', headers=cookie_hdrs)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(bg_mock.call_count, 0)

            r_rpc = self.http.post(
                '/api/rpc',
                headers={**cookie_hdrs, 'X-AI-Request': '1', 'Origin': lc.ORIGIN},
                json={'op': 'portal_whoami', 'args': {}},
            )
            self.assertEqual(r_rpc.status_code, 200)
            self.assertEqual(bg_mock.call_count, 1)

        # Auth still strictly enforced on /static/*
        self.assertEqual(self.http.get('/static/app.js', headers={'X-Real-IP': '10.0.0.1'}).status_code, 401)
        dev = store.tokens_create('static-deny-' + tag())['token']
        self.assertEqual(self.http.get('/static/app.js', headers={'Authorization': 'Bearer ' + dev}).status_code, 403)


class StaticBundleAndCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.server = server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)
        cls.web = {'Authorization': 'Bearer web-secret'}
        cls.web_html = {**cls.web, 'Accept': 'text/html,application/xhtml+xml'}
        cls.web_post = {**cls.web, 'X-AI-Request': '1', 'Origin': lc.ORIGIN}

    def setUp(self):   # a class before this one on the same worker may have left a sign-in required: the web token is then refused (401)
        with store.connect() as c:
            for tbl in ('portal_sessions', 'login_secrets', 'login_passkeys', 'login_failures', 'login_ip_failures', 'break_glass_sessions'):
                c.execute(f'DELETE FROM {tbl}')
        portal.invalidate_cache()

    def test_versioned_static_assets_and_bundles_gzip_and_cache_headers(self):
        v = self.server.asset_hash()
        self.assertRegex(v, r'^[0-9a-f]{12}$')

        for path, ctype in (
            ('/static/bundle-style.css', 'text/css'),
            ('/static/bundle-core.js', 'javascript'),
            ('/static/bundle-ui.css', 'text/css'),
            ('/static/bundle-ui.js', 'javascript'),
        ):
            r = self.http.get(f'{path}?v={v}', headers={**self.web, 'Accept-Encoding': 'gzip'})
            self.assertEqual(r.status_code, 200, path)
            self.assertIn(ctype, r.headers['content-type'], path)
            self.assertEqual(r.headers['cache-control'], 'public, max-age=31536000, immutable', path)
            self.assertEqual(r.headers.get('content-encoding'), 'gzip', path)
            self.assertIn('etag', r.headers, path)
            # 304 Not Modified on ETag match
            r304 = self.http.get(f'{path}?v={v}', headers={**self.web, 'If-None-Match': r.headers['etag']})
            self.assertEqual(r304.status_code, 304, path)
            self.assertEqual(r304.headers['cache-control'], 'public, max-age=31536000, immutable', path)
            # Unversioned or stale ?v= falls back to no-cache
            r_plain = self.http.get(path, headers=self.web)
            self.assertEqual(r_plain.headers['cache-control'], 'no-cache', path)
            r_stale = self.http.get(f'{path}?v=000000000000', headers=self.web)
            self.assertEqual(r_stale.headers['cache-control'], 'no-cache', path)

        # Individual static file with ?v=<hash> gets immutable, without ?v= gets no-cache
        r_imm = self.http.get(f'/static/app.js?v={v}', headers={**self.web, 'Accept-Encoding': 'gzip'})
        self.assertEqual(r_imm.status_code, 200)
        self.assertEqual(r_imm.headers['cache-control'], 'public, max-age=31536000, immutable')
        self.assertEqual(r_imm.headers.get('content-encoding'), 'gzip')
        self.assertEqual(self.http.get('/static/app.js', headers=self.web).headers['cache-control'], 'no-cache')

        # /api/rpc stays no-store and gzips large payloads
        r_rpc = self.http.post('/api/rpc', json={'op': 'list_projects', 'args': {}}, headers=self.web_post)
        self.assertEqual(r_rpc.status_code, 200)
        self.assertEqual(r_rpc.headers['cache-control'], 'no-store')

    def test_html_browser_rewriting_preserves_raw_deploy_check(self):
        v = self.server.asset_hash()
        raw_page = (ROOT / 'static/index.html').read_bytes()
        # Non-browser caller (deploy check / TestClient default Accept: */*) gets exact static/index.html
        self.assertEqual(self.http.get('/', headers=self.web).content, raw_page)

        # Browser caller (Accept: text/html) gets rewritten HTML referencing bundles + ?v=<hash>
        r_home = self.http.get('/', headers=self.web_html)
        self.assertEqual(r_home.status_code, 200)
        self.assertIn('Accept', r_home.headers.get('vary', ''))
        body = r_home.text
        self.assertIn(f'href="static/bundle-style.css?v={v}"', body)
        self.assertIn(f'src="static/js/theme-boot.js?v={v}"', body)
        self.assertIn(f'src="static/bundle-core.js?v={v}" defer', body)
        self.assertIn(f'src="static/js/look.js?v={v}" defer', body)
        self.assertNotIn('src="static/js/base.js"', body)
        self.assertNotIn('src="static/app.js"', body)

        # /classic with Accept: text/html omits look.js and look-toggle
        r_classic = self.http.get('/classic', headers=self.web_html)
        self.assertEqual(r_classic.status_code, 200)
        self.assertIn(f'src="static/bundle-core.js?v={v}" defer', r_classic.text)
        self.assertNotIn('look.js', r_classic.text)
        self.assertNotIn('id="look-toggle"', r_classic.text)

    def test_every_page_of_its_own_names_the_version_of_what_it_loads(self):
        # 1.312.6: a proxy in front of the hub kept the clash screen's old styles for hours after an update. The pages are found by looking, so a new one is in this test by itself.
        v = self.server.asset_hash()
        pages = sorted(p.name for p in (ROOT / 'static').glob('*.html') if p.name != 'index.html')
        for want in ('alerts.html', 'clashes.html', 'login-setup.html', 'me.html', 'preview.html', 'setup-guide.html'):
            self.assertIn(want, pages)
        for page in pages:
            with self.subTest(page=page):
                at = '/me' if page == 'me.html' else '/static/' + page
                r = self.http.get(at, headers=self.web_html)
                self.assertEqual((r.status_code, r.headers['cache-control']), (200, 'no-cache'))
                self.assertIn("script-src 'self'", r.headers['content-security-policy'])
                self.assertEqual(r.headers['x-frame-options'], 'DENY')
                named = [x for x in re.findall(r'(?:src|href)="([^"]+)"', r.text) if re.search(r'\.(?:js|css)(?:\?|$)', x)]
                self.assertTrue(named)
                for x in named:
                    self.assertTrue(x.endswith('?v=' + v), x)
                    rel = x.split('?')[0]
                    rel = rel[7:] if page == 'me.html' else rel
                    self.assertIn(rel, self.server._asset_state()['tracked'])   # its text counts for the version, so the address changes with it
                    got = self.http.get('/static/' + rel + '?v=' + v, headers=self.web)
                    self.assertEqual((got.status_code, got.headers['cache-control']), (200, 'public, max-age=31536000, immutable'), x)
                if page != 'me.html':
                    self.assertEqual(self.http.get(at, headers=self.web).content, (ROOT / 'static' / page).read_bytes())   # who is no browser gets the file
                    self.assertEqual(self.http.get(at, headers={**self.web_html, 'If-None-Match': r.headers['etag']}).status_code, 304)
                    self.assertEqual(self.http.head(at, headers=self.web_html).content, b'')

    def test_bundle_integrity_and_node_syntax_check(self):
        v = self.server.asset_hash()
        core_js = self.http.get(f'/static/bundle-core.js?v={v}', headers=self.web).text
        ui_js = self.http.get(f'/static/bundle-ui.js?v={v}', headers=self.web).text
        style_css = self.http.get(f'/static/bundle-style.css?v={v}', headers=self.web).text
        ui_css = self.http.get(f'/static/bundle-ui.css?v={v}', headers=self.web).text

        self.assertIn(f'window.__AIHUB_ASSET_V="{v}"', core_js)
        self.assertIn('window.__AIHUB_BUNDLED=1', core_js)
        for marker in ('// === js/base.js ===', '// === js/locks.js ===', '// === js/admins.js ===', '// === js/offsite.js ===', '// === app.js ==='):
            self.assertIn(marker, core_js)
        self.assertLess(core_js.index('// === js/admins.js ==='), core_js.index('// === app.js ==='))
        self.assertIn('// === ui/core.js ===', ui_js)
        self.assertIn('// === ui/start.js ===', ui_js)
        self.assertLess(ui_js.index('// === ui/core.js ==='), ui_js.index('// === ui/start.js ==='))
        self.assertIn('/* === style.css === */', style_css)
        self.assertIn('/* === palettes.css === */', style_css)
        self.assertIn('/* === ui/ui.css === */', ui_css)
        self.assertIn('/* === ui/extras.css === */', ui_css)

        if shutil.which('node'):
            tmp = Path(tempfile.mkdtemp(prefix='perf-js-'))
            self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
            for name, src in (('bundle-core.js', core_js), ('bundle-ui.js', ui_js)):
                f = tmp / name
                f.write_text(src, encoding='utf-8')
                res = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True, timeout=30)
                self.assertEqual(res.returncode, 0, f'{name}: {res.stderr}')

    def test_proxy_templates_allow_static_caching_and_preserve_no_store_elsewhere(self):
        swag = (ROOT / 'deploy/ai-hub.subfolder.conf.template').read_text(encoding='utf-8')
        m_swag_static = re.search(r'location \^~ /ai/static/\s*\{([^}]*)\}', swag, re.S)
        self.assertIsNotNone(m_swag_static)
        self.assertNotIn('no-store', m_swag_static.group(1))
        self.assertIn('add_header Cache-Control "no-store" always;', swag)

        caddy = (ROOT / 'deploy/standalone/Caddyfile').read_text(encoding='utf-8')
        self.assertIn('encode zstd gzip', caddy)
        pos_static = caddy.find('handle {$AI_HUB_PATH:/ai}/static/*')
        pos_portal = caddy.find('handle {$AI_HUB_PATH:/ai}/*')
        self.assertTrue(0 <= pos_static < pos_portal)
        self.assertNotIn('no-store', caddy[pos_static:pos_portal])
        self.assertIn('Cache-Control "no-store"', caddy[pos_portal:])

        rel_nginx = (ROOT / 'release/template/deploy/nginx.conf.template').read_text(encoding='utf-8')
        self.assertIn('gzip on;', rel_nginx)
        m_rel_static = re.search(r'location \^~ __AI_HUB_PATH__/static/\s*\{([^}]*)\}', rel_nginx, re.S)
        self.assertIsNotNone(m_rel_static)
        self.assertNotIn('no-store', m_rel_static.group(1))
        self.assertIn('add_header Cache-Control "no-store" always;', rel_nginx)

        # gateway_app passes immutable static Cache-Control through and keeps /api/* no-store
        from hub_tests.p1_auth_cases import _load_mod, _send_asgi
        gw = _load_mod('perf_gateway_app', ROOT / 'deploy/host/gateway_app.py')
        v = self.server.asset_hash()
        st, hdrs, _ = _send_asgi(gw.app, 'GET', f'/ai/static/bundle-core.js', headers=self.web)
        self.assertEqual(st, 200)
        self.assertEqual(hdrs.get('cache-control'), 'no-cache')
        st2, hdrs2, _ = _send_asgi(gw.app, 'POST', '/ai/api/rpc', headers=self.web_post, body=b'{"op":"list_projects","args":{}}')
        self.assertEqual(st2, 200)
        self.assertEqual(hdrs2.get('cache-control'), 'no-store')


class ProjectActivitySummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)
        cls.web_post = {'Authorization': 'Bearer web-secret', 'X-AI-Request': '1', 'Origin': lc.ORIGIN}

    def tearDown(self):
        single()

    def test_index_used_window_filtering_and_scoping(self):
        p1 = store.create_project('Act 1 ' + tag())['id']
        p2 = store.create_project('Act 2 ' + tag())['id']
        save(p1, {'a.txt': '1'})
        save(p1, {'a.txt': '2'})
        save(p2, {'b.txt': '1'})
        age(p1, [1], 45)  # rev 1 is 45 days old -> outside 30-day window

        # Verify checkpoints_created index exists and is used
        if not _db.PG:   # SQLite's query plans (PostgreSQL plans its own)
            with store.connect() as c:
                plan = ' '.join(str(r[-1]) for r in c.execute('EXPLAIN QUERY PLAN SELECT project,created FROM checkpoints WHERE created>=? ORDER BY created ASC', (time.time() - 30 * 86400,)).fetchall())
            self.assertIn('checkpoints_created', plan)

        # Full summary (30d): p1 has only rev 2, p2 has rev 1
        s30 = store.project_activity_summary(days=30)
        self.assertEqual(len(s30.get(p1, [])), 1)
        self.assertEqual(len(s30.get(p2, [])), 1)
        # 60d includes both revs of p1, sorted ascending
        s60 = store.project_activity_summary(days=60)
        self.assertEqual(len(s60[p1]), 2)
        self.assertLess(s60[p1][0], s60[p1][1])

        # Restricted key only sees granted projects (both direct and over HTTP RPC)
        restr = store.tokens_create('act-restr-' + tag())
        store.device_restrict(restr['id'], True)
        store.access_grant(p1, restr['id'], True)
        s_restr = store.project_activity_summary(days=30, device_id=restr['id'])
        self.assertIn(p1, s_restr)
        self.assertNotIn(p2, s_restr)

        r_http = self.http.post('/api/rpc', json={'op': 'project_activity_summary', 'args': {'days': 30}}, headers={'Authorization': 'Bearer ' + restr['token']})
        self.assertEqual(r_http.status_code, 200, r_http.text)
        self.assertIn(p1, r_http.json())
        self.assertNotIn(p2, r_http.json())

        # Read-only key is permitted
        ro = store.tokens_create('act-ro-' + tag())
        store.key_policy(ro['id'], True, True)
        r_ro = self.http.post('/api/rpc', json={'op': 'project_activity_summary', 'args': {'days': 30}}, headers={'Authorization': 'Bearer ' + ro['token']})
        self.assertEqual(r_ro.status_code, 200, r_ro.text)

        # Multi-user person key only sees member projects
        store.hub_mode_set('multi')
        alice = store.person_add('Alice ' + tag(), 'member')['id']
        store.project_member_set(p2, alice, 'member')
        ak = store.tokens_create('alice-act-' + tag(), alice)
        r_alice = self.http.post('/api/rpc', json={'op': 'project_activity_summary', 'args': {'days': 30}}, headers={'Authorization': 'Bearer ' + ak['token']})
        self.assertEqual(r_alice.status_code, 200, r_alice.text)
        self.assertIn(p2, r_alice.json())
        self.assertNotIn(p1, r_alice.json())

        # Validation
        for bad in (0, -5, True, 'ten'):
            with self.assertRaises(ValueError):
                store.project_activity_summary(days=bad)


class FastHubStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        import server
        cls.http = TestClient(server.app, follow_redirects=False, raise_server_exceptions=False)
        cls.web_post = {'Authorization': 'Bearer web-secret', 'X-AI-Request': '1', 'Origin': lc.ORIGIN}

    def test_blob_sizes_triggers_backfill_and_query_plans(self):
        p = store.create_project('BlobSizes ' + tag())['id']
        data1 = os.urandom(3333)
        data2 = os.urandom(4444)
        h1, h2 = sha(data1), sha(data2)
        store.put_blob(h1, data1)
        save(p, {'two.bin': data2})

        with store.connect() as c:
            self.assertEqual(c.execute('SELECT size FROM blob_sizes WHERE hash=?', (h1,)).fetchone()[0], 3333)
            self.assertEqual(c.execute('SELECT size FROM blob_sizes WHERE hash=?', (h2,)).fetchone()[0], 4444)
            # Simulate pre-upgrade DB: clear blob_sizes and ready flag, then ensure lazy backfill restores exact totals
            c.execute('DELETE FROM blob_sizes')
            c.execute("DELETE FROM meta WHERE key='blob_sizes_ready'")
        _status.invalidate_storage_cache()

        st = store.hub_status()
        with store.connect() as c:
            raw_sum = c.execute('SELECT coalesce(sum(length(data)),0) FROM blobs').fetchone()[0]
            tbl_sum = c.execute('SELECT coalesce(sum(size),0) FROM blob_sizes').fetchone()[0]
            self.assertEqual(tbl_sum, raw_sum)
            self.assertTrue(_blobs._blob_sizes_ready(c))
            # SQLite only: verify query plans use CROSS JOIN projects->checkpoints and partial index big_blobs_incomplete
            if not _db.PG:
                p_join = ' '.join(str(r[-1]) for r in c.execute('EXPLAIN QUERY PLAN SELECT k.manifest FROM projects p CROSS JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision').fetchall())
                self.assertIn('SCAN p', p_join)
                self.assertIn('SEARCH k USING INDEX', p_join)
                self.assertLess(p_join.index('SCAN p'), p_join.index('SEARCH k'))
                p_big = ' '.join(str(r[-1]) for r in c.execute('EXPLAIN QUERY PLAN SELECT sum(length(p.data)) FROM big_blobs b CROSS JOIN big_parts p ON b.hash=p.hash WHERE b.complete IS NULL').fetchall())
                self.assertIn('big_blobs_incomplete', p_big)
        self.assertGreaterEqual(st['file_bytes'], 3333 + 4444)

        # Delete project cleans up unreferenced blob -> trigger removes row from blob_sizes too
        store.project_delete(p, confirm=p)
        with store.connect() as c:
            self.assertIsNone(c.execute('SELECT size FROM blob_sizes WHERE hash=?', (h2,)).fetchone())

    def test_hub_status_include_storage_false_and_storage_cache_invalidation(self):
        full = store.hub_status(include_storage=True)
        fast = store.hub_status(include_storage=False)
        for k in ('file_bytes', 'file_bytes_latest', 'files_latest', 'upload_bytes'):
            self.assertIn(k, full)
            self.assertNotIn(k, fast)
        for k in ('db_bytes', 'free_bytes', 'projects', 'checkpoints', 'blobs', 'devices', 'alerts', 'warnings'):
            self.assertIn(k, fast)

        # HTTP RPC supports include_storage=false
        r = self.http.post('/api/rpc', json={'op': 'hub_status', 'args': {'include_storage': False}}, headers=self.web_post)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn('file_bytes', r.json())
        self.assertIn('projects', r.json())

        # Storage cache hits on repeated read-only calls (verify _ensure_blob_sizes is not called on cache hit)
        _status.invalidate_storage_cache()
        s1 = store.hub_status()
        with patch.object(_status, '_ensure_blob_sizes', side_effect=AssertionError('should hit storage cache')):
            s2 = store.hub_status()
        self.assertEqual(s1['file_bytes'], s2['file_bytes'])

        # Any blob mutation invalidates storage cache immediately
        extra = os.urandom(1234)
        store.put_blob(sha(extra), extra)
        s3 = store.hub_status()
        self.assertEqual(s3['file_bytes'] - s1['file_bytes'], 1234)
