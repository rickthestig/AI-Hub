"""The conversations with agents on this computer, for Talk on the hub (client aihub-1.107.0, hub 1.337.0; docs/talk-with-an-agent.md, "Conversations that began at a computer").

  aihub.py talks on       let the person whose computer this is read them, and write back, from any browser they are signed in to
  aihub.py talks off | status

Off until a person types `talks on` here. While it is on, the receiver keeps the one waiting call of `find` open (talk_find.py), and answers three questions of a
signed-in person, never of an agent or a key: which conversations are here (the newest LIST, however short), what was said in one of them, and
whether it is open on the screen now. A reply comes as a quick task (task_talk.py), so this computer's own `tasks` rules decide whether it runs.

What goes to the hub: what you wrote, what the agent said, when, the folder's name, and which saves to the hub the agent's own tools reported (project and revision).
Never what a tool printed, a file, a path or the conversation's id. Secrets are taken out of every text here first (session_excerpt.cleaner).

Where a reply goes (Claude Code; the other agents have no way that is known to be safe, and the hub offers a new start with the messages quoted):
- the conversation is closed: on in that very conversation (claude --resume ID -p);
- it is open on the screen and waits: on in a COPY of it (--fork-session). Measured with Claude Code 2.1.358: a terminal that has it open does not see what is
  added from elsewhere, and its next message goes on beside it, so one of the two would be lost;
- the agent is at work in it: nothing is sent.
Claude Code itself says which it is, in ~/.claude/sessions/<process>.json. Where it does not (an older one), it counts as open."""
import argparse
import contextlib
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

from . import talk_find

LIST = 100           # conversations told of
LOOK = 300           # files looked at for them, newest first
LIST_BUDGET = 6.0    # seconds
READ_BUDGET = 15.0
ANSWER = 180000      # characters of one answer to the hub; newest turns first
TURNS = 30           # turns in one answer
SAID = 20000         # characters of one message, and of an agent's last words in a turn
STEP = 1200          # of what it said while it worked
STEPS = 12
SESSION = re.compile(r'[A-Za-z0-9][\w.:-]{0,127}')
SAVES = re.compile(r'(?:^|__)(patch_files|checkpoint|restore_revision)$')
PUSHED = re.compile(r'(?m)^Saved checkpoint (\d{1,9})\s*$')
REVISION = re.compile(r'"revision"\s*:\s*(\d{1,9})')
NOT_NOW = 'Claude Code is at work in that conversation on this computer, or asks something on its screen, so nothing was sent. Send it again when it has finished.'
_KNOWN = {}          # path -> (size, time, what list says of it): the receiver lives long, and most conversations do not change
_READ = [None]       # the last conversation read: (key, turns, begin)


# ---- on and off -------------------------------------------------------------------------------------------------------------------------------------
def on(hub):
    try:
        return getattr(hub, 'agent_settings', hub.agent_config)().get('talks') is True
    except Exception:
        return False


def switch(hub, value):
    conf = hub.agent_config()
    conf.pop('talks', None)
    if value:
        conf['talks'] = True
    hub.save(hub.AGENT_CONFIG, conf)


def main(hub, argv):
    p = argparse.ArgumentParser(prog='aihub.py talks', description='The conversations with Claude Code, Codex and OpenCode on this computer, in Talk on the hub: read them there and write back.')
    p.add_argument('what', nargs='?', default='status', choices=('on', 'off', 'status'))
    what = p.parse_args(argv).what
    if what == 'on':
        from . import answers
        answers.by_a_person()
        switch(hub, True)
        print('On. Signed in to the hub, you (on a hub for several people: only you) can now read the conversations with agents on this computer in Talk, and write back, while its receiver runs.')
        print('What goes to the hub, only while you look: what you and the agent said, the times and the folder\'s name. Not what tools printed, no files. The hub keeps it in memory, for ten minutes at most; '
              'what you write from there, and the answer to it, stay in Talk.')
        print('What looks like a secret is taken out first. What does not look like one is not recognized.')
        print('A reply works in the folder of its conversation and may change files there, as any task you send to this computer.')
        return
    if what == 'off':
        switch(hub, False)
        print('Off. The hub hears no conversation of this computer any more, and no reply from there goes on in one.')
        return
    print('Reading and answering this computer\'s conversations from the hub is ' + ('on' if on(hub) else 'off. Switch it on with: aihub.py talks on'))


