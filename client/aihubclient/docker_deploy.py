"""Deploy a project into a Docker Compose stack on this computer (client aihub-1.78.0, hub 1.153.0; docs/deploy-targets.md).

Off on every computer until its owner turns it on here, on this computer: `aihub.py deploys docker on` writes "deploys": {"docker": true}
into agent.json. The hub can never turn it on. While it is off, this computer only tells the hub that Docker is installed (so Settings can
say how to allow it), lists no stack, and refuses every deploy task.

While it is on:
- At check-in the receiver asks the hub whether to look (deploy_found_report with no report; the hub says yes every 30 minutes or when an
  owner pressed Rescan) and then sends the Compose stacks here: each stack's name and status, and each service's name and the project that
  deployed it here (the io.aihub.project label), never an environment value, a file or a volume.
- An owner picks a candidate in Settings (Tasks and board, Deploy targets) or in the board's Add box: a new stack for the project, or an
  existing stack to join. The hub then sends a deploy_setup task. This computer makes a folder for the project (agent.json
  "deploys": {"docker_dir": ...}, default ~/aihub-deploys), enrolls it, pulls it, checks its compose file and writes the project's agent.json
  entry with "docker_stack". The setup starts nothing.
- Each later sync of the project (after the owner approved a board deploy, or Deploy now in Settings) pulls the revision, checks the compose
  file again and runs `docker compose up -d --build --wait` for the project's own services only. When that fails it puts back the images the
  services ran before. The revision that went live is kept in .aihub/docker-deployed.
- aihub-1.79.0 (hub 1.153.2), so a deploy leaves the project ready to use: the project's files are made readable to the images it builds
  (the hub pulls them readable only by their owner, and Dockerfile COPY keeps that, so a non-root user in the image could not read them);
  the project's own containers left in another stack (an earlier target) are stopped before the start and removed once it is healthy, or
  started again when it fails (their volumes stay, and the output names them); services labelled io.aihub.check=true (in the profile
  aihub-check, so `up` never starts them) run once after the start, and the deploy fails when one exits non-zero; when the start or a check
  fails, the output ends with the services' last log lines.

- aihub-1.82.0 (hub 1.165.0): release safeguards. After a deploy goes live, the images each service runs are kept for that revision in
  .aihub/docker-history.json (the last five revisions). A deploy_observe task watches the stack for the minutes it names and answers with an
  "Unhealthy: SERVICE STATE" line for each service that stays unhealthy or stops. A deploy_rollback task named rREVISION puts back the
  images that revision ran, with the project's current compose file, and checks the result as a failed start's recovery does. The hub
  decides whether to roll back: only to a revision it knows is compatible, otherwise it pauses for the owner.

- aihub-1.81.0 (hub 1.163.0): previews. A deploy_setup named "preview" sets up a preview project (a board task's candidate, made by the
  hub) in a stack of its own. Its deploys rewrite the compose file so every published port is bound to 127.0.0.1 on a port Docker picks
  (nothing reachable from outside this computer) and set AIHUB_PREVIEW=1 and AIHUB_SYNTHETIC_DATA=1 in each service; the answer names the
  local addresses ("Preview at http://127.0.0.1:PORT"). A deploy_teardown takes a preview's stack down with its volumes and removes its
  folder and agent.json entry; it refuses anything that is not a preview.

What the check refuses, before anything starts: privileged containers, the host's network, process, IPC or user namespace, added
capabilities, devices, an unconfined security profile, and any file the stack would read from outside the project's folder (bind mounts,
the Docker socket, build contexts, env files, secrets, configs and volume devices). aihub-1.105.0: Compose reads a checked copy of
the compose file (compose_source.py), so include, extends, env_file and label_file cannot bring in a file of this computer either. Joining refuses a service name that another project's
service already uses in that stack. Ports, images and everything else in the compose file are the project's own choice, as written in it.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import compose_source

STACK_RE = re.compile(r'[a-z0-9][a-z0-9_-]{0,62}')
SERVICE_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,62}')
COMPOSE_NAMES = ('deploy/compose.yaml', 'deploy/compose.yml', 'deploy/docker-compose.yaml', 'deploy/docker-compose.yml',
                 'compose.yaml', 'compose.yml', 'docker-compose.yaml', 'docker-compose.yml')
LABEL = 'io.aihub.project'
CHECK_LABEL, CHECK_PROFILE = 'io.aihub.check', 'aihub-check'   # aihub-1.79.0: readiness checks run once after a start
CHECK_TIMEOUT = 600
LOG_LINES = 60
MAX_STACKS, MAX_SERVICES = 40, 30
UP_TIMEOUT = 1800
WAIT_SECONDS = 300
ASK_EVERY = 540   # the receiver checks in every 10 minutes; never ask the hub more often than this
_ASKED = [0.0]
SERVICE_FORMAT = '{{.Label "com.docker.compose.service"}}\t{{.Label "' + LABEL + '"}}'


def allowed(conf):
    return isinstance(conf, dict) and isinstance(conf.get('deploys'), dict) and conf['deploys'].get('docker') is True


def stack_name(project_id):
    """The stack a project gets when it has one of its own: its id in lower case, other characters as '-'."""
    name = re.sub(r'[^a-z0-9_-]', '-', str(project_id).lower()).strip('-_')[:63]
    return name or 'aihub'


def compose_file(root):
    """The project's compose file: deploy/compose.yaml first, then the usual names at the top. None when there is none."""
    for name in COMPOSE_NAMES:
        p = Path(root) / name
        if p.is_file():
            return p
    return None


