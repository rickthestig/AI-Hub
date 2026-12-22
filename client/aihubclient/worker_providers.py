"""Providers from the hub's list for the OpenCode worker (client aihub-1.89.0, hub 1.216.0; docs/worker-providers.md).

The worker always knew four providers by itself (project_worker.py: DeepRelay, Vibe Bridge, and Codex and Claude Code on the account's
plan). Since hub 1.216.0 the hub keeps a list (Settings, Infrastructure, Model providers for Docker workers) and may hand board work an
OpenAI-compatible provider from it: the claim's environment then carries `providers`, each with an id, its base address, the NAME of
its key file and its models (the id OpenCode uses, the endpoint's own model id and the model's limits).

- The four built-in providers run exactly as before; nothing here is used for their models.
- A listed provider's key is a key file, by the hub's rule for worker keys (worker_opencode_config.py): the hub's sealed key file of that
  name, fetched only for board work this computer holds (opencode_key_fetch), else a secret of that name in this computer's own store
  that is allowed for the project and for OpenCode (aihub.py secrets set NAME). It is written into the attempt's private folder (mode 600)
  as the gateway's provider key and removed with the attempt; it is never logged, and its value is cut from everything that goes back.
- Everything the hub sends is checked again here (ids, the address, the model ids, the limits) before it reaches a container.
- It needs the stack files of hub 1.216.0 (compose.yaml, gateway.py and start.mjs that take a listed provider). With older files such
  a model is not offered and an attempt on it fails as a provider that is not set up here, so the fallback chain goes on.

An older hub sends no `providers` and has no worker_provider_models call: nothing changes."""
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

from . import secrets_local, worker_opencode_config

ID_RE = re.compile(r'[a-z][a-z0-9-]{0,23}')
MODEL_RE = re.compile(r'[a-z][a-z0-9-]{0,23}/[A-Za-z0-9][A-Za-z0-9._-]{0,99}')
UPSTREAM_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}')
RESERVED = ('deeprelay', 'vibe', 'mistral', 'codex', 'claude', 'opencode', 'gateway', 'receiver', 'embedded')
CONTEXT = (1000, 4_000_000, 128000)
OUTPUT = (256, 200_000, 8192)
MOST = 20          # providers and, per provider, MODELS_MOST models are read; the rest are ignored
MODELS_MOST = 30
# What the stack files of hub 1.216.0 hold (compose.yaml passes these to the gateway and the worker).
ENV_URL, ENV_LOCAL, ENV_UPSTREAM, ENV_CONTEXT, ENV_OUTPUT = ('AIHUB_WORKER_PROVIDER_URL', 'AIHUB_WORKER_PROVIDER_LOCAL', 'AIHUB_WORKER_UPSTREAM',
                                                             'AIHUB_WORKER_CONTEXT', 'AIHUB_WORKER_OUTPUT')
ENV_NAMES = (ENV_URL, ENV_LOCAL, ENV_UPSTREAM, ENV_CONTEXT, ENV_OUTPUT)
LIST_FOR = 300     # seconds the hub's answer to worker_provider_models is kept between readiness probes
_listed = {'at': 0.0, 'providers': []}


def address(value, allow_local=False):
    """A listed provider's base address, or None: https (http only with allow_local), a host name, no user name, password, query,
    fragment or white space."""
    if not isinstance(value, str) or not value or len(value) > 2000 or any(ch.isspace() for ch in value) or not value.isprintable():
        return None
    try:
        url = urlsplit(value)
        url.port
    except ValueError:
        return None
    if (url.scheme not in (('https', 'http') if allow_local else ('https',)) or not url.hostname or url.username is not None
            or url.password is not None or url.query or url.fragment or '@' in url.netloc):
        return None
    return value.rstrip('/')


def _limit(value, limits):
    low, high, default = limits
    return value if type(value) is int and low <= value <= high else default


