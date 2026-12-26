"""The provider list for Docker workers (hub 1.216.0, client aihub-1.89.0; docs/worker-providers.md).

Before this the Docker worker settings knew four providers and five models, fixed in six files (hubstore/environments.py PROVIDERS,
client/aihubclient/project_worker.py, deploy/opencode/gateway.py and start.mjs, static/js/settings-page.js). Now the hub keeps a list,
edited in Settings, Infrastructure, Model providers for Docker workers (static/js/worker-providers.js):

- A provider has a name, a kind, the models it offers and how its key is supplied. Kinds: `openai` (an OpenAI-compatible endpoint with a
  base address), `codex-plan` and `claude-plan` (Codex and Claude Code signed in with the account's own plan, hubstore/plan_signins.py)
  and `bridge` (a model bridge set up on the worker computer itself).
- The four providers the hub always had are ordinary entries with fixed ids (WP_BUILTIN: deeprelay, mistral, codex, claude). Every client
  knows how to run them, so their models, ids and routes do not change, and a computer on an older client keeps running them. A hub that
  was in use before 1.216.0 gets all four, turned on, when this module first loads (_wp_decide), so nothing changes there. A new hub
  starts with an empty list: no vendor is chosen for it.
- Any other entry is an `openai` provider the hub hands to the worker's computer with the task (for_worker, only in the claim, never in
  what a project reader sees): its address, the name of its key file and its models. That needs client aihub-1.89.0 and the stack files
  of hub 1.216.0 on the computer; a computer says which of these models it can run in its worker report (worker_provider_models).
- Keys follow the hub's rule for worker keys (hubstore/opencode_setup.py): a provider names a KEY FILE, never a value. The key file is one
  of the account's sealed, versioned key files (Settings, Infrastructure, OpenCode for board workers, Key files) fetched by the worker's
  computer for board work it holds (opencode_key_fetch), or a secret of that name kept on the computer (aihub.py secrets set NAME). No
  key passes through this module, and none is stored, logged or shown by it.
- Addresses are checked with the hub's rule for an address the owner gives (hubstore/webhooks.py _wh_url): https, a public name, no
  user name, password, query or fragment; plain http or a name on the owner's own network only with allow_local. The hub itself never
  calls the address: only the task's gateway container on the worker's computer does (deploy/opencode/gateway.py).
- A provider (or one of its models) that the worker settings, the fallback chain or a board worker entry uses cannot be turned off or
  removed until something else is picked; worker_provider_remove takes replace_with to move the settings over in the same step.

Owners only (the operations are in no narrower admin role, hubstore/admins.py). One new table; plain SQL (SQLite and PostgreSQL)."""
import json
import re
import time

from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore import environments as _env

WP_META = 'worker_providers'          # meta: {"state": "new" | "existing", "since": ...}, decided once
WP_SMALL_META = 'worker_small_model'  # meta: the model small tasks run on ('' = the computer's own default)
WP_KINDS = (('openai', 'An OpenAI-compatible endpoint'), ('codex-plan', 'Codex on a ChatGPT plan'),
            ('claude-plan', 'Claude Code on a Claude plan'), ('bridge', 'A model bridge set up on the worker computer'))
# The providers every client can run by itself: id -> kind, and how each one's key reaches the worker.
WP_BUILTIN_KIND = dict(deeprelay='openai', mistral='bridge', codex='codex-plan', claude='claude-plan')
WP_KIND_ID = {'codex-plan': 'codex', 'claude-plan': 'claude', 'bridge': 'mistral'}   # these kinds have one entry each, with a fixed id
WP_BUILTIN_KEY = dict(
    deeprelay=dict(how='computer', name='', text='A key file on each worker computer (DEEPRELAY_KEY_FILE); the address is set there too.'),
    mistral=dict(how='computer', name='', text='Set up on each worker computer (VIBE_BASE_URL and VIBE_KEY_FILE).'),
    codex=dict(how='sign_in', name='CODEX_AUTH_JSON', text='The sign-in key file CODEX_AUTH_JSON (the auth.json from codex login).'),
    claude=dict(how='sign_in', name='CLAUDE_CODE_OAUTH_TOKEN', text='The key file CLAUDE_CODE_OAUTH_TOKEN (from claude setup-token).'))