def _docker(args, timeout=60, env=None, cwd=None):
    exe = shutil.which('docker')
    if not exe:
        return subprocess.CompletedProcess(['docker', *args], 127, '', 'docker is not installed on this computer')
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env,
                              cwd=str(cwd) if cwd else None)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(['docker', *args], 124, '', f'timed out after {timeout}s')
    except (OSError, ValueError) as e:
        return subprocess.CompletedProcess(['docker', *args], 126, '', str(e))


# ---- the check ------------------------------------------------------------------------------------------------------------------------

def _inside(path, root):
    """True when `path` (absolute, as compose resolved it) is the project's folder or inside it. '..' and links are resolved first."""
    try:
        p = Path(os.path.realpath(str(path)))
        r = Path(os.path.realpath(str(root)))
    except (OSError, ValueError):
        return False
    return p == r or r in p.parents


def _bad_sock(path):
    return Path(str(path)).name in ('docker.sock', 'podman.sock', 'containerd.sock')


def problems(cfg, root):
    """What makes this compose configuration (`docker compose config --format json`) unsafe to run here. An empty list means it may run."""
    out = []
    if not isinstance(cfg, dict) or not isinstance(cfg.get('services'), dict):
        return ['the compose file has no services']
    for name, s in cfg['services'].items():
        if not isinstance(s, dict):
            out.append(f'{name}: not a service'); continue
        if s.get('privileged'):
            out.append(f'{name}: privileged containers are refused')
        net = str(s.get('network_mode') or '')
        if net == 'host' or net.startswith('container:'):
            out.append(f'{name}: network_mode {net} is refused')
        for key in ('pid', 'ipc', 'userns_mode', 'uts', 'cgroup'):
            v = str(s.get(key) or '')
            if v == 'host' or v.startswith('container:'):
                out.append(f'{name}: {key} {v} is refused')
        if s.get('cap_add'):
            out.append(f"{name}: cap_add is refused ({', '.join(map(str, s['cap_add']))[:80]})")
        if s.get('devices') or s.get('device_cgroup_rules') or s.get('gpus'):
            out.append(f'{name}: devices are refused')
        for opt in s.get('security_opt') or []:
            o = str(opt).replace('=', ':')
            if 'unconfined' in o or o.startswith('label:disable') or o.startswith('label:type:spc'):
                out.append(f'{name}: security_opt {opt} is refused')
        for v in s.get('volumes') or []:
            if isinstance(v, str):
                src = v.split(':', 1)[0]
                kind = 'bind' if src.startswith(('/', '.', '~')) else 'volume'
                v = {'type': kind, 'source': src}
            if not isinstance(v, dict):
                continue
            src = v.get('source') or ''
            if v.get('type') == 'bind':
                if _bad_sock(src) or _bad_sock(v.get('target') or ''):
                    out.append(f'{name}: the Docker socket is refused')
                elif not _inside(src, root):
                    out.append(f'{name}: bind mount from outside the project folder is refused ({src})')
            elif v.get('type') not in (None, 'volume', 'tmpfs'):
                out.append(f"{name}: volume type {v.get('type')} is refused")
        if s.get('use_api_socket'):
            out.append(f'{name}: the Docker socket is refused (use_api_socket)')
        if s.get('provider'):
            out.append(f'{name}: provider is refused (it runs a program of this computer)')
        for v in s.get('volumes_from') or []:
            if str(v).startswith('container:'):
                out.append(f'{name}: volumes of a container outside the project are refused (volumes_from {v})')
        b = s.get('build')
        if isinstance(b, str):
            b = {'context': b}
        if isinstance(b, dict):
            ctx = str(b.get('context') or '')
            if '://' in ctx or ctx.startswith('git@'):
                out.append(f'{name}: a build context from the network is refused')
            elif not _inside(ctx, root):
                out.append(f'{name}: build context outside the project folder is refused ({ctx})')
            for extra in (b.get('additional_contexts') or {}).values():
                extra = str(extra)
                if extra.startswith('docker-image://'):
                    continue
                if '://' in extra or not _inside(extra, root):
                    out.append(f'{name}: additional build context outside the project folder is refused')
            df = b.get('dockerfile')
            if df and '://' not in ctx and not _inside(os.path.join(ctx, str(df)), root):
                out.append(f'{name}: Dockerfile outside the project folder is refused')
            if b.get('privileged') or b.get('network') == 'host' or b.get('entitlements'):
                out.append(f'{name}: privileged or host-network builds are refused')
            for key in b.get('ssh') or []:   # "ID=PATH", or an ID alone for this computer's own agent, which opens no file
                path = str(key).partition('=')[2]
                if path and not _inside(os.path.join(root, path), root):
                    out.append(f'{name}: an SSH key from outside the project folder is refused')
    for vname, vol in (cfg.get('volumes') or {}).items():
        if not isinstance(vol, dict):
            continue
        dev = (vol.get('driver_opts') or {}).get('device')
        if dev and not _inside(dev, root):
            out.append(f'volume {vname}: device outside the project folder is refused ({dev})')
    for kind in ('secrets', 'configs'):
        for sname, item in (cfg.get(kind) or {}).items():
            if isinstance(item, dict) and item.get('file') and not _inside(item['file'], root):
                out.append(f"{kind[:-1]} {sname}: file outside the project folder is refused ({item['file']})")
    return out


def problems_raw(raw, root):
    """Env files outside the project folder, from `config --no-interpolate`, which keeps them as paths instead of reading them in."""
    out = []
    for name, s in ((raw or {}).get('services') or {}).items():
        files = (s or {}).get('env_file') or []
        if isinstance(files, (str, dict)):
            files = [files]
        for f in files:
            path = f.get('path') if isinstance(f, dict) else f
            if path and not _inside(path, root):
                out.append(f'{name}: env_file outside the project folder is refused ({path})')
    return out


