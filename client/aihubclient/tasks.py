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
  board                   "auto" (the default): work from the portal's agent board that the hub marks to run in the background (hub 1.76.0)
                          runs here without a question or a notification, as the board's owner set it; "ask": ask about it like any task.
A question on screen comes down by itself once the task no longer waits here (taken, withdrawn or expired) and when nobody answers it within
15 minutes; it is asked again later, at most twice. Two AI Hub clients on one computer never ask about the same task at once, and how often a
task was asked is kept across restarts (client aihub-1.33.0).
The agent runs in its non-interactive mode (claude -p, codex exec, opencode run; switch.json agents.<name>.headless sets others) in its own
scratch folder, ~/.config/ai-hub/tasks/<id>/, never in a project folder. The task is written to TASK.md there and never put on the command line.
The agent's final message is the answer. Answers to tasks sent from here are saved in ~/.config/ai-hub/replies/<id>.md and shown in a note.
A board task for a project asks its agent to save its change itself; when it could not and left hub-changes.patch in its folder instead, this
computer saves that patch on the project with its own key after the run and says so in the answer (client aihub-1.34.0, aihubclient/hub_patch.py);
`aihub.py task save --id ID` saves one by hand.
Before a board task for a project runs, the tools its project's owner approved in the portal go into the task's folder as Claude Code allow
rules, nothing wider (client aihub-1.36.0, hub 1.87.0, aihubclient/task_tools.py). An unattended Claude Code run here has the claude.ai
account's connectors turned off, so it uses this computer's own ai-workspace server that its rule allows (client aihub-1.40.1).
"""
import argparse
import contextlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    from aihubclient import hub_patch
except ImportError:  # a client whose modules came one by one: fetched with hub.client_part when first needed, so tasks still load without it
    hub_patch = None
try:
    from aihubclient import task_tools
except ImportError:
    task_tools = None


def _hp(hub):
    return hub_patch or hub.client_part('hub_patch')


def _tools(hub, t, folder):
    """The project's approved tools as allow rules in the task's folder (client aihub-1.36.0). A failure here never stops the task."""
    try:
        return (task_tools or hub.client_part('task_tools')).apply(hub, t, folder)
    except Exception:  # noqa: BLE001
        return []


def _run_env(hub, agent, allow, env):
    """The environment for one run of `agent` (task_tools.run_env, client aihub-1.40.1); env as it was if that cannot be worked out."""
    try:
        return (task_tools or hub.client_part('task_tools')).run_env(agent, allow, env)
    except Exception:  # noqa: BLE001
        return env

MODES = ('ask', 'auto', 'off')
BOARD = ('auto', 'ask')
BUILTIN = ('claude', 'codex', 'opencode', 'agy')  # agents with a built-in non-interactive command (modelswitch.AGENTS "headless")
SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')


def safe_id(task_id):
    if not isinstance(task_id, str) or not SAFE_ID.fullmatch(task_id) or '..' in task_id:
        raise ValueError('Unsafe task id: ' + repr(task_id))
    return task_id
MINUTES = 30
REMIND_MINUTES = 15
REMINDERS = 2
QUESTION_CHARS = 700
NOTICE_CHARS = 300
FINISHED = ('answered', 'failed', 'declined', 'cancelled', 'expired')
# One file per task that a helper on this computer is asking about or running, shared by every AI Hub client of this user here, so that two
# clients on one computer (one per agent, say) never both ask about the same task (client aihub-1.33.0). It holds the helper's process id.
ASKING_DIR = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'ai-hub' / 'asking'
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
    if opts.get('board', 'auto') not in BOARD:
        raise RuntimeError('agent.json "tasks" "board" is "auto" (board work runs in the background) or "ask"')
    return opts


def background(opts, task):
    """Board work the portal marked to run in the background (hub 1.76.0): it runs here without a question unless tasks.board is "ask". Only the
    portal can mark a task so, and the hub refuses the mark from anyone else."""
    return task.get('background') is True and task.get('from_device') == 'web' and opts.get('board', 'auto') == 'auto'


def _lock_path(task_id):
    return ASKING_DIR / (safe_id(task_id) + '.pid')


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


def reply_path(hub, task_id):
    tid = safe_id(task_id)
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
    hub.receiver_notice(head + (':\n\n' + _cut(body, NOTICE_CHARS) if body else '.') + f'\n\nSaved in {path}')


_probe_thread = None
_probe_at = None
_probe_result = None


def _worker_report(hub):
    # Engine startup and timeouts must never stall the receiver's normal polling.
    global _probe_thread, _probe_at
    try:
        opts = options(hub)
    except RuntimeError:
        return {}
    # Opt-in only: `aihub.py docker-host --setup` sets report_capabilities. Probing every receiver by default started docker.exe about
    # every 95 seconds on computers that never asked for Docker work.
    if opts.get('mode') == 'off' or opts.get('report_capabilities') is not True:
        return {}

    def probe():
        global _probe_result
        try:
            data = hub.client_part('development').capabilities()
            if opts.get('opencode_stack'):
                from . import project_worker
                data = project_worker.readiness(data, opts['opencode_stack'])
            _probe_result = (time.monotonic(), data)
        except Exception:
            _probe_result = None

    now = time.monotonic()
    if (_probe_at is None or now - _probe_at >= 95) and not (_probe_thread and _probe_thread.is_alive()):
        _probe_at = now
        _probe_thread = threading.Thread(target=probe, name='worker-readiness', daemon=True)
        _probe_thread.start()
    result = _probe_result
    return {'capabilities': result[1]} if result and now - result[0] < 130 else {}


def poll(hub, seen):
    """One look from the receiver loop: save and announce the answers to tasks sent from here, and offer each task waiting here to the person at
    this computer (or start it, in auto mode, when its sender is trusted, and board work marked to run in the background). `seen` maps a task id
    to {at, count, proc, auto} while the receiver runs, and how often each task still waiting was asked is kept in tasks-state.json across
    restarts. A question nobody answered is asked again after tasks.remind_minutes (15), up to tasks.reminders (2) more times; a No is final. A
    task another helper on this computer is asking about or running (another AI Hub client's) is left to it."""
    state = _load_state(hub)
    first = 'since' not in state  # a fresh install starts from now: answers from before it are listed by `aihub.py task list`, not announced
    try:
        args = dict(_retries=False, _timeout=30, since=state.get('since', 0))
        report = _worker_report(hub)
        if report:
            r = hub.api_opt('prompt_handoffs_poll', report, **args)
        else:
            r = hub.api('prompt_handoffs_poll', **args)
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
        state = {**state, 'since': r['now']}
        hub.save(_state_path(hub), state)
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
    kept = state.get('asked') if isinstance(state.get('asked'), dict) else {}
    for tid, v in kept.items():  # asked before this receiver started: a restart does not ask again at once
        if tid not in seen and isinstance(v, dict) and isinstance(v.get('at'), (int, float)) and isinstance(v.get('count'), int):
            seen[tid] = {'at': v['at'], 'count': v['count'], 'proc': None, 'auto': False}
    waiting = r.get('waiting') or []
    for t in waiting:
        try:
            tid = safe_id(t.get('id'))
        except ValueError as e:
            hub.log('prompt handoff skipped: ' + str(e))
            continue
        last = seen.get(tid)
        if last:
            if last['count'] > repeats or now - last['at'] < remind:
                continue
            if last['proc'] is not None and last['proc'].poll() is None:
                continue  # that question is still on screen
        if _holder(hub, tid):
            continue  # another AI Hub client here is asking about it or running it
        quiet = background(opts, t)
        auto = quiet or (opts.get('mode') == 'auto' and trusted(opts, t))
        hub.log(f"prompt handoff {t['id']} from {t.get('from_label', '')}: "
                + ('running it in the background, as the board asks' if quiet else 'running it unattended' if auto else 'asking'))
        proc = hub.receiver_spawn(hub.receiver_argv('task', 'run', '--id', t['id'], *([] if auto else ['--ask'])))
        seen[t['id']] = {'at': now, 'count': (last['count'] if last else 0) + 1, 'proc': proc, 'auto': auto}
    ids = {t.get('id') for t in waiting}
    asked = {tid: {'at': v['at'], 'count': v['count']} for tid, v in seen.items() if not v.get('auto') and tid in ids}
    if asked != kept:
        hub.save(_state_path(hub), {**state, 'asked': asked})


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


def candidates(t, opts, conf, reg, headless_argv, resolve=None):
    """The agents to try, in order: this computer's tasks.agent, the one the sender asked for, the switch.json chain, then the built-in ones.
    Only agents installed here with a non-interactive command count; multiple models of the same agent in the chain are all preserved.
    resolve(agent): the model of that agent the task asks for (its `model`, hub 1.61.0: the agent board names a stronger or a lesser one), or ''
    when the agent does not offer it; that model is tried first for the first two, before the chain's own choice (client aihub-1.27.0)."""
    chain = [e for e in conf.get('chain') or [] if isinstance(e, dict)]
    out = []
    seen = set()

    def add(agent, model):
        if not isinstance(agent, str) or agent not in reg:
            return
        model = model or ''
        key = (agent, model)
        if key in seen:
            return
        if not headless_argv(reg[agent], {'agent': agent, 'model': model}, ''):
            return
        seen.add(key)
        out.append({'agent': agent, 'model': model})

    for agent in (opts.get('agent'), t.get('agent')):
        if isinstance(agent, str) and agent in reg:
            wanted = ''
            if resolve and t.get('model'):
                with contextlib.suppress(Exception):
                    wanted = resolve(agent) or ''
            if wanted:
                add(agent, wanted)
            first_model = next((e.get('model') for e in chain if e.get('agent') == agent and e.get('model')), '')
            add(agent, first_model)
    for e in chain:
        add(e.get('agent'), e.get('model') or '')
    for agent in BUILTIN:
        if not any(x['agent'] == agent for x in out):
            add(agent, '')
    return out


def _limit_hit(ms, agent, text):
    """An agent ran out of usage on a task here: the hub hears of it, so the board and routing wait for it to reset (client aihub-1.34.0, hub
    1.81.0; one quick try that never stops the run)."""
    with contextlib.suppress(Exception):
        ms.report_limit(agent, ms.parse_reset(text[-4000:], time.time()), timeout=5)


def run_agent(argv, cwd, minutes, env=None):
    """(exit code or reason, stdout, stderr) of one non-interactive run. env: the environment with the project's secrets (aihub-1.39.0)."""
    extra = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}  # CREATE_NO_WINDOW: no console flashes up from the windowless receiver
    if env is not None:
        extra['env'] = env
    try:
        r = subprocess.run(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=minutes * 60, **extra)
        return r.returncode, r.stdout or '', r.stderr or ''
    except subprocess.TimeoutExpired as e:
        text = lambda v: v.decode('utf-8', 'replace') if isinstance(v, bytes) else (v or '')
        return f'stopped after {minutes:g} minutes', text(e.stdout), text(e.stderr)
    except OSError as e:
        return 'could not start', '', str(e)


