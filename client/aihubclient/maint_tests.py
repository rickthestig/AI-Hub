"""A scheduled test on a pinned revision (client aihub-1.84.0, hub 1.167.0; docs/scheduled-tests.md). Client aihub-1.85.0 (hub 1.168.0): a
repair's candidate, the patched files laid over the revision (docs/repair-proposals.md).

The hub's owner scheduled one of this project's computer checks (`aihub.py checks add NAME "COMMAND"`, kept in this computer's own agent.json)
to run here on a schedule. The task names the check, the revision, an image, whether the network is allowed and the time limit; it never
carries a command. This computer:

- runs only the commands it keeps itself for that check, and refuses (outcome "changed") when they are not the ones the schedule was approved
  with (their fingerprint, bound by the first run);
- downloads exactly that revision into a new temporary folder, never the project's own folder here, and removes it afterwards;
- with an image: resolves it to its digest (pulling it once if it is missing), then runs each command in a fresh container of that digest
  with the folder mounted at /work, no network unless allowed, no Docker socket, no project secrets, every capability dropped and no new
  privileges; a container that runs past the time limit is removed by its unique name;
- without an image: runs the commands in the folder with a minimal environment (no project secrets);
- keeps apart a failing test (a command's own exit status) from an infrastructure failure (Docker missing or its daemon down, an image that
  cannot be pulled, a download that failed, a command that is not there) and a run past the time limit;
- ends its answer with one line "Maintenance test: {json}" (outcome, digest, commands fingerprint, seconds, exit status) that the hub reads.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from .sync_rules import left_text, split_paths

OUTPUT_KEEP = 5000
PULL_TIMEOUT = 900
DOCKER_INFRA = (125, 126, 127)   # docker run's own failures: the daemon, the image or the command could not start


DRILL_CHECK = 'aihub-drill'
DRILL_COMMANDS = (('python3', '-m', 'unittest', '-q'),)


def commands_fp(commands):
    return hashlib.sha256(json.dumps(commands, separators=(',', ':')).encode()).hexdigest()[:24]


def _result(outcome, lines, started, **extra):
    text = '\n'.join(lines)
    if len(text) > OUTPUT_KEEP:
        text = '...\n' + text[-OUTPUT_KEEP:]
    info = dict(outcome=outcome, seconds=round(time.time() - started, 1), **extra)
    status = 'done' if outcome == 'passed' else 'skipped' if outcome in ('skipped', 'changed') else 'failed'
    return status, (text + '\n' if text else '') + 'Maintenance test: ' + json.dumps(info, separators=(',', ':'))


def _env():
    keep = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'TEMP', 'TMP', 'LANG', 'LC_ALL') if k in os.environ}
    return keep


def resolve_image(image, run=subprocess.run):
    """(reference to run, digest) for an image, pulling it once when this computer does not have it; raises RuntimeError with why."""
    def inspect():
        r = run(['docker', 'image', 'inspect', '--format', '{{json .RepoDigests}} {{.Id}}', image], capture_output=True, text=True, timeout=60)
        if r.returncode:
            return None
        digests, _, image_id = r.stdout.strip().partition(' ')
        try:
            digests = json.loads(digests) or []
        except ValueError:
            digests = []
        return (digests[0], digests[0]) if digests else (image, image_id.strip())
    got = inspect()
    if got:
        return got
    r = run(['docker', 'pull', image], capture_output=True, text=True, timeout=PULL_TIMEOUT)
    if r.returncode:
        raise RuntimeError('Could not pull ' + image + ': ' + ((r.stderr or r.stdout).strip().splitlines() or ['no output'])[-1])
    got = inspect()
    if not got:
        raise RuntimeError('Pulled ' + image + ' but cannot read its digest')
    return got


FX_VOLUME = re.compile(r'^aihub-fx-[0-9a-f]{10}-[a-z0-9][a-z0-9-]{0,30}$')
FX_IMAGE = re.compile(r'^[a-z0-9][a-z0-9._/-]{0,120}(:[A-Za-z0-9._-]{1,60})?(@sha256:[0-9a-f]{64})?$')
FX_ENV = re.compile(r'^[A-Z_][A-Z0-9_]{0,60}$')
FX_PATH = re.compile(r'^/(var|data|srv|opt)(/[A-Za-z0-9._-]+){0,6}$')


def fixture_services(fixture):
    """The services of a fixture instance, checked again here: names, images, plain settings, a data folder and a volume of its own."""
    out = []
    for s in (fixture or {}).get('services') or []:
        name, image, vol, path = str(s.get('name') or ''), str(s.get('image') or ''), str(s.get('volume') or ''), str(s.get('data_path') or '/data')
        env = s.get('env') or {}
        if not re.match(r'^[a-z0-9][a-z0-9-]{0,30}$', name) or not FX_IMAGE.match(image) or not FX_VOLUME.match(vol) or not FX_PATH.match(path):
            raise RuntimeError('The fixture names a service this computer will not start: ' + name)
        if not isinstance(env, dict) or not all(FX_ENV.match(str(k)) for k in env):
            raise RuntimeError('The fixture service ' + name + ' has settings this computer will not pass')
        out.append(dict(name=name, image=image, volume=vol, data_path=path, env={str(k): str(v) for k, v in env.items()}))
    return out


def service_argv(cname, net, s):
    """docker run for one fixture service: on the run's internal network only, its own volume, no host paths, ports or privileges."""
    env = []
    for k, v in sorted(s['env'].items()):
        env += ['-e', f'{k}={v}']
    return (['docker', 'run', '-d', '--rm', '--name', cname, '--network', net, '--network-alias', s['name'], '--security-opt', 'no-new-privileges',
             '--pids-limit', '1024', '-v', f"{s['volume']}:{s['data_path']}"] + env + [s['image']])


