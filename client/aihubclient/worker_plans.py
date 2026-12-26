"""Codex and Claude Code in the OpenCode worker, signed in with the account's own plan (client aihub-1.67.0, hub 1.137.0;
docs/plan-signins.md).

The worker image (deploy/opencode/Dockerfile, aihub.worker.plans label) also holds the Codex CLI and Claude Code. A board task whose model is
codex/... or claude/... runs one of them in the same locked-down container instead of OpenCode:

  codex/default, codex/<model>    Codex CLI, signed in with a ChatGPT plan: the hub key file CODEX_AUTH_JSON holds the auth.json that
                                  `codex login` leaves in ~/.codex. Fallback: OPENAI_API_KEY.
  claude/sonnet, claude/opus      Claude Code, signed in with a Claude plan: CLAUDE_CODE_OAUTH_TOKEN, from `claude setup-token`.
                                  Fallback: ANTHROPIC_API_KEY.

The sign-in comes from the hub (the account's key files, the same versioned and sealed store as the OpenCode key files), else from this
computer's own secret store (aihub.py secrets set NAME, allowed for the project). It is written into the attempt's private folder, mounted at
/task/plan-home, and removed with the attempt. Codex renews its sign-in while it works and the old one then stops working, so only one
board task at a time may use a ChatGPT sign-in (the hub holds it for the task; a local one takes a lock on this computer), and the renewed
auth.json goes back where it came from: the hub saves it as the next version, or this computer's store keeps it.

The gateway holds no provider key for these runs: it only lets the worker reach the engine's own sites (and the project's allow list). The
model in the worker can read the sign-in it was given; it never goes back to the hub in an answer, a report or a patch."""
import contextlib
import json
import os
from pathlib import Path
import re
import time

from . import secrets_local

PLAN_MODELS = ('codex/default', 'claude/sonnet', 'claude/opus')
ENGINES = {
    'codex': dict(plan='CODEX_AUTH_JSON', api='OPENAI_API_KEY', renews=True, name='Codex',
                  hosts=('chatgpt.com', 'auth.openai.com', 'api.openai.com')),
    'claude': dict(plan='CLAUDE_CODE_OAUTH_TOKEN', api='ANTHROPIC_API_KEY', renews=False, name='Claude Code',
                   hosts=('api.anthropic.com',)),
}
WAIT = 600          # how long a task waits for another task's Codex sign-in before it gives up
POLL = 15
IDLE = 600          # gateway tunnel idle seconds for these runs (an answer can stream for minutes)
LABEL = 'aihub.worker.plans'


class SignInEnded(RuntimeError):
    """The hub's key file for a plan is there, but its service said that it is over (aihub-1.102.0)."""


def engine_of(model):
    """'codex' or 'claude' for a plan model id, else None."""
    engine, sep, name = str(model or '').partition('/')
    return engine if sep and name and engine in ENGINES else None


def is_plan(model):
    return engine_of(model) is not None


def image_engines(cli, dev, image='aihub-opencode:2.2.6'):
    """The engines the local worker image holds (its aihub.worker.plans label), [] for an older image."""
    try:
        text = dev.docker(cli, 'image', 'inspect', '--format', '{{index .Config.Labels "' + LABEL + '"}}', image)
    except (RuntimeError, OSError):
        return []
    return [e for e in text.strip().split(',') if e in ENGINES]


def stack_ready(root):
    """Whether this computer's stack files run these engines (compose.yaml, gateway.py and start.mjs from hub 1.137.0)."""
    try:
        root = Path(root)
        return ('PLAN_HOME_DIR' in (root / 'compose.yaml').read_text(encoding='utf-8')
                and 'serve_plan' in (root / 'gateway.py').read_text(encoding='utf-8')
                and 'PLAN_MODELS' in (root / 'start.mjs').read_text(encoding='utf-8'))
    except OSError:
        return False


