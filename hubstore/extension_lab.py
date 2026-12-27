"""Plugin development and compatibility (hub 1.193.0; EXTENSION-LAB of the roadmap's longer-term features, docs/orchestration-roadmap.md;
docs/extension-lab.md). For people who write plugins (docs/plugins.md) and owners who install or update them.

- ext_check reads a plugin.json (or its ZIP) without installing it and says, before anything is installed: whether this hub accepts it (the
  same check as installing), the permissions it asks for in plain words, and its compatibility with each supported hub version, naming the
  exact incompatibility (a version older than the plugin's "hub" line, or older than a feature it uses, such as data collectors in 1.113.0).
  The supported versions are an owner's list (ext_settings_set), by default the first hub with plugins, the first with data collectors and this
  hub. A version newer than this hub is listed as not checked.
- ext_lab_run is the local test hub: a separate Python process with a data folder of its own (deleted afterwards) on the code this hub runs.
  There the plugin is installed and turned on with what it asks for; each widget is placed; each board job and agent adds its board work in a
  lab project; a data collector reads sample events (a board task, an agent at work, a quick hand-off) with its own key, and a kind it did
  not ask for is refused. Each step is test evidence, kept with the manifest's SHA-256, the plugin's version and the hub version.
- ext_update_review, beside the plugins and marketplace update screens, shows a waiting update next to the version in use: permissions
  added and removed, whether its words changed, whether it would go in by itself, its compatibility here and the lab evidence for that very
  manifest. An update that asks for more access waits for an owner's yes (plugin_update_apply or the marketplace's update), and the version
  in use keeps running meanwhile.

No plugin code runs here: a plugin's screens (1.310.0) are opened and asked for as the browser would, and never run. New tables only; plain SQL."""
import base64, hashlib, json, os, subprocess, sys, tempfile, time
from hubstore.db import connect
from hubstore.formats import _cut

FEATURES = (('1.100.0', 'plugins', 'plugin format 1 (widgets, agents and board jobs)'), ('1.113.0', 'collect', 'data collectors ("collect")'), ('1.310.0', 'app', 'screens of its own ("app")'), ('1.336.0', 'items', 'how agents make its items ("items", "guide")'))
EXT_VERSIONS_MAX = 8
STEPS = ('check', 'install', 'turn_on', 'widgets', 'jobs', 'agents', 'collect', 'refused_kind', 'screens')   # and refused_call, for each kind of call that a plugin with screens did not ask for

with connect() as c:
    c.executescript('''
 CREATE TABLE IF NOT EXISTS ext_runs(id INTEGER PRIMARY KEY AUTOINCREMENT,plugin TEXT NOT NULL,version TEXT NOT NULL,sha TEXT NOT NULL,hub TEXT NOT NULL,
  ok INTEGER NOT NULL,steps TEXT NOT NULL,samples TEXT NOT NULL DEFAULT '{}',seconds REAL,at REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 ''')