def clashes(ours, running, project):
    """Service names in `ours` that a stack already runs for another project (or for none): [(service, project label), ...]."""
    taken = {svc: label for svc, label in running if svc}
    return [s for s in ours if s in taken and taken[s] != project]


# ---- looking --------------------------------------------------------------------------------------------------------------------------

def _services(stack):
    r = _docker(['ps', '-a', '--filter', 'label=com.docker.compose.project=' + stack, '--format', SERVICE_FORMAT])
    seen, out = set(), []
    for line in (r.stdout or '').splitlines() if r.returncode == 0 else []:
        name, _, project = line.partition('\t')
        name, project = name.strip(), project.strip()
        if not name or name in seen or not SERVICE_RE.fullmatch(name):
            continue
        seen.add(name)
        out.append(dict(name=name, project=project[:64]))
        if len(out) >= MAX_SERVICES:
            break
    return out


def look(conf):
    """dict(docker, allowed, stacks): whether Docker is here, whether this computer allows deploys, and (only then) its Compose stacks."""
    ok = allowed(conf)
    if not shutil.which('docker'):
        return dict(docker=False, allowed=ok, stacks=[])
    if not ok:
        return dict(docker=True, allowed=False, stacks=[])
    r = _docker(['compose', 'ls', '-a', '--format', 'json'])
    try:
        listed = json.loads(r.stdout or '[]') if r.returncode == 0 else []
    except ValueError:
        listed = []
    stacks = []
    for item in listed if isinstance(listed, list) else []:
        name = str((item or {}).get('Name') or '')
        if not STACK_RE.fullmatch(name):
            continue
        stacks.append(dict(name=name, status=' '.join(str(item.get('Status') or '').split())[:40], services=_services(name)))
        if len(stacks) >= MAX_STACKS:
            break
    return dict(docker=True, allowed=True, stacks=stacks)


def report(hub, force=False):
    """Receiver, at check-in: ask the hub whether to look, and look and send when it says so. Nothing when Docker is not installed or
    agent.json says "deploys": {"docker": false}. Returns what was sent, or None."""
    conf = hub.agent_config() or {}
    if isinstance(conf.get('deploys'), dict) and conf['deploys'].get('docker') is False:
        return None
    if not shutil.which('docker'):
        return None
    now = time.monotonic()
    if not force and _ASKED[0] and now - _ASKED[0] < ASK_EVERY:
        return None
    _ASKED[0] = now
    try:
        answer = hub.api('deploy_found_report', _retries=False, _timeout=30)
        if not force and not (isinstance(answer, dict) and answer.get('look_now')):
            return None
        found = look(conf)
        hub.api('deploy_found_report', _retries=False, _timeout=30, found=found)
        return found
    except RuntimeError as e:
        if 'Unknown operation' not in str(e):
            hub.log('Docker stacks here: ' + str(e)[:200])
        return None


# ---- setting a project up -------------------------------------------------------------------------------------------------------------

def _base(conf):
    d = (conf.get('deploys') or {}).get('docker_dir') if isinstance(conf.get('deploys'), dict) else None
    return Path(d).expanduser() if d else Path.home() / 'aihub-deploys'


def _config(files, root, stack, env=None, raw=False):
    args = ['compose', '-p', stack, *files, '--profile', CHECK_PROFILE, 'config', '--format', 'json']
    if raw:
        args.insert(-2, '--no-interpolate')
    r = _docker(args, timeout=120, env=env, cwd=root)
    if r.returncode:
        raise RuntimeError('docker compose config failed: ' + ((r.stderr or r.stdout or '').strip()[-600:]))
    return json.loads(r.stdout)


def is_check(service):
    """True for a readiness check: a service labelled io.aihub.check=true (labels as a mapping or as KEY=VALUE lines)."""
    labels = (service or {}).get('labels') or {}
    if isinstance(labels, list):
        labels = dict(str(x).partition('=')[::2] for x in labels)
    return str(labels.get(CHECK_LABEL, '')).strip().lower() in ('true', '1', 'yes')


def split(cfg):
    """(services, checks): the project's services that `up` starts, and its readiness checks, each sorted."""
    services = (cfg or {}).get('services') or {}
    checks = sorted(n for n, s in services.items() if is_check(s))
    return sorted(n for n in services if n not in checks), checks


def compose_args(f, root):
    """(the arguments that give Compose the project's compose file, problems). aihub-1.105.0: Compose gets a checked copy (compose_source.py), and
    counts the paths in it from the folder of the project's own file, as before."""
    copy, found = compose_source.prepared(f, root)
    return ([] if found else ['--project-directory', str(Path(f).parent), '-f', str(copy)]), found


def check_all(hub, root, project, stack, mode, env=None):
    """(services, checks, problems) for the project's compose file in `root`, as it would run in `stack`."""
    f = compose_file(root)
    if not f:
        return [], [], ['the project has no compose file (deploy/compose.yaml or compose.yaml)']
    files, found = compose_args(f, root)
    if found:
        return [], [], found
    cfg = _config(files, root, stack, env)
    found = problems(cfg, root) + problems_raw(_config(files, root, stack, env, raw=True), root)
    ours, checks = split(cfg)
    if mode == 'join':
        taken = clashes(ours + checks, [(s['name'], s['project']) for s in _services(stack)], project)
        if taken:
            found.append(f"stack {stack} already runs {', '.join(taken)} for something else; rename the project's service(s)")
    return ours, checks, found


def check(hub, root, project, stack, mode, env=None):
    """(services, problems) for the project's compose file in `root`, as it would run in `stack`."""
    ours, _checks, found = check_all(hub, root, project, stack, mode, env)
    return ours, found


