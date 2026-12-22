"""Portable Docker profiles for board work. Only owners set policy; leaders select a preset.

Hub 1.110.0: a project's internet allow list for its Docker workers (project_egress_set). Off by default: an OpenCode worker then reaches only
the model gateway. Turned on, the worker reaches the sites on the list and nothing else, through an allow-list proxy in the task's gateway
(deploy/opencode/gateway.py), and only HTTPS. The list is built from presets (npm and PyPI ticked by default, each can be taken off) and
sites the owner adds by name. describe() carries it as `egress` to the receiver with the task."""
import contextlib
import json
import re
from hubstore.db import connect
from hubstore.lookups import project

PROFILES = ('base', 'python', 'node', 'java', 'go')
DEFAULTS = dict(enabled=False, profile='base', controller=True, network=False,
                cpus=2, memory_mb=1024, minutes=30, source_mb=100)

EXECUTION = dict(review_floor='receiver', allow_repair=True)
STACK = dict(escalate=False, medium='receiver', request_limit=64)

# Hub 1.120.0: what an OpenCode worker tries next when its model's provider fails (Vibe Bridge answering 402 when out of credits, a
# limit, an outage). fallback_on says when: 'provider' (the provider failed: payment, access, a missing model, a limit, an outage, a broken
# connection; the default), 'any' (any failed attempt) or 'off'. describe() carries it to the receiver as `fallback`.
WORKER_MODELS = ('deeprelay/deepseek-v4.1-flash', 'vibe/mistral-large-4', 'vibe/glm-5.3')
# Hub 1.137.0: Codex and Claude Code in the same worker container, signed in with the account's plan (hubstore/plan_signins.py). They may
# be the medium model or a roster entry's model, and since hub 1.139.0 a step of the fallback chain.
PLAN_MODELS = ('codex/default', 'claude/sonnet', 'claude/opus')
# Hub 1.139.0: one fallback chain for every model, by provider, in place of a chain per model. The providers a worker can use, each with
# its models, the primary model first. Mistral Large 4 and GLM 5.3 both come through Vibe Bridge, so they are one provider: when one
# fails for a provider reason the other is skipped. A new provider is one entry here (and its gateway route in deploy/opencode).
PROVIDERS = (
    dict(id='deeprelay', name='DeepRelay', models=((WORKER_MODELS[0], 'DeepSeek Flash'),)),
    dict(id='mistral', name='Mistral (Vibe Bridge)', models=((WORKER_MODELS[1], 'Mistral Large 4'), (WORKER_MODELS[2], 'GLM 5.3'))),
    dict(id='codex', name='Codex (ChatGPT plan)', models=((PLAN_MODELS[0], 'Codex'),)),
    dict(id='claude', name='Claude Code (Claude plan)', models=((PLAN_MODELS[1], 'Claude Sonnet'), (PLAN_MODELS[2], 'Claude Opus'))),
)
PROVIDER_OF = {model: p['id'] for p in PROVIDERS for model, _ in p['models']}
MODEL_NAMES = {model: name for p in PROVIDERS for model, name in p['models']}
# fallback_steps: the chain. Step 1 is tried when the selected model fails, step 2 when step 1 fails, and so on. Each step before the
# last is one model; the last step may list several, tried in order. Each provider appears once across the steps, and a step whose
# provider already failed in this attempt (the selected model's included) is skipped by the worker.
FALLBACK = dict(fallback_on='provider', fallback_steps=[[WORKER_MODELS[0]]])
FALLBACK_LAST_MAX = 5
# Hub 1.120.0's per-model chains, still stored (dev_fallback) and still sent as `chains` for receivers older than client aihub-1.68.0,
# and still taken from a portal page that was open before the update.
LEGACY = ('fallback_flash', 'fallback_mistral', 'fallback_glm')
FALLBACK_FROM = dict(fallback_flash=WORKER_MODELS[0], fallback_mistral=WORKER_MODELS[1], fallback_glm=WORKER_MODELS[2])
FALLBACK_MAX = 2

