"""Long jobs beside the receiver's loop (client aihub-1.90.0): a deploy's commands, an action, a check, a scheduled test, the watch after a
deploy. Until then each ran inside the loop, so an hour of deploying or watching meant an hour with no check-in, no quick task and no handoff.

A long job the hub hands out is written to jobs/<id>.json beside the config and run by a process of its own (`aihub.py task job --id ID`),
which reports what came of it (receiver_outbox.py). The order is as careful as it was:
- never two jobs in one project folder at once, a watch included: the next deploy waits for the watch of the last one;
- one job that runs commands at a time on the whole computer, in the order the hub gave them; only watches run beside it.
A receiver that stops, restarts or updates itself leaves its jobs running: jobs/<id>.run is touched by the job every BEAT seconds, so the next
receiver sees it. A job whose process is gone is forgotten here and the hub offers it again, as it always did. A job still waiting is started.
When the client on disk went back to one before aihub-1.90.0 (update --rollback or --pin) under a receiver that still runs this code, that program
does not know `task job`: the receiver then does the job itself, inside its loop, as clients did before.
A job runs once: when it is done its process leaves jobs/<id>.done before it takes the job away, and neither the receiver nor a second process
touches a job with that mark. Only add() writes jobs/<id>.json; the receiver counts its starts in jobs/<id>.starts.

The loop tells the hub which jobs are still here (tasks_claim running=[...], hub 1.230.0), so the hub does not hand out again, or give up on, a
job that takes over 30 minutes. With an older hub the loop asks for no new jobs once one is OLD_HUB seconds old, until it is done.
"""
import contextlib
import hashlib
import os
import re
import threading
import time
from pathlib import Path

BEAT = 20
STALE = 120           # a job's .run not touched for this long, twice STALE apart, means that its process is gone (a reused process id)
OLD_HUB = 1500        # under the hub's 30 minutes (CLAIM_TTL)
STARTS = 5            # tries to start a job's process
UNKNOWN = 2           # the exit status of a program that does not know `task job` (argparse)
MOST = 10             # jobs kept here at once: with more the loop leaves new ones on the hub
COMMANDS = ('run', 'check', 'maint_test', 'fixture_cleanup', 'deploy_setup', 'deploy_teardown', 'deploy_rollback', 'rehearse', 'usage_backfill', 'undo', 'save_here', 'app_test', 'break_in')
SAVE = '_save'        # a save that did not work, tried again (save_problems.py): this computer's own job, the hub knows nothing of it
ERRORS = '_errors'    # a look at the log of an app deployed here (aihub-1.99.0, app_errors.py): this computer's own too
OWN = (SAVE, ERRORS)
SAFE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,80}')
_STARTED = {}         # id -> (when, process) of those this receiver started
_SILENT = {}          # id -> when its .run first looked stale


def folder(hub):
    return hub.CONFIG.with_name('jobs')


def _file(hub, id, end='.json'):
    return folder(hub) / (id + end)


def _done(hub, id):
    return _file(hub, id, '.done').exists()


