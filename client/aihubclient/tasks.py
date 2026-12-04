"""Prompt handoffs on this computer (aihub-1.15 and later): take the tasks other computers and connectors send here, and bring back the answers to
the tasks sent from here. A task is a prompt alone: no project, skill or memory is needed.

aihub.py calls poll() from its receiver loop (aihub.py agent), run() in a detached helper, and main() for `aihub.py task ...`. Every function
takes `hub`, the running aihub module, for its connection and desktop helpers.

What runs here is decided only by this computer's agent.json, never by the sender:
  "tasks": {"mode": "ask", "agent": "codex", "from": ["pc-…", "Laptop"], "minutes": 30}
  mode ask (the default)  a question with the start of the task; a yes runs it and sends the answer back, a no declines it.
  mode auto               runs a task without asking when its sender is listed in "from" (computer id, client or connector name, key id, or
                          "*" for anyone); tasks from anyone else are still asked. For a computer with nobody at the screen.
  mode off                nothing is taken here; the task waits for another computer or until it expires.
  agent                   the agent to run tasks with first (else the one the sender asked for, then the switch.json chain, then claude,
                          codex, opencode: whichever is installed and has a non-interactive command).
  minutes                 how long one run may take (default 30).
The agent runs in its non-interactive mode (claude -p, codex exec, opencode run; switch.json agents.<name>.headless sets others) in its own
scratch folder, ~/.config/ai-hub/tasks/<id>/, never in a project folder. The task is written to TASK.md there and never put on the command line.
The agent's final message is the answer. Answers to tasks sent from here are saved in ~/.config/ai-hub/replies/<id>.md and shown in a note.
"""
import argparse
import contextlib
import socket
import subprocess
import sys
import time

MODES = ('ask', 'auto', 'off')
BUILTIN = ('claude', 'codex', 'opencode')  # agents with a built-in non-interactive command (modelswitch.AGENTS "headless")
MINUTES = 30
REMIND_MINUTES = 15
REMINDERS = 2
QUESTION_CHARS = 700
NOTICE_CHARS = 300
FINISHED = ('answered', 'failed', 'declined', 'cancelled', 'expired')
# A fixed text: the sender's words go in TASK.md, so nothing a sender writes ever reaches a command line (Windows .cmd launchers reparse it).
RUN_PROMPT = ('A task was handed to this computer through AI Hub. It is in TASK.md in the current folder: read it and do it. '
              'Nobody can answer questions while you work. Your final message is sent back to the sender as the answer, so make it the complete '
              'answer itself, not a description of what you did. If you cannot do the task, say why. Work in this folder.')


def _cut(text, limit):
    text = text if isinstance(text, str) else ''
    return text if len(text) <= limit else text[:limit].rstrip() + '…'


def options(hub):
    opts = hub.agent_config().get('tasks') or {}
    if not isinstance(opts, dict) or opts.get('mode', 'ask') not in MODES:
        raise RuntimeError('agent.json "tasks" needs "mode": "ask", "auto" or "off"')
    return opts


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


def reply_path(hub, task_id):
    return hub.CONFIG.with_name('replies') / f'{task_id}.md'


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
    hub.receiver_notice(head + (':\n\n' + _cut(body, NOTICE_CHARS) if body else '.') + f'\n\nSaved in {path}')


def poll(hub, seen):
    """One look from the receiver loop: save and announce the answers to tasks sent from here, and offer each task waiting here to the person at
    this computer (or start it, in auto mode, when its sender is trusted). `seen` maps a task id to {at, count, proc, auto} while the receiver runs.
    A question nobody answered is asked again after tasks.remind_minutes (15), up to tasks.reminders (2) more times; a No is final."""
    state = _load_state(hub)
    first = 'since' not in state  # a fresh install starts from now: answers from before it are listed by `aihub.py task list`, not announced
    try:
        r = hub.api('prompt_handoffs_poll', _retries=False, _timeout=30, since=state.get('since', 0))
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            return  # a hub older than prompt handoffs
        raise
    for d in [] if first else r.get('replies') or []:
        try:
            _arrived(hub, d)
        except Exception as e:  # one unreadable answer must not stop the others or the receiver
            hub.log('prompt handoff answer: ' + str(e))
    if isinstance(r.get('now'), (int, float)):
        hub.save(_state_path(hub), {**state, 'since': r['now']})
    try:
        opts = options(hub)
    except RuntimeError as e:
        hub.log(str(e))
        return
    if opts.get('mode', 'ask') == 'off':
        return
    now = time.time()
    remind = float(opts.get('remind_minutes', REMIND_MINUTES)) * 60
    repeats = int(opts.get('reminders', REMINDERS))
    for t in r.get('waiting') or []:
        last = seen.get(t['id'])
        if last:
            if last.get('auto') or last['count'] > repeats or now - last['at'] < remind:
                continue
            if last['proc'] is not None and last['proc'].poll() is None:
                continue  # that question is still on screen
        auto = opts.get('mode') == 'auto' and trusted(opts, t)
        hub.log(f"prompt handoff {t['id']} from {t.get('from_label', '')}: " + ('running it unattended' if auto else 'asking'))
        proc = hub.receiver_spawn(hub.receiver_argv('task', 'run', '--id', t['id'], *([] if auto else ['--ask'])))
        seen[t['id']] = {'at': now, 'count': (last['count'] if last else 0) + 1, 'proc': proc, 'auto': auto}