def secrets_of(name, value):
    """The strings to cut from what the run sends back: the value, and for an auth.json each token in it."""
    out = [value] if value else []
    if name == ENGINES['codex']['plan']:
        with contextlib.suppress(ValueError, TypeError, AttributeError):
            data = json.loads(value)
            for k, v in list((data.get('tokens') or {}).items()) + [('OPENAI_API_KEY', data.get('OPENAI_API_KEY'))]:
                if isinstance(v, str) and len(v) >= 16:
                    out.append(v)
    return out


def _local_entry(hub, name, project):
    try:
        entry = (secrets_local.load(hub).get('names') or {}).get(name)
    except Exception:
        return None
    if not isinstance(entry, dict) or not secrets_local.allowed(entry, project, 'opencode'):
        return None
    return entry


def _local_value(hub, name, entry):
    if entry.get('source') == 'file':   # an auth.json is many lines; value_of reads only the first
        try:
            text = Path(entry.get('ref') or '').expanduser().read_text(encoding='utf-8').strip()
        except OSError:
            return None
        return text or None
    try:
        return secrets_local.value_of(hub, name, entry)
    except Exception:
        return None


@contextlib.contextmanager
def _local_lock(hub, name):
    """One board task at a time on this computer for a local renewing sign-in."""
    try:
        import fcntl
    except ImportError:   # Windows: no lock; the hub's copy is the one meant for board work
        yield
        return
    config = getattr(hub, 'CONFIG', None)
    folder = Path(config).parent if isinstance(config, (str, Path)) else Path.home() / '.aihub'
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ('.plan-' + name.lower() + '.lock'), 'a') as f:
        end = time.monotonic() + WAIT
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > end:
                    raise RuntimeError('Another board task on this computer is using the local ' + name + ' sign-in.') from None
                time.sleep(POLL)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _fetch(hub, task, engine, check):
    """(source, name, value, version) from the hub, waiting while another task holds a Codex sign-in; None when the hub has neither."""
    handoff = task.get('id')
    end = time.monotonic() + WAIT
    while True:
        try:
            got = hub.api('plan_signin_fetch', handoff_id=handoff, engine=engine)
        except Exception as e:   # an older hub: this computer's own store only
            if 'plan_signin_fetch' not in str(e) and 'Unknown' not in str(e):
                getattr(hub, 'log', print)('Plan sign-in not fetched for ' + str(handoff) + ': ' + str(e)[:200])
            return None
        if not isinstance(got, dict):
            return None
        if got.get('busy'):
            if time.monotonic() > end:
                raise RuntimeError(ENGINES[engine]['name'] + '\'s ChatGPT sign-in is in use by another board task; this one will be tried '
                                   'again later. One task at a time can use it, because Codex renews it while it works.')
            check()
            time.sleep(POLL)
            continue
        if isinstance(got.get('value'), str) and got['value']:
            return 'hub', got.get('name'), got['value'], got.get('version')
        return ('ended', got.get('name'), '', got.get('version')) if got.get('ended') is True else None   # aihub-1.102.0


# aihub-1.102.0 (hub 1.323.0): what each program prints when its sign-in is over and only a person can make a new one. Nothing that may pass by itself (a limit,
# a refusal without a reason, a service that is down) is in here.
ENDED = {
    'codex': re.compile(r'refresh token (?:was|has been|is|has) (?:already )?(?:revoked|expired|used|invalidated)|because you have since logged out|refresh_token_(?:reused|expired|invalidated)', re.I),
    'claude': re.compile(r'oauth (?:access )?token (?:was |is |has )?(?:been )?(?:revoked|expired)|invalid bearer token', re.I),
}


_over = set()   # said by this very process: the review of the same task does not ask again


def ended_here(hub, task):
    """The engines whose sign-in is over, as the hub said with this task, and for which this computer keeps none of its own."""
    said = (task.get('environment') or {}).get('plan_ended')
    said = (said if isinstance(said, list) else []) + sorted(_over)
    project = task.get('project') if isinstance(task.get('project'), str) else ''
    return {e for e in said if e in ENGINES and not _local_entry(hub, ENGINES[e]['plan'], project)}


