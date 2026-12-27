"""Going on from a session here whose turn ended with a question (client aihub-1.96.0, hub 1.251.0; docs/answer-an-agent.md, answers.py).

The person wrote an answer on the hub. It comes as the first message of a conversation (a quick task, task_talk.py) that names the session, and goes
on in a COPY of it, in the project's folder: `claude --resume <session> --fork-session --session-id <new> -p -- <words>`. Measured with Claude Code
2.1.356: the words reach the model as the person's own message, and the session on the screen is left as it was. Whether the task may run at all is
decided before this, by this computer's own `tasks` rules, as for any quick task; the agent's unattended command and its limits are the usual ones.

Nothing runs unless that session still waits with the very question the answer was given to: its note (.aihub/asks/<session>.turn.json, written when
the turn ended, with the hub's id of the question once that was offered) goes away as soon as somebody types
there, and the next question has another. Only Claude Code: the others say so, and the hub offers a new start with the messages quoted."""
import contextlib
import json
import os
import re
import time
import uuid
from pathlib import Path

from . import agent_stream, answers, task_live, task_talk

NOT_THERE = 'That session went on without this, or is no longer there, so nothing was sent to it. Look at it on that computer.'


def _waiting(hub, agent, session, ask_id):
    """(project folder, note path, note) of the session that ended with this question and was not written to since; None when there is none."""
    if not (isinstance(session, str) and session and isinstance(ask_id, str) and re.fullmatch(r'aq_[0-9a-f]{16}', ask_id)):
        return None   # an answer that does not say to which question
    known = hub.CONFIG.with_name('projects.json')
    try:
        roots = [Path(r) for r in hub.load(known).values() if isinstance(r, str)]
    except (OSError, ValueError, AttributeError):
        return None
    for root in roots:
        for path, d in answers.notes(root):
            if d.get('kind') == 'turn' and d.get('agent') == agent and d.get('session') == session and d.get('id') == ask_id:
                return root, path, d
    return None


def argv(ms, spec, entry, words, session, new=''):
    """The agent's own unattended command, going on from `session`, in a copy with the id `new` when one is given."""
    template = spec.get('headless') or []
    if '{prompt}' not in template or not ms.agent_bin(spec):
        raise task_talk.Gone('The command this computer runs Claude Code with has no way to go on with a session.')
    if str(ms.agent_bin(spec)).lower().endswith(('.cmd', '.bat')):   # a batch file would read some of the words as its own
        raise task_talk.Gone('Claude Code runs through a batch file on this computer, which cannot be given an answer safely. Answer it there.')
    bare = ms.headless_argv(dict(spec, headless=[x for x in template if x != '{prompt}']), entry, '')
    words = ' ' + words if words.startswith('/') else words   # never one of the agent's own commands
    return bare + ['--resume', session] + (['--fork-session', '--session-id', new] if new else []) + ['--', words]