def cleanup_task(hub, task, conf, run=subprocess.run):
    """Remove a fixture instance's volumes here (client aihub-1.88.0, hub 1.186.0): only names the hub gives fixture volumes."""
    try:
        job = json.loads(task.get('name') or '{}')
    except ValueError:
        job = {}
    vols = [v for v in job.get('volumes') or [] if isinstance(v, str)]
    bad = [v for v in vols if not FX_VOLUME.match(v)]
    if bad or not vols:
        return 'failed', 'Not a fixture volume: ' + ', '.join(bad or ['none named'])
    if not shutil.which('docker'):
        return 'skipped', 'Docker is not installed on this computer: nothing to remove'
    gone = []
    for v in vols:
        r = run(['docker', 'volume', 'rm', '-f', v], capture_output=True, text=True, timeout=120)
        if r.returncode:
            return 'failed', f'Could not remove {v}: ' + ((r.stderr or r.stdout).strip().splitlines() or ['no output'])[-1]
        gone.append(v)
    return 'done', 'Removed fixture volumes: ' + ', '.join(gone)


def container_argv(name, ref, work, argv, network, net=''):
    """The docker run line for one command: the revision's folder at /work, nothing else of this computer. net: a fixture's internal network."""
    user = ['--user', f'{os.getuid()}:{os.getgid()}'] if hasattr(os, 'getuid') and sys.platform != 'win32' else []
    return (['docker', 'run', '--rm', '--name', name, '--network', net or ('bridge' if network else 'none'), '--cap-drop', 'ALL',
             '--security-opt', 'no-new-privileges', '--pids-limit', '1024', '-e', 'HOME=/tmp', '-v', f'{work}:/work', '-w', '/work'] + user + [ref] + list(argv))


