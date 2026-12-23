"""What a finished session on this computer said, short enough for one model to read (client aihub-1.96.0, hub 1.253.0; hubstore/session_lessons.py on the
hub: suggestions from finished sessions, docs/lessons.md).

The hub asks for a look at one session by a text run (text_runs.py, kind "session") that brings instructions and names only. fill() finds what the
agent kept of that session here (Claude Code's transcript, Codex's rollout, OpenCode's own export) and puts an excerpt under the instructions: the
person's messages, the agent's last words of each turn, and the commands that failed with their last line. Never the contents of files, never what any
other tool printed. The newest turns first, until EXCERPT characters are full. Secrets are taken out before anything is cut, by the patterns of
carry_redact.py and by the values this computer keeps (aihub.py secrets); if a kept value is still in it, nothing is sent at all. Every line stands behind
"> ", so nothing in it can end the quoted block. The excerpt goes to the writer on this computer and nowhere else: the hub gets that writer's answer,
and on a failure a sentence of ours without a word of the session.

agent.json "session_suggestions": false refuses every look, and then no prompts are counted either (turns)."""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

EXCERPT = 14000       # characters of the excerpt
TAIL = 12 * 1024 * 1024   # bytes read from the end of a transcript
EXPORT = 64 * 1024 * 1024
PERSON = 2000         # of one message of the person
AGENT = 900           # of the agent's last words in one turn
COMMAND = 200
FAILED = 4            # failed commands shown per turn
LONGEST = 200000      # of one message that is looked at at all
SESSION = re.compile(r'[\w.:-]{1,128}')
# What programs put in the person's place in a transcript: not their words.
NOT_SAID = re.compile(r'\s*(?:<(?:local-command|command-(?:name|message|args)|bash-(?:input|stdout|stderr)|environment_context|user_instructions|permissions|turn_aborted|task-notification)|'
                      r'# AGENTS\.md instructions|\[Request interrupted|Caveat: The messages below)')
REMINDER = re.compile(r'(?s)<system-reminder>.*?(?:</system-reminder>|\Z)')
CONTROL = re.compile('[' + r'\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f' + chr(0xd800) + '-' + chr(0xdfff) + ']')   # and halves of a character
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')


def refused(hub):
    """Whether this computer's owner said no to it. Settings that cannot be read count as a no."""
    try:
        return getattr(hub, 'agent_settings', hub.agent_config)().get('session_suggestions') is False
    except Exception:
        return True


# ---- counting prompts, for the hub's "by itself" ----
def turns(hub, root, agent, session, state, task=''):
    """How many prompts a person gave this session, for the report that it stopped; None when there is nothing to say (a run nobody sat at, another state,
    this computer says no). Counted here, in .aihub/session-turns.json, which is never uploaded: {agent:session: [prompts, mark]}. Most agents say
    working with each prompt. Codex says nothing until its turn ended, and then with the prompt; where it also has the plugin's hooks it says both, so the
    prompt last counted at working (its mark) is not counted again when it comes back with stopped."""
    if os.environ.get('AIHUB_UNATTENDED') or not session or refused(hub) or state not in ('working', 'stopped'):
        return None
    path = Path(root) / '.aihub' / 'session-turns.json'
    try:
        seen = hub.load(path)
    except (OSError, ValueError):
        seen = {}
    seen = seen if isinstance(seen, dict) else {}
    key = agent + ':' + session
    had = seen.get(key)
    n, mark = had if isinstance(had, list) and len(had) == 2 and type(had[0]) is int else (0, '')
    words = ' '.join(str(task).split())
    if words and not NOT_SAID.match(words):
        this = hashlib.sha256(words.encode('utf-8', 'replace')).hexdigest()[:12]
        n, mark = (n + 1, this) if state == 'working' else (n if mark == this else n + 1, '')
        seen.pop(key, None)
        seen[key] = [n, mark]
        hub.save(path, dict(list(seen.items())[-50:]))
    return n or None if state == 'stopped' else None


