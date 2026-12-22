"""The OpenCode config and key files for one board attempt (client aihub-1.64.0, hub 1.131.0; docs/opencode-config.md).

The hub keeps the OpenCode config the hub account's OpenCode workers use (Settings, Infrastructure, OpenCode for board workers), and key
files the config reads as {file:/run/aihub-keys/NAME}. For board work this computer holds, the hub gives the config in use (the project's
own, else the hub's) and the key files it names; a name the hub does not hold is taken from this computer's own secret store
(aihub.py secrets set NAME) when that secret is allowed for the project and for OpenCode. Both go in the attempt's private folder, which
is removed with the attempt, and are mounted read-only into the OpenCode container only (compose.yaml OPENCODE_USER_DIR, KEYS_DIR).
The model in the worker can read the key files it was given: that is what they are for. Their values never go back to the hub: they are
cut from the answer and the report, and a patch holding one is withheld.

Nothing changes on an older hub (the call is refused), when no config is in use, or with a compose.yaml from before hub 1.131.0 (the
run goes on without the config and says so in the client log)."""
import json
import os
from pathlib import Path

from . import secrets_local

KEY_DIR = '/run/aihub-keys'


def stack_ready(root):
    """Whether this computer's OpenCode stack files take a user config (compose.yaml and start.mjs from hub 1.131.0)."""
    try:
        return ('OPENCODE_USER_DIR' in (Path(root) / 'compose.yaml').read_text(encoding='utf-8')
                and 'opencode-user.json' in (Path(root) / 'start.mjs').read_text(encoding='utf-8'))
    except OSError:
        return False


def _local(hub, name, project):
    """A key file from this computer's own secret store, when it lets this project's OpenCode runs use it; else None."""
    try:
        entry = (secrets_local.load(hub).get('names') or {}).get(name)
        if not isinstance(entry, dict) or not secrets_local.allowed(entry, project, 'opencode'):
            return None
        return secrets_local.value_of(hub, name, entry)
    except Exception:   # a broken local store must not stop board work that may not need the key
        return None


def prepare(hub, task, root, private):
    """(the config folder, the key folder, the key values) for this attempt, or (None, None, []) when there is none to give."""
    log = getattr(hub, 'log', lambda text: None)
    handoff = task.get('id')
    if not isinstance(handoff, str) or not handoff:
        return None, None, []
    try:
        got = hub.api('opencode_worker_config', handoff_id=handoff)
    except Exception as e:   # an older hub, or not board work: the run goes on as before
        if 'opencode_worker_config' not in str(e) and 'Unknown' not in str(e):
            log('OpenCode config not fetched for '+handoff+': '+str(e)[:200])
        return None, None, []
    if not isinstance(got, dict):
        return None, None, []
    text = got.get('config')
    if got.get('problems'):
        log('The hub\'s OpenCode config was not used: '+'; '.join(got['problems'])[:300])
    if not isinstance(text, str) or not text:
        return None, None, []
    if not stack_ready(root):
        log('The hub has an OpenCode config for board workers, but this computer\'s OpenCode stack files are older: '
                'copy deploy/opencode from the hub (hub 1.131.0) to use it. Running without it.')
        return None, None, []
    json.loads(text)   # the hub checked it; a broken answer stops here, not in the container
    project = task.get('project') if isinstance(task.get('project'), str) else ''
    names = [k['name'] for k in got.get('keys') or [] if isinstance(k, dict) and isinstance(k.get('name'), str)
             and secrets_local.NAME_RE.fullmatch(k['name'])]
    values, missing = {}, []
    held = [n for n in names if any(k.get('name') == n and k.get('on_hub') for k in got['keys'])]
    if held:
        fetched = hub.api('opencode_key_fetch', handoff_id=handoff, names=held)
        for n, k in (fetched.get('keys') or {}).items():
            if n in held and isinstance(k, dict) and isinstance(k.get('value'), str):
                values[n] = k['value']
    for n in names:
        if n not in values:
            v = _local(hub, n, project)
            if v:
                values[n] = v
            else:
                missing.append(n)
    keys = Path(private) / 'keys'
    keys.mkdir(mode=0o700)
    for n, v in values.items():
        p = keys / n
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(v)
    cfg = Path(private) / 'user-config'
    cfg.mkdir(mode=0o700)
    fd = os.open(cfg / 'opencode-user.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(text)
    log(f"OpenCode config version {got.get('version')} ({got.get('source')}) for {handoff}: {len(values)} key "
            f"{'file' if len(values) == 1 else 'files'}" + (' (missing: '+', '.join(missing)+')' if missing else ''))
    return cfg, keys, [v for v in values.values() if v]


def hide(text, values):
    """text with every key value cut out."""
    return secrets_local.scrub(text, list(values)) if text and values else text


def leaked(text, values):
    """Whether text holds a key value (a patch with one is withheld)."""
    return bool(text) and any(v and len(v) >= 4 and v in text for v in values)