WP_BUILTIN = {p['id']: p for p in _env.PROVIDERS}
WP_KIND_NOTE = {   # what the portal says when one of the fixed kinds is added
    'codex-plan': 'Codex runs in the worker container, signed in with your own ChatGPT plan. Its model is fixed (Codex). Add the key file '
                  'CODEX_AUTH_JSON (the auth.json from codex login) under Key files, or sign in from there.',
    'claude-plan': 'Claude Code runs in the worker container, signed in with your own Claude plan. Its models are fixed (Sonnet and Opus). '
                   'Add the key file CLAUDE_CODE_OAUTH_TOKEN (from claude setup-token) under Key files.',
    'bridge': 'A Vibe Bridge the worker computer reaches itself: set VIBE_BASE_URL and VIBE_KEY_FILE on that computer (deploy/opencode/README.md). '
              'Its models are fixed (Mistral Large 4 and GLM 5.3).'}
WP_RESERVED = frozenset(WP_BUILTIN) | {'vibe', 'opencode', 'gateway', 'receiver', 'embedded', 'hub', 'none', 'local'}
WP_MAX = 20; WP_MODELS_MAX = 30; WP_NAME_MAX = 60
WP_ID_RE = re.compile(r'[a-z][a-z0-9-]{0,23}')
WP_UPSTREAM_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}')
WP_CONTEXT = (1000, 4_000_000, 128000)   # lowest, highest, default (tokens)
WP_OUTPUT = (256, 200_000, 8192)
WP_SIGN_IN_KEYS = ('CODEX_AUTH_JSON', 'CLAUDE_CODE_OAUTH_TOKEN')
WP_CLIENT = 'aihub-1.89.0'
WP_OLD_STACK = ('deeprelay/deepseek-v4.1-flash', 'vibe/mistral-large-4', 'vibe/glm-5.3')   # what a stack that reports no models runs

with connect() as _c:
    _c.execute("""CREATE TABLE IF NOT EXISTS worker_providers(
        id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, base_url TEXT NOT NULL DEFAULT '',
        allow_local INTEGER NOT NULL DEFAULT 0, key_name TEXT NOT NULL DEFAULT '', models TEXT NOT NULL DEFAULT '[]',
        enabled INTEGER NOT NULL DEFAULT 1, position INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL DEFAULT 0,
        updated REAL NOT NULL DEFAULT 0)""")


# ---- a new hub or one that was already in use --------------------------------------------------------------------------------------
def _wp_state(c):
    row = c.execute('SELECT value FROM meta WHERE key=?', (WP_META,)).fetchone()
    try:
        value = json.loads(row[0]) if row else None
    except ValueError:
        value = None
    return value.get('state') if isinstance(value, dict) and value.get('state') in ('new', 'existing') else None


def _wp_in_use(c):
    """True when the hub already has keys, people or projects of its own (the built-in projects every hub gets do not count)."""
    if c.execute('SELECT 1 FROM tokens LIMIT 1').fetchone() or c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
        return True
    return c.execute("SELECT 1 FROM projects WHERE substr(id,1,8)!='builtin-' LIMIT 1").fetchone() is not None


def _wp_seed(c):
    """The four providers the hub always had, as entries, turned on (a row that is already there is left alone)."""
    now = time.time()
    for position, p in enumerate(_env.PROVIDERS):
        c.execute('INSERT OR IGNORE INTO worker_providers(id,name,kind,enabled,position,created,updated) VALUES(?,?,?,1,?,?,?)',
                  (p['id'], p['name'], WP_BUILTIN_KIND[p['id']], position, now, now))


def _wp_decide(c):
    """Once, when the store loads: a hub that was in use before hub 1.216.0 keeps its four providers; a new hub starts with none."""
    state = _wp_state(c)
    if state:
        return state
    state = 'existing' if _wp_in_use(c) else 'new'
    c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
              (WP_META, json.dumps(dict(state=state, since=int(time.time())))))
    if state == 'existing':
        _wp_seed(c)
    return state


with connect() as _c:
    _wp_decide(_c)


def adopt_builtin():
    """Treat this hub as one that was in use before hub 1.216.0: the four built-in providers are listed and on. The test suite's hub
    starts this way (hub_tests/fixtures.py), since its database is empty when the store loads."""
    with connect() as c:
        c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                  (WP_META, json.dumps(dict(state='existing', since=int(time.time())))))
        _wp_seed(c)


def hub_is_new(c):
    """Whether this hub started on hub 1.216.0 or later (no saved choices from before): its defaults name no agent, model or vendor."""
    return _wp_state(c) == 'new'


