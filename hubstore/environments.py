"""Portable Docker profiles for board work. Only owners set policy; leaders select a preset.

Hub 1.110.0: a project's internet allow list for its Docker workers (project_egress_set). Off by default: an OpenCode worker then reaches only
the model gateway. Turned on, the worker reaches the sites on the list and nothing else, through an allow-list proxy in the task's gateway
(deploy/opencode/gateway.py), and only HTTPS. The list is built from presets (npm and PyPI ticked by default, each can be taken off) and
sites the owner adds by name. describe() carries it as `egress` to the receiver with the task."""
import json
import re
from hubstore.db import connect
from hubstore.lookups import project

PROFILES = ('base', 'python', 'node', 'java', 'go')
DEFAULTS = dict(enabled=False, profile='base', controller=True, network=False,
                cpus=2, memory_mb=1024, minutes=30, source_mb=100)

EXECUTION = dict(review_floor='receiver', allow_repair=True)
STACK = dict(escalate=False, medium='receiver', request_limit=64)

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
    c.execute("""CREATE TABLE IF NOT EXISTS dev_projects(
        project TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
        profile TEXT NOT NULL, source TEXT NOT NULL)""")


def defaults(c):
    row = c.execute('SELECT * FROM dev_defaults WHERE id=1').fetchone()
    stack = c.execute('SELECT * FROM dev_stack WHERE id=1').fetchone()
    execution = c.execute('SELECT * FROM dev_execution WHERE id=1').fetchone()
    return {key: type(value)(record[key]) if record else value
            for record, schema in ((row, DEFAULTS), (stack, STACK), (execution, EXECUTION))
            for key, value in schema.items()}


def environment_defaults():
    """Owner settings for new development environments."""
    with connect() as c:
        return defaults(c)


def environment_defaults_set(settings: dict):
    if not isinstance(settings, dict) or set(settings) not in (set(DEFAULTS), set(DEFAULTS) | set(STACK), set(DEFAULTS) | set(STACK) | set(EXECUTION)):
        raise ValueError('Supply all development environment settings')
    for key, default in DEFAULTS.items():
        if type(settings[key]) is not type(default):
            raise ValueError('Invalid setting: '+key)
    if 'review_floor' in settings and (settings['review_floor'] not in ('receiver','proposal','medium')
                                       or type(settings['allow_repair']) is not bool):
        raise ValueError('Invalid worker review policy')
    if 'medium' in settings:
        if (type(settings['escalate']) is not bool or
                settings['medium'] not in ('receiver','vibe/mistral-large-4','vibe/glm-5.3') or
                type(settings['request_limit']) is not int or not 1 <= settings['request_limit'] <= 500):
            raise ValueError('Invalid OpenCode worker settings')
    if settings['profile'] not in PROFILES:
        raise ValueError('Unknown Docker profile')
    for key, low, high in [('cpus',1,16),('memory_mb',128,16384),('minutes',1,240),('source_mb',1,1024)]:
        if not low <= settings[key] <= high:
            raise ValueError(f'{key} must be between {low} and {high}')
    with connect() as c:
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
        return defaults(c)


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
    Leave presets or hosts out to keep them as they are. Applies to tasks handed out from now on."""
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
        return describe(c, project_id)


def describe(c, project_id):
    policy = defaults(c)
    row = c.execute('SELECT profile,source FROM dev_projects WHERE project=?',(project_id,)).fetchone()
    choice, source = (row['profile'],row['source']) if row else ('scratch','legacy')
    effective = choice or policy['profile']
    check=c.execute('SELECT preset,repair FROM dev_checks WHERE project=?',(project_id,)).fetchone()
    return dict(policy, check_preset=check['preset'] if check else '',check_repair=bool(check and check['repair']), choice=choice, source=source, profile=effective,
                egress=project_egress(c, project_id),   # hub 1.110.0
                active=policy['enabled'] and effective!='scratch',
                can_choose=policy['enabled'] and policy['controller'] and source=='default')


def initialize(c, project_id, environment):
    if not isinstance(environment,str) or (environment and environment not in PROFILES):
        raise ValueError('Unknown development environment')
    policy = defaults(c)
    if environment and not (policy['enabled'] and policy['controller']):
        raise ValueError('The owner has disabled profile selection at project creation')
    c.execute('INSERT INTO dev_projects VALUES(?,?,?)',
              (project_id,environment,'creation' if environment else 'default'))


def project_environment_set(project_id: str, profile: str, check_preset: str | None=None, check_repair: bool=False):
    """Owners can lock a profile, opt out, or restore the automatic choice."""
    if profile not in (*PROFILES, 'scratch', '', 'auto'):
        raise ValueError('Unknown development environment')
    with connect() as c:
        project(c,project_id)
        c.execute("""INSERT INTO dev_projects VALUES(?,?,?) ON CONFLICT(project)
                     DO UPDATE SET profile=excluded.profile,source=excluded.source""",
                  (project_id,'' if profile=='auto' else profile,'default' if profile=='auto' else 'owner'))
        if check_preset is not None:
            if check_preset not in ('','python','node','go') or type(check_repair) is not bool:
                raise ValueError('Invalid project check settings')
            if check_preset and profile!=check_preset:
                raise ValueError('Choose the matching fixed Docker profile for the test preset')
            c.execute('INSERT OR REPLACE INTO dev_checks VALUES(?,?,?)',(project_id,check_preset,int(check_repair and bool(check_preset))))
        return describe(c,project_id)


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
OPENCODE_TOOLS = ('Node.js 22, npm, git and ripgrep (Python 3 with pip and venv too when the receiver built the worker image from hub 1.110.0 '
                  'or later: check with python3 --version)')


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
            return line+('Package installs from those sites work (npm install from npm, pip install into a virtual environment under /tmp from '
                         'PyPI); write each task\'s check so it needs nothing from any other site.')
        return line+('Installs from those sites work (for Python, make a virtual environment under /tmp first: the rest of the disk is read-only). '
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
