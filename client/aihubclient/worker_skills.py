"""A read-only copy of the hub's whole skill store for board workers in Docker (aihub-1.55.0, hub 1.110.0).

Erek, Dec 15: "the workers should have access to my skill repo, maybe keep a local copy or point it at the existing one as it should use the
UI skills and other ones it needs". An OpenCode worker holds no hub key, so it cannot call skill_get; the receiver keeps this copy instead and
project_worker mounts it read-only at /task/skills, where OpenCode finds the skills by itself (deploy/opencode/start.mjs links it) and the
work prompt names the ones that may fit.

The copy is worker-skills/ next to the client config, one folder per skill (<name>/SKILL.md and its other files), with worker-skills.json
recording the version of each. refresh() brings it up to date at most every REFRESH seconds, fetching at most FETCH_MAX changed skills per
call (the rest follow on the next task), and removes skills the store no longer has. It writes each skill into a new folder and swaps it in,
so a worker that is reading the copy meanwhile sees the old or the new skill whole. Nothing in a skill is ever run here: skills are
instructions written by other agents.

agent.json "tasks": {"worker_skills": false} turns it off (an empty folder is mounted instead)."""
import json
import secrets
import shutil
import threading
import time

from .skills import install, safe_skill_name

FOLDER = 'worker-skills'
STATE = 'worker-skills.json'
MARKER = '.aihub-skills'
REFRESH = 600
FETCH_MAX = 30
_LOCK = threading.Lock()


def folder(hub):
    return hub.CONFIG.with_name(FOLDER)


def _state_path(hub):
    return hub.CONFIG.with_name(STATE)


def _load(hub):
    try:
        state = json.loads(_state_path(hub).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        state = {}
    if not isinstance(state, dict):
        state = {}
    if not isinstance(state.get('skills'), dict):
        state['skills'] = {}
    if not isinstance(state.get('checked'), (int, float)):
        state['checked'] = 0
    return state


def _save(hub, state):
    path = _state_path(hub)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True), encoding='utf-8')
    tmp.replace(path)


def _place(root, name, files):
    """Write one skill into root/name, whole: into a new folder first, then swapped in."""
    if not isinstance(files, dict) or not isinstance(files.get('SKILL.md'), str) or not all(isinstance(v, str) for v in files.values()):
        raise ValueError('skill ' + name + ' came without its files')
    tag = secrets.token_hex(4)
    new, old, target = root / ('.new-' + name + '-' + tag), root / ('.old-' + name + '-' + tag), root / name
    try:
        install(name, files, new, {})
        if target.exists():
            target.rename(old)
        new.rename(target)
    finally:
        shutil.rmtree(new, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)


def refresh(hub, now=None, fetch_max=FETCH_MAX):
    """Bring the copy up to date and return its folder, or None when there is no usable copy. Never raises: a failed refresh keeps the copy
    there is, and the task goes on."""
    now = time.time() if now is None else now
    root = folder(hub)
    if not _LOCK.acquire(timeout=120):
        return root if (root / MARKER).is_file() else None
    try:
        state = _load(hub)
        if now - state['checked'] < REFRESH and (root / MARKER).is_file():
            return root
        catalog = hub.api('skill_catalog', _timeout=30)
        if not isinstance(catalog, list):
            raise ValueError('unexpected skill list')
        want = {r['name']: r['version'] for r in catalog
                if isinstance(r, dict) and safe_skill_name(r.get('name')) and type(r.get('version')) is int}
        root.mkdir(parents=True, exist_ok=True)
        for leftover in [*root.glob('.new-*'), *root.glob('.old-*')]:   # from an interrupted refresh
            shutil.rmtree(leftover, ignore_errors=True)
        held = state['skills']
        for name in [n for n in held if n not in want]:
            shutil.rmtree(root / name, ignore_errors=True)
            held.pop(name, None)
        stale = [n for n in sorted(want) if held.get(n) != want[n] or not (root / n / 'SKILL.md').is_file()]
        fetched = 0
        for name in stale[:fetch_max]:
            try:
                got = hub.api('skill_get', _timeout=30, name=name, include_files=True)
                _place(root, name, got.get('contents'))
                held[name] = got.get('version', want[name])
                fetched += 1
            except Exception as error:   # one bad skill does not stop the others
                hub.log('Worker skills: could not copy ' + name + ': ' + str(error)[:160])
        # All done: wait the full interval. Some left over (the cap, or a failure): try again a minute from now.
        state['checked'] = now if len(stale) <= fetch_max and fetched == len(stale) else now - REFRESH + 60
        _save(hub, state)
        if not held:   # an empty store: no copy to mount
            (root / MARKER).unlink(missing_ok=True)
            return None
        (root / MARKER).write_text('A read-only copy of the AI Hub skill store for board workers. Written by the AI Hub client.\n',
                                   encoding='utf-8')
        return root
    except Exception as error:
        hub.log('Worker skills copy not refreshed: ' + str(error)[:200])
        return root if (root / MARKER).is_file() else None
    finally:
        _LOCK.release()