def setup_task(hub, task, conf):
    """deploy_setup (name 'new' or 'join.STACK'): make or reuse the project's folder here, pull it, check it and write its agent.json entry.
    Starts nothing. Returns (status, output)."""
    if not allowed(conf):
        return 'skipped', 'Docker deploys are off on this computer (turn them on here with: aihub.py deploys docker on)'
    if not shutil.which('docker'):
        return 'failed', 'Docker is not installed on this computer'
    project, name = task.get('project') or '', str(task.get('name') or '')
    preview = name == 'preview'   # aihub-1.81.0 (hub 1.163.0)
    if name in ('new', 'preview'):
        mode, stack = 'new', stack_name(project)
    elif name.startswith('join.'):
        mode, stack = 'join', name[5:]
    else:
        return 'skipped', 'Unknown deploy setup ' + name[:40]
    if not STACK_RE.fullmatch(stack):
        return 'failed', 'Not a stack name: ' + stack[:64]
    note = io.StringIO()
    entry = dict((conf.get('projects') or {}).get(project) or {})
    if entry.get('dir') and (Path(entry['dir']).expanduser() / '.aihub' / 'state.json').exists():
        root = Path(entry['dir']).expanduser().resolve()
        note.write(f'Using the project folder already here: {root}\n')
    else:
        root = (_base(conf) / stack_name(project)).resolve()
        state = root / '.aihub' / 'state.json'
        if state.exists():
            if hub.load(state).get('project') != project:
                return 'failed', f'{root} holds another project'
        else:
            if root.exists() and any(root.iterdir()):
                return 'failed', f'{root} is not empty and is not this project; move it or set "deploys": {{"docker_dir": ...}} in agent.json'
            root.mkdir(parents=True, exist_ok=True)
            hub.save(state, {'project': project, 'revision': 0, 'manifest': {}})
            note.write(f'Made the project folder {root}\n')
        hub.remember_folder(root)
    with contextlib.redirect_stdout(note):
        hub.pull(root)
    try:
        env, values = hub.secret_env(project, 'deploys')
    except RuntimeError as e:
        return 'failed', note.getvalue() + str(e)
    try:
        ours, checks, found = check_all(hub, root, project, stack, mode, env)
    except (RuntimeError, ValueError) as e:
        return 'failed', hub.secret_scrub(note.getvalue() + str(e), values)
    if found:
        return 'failed', hub.secret_scrub(note.getvalue() + 'The compose file was refused:\n- ' + '\n- '.join(found), values)
    fresh = hub.agent_config()
    fresh.setdefault('projects', {})
    keep = dict(fresh['projects'].get(project) or {})
    if (keep.get('docker_stack') or {}).get('stack') not in (None, stack):
        # aihub-1.79.0: a new target deploys at the next sync even when the revision is the one already live in the old stack
        with contextlib.suppress(OSError):
            (root / '.aihub' / 'docker-deployed').unlink()
        note.write(f"Moved from the stack {keep['docker_stack'].get('stack')}: the next sync deploys into the new one.\n")
    keep.update(dir=str(root), docker_stack=dict(stack=stack, mode=mode, **({'preview': True} if preview else {})))
    fresh['projects'][project] = keep
    hub.save(hub.AGENT_CONFIG, fresh)
    where = f'its own stack {stack}' if mode == 'new' else f'the stack {stack}'
    note.write(f"Ready to deploy {', '.join(ours)} into {where}. Nothing was started; the next sync of the project deploys it.")
    if checks:
        note.write(f" After each start it runs the readiness check(s) {', '.join(checks)}.")
    moving = [c for c in elsewhere(project, stack)]
    if moving:
        note.write(f" The next deploy also moves this project's containers out of {', '.join(sorted({c['stack'] for c in moving}))}.")
    return 'done', note.getvalue().strip()


# ---- deploying ------------------------------------------------------------------------------------------------------------------------

def deployed(root):
    try:
        return int((Path(root) / '.aihub' / 'docker-deployed').read_text().strip() or 0)
    except (OSError, ValueError):
        return 0


def needs_deploy(root, revision):
    return deployed(root) != revision


def _run(out, values, hub, args, **kw):
    out.append('$ docker ' + ' '.join(args))
    r = _docker(args, **kw)
    text = ((r.stdout or '') + (r.stderr or '')).strip()
    if text:
        out.append(hub.secret_scrub(text[-4000:], values))
    if r.returncode:
        out.append(f'exit status {r.returncode}')
    return r


def readable(root, base=None):
    """Let the images the project builds read its files: group and others get read on files and read and search on folders inside the
    project's folder, never on .aihub, and never on the folder itself, which is made private (0700) when the client made it under the deploy
    folder. A folder that others on this computer can open is left as it is. Returns how many entries changed, or None when left alone."""
    root = Path(root)
    try:
        if base is not None and Path(base).resolve() in root.resolve().parents:
            os.chmod(root, 0o700)
        if root.stat().st_mode & 0o077:
            return None
    except OSError:
        return None
    changed = 0
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        if here == root and '.aihub' in dirnames:
            dirnames.remove('.aihub')
        for name, want in [(d, 0o055) for d in dirnames] + [(f, 0o044) for f in filenames]:
            p = here / name
            try:
                st = os.lstat(p)
                if not (st.st_mode & 0o170000) in (0o040000, 0o100000) or st.st_uid != os.getuid():
                    continue
                mode = st.st_mode & 0o7777
                extra = want | (0o011 if (st.st_mode & 0o170000) == 0o100000 and mode & 0o100 else 0)
                if mode | extra != mode:
                    os.chmod(p, mode | extra); changed += 1
            except (OSError, AttributeError):
                continue
    return changed