def _can_ask(hub):
    """Whether a question can reach a screen here (hub.receiver_can_ask, aihub-1.23.0); an older aihub.py beside this module just tries."""
    check = getattr(hub, 'receiver_can_ask', None)
    try:
        return check() if check else True
    except Exception:
        return True


def question(t):
    return (f"{t.get('from_label') or 'Another computer'} sent a task to this computer:\n\n{_cut(t.get('prompt', ''), QUESTION_CHARS)}\n\n"
            'Run it here and send back the answer?')


def task_text(t):
    return '\n'.join(['# Task handed over through AI Hub', '', f"From: {t.get('from_label', '')}", f"Sent: {_stamp(t.get('created'))}", '', '---', '',
                      t.get('prompt', ''), ''])


def _report(hub, task_id, state, detail=''):
    """Tell the sender what is happening here; never allowed to stop the run."""
    with contextlib.suppress(Exception):
        hub.api('prompt_handoff_report', _retries=False, _timeout=20, handoff_id=task_id, state=state, detail=str(detail)[:500])


def candidates(t, opts, conf, reg, headless_argv):
    """The agents to try, in order: this computer's tasks.agent, the one the sender asked for, the switch.json chain, then the built-in ones.
    Only agents installed here with a non-interactive command count; each keeps the model the chain gives it."""
    chain = [e for e in conf.get('chain') or [] if isinstance(e, dict)]
    out = []
    for agent in [opts.get('agent'), t.get('agent')] + [e.get('agent') for e in chain] + list(BUILTIN):
        if not isinstance(agent, str) or agent not in reg or any(e['agent'] == agent for e in out):
            continue
        if not headless_argv(reg[agent], {'agent': agent}, ''):
            continue
        model = next((e.get('model') for e in chain if e.get('agent') == agent and e.get('model')), '')
        out.append({'agent': agent, 'model': model or ''})
    return out


def run_agent(argv, cwd, minutes):
    """(exit code or reason, stdout, stderr) of one non-interactive run."""
    extra = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}  # CREATE_NO_WINDOW: no console flashes up from the windowless receiver
    try:
        r = subprocess.run(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=minutes * 60, **extra)
        return r.returncode, r.stdout or '', r.stderr or ''
    except subprocess.TimeoutExpired as e:
        text = lambda v: v.decode('utf-8', 'replace') if isinstance(v, bytes) else (v or '')
        return f'stopped after {minutes:g} minutes', text(e.stdout), text(e.stderr)
    except OSError as e:
        return 'could not start', '', str(e)


def _files_note(folder):
    made = sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file() and p.name not in ('TASK.md', 'run.log'))
    if not made:
        return ''
    return f"\n\n(Files it made are in {folder} on {socket.gethostname()}: {', '.join(made[:20])}{' …' if len(made) > 20 else ''})"


def execute(hub, t, opts, ms=None):
    """Run the task with the first agent here that works and return its answer. Raises RuntimeError when it cannot be done."""
    if ms is None:
        import modelswitch as ms  # beside aihub.py; it shares this connection through AIHUB_CONFIG
    conf = ms.load_config()
    reg = ms.registry(conf)
    entries = candidates(t, opts, conf, reg, ms.headless_argv)
    if not entries:
        raise RuntimeError('No agent on this computer can run a task unattended: install Claude Code, Codex or OpenCode, or give another agent a '
                           '"headless" command in switch.json (agents.<name>.headless)')
    folder = hub.CONFIG.with_name('tasks') / t['id']
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'TASK.md').write_text(task_text(t), encoding='utf-8')
    minutes = float(opts.get('minutes', MINUTES))
    busy = []
    for entry in entries:
        label = ms.entry_label(entry, reg)
        _report(hub, t['id'], 'running', f'{label} on {socket.gethostname()}')
        code, out, err = run_agent(ms.headless_argv(reg[entry['agent']], entry, RUN_PROMPT), folder, minutes)
        with (folder / 'run.log').open('a', encoding='utf-8') as f:
            f.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} {label}: {code} ===\n{out}\n--- stderr ---\n{err}\n")
        if code == 0:
            answer = out.strip() or err.strip()[-4000:] or '(The agent finished without an answer.)'
            return answer + _files_note(folder)
        if isinstance(code, int) and ms.OUT_OF_USAGE.search((out + err)[-4000:]):
            busy.append(label)
            continue
        status = 'ended with status ' + str(code) if isinstance(code, int) else code
        raise RuntimeError(f'{label} {status}: {(err.strip() or out.strip())[-400:]}')
    raise RuntimeError('Every agent here is out of usage (' + ', '.join(busy) + ')')