def tell_ended(hub, task, plan, error, answer):
    """After a failed run: tell the hub that the sign-in it gave is over, when the last lines the program printed say so. True when the hub took it: no worker gets
    that version again. A sign-in of this computer's own, an API key and an older hub: False."""
    if getattr(plan, 'source', '') != 'hub' or plan.kind != 'plan' or type(plan.version) is not int:
        return False
    last = [x for text in (error, answer) for x in [x for x in str(text or '').splitlines() if x.strip()][-6:]]
    if not any(ENDED[plan.engine].search(x[:2000]) for x in last):
        return False
    try:
        ended = hub.api('plan_signin_failed', handoff_id=task.get('id'), engine=plan.engine, version=plan.version).get('ended') is True
    except Exception as e:
        getattr(hub, 'log', print)(f"{ENGINES[plan.engine]['name']}'s sign-in is over, and the hub could not be told: {str(e)[:200]}")
        return False
    if ended:
        _over.add(plan.engine)
    return ended


def _write(path, text, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(text)


def prepare(hub, task, private, stack, check=lambda: None):
    """Write this attempt's sign-in into private/plan-home and register its return on stack. Returns a namespace: engine, home, name,
    kind ('plan' or 'api_key'), values (to cut from what comes back), hosts (the engine's own sites)."""
    import types
    engine = engine_of(task.get('model'))
    spec = ENGINES[engine]
    project = task.get('project') if isinstance(task.get('project'), str) else ''
    got = _fetch(hub, task, engine, check)
    entry, over = None, got if got and got[0] == 'ended' else None
    if over:
        got = None
    if got is None:
        for name in (spec['plan'],) if over else (spec['plan'], spec['api']):   # an API key costs money apart from the plan: never in place of a plan that ended
            entry = _local_entry(hub, name, project)
            if entry:
                if name == spec['plan'] and spec['renews']:
                    stack.enter_context(_local_lock(hub, name))
                value = _local_value(hub, name, entry)
                if value:
                    got = ('local', name, value, None)
                    break
            entry = None
    if got is None and over:   # the hub's key file is there, but its service turned it away
        raise SignInEnded(f"{spec['name']}'s sign-in for the workers has ended. Sign in again in Settings, Infrastructure, OpenCode for board workers.")
    if got is None:
        raise RuntimeError(f"No sign-in for {spec['name']}: add the key file {spec['plan']} (your plan's sign-in, docs/plan-signins.md) or "
                           f"{spec['api']} in Settings, Infrastructure, OpenCode for board workers, or on this computer with "
                           f"aihub.py secrets set {spec['plan']} --project {project or 'ID'}.")
    source, name, value, version = got
    kind = 'plan' if name == spec['plan'] else 'api_key'
    home = Path(private) / 'plan-home'
    home.mkdir(mode=0o700)
    if engine == 'codex' and kind == 'plan':
        data = json.loads(value)
        if not isinstance(data, dict) or not isinstance((data.get('tokens') or {}).get('refresh_token'), str):
            raise RuntimeError(name + ' is not the auth.json of a ChatGPT sign-in (run codex login again and add the new one).')
        _write(home / 'auth.json', value)
    elif engine == 'codex':
        _write(home / '.api-key', value)
    elif kind == 'plan':
        _write(home / '.oauth-token', value)
    else:
        _write(home / '.api-key', value)
    if engine == 'codex':
        _write(home / 'config.toml', 'cli_auth_credentials_store = "file"\ncheck_for_update_on_startup = false\n')
    log = getattr(hub, 'log', print)
    log(f"{spec['name']} signs in with {name}" + (f' version {version}' if version else '') + f" ({'the hub' if source == 'hub' else 'this computer'}) "
        f"for {task.get('id', '')}")
    if engine == 'codex' and kind == 'plan':
        stack.callback(_give_back, hub, task, source, name, value, home / 'auth.json', entry)
    return types.SimpleNamespace(engine=engine, home=home, name=name, kind=kind, values=secrets_of(name, value), hosts=spec['hosts'], source=source, version=version)


def _renewed(before, path):
    """The auth.json Codex left when it differs from the one it was given (as JSON), else ''."""
    try:
        after = path.read_text(encoding='utf-8')
        if json.loads(after) == json.loads(before):
            return ''
        data = json.loads(after)
        if not isinstance(data, dict) or not isinstance((data.get('tokens') or {}).get('refresh_token'), str):
            return ''
        return after
    except (OSError, ValueError):
        return ''


def _give_back(hub, task, source, name, before, path, entry):
    """At the end of the attempt: send a renewed auth.json back where it came from, and end the hub's hold."""
    log = getattr(hub, 'log', print)
    renewed = _renewed(before, path)
    try:
        if source == 'hub':
            got = hub.api('plan_signin_return', handoff_id=task.get('id'), engine='codex', value=renewed)
            if renewed:
                log(f"Codex renewed its ChatGPT sign-in; the hub keeps it as {name} version {(got or {}).get('saved')}")
        elif renewed and entry:
            src = entry.get('source')
            if src in ('keyring', 'stored'):
                secrets_local.set_secret(hub, name, renewed, source=src, projects=entry.get('projects') or (),
                                         all_projects=entry.get('projects') == ['*'], agents=entry.get('agents') or ())
                log('Codex renewed its ChatGPT sign-in; kept in this computer\'s store as ' + name)
            elif src == 'file':
                target = Path(entry.get('ref') or '').expanduser()
                tmp = target.with_name(target.name + '.aihub-new')
                tmp.write_text(renewed, encoding='utf-8')
                with contextlib.suppress(OSError):
                    os.chmod(tmp, 0o600)
                os.replace(tmp, target)
                log('Codex renewed its ChatGPT sign-in; written back to ' + str(target))
            else:
                log('Codex renewed its ChatGPT sign-in, but ' + name + ' comes from ' + str(src) + ' here, which cannot be written back: '
                    'run codex login again before the next task, or keep the sign-in on the hub (docs/plan-signins.md).')
    except Exception as e:   # the work is done; a sign-in that could not go back is said, not raised
        log('Codex\'s renewed sign-in could not be kept (' + str(e)[:200] + '): run codex login again and add the new auth.json as ' + name
            + ' (docs/plan-signins.md).')


def command(w):
    """The shell command the worker container runs ("$1" is the task prompt), and its extra argument. w.think (aihub-1.98.0, effort.py): what the agent is
    told about how hard to think, words of a fixed table only."""
    think = ''.join(' ' + x for x in getattr(w, 'think', None) or ())
    if w.plan.engine == 'codex':
        model = w.model.split('/', 1)[1]
        pick = '' if model == 'default' else ' --model "$2"'
        return ('cd /task/source && export CODEX_HOME=/task/plan-home; '
                '[ -f /task/plan-home/.api-key ] && export CODEX_API_KEY="$(cat /task/plan-home/.api-key)"; '
                'exec codex exec --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox' + pick + think + ' "$1"'), model
    tier = w.model.split('/', 1)[1]
    # aihub-1.102.0: when somebody may watch (w.stream), its events instead of only its answer, if the image's Claude Code has them (agent_stream.py reads both)
    show, form = '', ' --output-format text'
    if getattr(w, 'stream', None) is True:
        show = 'f="--output-format text"; case "$(claude --help 2>/dev/null)" in *stream-json*) f="--output-format stream-json --verbose";; esac; '
        form = ' $f'
    # aihub-1.97.0: when the run is counted (run_cost.py), or looked after (circles.py, aihub-1.98.0), its transcripts go to the sign-in folder, which this
    # computer can read
    keep = 'export CLAUDE_CONFIG_DIR=/task/plan-home/claude; ' if getattr(w, 'task', None) and (w.task.get('count') is True or w.task.get('circles') in ('ask', 'tell')) else ''
    return ('cd /task/source && ' + keep + 'if [ -f /task/plan-home/.oauth-token ]; then export CLAUDE_CODE_OAUTH_TOKEN="$(cat /task/plan-home/.oauth-token)"; '
            'else export ANTHROPIC_API_KEY="$(cat /task/plan-home/.api-key)"; fi; '
            + show + 'exec claude -p "$1" --model "$2"' + think + (' --setting-sources user' if getattr(w, 'contained', False) else '') +   # aihub-1.100.0: contained.py
            ' --dangerously-skip-permissions' + form), tier