def elsewhere(project, stack):
    """This project's own containers (labelled io.aihub.project=PROJECT) in other Compose stacks: [dict(id, stack, name, running), ...]."""
    fmt = '{{.ID}}\t{{.Label "com.docker.compose.project"}}\t{{.Names}}\t{{.State}}'
    r = _docker(['ps', '-a', '--filter', f'label={LABEL}={project}', '--format', fmt])
    out = []
    for line in (r.stdout or '').splitlines() if r.returncode == 0 else []:
        cid, other, name, state = (line.split('\t') + ['', '', '', ''])[:4]
        if cid.strip() and other.strip() != stack:
            out.append(dict(id=cid.strip(), stack=other.strip(), name=name.strip(), running=state.strip() in ('running', 'restarting')))
    return out


def _volumes(ids):
    r = _docker(['inspect', '--format', '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{end}}{{end}}', *ids]) if ids else None
    return sorted({v for line in ((r.stdout or '').splitlines() if r and r.returncode == 0 else []) for v in line.split()})


PREVIEW_ENV = {'AIHUB_PREVIEW': '1', 'AIHUB_SYNTHETIC_DATA': '1'}


def preview_compose(cfg):
    """aihub-1.81.0: the project's resolved compose configuration rewritten for a private preview: every published port bound to 127.0.0.1
    on a port Docker picks, and AIHUB_PREVIEW and AIHUB_SYNTHETIC_DATA set in every service. Returns a new dict; cfg is left as it was."""
    out = json.loads(json.dumps(cfg or {}))
    out.pop('name', None)
    for svc in (out.get('services') or {}).values():
        ports = []
        for p in svc.get('ports') or []:
            if isinstance(p, dict):
                ports.append(dict({k: v for k, v in p.items() if k not in ('host_ip', 'published')}, host_ip='127.0.0.1'))
            else:   # short syntax left by an old compose: keep only the container side
                target = str(p).rsplit(':', 1)[-1]
                ports.append(f'127.0.0.1::{target}')
        if ports:
            svc['ports'] = ports
        env = svc.get('environment')
        if isinstance(env, list):
            env = dict(str(x).partition('=')[::2] for x in env)
        env = dict(env or {})
        env.update(PREVIEW_ENV)
        svc['environment'] = env
    return out


def preview_addresses(stack, files, env=None, cwd=None):
    """["http://127.0.0.1:PORT (service)"] for a running preview stack, from docker compose ps."""
    r = _docker(['compose', '-p', stack, *files, 'ps', '--format', 'json'], timeout=60, env=env, cwd=cwd)
    out = []
    if r.returncode:
        return out
    text = (r.stdout or '').strip()
    rows = json.loads(text) if text.startswith('[') else [json.loads(line) for line in text.splitlines() if line.strip().startswith('{')]
    for row in rows:
        for pub in row.get('Publishers') or []:
            if pub.get('PublishedPort') and pub.get('URL') in ('127.0.0.1', 'localhost'):
                out.append(f"http://127.0.0.1:{pub['PublishedPort']} ({row.get('Service') or row.get('Name')})")
    return sorted(set(out))