def _files_note(folder, workspace=None):
    made = []
    for base, dirs, files in os.walk(folder):
        if Path(base) == folder and workspace in dirs:
            dirs.remove(workspace)
        made.extend((Path(base) / name).relative_to(folder).as_posix() for name in files if name not in ('TASK.md', 'run.log'))
    made.sort()
    made = [m for m in made if m != '.claude/settings.local.json']   # written by this client (task_tools), not by the agent
    if not made:
        return ''
    return f"\n\n(Files it made are in {folder} on {socket.gethostname()}: {', '.join(made[:20])}{' …' if len(made) > 20 else ''})"


EXACT_MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,119}')


def wanted_model(ms, spec, wanted):
    """The model of this agent that a task asks for: one its list names (resolve_model: the exact id, or every word of the hint), else, for an
    agent with no command of its own that lists every model (Codex lists only what its settings name, Claude Code a few aliases), the model
    exactly as the board names it when it is a plain id such as gpt-5.5 or claude-sonnet-4-5, since its --model takes one as is (client
    aihub-1.29.0). '' otherwise: the agent's usual model is used."""
    found = ms.resolve_model(spec, [wanted])
    if found:
        return found
    if not spec.get('list') and (spec.get('headless_model') or spec.get('model')) and EXACT_MODEL.fullmatch(wanted or ''):
        return wanted
    return ''