with connect() as c:
    c.execute('''CREATE TABLE IF NOT EXISTS dev_checks(
        project TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
        preset TEXT NOT NULL,repair INTEGER NOT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS dev_execution(
        id INTEGER PRIMARY KEY, review_floor TEXT NOT NULL, allow_repair INTEGER NOT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS dev_stack(
        id INTEGER PRIMARY KEY, escalate INTEGER NOT NULL, medium TEXT NOT NULL,
        request_limit INTEGER NOT NULL)''')
    c.execute("""CREATE TABLE IF NOT EXISTS dev_defaults(
        id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL, profile TEXT NOT NULL,
        controller INTEGER NOT NULL, network INTEGER NOT NULL, cpus INTEGER NOT NULL,
        memory_mb INTEGER NOT NULL, minutes INTEGER NOT NULL, source_mb INTEGER NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS dev_egress(
        project TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
        enabled INTEGER NOT NULL, presets TEXT NOT NULL, hosts TEXT NOT NULL)""")   # hub 1.110.0
    c.execute('''CREATE TABLE IF NOT EXISTS dev_fallback(
        id INTEGER PRIMARY KEY, fallback_on TEXT NOT NULL, fallback_flash TEXT NOT NULL,
        fallback_mistral TEXT NOT NULL, fallback_glm TEXT NOT NULL)''')   # hub 1.120.0
    c.execute('''CREATE TABLE IF NOT EXISTS dev_fallback_steps(
        id INTEGER PRIMARY KEY, steps TEXT NOT NULL)''')   # hub 1.139.0: the chain as JSON
    c.execute("""CREATE TABLE IF NOT EXISTS dev_projects(
        project TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
        profile TEXT NOT NULL, source TEXT NOT NULL)""")


def defaults(c):
    row = c.execute('SELECT * FROM dev_defaults WHERE id=1').fetchone()
    stack = c.execute('SELECT * FROM dev_stack WHERE id=1').fetchone()
    execution = c.execute('SELECT * FROM dev_execution WHERE id=1').fetchone()
    out = {key: type(value)(record[key]) if record else value
           for record, schema in ((row, DEFAULTS), (stack, STACK), (execution, EXECUTION))
           for key, value in schema.items()}
    fallback = c.execute('SELECT * FROM dev_fallback WHERE id=1').fetchone()   # hub 1.120.0
    out['fallback_on'] = fallback['fallback_on'] if fallback else FALLBACK['fallback_on']
    out['fallback_steps'] = _stored_steps(c, fallback)   # hub 1.139.0
    from hubstore import worker_providers   # hub 1.216.0: the model small tasks run on ('' = the computer's own default)
    out['low'] = worker_providers.small_model(c)
    return out


def _stored_steps(c, legacy):
    """Hub 1.139.0: the saved chain; before one is saved, the chain made from 1.120.0's per-model settings, else the default.
    Hub 1.216.0: read against the provider list (hubstore/worker_providers.py); the default names a provider only where it is listed."""
    from hubstore import worker_providers
    known = worker_providers.provider_of(c)
    row = c.execute('SELECT steps FROM dev_fallback_steps WHERE id=1').fetchone()
    if row:
        try:
            return fallback_steps_clean(json.loads(row['steps']), known)
        except (ValueError, TypeError):
            pass
    if legacy:
        chains = {}
        for key, model in FALLBACK_FROM.items():
            try:
                chains[model] = fallback_chain(legacy[key], model)
            except ValueError:
                continue
        return [step for step in steps_from_chains(chains) if step[0] in known]
    return worker_providers.default_steps(c)


def fallback_catalog():
    """Hub 1.139.0: the providers and models a fallback step can pick, for the portal, with the models a worker computer has reported
    it can run (reported) so the page can mark the rest."""
    from hubstore import worker_providers   # hub 1.216.0: the providers on the hub's list, in place of the fixed four
    reported = set()
    with contextlib.suppress(Exception):   # worker_status's table is made when that module loads
        with connect() as c:
            for (report,) in c.execute('SELECT report FROM worker_status'):
                with contextlib.suppress(ValueError, TypeError, AttributeError):
                    reported.update(m for m in json.loads(report).get('models') or [] if isinstance(m, str))
    with connect() as c:
        return worker_providers.catalog(c, reported)


def environment_defaults():
    """Owner settings for new development environments (and, as fallback_catalog, the providers a fallback step can pick)."""
    with connect() as c:
        policy = defaults(c)
    return dict(policy, fallback_catalog=fallback_catalog())


EXTRA_KEYS = ('fallback_catalog', 'low')   # what environment_defaults() adds to the saved settings; low (hub 1.216.0) is saved when given