# ---- reading the list --------------------------------------------------------------------------------------------------------------
def _wp_models(row):
    """A provider's models: [{id, name, upstream, context, output}]. A built-in's are fixed; any other's are the saved ones."""
    if row['id'] in WP_BUILTIN:
        return [dict(id=m, name=n) for m, n in WP_BUILTIN[row['id']]['models']]
    try:
        saved = json.loads(row['models'] or '[]')
    except ValueError:
        return []
    return [m for m in saved if isinstance(m, dict) and isinstance(m.get('id'), str)] if isinstance(saved, list) else []


def _wp_rows(c, enabled_only=False):
    rows = c.execute('SELECT * FROM worker_providers ORDER BY position,created,id').fetchall()
    return [r for r in rows if r['enabled'] or not enabled_only]


def listed(c):
    """The providers that are on, in order: [{id, name, kind, builtin, models: [{id, name, ...}]}]."""
    return [dict(id=r['id'], name=r['name'], kind=r['kind'], builtin=r['id'] in WP_BUILTIN, models=_wp_models(r))
            for r in _wp_rows(c, True)]


def provider_of(c):
    """{model id: provider id} for every model of a provider that is on."""
    return {m['id']: p['id'] for p in listed(c) for m in p['models']}


def model_names(c):
    return {m['id']: m['name'] for p in listed(c) for m in p['models']}


def custom_model_ids(c):
    """The models only the hub's list knows (not one of the four built-in providers')."""
    return [m['id'] for p in listed(c) if not p['builtin'] for m in p['models']]


def builtin_on(c):
    return [p['id'] for p in listed(c) if p['builtin']]


def default_steps(c):
    """The fallback chain before one is saved: what it always was where that provider is listed, else nothing."""
    first = _env.FALLBACK['fallback_steps'][0][0]
    return [[first]] if first in provider_of(c) else []


def small_model(c):
    row = c.execute('SELECT value FROM meta WHERE key=?', (WP_SMALL_META,)).fetchone()
    return row[0] if row and row[0] in provider_of(c) else ''


def small_model_set(c, value):
    """'' (the computer's own default; with a medium model from the list, the medium model) or a model of a provider that is on."""
    if not isinstance(value, str) or (value and value not in provider_of(c)):
        raise ValueError('Small model: pick a model of a listed provider, or leave it at the default')
    c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (WP_SMALL_META, value))


def catalog(c, reported=()):
    """For the portal's pickers: the providers that are on, each model marked when a worker computer has reported it."""
    reported = set(reported)
    small_only = _env.WORKER_MODELS[0]   # the built-in small model: no client runs it as the medium model (medium: false)
    return [dict(id=p['id'], name=p['name'], kind=p['kind'], builtin=p['builtin'],
                 models=[dict(id=m['id'], name=m['name'], reported=m['id'] in reported, **({'medium': False} if m['id'] == small_only else {}))
                         for m in p['models']]) for p in listed(c)]


# ---- what the board and a worker's computer get ------------------------------------------------------------------------------------
def stack_offer(c, env, reported):
    """(the models a worker computer's stack may run for the board, '') or ([], why it cannot take board work now). `reported` is the
    models in its worker report; a client older than aihub-1.67.0 reports none and runs the three OpenCode models it always did. On a hub
    with the four built-in providers on and nothing else picked, this is what the board always offered."""
    known = provider_of(c)
    if not known:
        return [], 'Add a model provider for Docker workers first (Settings, Infrastructure, Model providers for Docker workers).'
    models = [m for m in (reported or WP_OLD_STACK) if m in known]
    if not models:
        return [], 'No Docker worker computer reports a model of a listed provider (Settings, Infrastructure, Model providers for Docker workers).'
    medium, small = env.get('medium', 'receiver'), env.get('low') or ''
    if medium == 'receiver' and not builtin_on(c):
        return [], 'Pick the medium model for Docker workers first (Settings, Infrastructure, Development environments).'
    custom = set(custom_model_ids(c))
    for model in (medium, small):
        if model in custom and model not in models:
            return [], (f'No ready Docker worker computer reports {model} yet: it needs client {WP_CLIENT}, the stack files of hub 1.216.0 '
                        'and the provider\'s key file.')
    return models, ''


