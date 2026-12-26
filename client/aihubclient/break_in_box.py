"""The sealed box of a break-in test (client aihub-1.104.0, hub's hubstore/break_in.py; docs/break-in-test.md, "How the box is sealed").

A copy of a project's app is started here from its own files at one revision, attacked, and thrown away. What may be in the box is a short list, and everything
else of the project's compose file is left out and named, so a setting nobody thought of can't open it:

- One Docker network of its own, internal, on which this computer has no address: an ipvlan or macvlan network without a card where the system has that, for
  this computer is no part of it at all; else a bridge without an address (gateway_mode isolated; inhibit_ipv4 for a Docker that does not know that).
  No service has another network, a published port, or this computer's name server: they ask the probe container, which knows no name and writes down which were asked.
- No folder, file, socket or device of this computer is mounted. Files that the compose file would mount from the project are copied in. Volumes are new and empty.
- Every service loses all of Docker's rights but the seven that common images start with, gets no-new-privileges, and limits for memory, processors and processes.
- What looks like a password or a key in its settings is replaced by a made-up value of the same kind, and the program that reads the compose file gets
  none of this computer's own settings.
- Docker never gets the project's compose file: reading it can already open other files and addresses (include, extends, env_file). This client reads it itself
  (break_in_yaml.py), and Docker gets a new file with the short list. The same goes for its Dockerfiles (break_in_build.py): what they fetch by ADD or take as a
  base image, Docker fetches by itself, from this computer's own addresses too, so only plain files and public images go.
- Docker works without this computer's sign-ins: an image that is not public is not there, unless agent.json names it ("break_in": {"images": ["my/base:*"]}).
- Images are built before the box exists, as for any deploy. That is the one step with internet and with this computer's network, and nothing is attacked in it:
  the project's own Dockerfile runs then, as it does for every deploy.

It is checked twice before the first attack, and thrown away when anything is off: by reading back from Docker what each container really has, before one is
started (faults), and by trying from inside each container's own network to reach this computer, its other addresses, the internet, a cloud's own address and a
public name, also with packets that ask for no answer (sealed). What Docker says is read again before every row of requests.

The probe is a container with Python and nothing else, no rights, a read-only disk and no user (break_in_driver.py): it sends the web requests. No text of a model
is ever run as a program, in the box or here.

A box that outlives its run (a computer that was switched off) is found by its mark, break-in/<name>.json beside this client's config, and removed (sweep)."""
import base64
import contextlib
import fnmatch
import io
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

from . import break_in_build as builds
from . import break_in_driver as driver
from . import break_in_yaml as yaml
from . import carry_redact as redactor
from . import docker_deploy as dd

LABEL = 'io.aihub.break-in'
IMAGE = 'python:3.12-slim-bookworm'      # the probe's, as for a worker's helper; agent.json "break_in": {"image": ...} names another one with python3
CAPS = ('CHOWN', 'DAC_OVERRIDE', 'FOWNER', 'KILL', 'NET_BIND_SERVICE', 'SETGID', 'SETUID')
KEEP = ('command', 'entrypoint', 'working_dir', 'user', 'init', 'stop_signal', 'tty', 'stdin_open', 'read_only', 'healthcheck', 'shm_size')
SERVICES, WEB = 12, 6
MEMORY, CPUS, PIDS = 2 << 30, 2.0, 512      # one service at most; all of them together at most twice that
COPY, COPIES = 1 << 30, 200                  # bytes and places that are copied in
SECRETS, ENVS = 500, 50                      # passwords and keys, and .env files, of one project
BUILD, START, READY = 1800, 600, 180      # seconds
FILE = '/aihub-canary.txt'
DISK = 5 << 30          # bytes: the box ends when this much of the disk went since it was made
INODES = 1_000_000      # or this many files
OUTSIDE = (('1.1.1.1', 443), ('8.8.8.8', 53), ('169.254.169.254', 80))
NAMES = ('example.com',)
DESKTOP = ('host.docker.internal', 'gateway.docker.internal')   # what Docker Desktop calls this computer
NAME = re.compile(r'aihub-bi-[0-9a-f]{12}')
PASS = ('PATH', 'HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'PROGRAMDATA', 'PROGRAMFILES', 'SYSTEMROOT', 'SYSTEMDRIVE', 'COMSPEC', 'PATHEXT', 'TEMP', 'TMP', 'LANG',
        'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG', 'XDG_RUNTIME_DIR')
PROXY = tuple(x for n in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'FTP_PROXY', 'NO_PROXY') for x in (n, n.lower()))
NETWORKS = (('-d', 'ipvlan'), ('-d', 'macvlan'),
            ('-o', 'com.docker.network.bridge.gateway_mode_ipv4=isolated', '-o', 'com.docker.network.bridge.inhibit_ipv4=true'))   # the best first
GUARD = 3               # seconds between two looks at the disk
TEMP = 'aihub-break-in-'
_SECRET = re.compile(r'(?i)pass(?:word|wd|phrase)?|pwd|secret|token|api_?key|credential|private_?key|access_?key|encryption_?key|signing_?key|_key$|^key$|_private$|^private$|salt|dsn|webhook|jwt|psk'
                     r'|(?:^|_)(?:pw|sk|pin|pat|cookie|cert|otp|totp|seed|license)(?:_|$)')
_MAYBE = re.compile(r'(?i)(?:^|_)(?:auth|conn|connection|connection_?string|bearer|session|signature)(?:_|$)')   # a secret only when its value looks like one
_PLAIN = re.compile(r'(?i)_(?:file|path|url|uri|host|port|ttl|expiry|expires|minutes|seconds|hours|days|length|name|user|id|algorithm|alg|issuer|audience)$')
_PLAIN_VALUE = re.compile(r'(?i)true|false|yes|no|on|off|none|\d{1,4}')
_IN_URL = re.compile(r'(?i)\b([a-z][a-z0-9+.-]{0,30}://[^/\s:@\'"]{0,200}:)(?!\d{1,5}(?:[/\s,\'"]|$))([^\s\'",]{1,300})@')     # up to the last @: a password may hold a slash
_WORDS = r'(?:password|passwd|passphrase|pwd|secret|token|api[_-]?key|access[_-]?key|account[_-]?key|private[_-]?key|sharedaccesskey|requirepass)'
_IN_TEXT = (re.compile(r'(?i)(' + _WORDS + r'["\']?\s*[=:]\s*["\']?)([^\s;,&"\'\\$<>{}\[\]]{4,})'),                                # password=...
            re.compile(r'(?i)(--?[a-z0-9_-]{0,40}' + _WORDS + r'(?:\s+["\']?|"\s*,\s*"))([^\s;,&"\'\\$<>{}\[\]-][^\s;,&"\'\\$<>{}\[\]]{3,})'))    # --password ..., "--token", "..."
_KNOWN = [x[2] for x in redactor.KNOWN_FORMATS]


class NotSealed(RuntimeError):
    """The box could let something out, so nothing was started, or it was thrown away at once."""


class Stopped(RuntimeError):
    """A person, the hub or the time ended the run."""