def run(hub, t, folder, ms, entries, reg, opts):
    """Do it: the first answer in a copy of the session, a later message in that same copy. Returns the agent's answer. folder: this
    conversation's own (tasks/<id>), which keeps what is needed to go on, and the log."""
    from . import tasks
    talk = task_talk.of(t)
    first_one, ask, kept = 'go_on' in talk, talk.get('go_on'), task_talk.load(folder)
    if first_one and not (isinstance(ask, dict) and ask):   # the hub no longer has the question: never a task of its own instead
        raise task_talk.Gone(NOT_THERE)
    agent = str((ask or kept).get('agent') or '')
    entry = next((e for e in entries if e['agent'] == agent), None)
    if agent != 'claude' or entry is None:
        raise task_talk.Gone('Only Claude Code can go on from a session, and it cannot run here without a person.' if agent != 'claude' else 'Claude Code cannot run here without a person.')
    if agent not in answers.settings(hub)['for']:   # for every message: switched off means off
        raise task_talk.Gone('Answers from the hub were switched off on that computer.')
    if t.get('files'):
        raise RuntimeError('This conversation goes on in a project folder, which takes no files from here. Write it again without them.')
    words, new = str(t.get('prompt') or '').strip(), ''
    with task_talk.alone(hub, t):
        if ask:
            found = _waiting(hub, agent, ask.get('session'), ask.get('id'))
            if not found:
                raise task_talk.Gone(NOT_THERE)
            root, path, note = found
            session, new, cwd = note['session'], str(uuid.uuid4()), str(note.get('cwd') or root)
        else:
            root, session, cwd = Path(kept['root']), kept['session'], str(kept.get('cwd') or kept['root'])
        if not Path(cwd).is_dir():
            raise task_talk.Gone('The folder of that session is no longer on the computer.')
        try:   # aihub-1.100.0: the project's own settings stay out of a run with nobody there (contained.py)
            project = (hub.load(Path(root) / '.aihub' / 'state.json') or {}).get('project') or ''
        except (OSError, ValueError, AttributeError):
            project = ''

        def begin():   # what cannot run leaves the note, and the session, as they were
            if ask:
                Path(folder).mkdir(parents=True, exist_ok=True)
                (Path(folder) / task_talk.NOTE).write_text(json.dumps({'agent': agent, 'session': new or session, 'root': str(root), 'cwd': cwd, 'at': time.time()}), encoding='utf-8')
                with contextlib.suppress(OSError):
                    path.unlink()   # answered: not offered again
            task_talk.tell(hub, t, agent=agent)
        answer = drive(hub, t, folder, ms, reg, entry, opts, words, session, new, root, cwd, project, begin)
    return answer + (f"\n\n(This went on in a copy of that session. To open the copy on that computer: claude --resume {new}, in {cwd})" if new else '')


def drive(hub, t, folder, ms, reg, entry, opts, words, session, new, root, cwd, project, begin):
    """Run Claude Code once, going on from `session` (in a copy with the id `new` when one is given), and return its answer. begin() is called when nothing can
    keep it from running any more. The caller holds task_talk.alone. Used here and by talk_here.py (aihub-1.107.0)."""
    from . import tasks
    agent = entry['agent']
    spec = reg[agent]
    left = hub.client_part('contained').leave_out(hub, agent, spec, ms.agent_bin(spec), cwd, project)
    entry = dict(entry, contained=left.args)
    first = argv(ms, spec, entry, words, session, new)
    tasks._check_lease(t)
    begin()
    label = ms.entry_label(entry, reg)
    tasks._report(hub, t['id'], 'running', label + ' in ' + Path(root).name + (', without the settings for agents that the project carries' if left else ''))
    # AIHUB_UNATTENDED: this run asks nobody anything, and is not the conversation a later pickup carries on
    env = dict(tasks._run_env(hub, agent, [], None) or os.environ, AIHUB_TASK_ID=t['id'], AIHUB_UNATTENDED='1', **left.env)
    if hasattr(hub, 'undo_keep'):   # aihub-1.98.0: it works in the project's own folder (undo.py)
        hub.undo_keep(root, agent, 'task', 15.0)
    minutes, live = float(opts.get('minutes', tasks.MINUTES)), task_live.current(t['id'])
    if live:
        stream = agent_stream.start(hub, ms, agent, spec)   # aihub-1.102.0
        while True:
            def leg(more, so_far, stream=stream):
                line = first if more is None else argv(ms, spec, entry, more, new or session)
                return stream.dress(line) if stream else line
            code, out, err = task_live.run(leg, cwd, minutes, env, live, stream=stream)
            if not (stream and stream.refused(code, err)):
                break
            stream = None
        if stream:
            stream.report(ms)
    else:
        code, out, err = tasks.run_agent(first, Path(cwd), minutes, env)
    with (Path(folder) / 'run.log').open('a', encoding='utf-8') as f:
        f.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} {label}: {code} ===\n{out}\n--- stderr ---\n{err}\n")
    if task_talk.lost(code, out, err):
        raise task_talk.Gone('Claude Code no longer has that session on the computer.')
    if code != 0:
        raise RuntimeError(f"{label} {'ended with status ' + str(code) if isinstance(code, int) else code}: {(err.strip() or out.strip())[-400:]}")
    return out.strip() or '(The agent finished without an answer.)'