def for_worker(c, env):
    """The environment a worker's computer gets with a claim: the listed providers no client knows by itself, each with its address, the
    NAME of its key file (never a value) and its models. Nothing is added when there are none, so the claim is what it always was."""
    providers = []
    for r in _wp_rows(c, True):
        if r['id'] in WP_BUILTIN or r['kind'] != 'openai':
            continue
        providers.append(dict(id=r['id'], name=r['name'], kind='openai', base_url=r['base_url'], allow_local=bool(r['allow_local']),
                              key=r['key_name'], models=[{k: m[k] for k in ('id', 'name', 'upstream', 'context', 'output') if k in m}
                                                         for m in _wp_models(r)]))
    return dict(env, providers=providers) if providers else env


def worker_provider_models(device_id):
    """Device: the listed providers this computer's Docker worker may be asked to run beyond the four every client knows: each one's id,
    its model ids, the name of its key file and whether the hub holds that key file for this computer (on_hub; a person's computer never
    gets hub key files, so it reads false there and the computer's own secret store is used). No address and never a key's value."""
    if not device_id or device_id == 'web':
        raise Forbidden('worker_provider_models is for a computer key')
    from hubstore.lookups import _key_person
    from hubstore.opencode_setup import OWNER
    with connect() as c:
        held = set() if _key_person(c, device_id) else {r[0] for r in c.execute('SELECT DISTINCT name FROM opencode_keys WHERE account=?', (OWNER,))}
        out = [dict(id=r['id'], key=r['key_name'], on_hub=r['key_name'] in held, models=[m['id'] for m in _wp_models(r)])
               for r in _wp_rows(c, True) if r['id'] not in WP_BUILTIN and r['kind'] == 'openai']
    return dict(providers=out, client=WP_CLIENT)


# ---- where a provider is used ------------------------------------------------------------------------------------------------------
def _wp_uses(c, models):
    """Where these models are picked now, in plain words: the worker settings, the fallback chain and board worker entries."""
    models = set(models)
    if not models:
        return []
    policy = _env.defaults(c)
    uses = []
    if policy.get('medium') in models:
        uses.append('the medium model')
    if policy.get('low') in models:
        uses.append('the small model')
    if any(m in models for step in policy.get('fallback_steps') or [] for m in step):
        uses.append('the fallback chain')
    from hubstore.agent_catalog import model_matches
    from hubstore import board   # noqa: F401  (its tables are made when it loads)
    for r in c.execute("SELECT label,model FROM board_agents WHERE agent='opencode' AND model!=''").fetchall():
        if model_matches(r['model'], sorted(models)):
            uses.append('the board worker "' + (r['label'] or r['model']) + '"')
    return uses


def _wp_replace(c, models, replace_with):
    """Move the worker settings off these models: the medium and small model to replace_with, and their steps out of the fallback chain.
    Board worker entries are not rewritten: one that names a model stops the removal."""
    known = provider_of(c)
    if replace_with not in known or replace_with in models:
        raise ValueError('replace_with: a model of another listed provider')
    policy = _env.defaults(c)
    if policy.get('medium') in models:
        c.execute('INSERT OR REPLACE INTO dev_stack VALUES(1,?,?,?)', (int(policy['escalate']), replace_with, policy['request_limit']))
    if policy.get('low') in models:
        small_model_set(c, replace_with)
    steps = [[m for m in step if m not in models] for step in policy.get('fallback_steps') or []]
    steps = [step for step in steps if step]
    steps = [step[:1] for step in steps[:-1]] + steps[-1:]
    if steps != policy.get('fallback_steps'):
        legacy = c.execute('SELECT 1 FROM dev_fallback WHERE id=1').fetchone()
        if not legacy:
            c.execute('INSERT INTO dev_fallback VALUES(1,?,?,?,?)', (policy.get('fallback_on', 'provider'), '', '', ''))
        c.execute('INSERT OR REPLACE INTO dev_fallback_steps VALUES(1,?)', (json.dumps(steps),))


# ---- checking what the owner typed -------------------------------------------------------------------------------------------------
def _wp_name(c, name, own_id):
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > WP_NAME_MAX or not name.isprintable():
        raise ValueError(f'name: what to call the provider, up to {WP_NAME_MAX} characters')
    name = ' '.join(name.split())
    for r in c.execute('SELECT id,name FROM worker_providers'):
        if r['id'] != own_id and r['name'].casefold() == name.casefold():
            raise ValueError('Another provider already has that name')
    return name