def listed(task):
    """{model id: spec} for the providers the hub handed with this task: spec has provider, name, base_url, allow_local, key (the key
    file's name, '' for none), upstream, context and output. Anything malformed is left out."""
    sent = (task.get('environment') or {}).get('providers') if isinstance(task, dict) else None
    out = {}
    for p in sent[:MOST] if isinstance(sent, list) else []:
        if not isinstance(p, dict) or p.get('kind') != 'openai':
            continue
        pid, key, local = p.get('id'), p.get('key') or '', p.get('allow_local') is True
        base = address(p.get('base_url'), local)
        if (not isinstance(pid, str) or not ID_RE.fullmatch(pid) or pid in RESERVED or base is None
                or not isinstance(key, str) or (key and not secrets_local.NAME_RE.fullmatch(key))):
            continue
        for m in (p.get('models') or [])[:MODELS_MOST] if isinstance(p.get('models'), list) else []:
            mid, upstream = (m.get('id'), m.get('upstream')) if isinstance(m, dict) else (None, None)
            if (not isinstance(mid, str) or not MODEL_RE.fullmatch(mid) or mid.split('/')[0] != pid
                    or not isinstance(upstream, str) or not UPSTREAM_RE.fullmatch(upstream)):
                continue
            name = m.get('name') if isinstance(m.get('name'), str) and m.get('name').isprintable() else mid
            out[mid] = dict(provider=pid, name=name[:60] or mid, base_url=base, allow_local=local, key=key, upstream=upstream,
                            context=_limit(m.get('context'), CONTEXT), output=_limit(m.get('output'), OUTPUT))
    return out


def spec_for(task, model):
    """The listed provider's spec for this model id, or None (also for a model one of the four built-in providers runs)."""
    return listed(task).get(model) if isinstance(model, str) and '/' in model and model.split('/')[0] not in RESERVED else None


def stack_ready(root):
    """Whether this computer's OpenCode stack files take a listed provider (compose.yaml, gateway.py and start.mjs from hub 1.216.0)."""
    try:
        return (ENV_URL in (Path(root) / 'compose.yaml').read_text(encoding='utf-8')
                and 'PROVIDER_BASE_URL' in (Path(root) / 'gateway.py').read_text(encoding='utf-8')
                and 'UPSTREAM_MODEL' in (Path(root) / 'start.mjs').read_text(encoding='utf-8'))
    except OSError:
        return False


def key_file(hub, task, spec, private):
    """(the file the gateway reads the provider's key from, [the key's value]) for one attempt on a listed provider. The hub's key file
    of that name when it holds one for this board work, else this computer's own secret of that name; RuntimeError when neither has it.
    A provider that needs no key gets a placeholder, as the gateway wants something to send."""
    name, value = spec['key'], ''
    if name:
        handoff = task.get('id')
        if isinstance(handoff, str) and handoff:
            try:
                got = hub.api('opencode_key_fetch', handoff_id=handoff, names=[name])
                entry = (got.get('keys') or {}).get(name) if isinstance(got, dict) else None
                if isinstance(entry, dict) and isinstance(entry.get('value'), str):
                    value = entry['value'].strip()
            except Exception:   # not on the hub, an older hub, or this computer gets no hub key files: its own store is next
                value = ''
        if not value:
            project = task.get('project') if isinstance(task.get('project'), str) else ''
            value = (worker_opencode_config._local(hub, name, project) or '').strip()
        if not value or any(ch.isspace() for ch in value):
            raise RuntimeError(f'The key file {name} is not on the hub or on this computer (aihub.py secrets set {name}), or it is not one line.')
    path = Path(private) / 'provider-key'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(value or 'none')
    return path, ([value] if value else [])


def compose_env(spec):
    """What compose.yaml passes on for an attempt on a listed provider."""
    return {ENV_URL: spec['base_url'], ENV_LOCAL: '1' if spec['allow_local'] else '', ENV_UPSTREAM: spec['upstream'],
            ENV_CONTEXT: str(spec['context']), ENV_OUTPUT: str(spec['output'])}


def ready_models(hub, root, now=None):
    """For the worker report: the listed models this computer can run now. It asks the hub which providers are listed (kept LIST_FOR
    seconds), and offers a provider's models when the stack files take one and its key is the hub's to give this computer, in this
    computer's own store, or not needed. [] on an older hub or with older stack files."""
    now = now or time.monotonic
    if not stack_ready(root):
        return []
    if not _listed['at'] or now() - _listed['at'] >= LIST_FOR:
        try:
            got = hub.api('worker_provider_models')
        except Exception:   # an older hub
            got = None
        _listed['at'] = now()
        _listed['providers'] = got.get('providers') if isinstance(got, dict) and isinstance(got.get('providers'), list) else []
    try:
        local = set((secrets_local.load(hub).get('names') or {}))
    except Exception:
        local = set()
    out = []
    for p in _listed['providers'][:MOST]:
        if not isinstance(p, dict) or not isinstance(p.get('id'), str) or not ID_RE.fullmatch(p['id']) or p['id'] in RESERVED:
            continue
        key = p.get('key') or ''
        if key and p.get('on_hub') is not True and key not in local:
            continue
        for m in (p.get('models') or [])[:MODELS_MOST] if isinstance(p.get('models'), list) else []:
            if isinstance(m, str) and MODEL_RE.fullmatch(m) and m.split('/')[0] == p['id'] and m not in out:
                out.append(m)
    return out
