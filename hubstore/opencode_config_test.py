"""The test an OpenCode config passes before any worker uses it (hub 1.136.0; docs/opencode-config.md, "The test before use").

hubstore/opencode_setup.py keeps the config versions and key files. Its config_check reads a config (JSON, no keys written in it, no hub
tools). This adds what a worker would find out only when a task starts:

1. Schema: every top-level field is one OpenCode knows, and the fields the hub lets through have the shape OpenCode's schema wants
   (an MCP server is {"type": "remote", "url": ...} or {"type": "local", "command": [...]}, instructions a list of text, and so on).
2. Models: a model named in an agent, mode or command must be the worker's own. A worker has exactly one provider and model, the one the
   board picked for the task (deploy/opencode/start.mjs), so any other name makes that agent fail.
3. Internet: a remote MCP server is reached over HTTPS on port 443, and its site must be on the project's internet allow list (for a
   project's own config), or is listed as needed by each project (for the hub's config).
4. A live try: the hub sends each remote MCP server (up to 8) the MCP "initialize" request, with the key files the config names filled in
   from the sealed store, and reads only the status. A server that turns the key away (401, 403), is not there (404) or cannot be reached
   fails the test. Only public internet addresses are tried; nothing follows a redirect; no reply text or key ever leaves this module.

A config that fails stays a draft with its reasons, and the version in use stays in use (opencode_setup._save, _set_use). A new version of a
key file is tried the same way against the configs in use that read it; a version that fails is not given to workers while an earlier one
passes (opencode_setup.opencode_key_fetch)."""
import ipaddress, json, re, socket, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

from hubstore.db import connect

KNOWN_FIELDS = {'$schema', 'theme', 'keybinds', 'tui', 'command', 'watcher', 'plugin', 'snapshot', 'share', 'autoshare', 'autoupdate',
                'disabled_providers', 'enabled_providers', 'model', 'small_model', 'username', 'mode', 'agent', 'provider', 'providers',
                'mcp', 'formatter', 'lsp', 'instructions', 'layout', 'permission', 'tools', 'enterprise', 'experimental', 'compaction',
                'server', 'logLevel'}
REMOTE_FIELDS = {'type', 'url', 'enabled', 'headers', 'oauth', 'timeout'}
LOCAL_FIELDS = {'type', 'command', 'environment', 'enabled', 'timeout'}
WORKER_MODELS_FALLBACK = ('deeprelay/deepseek-v4.1-flash', 'vibe/mistral-large-4', 'vibe/glm-5.3')
TRY_MAX = 8; TRY_TIMEOUT = 8; REPLY_READ = 4096
TEST_REPORT_MAX = 8000
INIT_BODY = json.dumps(dict(jsonrpc='2.0', id=1, method='initialize', params=dict(
    protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='aihub-config-test', version='1')))).encode()

with connect() as c:
    c.executescript('''
    CREATE TABLE IF NOT EXISTS opencode_config_tests(scope TEXT NOT NULL,owner TEXT NOT NULL,version INTEGER NOT NULL,at REAL NOT NULL,ok INTEGER NOT NULL,
     report TEXT NOT NULL,PRIMARY KEY(scope,owner,version));
    CREATE TABLE IF NOT EXISTS opencode_key_tests(account TEXT NOT NULL,name TEXT NOT NULL,version INTEGER NOT NULL,at REAL NOT NULL,ok INTEGER NOT NULL,
     report TEXT NOT NULL,PRIMARY KEY(account,name,version));
    ''')


def worker_models():
    """The models a worker can run, read from the stack's start.mjs (the file the image is built from), else the list it had in 1.136.0."""
    from hubstore.worker_deploy import WORKER_STACK_DIR
    try:
        text = (WORKER_STACK_DIR / 'start.mjs').read_text(encoding='utf-8')
        found = re.findall(r"^\s*'([a-z0-9-]+/[A-Za-z0-9.:-]+)'\s*:", text, re.M)
        if found:
            return tuple(dict.fromkeys(found))
    except OSError:
        pass
    return WORKER_MODELS_FALLBACK