def environment_defaults_set(settings: dict):
    if not isinstance(settings, dict):
        raise ValueError('Supply all development environment settings')
    small = settings.get('low')   # hub 1.216.0: the small model; None from a portal page opened before it, which leaves it as it is
    settings = {k: v for k, v in settings.items() if k not in EXTRA_KEYS}   # hub 1.139.0: what environment_defaults() adds
    from hubstore import worker_providers
    with connect() as c:
        known = worker_providers.provider_of(c)
    legacy = set(LEGACY) & set(settings)
    core = set(settings) - set(LEGACY)
    full = set(DEFAULTS) | set(STACK) | set(EXECUTION)
    if legacy and legacy != set(LEGACY) or (
            core not in (set(DEFAULTS), set(DEFAULTS) | set(STACK), full, full | set(FALLBACK))
            and not (legacy and core == full | {'fallback_on'})):   # a portal page opened before hub 1.139.0
        raise ValueError('Supply all development environment settings')
    for key, default in DEFAULTS.items():
        if type(settings[key]) is not type(default):
            raise ValueError('Invalid setting: '+key)
    if 'review_floor' in settings and (settings['review_floor'] not in ('receiver','proposal','medium')
                                       or type(settings['allow_repair']) is not bool):
        raise ValueError('Invalid worker review policy')
    if 'medium' in settings:
        # hub 1.216.0: any model of a listed provider, apart from the built-in small model (no client runs it as the medium model)
        if settings['medium'] != 'receiver' and (not isinstance(settings['medium'], str) or settings['medium'] not in known
                                                 or settings['medium'] == WORKER_MODELS[0]):
            raise ValueError('Invalid OpenCode worker settings: the medium model is a model of a listed provider')
        if (type(settings['escalate']) is not bool or
                type(settings['request_limit']) is not int or not 1 <= settings['request_limit'] <= 500):
            raise ValueError('Invalid OpenCode worker settings')
    if small is not None and (not isinstance(small, str) or (small and small not in known)):
        raise ValueError('Invalid OpenCode worker settings: the small model is a model of a listed provider')
    if 'fallback_on' in settings:   # hub 1.120.0
        if settings['fallback_on'] not in ('provider', 'any', 'off'):
            raise ValueError('Invalid fallback setting: provider, any or off')
        if 'fallback_steps' in settings:   # hub 1.139.0
            steps = fallback_steps_clean(settings['fallback_steps'], known)
        else:
            steps = steps_from_chains({model: fallback_chain(settings[key], model) for key, model in FALLBACK_FROM.items()})
        chains = [','.join(legacy_chains(steps)[model]) for model in FALLBACK_FROM.values()]
    if settings['profile'] not in PROFILES:
        raise ValueError('Unknown Docker profile')
    for key, low, high in [('cpus',1,16),('memory_mb',128,16384),('minutes',1,240),('source_mb',1,1024)]:
        if not low <= settings[key] <= high:
            raise ValueError(f'{key} must be between {low} and {high}')
    with connect() as c:
        before = defaults(c)
        c.execute("""INSERT INTO dev_defaults VALUES(1,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled,profile=excluded.profile,
            controller=excluded.controller,network=excluded.network,cpus=excluded.cpus,
            memory_mb=excluded.memory_mb,minutes=excluded.minutes,source_mb=excluded.source_mb""",
            tuple(int(settings[k]) if isinstance(settings[k],bool) else settings[k] for k in DEFAULTS))
        if 'review_floor' in settings:
            c.execute('INSERT OR REPLACE INTO dev_execution VALUES(1,?,?)',
                      (settings['review_floor'],int(settings['allow_repair'])))
        if 'medium' in settings:
            c.execute('INSERT OR REPLACE INTO dev_stack VALUES(1,?,?,?)',
                      tuple(settings[k] for k in STACK))
        if 'fallback_on' in settings:
            c.execute('INSERT OR REPLACE INTO dev_fallback VALUES(1,?,?,?,?)', (settings['fallback_on'], *chains))
            c.execute('INSERT OR REPLACE INTO dev_fallback_steps VALUES(1,?)', (json.dumps(steps),))
        if small is not None:
            worker_providers.small_model_set(c, small)
        after = defaults(c)
        if before != after:   # hub 1.112.0: work offered and not taken yet goes out again with them
            from hubstore import board
            board.settings_changed(c, None, 'Docker environment defaults')
    return dict(after, fallback_catalog=fallback_catalog())