def execute(hub, t, opts, ms=None):
    """Run the task with the first agent here that works and return its answer. Raises RuntimeError when it cannot be done."""
    if ms is None:
        import modelswitch as ms  # beside aihub.py; it shares this connection through AIHUB_CONFIG
    isolated = (opts.get('opencode_stack') and t.get('from_device') == 'web' and t.get('project')
                and (t.get('environment') or {}).get('active'))
    if isolated:
        if t.get('agent') not in ('opencode', '', None):
            raise RuntimeError('This Docker receiver accepts only OpenCode workers.')
        from . import project_worker
        tid = safe_id(t.get('id'))
        base = hub.CONFIG.with_name('tasks').resolve()
        folder = (base / tid).resolve()
        if folder.parent != base:
            raise ValueError('Unsafe task id')
        folder.mkdir(parents=True, exist_ok=True)
        return project_worker.execute(hub, t, folder, opts)
    conf = ms.load_config()
    reg = ms.registry(conf)
    wanted = str(t.get('model') or '').strip()
    entries = candidates(t, opts, conf, reg, ms.headless_argv,
                         resolve=(lambda agent: wanted_model(ms, reg[agent], wanted)) if wanted else None)
    if not entries:
        raise RuntimeError('No agent on this computer can run a task unattended: install Claude Code, Codex or OpenCode, or give another agent a '
                           '"headless" command in switch.json (agents.<name>.headless)')
    tid = safe_id(t.get('id'))
    base = hub.CONFIG.with_name('tasks').resolve()
    folder = (base / tid).resolve()
    if folder.parent != base:
        raise ValueError('Unsafe task id: ' + repr(t.get('id')))
    folder.mkdir(parents=True, exist_ok=True)
    minutes = float(opts.get('minutes', MINUTES))
    runtime = None
    with contextlib.ExitStack() as stack:
        text = task_text(t)
        if (t.get('environment') or {}).get('active') and t.get('from_device') == 'web' and t.get('project'):
            dev = hub.client_part('development')
            _report(hub, tid, 'running', 'Preparing Docker development environment')
            runtime = stack.enter_context(dev.workspace(hub, t, folder, minutes))
            text += dev.instructions(runtime)
        (folder / 'TASK.md').write_text(text, encoding='utf-8')
        allow = _tools(hub, t, folder)
        return _execute_entries(hub, t, ms, entries, reg, folder, allow, minutes, runtime)


