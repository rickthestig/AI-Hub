"""Answering this computer's agents from a browser (client aihub-1.96.0, hub 1.251.0; docs/answer-an-agent.md, hubstore/agent_asks.py on the hub).

Off until this computer's owner runs `aihub.py answers on` here. Then, when an agent asks for something (may it run this command, which of these
choices, is this plan right), the question also goes to the hub, where its person can answer it from any browser they are signed in to. The
question stays on this computer's screen all the while, and whoever answers first counts.

Claude Code: a PermissionRequest hook (`aihub.py hook claude-ask`). Measured with 2.1.356: the dialog stays on screen while the hook waits, an empty
answer leaves it there, a hook overtaken by a Yes at the keyboard is not stopped and its late answer is ignored, and a No there stops it (SIGTERM,
and no other hook fires). So the waiter below leaves by itself: when it is stopped, when a hook of that session says it went on, when the
conversation's own record shows a result for that very call, when the agent is gone, when this is switched off, and after four hours. It gives nothing on any doubt or fault: then the dialog decides.
After a Yes at the keyboard nothing says so until the command has ended, however long that takes, so a No from the hub can come too late without
anybody seeing it. Its note therefore stays (denied, below) until that call is known not to have run; when it did run, the hub is told.
OpenCode: the plugin (opencode-plugin.js) runs `aihub.py hook opencode-ask` and gives the answer to OpenCode itself. Codex: not supported.

What must hold: a command is allowed only when the hub's answer names this question and the fingerprint worked out here from what the agent really
asked; only once, never a rule and never another mode; and never when not all of it could be shown."""
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import sys
import time
from pathlib import Path

from .carry_redact import MARK, redact

AGENTS = ('claude', 'opencode')
NAMES = {'claude': 'Claude Code', 'opencode': 'OpenCode', 'codex': 'Codex'}
BODY = 20000                   # characters shown at most; longer is cut, and then nothing can be allowed from afar
LIMIT = 4 * 3600 - 60          # seconds a waiter stays (the hook's own timeout is 4 hours)
BLIND = 30 * 60                # the same where nothing here can tell that the agent is gone (Windows, and it did not say which process it is)
QUICK, QUICK_FOR, SLOW = 3, 300, 10   # seconds between looks: for the first five minutes, and after
LOCAL = 0.5                    # seconds between looks at this computer itself
AWAY = 900                     # seconds the hub may be out of reach before the waiter gives up
TAIL = 4 * 1024 * 1024         # bytes of the conversation's record read at the start
SESSION = re.compile(r'[\w.:-]{1,128}')
SECRET_KEY = re.compile(r'(?i)(?:passw|passphrase|secret|api[_-]?key|access[_-]?key|private[_-]?key|credential|authorization)|(?:^|[_-])token$')
HALF = re.compile('[' + chr(0) + chr(0xD800) + '-' + chr(0xDFFF) + ']')


# ---- the switch: agent.json "answers", on this computer only ----

def settings(hub):
    """{'for': [agents], 'text': bool}. Anything unreadable is off."""
    try:
        got = hub.agent_config().get('answers')
    except (RuntimeError, OSError, ValueError, AttributeError):
        got = None
    got = got if isinstance(got, dict) else {}
    agents = got.get('for') if isinstance(got.get('for'), list) else []
    return {'for': [a for a in AGENTS if a in agents], 'text': got.get('text') is not False}


def reported(hub):
    """For device_info: the agents whose questions this computer sends, as the hub's page says it."""
    return ','.join(settings(hub)['for'])


# ---- one question, as it is shown ----

def clean(v, key='', depth=0):
    """A value with secret-looking parts blanked, as the hub does it again (hubstore/agent_asks.py _ak_clean): the two must stay the same."""
    if isinstance(v, str):
        return MARK if v and key and SECRET_KEY.search(key) else redact(HALF.sub(chr(0xFFFD), v))
    if depth > 8:
        return redact(json.dumps(v, ensure_ascii=False))
    if isinstance(v, list):
        return [clean(x, key, depth + 1) for x in v]
    if isinstance(v, dict):
        return {HALF.sub(chr(0xFFFD), str(k)): clean(x, str(k), depth + 1) for k, x in v.items()}
    return v


