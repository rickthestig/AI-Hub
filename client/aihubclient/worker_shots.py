"""Screenshots for the board's UI review (aihub-1.59.0, hub 1.121.0; hubstore/board_shots.py on the hub).

A board worker on UI work is asked to leave small before and after pictures of the pages it changed in shots/ of its task folder (an OpenCode
worker in Docker leaves them in /task/out/shots, and keep() copies them here before that folder goes). send() gives them to the hub with
board_shot_put while this computer's claim on the work is still its own, just before the answer goes back. fetch() puts the pictures of the
work under review in shots/ of a reviewer's task folder when its prompt says it has some.

Only regular files with the names the hub takes (before-<page>.png and after-<page>.png, or .jpg, .jpeg or .webp) are sent, never a link,
each at most SHOT_MAX bytes and at most SHOTS_MAX of them. Nothing here fails the work: a hub too old for pictures, a picture it refuses or a
folder that cannot be read is logged and the answer goes back as usual."""
import base64
import contextlib
import re
import shutil

FOLDER = 'shots'
NAME = re.compile(r'^(before|after)-[a-z0-9][a-z0-9-]{0,39}\.(png|jpe?g|webp)$')
FETCHED = re.compile(r'^(task-\d{1,3}-)?(before|after)-[a-z0-9][a-z0-9-]{0,39}\.(png|jpe?g|webp)$')
SHOT_MAX = 600 * 1024
SHOTS_MAX = 8
MARK = 'AI Hub screenshots for this review'


def _pictures(where):
    """The pictures in folder `where` that may be sent: [(name, path)], sorted, at most SHOTS_MAX."""
    out = []
    with contextlib.suppress(OSError):
        if not where.is_dir() or where.is_symlink():
            return []
        for p in sorted(where.iterdir()):
            if NAME.match(p.name) and not p.is_symlink() and p.is_file() and 0 < p.stat().st_size <= SHOT_MAX:
                out.append((p.name, p))
    return out[:SHOTS_MAX]


def keep(out, folder):
    """Copy the pictures a Docker worker left in out/shots to folder/shots (its output folder is removed after the run)."""
    pics = _pictures(out / FOLDER)
    if not pics:
        return 0
    dest = folder / FOLDER
    with contextlib.suppress(OSError):
        dest.mkdir(exist_ok=True)
        for name, p in pics:
            shutil.copyfile(p, dest / name, follow_symlinks=False)
        return len(pics)
    return 0


def send(hub, handoff_id, folder):
    """Give the hub the pictures in folder/shots for the claimed work handoff_id; how many it kept."""
    sent = 0
    for name, p in _pictures(folder / FOLDER):
        try:
            data = base64.b64encode(p.read_bytes()).decode('ascii')
            hub.api('board_shot_put', _retries=False, _timeout=30, handoff_id=handoff_id, name=name, data=data)
            sent += 1
        except (OSError, RuntimeError) as e:
            text = str(e)
            log = getattr(hub, 'log', None)
            if log:
                log(f'Screenshot {name} for {handoff_id} not sent: {text[:200]}')
            if 'Unknown' in text or 'unknown' in text or 'not yours' in text or 'lease' in text.lower():
                break   # a hub without pictures, or the claim is gone: the rest would fail the same way
    return sent


def fetch(hub, handoff_id, folder, prompt):
    """Put the pictures of the work under review in folder/shots when the review prompt lists some; how many."""
    if MARK not in (prompt or ''):
        return 0
    try:
        shots = hub.api('board_shots_for_review', _retries=False, _timeout=60, handoff_id=handoff_id).get('shots') or []
    except (RuntimeError, AttributeError) as e:
        log = getattr(hub, 'log', None)
        if log:
            log(f'Screenshots for the review {handoff_id} not fetched: {str(e)[:200]}')
        return 0
    dest = folder / FOLDER
    got = 0
    with contextlib.suppress(OSError):
        dest.mkdir(exist_ok=True)
        for s in shots[:SHOTS_MAX * 10]:
            name = s.get('name') if isinstance(s, dict) else None
            if not isinstance(name, str) or not FETCHED.match(name):
                continue
            try:
                raw = base64.b64decode(s.get('data') or '', validate=True)
            except (ValueError, TypeError):
                continue
            if 0 < len(raw) <= SHOT_MAX:
                (dest / name).write_bytes(raw)
                got += 1
    return got
