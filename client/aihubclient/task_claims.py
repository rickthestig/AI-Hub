"""Prompt handoffs: which AI Hub client on this computer asks about or runs a task (one claim file per task, shared by every client of this
user here), and which senders this computer trusts to run tasks without asking. Part of tasks.py until client aihub-1.57.0; tasks.py still
offers every name below. Since aihub-1.92.0 also what was cut off: a note of each task this client took, so that one whose run ended without an
answer (a power cut, a killed process) is answered as cut off and does not stay "running" on the hub for ever."""
import contextlib
import os
import socket
import sys
import time
from pathlib import Path

from . import receiver_outbox as outbox, receiver_tidy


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

# ---- work that was cut off (aihub-1.92.0) ----
# claimed/<id>.json beside the config, written before a task is taken and removed once its answer is written down (receiver_outbox.py) or it is
# no longer ours: the process that runs it, the agent it started, and when each began, since a process number comes back after a restart. Work
# of the board is left out: the hub has its own rule for a board task that stops answering (its lease), and an answer "failed" would have the
# board hand it out again even where the owner turned that off. A hub from 1.238.0 says which tasks are the board's (board); before, one with a
# project or run in the background counts as such.
_NOTE = {}   # the note of the task this process runs: path and content

def _note_path(hub, task_id):
    return hub.CONFIG.with_name('claimed') / (tasks.safe_id(task_id) + '.json')

def _start_of(hub, pid):
    look = getattr(hub, 'process_start', None)   # an older aihub.py beside this module has none
    return look(pid) if look else ''

def claim_note(hub, t):
    """Note that this process is about to take this task. Never allowed to stop it."""
    _NOTE.clear()
    if t.get('board') or t.get('background') is True or t.get('project') or str(t.get('id') or '').startswith('bt_'):
        return
    with contextlib.suppress(OSError):
        path = _note_path(hub, t['id'])
        note = {'id': t['id'], 'at': time.time(), 'pid': os.getpid(), 'start': _start_of(hub, os.getpid())}
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        hub.save(path, note)
        _NOTE.update(hub=hub, path=path, note=note)

def claim_child(pid):
    """The agent this process started for its task: it can outlive this process, and then the work still goes on."""
    if _NOTE:
        with contextlib.suppress(Exception):
            _NOTE['note'].update(child=pid, child_start=_start_of(_NOTE['hub'], pid))
            _NOTE['hub'].save(_NOTE['path'], _NOTE['note'])

def claim_over(hub, task_id):
    _NOTE.clear()
    with contextlib.suppress(OSError, ValueError):
        _note_path(hub, task_id).unlink()

def _runs(hub, pid, start):
    """Whether this very process still runs. When the system does not say since when, a process with that number counts as it."""
    if not isinstance(pid, int) or pid <= 0 or not hub.pid_alive(pid):
        return False
    if sys.platform.startswith('linux'):
        with contextlib.suppress(OSError, IndexError):
            if Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] == 'Z':
                return False   # ended, and nobody has asked for its exit status yet
    now = _start_of(hub, pid)
    return not (start and now) or start == now

def cut_off(hub):
    """The receiver, at each look: answer the tasks this client took whose run is gone. The hub is asked first: only a task it still has as
    taken is answered, and it refuses the answer when another key took it. With the hub away the notes wait for the next look."""
    try:
        notes = sorted(p for p in hub.CONFIG.with_name('claimed').iterdir() if p.name.endswith('.json'))
    except OSError:
        return
    for path in notes:
        try:
            note = hub.load(path)
            if note['id'] + '.json' != path.name:
                raise ValueError('not a note')
            runs = _runs(hub, note.get('pid'), note.get('start')) or _runs(hub, note.get('child'), note.get('child_start'))
        except (OSError, ValueError, KeyError, TypeError):
            with contextlib.suppress(OSError):
                if time.time() - path.stat().st_mtime > 3600:
                    path.unlink()   # damaged
            continue
        if runs:
            continue
        tid = note['id']
        if outbox.get(hub, 'answer', tid) is None:
            try:
                d = hub.api('prompt_handoff_get', _retries=False, _timeout=20, handoff_id=tid)
            except Exception as e:
                if not outbox.refused(hub, e):
                    return
                d = {}
            if d.get('status') == 'claimed' and not d.get('board'):
                host = socket.gethostname()
                hub.log(f'Prompt handoff {tid} was cut off here: its run is gone, so it is answered as failed')
                receiver_tidy.ended(hub, tid, 'failed')
                outbox.send(hub, outbox.keep(hub, 'answer', tid, f'Cut off: {host} stopped or restarted while this ran, so it did not finish. '
                                             f'What it had done until then may be in {hub.CONFIG.with_name("tasks") / tid} on {host}.', 'failed', hold=0), retries=False)
        with contextlib.suppress(OSError):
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