def _wp_new_id(c, name):
    """A short id from the name (it starts every model id, such as acme/big-model): lower-case letters, digits and -."""
    base = re.sub(r'[^a-z0-9]+', '-', name.casefold()).strip('-')[:20].strip('-')
    if not base or not base[0].isalpha():
        base = ('p-' + base).strip('-')[:20]
    have = {r[0] for r in c.execute('SELECT id FROM worker_providers')} | WP_RESERVED
    candidate, n = base, 1
    while candidate in have or not WP_ID_RE.fullmatch(candidate):
        n += 1
        candidate = f'{base[:20]}-{n}'
        if n > 99:
            raise ValueError('name: pick a name that starts with a letter')
    return candidate


def provider_address(url, allow_local):
    """An OpenAI-compatible endpoint's base address by the hub's rule for an address the owner gives: https, a public name, no user
    name, password, query or fragment (plain http and a name or address on your own network only with allow_local). The path is the
    API's root, as the provider documents it (it usually ends in /v1); the worker's gateway adds /chat/completions."""
    from hubstore.webhooks import _wh_url
    from urllib.parse import urlsplit
    try:
        clean = _wh_url(url, allow_local)[0]
    except ValueError as e:
        raise ValueError('base_url: ' + str(e).removeprefix('url: ').replace('a webhook may never reach', 'a worker never calls')
                         .replace('"Allow my own network"', '"The model server is on my own network"')) from None
    parts = urlsplit(clean)
    if parts.query or '?' in clean:
        raise ValueError('base_url: no ?query: give the API\'s base address, such as https://api.example.com/v1')
    path = parts.path.rstrip('/')
    if path.endswith('/chat/completions'):
        raise ValueError('base_url: leave /chat/completions off: the worker adds it')
    return f'{parts.scheme}://{parts.netloc}{path}'


def _wp_key_name(value):
    from hubstore.opencode_setup import KEY_NAME_RE
    if not isinstance(value, str) or (value and not KEY_NAME_RE.fullmatch(value)):
        raise ValueError('key_name: the name of a key file (capital letters, digits and _, like ACME_API_KEY), or empty when the endpoint needs no key')
    if value in WP_SIGN_IN_KEYS:
        raise ValueError(f'key_name: {value} is a plan sign-in, not a key for an endpoint')
    return value


def _wp_number(value, limits, what):
    low, high, default = limits
    if value is None or value == '':
        return default
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{what}: a whole number from {low} to {high}')
    return value


def _wp_model_list(provider_id, models):
    """The models as saved: each the endpoint's own model id (upstream), a name to show, and its limits. The id the hub and OpenCode use
    is the provider's id, a slash and the endpoint's model id with anything but letters, digits, . _ and - turned into -."""
    if not isinstance(models, list) or not models or len(models) > WP_MODELS_MAX:
        raise ValueError(f'models: 1 to {WP_MODELS_MAX} models, each the model id the endpoint uses')
    out, seen = [], set()
    for item in models:
        item = dict(upstream=item) if isinstance(item, str) else item
        if not isinstance(item, dict):
            raise ValueError('models: each is a model id, or {"upstream": the id, "name": what to show}')
        upstream = item.get('upstream')
        if not isinstance(upstream, str) or not WP_UPSTREAM_RE.fullmatch(upstream.strip()):
            raise ValueError('models: a model id is letters, digits and . _ : / @ + -, such as gpt-example-1 or vendor/model-name')
        upstream = upstream.strip()
        model_id = provider_id + '/' + re.sub(r'[^A-Za-z0-9._-]+', '-', upstream).strip('-')
        if model_id in seen or model_id.endswith('/'):
            raise ValueError('models: each model once (' + upstream + ')')
        seen.add(model_id)
        name = item.get('name') or upstream
        if not isinstance(name, str) or len(name.strip()) > WP_NAME_MAX or not name.isprintable():
            raise ValueError(f'models: a model\'s name is up to {WP_NAME_MAX} characters')
        out.append(dict(id=model_id, name=' '.join(name.split()) or upstream, upstream=upstream,
                        context=_wp_number(item.get('context'), WP_CONTEXT, 'models: context (tokens)'),
                        output=_wp_number(item.get('output'), WP_OUTPUT, 'models: longest answer (tokens)')))
    return out


# ---- the portal --------------------------------------------------------------------------------------------------------------------
def _wp_owner(actor):
    if actor and actor.get('role') != 'owner':
        raise Forbidden("Only the hub's owners change the model providers")