def deploy(hub, root, entry, project, revision):
    """Start or update the project's services in its stack. (ok, output). Puts the earlier images back when the start fails."""
    conf = getattr(hub, 'agent_settings', hub.agent_config)()
    if not allowed(conf):
        return False, 'Docker deploys are off on this computer (aihub.py deploys docker on)'
    spec = entry.get('docker_stack') or {}
    stack, mode = str(spec.get('stack') or ''), spec.get('mode') or 'new'
    if not STACK_RE.fullmatch(stack):
        return False, 'agent.json has no valid docker_stack for this project'
    try:
        env, values = hub.secret_env(project, 'deploys')
    except RuntimeError as e:
        return False, str(e)
    out = []
    try:
        ours, checks, found = check_all(hub, root, project, stack, mode, env)
    except (RuntimeError, ValueError) as e:
        return False, hub.secret_scrub(str(e), values)
    if found:
        return False, 'The compose file was refused, nothing started:\n- ' + '\n- '.join(found)
    if not ours:
        return False, 'The compose file has no service to start (only readiness checks)'
    n = readable(root, _base(conf))
    if n:
        out.append(f'Made {n} project file(s) and folder(s) readable to the images (the project folder itself stays private)')
    elif n is None:
        out.append('The project folder is open to other users here, so its files were left as they are; an image that runs as a '
                   'non-root user may not be able to read files the hub pulled')
    files, found = compose_args(compose_file(root), root)
    if found:
        return False, 'The compose file was refused, nothing started:\n- ' + '\n- '.join(found)
    preview = bool(spec.get('preview'))
    if preview:   # aihub-1.81.0: only on the computer's own address, with sample-data flags
        cfg_file = Path(root) / '.aihub' / 'docker-preview.json'
        cfg_file.write_text(json.dumps(preview_compose(_config(files, root, stack, env)), indent=1), encoding='utf-8')
        files = ['-f', str(cfg_file)]
        out.append('Preview: every published port is bound to 127.0.0.1 on a port Docker picks; AIHUB_PREVIEW=1 and AIHUB_SYNTHETIC_DATA=1 are set')
    override = Path(root) / '.aihub' / 'docker-override.yaml'
    override.write_text(json.dumps({'services': {s: {'labels': {LABEL: project}} for s in ours}}, indent=1), encoding='utf-8')
    base = ['compose', '-p', stack, *files, '-f', str(override)]
    before = []
    ids = _docker(base + ['ps', '-a', '-q'] + ours, env=env, cwd=root)
    if ids.returncode == 0 and ids.stdout.split():
        got = _docker(['inspect', '--format', '{{.Config.Image}}\t{{.Image}}', *ids.stdout.split()])
        for line in (got.stdout or '').splitlines() if got.returncode == 0 else []:
            image, _, image_id = line.partition('\t')
            if image and image_id:
                before.append((image.strip(), image_id.strip()))
    if hasattr(hub, 'app_errors_tick') and not preview:
        hub.client_part('app_errors').before_deploy(hub, project)   # aihub-1.99.0: the containers that go now take their log with them
    moving = elsewhere(project, stack)
    if moving:
        out.append('Moving this project out of ' + ', '.join(sorted({m['stack'] or '(no stack)' for m in moving}))
                   + ': stopping ' + ', '.join(m['name'] for m in moving) + ' first, so its ports are free')
        for m in moving:
            if m['running']:
                _run(out, values, hub, ['stop', m['id']], timeout=120)
    up = ['up', '-d', '--build', '--wait', '--wait-timeout', str(WAIT_SECONDS)] + (['--remove-orphans'] if mode == 'new' else []) + ours
    r = _run(out, values, hub, base + up, timeout=UP_TIMEOUT, env=env, cwd=root)
    failed = r.returncode != 0
    for name in [] if failed else checks:
        out.append(f'Readiness check {name}:')
        c = _run(out, values, hub, base + ['--profile', CHECK_PROFILE, 'run', '--rm', '--no-deps', '-T', name],
                 timeout=CHECK_TIMEOUT, env=env, cwd=root)
        if c.returncode:
            out.append(f'Readiness check {name} failed, so revision {revision} is not live')
            failed = True
            break
    if not failed:
        (Path(root) / '.aihub' / 'docker-deployed').write_text(str(revision))
        try:
            remember(root, revision, base, ours, env)   # aihub-1.82.0: the images this revision runs, for a later rollback
        except (OSError, ValueError, subprocess.SubprocessError):
            out.append('Could not note the images of this revision, so a later rollback to it will not be possible')
        if moving:
            left = _volumes([m['id'] for m in moving])
            _run(out, values, hub, ['rm', '-f', *[m['id'] for m in moving]], timeout=120)
            if left:
                out.append('Left in place, with their data: volume(s) ' + ', '.join(left)
                           + ' from the earlier stack (remove with docker volume rm once no longer needed)')
        out.append(f"Revision {revision} is live in the stack {stack} ({', '.join(ours)})")
        if preview:
            for a in preview_addresses(stack, [*files, '-f', str(override)], env=env, cwd=root):
                out.append('Preview at ' + a)
        return True, '\n'.join(out)
    out.append(f'Last {LOG_LINES} log lines of the services:')
    _run(out, values, hub, base + ['logs', '--no-color', '--tail', str(LOG_LINES)] + ours, timeout=60, env=env, cwd=root)
    _recover(out, values, hub, base, ours, before, env, root, moving)   # aihub-1.80.0: checked, and said in one line
    return False, '\n'.join(out)


HISTORY_KEEP = 5
OBSERVE_EVERY = 15   # seconds between looks while a deploy is observed
OBSERVE_MAX = 120    # minutes
_sleep, _now = time.sleep, time.time


def _history_file(root):
    return Path(root) / '.aihub' / 'docker-history.json'


def history(root):
    try:
        got = json.loads(_history_file(root).read_text(encoding='utf-8'))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(root, revision, base, ours, env=None):
    """aihub-1.82.0: note which image each service runs for this revision (the last HISTORY_KEEP revisions are kept)."""
    ids = _docker(base + ['ps', '-q'] + list(ours), env=env, cwd=root)
    if ids.returncode or not ids.stdout.split():
        return {}
    got = _docker(['inspect', '--format', '{{index .Config.Labels "com.docker.compose.service"}}\t{{.Config.Image}}\t{{.Image}}', *ids.stdout.split()])
    if got.returncode:
        return {}
    seen = {}
    for line in (got.stdout or '').splitlines():
        svc, image, image_id = (line.split('\t') + ['', '', ''])[:3]
        if svc.strip() and image.strip() and image_id.strip():
            seen[svc.strip()] = [image.strip(), image_id.strip()]
    if seen:
        h = history(root)
        h[str(int(revision))] = seen
        keep = sorted(h, key=lambda k: int(k))[-HISTORY_KEEP:]
        _history_file(root).write_text(json.dumps({k: h[k] for k in keep}, indent=1), encoding='utf-8')
    return seen


def _entry(conf, task):
    entry = dict((conf.get('projects') or {}).get(task.get('project') or '') or {})
    spec = entry.get('docker_stack') or {}
    stack = str(spec.get('stack') or '')
    return entry, spec, stack


def _states(stack, env=None, cwd=None):
    """{service: (state, health)} of a stack's services, or None when Docker could not list them."""
    r = _docker(['compose', '-p', stack, 'ps', '-a', '--format', 'json'], timeout=60, env=env, cwd=cwd)
    if r.returncode:
        return None
    text = (r.stdout or '').strip()
    try:
        rows = json.loads(text) if text.startswith('[') else [json.loads(line) for line in text.splitlines() if line.strip().startswith('{')]
    except ValueError:
        return None
    out = {}
    for row in rows:
        svc = row.get('Service') or row.get('Name') or ''
        if svc and not str(row.get('Labels') or '').count(CHECK_LABEL + '=true'):
            out[svc] = (str(row.get('State') or '').lower(), str(row.get('Health') or '').lower())
    return out


def _bad(state):
    st, health = state
    return st != 'running' or health == 'unhealthy'


