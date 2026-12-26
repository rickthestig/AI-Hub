"""Prompt handoffs: which agent here runs a task (the one the task or this computer asked for, then the switch.json chain, then any installed
agent with a non-interactive command), and running it in its own folder with a time limit. Part of tasks.py until client aihub-1.57.0;
tasks.py still offers every name below."""
import contextlib
import os
import socket
import subprocess
import sys
import time
from pathlib import Path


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
    for agent in tasks.BUILTIN:
        if not any(x['agent'] == agent for x in out):
            add(agent, '')
    return out

def _limit_hit(ms, agent, text):
    """An agent ran out of usage on a task here: the hub hears of it, so the board and routing wait for it to reset (client aihub-1.34.0, hub
    1.81.0; one quick try that never stops the run). Returns when it resets, or None (aihub-1.102.0)."""
    until = None
    with contextlib.suppress(Exception):
        until = ms.parse_reset(text[-4000:], time.time())
        ms.report_limit(agent, until, timeout=5)
    return until

def run_agent(argv, cwd, minutes, env=None):
    """(exit code or reason, stdout, stderr) of one non-interactive run. env: the environment with the project's secrets (aihub-1.39.0)."""
    extra = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}  # CREATE_NO_WINDOW: no console flashes up from the windowless receiver
    if env is not None:
        extra['env'] = env
    try:
        with subprocess.Popen(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                              errors='replace', **extra) as r:
            tasks.claim_child(r.pid)   # aihub-1.92.0 (task_claims.py)
            try:
                out, err = r.communicate(timeout=minutes * 60)
            except BaseException as e:   # as subprocess.run does
                r.kill()
                if sys.platform == 'win32' and isinstance(e, subprocess.TimeoutExpired):
                    e.stdout, e.stderr = r.communicate()
                raise
        return r.returncode, out or '', err or ''
    except subprocess.TimeoutExpired as e:
        text = lambda v: v.decode('utf-8', 'replace') if isinstance(v, bytes) else (v or '')
        return f'stopped after {minutes:g} minutes', text(e.stdout), text(e.stderr)
    except OSError as e:
        return 'could not start', '', str(e)

def _files_note(folder, workspace=None, since=0):
    """The files the agent made there. since (aihub-1.93.0): in a conversation's folder, only what changed since this message began."""
    made = []
    for base, dirs, files in os.walk(folder):
        if Path(base) == folder and workspace in dirs:
            dirs.remove(workspace)
        dirs[:] = [d for d in dirs if d not in ('__pycache__', '.pytest_cache', 'node_modules', '.git')]   # aihub-1.102.0: made by programs, not by the agent
        made.extend((Path(base) / name).relative_to(folder).as_posix() for name in files if name not in ('TASK.md', 'run.log', 'answer.txt', '.aihub-end.json', '.aihub-talk.json', '.aihub-files.json'))
    sent = tasks.task_files.known(folder)   # aihub-1.93.0: files that came with it
    made = sorted(m for m in made if not (m.startswith('files/') and m[6:] in sent) and (not since or _changed(folder / m) >= since - 2))
    made = [m for m in made if m != '.claude/settings.local.json']   # written by this client (task_tools), not by the agent
    if not made:
        return ''
    return f"\n\n(Files it made are in {folder} on {socket.gethostname()}: {', '.join(made[:20])}{' …' if len(made) > 20 else ''})"

def _changed(path):
    with contextlib.suppress(OSError):
        return os.lstat(path).st_mtime
    return 0

def wanted_model(ms, spec, wanted):
    """The model of this agent that a task asks for: one its list names (resolve_model: the exact id, or every word of the hint), else, for an
    agent with no command of its own that lists every model (Codex lists only what its settings name, Claude Code a few aliases), the model
    exactly as the board names it when it is a plain id such as gpt-5.5 or claude-sonnet-4-5, since its --model takes one as is (client
    aihub-1.29.0). '' otherwise: the agent's usual model is used."""
    found = ms.resolve_model(spec, [wanted])
    if found:
        return found
    if not spec.get('list') and (spec.get('headless_model') or spec.get('model')) and tasks.EXACT_MODEL.fullmatch(wanted or ''):
        return wanted
    return ''


# Last, so that either module can be imported first: tasks.py imports the names above from here.
from . import tasks