# ---- the parts of the test that need no network ------------------------------------------------------------------------------------
def _schema(data, problems, warnings):
    for k in data:
        if k not in KNOWN_FIELDS:
            problems.append(f'"{k}" is not a field OpenCode knows: OpenCode stops on a config with it')
    if 'instructions' in data and (not isinstance(data['instructions'], list) or not all(isinstance(x, str) for x in data['instructions'])):
        problems.append('"instructions" is a list of text, like ["Use the house style in STYLE.md"]')
    if 'tools' in data and (not isinstance(data['tools'], dict) or not all(isinstance(v, bool) for v in data['tools'].values())):
        problems.append('"tools" maps tool names to true or false')
    if 'plugin' in data:
        if not isinstance(data['plugin'], list) or not all(isinstance(x, str) for x in data['plugin']):
            problems.append('"plugin" is a list of package names')
        else:
            warnings.append('Plugins download code from npm when the worker starts: the project needs the npm preset on its internet allow list')
    for field in ('agent', 'mode', 'command', 'formatter', 'lsp'):
        v = data.get(field)
        if v is not None and (not isinstance(v, dict) or not all(isinstance(x, dict) for x in v.values())):
            problems.append(f'"{field}" maps names to settings, like {{"name": {{...}}}}')
    for name, srv in (data.get('mcp') or {}).items():
        if not isinstance(srv, dict):
            problems.append(f'MCP server "{name}": its settings are an object'); continue
        kind = srv.get('type')
        if kind == 'remote':
            extra = sorted(set(srv) - REMOTE_FIELDS)
            url = srv.get('url')
            if not isinstance(url, str) or not re.match(r'https?://', url):
                problems.append(f'MCP server "{name}": a remote server needs "url", like https://example.com/mcp')
            h = srv.get('headers')
            if h is not None and (not isinstance(h, dict) or not all(isinstance(k, str) and isinstance(x, str) for k, x in h.items())):
                problems.append(f'MCP server "{name}": "headers" maps header names to text')
        elif kind == 'local':
            extra = sorted(set(srv) - LOCAL_FIELDS)
            cmd = srv.get('command')
            if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) and x for x in cmd):
                problems.append(f'MCP server "{name}": a local server needs "command", a list like ["npx", "-y", "some-mcp-server"]')
            env = srv.get('environment')
            if env is not None and (not isinstance(env, dict) or not all(isinstance(x, str) for x in env.values())):
                problems.append(f'MCP server "{name}": "environment" maps names to text')
            warnings.append(f'MCP server "{name}" runs inside the worker, so the hub cannot try it here: its program must be in the worker '
                            'image or come from a site on the project\'s internet allow list')
        else:
            problems.append(f'MCP server "{name}": "type" is "remote" or "local"'); continue
        if extra:
            problems.append(f'MCP server "{name}": OpenCode does not know ' + ', '.join(f'"{x}"' for x in extra))
        for flag in ('enabled',):
            if flag in srv and not isinstance(srv[flag], bool):
                problems.append(f'MCP server "{name}": "{flag}" is true or false')
        if 'timeout' in srv and (type(srv['timeout']) is not int or srv['timeout'] <= 0):
            problems.append(f'MCP server "{name}": "timeout" is a whole number of milliseconds')


def _models(data, problems):
    have = worker_models()
    providers = sorted({m.split('/')[0] for m in have})
    for field in ('agent', 'mode', 'command'):
        for name, v in (data.get(field) or {}).items():
            if not isinstance(v, dict) or 'model' not in v:
                continue
            m = v['model']
            if not isinstance(m, str) or '/' not in m:
                problems.append(f'{field} "{name}": "model" is a provider and model, like {have[0]}')
            elif m.split('/')[0] not in providers:
                problems.append(f'{field} "{name}" names the provider "{m.split("/")[0]}": workers have only ' + ', '.join(providers))
            elif m not in have:
                problems.append(f'{field} "{name}" names the model "{m}", which workers do not have (they have ' + ', '.join(have) + ')')
            else:
                problems.append(f'{field} "{name}" names the model "{m}": a worker has only the model the board picked for the task, so leave '
                                '"model" out and this agent uses it')


