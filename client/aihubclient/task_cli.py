"""`aihub.py task ...`: send a task to another computer or a connector, list, wait for and show answers, and save a patch a task left.
Part of tasks.py until client aihub-1.57.0; tasks.py still offers every name below."""
import argparse
import contextlib
import sys
import time


TEXT = 'a text for a model with no tools, which the AI Hub client does by itself: nothing to do here'
ANSWER = 'the answer to a session here, which the AI Hub client goes on with by itself: nothing to do here'


def wait_for(hub, task_id, seconds, step=3):
    deadline = time.time() + max(0, seconds)
    while True:
        d = hub.api('prompt_handoff_get', handoff_id=task_id)
        if d['status'] in tasks.FINISHED or time.time() >= deadline:
            return d
        time.sleep(step)

def _print_task(d, whole=False):
    if d.get('text_run'):   # aihub-1.96.0: not for an agent that lists what waits here
        print(f"{d['id']}  {d['status']}  {TEXT}")
        return
    if d.get('go_on'):   # aihub-1.96.0: only in what waits here (hub 1.251.0)
        print(f"{d['id']}  {d['status']}  {ANSWER}")
        return
    print(f"{d['id']}  {d['status']}  {d.get('from_label', '')} → {d.get('to_label', '')}  {tasks._stamp(d.get('created'))}"
          + (f"  ({d['progress']}{': ' + d['detail'] if d.get('detail') else ''})" if d.get('progress') and d['status'] in ('pending', 'claimed') else ''))
    print('  task: ' + (d.get('prompt', '') if whole else tasks._cut(' '.join(d.get('prompt', '').split()), 160)))
    if d.get('reply'):
        print(('  answer:\n' + d['reply']) if whole else '  answer: ' + tasks._cut(' '.join(d['reply'].split()), 300))

def takeover(hub, task_id, agent=''):
    """aihub-1.60.0 (hub 1.122.0): carry on by hand a board task a person took over from the portal: open its agent in the task's own
    folder, on that agent's most recent conversation there (Claude, OpenCode: --continue; Codex: resume --last)."""
    import os
    import subprocess
    import modelswitch as ms   # beside aihub.py
    base = hub.CONFIG.with_name('tasks').resolve()
    folder = tasks.run_folder(hub, task_id)   # aihub-1.97.0
    if folder.parent != base or not folder.is_dir():
        raise SystemExit(f'No folder for task {task_id} on this computer ({folder}). It ran on another computer, or it was cleaned up.')
    if not agent:
        try:
            agent = hub.api('prompt_handoff_get', handoff_id=task_id).get('agent') or ''
        except RuntimeError:
            agent = ''
    reg = ms.registry(ms.load_config())
    spec = reg.get(agent or 'claude') or reg.get('claude')
    found = ms.agent_bin(spec) if spec else None
    print(f'Task folder: {folder}')
    print(f'When you are done, save what it changed: aihub.py task save --id {task_id}')
    if not found:
        raise SystemExit('No agent to open here. Work in that folder with any agent or editor.')
    flags = [str(f) for f in spec.get('continue_') or [] if '{' not in str(f)]
    print('Opening ' + spec.get('name', agent or 'claude') + ' on its last conversation there...')
    return subprocess.call([found] + flags, cwd=str(folder), env=dict(os.environ))