def fallback_chain(value, model):
    """Hub 1.120.0: the models to try after `model`, from a setting such as 'vibe/glm-5.3,deeprelay/deepseek-v4.1-flash' ('' for none)."""
    if not isinstance(value, str):
        raise ValueError('Invalid fallback models')
    chain = [m.strip() for m in value.split(',') if m.strip()]
    if len(chain) > FALLBACK_MAX or len(set(chain)) != len(chain) or any(m not in WORKER_MODELS or m == model for m in chain):
        raise ValueError(f'Fallback models: up to {FALLBACK_MAX} of DeepSeek Flash, Mistral Large 4 and GLM 5.3, each once and not the model itself')
    return chain


def _listed_models():
    """Hub 1.216.0: {model: provider} for the providers on the hub's list (hubstore/worker_providers.py)."""
    from hubstore import worker_providers
    with connect() as c:
        return worker_providers.provider_of(c)


def fallback_steps_clean(value, provider_of=None):
    """Hub 1.139.0: the fallback chain, checked: a list of steps, each a list of models (a single model may be given as a string). Every
    step before the last is one model; the last may list up to FALLBACK_LAST_MAX. Each provider is used in one step only, and each model
    once. An empty list means nothing to fall back to. Hub 1.216.0: the models are those of the listed providers (provider_of, read from
    the list when not given), so the chain can run across any of them."""
    provider_of = _listed_models() if provider_of is None else provider_of
    most = max(1, len(set(provider_of.values())))
    if not isinstance(value, list) or len(value) > most:
        raise ValueError(f'The fallback chain is a list of up to {most} steps')
    steps, models, used = [], set(), set()
    for i, step in enumerate(value):
        step = [step] if isinstance(step, str) else step
        if not isinstance(step, list) or not step or any(not isinstance(m, str) for m in step):
            raise ValueError('Each fallback step is one or more models')
        step = [m.strip() for m in step]
        last = i == len(value) - 1
        if not last and len(step) != 1:
            raise ValueError('Each fallback step picks one model; only the last step may list several')
        if len(step) > FALLBACK_LAST_MAX:
            raise ValueError(f'The last fallback step lists up to {FALLBACK_LAST_MAX} models')
        unknown = [m for m in step if m not in provider_of]
        if unknown:
            raise ValueError('Unknown fallback model: ' + unknown[0][:80] + '. Pick from ' + (', '.join(provider_of) or 'a listed provider (add one first)'))
        if len(set(step)) != len(step) or models & set(step):
            raise ValueError('Each model appears once in the fallback chain')
        providers = {provider_of[m] for m in step}
        if providers & used:
            raise ValueError('Each provider appears in one fallback step only (the models of one provider fail together)')
        models |= set(step)
        used |= providers
        steps.append(step)
    return steps


def steps_from_chains(chains):
    """Hub 1.139.0: a chain from hub 1.120.0's per-model chains: their models in order (Mistral's, then GLM's, then DeepSeek Flash's),
    one step each, keeping the first model of each provider."""
    steps, used = [], set()
    for model in (WORKER_MODELS[1], WORKER_MODELS[2], WORKER_MODELS[0]):
        for following in chains.get(model) or []:
            if following in PROVIDER_OF and PROVIDER_OF[following] not in used:
                used.add(PROVIDER_OF[following])
                steps.append([following])
    return steps


def legacy_chains(steps):
    """Hub 1.139.0: the chain as hub 1.120.0's per-model chains, for receivers older than client aihub-1.68.0: for each OpenCode model,
    up to FALLBACK_MAX of the chain's OpenCode models from other providers (those receivers run no plan model as a fallback)."""
    flat = [m for step in steps for m in step]
    return {model: [m for m in flat if m in WORKER_MODELS and PROVIDER_OF[m] != PROVIDER_OF[model]][:FALLBACK_MAX]
            for model in WORKER_MODELS}