def run(hub, task_id, ask=False, ms=None):
    """Do one task waiting here: in the detached helper poll() starts, or by hand (`aihub.py task run --id ID`). Returns True when answered."""
    hub.receiver_gui_env()
    t = hub.api('prompt_handoff_get', handoff_id=task_id)
    if t['status'] != 'pending':
        hub.log(f'Prompt handoff {task_id} is no longer waiting ({t["status"]})')
        return False
    opts = options(hub)
    if ask and not _can_ask(hub):
        # No question can reach a screen here (a server, a service with no desktop session, no notify-send, zenity or kdialog): tell the sender
        # instead of asking nobody, and the portal shows it on the task (aihub-1.23.0). A task for anyone is left for a computer that can ask.
        host = socket.gethostname()
        hub.log(f'Prompt handoff {task_id}: nobody can be asked on this computer (no desktop to show the question on)')
        if t.get('to_device'):
            _report(hub, task_id, 'shown', f'{host} cannot put a question on a screen (no desktop session, or no notify-send, zenity or kdialog), '
                    f'so it cannot take tasks in "ask" mode. To run them there unattended, set agent.json "tasks": {{"mode": "auto", "from": ["web"]}} '
                    f'on {host} ("web" is this portal; add other senders by name), or run this one there by hand: aihub.py task run --id {task_id}')
        return False
    if ask:
        _report(hub, task_id, 'shown')
        answer = hub.receiver_message(question(t), question=True)
        if answer is False:
            _report(hub, task_id, 'declined', 'Declined on ' + socket.gethostname())
            return False
        if not answer:
            return False  # dismissed, or no way to ask on this desktop: asked again later
    t = hub.api('prompt_handoff_claim', handoff_id=task_id)
    try:
        answer = execute(hub, t, opts, ms)
    except Exception as e:
        hub.log(f'Prompt handoff {task_id} failed: {e}')
        with contextlib.suppress(Exception):
            hub.api('prompt_handoff_reply', handoff_id=task_id, reply=f'Could not do it on {socket.gethostname()}: {e}', failed=True)
        if ask:
            hub.receiver_notice('The task from ' + (t.get('from_label') or 'another computer') + ' did not finish:\n\n' + str(e)[:400])
        return False
    hub.api('prompt_handoff_reply', handoff_id=task_id, reply=answer)
    hub.log(f'Prompt handoff {task_id} answered')
    return True


def wait_for(hub, task_id, seconds, step=3):
    deadline = time.time() + max(0, seconds)
    while True:
        d = hub.api('prompt_handoff_get', handoff_id=task_id)
        if d['status'] in FINISHED or time.time() >= deadline:
            return d
        time.sleep(step)


def _print_task(d, whole=False):
    print(f"{d['id']}  {d['status']}  {d.get('from_label', '')} → {d.get('to_label', '')}  {_stamp(d.get('created'))}"
          + (f"  ({d['progress']}{': ' + d['detail'] if d.get('detail') else ''})" if d.get('progress') and d['status'] in ('pending', 'claimed') else ''))
    print('  task: ' + (d.get('prompt', '') if whole else _cut(' '.join(d.get('prompt', '').split()), 160)))
    if d.get('reply'):
        print(('  answer:\n' + d['reply']) if whole else '  answer: ' + _cut(' '.join(d['reply'].split()), 300))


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
    args = p.parse_args(argv)
    if args.verb == 'send':
        prompt = sys.stdin.read() if args.prompt == '-' else args.prompt
        made = hub.api('prompt_handoff_create', prompt=prompt, to=args.to, agent=args.agent)
        print(f"Sent {made['id']} to {made['to_label']}.")
        for key in ('warning', 'note'):
            if made.get(key):
                print(made[key])
        if args.wait:
            d = wait_for(hub, made['id'], args.wait)
            if d['status'] in FINISHED:
                print(f"{d['status']}:\n{d.get('reply') or d.get('detail') or ''}")
            else:
                print(f"No answer yet ({d['status']}{', ' + d['progress'] if d.get('progress') else ''}). Later: aihub.py task show {made['id']}")
    elif args.verb == 'list':
        sent = hub.api('prompt_handoffs_sent', limit=20)
        waiting = hub.api('prompt_handoffs_poll', since=time.time())['waiting']
        print('Waiting here:' if waiting else 'No tasks are waiting here.')
        for d in waiting:
            _print_task(d)
        print('Sent from here:' if sent else 'No tasks were sent from here.')
        for d in sent:
            _print_task(d)
    elif args.verb == 'show':
        d = hub.api('prompt_handoff_get', handoff_id=args.id)
        _print_task(d, whole=True)
        if d['status'] in FINISHED and d.get('from_device') and reply_path(hub, d['id']).exists():
            print(f'Saved in {reply_path(hub, d["id"])}')
    elif args.verb == 'run':
        run(hub, args.id, args.ask)
    elif args.verb == 'cancel':
        hub.api('prompt_handoff_withdraw', handoff_id=args.id)
        print('Withdrawn.')