def _remote_servers(data):
    out = []
    for name, srv in (data.get('mcp') or {}).items():
        if isinstance(srv, dict) and srv.get('type') == 'remote' and isinstance(srv.get('url'), str) and srv.get('enabled', True) is not False:
            out.append((name, srv))
    return out


def _host(url):
    try:
        u = urllib.parse.urlsplit(url)
        return (u.hostname or '').lower(), u.scheme, u.port
    except ValueError:
        return '', '', None


def _internet(c, data, project_id, problems, warnings):
    from hubstore.environments import project_egress
    servers = _remote_servers(data)
    if not servers:
        return
    allow = project_egress(c, project_id) if project_id else None
    for name, srv in servers:
        host, scheme, port = _host(srv['url'])
        if scheme != 'https' or (port not in (None, 443)):
            problems.append(f'MCP server "{name}": workers reach the internet over HTTPS on port 443 only, so its url must start with https:// '
                            'and name no other port')
            continue
        if allow is None:
            continue
        if not allow['enabled']:
            problems.append(f'MCP server "{name}" is on {host}, but this project\'s workers have no internet: turn it on in the project\'s '
                            f'settings (Internet for workers) and add {host}')
        elif host not in allow['allow']:
            problems.append(f'MCP server "{name}" is on {host}, which is not on this project\'s internet allow list: add it there')
    if allow is None:
        hosts = sorted({_host(s['url'])[0] for _, s in servers})
        warnings.append('Each project whose board work uses this config needs these sites on its internet allow list: ' + ', '.join(hosts))


# ---- the live try ------------------------------------------------------------------------------------------------------------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _public(host):
    """Every address host resolves to is a public internet address (the hub never tries a server in a private network)."""
    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        return None
    try:
        return bool(found) and all(ipaddress.ip_address(a.split('%')[0]).is_global for a in found)
    except ValueError:
        return False


def mcp_try(url, headers, timeout=TRY_TIMEOUT):
    """POST the MCP initialize request to url. Returns (status, error): status the HTTP status (0 when nothing answered), error a short
    reason of our own words, never the reply. Tests replace this (store.mcp_try)."""
    host = _host(url)[0]
    ok = _public(host)
    if ok is None:
        return 0, 'its name does not resolve'
    if not ok:
        return 0, 'it is not on the public internet'
    req = urllib.request.Request(url, data=INIT_BODY, method='POST', headers={
        **headers, 'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream', 'User-Agent': 'aihub-config-test'})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            r.read(REPLY_READ)
            return r.status, ''
    except urllib.error.HTTPError as e:
        return e.code, ''
    except (urllib.error.URLError, OSError, ValueError) as e:
        reason = getattr(e, 'reason', e)
        return 0, 'timed out' if 'timed out' in str(reason) else 'no answer'


def _fill(text, values):
    from hubstore.opencode_setup import KEY_REF_RE, ENV_REF_RE
    text = KEY_REF_RE.sub(lambda m: values.get(m.group(1), ''), text)
    return ENV_REF_RE.sub('', text)


def _key_values(c, account, names, override=None):
    """{name: (version, value)} for the key files a worker would get now (the pinned version, else the newest that did not fail its
    test), with override {name: (version, value)} standing in for one name."""
    from hubstore.opencode_setup import key_version_for, _purpose
    from hubstore import sealed
    out = {}
    for n in names:
        if override and n in override:
            out[n] = override[n]; continue
        r = key_version_for(c, account, n)
        if not r:
            continue
        try:
            out[n] = (r['version'], sealed.unseal(r['value'], _purpose(account, n, r['version'])))
        except sealed.SealError:
            continue
    return out


