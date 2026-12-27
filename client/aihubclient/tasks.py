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
A task may be the next message of a conversation: it then runs in the folder of the first one, in the agent's same conversation (client aihub-1.93.0,
aihubclient/task_talk.py). Files that came with a task are in the folder files beside TASK.md (aihubclient/task_files.py).
A board task may go to a provider's cloud instead of an agent here (client aihub-1.95.0, hub 1.247.0, aihubclient/cloud_agents.py): this computer starts
it with the provider's own command and sign-in and brings the result back. "tasks": {"cloud": "off"} says no to that here.
A task may be a text run (client aihub-1.96.0, hub 1.252.0, aihubclient/text_runs.py): one agent or local model, with every tool shut off, reads a text
and writes one back. "tasks": {"text": "off"} says no to that here.
"""
import contextlib
import os
import re
import socket
import threading
import time
from pathlib import Path
from .task_claims import _lock_path, _holder, _take, _release, still_waiting, trusted, _state_path, _load_state, claim_note, claim_child, claim_over, cut_off, _note_path, _start_of, _runs  # noqa: F401  (moved to task_claims.py in client aihub-1.57.0; still found here)
from .task_replies import reply_path, _stamp, save_reply, _arrived  # noqa: F401  (moved to task_replies.py in client aihub-1.57.0; still found here)
from .task_save import _secret_env, _scrub, _hub_save, save_left  # noqa: F401  (moved to task_save.py in client aihub-1.57.0; still found here)
from .task_lease import _LeaseLost, _check_lease, _heartbeat  # (moved to task_lease.py in client aihub-1.57.0; still found here)
from .task_cli import wait_for, _print_task, main, takeover  # noqa: F401  (moved to task_cli.py in client aihub-1.57.0; still found here)
from .task_agents import candidates, _limit_hit, run_agent, _files_note, _changed, wanted_model  # noqa: F401  (moved to task_agents.py in client aihub-1.57.0; still found here)
from . import task_live  # aihub-1.60.0: watch and steer (hub 1.122.0)
from . import task_files, task_talk  # aihub-1.93.0: files that came with a task, and conversations (hub 1.241.0)
from . import run_cost  # aihub-1.97.0: what a run uses, while it runs (hub 1.257.0)
from .run_failure import failure, no_colours, used_up   # aihub-1.102.0
from . import agent_stream  # aihub-1.102.0: Claude Code's events as lines, and what is left of a plan after a run
from . import effort  # aihub-1.98.0: how hard the agent thinks, when the hub says so (hub 1.268.0)
from . import receiver_outbox as outbox, receiver_tidy  # aihub-1.90.0: answers kept until the hub has them; how a run ended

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


def _tools(hub, t, folder, container=''):
    """The project's approved tools as allow rules in the task's folder (client aihub-1.36.0). A failure here never stops the task."""
    try:
        return (task_tools or hub.client_part('task_tools')).apply(hub, t, folder, container=container)
    except Exception:
        return []


def _run_env(hub, agent, allow, env):
    """The environment for one run of `agent` (task_tools.run_env, client aihub-1.40.1); env as it was if that cannot be worked out."""
    try:
        return (task_tools or hub.client_part('task_tools')).run_env(agent, allow, env)
    except Exception:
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
CARRY_PROMPT = ('You were stopped in the middle of this task because it had used the amount it was allowed. It may use more now. The task is in TASK.md in the '   # aihub-1.97.0
                'current folder (it was written anew): read it and go on from where you were. As before, nobody can answer questions while you work, and your '
                'final message is sent back as the answer, so make it the complete answer itself.')
CARRY_PATCH = (' The change you had written down before you were stopped is in %s now. Nobody saves that file: use what is right in it, and write the whole change anew '
               'when you hand it in as a patch.')
FOLDER_NOTE = '.aihub-folder.json'   # aihub-1.97.0: in tasks/<id>/ of a run that went on in the folder of an earlier one: which folder that is


def _cut(text, limit):
    text = text if isinstance(text, str) else ''
    return text if len(text) <= limit else text[:limit].rstrip() + '…'


def options(hub):
    opts = getattr(hub, 'agent_settings', hub.agent_config)().get('tasks') or {}
    if not isinstance(opts, dict) or opts.get('mode', 'ask') not in MODES:
        raise RuntimeError('agent.json "tasks" needs "mode": "ask", "auto" or "off"')
    if opts.get('board', 'auto') not in BOARD:
        raise RuntimeError('agent.json "tasks" "board" is "auto" (board work runs in the background) or "ask"')
    return opts


def background(opts, task):
    """Board work the portal marked to run in the background (hub 1.76.0): it runs here without a question unless tasks.board is "ask". Only the
    portal can mark a task so, and the hub refuses the mark from anyone else."""
    return task.get('background') is True and task.get('from_device') == 'web' and opts.get('board', 'auto') == 'auto'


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
    if opts.get('mode') == 'off':
        return {'taking': False}   # aihub-1.102.0 (hub 1.323.0): or the hub gives it work that nobody here will do
    if opts.get('report_capabilities') is not True:
        return {}

    def probe():
        global _probe_result
        try:
            data = hub.client_part('development').capabilities()
            if opts.get('opencode_stack'):
                from . import project_worker, worker_providers
                listed = []
                with contextlib.suppress(Exception):   # aihub-1.89.0 (hub 1.216.0): the hub's listed providers this computer can run
                    listed = worker_providers.ready_models(hub, opts['opencode_stack'])
                data = project_worker.readiness(data, opts['opencode_stack'], listed)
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
    for v in seen.values():
        if v.get('proc') is not None:
            v['proc'].poll()   # aihub-1.92.0: one that ended is reaped, so it does not look alive below
    cut_off(hub)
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
    if r.get('cloud'):   # aihub-1.95.0: the hub uses cloud agents: say what this computer can start
        with contextlib.suppress(Exception):
            from . import cloud_agents
            cloud_agents.tick(hub, r['cloud'])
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
        if outbox.get(hub, 'answer', tid):
            continue  # done here already: its answer is on its way (aihub-1.90.0)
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
    files = [task_files.plain_name(f.get('name')) for f in t.get('files') or [] if isinstance(f, dict)]
    return (f"{t.get('from_label') or 'Another computer'} sent a task to this computer:\n\n{_cut(t.get('prompt', ''), QUESTION_CHARS)}\n\n"
            + (f"With {'1 file' if len(files) == 1 else f'{len(files)} files'}: {', '.join(files)}\n\n" if files else '') + 'Run it here and send back the answer?')


def task_text(t):
    return '\n'.join(['# Task handed over through AI Hub', '', f"From: {t.get('from_label', '')}", f"Sent: {_stamp(t.get('created'))}", '', '---', '',
                      t.get('prompt', ''), ''])


def _report(hub, task_id, state, detail=''):
    """Tell the sender what is happening here; never allowed to stop the run."""
    with contextlib.suppress(Exception):
        hub.api('prompt_handoff_report', _retries=False, _timeout=20, handoff_id=task_id, state=state, detail=str(detail)[:500])


EXACT_MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,119}')


def execute(hub, t, opts, ms=None):
    """Run the task with the first agent here that works and return its answer. Raises RuntimeError when it cannot be done."""
    if ms is None:
        import modelswitch as ms  # beside aihub.py; it shares this connection through AIHUB_CONFIG
    if str(t.get('prompt') or '').startswith(task_talk.ANSWER_LINE):   # aihub-1.96.0: a hub put back to an older version hands an answer to a session out as a task of its own: nothing runs then
        if not any((task_talk.of(t) or {}).get(k) for k in ('go_on', 'session')):
            raise RuntimeError('this is the answer to a session on this computer, and this hub does not say to which any more. Nothing was run')
        t = dict(t, prompt=t['prompt'][len(task_talk.ANSWER_LINE):].lstrip('\n'))
    if isinstance(t.get('text_run'), dict):   # aihub-1.96.0: a text in, a text out: no tools, no folder, and only the writer it names (hub 1.252.0)
        from . import text_runs
        return text_runs.execute(hub, t, opts, ms)
    from .text_runs import LINE
    if str(t.get('prompt') or '').startswith(LINE):   # aihub-1.96.0: a hub put back to an older version hands it out as an ordinary task: never with tools
        raise RuntimeError('this is a text for a model with no tools, and this hub does not say so any more. Nothing was run')
    if isinstance(t.get('cloud'), dict):   # aihub-1.95.0: a provider's cloud does it, on this computer's plan (hub 1.247.0)
        from . import cloud_agents
        return cloud_agents.execute(hub, t, hub.CONFIG.with_name('tasks').resolve() / safe_id(t.get('id')))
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
    folder = (base / task_talk.folder_id(t)).resolve()   # aihub-1.93.0: a conversation's later messages run in its first one's folder
    if folder.parent != base:
        raise ValueError('Unsafe task id: ' + repr(t.get('id')))
    talk = task_talk.of(t)
    if talk and (there := task_talk.elsewhere(hub, t, folder)): return there(ms, entries, reg, opts)   # aihub-1.96.0: it goes on from a session of a project (answers_go_on.py)
    if talk and talk.get('resume'):
        entries = task_talk.prepare(t, folder, entries, reg)
    if t.get('count_must') is True:   # aihub-1.97.0 (hub 1.257.0): a task with a price limit: only an agent whose tokens can be read while it works
        entries = [e for e in entries if e['agent'] in run_cost.AGENTS]
        if not entries:
            raise RuntimeError('This task has a price limit, and no agent here can be counted while it works: that is Claude Code or Codex. Nothing was run')
    carried = carry_folder(hub, t)
    mine = [e for e in entries if e['agent'] == t['carry_on'].get('agent')] if carried else []
    if mine:   # aihub-1.97.0: it was stopped at its price and may use more: on in the same conversation
        folder.mkdir(parents=True, exist_ok=True)
        hub.save(folder / FOLDER_NOTE, {'folder': carried.name})   # for take over, save by hand, and an answer the hub no longer takes
        try:
            return _in_folder(hub, t, ms, mine, reg, carried, opts, True)
        except task_talk.Gone as e:
            (folder / FOLDER_NOTE).unlink(missing_ok=True)
            hub.log(f'Board task {tid}: {e} It starts again from its last answer')
            _report(hub, tid, 'running', 'Its conversation is gone here, so it starts again from its last answer')
    return _in_folder(hub, t, ms, entries, reg, folder, opts)


def carry_folder(hub, t):
    """aihub-1.97.0: the folder of the run a price limit stopped here, when the hub says to go on in it and it is still there; else None."""
    carry = t.get('carry_on')
    if not isinstance(carry, dict):
        return None
    with contextlib.suppress(ValueError, OSError):
        base = hub.CONFIG.with_name('tasks').resolve()
        folder = (base / safe_id(carry.get('folder'))).resolve()
        if folder.parent == base and folder.is_dir():
            return folder
    return None


def run_folder(hub, task_id):
    """aihub-1.97.0: the folder a task ran in here: its own, or the one of the run it went on from (FOLDER_NOTE)."""
    base = hub.CONFIG.with_name('tasks').resolve()
    own = (base / safe_id(task_id)).resolve()
    with contextlib.suppress(ValueError, OSError, AttributeError):
        there = (base / safe_id(hub.load(own / FOLDER_NOTE).get('folder'))).resolve()
        if own.parent == base and there.parent == base and there.is_dir():
            return there
    return own


def _in_folder(hub, t, ms, entries, reg, folder, opts, carry=False):
    """The run itself, in its folder."""
    tid = safe_id(t.get('id'))
    folder.mkdir(parents=True, exist_ok=True)
    minutes = float(opts.get('minutes', MINUTES))
    runtime = None
    with contextlib.ExitStack() as stack:
        stack.enter_context(task_talk.alone(hub, t))
        text = task_text(t) + task_files.lines(task_files.fetch(hub, t, folder))
        if (t.get('environment') or {}).get('active') and t.get('from_device') == 'web' and t.get('project'):
            dev = hub.client_part('development')
            _report(hub, tid, 'running', 'Preparing Docker development environment')
            runtime = stack.enter_context(dev.workspace(hub, t, folder, minutes))
            text += dev.instructions(runtime)
        (folder / 'TASK.md').write_text(text, encoding='utf-8')
        if t.get('from_device') == 'web':   # aihub-1.59.0: a board review's screenshots go in ./shots (hub 1.121.0)
            with contextlib.suppress(Exception):
                from . import worker_shots
                worker_shots.fetch(hub, t.get('id'), folder, t.get('prompt'))
        allow = _tools(hub, t, folder, runtime['name'] if runtime else '')
        return _execute_entries(hub, t, ms, entries, reg, folder, allow, minutes, runtime, carry)


def _execute_entries(hub, t, ms, entries, reg, folder, allow, minutes, runtime, carry=False):
    busy = []
    project = t.get('project') if isinstance(t.get('project'), str) else ''
    talk = task_talk.of(t)   # aihub-1.93.0: a message of a conversation
    going_on = carry or bool(talk and talk.get('resume'))
    aside = _hp(hub).set_aside(folder) if carry else ''   # aihub-1.97.0: what the stopped run had left is never taken for this run's
    prompt = CARRY_PROMPT + (CARRY_PATCH % aside if aside else '') if carry else task_talk.NEXT_PROMPT if going_on else task_talk.RUN_PROMPT if talk else RUN_PROMPT
    began = time.time() if going_on else 0

    def command(entry):
        spec = reg[entry['agent']]
        return task_talk.argv(ms, spec, entry, folder, prompt) if going_on else ms.headless_argv(spec, entry, prompt)

    def leg(entry, spec, stream, note, so_far):
        argv = command(entry) if note is None else task_live.continue_argv(ms, spec, entry, note, so_far)
        return stream.dress(argv) if stream else argv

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
        task_talk.tell(hub, t, agent=entry['agent'])
        entry = effort.give(hub, ms, reg[entry['agent']], entry, t)   # aihub-1.98.0: as it was, unless the claim names a step
        live = task_live.current(t['id'])
        stream = agent_stream.start(hub, ms, entry['agent'], reg[entry['agent']]) if live else None   # aihub-1.102.0: what Claude Code does, as it does it
        ran_at = time.time()
        while True:
            started, run_env = time.monotonic(), effort.environment(entry, env)
            if live:   # aihub-1.60.0: what it prints goes to the task's pop-up, and a person may nudge, pause or take over the run
                live.values = values
                spec = reg[entry['agent']]
                with live.meter.during(run_cost.on_computer(entry['agent'], folder, run_env)) if live.meter else contextlib.nullcontext(), \
                    live.circles.during(entry['agent'], run_cost.on_computer(entry['agent'], folder, env), folder) if live.circles else contextlib.nullcontext():   # aihub-1.97.0, aihub-1.98.0
                    code, out, err = task_live.run(lambda note, so_far, spec=spec, entry=entry, stream=stream: leg(entry, spec, stream, note, so_far),
                                                   folder, minutes, run_env, live, stream=stream)
                if stream and stream.refused(code, err):   # it does not take the option after all, and did nothing yet
                    stream = None
                    _check_lease(t)
                    continue
            else:
                code, out, err = run_agent(command(entry), folder, minutes, run_env)
            # aihub-1.98.0: an agent that did not take the step it was told runs once more without it (then `think` is gone: never a third time)
            plain = None if live and (live.wrapped or live.priced) else effort.refused(hub, ms, reg[entry['agent']], entry, t, code, out, err, time.monotonic() - started)
            if plain is None:
                effort.ignored(hub, ms, reg[entry['agent']], entry, t, err)
                break
            _check_lease(t)
            entry = plain
        if stream:
            stream.report(ms)
        elif entry['agent'] == 'codex':
            agent_stream.report_codex(ms, folder, env, ran_at)
        out, err = _scrub(hub, out, values), _scrub(hub, err, values)
        with (folder / 'run.log').open('a', encoding='utf-8') as f:
            f.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} {label}: {code} ===\n{out}\n--- stderr ---\n{err}\n")
        if talk and not task_talk.lost(code, out, err):
            task_talk.remember(ms, reg, entry, folder, out, err)
        elif talk and going_on:
            raise task_talk.Gone(f"{reg[entry['agent']].get('name', entry['agent'])} no longer has this conversation on the computer.")
        if carry and task_talk.lost(code, out, err):
            raise task_talk.Gone(f"{reg[entry['agent']].get('name', entry['agent'])} no longer has this conversation on the computer.")
        if live and live.priced:   # aihub-1.97.0: stopped at its price: nothing unfinished is saved by itself
            left = folder / 'hub-changes.patch'
            return out.strip() + _files_note(folder, runtime['folder'] if runtime else None, began) + (
                f'\n\n(It had left {left} on {socket.gethostname()}. That was not saved to the project.)' if left.is_file() else '')
        if code == 0:
            answer = out.strip() or no_colours(err).strip()[-4000:] or '(The agent finished without an answer.)'
            return answer + _files_note(folder, runtime['folder'] if runtime else None, began) + _hub_save(hub, t, folder)
        if isinstance(code, int) and ms.OUT_OF_USAGE.search((out + err)[-4000:]):
            busy.append((label, _limit_hit(ms, entry['agent'], no_colours(out + err))))
            continue
        raise RuntimeError(failure(busy, label, code, out, err))
    raise RuntimeError('Every agent here is out of usage (' + used_up(busy) + ')')


def run(hub, task_id, ask=False, ms=None):
    """Do one task waiting here: in the detached helper poll() starts, or by hand (`aihub.py task run --id ID`). Returns True when answered.
    While it asks or runs, no other helper on this computer (another AI Hub client's) asks about the same task."""
    kept = outbox.get(hub, 'answer', task_id)
    if kept:   # aihub-1.90.0: it ran here and only its answer did not get through
        return outbox.send(hub, kept) == 'sent'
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


def _answered(hub, task_id, text, state=''):
    """Write an answer down, send it, and only then forget that this computer took the task (aihub-1.92.0): with neither done (a full disk
    and no hub) the receiver answers it as cut off later."""
    got = outbox.send(hub, outbox.keep(hub, 'answer', task_id, text, state))
    if got != 'waiting' or outbox.get(hub, 'answer', task_id):
        claim_over(hub, task_id)
    return got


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
    claim_note(hub, t)   # aihub-1.92.0: first, so a power cut at any moment leaves word of it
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
        if outbox.refused(hub, e):
            claim_over(hub, task_id)   # otherwise the hub may have it as taken: the receiver asks (cut_off)
        return False
    if t.get('lease_seconds'):
        claim_over(hub, task_id)   # the hub's own lease ends it
    try:
        with _heartbeat(hub, t) as task, task_live.watch(hub, task):
            answer = execute(hub, task, opts, ms)
    except _LeaseLost as e:   # aihub-1.60.0: task_live.TakenOver too (a person took it over from the portal)
        hub.log(f'Prompt handoff {task_id}: {e}, no reply sent')
        claim_over(hub, task_id)
        return False
    except Exception as e:
        hub.log(f'Prompt handoff {task_id} failed: {e}')
        receiver_tidy.ended(hub, task_talk.folder_id(t), 'failed')
        gone = isinstance(e, task_talk.Gone)
        if gone:
            task_talk.tell(hub, t, gone=str(e))   # aihub-1.93.0: the hub offers a new start
        with contextlib.suppress(Exception):
            _answered(hub, task_id, str(e) if gone else f'Could not do it on {socket.gethostname()}: {e}', 'failed')
        if ask:  # a task run in the background tells only its sender (the board), never this screen
            hub.receiver_notice('The task from ' + (t.get('from_label') or 'another computer') + ' did not finish:\n\n' + str(e)[:400])
        return False
    if t.get('from_device') == 'web':   # aihub-1.59.0: the worker's screenshots for the board's UI review, while the claim is still ours
        with contextlib.suppress(Exception):
            from . import worker_shots
            worker_shots.send(hub, task_id, carry_folder(hub, t) or hub.CONFIG.with_name('tasks').resolve() / safe_id(task_id))
    receiver_tidy.ended(hub, task_talk.folder_id(t), 'answered')
    if carry_folder(hub, t):   # aihub-1.97.0: its days begin again
        receiver_tidy.ended(hub, carry_folder(hub, t).name, 'answered')
    # aihub-1.90.0: written down first, so an outage no longer loses it: the receiver sends it once the hub is back. The hub has the last word
    # on a leased claim (aihub-1.53.1): an answer it refuses stays in this task's folder (answer.txt, and the run's output in run.log).
    if _answered(hub, task_id, answer) != 'sent':
        return False
    hub.log(f'Prompt handoff {task_id} answered')
    return True
