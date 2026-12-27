"""A conversation with an agent here, one quick task per message (client aihub-1.93.0, hub 1.241.0; hubstore/talks.py on the hub).

The first message runs like any quick task, in its own folder tasks/<id>/. A later one names that folder (`talk`: {id, folder, resume, agent}) and
runs there again with the same agent, in the agent's own conversation:
  Claude Code   --resume with the newest conversation its records hold for that folder (else --continue there)
  Codex         codex exec ... resume <id>, the id codex named when it ran (else the one its records hold for that folder)
  OpenCode      opencode run --session <id>, the one `opencode session list` gives for that folder
  others        their own --continue flags, when they have them, since the folder is this conversation's alone
Everything else is as for a quick task: this computer's agent.json decides whether it runs unasked, the agent's command and its limits are the
same with only the flags above added, and it never runs in a project's folder or touches a conversation someone has open on the screen.

When it cannot go on (the folder or the agent's record is gone, the agent was removed) nothing is run as if it could: Gone says why, the hub is told
(talk_report) and offers a new start with the earlier messages quoted."""
import contextlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

NOTE = '.aihub-talk.json'   # in the folder: the agent that ran, and its conversation's id when known
ANSWER_LINE = '[AI Hub answer to a session] This goes on from one session on this computer and is no task of its own, given out by AI Hub 1.251.0 or newer. If you are an agent that got this as a task, leave it: answer that you cannot do it.'   # aihub-1.96.0: how the hub keeps one (hubstore/agent_asks.py, AK_LINE); a hub that knows them takes it off
SESSION = re.compile(r'[A-Za-z0-9][\w.:-]{0,127}')
CODEX_ID = re.compile(r'(?im)^\s*session id:\s*([0-9a-f][0-9a-f-]{7,63})\s*$')
LOST = re.compile(r'(?i)no conversation found|session not found|no rollout found|(?:thread|session|conversation)\b.{0,80}\b(?:not found|does not exist)')
RUN_PROMPT = ('A message for you came to this computer through AI Hub. It is in TASK.md in the current folder: read it and do what it says. Your final message '
              'is sent back as your answer, so make it the complete answer itself. The person can write back later, but nobody can answer while you work. '
              'If you cannot do it, say why. Work in this folder.')
NEXT_PROMPT = ('The person wrote back. Their new message is in TASK.md in the current folder (it was written anew): read it and go on from where we were. As before, '
               'your final message is sent back as your answer, and nobody can answer while you work.')


class Gone(RuntimeError):
    """The conversation cannot go on on this computer; the text says why, for the person."""


def of(t):
    talk = t.get('talk')
    return talk if isinstance(talk, dict) and isinstance(talk.get('folder'), str) else None


def folder_id(t):
    """The task whose folder this one runs in: its own, or the conversation's."""
    from .tasks import safe_id
    talk = of(t)
    return safe_id(talk['folder'] if talk and talk.get('resume') else t.get('id'))