def _live(c, data, account, problems, warnings, checks, override=None):
    from hubstore.opencode_setup import KEY_REF_RE
    from hubstore import demo
    servers = _remote_servers(data)
    if not servers:
        return
    if demo.on():
        warnings.append('The demo hub does not try MCP servers'); return
    tries = []
    for name, srv in servers[:TRY_MAX]:
        host, scheme, port = _host(srv['url'])
        if scheme != 'https' or port not in (None, 443):
            continue
        blob = json.dumps([srv['url'], srv.get('headers') or {}])
        names = list(dict.fromkeys(KEY_REF_RE.findall(blob)))
        values = _key_values(c, account, names, override)
        missing = [n for n in names if n not in values]
        if missing:
            warnings.append(f'MCP server "{name}" was not tried: ' + ', '.join(missing) + ' is not on the hub (the worker\'s computer must have '
                            'it in its own secret store)')
            continue
        flat = {n: v for n, (_ver, v) in values.items()}
        headers = {k: _fill(v, flat) for k, v in (srv.get('headers') or {}).items()}
        tries.append((name, host, _fill(srv['url'], flat), headers, {n: ver for n, (ver, _v) in values.items()}))
    if len(servers) > TRY_MAX:
        warnings.append(f'Only the first {TRY_MAX} remote MCP servers were tried')
    if not tries:
        return
    with ThreadPoolExecutor(max_workers=min(8, len(tries))) as pool:
        results = list(pool.map(lambda t: mcp_try(t[2], t[3]), tries))
    for (name, host, _url, _h, used), (status, error) in zip(tries, results):
        status = status if type(status) is int else 0
        keys = ', '.join(f'{n} version {v}' for n, v in used.items())
        check = dict(server=name, host=host, status=status, keys=used)
        if 200 <= status < 300:
            check['ok'] = True
        elif status in (401, 403):
            check['ok'] = False
            problems.append(f'MCP server "{name}" turned the request away ({status}): ' +
                            (f'check the key file {keys}' if used else 'it needs a key: put one in a key file and name it in "headers"'))
        elif status == 404:
            check['ok'] = False
            problems.append(f'MCP server "{name}" answered 404: its url names no MCP server')
        elif status == 429:
            check['ok'] = True
            warnings.append(f'MCP server "{name}" answered 429 (too many requests): it is there, but try again later to test its key')
        elif 300 <= status < 500:
            check['ok'] = True
            warnings.append(f'MCP server "{name}" answered {status}: it is there, but did not take the MCP start request; check its url')
        else:
            check['ok'] = False
            problems.append(f'MCP server "{name}" could not be reached from the hub ({error or "status " + str(status)})')
        checks.append(check)


def config_test(text, project_id='', account=None, live=True, override=None):
    """Test one config as a worker would meet it. Returns {ok, problems, warnings, checks (one per MCP server tried: server, host, status,
    ok, keys {name: version}), at}. Never raises for a bad config, and never returns a key or a server's reply."""
    from hubstore.opencode_setup import config_check, OWNER
    account = account or OWNER
    out = dict(ok=False, problems=[], warnings=[], checks=[], at=time.time())
    chk = config_check(text)
    out['warnings'] += [w for w in chk['warnings'] if not w.startswith('Remote servers need')]
    if not chk['ok']:
        out['problems'] += chk['problems']; return out
    data = json.loads(chk['config'])
    _schema(data, out['problems'], out['warnings'])
    _models(data, out['problems'])
    with connect() as c:
        if project_id and not c.execute('SELECT 1 FROM projects WHERE id=?', (project_id,)).fetchone():
            raise ValueError('No such project: ' + project_id)
        _internet(c, data, project_id, out['problems'], out['warnings'])
        if not out['problems'] and live:
            _live(c, data, account, out['problems'], out['warnings'], out['checks'], override)
        held = {r[0] for r in c.execute('SELECT DISTINCT name FROM opencode_keys WHERE account=?', (account,))}
    for k in chk['keys']:
        if k not in held and not any(k in w for w in out['warnings']):
            out['warnings'].append(f'{k} is not on the hub: add it under Key files, or the worker\'s computer must have it in its own secret store')
    out['ok'] = not out['problems']
    return out


