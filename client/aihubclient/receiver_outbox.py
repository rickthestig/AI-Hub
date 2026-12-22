"""Answers this computer owes the hub (client aihub-1.90.0): what came of a queued job (a deploy, an action) and the answers to prompt handoffs.

Each one is written to unsent/ beside the config before it is sent, readable only by this account (an answer may hold private text), and goes
again once the hub took it. When the hub cannot be reached the receiver sends what is left at each look, so a short outage no longer loses
finished work. A job the hub offers again is answered from here and does not run twice.

Bounded: at most KEEP_ITEMS items and KEEP_BYTES, none older than KEEP_DAYS. Every function takes `hub`, the running aihub program.
"""
import contextlib
import hashlib
import os
import re
import time

FOLDER = 'unsent'
KEEP_ITEMS, KEEP_BYTES, KEEP_DAYS = 200, 50_000_000, 14
MAX_TEXT = 2_000_000   # what the hub keeps of one log (hubstore/deploys.py)
REFUSED_DAYS = 2       # a job's answer the hub did not take yet waits this long for the hub to offer the job again
HOLD = 120             # seconds the process that made an answer has to send it itself before the receiver does
REFUSED = re.compile(r'(?i)no such running task|no such prompt handoff|already has an answer|not yours to answer|expired|lease|reply is empty|unknown operation')


def folder(hub):
    return hub.CONFIG.with_name(FOLDER)


def _path(hub, kind, id):
    id = str(id)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', id) or '..' in id:
        id = 'x' + hashlib.sha256(id.encode('utf-8', 'replace')).hexdigest()[:32]
    return folder(hub) / f'{kind}-{id}.json'


def keep(hub, kind, id, text, state='', hold=HOLD):
    """Write an answer down before it is sent and return it. kind 'task' (state done, failed or skipped) or 'answer' (state failed or '').
    Where nothing can be written (a full disk) the answer is still returned, so it is sent once as before."""
    text = str(text or '')
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT // 10] + '\n… cut …\n' + text[-(MAX_TEXT - MAX_TEXT // 10):]
    now = time.time()
    item = dict(kind=kind, id=str(id), state=state, text=text, kept=now, hold=now + hold, refused=0)
    try:
        folder(hub).mkdir(mode=0o700, parents=True, exist_ok=True)
        hub.save(_path(hub, kind, id), item)
        _bound(hub, item)
    except OSError as e:
        hub.log(f'Could not write down the answer to {id} before sending it: {e}')
    return item


def get(hub, kind, id):
    try:
        item = hub.load(_path(hub, kind, id))
    except (OSError, ValueError):
        return None
    return item if isinstance(item, dict) and item.get('id') == str(id) else None


def drop(hub, kind, id):
    with contextlib.suppress(OSError):
        _path(hub, kind, id).unlink()


def _files(hub):
    """(path, stat) of what waits here, oldest first. Files a crash left half written (.tmp) are not items."""
    out = []
    with contextlib.suppress(OSError):
        for p in folder(hub).iterdir():
            with contextlib.suppress(OSError):
                if p.name.endswith('.json') and not p.is_symlink():
                    out.append((p, p.stat()))
    return sorted(out, key=lambda x: x[1].st_mtime)


def _bound(hub, newest=None):
    rows, now = _files(hub), time.time()
    total = sum(s.st_size for _, s in rows)
    mine = _path(hub, newest['kind'], newest['id']) if newest else None
    for i, (p, s) in enumerate(rows):
        if p == mine or not (now - s.st_mtime > KEEP_DAYS * 86400 or len(rows) - i > KEEP_ITEMS or total > KEEP_BYTES):
            continue
        total -= s.st_size
        hub.log(f'Dropped an answer the hub never took: {p.stem}')
        with contextlib.suppress(OSError):
            p.unlink()
    with contextlib.suppress(OSError):   # what a crash left half written
        for p in folder(hub).glob('*.tmp'):
            if now - p.stat().st_mtime > 86400:
                p.unlink()


def refused(hub, error):
    """Whether the hub itself turned the answer down (a job already closed, a claim that ran out), so sending it again cannot help. An outage, a
    server error, a paused key or a stopped hub is not a refusal."""
    if 'agent is stopped' in str(error):
        return False
    code = getattr(error.__cause__, 'code', None)
    if isinstance(code, int):
        return code in (400, 404, 409, 410, 413, 422)
    return not isinstance(error, hub.TransientError) and not isinstance(error.__cause__, (OSError, hub.TransientError)) and bool(REFUSED.search(str(error)))


def send(hub, item, retries=True):
    """Send one answer. 'sent', 'refused' (the hub does not take it) or 'waiting' (it stays here and is sent again later)."""
    extra = {} if retries else {'_retries': False}
    try:
        if item['kind'] == 'task':
            hub.api('tasks_report', task_id=item['id'], status=item['state'], result=item['text'], **extra)
        else:
            hub.api('prompt_handoff_reply', handoff_id=item['id'], reply=item['text'], **({'failed': True} if item['state'] == 'failed' else {}), **extra)
    except Exception as e:
        if not refused(hub, e):
            if get(hub, item['kind'], item['id']):
                if item.get('hold'):   # said once, not at every look
                    hub.save(_path(hub, item['kind'], item['id']), dict(item, hold=0))
                    hub.log(f"The answer to {item['id']} did not reach the hub ({str(e)[:200]}); it is kept here and sent again")
            return 'waiting'
        if get(hub, item['kind'], item['id']) is None:
            return 'sent'   # another process here (the receiver, or the job itself) sent it meanwhile
        if item['kind'] == 'task':
            # The hub may hand this job out again (after 30 minutes with no news): its answer waits for that instead of a second run.
            hub.save(_path(hub, 'task', item['id']), dict(item, hold=0, refused=time.time()))
        else:
            _leave(hub, item)
            drop(hub, 'answer', item['id'])
        hub.log(f"The hub did not take the answer to {item['id']}: {str(e)[:200]}")
        return 'refused'
    drop(hub, item['kind'], item['id'])
    return 'sent'


def _leave(hub, item):
    """An answer the hub no longer takes stays in the task's own folder, for the person here."""
    with contextlib.suppress(OSError):
        base = hub.CONFIG.with_name('tasks') / item['id']
        if base.is_dir() and not base.is_symlink():
            with os.fdopen(os.open(base / 'answer.txt', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
                f.write(item['text'])


def resend(hub):
    """The receiver, at each look: send what waits here, oldest first, and stop at the first one that cannot reach the hub."""
    if not folder(hub).is_dir():
        return
    now, sent = time.time(), 0
    for p, s in _files(hub):
        try:
            item = hub.load(p)
            if not (isinstance(item, dict) and item.get('kind') in ('task', 'answer') and isinstance(item.get('text'), str) and item.get('id')):
                raise ValueError('not an answer')
        except (OSError, ValueError):
            if now - s.st_mtime > 3600:
                with contextlib.suppress(OSError):
                    p.unlink()   # damaged: nothing to send
            continue
        if item.get('refused'):
            if now - item['refused'] > REFUSED_DAYS * 86400:
                drop(hub, item['kind'], item['id'])
            continue
        if item.get('hold', 0) > now:
            continue
        got = send(hub, item, retries=False)
        if got == 'waiting':
            break
        sent += got == 'sent'
    if sent:
        hub.log(f'Sent {sent} answer(s) kept from before')
    _bound(hub)