def observe_task(hub, task, conf):
    """deploy_observe (aihub-1.82.0, hub 1.165.0): watch the project's stack for the minutes the task names. A service that is unhealthy or not
    running at two looks in a row is reported ("Unhealthy: SERVICE STATE") and the watch ends as failed; the hub decides what follows."""
    entry, spec, stack = _entry(conf, task)
    if not STACK_RE.fullmatch(stack):
        return 'skipped', 'This project has no Docker stack here, so there is nothing to watch'
    try:
        minutes = int(task.get('name') or 0)
    except ValueError:
        minutes = 0
    if not 1 <= minutes <= OBSERVE_MAX:
        return 'failed', f'The watch needs 1 to {OBSERVE_MAX} minutes'
    root = Path(entry.get('dir') or '.').expanduser()
    cwd = root if entry.get('dir') and root.is_dir() else None
    end, strikes, looks = _now() + minutes * 60, {}, 0
    while True:
        states = _states(stack, cwd=cwd)
        looks += 1
        if states is not None:
            if not states:
                return 'failed', f'Unhealthy: (all) no service of the stack {stack} is there\nObservation: failed after {looks} look(s)'
            for svc, st in states.items():
                strikes[svc] = strikes.get(svc, 0) + 1 if _bad(st) else 0
            down = sorted(svc for svc, n in strikes.items() if n >= 2)
            if down:
                lines = [f'Unhealthy: {svc} {" ".join(x for x in states[svc] if x)}' for svc in down]
                return 'failed', '\n'.join(lines + [f'Observation: failed after {looks} look(s) of the stack {stack}'])
        if _now() >= end:
            break
        _sleep(OBSERVE_EVERY)
    return 'done', f'Observation: passed - {minutes} minute(s), {looks} look(s), every service of the stack {stack} running and healthy'


def rollback_task(hub, task, conf):
    """deploy_rollback (aihub-1.82.0, hub 1.165.0) named rREVISION: put back the images that revision ran here, with the current compose file,
    and confirm each service runs one of them and is healthy (the same check as a failed start's recovery)."""
    entry, spec, stack = _entry(conf, task)
    if not STACK_RE.fullmatch(stack) or not entry.get('dir'):
        return 'skipped', 'This project has no Docker stack here'
    if not allowed(conf):
        return 'failed', 'Docker deploys are off on this computer (aihub.py deploys docker on)'
    name = str(task.get('name') or '')
    if not re.fullmatch(r'r\d{1,9}', name):
        return 'failed', 'A rollback names the revision to go back to (r123)'
    root = Path(entry['dir']).expanduser()
    seen = history(root).get(name[1:])
    if not seen:
        return 'failed', f'No images are noted here for revision {name[1:]}, so nothing was changed'
    try:
        env, values = hub.secret_env(task.get('project') or '', 'deploys')
    except RuntimeError as e:
        return 'failed', str(e)
    f = Path(root) / '.aihub' / 'docker-preview.json' if spec.get('preview') else compose_file(root)
    override = Path(root) / '.aihub' / 'docker-override.yaml'
    if not f or not Path(f).is_file() or not override.is_file():
        return 'failed', 'The compose files of the last deploy are not here, so nothing was changed'
    files, found = (['-f', str(f)], []) if spec.get('preview') else compose_args(f, root)
    if found:
        return 'failed', 'The compose file was refused, so nothing was changed:\n- ' + '\n- '.join(found)
    base = ['compose', '-p', stack, *files, '-f', str(override)]
    ours = sorted(seen)
    out = [f'Going back to the images of revision {name[1:]} for ' + ', '.join(ours)]
    state = _recover(out, values, hub, base, ours, [tuple(seen[s]) for s in ours], env, root)
    return ('done' if state == 'confirmed' else 'failed'), '\n'.join(out)


def teardown_task(hub, task, conf):
    """deploy_teardown (aihub-1.81.0, hub 1.163.0): take a preview's stack down with its volumes, then remove its folder and agent.json
    entry. Refuses a project that is not a preview here. Returns (status, output)."""
    project = task.get('project') or ''
    entry = dict((conf.get('projects') or {}).get(project) or {})
    spec = entry.get('docker_stack') or {}
    if not spec.get('preview'):
        return 'skipped', 'That project is not a preview on this computer, so nothing was taken down'
    stack = str(spec.get('stack') or '')
    if not STACK_RE.fullmatch(stack):
        return 'failed', 'agent.json has no valid stack for this preview'
    root = Path(entry.get('dir') or '').expanduser()
    made = root / '.aihub' / 'docker-preview.json'
    files = ['-f', str(made)] if entry.get('dir') and made.is_file() else []   # the file it ran with, when it is still here
    r = _docker(['compose', '-p', stack, *files, 'down', '--volumes', '--remove-orphans', '--timeout', '20'], timeout=300,
                cwd=root if entry.get('dir') and root.is_dir() else None)
    out = ['$ docker compose -p ' + stack + ' down --volumes --remove-orphans', ((r.stdout or '') + (r.stderr or '')).strip()[-2000:]]
    if r.returncode:
        return 'failed', '\n'.join(x for x in out if x)
    base = _base(conf).resolve()
    if entry.get('dir') and root.resolve().is_relative_to(base) and root.resolve() != base:
        shutil.rmtree(root, ignore_errors=True)
        out.append(f'Removed the preview folder {root}')
    fresh = hub.agent_config()
    (fresh.get('projects') or {}).pop(project, None)
    hub.save(hub.AGENT_CONFIG, fresh)
    out.append(f'The preview stack {stack} is gone, with its volumes')
    return 'done', '\n'.join(x for x in out if x)


def _restart(out, values, hub, moving):
    """Start again the project's containers that were stopped in an earlier stack (aihub-1.79.0); the ones that would not start."""
    if not moving:
        return []
    out.append('Starting the containers that ran in the earlier stack again')
    return [f"{m['name']} in the earlier stack {m['stack']} did not start again" for m in moving
            if m['running'] and _run(out, values, hub, ['start', m['id']], timeout=120).returncode]