def fit(v, room):
    """The value with its texts cut so that together they hold `room` characters at most (the order they come in)."""
    left = [room]

    def go(x):
        if isinstance(x, str):
            n = left[0]
            left[0] -= min(len(x), n)
            return x if len(x) <= n else x[:n] + ' [cut here]'
        if isinstance(x, list):
            return [go(y) for y in x[:500]]
        if isinstance(x, dict):
            return {k[:200]: go(y) for k, y in list(x.items())[:200]}
        return x
    return go(v)


def fingerprint(ask_id, kind, agent, tool, what):
    """As the hub works it out (hubstore/agent_asks.py ak_fp)."""
    text = json.dumps([ask_id, kind, agent, tool, what], sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    return hashlib.sha256(text.encode()).hexdigest()


def prepare(what, whole=True, hid=''):
    """(what is sent, whether it is all of it, why not)."""
    shown = clean(what)
    if shown != what:
        whole, hid = False, hid or 'secret'
    if len(json.dumps(shown, ensure_ascii=False)) > BODY:
        shown, whole, hid = fit(shown, BODY * 3 // 4), False, 'long'
        if len(json.dumps(shown, ensure_ascii=False)) > BODY * 2:
            shown = {'text': json.dumps(shown, ensure_ascii=False)[:BODY]}
    return shown, whole, hid


# ---- the notes hooks and waiters share: .aihub/asks/ in the project's folder, never uploaded ----

def folder(root):
    return Path(root) / '.aihub' / 'asks'


def call_key(tool, given):
    """The same for a question and for the tool call it is about."""
    if tool in ('AskUserQuestion', 'ExitPlanMode'):
        return tool   # their input comes back with the answers in it, or empty
    return hashlib.sha256(json.dumps([tool, given], sort_keys=True).encode('utf-8', 'surrogatepass')).hexdigest()


def notes(root):
    out = []
    with contextlib.suppress(OSError):
        for p in folder(root).glob('*.json'):
            try:
                d = json.loads(p.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                d = None
            if isinstance(d, dict):
                out.append((p, d))
    return out


def went_on(hub, root, session, tool=None, given=None, call=''):
    """A hook of this session says that it went on: its questions no longer wait. With a tool: only the one about that very call (call: its id, where
    the agent says it). Quick, and never in the way of the hook."""
    if not session or not folder(root).is_dir():
        return
    key = call_key(tool, given) if tool is not None else None
    for path, d in notes(root):
        if d.get('session') != session or (key is not None and d.get('key') != key):
            continue
        if key is not None and d.get('denied') and call and d.get('calls') and call not in d['calls']:
            continue   # the same command again, allowed since: not the one that got the no
        ran = d.get('denied') and (True if key is not None else ran_anyway(d))
        if d.get('denied') and ran is None:
            continue   # it has not ended yet
        with contextlib.suppress(OSError):
            path.unlink()
        if d.get('kind') == 'turn' and d.get('id'):   # nobody waits for that one: tell the hub here
            _close(hub, d['id'], 'here')
        elif ran:   # it got a no from the hub, and ran
            _close(hub, d['denied'], 'ran')


REFUSED = "The user doesn't want to"   # how Claude Code's record of a call begins that got a No at the keyboard


def denied(hub, root, note, mine, ask_id, seen):
    """A no went to the agent. Whether it still came in time shows only later: keep word of the call (went_on)."""
    with contextlib.suppress(OSError):
        hub.save(note, dict({k: mine[k] for k in ('agent', 'session', 'kind', 'key', 'at')}, denied=ask_id, tracked=True, calls=sorted(seen.open), record=str(seen.path or '')))


def ran_anyway(d):
    """At the end of the turn: whether a call that got a no has a result that is neither that no nor one from the keyboard; None while it has none.
    A command that failed is told by no hook of ours, so the conversation's own record is asked."""
    calls = d.get('calls')
    if not d.get('record') or not isinstance(calls, list) or not calls:
        return False
    try:
        with open(d['record'], 'rb') as f:
            f.seek(max(0, f.seek(0, os.SEEK_END) - TAIL))
            lines = f.read().split(b'\n')
    except OSError:
        return False
    for line in reversed(lines):
        if b'tool_result' not in line:
            continue
        try:
            blocks = json.loads(line.decode('utf-8', 'replace'))['message']['content']
        except (ValueError, KeyError, TypeError):
            continue
        for b in blocks if isinstance(blocks, list) else []:
            if isinstance(b, dict) and b.get('type') == 'tool_result' and b.get('tool_use_id') in calls:
                c = b.get('content')
                words = c if isinstance(c, str) else ' '.join(str(x.get('text') or '') for x in c or [] if isinstance(x, dict))
                return not (words.startswith(REFUSED) or NOT_ALLOWED in words[:400] or NOT_YES in words[:400])
    return None


# ---- whether the agent still waits ----

class Record:
    """The conversation's own record (Claude Code's transcript): the call a question is about, and whether it has a result."""

    def __init__(self, path, tool, given):
        self.path, self.tool, self.given = Path(path) if path else None, tool, given
        self.at, self.rest, self.open, self.found = None, b'', set(), False

    def _same(self, block):
        return block.get('name') == self.tool and (self.tool == 'ExitPlanMode' or block.get('input') == self.given)

    def answered(self):
        """True once the call has its result. A record that cannot be read or does not show the call says nothing."""
        if self.path is None:
            return False
        first = self.at is None
        try:
            size = self.path.stat().st_size
            if not first and size == self.at:
                return False
            with open(self.path, 'rb') as f:
                start = max(0, size - TAIL) if first else self.at
                f.seek(start)
                data = self.rest + f.read(64 * 1024 * 1024)
                self.at = f.tell()
        except OSError:
            return False
        lines = data.split(b'\n')
        self.rest = lines.pop()
        seen = False
        for line in lines:
            if b'tool_use' not in line and b'tool_result' not in line:
                continue
            try:
                blocks = json.loads(line.decode('utf-8', 'replace'))['message']['content']
            except (ValueError, KeyError, TypeError):
                continue
            for b in blocks if isinstance(blocks, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get('type') == 'tool_use' and self._same(b) and isinstance(b.get('id'), str):
                    self.open.add(b['id'])
                    seen = True
                elif b.get('type') == 'tool_result':
                    self.open.discard(b.get('tool_use_id'))
        self.found = bool(self.open) if first else self.found or seen   # at the start an older call just like it, with its result, is not this one
        return self.found and not self.open


class Parent:
    """The agent that asked: gone when its process ends, or when nobody reads what this program prints any more."""

    def __init__(self, hub, pid=None):
        self.hub, self.ppid = hub, os.getppid()
        given = pid if pid is not None else os.environ.get('CLAUDE_PID', '')
        self.pid = int(given) if str(given).isdigit() and int(given) > 1 else 0
        self.start = hub.process_start(self.pid) if self.pid else ''
        self.blind = os.name == 'nt' and not self.pid   # there is nothing here to see it end by

    def left(self):
        """'gone' when the agent ended, 'here' when it still runs but listens to this program no more (answered at the keyboard), else ''."""
        if not self._alone():
            return ''
        return 'here' if self.pid and not self._ended() else 'gone'

    def _ended(self):
        return bool(self.pid) and (not self.hub.pid_alive(self.pid) or bool(self.start and self.hub.process_start(self.pid) != self.start))

    def _alone(self):
        if (os.name != 'nt' and os.getppid() != self.ppid) or self._ended():
            return True
        if os.name != 'nt':
            with contextlib.suppress(OSError, ValueError, AttributeError):
                import select
                p = select.poll()
                p.register(sys.stdout.fileno(), 0)
                return any(ev & (select.POLLERR | select.POLLHUP) for _fd, ev in p.poll(0))
        return False


# ---- waiting ----

class Stopped(BaseException):
    """The agent told this program to end: the question was answered at the keyboard, or the agent ends."""


def _stopped(_signal, _frame):
    raise Stopped


@contextlib.contextmanager
def stoppable():
    """While a question waits, a request to end closes it first (only the main thread can take one)."""
    old = {}
    for name in ('SIGTERM', 'SIGHUP', 'SIGINT'):
        with contextlib.suppress(AttributeError, ValueError, OSError):
            number = getattr(signal, name)
            old[number] = signal.signal(number, _stopped)
    try:
        yield
    finally:
        for number, was in old.items():
            with contextlib.suppress(ValueError, OSError, TypeError):
                signal.signal(number, was)


def ask(hub, root, agent, session, kind, tool, given, what, whole=True, hid='', record='', pid=None, ref=''):
    """Send one question to the hub and wait for its answer: {how, choices, words}, or None when the answer came here, or none did."""
    conf = settings(hub)
    if agent not in conf['for'] or os.environ.get('AIHUB_UNATTENDED') or not SESSION.fullmatch(session or ''):
        return None
    shown, whole, hid = prepare(what, whole, hid)
    parent, seen, began = Parent(hub, pid), Record(record, tool, given), time.monotonic()
    for path, d in notes(root):   # an earlier question of this session that nothing else shows as still open: this one took its place
        if d.get('denied'):   # asked again, so the call that got the no is over; and none is kept longer than a question waits
            left = (d.get('session') == session and d.get('key') == call_key(tool, given)) or time.time() - float(d.get('at') or 0) > LIMIT
            if left:
                with contextlib.suppress(OSError):
                    path.unlink()
            continue
        left = isinstance(d.get('pid'), int) and not hub.pid_alive(d['pid'])   # its waiter was killed before it could tidy up
        if left or (d.get('session') == session and not d.get('tracked') and not ref):
            with contextlib.suppress(OSError):
                path.unlink()
    note = folder(root) / f"{re.sub(r'[^A-Za-z0-9_-]', '_', session)[:80]}.{secrets.token_hex(6)}.json"
    mine = {'agent': agent, 'session': session, 'kind': kind, 'key': call_key(tool, given), 'ref': ref, 'pid': os.getpid(), 'at': time.time()}
    hub.save(note, mine)   # before the hub hears of it, so that an answer given here at once is seen
    ask_id, got = '', None
    try:
        with stoppable():
            with contextlib.suppress(OSError, ValueError, KeyError):
                project = hub.load(Path(root) / '.aihub' / 'state.json')['project']
            r = hub.api('agent_ask_open', _retries=False, _timeout=15, agent=agent, kind=kind, tool=tool, what=shown, session=session, project_id=project,
                        folder=Path(root).name, whole=whole, hid=hid, quiet=not conf['text'])
            ask_id, fp = r['id'], fingerprint(r['id'], kind, agent, tool, shown)
            same = r.get('fp') == fp
            sure = same and whole and r.get('whole') is True   # else: a no may still come, never a yes
            hub.report_status(root, agent, 'asking', session)
            got = _wait(hub, agent, kind, note, mine, ask_id, r.get('fp'), same, sure, parent, seen, began)
            return got
    except Stopped:   # little time is left: tell the hub, nothing else
        if ask_id:
            _close(hub, ask_id, parent.left() or 'here')
        return None
    except Exception as e:   # an older hub, no connection, a refusal: the dialog on screen decides
        if ask_id:
            _close(hub, ask_id, 'gone')
        hub.log('AI Hub: this question is answered on the computer (' + str(e)[:200] + ')')
        return None
    finally:
        if got and got['how'] == 'deny' and agent == 'claude':   # OpenCode says itself when a question was answered there
            denied(hub, root, note, mine, ask_id, seen)
        else:
            with contextlib.suppress(OSError):
                note.unlink()


def _close(hub, ask_id, why):
    with contextlib.suppress(Exception):
        hub.api('agent_ask_close', _retries=False, _timeout=3, id=ask_id, why=why)


def _wait(hub, agent, kind, note, mine, ask_id, fp, same, sure, parent, seen, began):
    look_at, heard, limit = 0.0, time.monotonic(), min(BLIND, LIMIT) if parent.blind else LIMIT
    while True:
        now = time.monotonic()
        why = ('here' if not note.exists() or seen.answered() else parent.left() or ('time' if now - began > limit
               else 'off' if agent not in settings(hub)['for'] else ''))
        if why:
            _close(hub, ask_id, why)
            return None
        if seen.found and not mine.get('tracked'):
            mine['tracked'] = True
            with contextlib.suppress(OSError):
                if note.exists():
                    hub.save(note, mine)
        if now >= look_at:
            look_at = now + (QUICK if now - began < QUICK_FOR else SLOW)
            try:
                r = hub.api('agent_ask_look', _retries=False, _timeout=10, id=ask_id)
                heard = time.monotonic()
            except RuntimeError as e:
                if 'No such question' in str(e) or time.monotonic() - heard > AWAY:
                    return None
                r = {'state': 'open', 'fp': fp}   # the hub restarts, or the line is gone for a moment
            if r.get('state') != 'open':
                got = r.get('answer')
                if r.get('state') != 'answered':
                    return None
                if not note.exists():   # answered here while this one came: the hub handed it out, so it must hear that it does not count
                    _close(hub, ask_id, 'here')
                    return None
                if not fits(kind, same, sure, got) or r.get('fp') != fp:
                    _close(hub, ask_id, 'left')
                    return None
                return dict(got, id=ask_id)
        time.sleep(LOCAL)


def fits(kind, same, sure, got):
    """Whether an answer is one this question can have. same: what the hub showed is what was asked; sure: and all of it."""
    if not isinstance(got, dict):
        return False
    how = got.get('how')
    if how == 'allow':
        return sure and kind in ('permission', 'plan')
    if how == 'deny':
        return kind in ('permission', 'plan') and isinstance(got.get('words', ''), str)
    return same and how == 'answer' and kind == 'choice' and isinstance(got.get('choices'), list)


NOT_ALLOWED, NOT_YES = 'The person did not allow this', 'The person read this plan and said not yet'


def said(kind, words):
    """What the agent reads when its person said no."""
    words = (words or '').strip()
    lead = NOT_YES if kind == 'plan' else NOT_ALLOWED
    return lead + (', and wrote: ' + words if words else '.')


def labels(questions, choices):
    """The chosen labels of each question, [[...]], with the person's own words last; None when they do not fit the questions."""
    out = []
    if len(choices) != len(questions):
        return None
    for q, a in zip(questions, choices):
        opts = [o for o in q.get('options') or [] if isinstance(o, dict)]   # those the hub shows, by its numbers
        pick, own = (a.get('pick') or [], a.get('own') or '') if isinstance(a, dict) else ([], '')
        if not all(isinstance(x, int) and 0 <= x < len(opts) for x in pick) or not isinstance(own, str) or not (pick or own.strip()):
            return None
        out.append([str(opts[x].get('label') or '') for x in pick] + ([own.strip()] if own.strip() else []))
    return out


# ---- Claude Code ----

def claude(hub, payload):
    """`aihub.py hook claude-ask`: the PermissionRequest hook. Prints Claude Code's decision, or nothing."""
    try:
        root = hub.root_at(payload.get('cwd') or None)
    except RuntimeError:
        return
    if hub.agent_of(payload, 'claude') != 'claude':   # the Agent Kit's hooks speak for Codex too
        return
    tool, given = payload.get('tool_name'), payload.get('tool_input')
    if not isinstance(tool, str) or not tool or not isinstance(given, dict) or not given:
        return
    kind, what, whole = 'permission', dict(given), True
    if tool == 'AskUserQuestion':
        kind, qs = 'choice', given.get('questions')
        if not isinstance(qs, list) or not all(isinstance(q, dict) and isinstance(q.get('question'), str) for q in qs):
            return
        what = {'questions': qs}
    elif tool == 'ExitPlanMode':
        if not str(given.get('plan') or '').strip():
            return
        kind, what = 'plan', {k: given[k] for k in ('plan', 'allowedPrompts') if given.get(k)}
        whole = not set(given) - {'plan', 'allowedPrompts', 'planFilePath'}   # something this client does not know: it cannot say it was shown
    else:
        with contextlib.suppress(OSError, ValueError):
            inside = Path(payload.get('cwd') or root).resolve().relative_to(Path(root).resolve()).as_posix()
            if inside != '.':
                whole = 'runs in the folder' not in what   # the tool's own word for something else: one of the two would not be seen
                what.setdefault('runs in the folder', inside)
    got = ask(hub, root, 'claude', str(payload.get('session_id') or ''), kind, tool, given, what, whole=whole, hid='' if whole else 'part', record=str(payload.get('transcript_path') or ''))
    out = decision(kind, given, got)
    if not out:
        if got:
            _close(hub, got['id'], 'left')   # it does not fit what was asked: the dialog decides, and the hub says so
        return
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': out}}), flush=True)
    _close(hub, got['id'], 'done')
    hub.report_status(root, 'claude', 'working', str(payload.get('session_id') or ''))


def decision(kind, given, got):
    """Claude Code's decision for an answer: once, with no rule and no change of mode; None when there is none."""
    how = (got or {}).get('how')
    if how == 'deny':
        return {'behavior': 'deny', 'message': said(kind, got.get('words'))}
    if how == 'allow' and kind == 'permission':
        return {'behavior': 'allow'}   # the input stays as the agent sent it
    if how == 'allow' and kind == 'plan':   # it takes a plan only with its input given back; what it would do without asking is not granted
        return {'behavior': 'allow', 'updatedInput': {k: v for k, v in given.items() if k != 'allowedPrompts'}}
    if how == 'answer' and kind == 'choice':
        qs = given['questions']
        got = labels(qs, got['choices'])
        if got:
            return {'behavior': 'allow', 'updatedInput': dict(given, answers={q['question']: ', '.join(x) for q, x in zip(qs, got)})}
    return None


# ---- a turn that ended with a question ----

_ENDS = '?' + chr(0xFF1F) + chr(0x61F)


def last_question(text):
    """The question a final answer ends with, or ''."""
    lines = [x.strip() for x in str(text or '').strip().splitlines() if x.strip()]
    if not lines:
        return ''
    line = lines[-1].rstrip('*_`"\')' + chr(0x201D) + chr(0x2019) + ' ')
    if not line or line[-1] not in _ENDS:
        return ''
    parts = [x for x in re.split(r'(?<=[.!' + _ENDS + r'])\s+', line) if x]
    return parts[-1].lstrip('-*#>_ ')[:600]


def turn_ended(hub, root, agent, session, text, cwd=''):
    """The Stop hook: remember the question a turn ended with. It is offered when nobody typed anything for a minute (idle)."""
    if not session or agent not in settings(hub)['for'] or os.environ.get('AIHUB_UNATTENDED'):
        return
    question = last_question(text)
    if question:
        path = folder(root) / f"{re.sub(r'[^A-Za-z0-9_-]', '_', session)[:80]}.turn.json"
        hub.save(path, {'agent': agent, 'session': session, 'kind': 'turn', 'question': question, 'said': str(text)[-6000:], 'cwd': cwd, 'at': time.time(), 'tracked': True})


def idle(hub, root, agent, session):
    """The Notification hook, a minute after a turn ended with nothing typed: offer its question."""
    if agent not in settings(hub)['for'] or os.environ.get('AIHUB_UNATTENDED'):
        return
    for path, d in notes(root):
        if d.get('session') != session or d.get('kind') != 'turn' or d.get('id'):
            continue
        with contextlib.suppress(Exception):
            shown, whole, hid = prepare({'question': d['question'], 'said': d.get('said') or ''})
            r = hub.api('agent_ask_open', _retries=False, _timeout=10, agent=agent, kind='turn', tool='', what=shown, session=session,
                        project_id=hub.load(Path(root) / '.aihub' / 'state.json')['project'], folder=Path(root).name, whole=whole, hid=hid, quiet=not settings(hub)['text'])
            if path.exists():
                hub.save(path, dict(d, id=r['id']))
            else:
                _close(hub, r['id'], 'here')


# ---- OpenCode ----

def opencode(hub, payload):
    """`aihub.py hook opencode-ask`, run by the plugin: {cwd, session, ref, kind, tool, what, whole}. Prints {id, reply, message} or {id, answers:
    [[label]]}. {done: ref} says that OpenCode has its answer; {lost: id, why} that the one printed here did not reach it."""
    try:
        root = hub.root_at(payload.get('cwd') or None)
    except RuntimeError:
        return
    if payload.get('done'):
        for path, d in notes(root):
            if d.get('ref') == payload['done']:
                with contextlib.suppress(OSError):
                    path.unlink()
        return
    if payload.get('lost'):
        if re.fullmatch(r'aq_[0-9a-f]{16}', str(payload['lost'])):
            _close(hub, payload['lost'], 'here' if payload.get('why') == 'here' else 'left')
        return
    kind, what, tool = payload.get('kind'), payload.get('what'), str(payload.get('tool') or '')   # a name too long to show is refused by the hub
    if kind not in ('permission', 'choice') or not isinstance(what, dict) or not what or not payload.get('ref'):
        return
    session = str(payload.get('session') or '')
    got = ask(hub, root, 'opencode', session, kind, tool, what, what, whole=payload.get('whole') is True, hid='' if payload.get('whole') is True else 'part',
              pid=payload.get('pid'), ref=str(payload['ref'])[:200])
    how = (got or {}).get('how')
    out = None
    if how == 'allow':
        out = {'reply': 'once'}
    elif how == 'deny':
        out = {'reply': 'reject', 'message': said(kind, got.get('words'))}
    elif how == 'answer':
        found = labels(what.get('questions') or [], got['choices'])
        out = {'answers': found} if found else None
    if out:
        print(json.dumps(dict(out, id=got['id'])), flush=True)
        _close(hub, got['id'], 'done')
        hub.report_status(root, 'opencode', 'working', session)
    elif got:
        _close(hub, got['id'], 'left')


# ---- aihub.py answers on|off|status ----

MEANS = ('Questions and the commands agents want to run now also go to your hub, and you can answer and allow them from any browser you are signed in '
         'to. They stay on this screen as well: whoever answers first counts. An agent is allowed one command at a time, never always.')
QUIET = 'Alerts say that an agent asks, not what. To have them say it: aihub.py answers on --text'
NOT_YET = {'codex': 'Codex: answer it on the computer. Its questions cannot be answered from the hub yet.'}


def _ours(command):
    return isinstance(command, str) and bool(re.search(r'aihub\.py["\']?\s+["\']?hook["\']?\s+["\']?claude-ask["\']?\s*$', command))


def _claude_settings():
    return Path.home() / '.claude' / 'settings.json'


def claude_hook(hub, on):
    """Put our PermissionRequest hook into Claude Code's settings, or take it out. Other hooks stay as they are. Returns whether the file changed."""
    path = _claude_settings()
    cfg = hub.load(path) if path.exists() else {}
    if not isinstance(cfg, dict) or not isinstance(cfg.get('hooks', {}), dict):
        raise RuntimeError(f'{path} is not as expected; nothing was changed')
    before = json.dumps(cfg, sort_keys=True)
    entries = cfg.get('hooks', {}).get('PermissionRequest')
    entries = entries if isinstance(entries, list) else []
    kept = []
    for e in entries:
        hooks = e.get('hooks') if isinstance(e, dict) else None
        if isinstance(hooks, list) and any(isinstance(h, dict) and _ours(h.get('command')) for h in hooks):
            rest = [h for h in hooks if not (isinstance(h, dict) and _ours(h.get('command')))]
            if rest:
                kept.append(dict(e, hooks=rest))
        else:
            kept.append(e)
    if on:
        command = hub.client_part('agents').hook_command(hub, 'claude-ask')
        kept.append({'hooks': [{'type': 'command', 'command': command, 'timeout': 14400}]})
    if kept:
        cfg.setdefault('hooks', {})['PermissionRequest'] = kept
    elif 'PermissionRequest' in cfg.get('hooks', {}):
        del cfg['hooks']['PermissionRequest']
    if json.dumps(cfg, sort_keys=True) == before:
        return False
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + '.aihub-backup-' + str(time.time_ns())))
    hub.save(path, cfg)
    return True


def _here():
    """The agents on this computer that this works with."""
    out = []
    if _claude_settings().parent.is_dir() or shutil.which('claude'):
        out.append('claude')
    if (Path.home() / '.config' / 'opencode' / 'plugins' / 'ai-workspace.js').is_file():
        out.append('opencode')
    return out


def _tell_hub(hub):
    with contextlib.suppress(Exception):
        hub.api('device_register', _retries=False, _timeout=20, info=hub.device_info())


def _switch(hub, agents, text):
    conf = hub.agent_config()
    if agents or not text:   # off, but alerts without the question stay chosen for the next time
        conf['answers'] = {'for': agents, 'text': text}
    else:
        conf.pop('answers', None)
    hub.save(hub.AGENT_CONFIG, conf)


INSIDE = ('CLAUDECODE', 'CODEX_THREAD_ID', 'CODEX_SESSION_ID', 'OPENCODE', 'OPENCODE_SESSION_ID', 'GEMINI_CLI', 'CURSOR_AGENT', 'ANTIGRAVITY_AGENT', 'AIHUB_UNATTENDED')


def _terminal():
    """Whether a person can be at this: a terminal to read from and one to write to. An agent's tools mostly have neither."""
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def _known(wanted):
    for a in wanted or []:
        if a not in AGENTS and a not in NOT_YET:
            raise RuntimeError('--for takes ' + ', '.join((*AGENTS, *NOT_YET)))


def by_a_person():
    """For what only a person at this computer may switch on (here, and aihub.py wake on): stop when an agent or a program runs this."""
    if any(os.environ.get(k) for k in INSIDE):
        raise RuntimeError('An agent runs this. Switching it on is for you to do: run it yourself, in a terminal on this computer.')
    if not _terminal():
        raise RuntimeError('Switching this on is for a person to do, so it takes a terminal: run it yourself in one on this computer, with nothing piped in or out.')


def turn_on(hub, wanted, text=None):
    """wanted: these agents and no others; without it those found here, beside those that are on. text: whether alerts say what is asked (None: as before)."""
    by_a_person()
    _known(wanted)
    had = settings(hub)
    text = had['text'] if text is None else text
    agents = [a for a in AGENTS if a in (wanted or _here())]
    for a in wanted or []:
        if a in NOT_YET:
            print(NOT_YET[a])
    if not agents:
        raise RuntimeError('No agent here that this works with: install Claude Code or OpenCode, and run aihub.py install claude (or opencode) first')
    if not wanted:
        agents = [a for a in AGENTS if a in agents or a in had['for']]
    dropped = [a for a in had['for'] if a not in agents]
    if dropped:   # --for names the only ones: first, so nothing of the others is sent from here on
        _switch(hub, [a for a in agents if a in had['for']], text)
        _unhook(hub, agents)
    if 'opencode' in agents:
        hub.client_part('agents').opencode_plugin_put(hub, True)
    if 'claude' in agents:
        claude_hook(hub, True)
    _switch(hub, agents, text)   # last: nothing is sent before the rest is in place
    _tell_hub(hub)
    print('Answers from the hub are on for ' + ' and '.join(NAMES[a] for a in agents) + ' on this computer.')
    if dropped:
        print('Off now for ' + ' and '.join(NAMES[a] for a in dropped) + '.')
    print(MEANS)
    if not text:
        print(QUIET)
    print('Sessions that are open now take it up when they start again. Switch it off with: aihub.py answers off')


def _unhook(hub, left):
    if 'claude' not in left:
        claude_hook(hub, False)
    if 'opencode' not in left:
        with contextlib.suppress(Exception):
            hub.client_part('agents').opencode_plugin_put(hub, False)


def turn_off(hub, wanted):
    _known(wanted)
    left = [a for a in settings(hub)['for'] if wanted and a not in wanted]
    text = settings(hub)['text']
    _switch(hub, left, text)   # first: a question that waits now is let go within a second
    _unhook(hub, left)
    _tell_hub(hub)
    print('Answers from the hub are on for ' + ' and '.join(NAMES[a] for a in left) + ' only.' if left else 'Answers from the hub are off on this computer. Questions wait on its screen alone.')


def main(hub, argv):
    import argparse
    p = argparse.ArgumentParser(prog='aihub.py answers', description='Answer this computer\'s agents from any browser you are signed in to: their questions, and the commands they want to run. Off until you switch it on here.')
    p.add_argument('what', nargs='?', choices=['on', 'off', 'status'], default='status')
    p.add_argument('--for', dest='agents', default='', metavar='AGENTS', help='claude, opencode (separated by commas): on for these alone, or off for these; when left out, those found here')
    say = p.add_mutually_exclusive_group()
    say.add_argument('--no-text', dest='text', action='store_false', default=None, help='alerts say that an agent asks, not what it asks; stays so until --text')
    say.add_argument('--text', dest='text', action='store_true', help='alerts say what it asks')
    args = p.parse_args(argv)
    wanted = [a.strip().lower() for a in args.agents.split(',') if a.strip()]
    if args.what == 'on':
        return turn_on(hub, wanted, args.text)
    if args.what == 'off':
        return turn_off(hub, wanted)
    conf = settings(hub)
    for a in AGENTS:
        print(f"{NAMES[a]}: {'on' if a in conf['for'] else 'off'}")
    print(NOT_YET['codex'])
    if conf['for'] and not conf['text']:
        print(QUIET)
    if not conf['for']:
        print('Switch it on with: aihub.py answers on')
