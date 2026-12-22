"""Prompt handoffs: saving a board task's change on its project with this computer's own key when the agent left hub-changes.patch instead of
saving it itself (client aihub-1.34.0), with the project's secrets kept out of what is sent. Part of tasks.py until client aihub-1.57.0;
tasks.py still offers every name below."""
import contextlib
import json
import socket
from pathlib import Path


def _secret_env(hub, project, use, agent):
    """(environment or None, values to scrub). A required secret this computer lacks stops the task with a line saying how to set it."""
    fn = getattr(hub, 'secret_env', None)
    if not fn or not project:
        return None, []
    return fn(project, use, agent)

def _scrub(hub, text, values):
    fn = getattr(hub, 'secret_scrub', None)
    return fn(text, values) if fn and values else text

def _hub_save(hub, t, folder):
    """After a board task for a project: save the hub-changes.patch its agent left when it could not save itself (client aihub-1.34.0). Returns a
    line for the answer, '' when there was nothing to save. A patch under another name is only pointed out: it may not be meant for the hub."""
    project = t.get('project') or ''
    if not isinstance(project, str) or not project:
        return ''
    host = socket.gethostname()
    hp = tasks._hp(hub)
    patch = folder / hp.PATCH_FILE
    if not patch.is_file():
        left = hp.others(folder)
        if len(left) != 1:
            return ''
        return (f'\n\n(The run left {left[0]} in {folder} on {host} and did not save it on the hub. To save it on the project from there: '
                f'aihub.py task save --id {t["id"]} --file {left[0]})')
    held = getattr(hub, 'secrets_in', None)
    found = held(patch.read_text(encoding='utf-8', errors='ignore')) if held else set()
    if found:   # aihub-1.39.0: a value this computer keeps never goes to the hub
        return (f'\n\n(The run left {hp.PATCH_FILE} in {folder} on {host}, but it holds the value of {", ".join(sorted(found))}, so it was not '
                f'saved on the hub. Take the value out and read it from the environment instead, then: aihub.py task save --id {t["id"]})')
    tasks._check_lease(t)
    tasks._report(hub, t['id'], 'running', f'saving its change on the hub from {host}')
    tasks._check_lease(t)
    try:
        r = hp.save(hub, project, patch, event_id='task-' + tasks.safe_id(t['id']), device=host)
    except Exception as e:  # PatchError, or the hub refused it (a conflict, a guard, a Git link rule)
        hub.log(f'Prompt handoff {t["id"]}: its hub-changes.patch was not saved: {e}')
        return (f'\n\n(The run could not save its change on the hub itself, and saving its hub-changes.patch from {host} did not work either: '
                f'{tasks._cut(str(e), 400)} The patch is still in {folder}; to try again there: aihub.py task save --id {t["id"]})')
    hub.log(f'Prompt handoff {t["id"]}: saved its hub-changes.patch as revision {r.get("revision")}')
    merged = ' (merged onto the latest revision)' if r.get('merged_over') else ''
    return (f'\n\n(The run could not save its change on the hub itself, so {host} saved its hub-changes.patch: revision {r.get("revision")}'
            f'{merged}.)')

def save_left(hub, task_id, project='', base=None, file='', summary='', dry_run=False):
    """`aihub.py task save`: save a patch a task run here left in its folder (hub-changes.patch, the only other patch there, or --file) on a
    project. Returns what to print."""
    tid = tasks.safe_id(task_id)
    hp = tasks._hp(hub)
    folder = (hub.CONFIG.with_name('tasks').resolve() / tid)
    if file:
        given = Path(file).expanduser()
        found = [p for p in ([given] if given.is_absolute() else [Path.cwd() / given, folder / given]) if p.is_file()]
        if not found:
            raise SystemExit(f'No patch file {file} (looked in {Path.cwd()} and {folder})')
        patch = found[0]
    elif (folder / hp.PATCH_FILE).is_file():
        patch = folder / hp.PATCH_FILE
    else:
        left = hp.others(folder)
        if len(left) != 1:
            raise SystemExit(f'No hub-changes.patch in {folder}' + (f'; it has {", ".join(left)}: name one with --file' if left else ''))
        patch = folder / left[0]
    if not project:
        with contextlib.suppress(Exception):
            project = hub.api('prompt_handoff_get', handoff_id=tid).get('project') or ''
    if not project:
        raise SystemExit('Which project should it go to? Give its id with --project (the portal shows it on the project, and in its address)')
    r = hp.save(hub, project, patch, base=base, summary=summary, event_id='' if dry_run else 'task-' + tid, device=socket.gethostname(),
                       dry_run=dry_run)
    if dry_run:
        if r.get('conflicts'):
            return 'It would not apply:\n' + json.dumps(r['conflicts'], indent=1)[:4000]
        return (f'It applies: it would be revision {r.get("would_be_revision")}' + (' (merged onto the latest)' if r.get('would_merge') else '')
                + '.\n' + (r.get('diff') or ''))
    return f'Saved {patch.name} on the project as revision {r.get("revision")}' + (' (merged onto the latest)' if r.get('merged_over') else '') + '.'


# Last, so that either module can be imported first: tasks.py imports the names above from here.
from . import tasks