def main(hub, argv):
    p = argparse.ArgumentParser(prog='aihub.py task', description='Prompt handoffs: send a task (a prompt alone) to another computer or a connector '
                                'and get its answer back, or take the tasks sent here.')
    sub = p.add_subparsers(dest='verb', required=True)
    send = sub.add_parser('send', help='send a task; prints its id, or the answer with --wait')
    send.add_argument('prompt', help='the whole task; - reads it from standard input')
    send.add_argument('--to', default='', help='a computer (hostname or pc-… id), a client name, a connector name such as Claude, or empty for anyone')
    send.add_argument('--agent', default='', help='coding agent wanted there (for example codex)')
    send.add_argument('--wait', type=int, default=0, metavar='SECONDS', help='wait this long for the answer and print it')
    sub.add_parser('list', help='tasks sent from here and tasks waiting here')
    show = sub.add_parser('show', help='one task with its whole answer')
    show.add_argument('id')
    run_p = sub.add_parser('run', help='do a task waiting here now')
    run_p.add_argument('--id', required=True)
    run_p.add_argument('--ask', action='store_true', help='ask first, in a desktop question')
    cancel = sub.add_parser('cancel', help='withdraw a task sent from here that has no answer yet')
    cancel.add_argument('id')
    save = sub.add_parser('save', help='save on the hub a change a task run here left as a patch (hub-changes.patch) because it could not save it')
    save.add_argument('--id', required=True, help='the task; its run folder is ~/.config/ai-hub/tasks/ID')
    save.add_argument('--project', default='', help="the project's id (default: the task's own project, for board tasks from hub 1.81.0)")
    save.add_argument('--base', type=int, default=None, help='the revision the patch was made on (default: hub-changes.json, else the latest)')
    save.add_argument('--file', default='', help='the patch, in the run folder or a path (default: hub-changes.patch, or the only patch there)')
    save.add_argument('--summary', default='', help='what the change does (default: hub-changes.json, or a line about the run)')
    save.add_argument('--dry-run', action='store_true', help='check that it applies and show the change, without saving it')
    take = sub.add_parser('takeover', help='carry on by hand a board task you took over from the portal (opens its agent in the task folder)')
    take.add_argument('--id', required=True, help='the task; its run folder is ~/.config/ai-hub/tasks/ID')
    take.add_argument('--agent', default='', help='the agent to open (default: the one the task asked for, else Claude)')
    job = sub.add_parser('job', help='(the receiver runs this) one long job from jobs/ beside the config: receiver_jobs.py')
    job.add_argument('--id', required=True)
    args = p.parse_args(argv)
    if args.verb == 'job':
        hub.client_part('receiver_jobs').run(hub, args.id)
    elif args.verb == 'send':
        prompt = sys.stdin.read() if args.prompt == '-' else args.prompt
        made = hub.api('prompt_handoff_create', prompt=prompt, to=args.to, agent=args.agent)
        print(f"Sent {made['id']} to {made['to_label']}.")
        for key in ('warning', 'note'):
            if made.get(key):
                print(made[key])
        if args.wait:
            d = wait_for(hub, made['id'], args.wait)
            if d['status'] in tasks.FINISHED:
                print(f"{d['status']}:\n{d.get('reply') or d.get('detail') or ''}")
            else:
                print(f"No answer yet ({d['status']}{', ' + d['progress'] if d.get('progress') else ''}). Later: aihub.py task show {made['id']}")
    elif args.verb == 'list':
        sent = hub.api('prompt_handoffs_sent', limit=20)
        polled = hub.api('prompt_handoffs_poll', since=time.time())
        waiting, nearby = polled['waiting'], polled.get('nearby') or []   # nearby: hub 1.97.1
        print('Waiting here:' if waiting else 'No tasks are waiting here.')
        for d in waiting:
            _print_task(d)
        if nearby:
            print('Waiting for another app on this computer (run one here with: aihub.py task run --id ID):')
            for d in nearby:
                _print_task(d)
        print('Sent from here:' if sent else 'No tasks were sent from here.')
        for d in sent:
            _print_task(d)
    elif args.verb == 'show':
        d = hub.api('prompt_handoff_get', handoff_id=args.id)
        _print_task(d, whole=True)
        if d['status'] in tasks.FINISHED and d.get('from_device') and tasks.reply_path(hub, d['id']).exists():
            print(f'Saved in {tasks.reply_path(hub, d["id"])}')
    elif args.verb == 'run':
        tasks.run(hub, args.id, args.ask)
    elif args.verb == 'cancel':
        was = {}
        with contextlib.suppress(Exception):   # aihub-1.106.0: only to say what is true of it
            was = hub.api('prompt_handoff_get', handoff_id=args.id)
        hub.api('prompt_handoff_withdraw', handoff_id=args.id)
        print('Withdrawn.' + (f" It had started on {was.get('claimed_label') or 'the other computer'}: the agent there may still work on it to its end, but no answer comes back."
                              if isinstance(was, dict) and was.get('status') == 'claimed' else ''))
    elif args.verb == 'takeover':
        raise SystemExit(takeover(hub, args.id, args.agent))
    elif args.verb == 'save':
        try:
            print(tasks.save_left(hub, args.id, args.project, args.base, args.file, args.summary, args.dry_run))
        except tasks._hp(hub).PatchError as e:
            raise SystemExit(f'Not saved: {e}') from None


# Last, so that either module can be imported first: tasks.py imports the names above from here.
from . import tasks