def fallback_plan(policy, provider_of=None):
    """What describe() hands the receiver: when to fall back (on), the chain (steps, client aihub-1.68.0 and later), each model's provider
    (providers) and, for older receivers, each OpenCode model's own chain (chains, hub 1.120.0). Hub 1.216.0: providers covers the
    models of every listed provider; a client keeps the ones it can run (aihub-1.89.0 for a provider that is not built in)."""
    provider_of = _listed_models() if provider_of is None else provider_of
    on = policy.get('fallback_on', FALLBACK['fallback_on'])
    try:
        steps = fallback_steps_clean(policy.get('fallback_steps', FALLBACK['fallback_steps']), provider_of)
    except ValueError:
        steps = []
    if on == 'off':
        steps = []
    chains = {model: chain for model, chain in legacy_chains(steps).items() if chain}
    return dict(on=on, chains=chains, steps=steps, providers=dict(provider_of))


def worker_tier(board, policy):
    retry = board['tries'] > 0 or board['attempts'] > 0
    if board['size'] == 'big' or board['stage'] in ('breakdown','review','item_review'):
        return 'medium'
    return 'medium' if policy['escalate'] and retry else 'low'


# Hub 1.110.0: the internet allow list. Each preset is the sites its package tool downloads from.
EGRESS_PRESETS = dict(
    npm=('npm packages', ('registry.npmjs.org', 'registry.yarnpkg.com')),
    pypi=('Python packages (PyPI)', ('pypi.org', 'files.pythonhosted.org')),
    github=('GitHub downloads', ('github.com', 'codeload.github.com', 'objects.githubusercontent.com', 'raw.githubusercontent.com')),
    go=('Go modules', ('proxy.golang.org', 'sum.golang.org')),
    maven=('Maven Central (Java)', ('repo.maven.apache.org', 'repo1.maven.org')),
    crates=('Rust crates', ('index.crates.io', 'static.crates.io', 'crates.io')),
)
EGRESS_DEFAULT = ('npm', 'pypi')
EGRESS_HOSTS_MAX = 40
_HOST = re.compile(r'(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]')


def egress_host(value):
    """One site for the allow list: a host name such as pypi.org, in lower case; ValueError for anything else."""
    host = str(value or '').strip().lower().rstrip('.')
    if not _HOST.fullmatch(host) or host.endswith(('.local', '.internal', '.localhost', '.lan', '.home.arpa')):
        raise ValueError('An allowed site is a host name such as pypi.org: no scheme, path, port, IP address or wildcard')
    return host


def project_egress(c, project_id):
    """The project's internet allow list: enabled, presets ticked, hosts added, and allow (every host the worker may reach when enabled)."""
    row = c.execute('SELECT * FROM dev_egress WHERE project=?', (project_id,)).fetchone()
    enabled, presets, hosts = (bool(row['enabled']), json.loads(row['presets']), json.loads(row['hosts'])) if row else (False, list(EGRESS_DEFAULT), [])
    presets = [p for p in presets if p in EGRESS_PRESETS]
    allow = sorted({h for p in presets for h in EGRESS_PRESETS[p][1]} | set(hosts)) if enabled else []
    return dict(enabled=enabled, presets=presets, hosts=hosts, allow=allow,
                choices=[dict(id=k, label=v[0], hosts=list(v[1])) for k, v in EGRESS_PRESETS.items()])


def project_egress_set(project_id: str, enabled: bool, presets: list | None=None, hosts: list | None=None):
    """Owner (portal): the internet allow list for a project's Docker workers (hub 1.110.0). enabled false (the default) keeps the
    workers offline apart from the model gateway. enabled true lets them reach, over HTTPS only, the hosts of the ticked presets (npm, pypi,
    github, go, maven, crates; npm and pypi are ticked until you change them) and the hosts you add (names such as pypi.org, up to 40).
    Leave presets or hosts out to keep them as they are. Applies to board work handed out from now on: work offered and not taken yet goes
    out again with it, and work running now can be restarted to get it (hub 1.112.0)."""
    if type(enabled) is not bool:
        raise ValueError('enabled is true or false')
    with connect() as c:
        project(c, project_id)
        now = project_egress(c, project_id)
        if presets is None:
            presets = now['presets']
        if hosts is None:
            hosts = now['hosts']
        if not isinstance(presets, list) or any(p not in EGRESS_PRESETS for p in presets):
            raise ValueError('presets are some of: ' + ', '.join(EGRESS_PRESETS))
        if not isinstance(hosts, list):
            raise ValueError('hosts is a list of host names')
        clean = sorted({egress_host(h) for h in hosts})
        if len(clean) > EGRESS_HOSTS_MAX:
            raise ValueError(f'At most {EGRESS_HOSTS_MAX} added sites')
        c.execute('INSERT OR REPLACE INTO dev_egress VALUES(?,?,?,?)',
                  (project_id, int(enabled), json.dumps([p for p in EGRESS_PRESETS if p in presets]), json.dumps(clean)))
        after = project_egress(c, project_id)
        if (after['enabled'], after['allow']) != (now['enabled'], now['allow']):
            _changed(c, project_id, 'internet ' + ('allowed to ' + str(len(after['allow'])) + ' sites' if after['enabled'] else 'off'))
        return describe(c, project_id)