# ---- the transcripts ----
def _tail(path, limit=TAIL):
    """The JSON lines at the end of a file that may be huge and may still be written to: a line that is not whole is left out."""
    with open(path, 'rb') as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - limit))
        data = f.read(limit)
    lines = data.split(b'\n')
    if size > limit:
        lines = lines[1:]
    out = []
    for raw in lines:
        if raw.strip():
            with contextlib.suppress(ValueError, RecursionError):
                row = json.loads(raw)
                if isinstance(row, dict):
                    out.append(row)
    return out


def _words(content, kinds=('text', 'input_text', 'output_text')):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ''
    return '\n'.join(b['text'] for b in content if isinstance(b, dict) and b.get('type') in kinds and isinstance(b.get('text'), str))


class _Turns:
    """The session as turns: what the person said, what failed, and the agent's last words before the person spoke again."""
    def __init__(self):
        self.rows = []

    def person(self, text):
        text = REMINDER.sub('', text[:LONGEST]).strip()
        if text and not NOT_SAID.match(text):
            self.rows.append({'person': text, 'failed': [], 'agent': ''})

    def _now(self):
        if not self.rows:
            self.rows.append({'person': '', 'failed': [], 'agent': ''})
        return self.rows[-1]

    def agent(self, text):
        if text.strip():
            self._now()['agent'] = text[:LONGEST].strip()

    def failed(self, command, output):
        if command:
            self._now()['failed'].append((command, ANSI.sub('', output)[-LONGEST:]))


def _claude(rows):
    t, calls = _Turns(), {}
    for r in rows:
        m = r.get('message')
        if r.get('isSidechain') or r.get('isMeta') or r.get('isCompactSummary') or not isinstance(m, dict):
            continue
        content = m.get('content')
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if r.get('type') == 'assistant':
            t.agent(_words(content))
            for b in blocks:
                if b.get('type') == 'tool_use' and isinstance(b.get('input'), dict) and isinstance(b['input'].get('command'), str):
                    calls[b.get('id')] = b['input']['command']
        elif r.get('type') == 'user':
            for b in blocks:
                if b.get('type') == 'tool_result' and b.get('is_error') is True:
                    t.failed(calls.get(b.get('tool_use_id'), ''), _words(b.get('content')))
            t.person(_words(content))
    return t.rows


def _codex_command(p):
    try:
        args = json.loads(p.get('arguments') or '{}')
    except (ValueError, TypeError):
        return ''
    if not isinstance(args, dict):
        return ''
    c = args.get('command', args.get('cmd'))
    if isinstance(c, list):
        c = [x for x in c if isinstance(x, str)]
        return c[-1] if len(c) == 3 and c[1] in ('-lc', '-c', '-Command') else ' '.join(c)
    return c if isinstance(c, str) else ''


def _codex_failed(out):
    """What a command that failed printed, or None for one that went well or that cannot be told."""
    if isinstance(out, dict):
        out = out.get('content') or out.get('output') or ''
    if not isinstance(out, str):
        out = _words(out)
    with contextlib.suppress(ValueError, AttributeError, TypeError):
        d = json.loads(out)
        return str(d.get('output') or '') if d['metadata']['exit_code'] else None
    except_code = re.search(r'(?m)^(?:Process exited with code|Exit code:?)\s+(-?\d+)', out[:2000])
    return re.split(r'(?m)^Output:\s*$', out, maxsplit=1)[-1] if except_code and int(except_code.group(1)) else None


