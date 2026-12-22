"""One Docker build/test runtime per board task. The agent stays on the worker."""
import contextlib
import hashlib
import sqlite3
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from . import worker_timings
from .sync_rules import left_text, split_paths

IMAGES = {
    'base': 'buildpack-deps:bookworm-scm',
    'python': 'python:3.12-bookworm',
    'node': 'node:22-bookworm',
    'java': 'eclipse-temurin:21-jdk',
    'go': 'golang:1.24-bookworm',
}


# CREATE_NO_WINDOW: the receiver runs without a console on Windows, so every docker.exe call would otherwise flash a console window.
NO_WINDOW = {'creationflags': 0x08000000} if os.name == 'nt' else {}


def docker_cli():
    executable = shutil.which('docker')
    if executable:
        return executable
    if os.name == 'nt':
        for base in (Path.home() / 'AppData/Local/Programs/DockerDesktop',
                     Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Docker/Docker'):
            candidate = base / 'resources/bin/docker.exe'
            if candidate.is_file():
                return str(candidate)
    raise RuntimeError('Docker CLI missing. Install Docker Engine or Docker Desktop on this worker.')


def docker(cli, *args, timeout=20):
    worker_timings.counted()   # aihub-1.71.0: Docker commands per worker attempt (worker_timings.py)
    try:
        result = subprocess.run([cli, *args], stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, errors='replace', timeout=timeout, **NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError('Docker could not complete '+args[0]+': '+str(error)) from error
    if result.returncode:
        message = result.stderr.lower()
        if 'permission denied' in message or 'access is denied' in message:
            raise RuntimeError('Docker engine access denied for this worker account.')
        if args[0] == 'version':
            raise RuntimeError('Docker CLI found. Start the Linux engine or check the active Docker context.')
        raise RuntimeError('Docker '+args[0]+' failed: '+result.stderr.strip()[-400:])
    return result.stdout.strip()


def inspect_images(cli, refs, timeout=20):
    """aihub-1.71.0: the JSON of several images in one `docker image inspect`. Images not on this computer are left out: docker exits 1
    for them but still prints the ones it found. RuntimeError when the engine itself cannot answer."""
    import json
    worker_timings.counted()
    try:
        result = subprocess.run([cli, 'image', 'inspect', *refs], stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, errors='replace', timeout=timeout, **NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError('Docker could not complete image: '+str(error)) from error
    message = result.stderr.lower()
    if result.returncode and ('permission denied' in message or 'access is denied' in message):
        raise RuntimeError('Docker engine access denied for this worker account.')
    try:
        found = json.loads(result.stdout or '[]')
    except ValueError:
        found = None
    if not isinstance(found, list):
        found = []
    found = [image for image in found if isinstance(image, dict)]
    if result.returncode and not found and 'no such' not in message:
        raise RuntimeError('Docker image failed: '+result.stderr.strip()[-400:])
    return found


def check():
    cli = docker_cli()
    endpoint = None if os.environ.get('DOCKER_CONTEXT') else os.environ.get('DOCKER_HOST')
    if not endpoint:
        endpoint = docker(cli, 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}')
    if not endpoint.startswith(('unix://', 'npipe://')):
        raise RuntimeError('Use a local Docker engine for task workspace mounts.')
    version = docker(cli, 'version', '--format', '{{.Server.Os}} {{.Server.Version}}')
    if not version.startswith('linux '):
        raise RuntimeError('Development environments require a Linux Docker engine.')
    return cli, version


_CACHE = None  # (expires_at, caps) from the last capabilities() call


def capabilities():
    """Whether this worker can run development environments, with host resources, cached 90 s."""
    global _CACHE
    now = time.monotonic()
    if _CACHE and now < _CACHE[0]:
        return {**_CACHE[1], 'profiles': list(_CACHE[1]['profiles'])}
    ready, reason = _readiness()
    load = _load()
    caps = {'ready': ready,
            'profiles': list(IMAGES) if ready else [],
            'cpus': max(0, min(4096, int(_cpus() or 0))),
            'memory_mb': max(0, min(16777216, int(_memory_mb() or 0))),
            'load': None if load is None else max(0.0, min(100.0, float(load))),
            'reason': reason}
    _CACHE = (now + 90.0, caps)
    return {**caps, 'profiles': list(caps['profiles'])}


def _readiness():
    if hasattr(os, 'getuid') and os.getuid() == 0:
        return False, 'root'
    try:
        check()
    except RuntimeError as error:
        return False, _reason(str(error))
    except Exception:
        return False, 'unavailable'
    return True, 'ready'


def _reason(message):
    if message.startswith('Docker CLI missing'):
        return 'missing'
    if message.startswith('Docker engine access denied'):
        return 'denied'
    if (message.startswith('Development environments require')
            or message.startswith('Use a local Docker engine')):
        return 'unsupported'
    return 'unavailable'


def _cpus():
    return os.cpu_count() or 0


def _memory_mb():
    try:
        with open('/proc/meminfo', encoding='ascii') as handle:
            for line in handle:
                if line.startswith('MemTotal:'):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    if os.name == 'nt':
        try:
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_uint64), ('ullAvailPhys', ctypes.c_uint64),
                            ('ullTotalPageFile', ctypes.c_uint64), ('ullAvailPageFile', ctypes.c_uint64),
                            ('ullTotalVirtual', ctypes.c_uint64), ('ullAvailVirtual', ctypes.c_uint64),
                            ('ullAvailExtendedVirtual', ctypes.c_uint64)]

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return status.ullTotalPhys // (1024 * 1024)
        except Exception:
            pass
    return 0


def _load():
    if not hasattr(os, 'getloadavg'):
        return None
    try:
        return 100.0 * os.getloadavg()[0] / max(1, os.cpu_count() or 1)
    except OSError:
        return None


def limits(policy):
    for key, low, high in [('cpus',1,16),('memory_mb',128,16384),('minutes',1,240),('source_mb',1,1024)]:
        if type(policy.get(key)) is not int or not low <= policy[key] <= high:
            raise RuntimeError('Invalid environment limit: '+key)
    if policy.get('profile') not in IMAGES or type(policy.get('network')) is not bool:
        raise RuntimeError('Unsupported development profile or network policy.')


@contextlib.contextmanager
def source_cache(project):
    # Never mount this database. Each task gets independent, verified file copies.
    directory = os.environ.get('AIHUB_SOURCE_CACHE')
    if not directory:
        yield None
        return
    root = Path(directory)
    if not root.is_absolute() or root.is_symlink():
        raise RuntimeError('Choose an absolute private source cache directory.')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == 'posix' and (root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077):
        raise RuntimeError('Source cache must be private to the receiver user.')
    namespace = hashlib.sha256(project.encode()).hexdigest()
    with contextlib.closing(sqlite3.connect(root/'sources.sqlite', timeout=10)) as db:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS blobs(project TEXT,digest TEXT,used REAL,body BLOB,PRIMARY KEY(project,digest))')
            db.execute('DELETE FROM blobs WHERE used < ?', (time.time()-86400,))
        yield db, namespace


def cached_file(cache, digest, size, dest):
    if cache is None or size > 4*1024*1024:
        return False
    db, project = cache
    row = db.execute('SELECT body FROM blobs WHERE project=? AND digest=? AND length(body)=?',
                     (project,digest,size)).fetchone()
    if not row or hashlib.sha256(row[0]).hexdigest() != digest:
        return False
    dest.write_bytes(row[0])
    return True


def remember(cache, digest, dest):
    if cache is None or dest.stat().st_size > 4*1024*1024:
        return
    db, project = cache
    with db:
        db.execute('INSERT OR REPLACE INTO blobs VALUES(?,?,?,?)',(project,digest,time.time(),dest.read_bytes()))
        if db.execute('SELECT sum(length(body)) FROM blobs').fetchone()[0] > 256*1024*1024:
            db.execute('''DELETE FROM blobs WHERE rowid IN (
                SELECT rowid FROM (SELECT rowid, sum(length(body)) OVER (ORDER BY used DESC,rowid DESC) AS total FROM blobs)
                WHERE total > 224*1024*1024)''')


def checkout(hub, project, root, maximum, revision=None):
    # aihub-1.54.4: revision fetches an older snapshot (the one a worker's patch was made on, for its review).
    if revision is None:
        data = hub.api('get_project', project_id=project, history=False)
    else:
        data = hub.api('get_project', project_id=project, history=False, revision=revision)
    # aihub-1.66.1: get_project's `revision` is always the project's latest, and an older revision comes back as selected_revision. Taking
    # `revision` checked an older manifest against the latest revision's sizes, so a review started after another task had landed failed with
    # "Project snapshot verification failed" on the files that task changed (Jobsite, Dec 15), and the finished work went round again.
    revision, files = data.get('selected_revision', data['revision']), data['manifest']
    files, left = split_paths(hub, files)   # a path no computer holds (dist/x, from an agent's save) is not worth a failed task
    if left:
        hub.log(f'Revision {revision} without what computers never hold: ' + left_text(left))
    if not files:
        return revision, files
    sizes = hub.api('file_sizes', project_id=project, revision=revision)['sizes']
    if len(files) > hub.MAX_FILES or len({name.casefold() for name in files}) != len(files):
        raise RuntimeError('Project has too many files or conflicting file names.')
    if any(type(sizes.get(name)) is not int or sizes[name] < 0 for name in files):
        raise RuntimeError('Cannot verify project size.')
    if sum(sizes[name] for name in files) > maximum * 1024 * 1024:
        raise RuntimeError(f'Project exceeds the {maximum} MiB development workspace limit.')
    with source_cache(project) as cache:
        caps = {'blob': True}
        for name, digest in files.items():
            if not hub.valid_hash(digest):
                raise RuntimeError('Invalid project file hash.')
            dest = hub.local_path(root, name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            hit = cached_file(cache, digest, sizes[name], dest)
            if not hit:
                hub.fetch_file(project, name, digest, revision, dest, caps)
            if dest.stat().st_size != sizes[name] or hub.sha256_file(dest) != digest:
                raise RuntimeError(f'Project snapshot verification failed: {name} (revision {revision})')
            if not hit:
                remember(cache, digest, dest)
    return revision, files


def run_args(policy, source, name, seconds):
    limits(policy)
    if ',' in str(source) or '"' in str(source):
        raise RuntimeError('Choose a worker task directory without commas or double quotes.')
    uid = os.getuid() if hasattr(os, 'getuid') else 1000
    gid = os.getgid() if hasattr(os, 'getgid') else 1000
    if uid == 0:
        raise RuntimeError('Run the development worker as a non-root user.')
    return ['run','--label','aihub.role=build','--detach','--rm','--name',name,'--pull=missing',
            '--network','bridge' if policy['network'] else 'none',
            '--cpus',str(policy['cpus']),'--memory',str(policy['memory_mb'])+'m',
            '--pids-limit','256','--cap-drop=ALL','--security-opt=no-new-privileges',
            '--user',f'{uid}:{gid}','--read-only','--tmpfs','/tmp:rw,nosuid,nodev,size=256m',
            '--env','HOME=/tmp','--mount',f'type=bind,source={source},target=/workspace',
            '--workdir','/workspace','--entrypoint','sleep',IMAGES[policy['profile']],str(seconds)]


@contextlib.contextmanager
def workspace(hub, task, folder, minutes, project_network=None, revision=None):
    policy = task.get('environment')
    if not policy or not policy.get('active') or task.get('from_device') != 'web' or not task.get('project'):
        yield None
        return
    limits(policy)
    cli, _ = check()
    source = Path(tempfile.mkdtemp(prefix='workspace-', dir=folder)).resolve()
    name = 'aihub-'+secrets.token_hex(10)
    seconds = max(1, int(min(minutes,policy['minutes'])*60))
    try:
        revision, files = checkout(hub, task['project'], source, policy['source_mb'], revision)
        args = run_args(policy, source, name, seconds+30)
        if project_network and not policy['network']:
            args[args.index('--network')+1] = project_network
    except Exception:
        shutil.rmtree(source, ignore_errors=True)
        raise
    container = None
    try:
        cid = docker(cli, *args, timeout=300)
        if not re.fullmatch('[0-9a-f]{64}',cid):
            raise RuntimeError('Docker did not return a container ID.')
        container = cid
        if project_network and policy['network']:
            docker(cli, 'network', 'connect', project_network, cid)
        docker(cli, 'exec', cid, 'test', '-w', '/workspace')
        yield dict(name=name, folder=source.name, revision=revision, cli=cli,
                   deadline=time.monotonic()+seconds, profile=policy['profile'], files=dict(files))   # files: aihub-1.65.0 (worker_wrap.py)
    finally:
        try:
            if container:
                docker(cli, 'rm', '--force', container)
        except RuntimeError:
            hub.log('Could not confirm Docker cleanup for '+name+'. Its lifetime is bounded by the task timeout.')

        try:
            # Only discard unchanged checkouts. Keep edits and build products for recovery.
            paths = list(source.rglob('*'))
            if any(p.is_symlink() or getattr(p, 'is_junction', lambda: False)() for p in paths):
                raise OSError
            actual = {p.relative_to(source).as_posix(): p for p in paths if not p.is_dir()}
            if actual.keys() != files.keys() or any(
                    not p.is_file() or hub.sha256_file(p) != files[k] for k,p in actual.items()):
                raise OSError
            for path in actual.values():
                path.unlink()
            for path in reversed(paths):
                if path.is_dir():
                    path.rmdir()
            source.rmdir()
        except OSError:
            hub.log('Retained task workspace: '+str(source))


def instructions(runtime):
    return (f"\n## Development environment\nProject revision {runtime['revision']} is in {runtime['folder']}/. "
            f"Edit that copy. Its root is /workspace in the {runtime['profile']} container. "
            f"Run builds and tests with docker exec {runtime['name']} COMMAND from the task folder. "
            "Use the existing hub save or patch instructions, with paths relative to the project root. "
            "Leave patch files beside TASK.md. Report what you tested and any unavailable dependencies.\n")