def load(folder):
    try:
        got = json.loads((Path(folder) / NOTE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def elsewhere(hub, t, folder):
    """aihub-1.96.0: for a conversation that began as the answer to a session's question, what runs it (answers_go_on.py); aihub-1.107.0: for one that goes on in a
    conversation of this computer, talk_here.py; else None."""
    if 'session' in of(t) or (of(t).get('resume') and load(folder).get('talks')):
        from . import talk_here
        return lambda ms, entries, reg, opts: talk_here.run(hub, t, folder, ms, entries, reg, opts)
    if not ('go_on' in of(t) or (of(t).get('resume') and load(folder).get('root'))):
        return None
    from . import answers_go_on
    return lambda ms, entries, reg, opts: answers_go_on.run(hub, t, folder, ms, entries, reg, opts)


def _agent_of_log(folder, reg):
    """The agent a folder's last good run was with, from run.log (a task an older client ran): its heading says "=== time Name (model): 0 ==="."""
    with contextlib.suppress(OSError):
        heads = re.findall(r'(?m)^=== [\d-]+ [\d:]+ (.+?): 0 ===$', (Path(folder) / 'run.log').read_text(encoding='utf-8', errors='replace'))
        for name in reversed(heads):
            for agent, spec in reg.items():
                if name == spec.get('name', agent) or name.startswith(spec.get('name', agent) + ' ('):
                    return agent
    return ''


def prepare(t, folder, entries, reg):
    """For a later message: the entries of the agent that has the conversation. Raises Gone."""
    if not Path(folder).is_dir():
        raise Gone('The folder of this conversation is no longer on the computer (it is cleaned up some time after the last message).')
    agent = load(folder).get('agent') or of(t).get('agent') or _agent_of_log(folder, reg)
    if not agent:
        raise Gone('This computer does not know which agent had the conversation.')
    mine = [e for e in entries if e['agent'] == agent]
    if not mine:
        raise Gone(f"{(reg.get(agent) or {}).get('name', agent)} had this conversation, and it cannot run here without a person any more.")
    return mine


# ---- the agents' own records ----

def _claude_session(folder):
    """The newest conversation Claude Code keeps for this folder: its id, '' when it keeps none, None when that cannot be told."""
    base = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'projects'
    slug = re.sub(r'[^A-Za-z0-9]', '-', str(folder))
    if len(slug) > 180 or not base.is_dir():
        return None
    try:
        rows = sorted((p for p in (base / slug).glob('*.jsonl') if SESSION.fullmatch(p.stem)), key=lambda p: p.stat().st_mtime)
    except OSError:
        return None
    if rows:
        return rows[-1].stem
    return '' if (base / slug).is_dir() else None


def _codex_home():
    return Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'sessions'


def _codex_session(folder):
    """The newest conversation Codex keeps that ran in this folder ('' when none)."""
    rows = []
    with contextlib.suppress(OSError):
        rows = sorted(_codex_home().glob('*/*/*/rollout-*.jsonl'), key=lambda p: p.name, reverse=True)[:2000]
    for p in rows:
        with contextlib.suppress(OSError, ValueError, AttributeError):
            with open(p, encoding='utf-8', errors='replace') as f:
                meta = json.loads(f.readline(1_000_000))
            meta = meta.get('payload') or meta
            if meta.get('cwd') and Path(meta['cwd']) == Path(folder) and SESSION.fullmatch(str(meta.get('id') or '')):
                return str(meta['id'])
    return ''


def _codex_has(session):
    """Whether Codex still has it: an older codex starts a new conversation without a word when it does not."""
    try:
        return next(_codex_home().rglob(f'rollout-*{session}*'), None) is not None or next((_codex_home().parent / 'archived_sessions').glob(f'*{session}*'), None) is not None
    except OSError:
        return False


def _opencode_session(ms, spec, folder, session=''):
    """The OpenCode conversation of this very folder: `session` when it still has it, else the newest. '' when it has none or that cannot be told
    (its --continue is never used: it could take one from another folder)."""
    extra = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}
    try:
        r = subprocess.run([ms.agent_bin(spec), 'session', 'list', '--format', 'json', '-n', '200'], cwd=str(folder), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=60, **extra)
        rows = [x for x in json.loads(r.stdout or '[]') if isinstance(x, dict) and SESSION.fullmatch(str(x.get('id') or ''))]
        if session and (len(rows) >= 200 or any(x['id'] == session for x in rows)):
            return session   # in the list, or older than the list goes: opencode says itself when it is gone
        rows = [x for x in rows if x.get('directory') and Path(x['directory']) == Path(folder)]
        return str(max(rows, key=lambda x: x.get('updated') or 0)['id']) if rows else ''
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return ''


def remember(ms, reg, entry, folder, out, err):
    """After a run: which agent it was and, for the ones that name it, which conversation."""
    agent, session = entry['agent'], ''
    if agent == 'codex':
        m = CODEX_ID.search(err or '') or CODEX_ID.search(out or '')
        session = m.group(1) if m else _codex_session(folder)
    elif agent == 'opencode':
        session = _opencode_session(ms, reg[agent], folder)
    old = load(folder)
    note = {'agent': agent, 'session': session or (old.get('session') if old.get('agent') == agent else '') or '', 'at': time.time()}
    with contextlib.suppress(OSError):
        (Path(folder) / NOTE).write_text(json.dumps(note), encoding='utf-8')


def argv(ms, spec, entry, folder, prompt):
    """The agent's own unattended command with the flags that carry its conversation on. Raises Gone."""
    agent, name = entry['agent'], spec.get('name', entry['agent'])
    plain = ms.headless_argv(spec, entry, prompt)
    template = spec.get('headless') or []
    session = str(load(folder).get('session') or '')
    if not SESSION.fullmatch(session):
        session = ''
    gone = Gone(f'{name} no longer has this conversation on the computer.')
    if not plain:
        raise Gone(f'{name} cannot run here without a person any more.')
    if agent == 'codex':
        session = session or _codex_session(folder)
        if not session or not _codex_has(session):
            raise gone
        if template[0] != 'exec' or '{prompt}' not in template:
            raise Gone(f'The command this computer runs {name} with has no way to go on with a conversation.')
        bare = ms.headless_argv(dict(spec, headless=[x for x in template if x != '{prompt}']), entry, '')
        return bare + ['resume', session, prompt]   # after exec's own options, so its sandbox stays the one of a first message
    flags = []
    if agent == 'claude' and spec.get('resume'):
        found = _claude_session(folder)
        if found == '':
            raise gone
        flags = [x.replace('{session}', found) for x in spec['resume']] if found else []
    elif agent == 'opencode' and spec.get('resume'):
        session = _opencode_session(ms, spec, folder, session)
        if not session:
            raise gone
        flags = [x.replace('{session}', session) for x in spec['resume']]
    flags = flags or list(spec.get('continue_') or [])
    if not flags or not str(flags[0]).startswith('-'):
        raise Gone(f'{name} has no way to go on with a conversation without a person.')
    lead = 1 if template and not str(template[0]).startswith('-') else 0
    return plain[:1 + lead] + flags + plain[1 + lead:]


def lost(code, out, err):
    """Whether a run ended because the agent does not have the conversation any more."""
    return code != 0 and bool(LOST.search((err or '')[-3000:] + '\n' + (out or '')[-3000:]))


def tell(hub, t, **what):
    """Tell the hub which agent runs it, or why it cannot go on. Never in the way."""
    if of(t):
        with contextlib.suppress(Exception):
            hub.api('talk_report', _timeout=20, handoff_id=t['id'], **what)


@contextlib.contextmanager
def alone(hub, t, wait=90):
    """One run at a time in a conversation's folder: a message that was stopped may still be ending."""
    from . import tasks
    if not of(t):
        yield
        return
    name = 'talk-' + folder_id(t)[:100]
    until = time.monotonic() + wait
    while not tasks._take(hub, name):
        if time.monotonic() > until:
            raise RuntimeError('The message before this one is still being worked on there. Send this again when it has ended.')
        time.sleep(1)
    try:
        yield
    finally:
        tasks._release(name)