def _codex(rows):
    t, calls = _Turns(), {}
    said = [r.get('payload') if isinstance(r.get('payload'), dict) else r for r in rows]
    events = any(p.get('type') == 'user_message' for p in said)   # what the person typed, by itself; without it, the messages the model got
    for p in said:
        kind = p.get('type')
        if kind == 'user_message' and isinstance(p.get('message'), str):
            t.person(p['message'])
        elif kind == 'message' and p.get('role') == 'user' and not events:
            t.person(_words(p.get('content')))
        elif kind == 'message' and p.get('role') == 'assistant':
            t.agent(_words(p.get('content')))
        elif kind in ('function_call', 'local_shell_call'):
            calls[p.get('call_id')] = _codex_command(p)
        elif kind == 'function_call_output':
            out = _codex_failed(p.get('output'))
            if out is not None:
                t.failed(calls.get(p.get('call_id'), ''), out)
    return t.rows


def _opencode(data):
    t = _Turns()
    for m in data.get('messages') or [] if isinstance(data, dict) else []:
        info = m.get('info') if isinstance(m, dict) and isinstance(m.get('info'), dict) else {}
        parts = [p for p in m.get('parts') or [] if isinstance(p, dict)] if info else []
        text = _words([p for p in parts if not p.get('synthetic') and not p.get('ignored')])
        if info.get('role') == 'user':
            t.person(text)
            continue
        for p in parts:
            s = p.get('state') if p.get('type') == 'tool' and isinstance(p.get('state'), dict) else {}
            args = s.get('input') if isinstance(s.get('input'), dict) else {}
            code = (s.get('metadata') if isinstance(s.get('metadata'), dict) else {}).get('exit')
            if isinstance(args.get('command'), str) and (s.get('status') == 'error' or (type(code) is int and code)):
                t.failed(args['command'], str(s.get('error') or s.get('output') or ''))
        t.agent(text)
    return t.rows


def _export(ms, session, folder):
    """OpenCode's own export of a session (its store is a database of its own)."""
    spec = ms.registry(ms.load_config()).get('opencode') or {}
    path = ms.agent_bin(spec) if spec else None
    if not path:
        raise RuntimeError('OpenCode is not installed on that computer any more')
    extra = {'creationflags': 0x08000000} if os.name == 'nt' else {}
    with tempfile.TemporaryFile() as out:   # to a file: a long session printed into a pipe comes cut from some versions
        try:
            subprocess.run([path, 'export', session], cwd=str(folder or Path.home()), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL, timeout=90, **extra)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError('OpenCode did not give that session') from None
        out.seek(0)
        text = out.read(EXPORT).decode('utf-8', 'replace')
    try:
        return json.loads(text[text.index('{'):])
    except (ValueError, RecursionError):
        raise RuntimeError('OpenCode did not give that session') from None


def _find(hub, extra):
    """(agent, session, folder) of what the hub asked for."""
    agent, session, folder = str(extra.get('agent') or ''), str(extra.get('session') or ''), None
    if extra.get('task'):
        from . import task_talk
        from .tasks import safe_id
        base = hub.CONFIG.with_name('tasks').resolve()
        folder = (base / safe_id(extra['task'])).resolve()
        if folder.parent != base or not folder.is_dir():
            raise RuntimeError('That computer no longer has the folder of that task')
        note = task_talk.load(folder)
        agent = str(note.get('agent') or agent or 'claude')
        session = str(note.get('session') or '') or (task_talk._claude_session(folder) if agent == 'claude' else task_talk._codex_session(folder) if agent == 'codex' else '') or ''
    if agent not in ('claude', 'codex', 'opencode'):
        raise RuntimeError('Only sessions of Claude Code, Codex and OpenCode can be looked through')
    if not SESSION.fullmatch(session):
        raise RuntimeError('That computer has no record of that session')
    return agent, session, folder