def _execute_entries(hub, t, ms, entries, reg, folder, allow, minutes, runtime):
    busy = []
    project = t.get('project') if isinstance(t.get('project'), str) else ''
    use = 'board' if t.get('background') is True or str(t.get('id') or '').startswith('bt_') else 'tasks'
    for entry in entries:
        label = ms.entry_label(entry, reg)
        _report(hub, t['id'], 'running', f'{label} on {socket.gethostname()}')
        # aihub-1.39.0: the secrets the project lists for this kind of run and this agent, from this computer's own store (never the hub's)
        env, values = _secret_env(hub, project, use, entry['agent'])
        env = _run_env(hub, entry['agent'], allow, env)   # aihub-1.40.1: Claude Code without the claude.ai account's connectors
        if runtime:
            minutes = (runtime['deadline'] - time.monotonic()) / 60
            if minutes <= 0:
                raise RuntimeError('Development time limit reached.')
            env = dict(os.environ if env is None else env)
            env['PATH'] = str(Path(runtime['cli']).parent) + os.pathsep + env.get('PATH', '')
            env['AIHUB_CONTAINER'] = runtime['name']
            env['AIHUB_WORKSPACE'] = runtime['folder']
        env = dict(os.environ if env is None else env)
        env['AIHUB_TASK_ID'] = t['id']   # aihub-1.53.1: the MCP bridge tags the worker's own saves so the hub can fence them by the lease
        _check_lease(t)
        code, out, err = run_agent(ms.headless_argv(reg[entry['agent']], entry, RUN_PROMPT), folder, minutes, env)
        out, err = _scrub(hub, out, values), _scrub(hub, err, values)
        with (folder / 'run.log').open('a', encoding='utf-8') as f:
            f.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} {label}: {code} ===\n{out}\n--- stderr ---\n{err}\n")
        if code == 0:
            answer = out.strip() or err.strip()[-4000:] or '(The agent finished without an answer.)'
            return answer + _files_note(folder, runtime['folder'] if runtime else None) + _hub_save(hub, t, folder)
        if isinstance(code, int) and ms.OUT_OF_USAGE.search((out + err)[-4000:]):
            busy.append(label)
            _limit_hit(ms, entry['agent'], out + err)
            continue
        status = 'ended with status ' + str(code) if isinstance(code, int) else code
        raise RuntimeError(f'{label} {status}: {(err.strip() or out.strip())[-400:]}')
    raise RuntimeError('Every agent here is out of usage (' + ', '.join(busy) + ')')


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
    hp = _hp(hub)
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
    _check_lease(t)
    _report(hub, t['id'], 'running', f'saving its change on the hub from {host}')
    _check_lease(t)
    try:
        r = hp.save(hub, project, patch, event_id='task-' + safe_id(t['id']), device=host)
    except Exception as e:  # PatchError, or the hub refused it (a conflict, a guard, a Git link rule)
        hub.log(f'Prompt handoff {t["id"]}: its hub-changes.patch was not saved: {e}')
        return (f'\n\n(The run could not save its change on the hub itself, and saving its hub-changes.patch from {host} did not work either: '
                f'{_cut(str(e), 400)} The patch is still in {folder}; to try again there: aihub.py task save --id {t["id"]})')
    hub.log(f'Prompt handoff {t["id"]}: saved its hub-changes.patch as revision {r.get("revision")}')
    merged = ' (merged onto the latest revision)' if r.get('merged_over') else ''
    return (f'\n\n(The run could not save its change on the hub itself, so {host} saved its hub-changes.patch: revision {r.get("revision")}'
            f'{merged}.)')