def describe(c, project_id):
    policy = defaults(c)
    row = c.execute('SELECT profile,source FROM dev_projects WHERE project=?',(project_id,)).fetchone()
    choice, source = (row['profile'],row['source']) if row else ('scratch','legacy')
    effective = choice or policy['profile']
    check=c.execute('SELECT preset,repair FROM dev_checks WHERE project=?',(project_id,)).fetchone()
    preset=check['preset'] if check else ''
    required=preset.startswith('review-')
    if required: policy['review_floor']='required'
    return dict(policy, check_preset=preset.removeprefix('review-'),require_review=required,check_repair=bool(check and check['repair']), choice=choice, source=source, profile=effective,
                egress=project_egress(c, project_id),   # hub 1.110.0
                fallback=fallback_plan(policy, _providers_in(c)),   # hub 1.120.0
                active=policy['enabled'] and effective!='scratch',
                can_choose=policy['enabled'] and policy['controller'] and source=='default')


def _providers_in(c):
    from hubstore import worker_providers   # hub 1.216.0
    return worker_providers.provider_of(c)


def initialize(c, project_id, environment):
    if not isinstance(environment,str) or (environment and environment not in PROFILES):
        raise ValueError('Unknown development environment')
    policy = defaults(c)
    if environment and not (policy['enabled'] and policy['controller']):
        raise ValueError('The owner has disabled profile selection at project creation')
    c.execute('INSERT INTO dev_projects VALUES(?,?,?)',
              (project_id,environment,'creation' if environment else 'default'))


def _changed(c, project_id, what):
    """Hub 1.112.0: tell the board, in this transaction, that settings its work runs with changed (imported here: board imports us)."""
    from hubstore import board
    board.settings_changed(c, project_id, what)


ENV_KEYS = ('profile', 'active', 'network', 'cpus', 'memory_mb', 'check_preset', 'check_repair', 'require_review')


def project_environment_set(project_id: str, profile: str, check_preset: str | None=None, check_repair: bool=False, require_review: bool | None=None):
    """Owners can lock a profile, opt out, or restore the automatic choice. Changeable while board work runs (hub 1.112.0): work offered and
    not taken yet goes out again with the new environment, and work running now can be restarted to get it."""
    if profile not in (*PROFILES, 'scratch', '', 'auto'):
        raise ValueError('Unknown development environment')
    with connect() as c:
        project(c,project_id)
        before = describe(c, project_id)
        c.execute("""INSERT INTO dev_projects VALUES(?,?,?) ON CONFLICT(project)
                     DO UPDATE SET profile=excluded.profile,source=excluded.source""",
                  (project_id,'' if profile=='auto' else profile,'default' if profile=='auto' else 'owner'))
        if require_review is not None and type(require_review) is not bool:
            raise ValueError('Invalid review setting')
        strict=before['require_review'] if require_review is None else require_review
        if check_preset is None and (strict or require_review is not None):
            check_preset,check_repair=before['check_preset'],before['check_repair']
        if check_preset is not None:
            if check_preset not in ('','python','node','go') or type(check_repair) is not bool:
                raise ValueError('Invalid project check settings')
            if check_preset and profile!=check_preset:
                raise ValueError('Choose the matching fixed Docker profile for the test preset')
            if strict and (not check_preset or not before['enabled']):
                raise ValueError('Required review needs Docker and a matching offline check')
            preset=('review-' if strict else '')+check_preset
            c.execute('INSERT OR REPLACE INTO dev_checks VALUES(?,?,?)',(project_id,preset,int(check_repair and bool(check_preset))))
        after = describe(c, project_id)
        if [before.get(k) for k in ENV_KEYS] != [after.get(k) for k in ENV_KEYS]:
            _changed(c, project_id, 'Docker environment: ' + (after['profile'] if after['active'] else 'scratch folder'))
        return after


