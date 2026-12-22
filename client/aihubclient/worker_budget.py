"""Per-computer budget for Docker worker starts and image pulls (client aihub-1.76.0, Docker plan priorities 4 and 6).

Everything here is off unless the computer's owner turns it on in agent.json "tasks", so a computer that sets nothing behaves as before:

- max_parallel_starts (a whole number, default 0 = no limit): at most this many `docker compose up` starts and stack-update image pulls at
  once on this computer. An attempt that finds every slot taken waits for one (the wait is recorded in worker-timings as start_queue) and
  never shares anything with the other attempts: each still has its own network, workspace and credentials. A slot is an operating-system
  file lock, so it is let go when the process holding it ends, also after a crash or a cancel.
- min_free_mb (a whole number, default 0 = off): before a start, wait while the computer has less memory available than this (Linux,
  /proc/meminfo MemAvailable; elsewhere the check is skipped). After MEMORY_WAIT seconds it gives up with a clear message, and the board
  sends the task again later.
- fast_health (true or false, default false): trial a quicker startup health probe for the OpenCode container (start_interval), only on a
  Docker engine with API 1.44 or later. The probe's command, its authenticated check and the network checks stay as they are.
- prefetch_profiles (a list of build profile names, default none): profile images that worker_stack pulls during an idle update even when
  this computer does not have them yet, so the first task that needs one does not wait for the pull.

Standard library only, like the rest of the client.
"""
import contextlib
import json
from pathlib import Path
import time

SLOTS = '.aihub-start-slots'   # inside the stack folder; one lock file per slot
MAX_SLOTS = 16
MEMORY_WAIT = 300              # seconds a start waits for free memory before it gives up
FAST_HEALTH = {'start_period': '60s', 'start_interval': '500ms'}
FAST_HEALTH_API = (1, 44)      # Docker Engine 25: the first that takes start_interval


def _int(opts, key, top):
    value = (opts or {}).get(key, 0)
    if type(value) is not int or value < 0:
        return 0
    return min(value, top)


def start_limit(opts):
    return _int(opts, 'max_parallel_starts', MAX_SLOTS)


def memory_floor(opts):
    return _int(opts, 'min_free_mb', 1 << 20)


def prefetch(opts):
    """The profile names to keep pulled here (only known ones; the images come from development.IMAGES, never from the hub)."""
    from . import development as dev
    names = (opts or {}).get('prefetch_profiles') or []
    if not isinstance(names, list):
        return []
    return [n for n in dict.fromkeys(names) if isinstance(n, str) and n in dev.IMAGES]


def _lock(handle):
    try:
        import fcntl
    except ImportError:   # Windows
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(handle):
    with contextlib.suppress(ImportError, OSError):
        import fcntl
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return
    with contextlib.suppress(ImportError, OSError):
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def _take(folder, limit):
    for i in range(limit):
        handle = open(folder / ('slot-' + str(i)), 'a+')
        try:
            _lock(handle)
            return handle
        except OSError:
            handle.close()
    return None


@contextlib.contextmanager
def slot(stack, limit, wait, sleep=time.sleep, clock=time.monotonic):
    """Hold one of `limit` start slots for this computer's stack folder; yields the seconds spent waiting. limit 0 holds nothing.
    TimeoutError when no slot came free within `wait` seconds."""
    if limit <= 0:
        yield 0.0
        return
    folder = Path(stack) / SLOTS
    folder.mkdir(exist_ok=True)
    began = clock()
    while True:
        handle = _take(folder, limit)
        if handle is not None:
            break
        if clock() - began >= wait:
            raise TimeoutError(f'All {limit} worker start slot(s) on this computer stayed busy for {int(wait)} seconds.')
        sleep(1.0)
    try:
        yield round(clock() - began, 2)
    finally:
        _unlock(handle)
        handle.close()


def available_mb(path='/proc/meminfo'):
    """MemAvailable in MB, or None where it cannot be read (not Linux)."""
    try:
        text = Path(path).read_text(encoding='ascii')
    except (OSError, UnicodeError):
        return None
    for line in text.splitlines():
        if line.startswith('MemAvailable:'):
            parts = line.split()
            with contextlib.suppress(IndexError, ValueError):
                return int(parts[1]) // 1024
    return None


def wait_for_memory(floor, wait=MEMORY_WAIT, read=available_mb, sleep=time.sleep, clock=time.monotonic):
    """Wait until at least `floor` MB is free. Returns the seconds waited; RuntimeError after `wait` seconds. floor 0, or a computer
    that cannot tell, waits for nothing."""
    if floor <= 0:
        return 0.0
    began = clock()
    while True:
        free = read()
        if free is None or free >= floor:
            return round(clock() - began, 2)
        if clock() - began >= wait:
            raise RuntimeError(f'This computer has {free} MB of memory free, under the {floor} MB that agent.json tasks.min_free_mb asks '
                               'for before a worker starts; the task will be tried again later.')
        sleep(5.0)


def api_version(cli, docker):
    """The Docker engine's API version as a tuple, or None."""
    try:
        text = docker(cli, 'version', '--format', '{{.Server.APIVersion}}').strip()
        return tuple(int(x) for x in text.split('.')[:2])
    except (RuntimeError, OSError, ValueError):
        return None


def fast_health_file(folder, service='opencode'):
    """A Compose override that only shortens the startup probe interval of `service`. JSON is YAML, so Compose reads it as is."""
    path = Path(folder) / 'compose.fast-health.yaml'
    path.write_text(json.dumps({'services': {service: {'healthcheck': FAST_HEALTH}}}, indent=1) + '\n', encoding='utf-8')
    return path


def _when(text):
    """Docker's RFC 3339 time (nanoseconds, Z or an offset) as a Unix time, or None."""
    from datetime import datetime
    if not isinstance(text, str) or not text or text.startswith('0001-'):
        return None
    text = text.strip().replace('Z', '+00:00')
    head, _, rest = text.partition('.')
    if rest:
        digits = ''.join(c for c in rest if c.isdigit())
        zone = rest[len(digits):]
        text = head + '.' + (digits[:6] or '0') + zone
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def health_lag(state, returned):
    """From a container's .State (docker inspect) and the time Compose returned: (seconds from the container's start to its first passing
    health check, seconds from that check to Compose returning). Either is None when it cannot be told, or looks wrong (clock skew)."""
    if not isinstance(state, dict):
        return None, None
    started = _when(state.get('StartedAt'))
    log = (state.get('Health') or {}).get('Log') or []
    passed = sorted(t for t in (_when(e.get('End')) for e in log if isinstance(e, dict) and e.get('ExitCode') == 0) if t)
    if not passed:
        return None, None
    ready = passed[0]
    to_ready = round(ready - started, 2) if started and 0 <= ready - started <= 600 else None
    lag = round(returned - ready, 2) if 0 <= returned - ready <= 600 else None
    return to_ready, lag


def env_flag(opts, key):
    return (opts or {}).get(key) is True


def describe(opts):
    """One line for `aihub.py worker-stack status`: which budget settings are on here."""
    parts = []
    if start_limit(opts):
        parts.append(f'{start_limit(opts)} start(s) at once')
    if memory_floor(opts):
        parts.append(f'starts wait for {memory_floor(opts)} MB free')
    if env_flag(opts, 'fast_health'):
        parts.append('fast startup probe')
    if prefetch(opts):
        parts.append('prefetch ' + ', '.join(prefetch(opts)))
    return 'Worker budget: ' + ('; '.join(parts) if parts else 'none set (agent.json tasks)') + '.'