def _vk(v): from hubstore.plugins import _pl_vkey; return _pl_vkey(v)
def _hub_v(): from hubstore.plugins import _pl_hub_version; return _pl_hub_version()
def _sha(m): return hashlib.sha256(json.dumps(m, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def ext_settings():
    """Admin: the hub versions plugins are checked against."""
    with connect() as c:
        r = c.execute("SELECT value FROM meta WHERE key='extension_lab'").fetchone()
    try: s = json.loads(r[0]) if r else {}
    except ValueError: s = {}
    vs = s.get('versions') if isinstance(s.get('versions'), list) else None
    return dict(versions=vs or [FEATURES[0][0], FEATURES[1][0], _hub_v()], current=_hub_v())


def ext_settings_set(versions: list, _actor=None):
    """Admin (owner): the hub versions a plugin is checked against (up to 8, such as 1.100.0)."""
    import re
    from hubstore.admins import _owner_actor
    _owner_actor(_actor)
    if not isinstance(versions, list) or not 1 <= len(versions) <= EXT_VERSIONS_MAX or any(not isinstance(v, str) or not re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}', v) for v in versions):
        raise ValueError(f'versions: 1 to {EXT_VERSIONS_MAX} hub versions such as 1.100.0')
    vs = sorted(set(versions), key=_vk)
    with connect() as c:
        c.execute("INSERT INTO meta(key,value) VALUES('extension_lab',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(dict(versions=vs)),))
    return ext_settings()


def compat(m, versions):
    """For each version: ok, or the exact reasons the plugin cannot run there. m is a checked manifest."""
    cur = _hub_v(); out = []
    for v in versions:
        why = []
        for since, key, what in FEATURES:
            used = key == 'plugins' or (key in ('collect', 'app') and m.get(key)) or key == 'items' and bool(m.get('app')) and (bool(m['app'].get('guide')) or any(d.get('items') for d in m['app']['data']))
            if used and _vk(v) < _vk(since): why.append(f'{what} came in hub {since}')
        if m.get('hub') and _vk(v) < _vk(m['hub'][2:]): why.append(f"plugin.json says it needs hub {m['hub'][2:]} or newer")
        note = 'newer than this hub: not checked against it' if _vk(v) > _vk(cur) else ''
        out.append(dict(version=v, ok=not why, problems=why, note=note, this_hub=v == cur))
    return out


def _manifest_of(manifest, zip_b64):
    from hubstore.plugins import _pl_read, _pl_manifest, _pl_source
    if zip_b64: return _pl_source(None, dict(upload=True), None, zip_b64, '')[0], None   # 1.310.0: with its files, when it has screens
    raw = _pl_read(manifest)
    m = _pl_manifest(raw)
    if m.get('app'): raise ValueError('A plugin with screens comes as a ZIP that holds plugin.json and its files')
    return m, raw


def ext_check(manifest: dict | str | None = None, zip_b64: str = '', versions: list | None = None):
    """Admin: check a plugin before installing it: accepted here or not (and why), the permissions it asks for, compatibility with each
    supported hub version, the latest lab evidence for this exact manifest and, when a version is installed, what would change."""
    from hubstore.plugins import _pl_perm_text, _pl_perms, _pl_row, _pl_load
    try: m, _ = _manifest_of(manifest, zip_b64)
    except ValueError as e: return dict(accepted=False, problem=str(e))
    vs = versions if isinstance(versions, list) and versions else ext_settings()['versions']
    out = dict(accepted=True, id=m['id'], name=m['name'], version=m['version'], sha256=_sha(m),
               permissions=[dict(id=p, text=_pl_perm_text(p, m)) for p in _pl_perms(m)],
               compatibility=compat(m, vs), evidence=_evidence(_sha(m)))
    with connect() as c:
        r = _pl_row(c, m['id']) if c.execute('SELECT 1 FROM plugins WHERE id=?', (m['id'],)).fetchone() else None
        if r:
            p = _pl_load(r)
            out['installed'] = _diff(p['m'], m, p['approved'], p['state'])
    return out


def _diff(old, new, approved, state):
    from hubstore.plugins import _pl_perm_text, _pl_perms, _pl_text_sig
    a, b = set(_pl_perms(old)), set(_pl_perms(new))
    added = [x for x in _pl_perms(new) if x not in a]
    return dict(version=old.get('version'), on=state == 'on', added=[dict(id=x, text=_pl_perm_text(x, new)) for x in added],
                removed=sorted(a - b), needs_consent=[x for x in added if x not in approved], words_changed=_pl_text_sig(old) != _pl_text_sig(new))


def _evidence(sha):
    with connect() as c:
        r = c.execute('SELECT * FROM ext_runs WHERE sha=? ORDER BY at DESC LIMIT 1', (sha,)).fetchone()
    return None if not r else dict(id=r['id'], ok=bool(r['ok']), hub=r['hub'], at=r['at'], version=r['version'], steps=json.loads(r['steps']), seconds=r['seconds'])


def ext_lab_run(manifest: dict | str | None = None, zip_b64: str = '', timeout: int = 120, _actor=None):
    """Admin: try a plugin in a local test hub (a separate process and data folder, deleted afterwards). Changes nothing on this hub but the
    evidence it keeps. Returns {ok, steps, samples, seconds}."""
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 10 <= timeout <= 600: raise ValueError('timeout is 10 to 600 seconds')
    m, raw = _manifest_of(manifest, zip_b64)
    from hubstore.admins import admin_name
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    began = time.time()
    with tempfile.TemporaryDirectory(prefix='aihub-lab-') as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith(('AI_DB', 'AI_PG', 'DATABASE_URL', 'AI_FAILOVER'))}
        env.update(AI_DATA=tmp, AI_BACKGROUND='0', WEB_TOKEN_FILE=os.path.join(tmp, 'web-token'), AI_SETUP_CODE_FILE=os.path.join(tmp, 'no-setup-code'),
                   AIHUB_CONFIG=os.path.join(tmp, 'client.json'), PYTHONDONTWRITEBYTECODE='1')
        with open(env['WEB_TOKEN_FILE'], 'w') as f: f.write(os.urandom(16).hex())
        path = os.path.join(tmp, 'plugin.zip' if zip_b64 else 'plugin.json')
        with open(path, 'wb') as f: f.write(base64.b64decode(zip_b64) if zip_b64 else json.dumps(raw).encode())
        try:
            r = subprocess.run([sys.executable, '-m', 'hubstore.extension_lab', path], cwd=root, env=env, capture_output=True, text=True, timeout=timeout)
            lines = [l for l in r.stdout.splitlines() if l.startswith('{')]
            got = json.loads(lines[-1]) if lines else dict(ok=False, steps=[dict(step='error', ok=False, detail=_cut((r.stderr or r.stdout)[-300:], 300))], samples={})
        except subprocess.TimeoutExpired:
            got = dict(ok=False, steps=[dict(step='timeout', ok=False, detail=f'the lab did not finish in {timeout} s')], samples={})
    got['seconds'] = round(time.time() - began, 1)
    with connect() as c:
        cur = c.execute('INSERT INTO ext_runs(plugin,version,sha,hub,ok,steps,samples,seconds,at,by) VALUES(?,?,?,?,?,?,?,?,?,?)',
                        (m['id'], m['version'], _sha(m), _hub_v(), int(bool(got.get('ok'))), json.dumps(got.get('steps', [])),
                         _cut(json.dumps(got.get('samples', {})), 60000), got['seconds'], time.time(), admin_name(_actor) if _actor else 'you'))
        got['evidence'] = cur.lastrowid
    got.update(plugin=m['id'], version=m['version'], sha256=_sha(m), hub=_hub_v())
    return got


def ext_runs_list(plugin: str = ''):
    """Admin: the lab's evidence, newest first (one plugin's, or all)."""
    with connect() as c:
        return [dict(id=r['id'], plugin=r['plugin'], version=r['version'], sha256=r['sha'], hub=r['hub'], ok=bool(r['ok']), steps=json.loads(r['steps']),
                     samples=json.loads(r['samples'] or '{}'), seconds=r['seconds'], at=r['at'], by=r['by'])
                for r in c.execute("SELECT * FROM ext_runs WHERE (?='' OR plugin=?) ORDER BY at DESC LIMIT 50", (plugin, plugin))]


def ext_update_review(id: str):
    """Admin: a plugin's waiting update (from GitHub or the marketplace) next to the version in use: permissions added and removed, changed
    words, whether it would go in by itself, its compatibility on this hub and the lab evidence for that manifest."""
    from hubstore.plugins import _pl_row, _pl_load, _pl_j, _pl_manifest, _pl_safe, _pl_needs_hub
    with connect() as c:
        r = _pl_row(c, id)
        if not r: raise ValueError('No such plugin')
        p = _pl_load(r)
        pend = c.execute('SELECT manifest FROM plugin_pending WHERE plugin=?', (id,)).fetchone()
        raw, source = (_pl_j(pend[0], {}), 'github') if pend and pend[0] else ({}, '')
        if not raw:
            mp = c.execute("SELECT package FROM market_pending WHERE kind='plugin' AND name=?", (id,)).fetchone()
            if mp:
                try: raw, source = (json.loads(mp[0]).get('manifest') or {}), 'marketplace'
                except ValueError: raw = {}
    if not raw: return dict(id=id, waiting=False, version=p['m'].get('version'))
    m = _pl_manifest(raw, code=(raw.get('app') or {}).get('code', ''))
    d = _diff(p['m'], m, p['approved'], p['state'])
    return dict(id=id, waiting=True, source=source, version=p['m'].get('version'), new_version=m['version'], **{k: v for k, v in d.items() if k != 'version'},
                goes_in_by_itself=_pl_safe(p, m), blocked_here=_pl_needs_hub(m), compatibility=compat(m, [_hub_v()]),
                evidence=_evidence(_sha(m)), keeps_running='The version in use keeps running until an owner puts the update in.')


# ---- the lab itself (runs in its own process) --------------------------------------------------------------------------------------------
def _check(out, step, ok, detail=''):
    out.append(dict(step=step, ok=bool(ok), detail=_cut(str(detail), 300)))
    if not ok: raise AssertionError(f'{step}: {detail}')


def lab(path):
    """Install and exercise the plugin at path in the hub storage this process uses (a fresh one)."""
    out = []; samples = {}; res = dict(ok=False, steps=out, samples=samples)
    try:
        import store
        from hubstore import plugins as pl, plugin_data as pd
        with open(path, 'rb') as f: data = f.read()
        give = dict(zip_b64=base64.b64encode(data).decode()) if path.endswith('.zip') else dict(manifest=json.loads(data))
        raw = pl._pl_unzip(data)[0] if path.endswith('.zip') else give['manifest']
        _check(out, 'check', store.plugin_check(**give), 'the hub accepts the manifest')
        store.plugin_install(**give)
        _check(out, 'install', True, f"installed version {raw.get('version')}")
        with store.connect() as c: m = pl._pl_load(pl._pl_row(c, raw['id']))['m']
        perms = pl._pl_perms(m)
        store.plugin_turn_on(raw['id'], approve=perms)
        _check(out, 'turn_on', True, 'turned on with: ' + ', '.join(perms))
        lab_p = store.create_project('Plugin lab')['id']
        store.plugin_settings_set(raw['id'], **(dict(projects=[lab_p]) if (m['jobs'] or m['agents']) else {}), **(dict(data_projects='all') if m.get('collect') else {}))
        if m['widgets']:
            with store.connect() as c: rows = pl.plugin_widget_rows(c)
            ids = {r.get('id') if isinstance(r, dict) else r[0] for r in rows} if rows else set()
            have = [w['key'] for w in m['widgets'] if pl._pl_wid(raw['id'], w['key']) in ids]
            _check(out, 'widgets', len(have) == len(m['widgets']), f"{len(have)} of {len(m['widgets'])} widget(s) offered to people's pages")
        else: out.append(dict(step='widgets', ok=True, detail='none'))
        if m['jobs']:
            made = [store.plugin_job_run_now(raw['id'], j['key'], lab_p if j['project'] == 'each' else '')['title'] for j in m['jobs']]
            _check(out, 'jobs', len(made) == len(m['jobs']), f"{len(made)} board job run(s) added: " + '; '.join(made)[:200])
        else: out.append(dict(step='jobs', ok=True, detail='none'))
        if m['agents']:
            for a in m['agents']: store.plugin_agent_task(raw['id'], a['key'], 'Lab task for ' + a['name'], 'A test from the plugin lab.', lab_p)
            _check(out, 'agents', True, f"{len(m['agents'])} agent(s) took board work")
        else: out.append(dict(step='agents', ok=True, detail='none'))
        reads = (m.get('collect') or {}).get('reads') or []
        if reads:
            store.board_task_add('Sample task for the collector', 'Sample events from the plugin lab.', project_id=lab_p)
            k = store.tokens_create('Lab computer')['id']
            store.agent_status_report(k, agent='lab-agent', state='working', session='lab', project_id=lab_p, task='Sample work for the collector')
            key = store.plugin_data_key_new(raw['id'])['key']
            data = store.plugin_data_read(key, kinds=reads, limit=5)
            for kind in reads: samples[kind] = (data.get(kind) if isinstance(data, dict) else None) or []
            _check(out, 'collect', isinstance(data, dict), 'read ' + ', '.join(f'{k}: {len(samples[k]) if isinstance(samples[k], list) else 1}' for k in reads))
            other = next((x for x in pl.PL_READS if x not in reads), None)
            if other:
                try: store.plugin_data_read(key, kinds=[other]); refused = False
                except Exception: refused = True
                _check(out, 'refused_kind', refused, f'reading {other}, which it did not ask for, is refused')
            else: out.append(dict(step='refused_kind', ok=True, detail='it asks for every kind'))
        else:
            out.append(dict(step='collect', ok=True, detail='none')); out.append(dict(step='refused_kind', ok=True, detail='no data collector'))
        app = m.get('app')
        if app:   # 1.310.0: every screen opens, answers, and may not do what it did not ask for
            from hubstore import plugin_app as pa, plugin_calls as pc
            store.plugin_settings_set(raw['id'], app_projects=[lab_p]); me = pc.pc_portal(None)
            with store.connect() as c: parts = [x for x in pa.pa_parts(c, dict(id=raw['id'], m=m)) if not x['ready']]
            if parts: out.append(dict(step='screens', ok=True, detail='not opened: ' + ', '.join(x['name'] for x in parts) + ' would be downloaded first'))
            else:
                for s in app['screens']:
                    where = lab_p if s['where'] == 'project' else ''
                    got = pc.pc_open(me, raw['id'], s['key'], where)
                    page = pa.pa_file(pa.pa_opened(got['url'].split('/')[2]), s['entry']) if got.get('url') else None
                    _check(out, 'screens', page and 'ok' in pc.pc_call(me, raw['id'], 'hello', {}, where), f"{s['title']} opens" if page else str(got.get('refused')))
            for method, asked in (('files.list', app['files']['read']), ('data.usage', app['data']), ('board.list', app['board'])):
                if not asked: _check(out, 'refused_call', 'refused' in pc.pc_call(me, raw['id'], method, {}, lab_p), f'{method}, which it did not ask for, is refused')
        else: out.append(dict(step='screens', ok=True, detail='none'))
        res['ok'] = True
    except AssertionError: res['ok'] = False
    except Exception as e:
        out.append(dict(step='error', ok=False, detail=_cut(f'{type(e).__name__}: {e}', 300))); res['ok'] = False
    return res


if __name__ == '__main__':
    if not os.environ.get('AI_DATA') or len(sys.argv) < 2: raise SystemExit('Run by ext_lab_run: it needs a fresh AI_DATA and the plugin.json path.')
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()): got = lab(sys.argv[1])
    print(json.dumps(got, default=str))