def leader_hint(c, project_id):
    if not project_id:
        return ''
    env = describe(c,project_id)
    if not env['can_choose']:
        return ''
    return ('Select a Docker development profile for the project. Include a top-level "environment" '
            'in your JSON answer, one of '+', '.join(PROFILES)+'. Use '+env['profile']+
            ' when there is no clear requirement. Do not provide shell commands or image names.')


# hub 1.104.7: what a Docker worker has to run its checks with. OpenCode works in the stack's own container (deploy/opencode/Dockerfile),
# which only reaches the model gateway; other agents work in the profile's image, with internet only when the owner turned network on.
PROFILE_TOOLS = dict(base='git and curl, with no language toolchain set up', python='Python 3.12 and pip', node='Node.js 22 and npm',
                     java='a Java 21 JDK', go='Go 1.24')
# Hub 1.130.0: the fuller worker image (deploy/opencode/Dockerfile, label aihub.worker.tools 2). Keep this line in step with that Dockerfile.
# Hub 1.153.1: worker tools 4 add Python 3.12 and 3.13, which uv uses when a project asks for a newer Python than python3 (3.11).
OPENCODE_TOOLS = ('Node.js 22 with npm and corepack (pnpm, yarn), Python 3 with pip, venv and uv (with Python 3.12 and 3.13 for uv when the '
                  'image has worker tools 4 or later), gcc and make with common build headers, '
                  'git, ripgrep, curl, jq and sqlite3 (when the receiver rebuilt the worker image from hub 1.130.0 or later: check with '
                  'uv --version; an older image has only Node.js, npm, git, ripgrep and Python 3)')


def work_hint(c, project_id, opencode, leader=False):
    """One plain line on the container the work runs in, or '' when the project does not run in Docker."""
    if not project_id:
        return ''
    env = describe(c, project_id)
    if not env['active']:
        return ''
    tools = OPENCODE_TOOLS if opencode else PROFILE_TOOLS.get(env['profile'], 'the '+env['profile']+' profile')
    allow = env['egress']['allow'] if opencode else []
    if allow:   # hub 1.110.0: the project's internet allow list
        line = ('The work runs in a Docker container with '+tools+'. It can reach only these sites, over HTTPS through the container\'s proxy: '
                +', '.join(allow)+'. Everything else on the internet is refused. ')
        if leader:
            return line+('Package installs from those sites work in the project folder (npm install from npm, uv sync or pip into a virtual '
                         'environment from PyPI); write each task\'s check so it needs nothing from any other site.')
        return line+('Installs from those sites work in the project folder, which is writable (uv sync, uv run, a virtual environment, '
                      'npm install; downloads are cached for this task). The rest of the disk is read-only apart from /tmp. Leave .venv, '
                      'node_modules and other installed packages out of your changes. '
                      'If a check needs something from another site, finish the rest of the work, say which check you could not run and which '
                      'site it needed, and stop.')
    if not opencode and env['network']:
        return 'The work runs in a Docker container with '+tools+', and it can reach the internet.'
    line = ('The work runs in a Docker container with '+tools+' and no internet access: package installs and downloads '
            '(pip, uv, npm install, apt and the like) fail there. ')
    if leader:
        return line+('Write each task\'s check so it runs there with nothing to download (for example a syntax check or tests that need '
                     'only what is installed), or say in the task that the check runs later, outside the container.')
    return line+('Do not try to install or download anything. If a check needs a tool or package that is not there, finish the rest of '
                 'the work, say which check you could not run and why, and stop.')


def leader_choose(c, project_id, answer):
    if not project_id or not isinstance(answer,dict):
        return ''
    choice = answer.get('environment')
    if choice not in PROFILES or not describe(c,project_id)['can_choose']:
        return ''
    changed = c.execute("UPDATE dev_projects SET profile=?,source='controller' WHERE project=? AND source='default'",
                        (choice,project_id)).rowcount
    return choice if changed else ''


# Hub 1.216.0: the provider list loads with this module (and so with the store), so its table is made and a new hub is told from one in
# use before any call needs it; the functions above reach it by name. Kept at the end: it reads PROVIDERS from here.
from hubstore import worker_providers  # noqa: E402,F401