def _wp_key_view(c, row, held):
    if row['id'] in WP_BUILTIN:
        key = dict(WP_BUILTIN_KEY[row['id']])
        if key['name']:
            key['on_hub'] = key['name'] in held
        return key
    name = row['key_name']
    if not name:
        return dict(how='none', name='', text='No key: the endpoint takes requests without one.')
    if name in held:
        return dict(how='key_file', name=name, on_hub=True, text=f'The key file {name}, kept on the hub (sealed) and given to a worker for the board work it holds.')
    return dict(how='key_file', name=name, on_hub=False,
                text=f'The key file {name} is not on the hub: add it under Key files, or keep it on each worker computer (aihub.py secrets set {name}).')


def _wp_view(c):
    from hubstore.opencode_setup import OWNER, KEY_DIR
    held = {r[0] for r in c.execute('SELECT DISTINCT name FROM opencode_keys WHERE account=?', (OWNER,))}
    reported = _wp_reported(c)
    providers = []
    for r in _wp_rows(c):
        models = _wp_models(r)
        providers.append(dict(id=r['id'], name=r['name'], kind=r['kind'], builtin=r['id'] in WP_BUILTIN, enabled=bool(r['enabled']),
                              base_url=r['base_url'], allow_local=bool(r['allow_local']), key_name=r['key_name'],
                              key=_wp_key_view(c, r, held), models=[dict(m, reported=m['id'] in reported) for m in models],
                              uses=_wp_uses(c, [m['id'] for m in models]) if r['enabled'] else []))
    taken = {p['kind'] for p in providers}
    return dict(providers=providers, new_hub=hub_is_new(c), client=WP_CLIENT, key_files=sorted(held), key_dir=KEY_DIR,
                kinds=[dict(id=k, label=label, add=k == 'openai' or k not in taken, note=WP_KIND_NOTE.get(k, '')) for k, label in WP_KINDS],
                limits=dict(providers=WP_MAX, models=WP_MODELS_MAX, context=list(WP_CONTEXT), output=list(WP_OUTPUT)))


def _wp_reported(c):
    from hubstore import worker_status   # noqa: F401  (its table is made when it loads)
    reported = set()
    for (report,) in c.execute('SELECT report FROM worker_status').fetchall():
        try:
            reported.update(m for m in json.loads(report).get('models') or [] if isinstance(m, str))
        except (ValueError, TypeError, AttributeError):
            continue
    return reported


def worker_providers_get(_actor=None):
    """Owner (portal): the model providers Docker workers can use (Settings, Infrastructure): each one's name, kind, whether it is on,
    its address (an OpenAI-compatible endpoint), its models (marked when a worker computer reports it can run them), how its key is
    supplied (a key file's NAME and whether the hub holds it; never a value) and where it is used now. Also the kinds that can be
    added, the limits, and new_hub (a hub that started with an empty list)."""
    _wp_owner(_actor)
    with connect() as c:
        return _wp_view(c)