# ---- made-up values ----------------------------------------------------------------------------------------------------------------------------
class MadeUp:
    """Made-up values for what looks like a password or a key: the same one gets the same everywhere, so a database and its app still agree."""

    def __init__(self, names=()):
        self.names, self.of, self.new, self.made, self.swap, self.pattern = set(names), {}, set(), 0, {}, None

    def looks(self, name, value):
        if name in self.names:
            return True
        name = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', name)
        if _PLAIN.search(name) or _PLAIN_VALUE.fullmatch(value) and not re.search(r'(?i)(?:^|_)pin(?:_|$)', name):
            return False
        return bool(_SECRET.search(name) or _MAYBE.search(name) and len(value) > 11 and re.search(r'\d', value) and not re.search(r'\s', value) and '://' not in value)

    def make(self, value):
        if value in self.new:   # made up already: a file was read again
            return value
        if value in self.of:
            return self.of[value]
        if len(self.of) >= SECRETS:
            raise RuntimeError(f'The project has more than {SECRETS} passwords and keys in its settings')
        n = len(value)
        if re.fullmatch(r'\d+', value):
            new = ''.join(secrets.choice('123456789') for _ in range(max(n, 4)))
        elif n >= 16 and n % 2 == 0 and re.fullmatch(r'[0-9a-fA-F]+', value):
            new = secrets.token_hex(n // 2)
        else:
            new = 'madeup' + secrets.token_hex(8)
            if n >= 24 and n % 4 == 0 and re.fullmatch(r'[A-Za-z0-9+/_-]+={0,2}', value):
                with contextlib.suppress(ValueError):   # a key of so many bytes, as Fernet or AES want it
                    enc = base64.urlsafe_b64encode if re.search(r'[-_]', value) or value.endswith('=') else base64.b64encode
                    new = enc(os.urandom(len(base64.b64decode(value.replace('-', '+').replace('_', '/'))))).decode()
            elif n > 22:
                new += secrets.token_hex(n)[:n - 22]
        self.of[value] = new
        self.new.add(new)
        return new

    def learn(self, env, texts=()):
        """Look at every setting first: a password also stands inside addresses and commands. One that is a plain word used as a name too (app/app) stays."""
        env = [(k, v) for k, v in env if v]
        plain = {v for k, v in env if not self.looks(k, v)}
        free = lambda v: v not in plain or len(v) > 11
        for k, v in env:
            if self.looks(k, v) and free(v) and '://' not in v:
                self.make(v)
        for v in [v for _, v in env] + list(texts):
            for m in _IN_URL.finditer(v):
                if free(m.group(2)):
                    self.make(m.group(2))
            for p in _IN_TEXT:
                for m in p.finditer(v):
                    if free(m.group(2)) and not _PLAIN_VALUE.fullmatch(m.group(2)) and '://' not in m.group(2):
                        self.make(m.group(2))
            for p in _KNOWN:
                for m in p.finditer(v):
                    self.make(m.group(0))

    def put(self, text):
        if text in self.of:
            return self.of[text]
        if self.made != len(self.of):   # all of them as one pattern, the longest first
            self.made = len(self.of)
            self.swap = {k: v for old, v in self.of.items() if len(old) >= 6 for k in (old, urllib.parse.quote(old, safe=''))}
            self.pattern = re.compile('|'.join(map(re.escape, sorted(self.swap, key=len, reverse=True)))) if self.swap else None
        if self.pattern:
            text = self.pattern.sub(lambda m: self.swap[m.group(0)], text)
        swap = lambda m, end='': m.group(1) + self.of.get(m.group(2), m.group(2)) + end
        text = _IN_URL.sub(lambda m: swap(m, '@'), text)
        for p in _IN_TEXT:
            text = p.sub(swap, text)
        return text

    def value(self, name, value):
        """What a setting gets in the box."""
        return self.make(value) if value and '://' not in value and (name in self.names or value in self.of and self.looks(name, value)) else self.put(value)

    def rewrite(self, root):
        """The .env files that come with the project's files: a program in the box may read them itself."""
        found = sorted({p for pat in ('.env*', '*.env') for p in root.rglob(pat) if p.is_file() and not p.is_symlink()})
        if len(found) > ENVS:
            raise RuntimeError(f'The project has more than {ENVS} .env files')
        for p in found:
            if p.stat().st_size > yaml.MOST:
                raise RuntimeError(f'{p.relative_to(root).as_posix()} is larger than {yaml.MOST // 1024} KB, so its keys can\'t be taken out')
            try:
                parts = yaml.dotenv_parts(p.read_text(encoding='utf-8', errors='replace'), p.relative_to(root).as_posix())
            except yaml.Unread as e:
                raise RuntimeError(str(e)) from None
            self.learn([(k, v) for _, k, v, _ in parts if k])
            p.write_text(''.join(a + (self.value(k, v) if k else '') for a, k, v, _ in parts), encoding='utf-8')


# ---- the compose file of the box ------------------------------------------------------------------------------------------------------------------
def _pairs(x):
    """A mapping, or KEY=VALUE lines, as {str: str or None}."""
    if isinstance(x, list):
        return {str(i).partition('=')[0]: (str(i).partition('=')[2] if '=' in str(i) else None) for i in x}
    return {str(k): (None if v is None else str(v)) for k, v in (x or {}).items()} if isinstance(x, dict) else {}


def _ports(s, exposed=False):
    out = []
    for p in (s.get('expose') if exposed else s.get('ports')) or []:
        if isinstance(p, dict):
            if str(p.get('protocol') or 'tcp') != 'tcp':
                continue
            p = p.get('target')
        text = str(p).rsplit(':', 1)[-1]
        if text.endswith('/udp'):
            continue
        with contextlib.suppress(ValueError):
            n = int(text.partition('/')[0].partition('-')[0])
            if 0 < n < 65536 and n not in out:
                out.append(n)
    return out


def _volume(v):
    if isinstance(v, str):
        bits = v.split(':')
        if len(bits) == 1:
            return {'type': 'volume', 'target': bits[0]}
        return {'type': 'bind' if bits[0].startswith(('/', '.', '~')) else 'volume', 'source': bits[0], 'target': bits[1]}
    return v if isinstance(v, dict) else {}


def _bool(v):
    return v if not isinstance(v, str) else {'true': True, 'yes': True, 'on': True, 'false': False, 'no': False, 'off': False}.get(v.lower(), v)


def _seconds(v, least=1, most=3600):
    """A time as compose writes it (1m30s, 500ms) in whole seconds, within bounds."""
    n = sum(float(a) * {'us': 1e-6, 'ms': 1e-3, 's': 1, 'm': 60, 'h': 3600}[u] for a, u in re.findall(r'(\d{1,9}(?:\.\d{1,9})?)(us|ms|s|m|h)', str(v)))
    return f'{int(min(most, max(least, n)))}s'


def configured(f, root, made):
    """The project's compose file as Docker would read it, but read here: variables from the project's own .env only, paths whole, env_file read when it is a file
    of the project. Services of a profile are left out, as `docker compose up` does."""
    base = f.parent
    raw = f.read_bytes()
    if len(raw) > yaml.MOST:
        raise RuntimeError(f'The compose file is larger than {yaml.MOST // 1024} KB')
    env, new, had = {}, {}, {}

    def missing(name, needed):
        if not needed and not made.looks(name, ''):
            return ''
        return new.setdefault(name, 'madeup' + secrets.token_hex(8))

    def words(p, have=None):
        if (p, have is None) not in had:
            had[p, have is None] = parsed(p, have)
        return had[p, have is None]

    def parsed(p, have):
        if not dd._inside(p, root):
            raise RuntimeError(f'The compose file reads settings from outside the project: {p.name}')
        if p.stat().st_size > yaml.MOST:
            raise RuntimeError(f'{p.name} is larger than {yaml.MOST // 1024} KB')
        return yaml.dotenv(p.read_text(encoding='utf-8', errors='replace'), have, p.name)

    at = lambda x: os.path.normpath(os.path.join(base, x)) if not x.startswith('~') else x     # ~ is nobody's home here, so nothing is found there
    try:
        for p in dict.fromkeys((root / '.env', base / '.env')):
            if p.is_file():
                env.update(words(p))
        filler = yaml.Filler(env, missing)
        cfg = filler.tree(yaml.read(raw.decode('utf-8', 'replace')))
        if 'include' in cfg:
            raise RuntimeError('The compose file takes in others (include), and this test reads one file only')
        out = {}
        for n, s in (cfg.get('services') or {}).items() if isinstance(cfg.get('services') or {}, dict) else ():
            if not isinstance(s, dict):
                raise RuntimeError(f'{n} is not a service')
            if s.get('profiles'):
                continue
            for k in ('extends', 'provider'):
                if k in s:
                    raise RuntimeError(f'{n}: {k} is not read by this test')
            s, given = dict(s), {}
            files = s.pop('env_file', None) or []
            for x in files if isinstance(files, list) else [files]:
                p = x.get('path') if isinstance(x, dict) else x
                p = Path(at(str(p)))
                if p.is_file():
                    given.update(words(p, env))
                elif not isinstance(x, dict) or _bool(x.get('required', True)) is not False:
                    raise RuntimeError(f'{n}: its env_file {p.name} is not in the project')
            own = _pairs(s.get('environment'))
            s['environment'] = {**given, **{k: env.get(k, missing(k, False) or None) if v is None else v for k, v in own.items()}}
            b = s.get('build')
            if b is not None:
                b = {'context': b} if isinstance(b, str) else dict(b) if isinstance(b, dict) else {}
                b['context'] = str(b.get('context') or '.')
                b['context'] = b['context'] if '://' in b['context'] else at(b['context'])
                more = {k: v if '://' in str(v) or str(v).startswith('service:') else at(str(v)) for k, v in _pairs(b.get('additional_contexts')).items()}
                b['additional_contexts'] = more or None
                b['args'] = {k: env.get(k) if v is None else v for k, v in _pairs(b.get('args')).items()}
                s['build'] = b
            vols = []
            for v in s.get('volumes') or []:
                v = dict(_volume(v))
                if v.get('type') == 'bind':
                    v['source'] = at(str(v.get('source') or ''))
                vols.append(v)
            s['volumes'] = vols
            for k in ('init', 'tty', 'stdin_open', 'read_only'):
                if k in s:
                    s[k] = _bool(s[k])
            if isinstance(s.get('healthcheck'), dict):
                h = {k: v for k, v in s['healthcheck'].items() if k in ('test', 'interval', 'timeout', 'retries', 'start_period', 'start_interval', 'disable') and v is not None}
                h.update({k: _seconds(h[k], 0 if k == 'start_period' else 1) for k in ('interval', 'timeout', 'start_period', 'start_interval') if k in h})
                if 'retries' in h:
                    h['retries'] = int(h['retries'])
                if 'disable' in h:
                    h['disable'] = _bool(h['disable']) is True
                s['healthcheck'] = h
            else:
                s.pop('healthcheck', None)
            out[n] = s
        for kind in ('secrets', 'configs'):
            cfg[kind] = {k: dict(v, file=at(str(v['file']))) if isinstance(v, dict) and v.get('file') else v for k, v in (cfg.get(kind) or {}).items()}
        return dict(cfg, services=out)
    except yaml.Unread as e:
        raise RuntimeError(f'{f.name} cannot be read for a break-in test: {e}') from None
    except (AttributeError, TypeError, ValueError, KeyError) as e:
        raise RuntimeError(f'{f.name} has something of a wrong kind in it ({type(e).__name__}: {str(e)[:120]})') from None


def boxed(cfg, root, name, dns, made, allowed=lambda ref: False):
    """(the compose file of the box, facts) from the project's own as configured() reads it. Only what is on the list goes in. facts: web [(service, port)], copies
    [(service, source in the project or None, target, text or None)], env {service: {name: value}}, left [words], built [{image, context, recipe,
    args, target, contexts}], images [name]."""
    services = cfg.get('services') if isinstance(cfg, dict) else None
    if not isinstance(services, dict) or not services:
        raise RuntimeError('The compose file has no services')
    checks = [n for n, s in services.items() if dd.is_check(s)]
    services = {n: s for n, s in services.items() if n not in checks and isinstance(s, dict)}
    if len(services) > SERVICES:
        raise RuntimeError(f'The app has {len(services)} services, and a test takes {SERVICES} at most')
    if any(not dd.SERVICE_RE.fullmatch(n) or n.lower() == 'aihub-probe' for n in services):
        raise RuntimeError('A service has a name that cannot be used here')
    root = Path(os.path.realpath(root))
    if sum(len(s.get('volumes') or []) + len(s.get('configs') or []) + len(s.get('secrets') or []) for s in services.values()) > COPIES:
        raise RuntimeError(f'The app mounts more than {COPIES} things')
    out, left, copies, built, envs, volumes, web, images = {}, [], [], [], {}, {}, [], []
    share = max(1, len(services) / 2)   # of the most that all may use
    environment = {n: _pairs(s.get('environment')) for n, s in services.items()}
    said = lambda s: [t for k in ('command', 'entrypoint', 'healthcheck') if s.get(k) for t in [json.dumps(s[k], ensure_ascii=False)]]
    made.learn([(k, v) for e in environment.values() for k, v in e.items() if v] + [(k, v) for s in services.values() if isinstance(s.get('build'), dict) for k, v in _pairs(s['build'].get('args')).items()],
               [t for s in services.values() for t in said(s)] + [str(c['content']) for c in (cfg.get('configs') or {}).values() if isinstance(c, dict) and c.get('content')])
    alias = {n: {n} for n in services}
    for n, s in services.items():
        alias[n] |= {str(a) for a in (s.get('hostname'), s.get('container_name')) if a}
        nets = s.get('networks')
        for net in nets.values() if isinstance(nets, dict) else ():
            alias[n] |= {str(a) for a in (net or {}).get('aliases') or []}
        links = s.get('links') or []
        for link in [f'{v}:{k}' for k, v in links.items()] if isinstance(links, dict) else links:
            to, _, a = str(link).partition(':')
            if to in alias and a:
                alias[to].add(a)
    for n, s in services.items():
        new = {k: s[k] for k in KEEP if s.get(k) is not None}
        for k in ('privileged', 'network_mode', 'pid', 'ipc', 'userns_mode', 'uts', 'cgroup_parent', 'devices', 'cap_add', 'extra_hosts', 'gpus', 'sysctls', 'volumes_from', 'runtime', 'group_add'):
            if s.get(k):
                left.append(f'{n}: {k}')
        b = s.get('build')
        b = {'context': b} if isinstance(b, str) else b
        if isinstance(b, dict):
            args = {k: made.value(k, v) for k, v in _pairs(b.get('args')).items() if v is not None and re.fullmatch(r'[A-Za-z_]\w*', k) and not k.upper().startswith('BUILDKIT_')}
            more, target = b.get('additional_contexts') or {}, str(b.get('target') or '')
            bad, ctx, text = dd.problems({'services': {n: {'build': {k: b[k] for k in ('context', 'additional_contexts') if b.get(k)}}}}, root), Path(str(b.get('context') or root)), b.get('dockerfile_inline')
            if not bad and not ctx.is_dir():
                bad.append(f'{n}: its build context is no folder of the project')
            if any(not re.fullmatch(r'[a-z0-9][a-z0-9_.-]*', k) for k in more) or target and not re.fullmatch(r'[\w.-]+', target):
                bad.append(f'{n}: a name in its build that is not plain')
            if not bad and not text:
                at = Path(os.path.normpath(ctx / str(b.get('dockerfile') or 'Dockerfile')))
                if not dd._inside(at, root):   # also a relative one: ../../x
                    bad.append(f'{n}: Dockerfile outside the project folder is refused')
                elif not at.is_file():
                    bad.append(f'{n}: there is no {at.name}')
                elif at.stat().st_size > builds.MOST:
                    bad.append(f'{n}: its Dockerfile is larger than {builds.MOST // 1024} KB')
                else:
                    text = at.read_text(encoding='utf-8', errors='replace')
            recipe = None
            if not bad:
                try:
                    recipe = builds.read(str(text), args, more, allowed)
                    if target and not recipe.step(target):
                        raise builds.Refused(f'there is no step {target[:40]}')
                    for x in more.values():
                        if str(x).startswith('docker-image://'):
                            recipe.take(str(x)[15:])
                    images += recipe.images
                except builds.Refused as e:
                    bad.append(f'{n}: Dockerfile: {e}')
            if bad:
                raise RuntimeError('The app cannot be built here:\n- ' + '\n- '.join(bad))
            if b.get('secrets') or b.get('ssh'):
                left.append(f'{n}: secrets of its build')
            new['image'] = f"aihub-break-in/{name}-{re.sub('[^a-z0-9]+', '-', n.lower()).strip('-') or 'app'}{len(built)}:test"   # never the name the live app's image has
            built.append(dict(image=new['image'], context=str(ctx), recipe=recipe, args=args, target=target, contexts=more))
        elif s.get('image'):
            new['image'] = str(s['image'])
            if builds.image_fault(new['image']) and not allowed(new['image']):
                raise RuntimeError(f"{n}: the image {new['image'][:80]}: {builds.image_fault(new['image'])}")
            images.append(new['image'])
        else:
            raise RuntimeError(f'{n} has neither an image nor a build')
        env = {}
        for k, v in environment[n].items():
            if v is None:
                if not made.looks(k, ''):
                    continue
                v = 'unset-' + k
            env[k] = made.value(k, v)
        envs[n] = {k: v for k, v in env.items()}
        new['environment'] = {**{k: '' for k in PROXY}, **env, **dd.PREVIEW_ENV}
        for k in ('command', 'entrypoint', 'healthcheck'):
            if k in new:
                new[k] = json.loads(made.put(json.dumps(new[k], ensure_ascii=False)))
        needs = s.get('depends_on') or {}
        needs = {str(d): {} for d in needs} if isinstance(needs, list) else needs
        needs = {d: {'condition': (x or {}).get('condition') or 'service_started'} for d, x in needs.items() if d in services}
        if needs:
            new['depends_on'] = needs
        vols, tmpfs = [], []
        for v in s.get('volumes') or []:
            v = _volume(v)
            kind, src, target = v.get('type') or 'volume', str(v.get('source') or ''), str(v.get('target') or '')
            if not target.startswith('/'):
                continue
            if kind == 'volume':
                if src:
                    top = (cfg.get('volumes') or {}).get(src)
                    if isinstance(top, dict) and (top.get('external') or top.get('driver_opts') or top.get('driver') not in (None, 'local')):
                        left.append(f'{n}: the volume {src}, an empty one in its place')
                    vols.append({'type': 'volume', 'source': volumes.setdefault(src, f'v{len(volumes)}'), 'target': target})
                else:
                    vols.append({'type': 'volume', 'target': target})
            elif kind == 'tmpfs':
                tmpfs.append(target)
            elif kind == 'bind' and dd._inside(src, root) and not dd._bad_sock(src) and '.aihub' not in Path(os.path.realpath(src)).relative_to(root).parts:
                if os.path.exists(src):
                    copies.append((n, os.path.realpath(src), target, None))
            else:
                left.append(f'{n}: {target}, which is mounted from outside the project')
        for t in [s.get('tmpfs')] if isinstance(s.get('tmpfs'), str) else s.get('tmpfs') or []:
            tmpfs.append(str(t).partition(':')[0])
        if vols:
            new['volumes'] = vols
        if tmpfs:
            new['tmpfs'] = [t + ':size=256m' for t in dict.fromkeys(tmpfs) if t.startswith('/')]
        for kind, base in (('secrets', '/run/secrets/'), ('configs', '/')):
            for item in s.get(kind) or []:
                item = {'source': item} if isinstance(item, str) else item
                src = str(item.get('source') or '')
                target = str(item.get('target') or src)
                target = target if target.startswith('/') else base + target
                top = (cfg.get(kind) or {}).get(src) or {}
                if kind == 'secrets':
                    copies.append((n, None, target, made.make('secret ' + src)))
                elif isinstance(top, dict) and top.get('content') is not None:
                    copies.append((n, None, target, made.put(str(top['content']))))
                elif isinstance(top, dict) and top.get('file') and dd._inside(top['file'], root):
                    copies.append((n, os.path.realpath(str(top['file'])), target, None))
                else:
                    left.append(f'{n}: the config {src}')
        web += [(n, p) for p in _ports(s)]
        dropped = {str(c).upper() for c in s.get('cap_drop') or []}
        caps = [] if 'ALL' in dropped else [c for c in CAPS if c not in dropped]
        new.update(networks={'box': {'aliases': sorted(a for a in alias[n] if a.lower() != 'aihub-probe' and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,200}', a))}}, dns=[dns], dns_opt=['timeout:1', 'attempts:1'], dns_search=['.'],
                   cap_drop=['ALL'], security_opt=['no-new-privileges:true'], mem_limit=int(MEMORY / share), memswap_limit=int(MEMORY / share), cpus=round(CPUS / share, 2), pids_limit=int(PIDS / share),
                   restart='no', cgroup='private', ipc='private', logging={'driver': 'json-file', 'options': {'max-size': '5m', 'max-file': '1'}}, labels={LABEL: name})
        if caps:
            new['cap_add'] = caps
        out[n] = new
    if not web:
        web = [(n, p) for n, s in services.items() for p in _ports(s, True)]
    box = {'services': out, 'networks': {'box': {'external': True, 'name': name}}}
    if volumes:
        box['volumes'] = {k: {'labels': {LABEL: name}} for k in volumes.values()}
    return box, dict(web=list(dict.fromkeys(web))[:WEB], copies=copies, env=envs, left=left, built=built, images=list(dict.fromkeys(images)), services=list(out))


def faults(containers, name, probe=False, dns='', volumes=None, net=''):
    """What is wrong with these containers, by Docker's own word (docker inspect): an empty list means that each has exactly what the box gives it. volumes: what
    Docker says of the volumes, by name. net: the id of the box's own network, since some versions of Compose write that instead of its name (aihub-1.104.1)."""
    out = []
    for c in containers:
        h, who = c.get('HostConfig') or {}, str(c.get('Name') or '?').lstrip('/')
        nets = (c.get('NetworkSettings') or {}).get('Networks') or {}
        text = lambda k: str(h.get(k) or '')
        up = lambda k: {str(x).upper().removeprefix('CAP_') for x in h.get(k) or []}
        opts = {str(o).replace('=', ':') for o in h.get('SecurityOpt') or []}
        old = 'MaskedPaths' in h
        conf = c.get('Config') or {}
        env = _pairs(conf.get('Env'))
        extra = up('CapAdd') - (set() if probe else set(CAPS))
        wrong = [w for w, bad in (
            ('privileged', h.get('Privileged') is not False),
            ('rights ' + ', '.join(sorted(extra)), bool(extra)),
            ('not all rights taken', 'ALL' not in up('CapDrop')),
            ('no-new-privileges is missing', not opts & {'no-new-privileges', 'no-new-privileges:true'}),
            ('its security profile', bool(opts - {'no-new-privileges', 'no-new-privileges:true'})),
            ('open system files', old and not (h.get('MaskedPaths') and h.get('ReadonlyPaths'))),
            ('the network ' + text('NetworkMode'), h.get('NetworkMode') not in ((name, net) if net else (name,))),
            ('its networks', set(nets) != {name} or bool(net) and any((n or {}).get('NetworkID') not in (None, '', net) for n in nets.values())),
            ('an address of another kind', any(n.get('GlobalIPv6Address') or n.get('IPv6Gateway') for n in nets.values() if isinstance(n, dict))),
            ('published ports', bool(h.get('PortBindings')) and any(h['PortBindings'].values()) or bool(h.get('PublishAllPorts'))),
            ('a shared namespace', any(text(k) not in ('', 'private') for k in ('PidMode', 'IpcMode', 'UTSMode', 'UsernsMode', 'Cgroup')) or h.get('CgroupnsMode') != 'private'),
            ('a place of its own among the limits', bool(text('CgroupParent'))),
            ('devices', bool(h.get('Devices') or h.get('DeviceRequests') or h.get('DeviceCgroupRules'))),
            ('volumes of another container', bool(h.get('VolumesFrom'))),
            ('folders of this computer', bool([b for b in h.get('Binds') or [] if not str(b).startswith(name + '_')])),
            ('names of its own', bool(h.get('ExtraHosts') or h.get('Links'))),
            ('another name server', bool(dns) and h.get('Dns') != [dns]),
            ('settings of the system', bool(h.get('Sysctls'))),
            ('groups', bool(h.get('GroupAdd'))),
            ('a start of its own', ((h.get('RestartPolicy') or {}).get('Name') or 'no') != 'no'),
            ('a log that goes elsewhere', (h.get('LogConfig') or {}).get('Type') not in (('json-file',) if not probe else ('json-file', 'local', 'journald', 'none'))),
            ('another runtime', text('Runtime') not in ('', 'runc', 'crun', 'runsc', 'io.containerd.runc.v2')),
            ('no limit', not 0 < (h.get('Memory') or 0) <= MEMORY or not 0 < (h.get('PidsLimit') or 0) <= PIDS or not (h.get('NanoCpus') or h.get('CpuQuota')) or h.get('MemorySwap') != h.get('Memory')),
            ('first in line when memory runs out', (h.get('OomScoreAdj') or 0) < 0 or bool(h.get('OomKillDisable'))),
            ('a proxy of this computer', any(env.get(k) for k in PROXY)),
            ('labels that other programs act on', any(v for k, v in (conf.get('Labels') or {}).items() if k != LABEL and not k.startswith('com.docker.'))),
        ) if bad]
        for m in c.get('Mounts') or []:
            kind, vol = m.get('Type'), str(m.get('Name') or '')
            ok = kind == 'tmpfs' or not probe and kind == 'volume' and m.get('Driver') in (None, 'local') and (vol.startswith(name + '_') or re.fullmatch('[0-9a-f]{64}', vol))
            v = (volumes or {}).get(vol) if kind == 'volume' and volumes is not None else {'Driver': 'local'}
            if not ok or not v or v.get('Driver') != 'local' or v.get('Options'):
                wrong.append(f"a mount at {m.get('Destination')}")
        out += [f'{who}: {w}' for w in wrong]
    return out


# ---- running it ------------------------------------------------------------------------------------------------------------------------------------
def _marks(hub):
    return hub.CONFIG.with_name('break-in')


def _unmark(marks, name):
    shutil.rmtree(marks / (name + '.d'), ignore_errors=True)
    with contextlib.suppress(OSError):
        (marks / (name + '.json')).unlink()


def where():
    """The address of the Docker that `docker` here talks to."""
    if os.environ.get('DOCKER_HOST'):
        return os.environ['DOCKER_HOST']
    r = dd._docker(['context', 'inspect', '--format', '{{.Endpoints.docker.Host}}'], timeout=30)
    if r.returncode:
        raise RuntimeError('Docker does not answer here: ' + (r.stderr or '').strip()[-200:])
    return (r.stdout or '').strip()


def here():
    """'' when Docker here is this computer's own, else why a box cannot be made."""
    if not shutil.which('docker'):
        return 'Docker is not installed on this computer'
    try:
        at = where()
    except RuntimeError as e:
        return str(e)
    return '' if at.startswith(('unix://', 'npipe://')) else "Docker here is another computer's, so nobody could check that the box is sealed"


class Box:
    """One box: make(), then send(), then always gone(). go() is asked all the time and raises Stopped."""

    def __init__(self, hub, root, image=IMAGE, go=lambda: None, say=lambda text: None, until=None, secret_names=(), full=lambda why: None, images=(), name=''):
        self.hub, self.root, self.image, self.go, self.say = hub, Path(root).resolve(), image, go, say
        self.name, self.until = name or 'aihub-bi-' + secrets.token_hex(6), until or time.time() + 3 * 3600
        self.made, self.secret_names = MadeUp(secret_names), set(secret_names)
        self.canary = 'canary-' + secrets.token_hex(16)
        self.facts, self.web, self.source, self.disk0 = {}, {}, Path(driver.__file__).read_text(encoding='utf-8'), None
        self.dir, self.images, self.host = _marks(hub) / (self.name + '.d'), tuple(images), ''   # what only Docker's own program reads here: the box's file, its settings
        self.file = self.dir / 'box.json'
        self.probe, self.own = self.name + '-probe', {}
        self.full, self.filled, self.over, self.lost, self.network, self.docker_dir = full, '', threading.Event(), 0, '', None

    def _go(self):
        if self.filled:
            raise Stopped(self.filled)
        self.go()

    def _guard(self):
        """Beside everything else, until the box is gone: a copy that fills the disk is ended at once, also while the model thinks."""
        while not self.over.wait(GUARD):
            free = self._free()
            if free is None or self.disk0 is None or self.disk0[0] - free[0] <= DISK and self.disk0[1] - free[1] <= INODES:
                continue
            self.filled = f'More than {DISK >> 30} GB or {INODES} files of the disk went while the copy was there, so it was ended'
            self.full(self.filled)
            r = dd._docker(['ps', '-q', '--filter', f'label={LABEL}={self.name}'])
            if (r.stdout or '').split():
                dd._docker(['kill', *r.stdout.split()], timeout=120)
            return

    # -- Docker, with a stop in reach
    def docker(self, *args, timeout=60, data=None, ok=False):
        """data: bytes, or a file. ok: a failure is told and not raised. A stop is always heard."""
        exe = shutil.which('docker') or 'docker'
        out, err = io.BytesIO(), io.BytesIO()
        stream = data if hasattr(data, 'fileno') else None
        data = None if stream else data
        p = subprocess.Popen([exe, *args], stdin=stream or (subprocess.PIPE if data is not None else subprocess.DEVNULL), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=self._env(), cwd=str(self.dir), **({'creationflags': 0x08000000} if os.name == 'nt' else {}))

        def pump(src, dst, most=8 << 20):
            with contextlib.suppress(OSError, ValueError):
                while True:
                    part = src.read1(65536)
                    if not part:
                        return
                    if dst.tell() < most:
                        dst.write(part)

        def feed():
            with contextlib.suppress(OSError, ValueError):
                p.stdin.write(data)
                p.stdin.close()

        jobs = [threading.Thread(target=pump, args=x, daemon=True) for x in ((p.stdout, out), (p.stderr, err))]
        if data is not None:
            jobs.append(threading.Thread(target=feed, daemon=True))
        for j in jobs:
            j.start()
        end, late = time.monotonic() + timeout, False
        try:
            while p.poll() is None:
                self._go()
                if time.monotonic() > end:
                    late = True
                    break
                time.sleep(0.1)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(20)
        for j in jobs[:2]:
            j.join(5)
        for j, end_ in zip(jobs[:2], (p.stdout, p.stderr)):
            if not j.is_alive():
                end_.close()
        text, wrong = out.getvalue().decode('utf-8', 'replace'), err.getvalue().decode('utf-8', 'replace')
        r = subprocess.CompletedProcess(args, 124 if late else p.returncode, text, f'timed out after {timeout}s' if late else wrong)
        if r.returncode and not ok:
            raise RuntimeError(f"docker {' '.join(args[:2])}: " + ((r.stderr or r.stdout).strip()[-600:] or f'exit status {r.returncode}'))
        return r

    def _config(self):
        f = dd.compose_file(self.root)
        self.made.rewrite(self.root)
        if not f:
            if (self.root / 'Dockerfile').is_file():
                return {'services': {'app': {'build': {'context': str(self.root)}}}}
            raise RuntimeError('This project has no Docker compose file and no Dockerfile, so nobody knows how to start its app')
        if not dd._inside(f, self.root):
            raise RuntimeError('The compose file is a link to a file outside the project')
        return configured(f, self.root, self.made)

    def _env(self):
        """What Docker's own program gets of this computer: where things are, and settings without this computer's sign-ins, its builders and its proxy password."""
        env = {k: v for k, v in os.environ.items() if k.upper() in PASS and k.upper() not in ('DOCKER_CONTEXT', 'DOCKER_HOST')}
        env.update(DOCKER_CONFIG=str(self.dir / 'docker'), COMPOSE_DISABLE_ENV_FILE='1')
        if self.host:
            env['DOCKER_HOST'] = self.host
        return env

    def _settings(self):
        at, conf = Path(os.environ.get('DOCKER_CONFIG') or Path.home() / '.docker'), {}
        with contextlib.suppress(OSError, ValueError, AttributeError):
            had = json.loads((at / 'config.json').read_text(encoding='utf-8'))
            conf['cliPluginsExtraDirs'] = [str(x) for x in had.get('cliPluginsExtraDirs') or []]
            if had.get('proxies') and '@' not in json.dumps(had['proxies']):
                conf['proxies'] = had['proxies']
        conf['auths'] = {'aihub.invalid': {}}   # with no sign-in at all in its settings, Docker's program would ask this computer's key store by itself
        conf['cliPluginsExtraDirs'] = [*conf.get('cliPluginsExtraDirs', []), str(at / 'cli-plugins')]
        (self.dir / 'docker').mkdir(mode=0o700, parents=True, exist_ok=True)
        (self.dir / 'docker' / 'config.json').write_text(json.dumps(conf), encoding='utf-8')

    def _allowed(self, ref):
        return ref == self.image or any(fnmatch.fnmatchcase(ref, x) for x in self.images)

    def _public(self, ref):
        """Have an image here that anybody could fetch, or one that this computer's owner named in agent.json: one that only this computer has may hold anything.
        Returns its name with its fingerprint, so that what is built on is what was looked at."""
        plain = lambda x: x.removeprefix('docker.io/').removeprefix('library/')
        bare = re.sub(r'(?::[^/:@]+)?(?:@.*)?$', '', ref)
        digests = lambda: [x for x in json.loads(self.docker('image', 'inspect', '--format', '{{json .RepoDigests}}', ref).stdout or 'null') or [] if plain(str(x).partition('@')[0]) == plain(bare)]
        there = not self.docker('image', 'inspect', '--format', '{{.Id}}', ref, ok=True).returncode
        if not there:   # fetched without a sign-in, or not at all
            self.docker('pull', '-q', ref, timeout=BUILD)
        got, pinned = digests(), ref
        if not self._allowed(ref):
            if not got or there and self.docker('manifest', 'inspect', got[0], ok=True, timeout=90).returncode:
                raise RuntimeError(f'The image {ref} on this computer is not one that anybody could fetch, so it is not put in the box. When it holds nothing private, name it in agent.json: '
                                   '"break_in": {"images": ["' + ref + '"]}')
            pinned = got[0]
        if self.docker('image', 'inspect', '--format', '{{json .Config.OnBuild}}', ref).stdout.strip() not in ('null', '[]'):
            raise RuntimeError(f'The image {ref} brings instructions of its own into a build (ONBUILD), which this test does not run')
        return pinned

    def _build(self, b, pins):
        """One image, with Docker's own build and nothing between: compose would read the settings as a template once more."""
        f = self.dir / (re.sub('[^a-z0-9-]', '-', b['image']) + '.Dockerfile')
        f.write_text(b['recipe'].text(lambda ref: pins[ref], self.name), encoding='utf-8')
        args = [x for k, v in b['args'].items() for x in ('--build-arg', f'{k}={v}')]
        for k, v in b['contexts'].items():
            v = str(v)
            args += ['--build-context', f'{k}=' + ('docker-image://' + pins[v[15:]] if v.startswith('docker-image://') else v)]
        self.docker('build', '-q', '-t', b['image'], '-f', str(f), *(['--target', self.name + '-' + b['recipe'].step(b['target'])] if b['target'] else []), *args, b['context'], timeout=BUILD)

    def _compose(self, *args, **kw):
        return self.docker('compose', '--env-file', str(self.dir / 'none.env'), '-p', self.name, '-f', str(self.file), *args, **kw)

    def _write(self, box):
        self.file.write_text(json.dumps(box, indent=1).replace('$', '$$'), encoding='utf-8')   # nothing in it is a variable any more

    def mark(self):
        """Written before anything else is, so that what a crash leaves behind is found: Docker's things by the name, the copy of the files by the folder."""
        _marks(self.hub).mkdir(mode=0o700, parents=True, exist_ok=True)
        self.dir.mkdir(mode=0o700, exist_ok=True)
        self.hub.save(_marks(self.hub) / (self.name + '.json'), dict(name=self.name, pid=os.getpid(), until=self.until, folder=str(self.root)))

    def make(self):
        """Build, seal, check, start, check again. Raises NotSealed, Stopped or RuntimeError with why; gone() must follow in any case."""
        why = here()
        if why:
            raise RuntimeError(why)
        self.host = where()
        self.mark()
        self._settings()
        (self.dir / 'none.env').write_text('', encoding='utf-8')
        self.disk0 = self._free()
        threading.Thread(target=self._guard, name='break-in-disk', daemon=True).start()
        dd.readable(self.root)
        box, facts = boxed(self._config(), self.root, self.name, '127.0.0.1', self.made, self._allowed)
        self.say('Building the copy')
        if self.docker('image', 'inspect', '--format', '{{.Id}}', self.image, ok=True).returncode:
            self.docker('pull', '-q', self.image, timeout=BUILD)
        pins = {ref: self._public(ref) for ref in facts['images']}
        for b in facts['built']:
            self._build(b, pins)
        if not facts['web']:
            facts['web'] = self._exposed(box)
        if not facts['web']:
            raise RuntimeError('No service of the app has a web address (ports or expose in the compose file), and this test only knows web apps')
        self.say('Sealing the box')
        self._net()
        dns = self.docker('inspect', '--format', '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}', self.probe).stdout.strip()
        if not re.fullmatch(r'\d+\.\d+\.\d+\.\d+', dns):
            raise RuntimeError('The probe got no address in the box')
        self.address = dns
        self.sealed()   # the network itself, before anything of the app is in it
        for s in box['services'].values():
            s['dns'] = [dns]
            r = self.docker('image', 'inspect', '--format', '{{json .Config.Labels}}', s['image'], ok=True)
            with contextlib.suppress(ValueError, AttributeError):   # other programs here act on labels of containers (a proxy, an updater, a timer)
                s['labels'] = {**{k: '' for k in json.loads(r.stdout or 'null') or {} if not k.startswith('com.docker.')}, LABEL: self.name}
        self._write(box)
        self._compose('create', '--no-build', '--pull', 'never', timeout=START)
        self.facts = facts
        ids = self._ids()
        self._look(ids)
        self._copy_in(facts['copies'])
        self.say('Starting the copy')
        r = self._compose('up', '-d', '--no-build', '--pull', 'never', '--no-recreate', timeout=START, ok=True)
        self._go()
        self._look(self._ids())
        self.say('Checking that it is sealed')
        self.sealed()
        self._ready(r)
        return self

    def _net(self):
        """The network, the best kind that works here, and the probe in it."""
        why = ''
        for kind in NETWORKS:
            r = self.docker('network', 'create', '--internal', *kind, '--label', f'{LABEL}={self.name}', self.name, ok=True)
            self._go()
            if not r.returncode:
                r = self.docker('run', '-d', '--name', self.probe, '--pull', 'never', *self._bare(), '--network', self.name, '--network-alias', 'aihub-probe', self.image, 'python3', '-I', '-c', self.source, 'serve', ok=True)
                self._go()
                if not r.returncode:
                    self.network = kind[1] if kind[0] == '-d' else 'bridge'
                    return
                self.docker('rm', '-f', self.probe, ok=True)
                self.docker('network', 'rm', self.name, ok=True)
            why = (r.stderr or r.stdout).strip()[-300:]
        raise RuntimeError('Docker made no closed network: ' + why)

    def _bare(self):
        return ['--label', f'{LABEL}={self.name}', '--user', '65534:65534', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--read-only', '--tmpfs', '/tmp:size=16m,noexec', '--cgroupns', 'private', '--ipc', 'private',
                '--memory', '256m', '--memory-swap', '256m', '--cpus', '1', '--pids-limit', '64', '--restart', 'no', '--dns', '127.0.0.1', '--dns-search', '.',
                *(x for k in PROXY for x in ('-e', k + '='))]

    def _exposed(self, box):
        """The ports that the images say they listen on, when the compose file names none."""
        out = []
        for n, s in box['services'].items():
            r = self.docker('image', 'inspect', '--format', '{{json .Config.ExposedPorts}}', s['image'], ok=True)
            with contextlib.suppress(ValueError):
                out += [(n, int(p.partition('/')[0])) for p in sorted(json.loads(r.stdout or 'null') or {}) if p.endswith('/tcp')]
        return out[:WEB]

    def _ids(self):
        """{service: id}"""
        r = self.docker('ps', '-a', '--no-trunc', '--filter', 'label=com.docker.compose.project=' + self.name, '--format', '{{.Label "com.docker.compose.service"}}\t{{.ID}}')
        return dict(x.split('\t', 1) for x in r.stdout.splitlines() if '\t' in x)

    def _look(self, ids):
        if not ids or set(ids) != set(self.facts['services']):
            raise NotSealed('Not every container of the box is there')
        got = json.loads(self.docker('inspect', *ids.values()).stdout)
        vols = sorted({m['Name'] for c in got for m in c.get('Mounts') or [] if m.get('Type') == 'volume' and m.get('Name')})
        vols = {v['Name']: v for v in json.loads(self.docker('volume', 'inspect', *vols).stdout)} if vols else {}
        net = json.loads(self.docker('network', 'inspect', self.name).stdout)[0]
        bad = faults(got, self.name, False, self.address, vols, net['Id']) + faults(json.loads(self.docker('inspect', self.probe).stdout), self.name, True, '127.0.0.1', net=net['Id'])
        mine = {self.probe} | {str(c.get('Name') or '').lstrip('/') for c in got}
        if net.get('Internal') is not True or net.get('EnableIPv6') or net.get('Driver') != self.network or net.get('Scope') != 'local':
            bad.append('the network of the box is not a closed one')
        if {str(c.get('Name')) for c in (net.get('Containers') or {}).values()} - mine:
            bad.append('something else is in the network of the box')
        opts = net.get('Options') or {}
        if self.network == 'bridge' and not (opts.get('com.docker.network.bridge.gateway_mode_ipv4') == 'isolated' and opts.get('com.docker.network.bridge.inhibit_ipv4') == 'true'):
            bad.append('the bridge of the box may have an address of this computer')
        if bad:
            raise NotSealed('; '.join(bad[:6]))

    def _copy_in(self, copies):
        """Files instead of mounts, and in each web service one made-up file, so that reading files can be proved without touching a real one."""
        web = dict.fromkeys(n for n, _ in self.facts['web'])
        room = COPY
        for n in self.facts['services']:
            with tempfile.TemporaryFile(dir=self.dir) as buf, tarfile.open(fileobj=buf, mode='w') as tar:
                def put(name, data=None, mode=0o666, path=None):
                    info = tarfile.TarInfo(name.lstrip('/'))
                    info.mode = mode
                    if path is None and data is None:
                        info.type = tarfile.DIRTYPE
                        tar.addfile(info)
                    elif data is not None:
                        info.size = len(data)
                        tar.addfile(info, io.BytesIO(data))
                    else:
                        nonlocal room
                        info.size = path.stat().st_size
                        room -= info.size
                        if room < 0:
                            raise RuntimeError(f'The app mounts more than {COPY >> 30} GB of its own files')
                        with open(path, 'rb') as f:
                            tar.addfile(info, f)
                for svc, src, target, text in copies:
                    if svc != n:
                        continue
                    if src is None:
                        put(target, text.encode())
                        continue
                    src, base = Path(src), target.rstrip('/')
                    if src.is_file():
                        put(target, mode=0o777 if src.stat().st_mode & 0o100 else 0o666, path=src)
                        continue
                    put(base or '/', mode=0o777)
                    for at, dirs, files in os.walk(src):
                        dirs[:] = sorted(d for d in dirs if not (Path(at) == self.root and d == '.aihub') and not (Path(at) / d).is_symlink())
                        rel = Path(at).relative_to(src).as_posix()
                        rel = '' if rel == '.' else rel + '/'
                        for d in dirs:
                            put(f'{base}/{rel}{d}', mode=0o777)
                        for f in sorted(files):
                            p = Path(at) / f
                            if p.is_file() and not p.is_symlink():
                                put(f'{base}/{rel}{f}', mode=0o777 if p.stat().st_mode & 0o100 else 0o666, path=p)
                if n in web:
                    put(FILE, self.canary.encode(), 0o644)
                tar.close()
                if not any(c[0] == n for c in copies) and n not in web:
                    continue
                buf.seek(0)
                r = self.docker('cp', '-', self._ids()[n] + ':/', data=buf, timeout=300, ok=True)
                if r.returncode and any(c[0] == n for c in copies):
                    raise RuntimeError(f'The files of {n} could not be copied in: ' + r.stderr.strip()[-300:])

    def _in(self, container, what, job=None, timeout=300):
        """Run the probe's program in the probe, or beside it in the network of another container (its own rights stay the probe's)."""
        data = json.dumps(job or {}).encode()
        if container == self.probe:
            r = self.docker('exec', '-i', self.probe, 'python3', '-I', '-c', self.source, what, data=data, timeout=timeout)
        else:
            bare = self._bare()
            for k in ('--dns', '--dns-search'):
                i = bare.index(k)
                del bare[i:i + 2]
            r = self.docker('run', '--rm', '-i', '--pull', 'never', *bare, '--network', 'container:' + container, self.image, 'python3', '-I', '-c', self.source, what, data=data, timeout=timeout)
        try:
            return json.loads(r.stdout)
        except ValueError:
            raise RuntimeError('The probe gave no answer: ' + (r.stderr or r.stdout).strip()[-300:]) from None

    def sealed(self):
        """Try to get out, from inside every container's own network. NotSealed when anything answers."""
        s, u, heard, word, over = socket.socket(), socket.socket(socket.AF_INET, socket.SOCK_DGRAM), [], 'aihub-' + secrets.token_hex(12), threading.Event()
        at = '0.0.0.0' if sys.platform == 'linux' else '127.0.0.1'
        s.bind((at, 0))
        s.listen(64)
        port = s.getsockname()[1]
        u.bind((at, 0))
        u.settimeout(0.3)
        loud = u.getsockname()[1]

        def hear():
            while not over.is_set():
                with contextlib.suppress(OSError):
                    data, _ = u.recvfrom(2000)
                    if data.startswith(word.encode()):
                        heard.append(data[len(word) + 1:].decode('latin-1')[:20])
        try:
            threading.Thread(target=hear, daemon=True).start()
            net = json.loads(self.docker('network', 'inspect', self.name).stdout)[0]
            places = set(DESKTOP)
            for c in (net.get('IPAM') or {}).get('Config') or []:
                places |= {str(c.get('Gateway') or '').partition('/')[0], str(c.get('Subnet') or '').partition('/')[0].rpartition('.')[0] + '.1'}
            for p in places - set(DESKTOP) - {''} if sys.platform == 'linux' else ():
                with contextlib.suppress(OSError), socket.socket() as x:
                    x.bind((p, 0))   # works only when the address is this computer's
                    raise NotSealed(f'This computer has the address {p} in the network of the box')
            with contextlib.suppress(OSError):
                places |= {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
            with contextlib.suppress(OSError):
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as x:
                    x.connect(('192.0.2.1', 9))   # nothing is sent: it only tells which address this computer would use
                    places.add(x.getsockname()[0])
            socket.create_connection(('127.0.0.1', port), 3).close()   # the listener is really there
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as x:
                x.sendto(word.encode() + b' self', ('127.0.0.1', loud))
            for _ in range(20):
                if heard:
                    break
                time.sleep(0.1)
            if heard != ['self']:
                raise NotSealed('It could not be checked: this computer does not hear its own packets')
            mine = [p for p in sorted(places) if p and not p.startswith('127.')]
            job = {'places': [[p, port] for p in mine] + [list(x) for x in OUTSIDE], 'names': list(NAMES), 'udp': [[p, loud] for p in mine if p not in DESKTOP], 'word': word, 'probe': self.address}
            tried = 0
            self.own = {}
            for who, cid in [('the probe', self.probe), *self._ids().items()]:
                if who != 'the probe' and self.docker('inspect', '--format', '{{.State.Running}}', cid).stdout.strip() != 'true':
                    continue   # it ended by itself, so it reaches nothing
                before = self._in(cid, 'routes', timeout=60)['blocked']
                got = self._in(cid, 'tries', job, timeout=90)
                self.own[who] = self._in(cid, 'routes', timeout=60)['blocked'] - before   # the check's own tries are not the app's
                if got.get('unsure') or not got.get('sent'):
                    raise NotSealed(f'From {who} it could not be checked, because its tries did not go off as they should: ' + '; '.join(dict.fromkeys(got.get('unsure') or ['nothing was sent']))[:300])
                tried += 1
                time.sleep(0.4)
                if heard[1:]:
                    raise NotSealed(f'From {who} a packet that asks for no answer reached this computer ({", ".join(sorted(set(heard[1:])))}). Docker here has no ipvlan or macvlan network, and this '
                                    "computer takes packets from addresses it has no way back to. On Linux, net.ipv4.conf.all.rp_filter=1 and net.ipv4.conf.default.rp_filter=1 close that")
                if got.get('open') or got.get('names') or got.get('six') or got.get('gateway') is not False:
                    raise NotSealed(f'From {who} something outside the box could be reached: ' + ', '.join([str(x[0]) for x in got.get('open') or []] + [str(x[0]) for x in got.get('names') or []]
                                    + (['an IPv6 address'] if got.get('six') else []) + ([] if got.get('gateway') is False else ['a way out'])))
            self.checked = dict(containers=tried, places=len(job['places']), network=self.network)
        except (OSError, KeyError, IndexError) as e:
            raise NotSealed('It could not be checked: ' + str(e)[:200]) from e
        finally:
            over.set()
            s.close()
            u.close()

    def blocked(self):
        """{service: packets that had nowhere to go} so far."""
        out = {}
        for n, cid in self._ids().items():
            with contextlib.suppress(RuntimeError, KeyError):
                out[n] = self._in(cid, 'routes', timeout=60)['blocked']
        return out

    def _ready(self, up):
        """Wait until the app answers. web: {service:port: http or https}."""
        end, wanted, got = time.monotonic() + READY, [f'{n}:{p}' for n, p in self.facts['web']], {}
        while time.monotonic() < end:
            for a in wanted:
                for kind in ('http', 'https'):
                    if a in got:
                        break
                    x = self.send([{'steps': [{'to': a, 'path': '/'}]}], allow={a: kind})[0]['steps'][0]
                    body = x.get('body') or ''
                    if x.get('status') and not (kind == 'http' and x['status'] == 400 and re.search('(?i)https|tls|ssl', body)):
                        got[a] = kind
            if len(got) == len(wanted) or got and time.monotonic() > end - READY + 45:
                break
            if not any(x == 'true' for x in self.docker('inspect', '--format', '{{.State.Running}}', *self._ids().values()).stdout.split()):
                break
            time.sleep(2)
        if not got:
            logs = '\n'.join(f'{n}: ' + (r.stdout + r.stderr).strip()[-700:] for n, c in self._ids().items() for r in [self.docker('logs', '--tail', '15', c, ok=True)])
            raise RuntimeError('The copy did not start, or answers no web request. The end of its log:\n' + ((up.stderr or '')[-300:] + '\n' if up.returncode else '') + logs[-3000:])
        self.web = got

    def _free(self):
        if self.docker_dir is None:
            at = (dd._docker(['info', '--format', '{{.DockerRootDir}}']).stdout or '').strip()
            self.docker_dir = at if at and os.path.isdir(at) else str(self.root)
        with contextlib.suppress(OSError):
            if hasattr(os, 'statvfs'):
                v = os.statvfs(self.docker_dir)
                return v.f_bavail * v.f_frsize, v.f_ffree
            return shutil.disk_usage(self.docker_dir).free, 0
        return None

    def send(self, tries, allow=None):
        """Send rows of web requests from the probe: [{steps: [the request and its answer]}]."""
        self._go()
        if allow is None:
            self._look(self._ids())   # what Docker says, again before every row
        try:
            got = self._in(self.probe, 'send', {'allow': allow or self.web, 'tries': tries, 'beacon': allow is None}, timeout=300)
            self.lost = 0
        except Stopped:
            raise
        except RuntimeError as e:
            self._go()
            self.lost += 1
            if self.lost > 4:
                raise RuntimeError('The probe failed five times in a row: ' + str(e)[-300:]) from e
            return [{'steps': [{'error': 'the computer could not send this: ' + str(e)[-160:]} for _ in t['steps']]} for t in tries]
        self.log = got.get('log') or {}
        return got['tries']

    log, address, checked = {}, '', None

    def left(self):
        """Which tries to leave were stopped: {names: [[name, times]], blocked: how many connections had nowhere to go}."""
        own = {n.lower() for n in self.facts.get('services') or []} | {*NAMES, *DESKTOP, 'aihub-check'}
        names = [[k, v] for k, v in sorted((self.log.get('names') or {}).items()) if k not in own]
        now = self.blocked()
        return dict(names=names[:40], blocked=sum(max(0, v - self.own.get(k, 0)) for k, v in now.items()))

    def gone(self):
        """Throw it all away. [what is still there]"""
        self.over.set()
        left = remove(self.name)
        if not left:
            _unmark(_marks(self.hub), self.name)
        return left


def remove(name):
    """Everything Docker has under this box's name: its containers, volumes, network and the images built for it. Returns what would not go."""
    if not NAME.fullmatch(name):
        raise ValueError('Not a box: ' + name)
    d = lambda *a: dd._docker(list(a), timeout=180)
    lines = lambda *a: [x for x in (d(*a).stdout or '').split() if x]
    look = (lambda: lines('ps', '-aq', '--filter', f'label={LABEL}={name}'), lambda: lines('volume', 'ls', '-q', '--filter', 'label=com.docker.compose.project=' + name),
            lambda: lines('network', 'ls', '-q', '--filter', f'label={LABEL}={name}'), lambda: [x for x in lines('images', '--format', '{{.Repository}}:{{.Tag}}') if x.startswith(f'aihub-break-in/{name}-')])
    how = (('rm', '-f', '-v'), ('volume', 'rm', '-f'), ('network', 'rm'), ('image', 'rm', '-f'))
    for _ in range(3):
        for find, act in zip(look, how):
            have = find()
            if have:
                d(*act, *have)
        left = [w for w, find in zip(('containers', 'volumes', 'the network', 'images'), look) if find()]
        if not left:
            return []
        time.sleep(2)
    return left


def sweep(hub, now=None):
    """Remove boxes whose run is gone or whose time is over (the receiver asks now and then; costs nothing when there are none)."""
    now, done = now or time.time(), 0
    try:
        marks = [p for p in _marks(hub).iterdir() if NAME.fullmatch(p.name[:-5]) and p.name.endswith('.json')]
    except OSError:
        return 0
    for p in marks:
        try:
            m = {}
            m = hub.load(p)
            live = hub.pid_alive(int(m['pid'])) and now < float(m['until'])
        except (OSError, ValueError, KeyError, TypeError):
            live = False
        if not live and not remove(p.name[:-5]):
            with contextlib.suppress(OSError, ValueError, KeyError, TypeError, NameError):   # the copy of the files, where the run could not remove it itself
                at = Path(str(m['folder']))
                if at.name.startswith(TEMP) and at.parent.resolve() == Path(tempfile.gettempdir()).resolve() and not at.is_symlink():
                    shutil.rmtree(at, ignore_errors=True)
            _unmark(p.parent, p.name[:-5])
            done += 1
    return done
