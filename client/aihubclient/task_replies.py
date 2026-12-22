"""Prompt handoffs: the answers to tasks sent from this computer, kept in ~/.config/ai-hub/replies/<id>.md and shown in a note once.
Part of tasks.py until client aihub-1.57.0; tasks.py still offers every name below."""
import time


def reply_path(hub, task_id):
    tid = tasks.safe_id(task_id)
    base = hub.CONFIG.with_name('replies').resolve()
    target = (base / f'{tid}.md').resolve()
    if target.parent != base:
        raise ValueError('Unsafe task id: ' + repr(task_id))
    return target

def _stamp(t):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(t or 0))

def save_reply(hub, d):
    """Write a finished task sent from here to replies/<id>.md (the whole answer) and return the path."""
    path = reply_path(hub, d['id'])
    path.parent.mkdir(parents=True, exist_ok=True)
    who = d.get('claimed_label') or d.get('to_label') or ''
    lines = [f"# Task {d['id']}: {d['status']}", '', f"To: {d.get('to_label', '')}" + (f' (taken by {who})' if who and who != d.get('to_label') else ''),
             f"Sent: {_stamp(d.get('created'))}", f"Finished: {_stamp(d.get('finished'))}", '', '## Task', '', d.get('prompt') or '', '', '## Answer', '',
             d.get('reply') or d.get('detail') or '(no answer)', '']
    path.write_text('\n'.join(lines), encoding='utf-8')
    return path

def _arrived(hub, d):
    path = save_reply(hub, d)
    who = d.get('claimed_label') or d.get('to_label') or 'The other side'
    head = {'answered': f'{who} answered your task', 'failed': f'{who} could not do your task', 'declined': f'{who} declined your task',
            'cancelled': 'Your task was withdrawn', 'expired': 'Nobody took your task before it expired'}.get(d['status'], 'Your task is ' + d['status'])
    body = d.get('reply') or d.get('detail') or ''
    hub.log(f"prompt handoff {d['id']}: {d['status']}")
    hub.receiver_notice(head + (':\n\n' + tasks._cut(body, tasks.NOTICE_CHARS) if body else '.') + f'\n\nSaved in {path}')


# Last, so that either module can be imported first: tasks.py imports the names above from here.
from . import tasks