def worker_provider_save(name: str, kind: str = '', id: str = '', base_url: str = '', allow_local: bool = False, key_name: str = '',
                         models: list | None = None, enabled: bool = True, _actor=None):
    """Owner (portal): add a model provider for Docker workers, or change one (give its id). kind: openai (an OpenAI-compatible endpoint:
    base_url, models and, when it needs one, key_name), codex-plan, claude-plan or bridge (one entry each; their models are fixed and
    their sign-in or key is set up as before). base_url is https and a public name unless allow_local is true (a model server on your
    own network). key_name is the NAME of a key file (Settings, Infrastructure, OpenCode for board workers, Key files, or
    `aihub.py secrets set NAME` on the worker computer): never the key itself. models: the model ids the endpoint uses, or
    {"upstream", "name", "context", "output"} each. enabled false turns the provider off; that, and taking a model away, is refused
    while the worker settings, the fallback chain or a board worker use it. Applies to board work handed out from now on."""
    _wp_owner(_actor)
    if type(enabled) is not bool or type(allow_local) is not bool:
        raise ValueError('enabled and allow_local are true or false')
    if not isinstance(id, str) or not isinstance(kind, str):
        raise ValueError('id and kind are text')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        before = _env.defaults(c)
        now = time.time()
        row = c.execute('SELECT * FROM worker_providers WHERE id=?', (id,)).fetchone() if id else None
        if id and not row:
            raise ValueError('No such provider: ' + id[:40])
        if row:
            if kind and kind != row['kind']:
                raise ValueError('A provider keeps its kind: add another provider for a different kind')
            kind = row['kind']
        elif kind not in dict(WP_KINDS):
            raise ValueError('kind: one of ' + ', '.join(k for k, _ in WP_KINDS))
        elif c.execute('SELECT count(*) FROM worker_providers').fetchone()[0] >= WP_MAX:
            raise ValueError(f'The list holds up to {WP_MAX} providers')
        own = row['id'] if row else WP_KIND_ID.get(kind, '')
        if not row and own and c.execute('SELECT 1 FROM worker_providers WHERE id=?', (own,)).fetchone():
            raise ValueError('That kind of provider is already on the list (there is one of it)')
        name = _wp_name(c, name, own)
        builtin = own in WP_BUILTIN
        if builtin or kind != 'openai':
            if base_url or key_name or models or allow_local:
                raise ValueError('This kind of provider has fixed models, and its key or sign-in is set up outside this list: give only its name')
            clean_url, key, kept, local = '', '', '[]', False
            now_models = [m for m, _ in WP_BUILTIN[own]['models']]
        else:
            own = own or _wp_new_id(c, name)
            clean_url, key, local = provider_address(base_url, allow_local), _wp_key_name(key_name), allow_local
            saved = _wp_model_list(own, models)
            kept, now_models = json.dumps(saved), [m['id'] for m in saved]
        if row and row['enabled']:
            gone = [m['id'] for m in _wp_models(row)] if not enabled else [m['id'] for m in _wp_models(row) if m['id'] not in now_models]
            uses = _wp_uses(c, gone)
            if uses:
                what = 'turned off' if not enabled else 'changed that way (a model it would lose is picked)'
                raise ValueError(f'{row["name"]} is in use and cannot be {what}: it is ' + _wp_and(uses) + '. Pick another model there first.')
        if row:
            c.execute('UPDATE worker_providers SET name=?,base_url=?,allow_local=?,key_name=?,models=?,enabled=?,updated=? WHERE id=?',
                      (name, clean_url, int(local), key, kept, int(enabled), now, own))
        else:
            position = (c.execute('SELECT max(position) FROM worker_providers').fetchone()[0] or 0) + 1
            c.execute('INSERT INTO worker_providers(id,name,kind,base_url,allow_local,key_name,models,enabled,position,created,updated) '
                      'VALUES(?,?,?,?,?,?,?,?,?,?,?)', (own, name, kind, clean_url, int(local), key, kept, int(enabled), position, now, now))
        _wp_changed(c, before, 'model provider ' + name)
        return dict(_wp_view(c), saved=own)


def worker_provider_remove(id: str, replace_with: str = '', _actor=None):
    """Owner (portal): take a provider off the list. Refused while it is in use (the medium or small model, the fallback chain, a board
    worker that names one of its models), saying where. Give replace_with (a model of another listed provider) to move the medium and
    small model to it and drop this provider's steps from the fallback chain in the same step; a board worker that names one of its
    models still has to be changed first. Work already running keeps the provider it started with."""
    _wp_owner(_actor)
    if not isinstance(id, str) or not isinstance(replace_with, str):
        raise ValueError('id: a provider on the list')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM worker_providers WHERE id=?', (id,)).fetchone()
        if not row:
            raise ValueError('No such provider: ' + id[:40])
        before = _env.defaults(c)
        models = [m['id'] for m in _wp_models(row)]
        uses = _wp_uses(c, models) if row['enabled'] else []
        workers = [u for u in uses if u.startswith('the board worker')]
        if uses and (workers or not replace_with):
            raise ValueError(f'{row["name"]} is in use: it is ' + _wp_and(uses) + '. '
                             + ('Change that board worker first (Board, Sub agents).' if workers else
                                'Pick another model there first, or say which model to use instead.'))
        if uses:
            _wp_replace(c, set(models), replace_with)
        c.execute('DELETE FROM worker_providers WHERE id=?', (id,))
        _wp_changed(c, before, 'model provider ' + row['name'] + ' removed')
        return dict(_wp_view(c), removed=id)


def _wp_and(items):
    items = list(dict.fromkeys(items))
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' and ' + items[-1]


def _wp_changed(c, before, what):
    """Board work offered and not taken yet goes out again when the change alters what a worker runs with (hub 1.112.0's rule)."""
    if _env.defaults(c) != before:
        from hubstore import board
        board.settings_changed(c, None, what)