def task(hub, task, conf, run=subprocess.run):
    """Run one scheduled test. Returns (status, output) for tasks_report."""
    started = time.time()
    try:
        job = json.loads(task.get('name') or '{}')
    except ValueError:
        job = {}
    check = str(job.get('check') or '')
    limit = max(60, min(240 * 60, int(job.get('timeout') or 30) * 60))
    deadline = started + limit
    entry = conf['projects'].get(task['project'])
    commands = ((entry or {}).get('checks') or {}).get(check)
    if commands is None and check == DRILL_CHECK:
        # client aihub-1.87.0: the live demonstration's own check (docs/run-live.md), only where this computer's agent.json says
        # "allow_drills": true and only in a container without network: the project need not be installed here
        if conf.get('allow_drills') is not True:
            return _result('skipped', [f"This computer does not take demonstration runs (agent.json \"allow_drills\": true turns them on)"], started)
        if not job.get('image') or job.get('network'):
            return _result('skipped', ['A demonstration run needs an image and no network'], started)
        commands = [list(c) for c in DRILL_COMMANDS]
    if commands is None:
        return _result('skipped', [f"No check named '{check}' for this project on this computer (in the project folder here: aihub.py checks add {check} \"COMMAND\")"], started)
    try:
        commands = hub.command_list(commands)
    except RuntimeError as e:
        return _result('infra', [str(e)], started)
    fp = commands_fp(commands)
    if job.get('commands') and job['commands'] != fp:
        return _result('changed', [f"The commands of check '{check}' here are not the ones the schedule was approved with: not run"], started, commands=fp)
    image, network = str(job.get('image') or ''), bool(job.get('network'))
    lines, digest = [], ''
    work = Path(tempfile.mkdtemp(prefix='aihub-test-')).resolve()
    name = 'aihub-test-' + str(job.get('run') or task['id'])[-24:].replace('_', '-')
    try:
        try:
            remote = hub.api('get_project', project_id=task['project'], revision=task['revision'], history=False)
            caps = {'blob': True}
            held, left = split_paths(hub, remote['manifest'])   # a path no computer holds (dist/x, from an agent's save) does not stop a test
            for path, h in sorted(held.items()):
                if not hub.valid_hash(h):
                    raise RuntimeError('Invalid blob hash for ' + path)
                dest = hub.local_path(work, path)
                dest.parent.mkdir(parents=True, exist_ok=True)
                hub.fetch_file(task['project'], path, h, remote['revision'], dest, caps)
        except Exception as e:
            return _result('infra', [f'Could not download revision {task["revision"]}: {e}'], started, commands=fp)
        overlay = job.get('overlay') or {}
        if overlay:   # aihub-1.85.0: a repair's candidate, the patched files laid over the pinned revision (hub 1.168.0)
            try:
                overlay, more = split_paths(hub, overlay)
                left.update(more)
                for path, h in sorted(overlay.items()):
                    dest = hub.local_path(work, path)
                    if h is None:
                        if dest.is_file():
                            dest.unlink()
                        continue
                    if not hub.valid_hash(h):
                        raise RuntimeError('Invalid blob hash for ' + path)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    hub.fetch_file(task['project'], path, h, remote['revision'], dest, caps)
            except Exception as e:
                return _result('infra', [f'Could not lay the candidate files over revision {task["revision"]}: {e}'], started, commands=fp)
        lines.append(f"Revision {remote['revision']} ({len(held)} files) in a temporary folder"+(f", with {len(overlay)} file(s) of a repair candidate laid over it" if overlay else ''))
        if left:
            lines.append('Not among them, because computers never hold them: ' + left_text(left))
        ref = None
        if image:
            if not shutil.which('docker'):
                return _result('infra', lines + ['Docker is not installed on this computer'], started, commands=fp)
            try:
                ref, digest = resolve_image(image, run)
            except (RuntimeError, OSError, subprocess.SubprocessError) as e:
                return _result('infra', lines + [str(e)], started, commands=fp)
            lines.append(f"Image {image} pinned to {digest}, network {'on' if network else 'off'}")
        else:
            lines.append('No image: run directly in the folder (not isolated)')
        net, started_svcs = '', []
        if job.get('fixture'):   # aihub-1.88.0: a fixture instance's services (hub 1.186.0, docs/fixtures.md)
            try:
                svcs = fixture_services(job['fixture'])
            except RuntimeError as e:
                return _result('infra', lines + [str(e)], started, commands=fp, digest=digest)
            if svcs and not ref:
                return _result('infra', lines + ['A fixture with services runs only in an image'], started, commands=fp, digest=digest)
            if svcs:
                net = name + '-net'
                r = run(['docker', 'network', 'create', '--internal', net], capture_output=True, text=True, timeout=60)
                if r.returncode:
                    return _result('infra', lines + ['Could not make the fixture network: ' + (r.stderr or r.stdout).strip()[-300:]], started, commands=fp, digest=digest)
                for s in svcs:
                    cname = f"{name}-svc-{s['name']}"
                    r = run(service_argv(cname, net, s), capture_output=True, text=True, timeout=PULL_TIMEOUT)
                    if r.returncode:
                        _stop(run, started_svcs, net)
                        return _result('infra', lines + [f"Could not start fixture service {s['name']}: " + (r.stderr or r.stdout).strip()[-300:]], started, commands=fp, digest=digest)
                    started_svcs.append(cname)
                lines.append(f"Fixture {job['fixture'].get('instance', '')}: {len(svcs)} service(s) on an internal network, each with its own volume")
        try:
            return _commands(run, commands, lines, ref, work, network, net, name, deadline, limit, started, fp, digest)
        finally:
            _stop(run, started_svcs, net)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _stop(run, names, net):
    for n in names:
        try:
            run(['docker', 'rm', '-f', n], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
    if net:
        try:
            run(['docker', 'network', 'rm', net], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass


def _commands(run, commands, lines, ref, work, network, net, name, deadline, limit, started, fp, digest):
    """The check's commands, one after another, in the revision's folder (in a container of the image when there is one)."""
    for i, argv in enumerate(commands):
        left = deadline - time.time()
        if left <= 1:
            return _result('timed_out', lines + [f'Out of time before command {i + 1}'], started, commands=fp, digest=digest)
        lines.append('$ ' + ' '.join(argv))
        cname = f'{name}-{i}'
        line = container_argv(cname, ref, work, argv, network, net) if ref else list(argv)
        try:
            r = run(line, cwd=None if ref else work, capture_output=True, text=True, timeout=left, stdin=subprocess.DEVNULL,
                    env=None if ref else _env())
        except FileNotFoundError:
            return _result('infra', lines + ['command not found: ' + line[0]], started, commands=fp, digest=digest)
        except subprocess.TimeoutExpired:
            if ref:
                try:
                    run(['docker', 'rm', '-f', cname], capture_output=True, text=True, timeout=60)
                except (OSError, subprocess.SubprocessError):
                    pass
            return _result('timed_out', lines + [f'timed out after {limit // 60} minutes'], started, commands=fp, digest=digest)
        out = ((r.stdout or '') + (r.stderr or '')).strip()
        if out:
            lines.append(out)
        if r.returncode:
            lines.append(f'exit status {r.returncode}')
            infra = ref is not None and r.returncode in DOCKER_INFRA
            return _result('infra' if infra else 'failed', lines, started, commands=fp, digest=digest, exit=r.returncode)
    return _result('passed', lines, started, commands=fp, digest=digest, exit=0)