def _starts(hub, job):
    """How often this job's process was started. Not kept in the job itself: writing that could bring back one that was done a moment ago."""
    try:
        return int(_file(hub, job['id'], '.starts').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return job.get('starts', 0)


def key_of(task, conf):
    """What must not be worked on twice at once: the project's folder here, else the project, else the kind of job."""
    if task.get('kind') == 'break_in':   # aihub-1.104.0: it works on a copy of its own, one at a time on this computer, and no deploy waits for it
        return 'kind:break_in'
    entry = (conf.get('projects') or {}).get(task.get('project') or '') if isinstance(conf, dict) else None
    if isinstance(entry, dict) and entry.get('dir'):
        return os.path.realpath(os.path.expanduser(str(entry['dir'])))
    return 'project:' + str(task['project']) if task.get('project') else 'kind:' + str(task.get('kind'))


def listed(hub):
    """The jobs here, oldest first."""
    out = []
    try:
        names = [p for p in folder(hub).iterdir() if p.name.endswith('.json')]
    except OSError:
        return out
    for p in names:
        try:
            job = hub.load(p)
            if isinstance(job, dict) and job.get('id') == p.name[:-5] and isinstance(job.get('task'), dict):
                if _done(hub, job['id']):
                    forget(hub, job['id'])   # written back after it was done
                else:
                    out.append(job)
                continue
        except (OSError, ValueError):
            pass
        with contextlib.suppress(OSError):
            if time.time() - p.stat().st_mtime > 3600:
                p.unlink()   # damaged: the hub offers the job again
    return sorted(out, key=lambda j: (j.get('added') or 0, j['id']))


def is_long(hub, task, conf):
    """Whether this job goes beside the loop: it runs commands, watches, or works in a folder another job here is using."""
    kind = task.get('kind')
    if not SAFE.fullmatch(str(task.get('id') or '')):
        return False
    if kind in COMMANDS or kind == 'deploy_observe':
        return True
    if kind != 'sync':
        return False
    entry = (conf.get('projects') or {}).get(task.get('project') or '')
    if isinstance(entry, dict) and (entry.get('after_pull') or entry.get('docker_stack')):
        return True
    key = key_of(task, conf)
    return any(j.get('key') == key for j in listed(hub))


def add(hub, task, key, lane='', **more):
    """Write a job down; tick() starts it when its turn comes."""
    folder(hub).mkdir(mode=0o700, parents=True, exist_ok=True)
    if _file(hub, task['id'], '.run').exists() and not _running(hub, task['id']):
        forget(hub, task['id'])   # left by a process that was killed
    for end in ('.done', '.starts'):   # the hub offers it again, or a folder's save is tried again: a new round
        with contextlib.suppress(OSError):
            _file(hub, task['id'], end).unlink()
    lane = lane or ('watch' if task.get('kind') in ('deploy_observe', 'undo', 'save_here', 'app_test', 'break_in') else 'work')   # undo: aihub-1.98.0, a person waits for it; the folder's own lock keeps it from a sync
    hub.save(_file(hub, task['id']), dict(id=task['id'], task=task, key=key, lane=lane, added=time.time(), **more))


def _running(hub, id):
    """Whether a job's process is there: its .run is being touched, or this receiver just started it."""
    now = time.time()
    path = _file(hub, id, '.run')
    try:
        pid, seen = int(path.read_text(encoding='utf-8').strip() or 0), path.stat().st_mtime
    except (OSError, ValueError):
        at, proc = _STARTED.get(id, (0, None))
        return bool(proc) and proc.poll() is None and now - at < 60
    if pid and not hub.pid_alive(pid) and now - seen > 2:
        return False
    if now - seen <= STALE:
        _SILENT.pop(id, None)
        return True
    # A computer that slept wakes with an old .run and a live job: only two looks STALE seconds apart count.
    first = _SILENT.setdefault(id, time.monotonic())
    return time.monotonic() - first < STALE


def forget(hub, id):
    _STARTED.pop(id, None); _SILENT.pop(id, None)
    if not SAFE.fullmatch(id):
        return
    for end in ('.json', '.run', '.starts'):
        with contextlib.suppress(OSError):
            _file(hub, id, end).unlink()


def _old_marks(hub):
    with contextlib.suppress(OSError):
        for p in folder(hub).iterdir():
            if p.name.endswith(('.done', '.starts')) and not p.with_name(p.name.rsplit('.', 1)[0] + '.json').exists():
                with contextlib.suppress(OSError):
                    if time.time() - p.stat().st_mtime > 3600:
                        p.unlink()


def tick(hub):
    """Let go of jobs whose process is gone and start those whose turn it is. Returns the jobs still here."""
    for id, (_, proc) in list(_STARTED.items()):
        if proc.poll() is not None and not _file(hub, id).exists():
            _STARTED.pop(id, None)   # done, and its process is reaped
    _old_marks(hub)
    here, live = [], {}
    for job in listed(hub):
        id = job['id']
        if _running(hub, id):
            live[id] = job
        elif _file(hub, id, '.run').exists():
            hub.log(f"job {id} ({job['task'].get('kind')}) stopped before it was done" + ('' if job['task'].get('kind') in OWN else '; the hub offers it again'))
            forget(hub, id)
            continue
        here.append(job)
    busy, working = {j['key'] for j in live.values()}, any(j.get('lane') == 'work' for j in live.values())
    for job in here:
        id, key = job['id'], job['key']
        if id in live:
            continue
        if key in busy or (job.get('lane') == 'work' and working):
            busy.add(key)   # a later job of the same folder keeps its place behind this one
            continue
        at, proc = _STARTED.get(id, (0, None))
        if proc and proc.poll() == UNKNOWN and not _done(hub, id):
            hub.log(f'job {id}: the client on disk is older than this receiver and cannot start it, so it runs here')
            run(hub, id)
            here = [j for j in here if j['id'] != id]
            continue
        if proc and time.time() - at < 60:
            busy.add(key)   # it ended at once without its .run: not again every two seconds
            continue
        if not _file(hub, id).exists() or _done(hub, id):
            forget(hub, id)   # it was done between the look at the list and this one
            continue
        starts = _starts(hub, job)
        if starts >= STARTS:   # its process never got going (a broken install): said, instead of tried for ever
            forget(hub, id)
            if job['task'].get('kind') not in OWN:
                from . import receiver_outbox as outbox
                outbox.send(hub, outbox.keep(hub, 'task', id, 'This computer could not start the job; see receiver.log there', 'failed'), retries=False)
            continue
        with contextlib.suppress(OSError):
            _file(hub, id, '.starts').write_text(str(starts + 1), encoding='utf-8')
        proc = hub.receiver_spawn(hub.receiver_argv('task', 'job', '--id', id))
        _STARTED[id] = (time.time(), proc)
        busy.add(key); working = working or job.get('lane') == 'work'
    return here


def names(jobs):
    """The ids of the hub's jobs among these."""
    return [j['id'] for j in jobs if j['task'].get('kind') not in OWN]


def room(hub, jobs):
    """Whether to ask the hub for more: not with MOST jobs here, nor, with a hub that cannot be told what still runs, past its 30 minutes."""
    ids = names(jobs)
    if len(ids) >= MOST:
        return False
    old = ('tasks_claim', 'running') in getattr(hub, '_NO_ARG', ())
    return not (old and any(time.time() - (j.get('added') or 0) > OLD_HUB for j in jobs if j['id'] in ids))


def rest(hub, seconds):
    """The loop's pause: while jobs are here it looks every two seconds, so the next one starts when the one before it is done."""
    end = time.monotonic() + seconds
    while True:
        left = end - time.monotonic()
        if left <= 0:
            return
        if not folder(hub).is_dir() or not tick(hub):
            time.sleep(left if left < seconds - 1 else seconds)
            return
        time.sleep(min(2, left))


def _load_all(hub):
    """Everything a job may need, now: an update that replaces the client's files while it runs then changes nothing under it."""
    for name in ('projects', 'delta', 'transfer', 'docker_deploy', 'maint_tests', 'rehearsal', 'token_usage', 'token_backfill', 'secrets_local', 'signing',
                 'teamwork', 'agents', 'save_problems', 'receiver', 'receiver_outbox', 'wake', 'undo', 'undo_back', 'tool_list', 'tool_files', 'tool_check', 'talk_find', 'preview_line', 'unsaved', 'app_errors', 'app_tester', 'tester_browser', 'text_runs', 'break_in', 'break_in_box', 'break_in_build', 'break_in_driver', 'break_in_proof', 'break_in_yaml', 'compose_source', 'carry_redact'):
        with contextlib.suppress(Exception):
            hub.client_part(name)


def run(hub, id):
    """`aihub.py task job --id ID`: do one job, in the process tick() started for it."""
    from . import receiver_outbox as outbox
    if not SAFE.fullmatch(id or ''):
        raise ValueError('Unsafe job id: ' + repr(id))
    mark = _file(hub, id, '.run')
    if _done(hub, id):
        return False
    try:
        fd = os.open(mark, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except (FileExistsError, FileNotFoundError):
        return False   # another process has it, or there are no jobs here
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(str(os.getpid()))
    stop = threading.Event()

    def beat():
        while not stop.wait(BEAT):
            with contextlib.suppress(OSError):
                os.utime(mark)
    threading.Thread(target=beat, name='job-beat', daemon=True).start()
    began = False
    try:
        if _done(hub, id):   # done by the process that had .run a moment ago
            return False
        try:
            job = hub.load(_file(hub, id))
        except (OSError, ValueError):
            return False
        task = job['task']; began = True
        _load_all(hub)
        if task.get('kind') == SAVE:
            hub.client_part('save_problems').again(hub, Path(task['folder']))
            return True
        if task.get('kind') == ERRORS:
            hub.client_part('app_errors').run(hub, task)
            return True
        try:
            status, output = hub.handle_task(task, hub.agent_settings())
        except Exception as e:
            status, output = 'failed', str(e)
        item = outbox.keep(hub, 'task', id, output, status)
        hub.log(f"job {id}: {task.get('kind')} {task.get('name') or ''} {task.get('project') or ''} -> {status}: " + (output.splitlines()[0] if output else ''))
        outbox.send(hub, item)   # still listed as here meanwhile, so the hub cannot hand it out again just now
        return True
    finally:
        stop.set()
        if began:
            with contextlib.suppress(OSError):
                _file(hub, id, '.done').touch()   # first: from here on nothing can start it again
        forget(hub, id)


def save_job(root):
    """The job that tries a folder's failed save again."""
    root = str(root)
    return dict(id='save-' + hashlib.sha256(root.encode('utf-8', 'replace')).hexdigest()[:24], kind=SAVE, folder=root)