def _bounded(report):
    text = json.dumps(report, separators=(',', ':'))
    while len(text) > TEST_REPORT_MAX and (report['warnings'] or report['checks']):
        (report['warnings'] or report['checks']).pop()
        text = json.dumps(report, separators=(',', ':'))
    return text


def record_test(c, scope, owner, version, report):
    c.execute("""INSERT INTO opencode_config_tests(scope,owner,version,at,ok,report) VALUES(?,?,?,?,?,?)
                 ON CONFLICT(scope,owner,version) DO UPDATE SET at=excluded.at,ok=excluded.ok,report=excluded.report""",
              (scope, owner, version, report['at'], 1 if report['ok'] else 0, _bounded(dict(report))))


def tests_for(c, scope, owner):
    return {r['version']: dict(json.loads(r['report']), ok=bool(r['ok'])) for r in
            c.execute('SELECT version,ok,report FROM opencode_config_tests WHERE scope=? AND owner=?', (scope, owner))}


def key_tests_for(c, account):
    return {(r['name'], r['version']): dict(json.loads(r['report']), ok=bool(r['ok'])) for r in
            c.execute('SELECT name,version,ok,report FROM opencode_key_tests WHERE account=?', (account,))}


def key_version_try(account, name, version, value):
    """Try a new version of a key file with each config in use that reads it (the hub's and every project's). Records and returns
    {ok, tried (how many configs), problems}; ok is None when no config in use reads it, so nothing could be tried."""
    from hubstore.opencode_setup import _text, KEY_REF_RE
    from hubstore import plan_signins
    if name in plan_signins.PLAN_NAMES:   # hub 1.137.0: a plan's sign-in for Codex or Claude Code is checked by its shape, never tried
        report = plan_signins.shape_test(name, value)
        with connect() as c:
            c.execute("""INSERT INTO opencode_key_tests(account,name,version,at,ok,report) VALUES(?,?,?,?,?,?)
                         ON CONFLICT(account,name,version) DO UPDATE SET at=excluded.at,ok=excluded.ok,report=excluded.report""",
                      (account, name, version, report['at'], 1 if report['ok'] else 0, json.dumps(report)))
        return report
    with connect() as c:
        rows = c.execute('SELECT scope,owner,version FROM opencode_config_active').fetchall()
        texts = [(r['scope'], r['owner'], _text(c, r['scope'], r['owner'], r['version'])) for r in rows]
    problems, warnings, tried = [], [], 0
    for scope, owner, text in texts:
        if not text or name not in KEY_REF_RE.findall(text):
            continue
        t = config_test(text, owner if scope == 'proj' else '', account, live=True, override={name: (version, value)})
        tried += 1
        mine = [p for p in t['problems'] if name in p]   # a 401 or 403 names the key files it sent
        problems += [p for p in mine if p not in problems]
        warnings += [w for w in t['warnings'] if name in w and w not in warnings]
    report = dict(ok=(not problems) if tried else None, tried=tried, problems=problems[:10], warnings=warnings[:10], at=time.time())
    with connect() as c:
        c.execute("""INSERT INTO opencode_key_tests(account,name,version,at,ok,report) VALUES(?,?,?,?,?,?)
                     ON CONFLICT(account,name,version) DO UPDATE SET at=excluded.at,ok=excluded.ok,report=excluded.report""",
                  (account, name, version, report['at'], 0 if report['ok'] is False else 1, json.dumps(report)))
    return report