def save_left(hub, task_id, project='', base=None, file='', summary='', dry_run=False):
    """`aihub.py task save`: save a patch a task run here left in its folder (hub-changes.patch, the only other patch there, or --file) on a
    project. Returns what to print."""
    tid = safe_id(task_id)
    hp = _hp(hub)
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


def run(hub, task_id, ask=False, ms=None):
    """Do one task waiting here: in the detached helper poll() starts, or by hand (`aihub.py task run --id ID`). Returns True when answered.
    While it asks or runs, no other helper on this computer (another AI Hub client's) asks about the same task."""
    if not _take(hub, task_id):
        hub.log(f'Prompt handoff {task_id}: another AI Hub client on this computer is already asking about it or running it')
        return False
    try:
        return _run(hub, task_id, ask, ms)
    finally:
        _release(task_id)


def _ask(hub, t, task_id):
    """The question on screen, which comes down by itself once the task no longer waits here (an older aihub.py beside this module cannot take
    it down: it is asked the old way)."""
    try:
        return hub.receiver_message(question(t), question=True, still_waiting=lambda: still_waiting(hub, task_id))
    except TypeError as e:
        if 'still_waiting' not in str(e):
            raise
        return hub.receiver_message(question(t), question=True)


class _LeaseLost(RuntimeError):
    pass


def _check_lease(t):
    valid = t.get('_lease_valid')
    if valid is not None and not valid():
        raise _LeaseLost('lease expired or revoked')


@contextlib.contextmanager
def _heartbeat(hub, t):
    """Renew an opted-in claim throughout setup, execution and cleanup. Legacy claims have no TTL."""
    ttl = t.get('lease_seconds')
    if type(ttl) is not int or ttl <= 0:
        yield t
        return
    stop = threading.Event()
    interval = ttl / 3
    deadline = time.monotonic() + ttl

    def renew():
        nonlocal deadline
        due = time.monotonic() + interval
        while not stop.wait(max(0, due - time.monotonic())):
            started = time.monotonic()
            if started >= deadline:
                return
            due = started + interval
            try:
                hub.api('prompt_handoff_report', handoff_id=t['id'], state='heartbeat',
                        _retries=False, _timeout=min(10, interval))
            except Exception as e:
                # api(..., _retries=False) wraps transient network failures in RuntimeError.
                if isinstance(e.__cause__, hub.TransientError):
                    continue
                deadline = 0
                hub.log(f"Prompt handoff {t['id']} heartbeat rejected: {e}")
                return
            deadline = started + ttl

    worker = threading.Thread(target=renew, name='task-heartbeat', daemon=True)
    worker.start()
    leased = dict(t, _lease_valid=lambda: time.monotonic() < deadline)
    try:
        yield leased
    finally:
        stop.set()
        # aihub-1.53.1: wait out a renewal that is still in flight (each request ends within its own timeout) instead of 2 seconds. A task that
        # finished while a renewal was on the wire used to be thrown away here although the claim was still good.
        worker.join(timeout=min(10, interval) + 5)
        # Keep the result here only when the hub already rejected a renewal or the claim's time ran out on this computer. Otherwise the reply
        # goes back: the hub refuses it if the lease was lost meanwhile, so a stale answer still never counts.
        if time.monotonic() >= deadline:
            raise _LeaseLost('lease time ran out' if deadline else 'lease expired or revoked')
        _check_lease(leased)