def _recover(out, values, hub, base, ours, before, env, root, moving=()):
    """After a failed start (aihub-1.80.0, hub 1.154.0; Work Log P0, "verify recovery after a failed deployment"): put back the images the
    services ran before, check the result of each command, then confirm that each service runs one of those images and is running and
    healthy. With nothing before (a first deploy), stop the services this deploy started, so a failed new version does not stay up next to
    the stack's other services. Ends the output with one line "Recovery: confirmed|failed|unknown|none - ..." that the hub shows
    (deploy_status `recovery`); returns that state. Containers the deploy moved out of an earlier stack (`moving`) are started again, and
    one that does not start makes the recovery failed."""
    if not before:
        out.append('Nothing of this project ran here before, so there is nothing to put back: stopping the services this deploy started')
        r = _run(out, values, hub, base + ['stop'] + ours, timeout=300, env=env, cwd=root)
        back = _restart(out, values, hub, moving)
        if r.returncode or back:
            return _said(out, 'failed', '; '.join((['the new services could not be stopped'] if r.returncode else []) + back)
                         + '; check them with docker ps and stop or start them by hand')
        if moving:
            return _said(out, 'confirmed', 'the new services were stopped and the containers from the earlier stack were started again')
        return _said(out, 'none', 'nothing ran before; the new services were stopped, and the stack\'s other services were not touched')
    out.append('Putting back the images that ran before')
    problems = []
    for image, image_id in before:
        if _run(out, values, hub, ['tag', image_id, image]).returncode:
            problems.append(f'could not put back the image {image}')
    if _run(out, values, hub, base + ['up', '-d', '--no-build', '--wait', '--wait-timeout', str(WAIT_SECONDS)] + ours,
            timeout=UP_TIMEOUT, env=env, cwd=root).returncode:
        problems.append('the services did not start healthy on the earlier images')
    problems += _restart(out, values, hub, moving)
    ids = _docker(base + ['ps', '-a', '-q'] + ours, env=env, cwd=root)
    if ids.returncode or not ids.stdout.split():
        detail = '; '.join(problems) or 'the services could not be listed after putting the earlier images back'
        return _said(out, 'failed' if problems else 'unknown', detail + '; check them with docker compose ps')
    got = _docker(['inspect', '--format', '{{.Name}}\t{{.Image}}\t{{.State.Status}}\t{{if .State.Health}}{{.State.Health.Status}}{{end}}',
                   *ids.stdout.split()])
    if got.returncode:
        return _said(out, 'failed' if problems else 'unknown', '; '.join(problems + ['the containers could not be inspected']))
    wanted = {image_id for _, image_id in before}
    for line in (got.stdout or '').splitlines():
        name, image_id, status, health = (line.split('\t') + ['', '', '', ''])[:4]
        name = name.strip().lstrip('/') or 'a service'
        if image_id.strip() not in wanted:
            problems.append(f'{name} runs another image than before')
        if status.strip() != 'running':
            problems.append(f'{name} is {status.strip() or "not running"}')
        elif health.strip() and health.strip() != 'healthy':
            problems.append(f'{name} is {health.strip()}')
    if problems:
        return _said(out, 'failed', '; '.join(problems[:6]) + '. Check the logs (docker compose logs) and fix or restart them by hand')
    return _said(out, 'confirmed', 'the services run the images they ran before, and are running and healthy')


def _said(out, state, detail):
    out.append(f'Recovery: {state} - {detail}')
    return state


# ---- the command ----------------------------------------------------------------------------------------------------------------------

USAGE = '''aihub.py deploys docker on|off|status
  on      let the hub's owner pick this computer's Docker stacks as deploy targets (agent.json "deploys": {"docker": true})
  off     stop: no stack is listed or deployed here (projects already running keep running)
  status  whether it is on, whether Docker is here, and which projects deploy into which stack
aihub.py deploys previews on|off|status
  on      let a running preview here be opened on other devices through the hub (agent.json "deploys": {"previews": true}); no port is opened'''


def main(hub, args):
    args = list(args or [])
    if len(args) == 2 and args[0] == 'previews' and args[1] in ('on', 'off', 'status'):   # aihub-1.94.0: previews opened on other devices
        return hub.client_part('preview_line').main(hub, args[1])
    if len(args) != 2 or args[0] != 'docker' or args[1] not in ('on', 'off', 'status'):
        print(USAGE); return 0 if args in ([], ['-h'], ['--help']) else 2
    conf = hub.agent_config()
    if args[1] in ('on', 'off'):
        d = conf.get('deploys') if isinstance(conf.get('deploys'), dict) else {}
        d['docker'] = args[1] == 'on'
        conf['deploys'] = d
        hub.save(hub.AGENT_CONFIG, conf)
        print('Docker deploys are ' + ('on' if d['docker'] else 'off') + ' on this computer.')
        if d['docker']:
            sent = report(hub, force=True)
            print('Told the hub about ' + (f"{len(sent['stacks'])} stack(s)" if sent else 'nothing yet (it hears at the next check-in)') + '.')
        return 0
    print('Docker deploys:', 'on' if allowed(conf) else 'off')
    print('Docker:', 'installed' if shutil.which('docker') else 'not installed')
    print('Folder for new projects:', _base(conf))
    for pid, entry in sorted((conf.get('projects') or {}).items()):
        spec = (entry or {}).get('docker_stack')
        if spec:
            root = Path(entry.get('dir', '')).expanduser()
            print(f"- {pid}: stack {spec.get('stack')} ({spec.get('mode')}), {root}, revision {deployed(root)} deployed")
    return 0
