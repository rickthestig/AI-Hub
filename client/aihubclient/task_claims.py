"""Prompt handoffs: which AI Hub client on this computer asks about or runs a task (one claim file per task, shared by every client of this
user here), and which senders this computer trusts to run tasks without asking. Part of tasks.py until client aihub-1.57.0; tasks.py still
offers every name below."""
import contextlib
import os
import time


def _lock_path(task_id):
    return tasks.ASKING_DIR / (tasks.safe_id(task_id) + '.pid')

def _holder(hub, task_id):
    """The process id of a helper on this computer (this client's or another's) that is asking about or running this task now, else None."""
    path = _lock_path(task_id)
    try:
        text = path.read_text(encoding='utf-8').strip()
        age = time.time() - path.stat().st_mtime
    except (OSError, ValueError):
        return None
    try:
        pid = int(text or 0)
    except ValueError:
        pid = 0
    if not pid:
        return -1 if age < 60 else None  # just made, its id not written yet
    return pid if pid != os.getpid() and hub.pid_alive(pid) else None

def _take(hub, task_id):
    """Claim this task's question for this process; False when another helper here has it.

    With no place to keep the claim (a read-only home, say) it goes ahead unclaimed."""
    path = _lock_path(task_id)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return True
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if _holder(hub, task_id):
                return False
            with contextlib.suppress(OSError):
                path.unlink()  # its helper ended without cleaning up
            continue
        except OSError:
            return True
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(str(os.getpid()))
        return True
    return False

def _release(task_id):
    path = _lock_path(task_id)
    with contextlib.suppress(OSError, ValueError):
        if int(path.read_text(encoding='utf-8').strip() or 0) == os.getpid():
            path.unlink()

def still_waiting(hub, task_id):
    """Whether a task is still waiting here, for a question on screen: False once it was taken, withdrawn, cancelled or expired (the question then
    comes down); True when the hub cannot be asked just now."""
    try:
        d = hub.api('prompt_handoff_get', _retries=False, _timeout=20, handoff_id=task_id)
    except Exception as e:
        return 'No such prompt handoff' not in str(e)
    return isinstance(d, dict) and d.get('status') == 'pending' and not d.get('claimed_by')

def trusted(opts, task):
    """auto mode runs a task unasked only when its sender is listed in tasks.from: a computer id (pc-…), a client or connector name, a key id, or *."""
    listed = opts.get('from') or []
    if not isinstance(listed, list):
        return False
    names = {x.strip().casefold() for x in listed if isinstance(x, str) and x.strip()}
    if '*' in names:
        return True
    return any(str(v).casefold() in names for v in (task.get('from_device'), task.get('from_pc'), task.get('from_label')) if v)

def _state_path(hub):
    return hub.CONFIG.with_name('tasks-state.json')

def _load_state(hub):
    try:
        state = hub.load(_state_path(hub))
    except (FileNotFoundError, ValueError, OSError):
        return {}
    return state if isinstance(state, dict) else {}


# Last, so that either module can be imported first: tasks.py imports the names above from here.
from . import tasks