def _run(hub, task_id, ask, ms):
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
        answer = _ask(hub, t, task_id)
        if answer is False:
            _report(hub, task_id, 'declined', 'Declined on ' + socket.gethostname())
            return False
        if not answer:
            return False  # dismissed, or no way to ask on this desktop: asked again later
    try:
        if t.get('from_device') == 'web':
            optional = {'lease': True}
            if t.get('project'):
                import secrets
                optional.update(development=True, attempt_id=secrets.token_hex(16))
            t = hub.api_opt('prompt_handoff_claim', optional, handoff_id=task_id)
        else:
            t = hub.api('prompt_handoff_claim', handoff_id=task_id)
    except RuntimeError as e:
        hub.log(f'Prompt handoff {task_id} could not be claimed: {e}')
        return False
    try:
        with _heartbeat(hub, t) as task:
            answer = execute(hub, task, opts, ms)
    except _LeaseLost as e:
        hub.log(f'Prompt handoff {task_id}: {e}, no reply sent')
        return False
    except Exception as e:
        hub.log(f'Prompt handoff {task_id} failed: {e}')
        with contextlib.suppress(Exception):
            hub.api('prompt_handoff_reply', handoff_id=task_id, reply=f'Could not do it on {socket.gethostname()}: {e}', failed=True)
        if ask:  # a task run in the background tells only its sender (the board), never this screen
            hub.receiver_notice('The task from ' + (t.get('from_label') or 'another computer') + ' did not finish:\n\n' + str(e)[:400])
        return False
    try:
        hub.api('prompt_handoff_reply', handoff_id=task_id, reply=answer)
    except RuntimeError as e:
        if t.get('lease_seconds') and 'lease' in str(e).lower():   # the hub has the last word on a leased claim (aihub-1.53.1)
            hub.log(f'Prompt handoff {task_id}: reply refused ({e}); the run\'s output stays in run.log in this task\'s folder')
            return False
        raise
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
    save = sub.add_parser('save', help='save on the hub a change a task run here left as a patch (hub-changes.patch) because it could not save it')
    save.add_argument('--id', required=True, help='the task; its run folder is ~/.config/ai-hub/tasks/ID')
    save.add_argument('--project', default='', help="the project's id (default: the task's own project, for board tasks from hub 1.81.0)")
    save.add_argument('--base', type=int, default=None, help='the revision the patch was made on (default: hub-changes.json, else the latest)')
    save.add_argument('--file', default='', help='the patch, in the run folder or a path (default: hub-changes.patch, or the only patch there)')
    save.add_argument('--summary', default='', help='what the change does (default: hub-changes.json, or a line about the run)')
    save.add_argument('--dry-run', action='store_true', help='check that it applies and show the change, without saving it')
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
        if d['status'] in FINISHED and d.get('from_device') and reply_path(hub, d['id']).exists():
            print(f'Saved in {reply_path(hub, d["id"])}')
    elif args.verb == 'run':
        run(hub, args.id, args.ask)
    elif args.verb == 'cancel':
        hub.api('prompt_handoff_withdraw', handoff_id=args.id)
        print('Withdrawn.')
    elif args.verb == 'save':
        try:
            print(save_left(hub, args.id, args.project, args.base, args.file, args.summary, args.dry_run))
        except _hp(hub).PatchError as e:
            raise SystemExit(f'Not saved: {e}') from None