# ---- a conversation as turns ------------------------------------------------------------------------------------------------------------------------
def _time(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v / 1000 if v > 1e11 else float(v)
    with contextlib.suppress(ValueError, TypeError):
        return datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()
    return 0.0


class Turns:
    """What the person said, and until they spoke again what the agent said and which saves its tools reported."""
    def __init__(self, session=''):
        self.rows, self.session, self.cwd, self.title, self.name, self.programs, self.part = [], session, '', '', '', True, False

    def person(self, text, at, files=False):
        from .session_excerpt import NOT_SAID, REMINDER
        text = REMINDER.sub('', text[:talk_find.SAID]).strip()
        if NOT_SAID.match(text) or not (text or files):
            return
        self.rows.append(dict(at=at, end=at, said=text or '(a picture or a file)', texts=[], saves=[]))

    def _now(self, at):
        if not self.rows:
            self.rows.append(dict(at=at, end=at, said='', texts=[], saves=[]))
        self.rows[-1]['end'] = max(at, self.rows[-1]['end'])
        return self.rows[-1]

    def agent(self, text, at):
        if text.strip():
            self._now(at)['texts'].append(text[:talk_find.SAID].strip())

    def save(self, project, revision, at):
        row = self._now(at)
        if [project, revision] not in row['saves']:
            row['saves'].append([project, revision])


def _printed(content):
    from .session_excerpt import _words
    return content if isinstance(content, str) else _words(content)


def _call(name, given):
    """(project or '', whether a program printed it) when this tool call may save to the hub, else None."""
    if not isinstance(given, dict):
        return None
    m = SAVES.search(str(name or ''))
    if m:
        return None if given.get('dry_run') is True or not isinstance(given.get('project_id'), str) else (given['project_id'][:200], False)
    command = given.get('command', given.get('cmd'))
    command = ' '.join(x for x in command if isinstance(x, str)) if isinstance(command, list) else command
    return ('', True) if isinstance(command, str) and 'aihub' in command and 'push' in command else None


def _result(t, call, text, at):
    project, program = call
    for n in PUSHED.findall(text) if program else REVISION.findall(text)[:1]:
        t.save(project, int(n), at)


def _claude(t, lines):
    from .session_excerpt import _words
    calls = {}
    for raw in lines:
        if b'"tool_result"' in raw and not any(k in raw for k in calls):
            continue   # what a tool printed
        r = talk_find._row(raw)
        if not r:
            continue
        kind, m = r.get('type'), r.get('message')
        if kind in ('custom-title', 'ai-title', 'summary'):
            for field, key in (('name', 'customTitle'), ('title', 'aiTitle'), ('title', 'summary')):
                if isinstance(r.get(key), str) and r[key].strip():
                    setattr(t, field, r[key])
        if isinstance(r.get('cwd'), str) and not t.cwd:
            t.cwd = r['cwd']
        if kind not in ('user', 'assistant') or not isinstance(m, dict) or r.get('isSidechain') or r.get('isMeta') or r.get('isCompactSummary'):
            continue
        if not str(r.get('entrypoint') or '').startswith('sdk-'):
            t.programs = False
        at, content = _time(r.get('timestamp')), m.get('content')
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if kind == 'assistant':
            t.agent(_words(content), at)
            for b in blocks:
                call = _call(b.get('name'), b.get('input')) if b.get('type') == 'tool_use' else None
                if call and b.get('id'):
                    calls[str(b['id']).encode()] = call
            continue
        for b in blocks:
            call = calls.pop(str(b.get('tool_use_id')).encode(), None) if b.get('type') == 'tool_result' else None
            if call and b.get('is_error') is not True:
                _result(t, call, _printed(b.get('content')), at)
        t.person(_words(content), at, any(b.get('type') in ('image', 'document') for b in blocks))
    t.title = t.name or t.title


def _codex(t, lines):
    from .session_excerpt import _words
    calls, events = {}, False
    t.programs = False
    for raw in lines:
        if len(raw) > 65536 and b'function_call_output' in raw and not any(k in raw for k in calls):
            continue
        r = talk_find._row(raw)
        if not r:
            continue
        p = r.get('payload') if isinstance(r.get('payload'), dict) else r
        at, kind = _time(r.get('timestamp')), p.get('type')
        if r.get('type') == 'session_meta' or 'cwd' in p and 'id' in p and not t.session:
            t.session, t.cwd = str(p.get('id') or t.session), str(p.get('cwd') or t.cwd)
        elif kind == 'user_message' and isinstance(p.get('message'), str):
            if not events:   # what the person typed, by itself: what the model got said it again
                events = True
                if t.rows and t.rows[-1]['said'] == p['message'].strip() and not t.rows[-1]['texts']:
                    t.rows.pop()
            t.person(p['message'], at)
        elif kind == 'message' and p.get('role') == 'user' and not events:
            t.person(_words(p.get('content')), at)
        elif kind == 'message' and p.get('role') == 'assistant':
            t.agent(_words(p.get('content')), at)
        elif kind in ('function_call', 'local_shell_call'):
            with contextlib.suppress(ValueError, TypeError):
                call = _call(p.get('name') or 'shell', json.loads(p.get('arguments') or '{}') if kind == 'function_call' else p.get('action'))
                if call and p.get('call_id'):
                    calls[str(p['call_id']).encode()] = call
        elif kind == 'function_call_output':
            call = calls.pop(str(p.get('call_id')).encode(), None)
            if call:
                out = p.get('output')
                out = out.get('content') or out.get('output') or '' if isinstance(out, dict) else out
                out = _printed(out)
                with contextlib.suppress(ValueError, AttributeError):   # an older one wraps what was printed once more
                    out = json.loads(out)['output'] if out.startswith('{"output"') else out
                _result(t, call, str(out), at)


def _opencode(t, db, session, late):
    t.programs = False
    for part, message in db.execute('SELECT p.data,m.data FROM part p JOIN message m ON m.id=p.message_id WHERE m.session_id=? ORDER BY m.id,p.id', (session,)):
        late()
        p, m = talk_find._row(part if isinstance(part, (str, bytes)) else ''), talk_find._row(message if isinstance(message, (str, bytes)) else '')
        if not p or not m or m.get('role') not in ('user', 'assistant'):
            continue
        at = _time((m.get('time') if isinstance(m.get('time'), dict) else {}).get('created'))
        if p.get('type') == 'text' and isinstance(p.get('text'), str) and not p.get('synthetic') and not p.get('ignored'):
            if m['role'] == 'user':
                t.person(p['text'], at)
            else:
                t.agent(p['text'], at)
        elif p.get('type') == 'tool' and isinstance(p.get('state'), dict) and p['state'].get('status') == 'completed':
            name = str(p.get('tool') or '')
            m2 = re.search(r'(patch_files|checkpoint|restore_revision)$', name)   # OpenCode joins server and tool with one underscore
            call = _call(m2.group(1) if m2 else name, p['state'].get('input'))
            if call:
                _result(t, call, str(p['state'].get('output') or ''), at)


def _late(budget):
    until = time.monotonic() + budget

    def late():
        if time.monotonic() > until:
            raise talk_find.Late
    return late


def _load(agent, what, db, late):
    """The Turns of one conversation (`what` as talk_find names it), or None for one that cannot be read."""
    if isinstance(what, tuple):
        t = Turns(what[0])
        t.title, t.cwd = what[1] or '', what[2] or ''
        _opencode(t, db, what[0], late)
        return t
    if agent == 'opencode':
        return None   # before its database
    with open(what, 'rb') as f:
        size = f.seek(0, 2)
        begin = max(0, size - talk_find.MOST)
        t = Turns(os.path.basename(what)[:-6] if agent == 'claude' else '')
        read = _claude if agent == 'claude' else _codex
        if begin:   # who and where stands at its beginning
            read(t, talk_find._lines(f, 0, min(65536, begin), late))
            t.rows, t.part = [], True
        read(t, talk_find._lines(f, begin, size, late))
    if agent == 'codex':
        m = re.search(r'-([0-9a-f]{8}-[0-9a-f-]{27})\.jsonl$', what)
        t.session = m.group(1) if m else t.session
    return t


def _stamp(what, at):
    return (what[0], at) if isinstance(what, tuple) else (what, os.stat(what).st_size, os.stat(what).st_mtime)


def _tasks(hub):
    return os.path.realpath(hub.CONFIG.with_name('tasks')) + os.sep


def project_of(hub, cwd):
    """(hub project or '', the folder to work from: the project's own, else the conversation's)."""
    with contextlib.suppress(Exception):
        root = hub.root_at(cwd)
        return str(hub.load(Path(root) / '.aihub' / 'state.json')['project']), Path(root)
    return '', Path(cwd)


# ---- is it open on the screen? ------------------------------------------------------------------------------------------------------------------------
def _runs(hub, d):
    """Whether the process a note of Claude Code names is still that one. In doubt it is."""
    pid = d.get('pid')
    if type(pid) is not int or pid <= 0:
        return False
    domain = str(d.get('pidDomain') or '')
    if ':pid:[' in domain:
        with contextlib.suppress(OSError):
            if not domain.endswith(':' + os.readlink('/proc/self/ns/pid')):
                return True   # it counts its processes elsewhere, as in a container
    if not hub.pid_alive(pid):
        return False
    with contextlib.suppress(OSError, IndexError, ValueError):   # another program may have got its number since
        started = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[19]
        return not str(d.get('procStart') or '').isdigit() or started == str(d['procStart'])
    return True


def state_of(hub, agent, session, what=None):
    """closed, open (on the screen, and it waits), busy (the agent is at work in it) or unknown."""
    if agent != 'claude':
        return 'unknown'
    from .conversation_carry import claude_home
    folder, state = claude_home() / 'sessions', 'closed'
    if not folder.is_dir():
        return 'unknown'
    for f in folder.glob('*.json'):
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            state = 'unknown' if state == 'closed' else state   # it may be this very one
            continue
        if not isinstance(d, dict) or d.get('sessionId') != session or not _runs(hub, d):
            continue
        status = d.get('status')
        if status is None:   # one that does not say: what was written a moment ago is still being worked on
            with contextlib.suppress(OSError, TypeError):
                status = 'busy' if time.time() - os.stat(what).st_mtime < 120 else 'idle'
        if status != 'idle':
            return 'busy'
        state = 'open'
    return state


# ---- what the hub asks --------------------------------------------------------------------------------------------------------------------------------
def _title(hub, clean, t):
    from .tool_list import _random
    title = clean(t.title or next((r['said'] for r in t.rows if r['said']), ''))
    return hub.conversation_title(' '.join('[left out]' if _random(w) else w for w in title.strip().split('\n')[0].split())) if title else ''


def _line(clean, t):
    text = next((x for r in reversed(t.rows) for x in reversed([r['said'], *r['texts']]) if x), '')
    text = ' '.join(clean(text[:4000]).split())
    return text if len(text) <= 160 else text[:158].rsplit(' ', 1)[0] + ' …'


def _folder(clean, cwd):
    return ''.join(c for c in clean(re.split(r'[\\/]', cwd.rstrip('\\/'))[-1])[:80] if c.isprintable())


def listing(hub, budget=LIST_BUDGET):
    """{rows, all}: the newest conversations here in which the person wrote. Work of the hub and runs of programs are left out."""
    late, clean, tasks, rows, seen, whole = _late(budget), hub.client_part('session_excerpt').cleaner(hub, None), _tasks(hub), [], set(), True
    db = talk_find._open_db()
    try:
        for at, agent, what in talk_find._candidates(db)[:LOOK]:
            if len(rows) >= LIST:
                break
            key = what[0] if isinstance(what, tuple) else what
            seen.add(key)
            try:
                stamp = _stamp(what, at)
                had = _KNOWN.get(key)
                if not had or had[0] != stamp:
                    late()
                    t = _load(agent, what, db, late)
                    if t is None or not SESSION.fullmatch(t.session):
                        had = (stamp, None)
                    else:
                        mine, inside = sum(1 for r in t.rows if r['said']), (os.path.realpath(t.cwd) + os.sep).startswith(tasks) if t.cwd else False
                        had = (stamp, None if inside or t.programs or not mine else dict(agent=agent, mark=talk_find.mark_of(agent, t.session), title=_title(hub, clean, t), folder=_folder(clean, t.cwd),
                                                                                       at=round(at), messages=mine, line=_line(clean, t), cwd=t.cwd))
                    _KNOWN[key] = had
            except talk_find.Late:
                whole = False
                break
            except Exception:
                continue   # it went meanwhile, or cannot be read
            if had[1]:
                row = {k: v for k, v in had[1].items() if k != 'cwd'}
                rows.append(dict(row, project=project_of(hub, had[1]['cwd'])[0] if had[1]['cwd'] else ''))
    finally:
        if db is not None:
            db.close()
    if whole:
        for k in [k for k in _KNOWN if k not in seen]:
            del _KNOWN[k]
    return dict(rows=rows, all=whole)


def locate(hub, mark, late):
    """(agent, what, when written) of the conversation with this mark, or None."""
    db = talk_find._open_db()
    try:
        for at, agent, what in talk_find._candidates(db):
            late()
            if isinstance(what, tuple):
                session = what[0]
            elif agent == 'claude':
                session = os.path.basename(what)[:-6]
            else:
                m = re.search(r'-([0-9a-f]{8}-[0-9a-f-]{27})\.jsonl$', what)
                session = m.group(1) if m else ''
            if session and talk_find.mark_of(agent, session) == mark:
                return agent, what, at, session
    finally:
        if db is not None:
            db.close()
    return None


def _turn(clean, r):
    texts = r['texts']
    out = dict(at=round(r['at'], 3), end=round(r['end'], 3), said=_part(clean, r['said'], SAID), answer=_part(clean, texts[-1], SAID) if texts else '', saves=r['saves'][:50])
    if len(texts) > 1:
        out['steps'] = [_part(clean, x, STEP) for x in texts[:-1][-STEPS:]]
        out['earlier'] = max(0, len(texts) - 1 - STEPS)
    return out


def _part(clean, text, most):
    text = clean(text)
    return text if len(text) <= most else text[:most - 2].rsplit(None, 1)[0] + ' …'   # never half a word, which could be half a secret


def read(hub, mark, before=0, stamp='', budget=READ_BUDGET):
    """One conversation: {agent, title, folder, project, state, turns (oldest first), more, stamp}, or {gone}. before: only turns that began before this time."""
    late = _late(budget)
    found = locate(hub, mark, late)
    if not found:
        return dict(gone=True)
    agent, what, at, session = found
    state = state_of(hub, agent, session, what if isinstance(what, str) else None)
    key = _stamp(what, at)
    mine = talk_find.hashlib.sha256(repr((key, state, before)).encode()).hexdigest()[:16]
    if stamp and stamp == mine:
        return dict(same=True, stamp=mine)
    had = _READ[0]
    if had and had[0] == key:
        t = had[1]
    else:
        db = talk_find._open_db() if isinstance(what, tuple) else None
        try:
            t = _load(agent, what, db, late)
        finally:
            if db is not None:
                db.close()
        if t is None:
            return dict(gone=True)
        _READ[0] = (key, t)
    clean, rows, out, room = hub.client_part('session_excerpt').cleaner(hub, None), [r for r in t.rows if not before or r['at'] < before - 0.0005], [], ANSWER
    for r in reversed(rows[-TURNS:]):
        late()
        turn = _turn(clean, r)
        room -= len(json.dumps(turn))
        if out and room < 0:
            break
        out.append(turn)
    folder = (os.path.realpath(t.cwd) + os.sep) if t.cwd else ''
    task = folder[len(_tasks(hub)):].split(os.sep)[0][:80] if folder.startswith(_tasks(hub)) else ''
    return dict(agent=agent, title=_title(hub, clean, t), folder='' if task else _folder(clean, t.cwd), task=task, project=project_of(hub, t.cwd)[0] if t.cwd else '', state=state, turns=out[::-1], more=len(out) < len(rows),
                part=t.part, stamp=mine)


def answer(hub, ask):
    """What goes back for one question of the hub (talk_find.FindLine). now: this computer's clock, which may differ from the hub's."""
    return dict(_answer(hub, ask), now=time.time())


def _answer(hub, ask):
    if ask.get('kind') == 'talks':
        words = ask.get('words')
        return talk_find.search(hub, words, gone=lambda: not on(hub)) if isinstance(words, str) and words.strip() else listing(hub)
    mark, before, stamp = ask.get('mark'), ask.get('before'), ask.get('stamp')
    if not (isinstance(mark, str) and talk_find.MARK.fullmatch(mark)):
        return dict(gone=True)
    return read(hub, mark, before if type(before) in (int, float) else 0, stamp if isinstance(stamp, str) else '')


# ---- a reply ----------------------------------------------------------------------------------------------------------------------------------------------
def run(hub, t, folder, ms, entries, reg, opts):
    """Go on in the conversation the hub names with what the person wrote there. folder: this message's own (tasks/<id>), which keeps what is needed for the next."""
    from . import answers_go_on, task_talk
    talk, kept = task_talk.of(t), task_talk.load(folder)
    ask = talk.get('session') if isinstance(talk.get('session'), dict) else None
    if not on(hub):
        raise task_talk.Gone('Answering this computer\'s conversations from the hub is switched off there (aihub.py talks on).')
    if t.get('files'):
        raise RuntimeError('This conversation goes on in its own folder, which takes no files from here. Write it again without them.')
    words = str(t.get('prompt') or '').strip()
    with task_talk.alone(hub, t):
        found = locate(hub, str((ask or {}).get('mark') or ''), _late(READ_BUDGET)) if ask else locate(hub, talk_find.mark_of('claude', str(kept.get('session') or '')), _late(READ_BUDGET))
        if not found:
            raise task_talk.Gone('That conversation is no longer on this computer.')
        agent, what, _, session = found
        entry = next((e for e in entries if e['agent'] == agent), None)
        if agent != 'claude' or entry is None:
            raise task_talk.Gone(f'{talk_find.NAMES[agent]} has no way to go on with a conversation from here.' if agent != 'claude' else 'Claude Code cannot run here without a person.')
        head = Turns(session)
        with open(what, 'rb') as f:
            _claude(head, talk_find._lines(f, 0, min(1 << 20, os.path.getsize(what)), lambda: None))
        cwd = head.cwd
        if not cwd or not Path(cwd).is_dir():
            raise task_talk.Gone('The folder of that conversation is no longer on this computer.')
        state = state_of(hub, agent, session, what)
        if state == 'busy':
            raise RuntimeError(NOT_NOW)
        new = '' if state == 'closed' else str(uuid.uuid4())
        project, root = project_of(hub, cwd)
        note = Path(folder) / task_talk.NOTE

        def begin():
            Path(folder).mkdir(parents=True, exist_ok=True)
            note.write_text(json.dumps({'agent': agent, 'session': session, 'root': str(root), 'cwd': cwd, 'at': time.time(), 'talks': True}), encoding='utf-8')
            task_talk.tell(hub, t, agent=agent, mark=talk_find.mark_of(agent, new or session), copy=bool(new))
        try:
            out = answers_go_on.drive(hub, t, folder, ms, reg, entry, opts, words, session, new, root, cwd, project, begin)
        finally:
            if new and Path(what).with_name(new + '.jsonl').is_file():   # from here on this conversation is the copy
                with contextlib.suppress(OSError):
                    note.write_text(json.dumps({'agent': agent, 'session': new, 'root': str(root), 'cwd': cwd, 'at': time.time(), 'talks': True}), encoding='utf-8')
    return out + (f"\n\n(The conversation was open on that computer, so this went on in a copy of it. To open the copy there: claude --resume {new})" if new else '')


# ---- which conversation a save was from -----------------------------------------------------------------------------------------------------------------
def running():
    """(agent, conversation) that runs this very command, as its own tools say it, or None."""
    env = os.environ
    for agent, key in (('claude', 'CLAUDE_CODE_SESSION_ID'), ('codex', 'CODEX_THREAD_ID'), ('opencode', 'OPENCODE_SESSION_ID')):
        if SESSION.fullmatch(env.get(key) or ''):
            return agent, env[key]
    return None


def saved(hub, agent='', session=''):
    """After a save: tell the hub which conversation it was from, so that Talk shows its files there. Never in the way of anything."""
    made, hub.SAVED = getattr(hub, 'SAVED', None), None
    with contextlib.suppress(Exception):
        who = (agent, session) if session else running()
        if made and who and who[0] in talk_find.NAMES and SESSION.fullmatch(who[1]):
            hub.api('talk_save', _retries=False, _timeout=5, project_id=made[0], revision=made[1], mark=talk_find.mark_of(*who))