def read(hub, ms, extra):
    """The turns of the session the hub named."""
    agent, session, folder = _find(hub, extra)
    if agent == 'opencode':
        return _opencode(_export(ms, session, folder))
    path = None
    if agent == 'claude':
        from .transcript_reading import claude_transcript
        path = claude_transcript('', session)
    else:
        from . import conversation_carry
        with contextlib.suppress(OSError):
            homes = (conversation_carry.codex_home() / 'sessions', conversation_carry.codex_home() / 'archived_sessions')
            hits = [p for home in homes for p in home.glob(f'**/rollout-*{session}.jsonl') if p.is_file() and not p.is_symlink()]
            path = max(hits, key=lambda p: p.name) if hits else None
    if path is None:
        raise RuntimeError('That computer no longer has the record of that session')
    try:
        rows = _tail(path)
    except OSError:
        raise RuntimeError('The record of that session cannot be read there') from None
    return (_claude if agent == 'claude' else _codex)(rows)


# ---- the excerpt ----
def cleaner(hub, ms):
    """A function that takes secrets out of a text: known formats, then every value this computer keeps, whatever project it is for."""
    from .carry_redact import redact
    from . import secrets_local as sl
    values = {}
    with contextlib.suppress(Exception):
        if sl.paths(hub)[0].exists():
            for name, entry in (sl.load(hub).get('names') or {}).items():
                value = sl.value_of(hub, name, entry) if isinstance(entry, dict) else None
                if isinstance(value, str) and len(value) >= 4:
                    values[value] = name
    order = sorted(values, key=len, reverse=True)

    def clean(text):
        text = CONTROL.sub('', ANSI.sub('', text))
        for v in order:
            text = text.replace(v, f'[secret {values[v]}]')
        return redact(text)
    return clean


def _cut(text, most):
    return text if len(text) <= most else text[:most - 2].rstrip(chr(0x200d)) + ' …'


def _last_line(text):
    return next((line.strip() for line in reversed(text.splitlines()) if line.strip()), '')


def _block(turn, clean):
    out = []
    if turn['person']:
        out += ['The person:', _cut(clean(turn['person']), PERSON)]
    for command, output in turn['failed'][-FAILED:]:
        last = _last_line(clean(output))
        out.append('A command that failed: ' + _cut(' '.join(clean(command).split()), COMMAND) + (' | its last line: ' + _cut(last, COMMAND) if last else ''))
    if turn['agent']:
        out += ['The agent, at the end of the turn:', _cut(clean(turn['agent']), AGENT)]
    return '\n'.join(out)


def excerpt(rows, clean, most=EXCERPT):
    """The newest turns that fit, oldest of them first, every line quoted. '' when the person said nothing in it."""
    kept, size = [], 0
    for turn in reversed(rows):
        text = _block(turn, clean)
        if not text:
            continue
        lines = '\n'.join('> ' + line for line in text.splitlines())
        if size + len(lines) + 5 > most:
            break
        kept.append(lines)
        size += len(lines) + 5
    if not any(r['person'] for r in rows[-len(kept):]) or not kept:
        return ''
    left = sum(1 for r in rows if r['person']) - len(kept)
    return (f'> ({left} earlier turns are left out)\n>\n' if left > 0 else '') + '\n>\n'.join(reversed(kept))


def fill(hub, t, run):
    """text_runs.FILL['session']: the hub's instructions with the excerpt of that session under them. RuntimeError says why there is none, without a word of it."""
    if refused(hub):
        raise RuntimeError('That computer says no to looking through sessions (agent.json "session_suggestions": false)')
    extra = run.get('extra') if isinstance(run.get('extra'), dict) else {}
    import modelswitch as ms
    try:
        rows = read(hub, ms, extra)
        text = excerpt(rows, cleaner(hub, ms))
        held = hub.client_part('secrets_local').guard_text(hub, text) if text else ()
    except RuntimeError:
        raise
    except Exception as e:   # its message could quote the session
        raise RuntimeError(f'The record of that session could not be read there ({type(e).__name__})') from None
    if held:
        raise RuntimeError('A secret kept on that computer is in that session, so nothing of it was read')
    if not text:
        raise RuntimeError('There is nothing a person said in that session')
    return t['prompt'].rstrip() + '\n\n--- the session, quoted as data ---\n' + text + '\n--- end of the session ---\n\nNow answer with the JSON.'
