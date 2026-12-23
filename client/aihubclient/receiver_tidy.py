"""What the receiver clears away by itself (client aihub-1.90.0): the folders of finished tasks and an endless receiver.log.

Each prompt handoff and board task runs in a folder of its own, tasks/<id>/ beside the config, and none was ever removed. Now a folder goes
KEEP_DAYS after its last change once its answer was sent, and FAILED_DAYS when the run failed or its end is not known. Kept whatever their age:
- the newest KEEP_NEWEST folders, and any task that runs or whose answer still waits to be sent (receiver_outbox.py);
- a folder that holds work found nowhere else: a retained checkout (workspace-..., client/SETUP.md: "Check the worker task folder for retained
  edits"), a patch, or a file the agent made there. agent.json "tasks": {"clean_kept_days": N} lets these go N days after their last change
  too; without it they stay until someone removes them.
agent.json "tasks": {"keep_days": N} changes KEEP_DAYS (0: remove nothing).

receiver.log is moved to receiver.log.1 (and that to .2) once it is over LOG_MAX. Several processes have it open for appending, on Windows it
cannot be renamed meanwhile, so it is copied and then emptied in place.
"""
import contextlib
import os
import re
import shutil
import time

KEEP_DAYS, FAILED_DAYS, KEEP_NEWEST = 14, 45, 20
TALK_DAYS = 30   # aihub-1.93.0: the folder of a conversation, which its next message goes on in (the hub keeps the messages as long)
LOG_MAX, LOG_KEEP = 5_000_000, 2
END = '.aihub-end.json'   # how the run in this folder ended
OURS = {'TASK.md', 'run.log', 'answer.txt', END, '.aihub-talk.json', '.aihub-files.json', '.aihub-folder.json'}   # written by this client, not by the agent
OUR_FOLDERS = {'.claude', 'failed-run', 'shots'}
SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')


def ended(hub, task_id, state):
    """Note in the task's folder how its run ended ('answered' or 'failed')."""
    with contextlib.suppress(OSError):
        folder = hub.CONFIG.with_name('tasks') / task_id
        if folder.is_dir():
            hub.save(folder / END, {'state': state, 'at': time.time()})


def holds_work(folder):
    """Whether something in a task's folder may be found nowhere else: anything this client did not write itself."""
    from . import task_files
    sent = {task_files.FOLDER} if task_files.unchanged(folder) else set()   # aihub-1.93.0: what came with the task, as it came
    with os.scandir(folder) as entries:
        return any(e.is_symlink() or e.name not in (OUR_FOLDERS | sent if e.is_dir(follow_symlinks=False) else OURS) for e in entries)


def last_change(folder):
    newest = os.lstat(folder).st_mtime
    for base, _, files in os.walk(folder):
        for name in [*files, '.']:
            with contextlib.suppress(OSError):
                newest = max(newest, os.lstat(os.path.join(base, name)).st_mtime)
    return newest


def _days(opts, name, default):
    value = opts.get(name, default)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 3650 else default


def clean_tasks(hub):
    """Remove the finished task folders that are past their time. Returns how many went."""
    from . import receiver_outbox as outbox, tasks
    base = hub.CONFIG.with_name('tasks')
    if not base.is_dir() or base.is_symlink():
        return 0
    try:
        opts = tasks.options(hub)
    except RuntimeError:
        return 0   # what this computer wants kept is not known just now
    keep, kept_days = _days(opts, 'keep_days', KEEP_DAYS), _days(opts, 'clean_kept_days', None)
    if not keep:
        return 0
    rows = []
    with os.scandir(base) as entries:
        found = list(entries)
    for entry in found:
        if entry.is_dir(follow_symlinks=False) and SAFE_ID.fullmatch(entry.name) and '..' not in entry.name:
            with contextlib.suppress(OSError):
                rows.append((entry.stat(follow_symlinks=False).st_mtime, entry.name))
    now, gone = time.time(), 0
    for at, name in sorted(rows)[:-KEEP_NEWEST]:
        folder = base / name
        if now - at < keep * 86400:
            continue
        try:
            if tasks._holder(hub, name) or outbox.get(hub, 'answer', name):
                continue
            end = None
            with contextlib.suppress(OSError, ValueError):
                end = hub.load(folder / END)
            days = keep if isinstance(end, dict) and end.get('state') == 'answered' else max(keep, FAILED_DAYS)
            if (folder / '.aihub-talk.json').exists():
                days = max(days, TALK_DAYS)
            if holds_work(folder):
                if kept_days is None or not kept_days:
                    continue
                days = max(days, kept_days)
            if now - last_change(folder) < days * 86400:
                continue
            shutil.rmtree(folder)
            gone += 1
        except OSError as e:
            hub.log(f'Could not remove the old task folder {name}: {e}')
    if gone:
        hub.log(f'Removed {gone} folder(s) of tasks finished long ago')
    return gone


def rotate(hub):
    path = hub.CONFIG.with_name('receiver.log')
    try:
        if path.stat().st_size <= LOG_MAX:
            return False
        for n in range(LOG_KEEP, 1, -1):
            older = path.with_name(f'{path.name}.{n - 1}')
            if older.exists():
                os.replace(older, path.with_name(f'{path.name}.{n}'))
        shutil.copy2(path, path.with_name(path.name + '.1'))
        os.truncate(path, 0)
        return True
    except FileNotFoundError:
        return False
    except OSError as e:
        hub.log('Could not start a new receiver.log: ' + str(e))
        return False


def tick(hub):
    """The receiver, once an hour. A fault here is logged, never fatal."""
    for part in (rotate, clean_tasks):
        try:
            part(hub)
        except Exception as e:
            hub.log('clean-up: ' + repr(e)[:200])
