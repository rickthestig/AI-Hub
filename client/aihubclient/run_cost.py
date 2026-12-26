"""What a run uses, while it runs (client aihub-1.97.0, hub 1.257.0; hubstore/cost_stops.py on the hub, docs/stop-at-a-price.md).

When the hub asks for it (`count` in a claim: the task has a price limit, or its owner counts all board work), this reads the tokens of the run every
EVERY seconds and once at its end, and reports them under the hand-off (usage_tokens_report with handoff, a rising seq and final). It decides nothing: the
hub knows the prices and says when to stop (task_live.py, the steer `wrap` with the text `price`).

Where the numbers come from:
  Claude Code   its own transcripts of the task's folder, subagents included (CLAUDE_CONFIG_DIR/projects/<folder>/*.jsonl): a line for every answer
  Codex         its rollout files of the task's folder (CODEX_HOME/sessions/...): a running total after every answer
  in Docker     the same two, in the attempt's own sign-in folder; for OpenCode one fixed line of the task's gateway for every answer that names its tokens
The readers and the names of the reports are those of token_usage.py, so reading the same transcript again later (`aihub.py usage backfill`) replaces these
reports and never counts twice. What a conversation had used before this run began (it goes on after a stop) is told apart in `before`.

A run nobody asked about is not counted: its Meter sleeps and sends nothing. When its task gets a price limit meanwhile, the hub asks in the answer of a live
call (`count` there, task_live.py), and wake() counts from then on, with what the run used already. The client says that it can (`count` in its `can`) as long
as that is so: not with an agent whose tokens cannot be read.

A transcript that is a link, or that cannot be read, cannot be counted. For a task with a limit (`count_must`) the run then ends and says so. So does one that
wrote nothing down FIND seconds after its agent began, one whose answers do not say what they took, and one whose reports have not reached the hub for UNSENT
seconds: a limit nobody keeps is worse than a task that waits."""
import contextlib
import json
import os
import re
import threading
import time
from pathlib import Path

from . import token_usage

EVERY = 15        # seconds between looks
FIND = 150        # seconds after which a run with a limit must have been seen to write something down
UNSENT = 180       # seconds a run with a limit goes on while the hub takes none of its reports
FILES_MOST = 60   # transcripts of one folder looked at
AGENTS = ('claude', 'codex')   # an agent on this computer whose tokens can be read while it works
USED = re.compile(r'^HUB_GATEWAY used (\d{1,12}) (\d{1,12}) (\d{1,12})$', re.M)
PRICE_NOTE = ('\n\n(AI Hub stopped this run because of the price limit of its task, so the work may be unfinished. The text above is the last thing the agent said. '
              'Nothing it had not handed back was saved.)')

CIRCLE_NOTE = ('\n\n(AI Hub stopped this run because it went in circles, so the work may be unfinished. The text above is the last thing the agent said. '   # aihub-1.98.0 (circles.py)
               'Nothing it had not handed back was saved.)')


def _plain(path, root=None):
    """A file of its own, not a link. root: a sign-in folder a container writes in; nothing in it may lead out of it."""
    try:
        if path.is_symlink() or not path.is_file():
            return False
        if root is None:
            return True
        inside = os.path.realpath(root) + os.sep
        return all(os.path.realpath(p).startswith(inside) for p in (path, path.with_suffix('')))
    except OSError:
        return False


class _Written:
    """What the two kinds of transcripts share. fleeting: they are in a folder that goes away with the attempt (a container's)."""
    text0 = quiet = ''

    def mark(self):
        """How things stand before the run: a transcript that grew since is this run's too (it goes on in an earlier conversation)."""
        self.sizes0, self.text0 = self._sizes(), self.last_text()

    def _sizes(self):
        return {str(p): _size(p) for p in self.files()}

    def trouble(self, waited):
        """Why this run, of which no tokens were seen in `waited` seconds, cannot be counted; '' while there is hope."""
        if waited <= self.find:
            return ''
        if self._sizes() == getattr(self, 'sizes0', {}):
            return 'nothing it wrote down says so'
        said, before = self.last_text(), self.quiet
        self.quiet = said
        # an answer is there with no tokens beside it, at two looks: a slow first answer is not that
        return 'what it writes down does not say how much its answers took' if said and said == before and said != self.text0 else ''


class ClaudeRun(_Written):
    """Claude Code in one folder: base is its projects folder; only (the folder's own) is found by its name or by what the transcripts say."""
    agent = 'claude'

    def __init__(self, base, folder=None, root=None):
        self.base, self.folder, self.own, self.root = Path(base), folder, None, root
        self.find, self.fleeting = FIND, bool(root)

    def files(self):
        if self.folder is None:   # a sign-in folder of this attempt alone: everything in it is this run's
            return self._in(self.base.glob('*/*.jsonl'))
        if self.own is None:
            slug = self.base / re.sub(r'[^A-Za-z0-9]', '-', str(self.folder))
            if slug.is_dir():
                self.own = slug
            else:   # a long path is cut short, and a linked one is written as it really is: ask the newest transcripts which folder they are of
                for p in sorted(self._in(self.base.glob('*/*.jsonl')), key=_mtime, reverse=True)[:FILES_MOST]:
                    if _says_cwd(p, self.folder):
                        self.own = p.parent
                        break
        return self._in(self.own.glob('*.jsonl')) if self.own else []

    @staticmethod
    def _in(found):
        out = []
        with contextlib.suppress(OSError):
            out = sorted((p for p in found), key=_mtime)[-FILES_MOST:]
        return out

    def read(self, hub, seen):
        """(entries, marks) of everything new, over all its transcripts."""
        entries = []
        for p in self.files():
            if not _plain(p, self.root):
                raise OSError('its transcript is a link')
            got, marks = token_usage.claude_tokens(hub, str(p), '', seen)
            for kind, values in marks.items():
                seen.setdefault(kind, {}).update(values)
            entries += got
        return entries

    def last_text(self):
        """The last thing the agent said, from the newest transcript ('' when it said nothing): `claude -p` prints nothing until it is done."""
        for p in reversed([f for f in self.files() if _plain(f, self.root)]):
            for raw in reversed(_tail(p)):
                with contextlib.suppress(ValueError, AttributeError, TypeError):
                    line = json.loads(raw)
                    if line.get('type') != 'assistant' or line.get('isSidechain'):
                        continue
                    text = '\n'.join(b['text'] for b in line['message'].get('content') or [] if b.get('type') == 'text' and b.get('text')).strip()
                    if text:
                        return text
        return ''


class CodexRun(_Written):
    """Codex in one folder: base is its sessions folder."""
    agent = 'codex'

    def __init__(self, base, folder=None, root=None):
        self.base, self.folder, self.known, self.root = Path(base), folder, {}, root
        self.find, self.fleeting = FIND, bool(root)

    def files(self):
        out = []
        with contextlib.suppress(OSError):
            for p in sorted(self.base.glob('*/*/*/rollout-*.jsonl'), key=lambda p: p.name, reverse=True)[:400]:
                if str(p) not in self.known:
                    mine = True if self.folder is None else _says_cwd(p, self.folder)
                    if mine is None:
                        continue   # its first line is still being written
                    self.known[str(p)] = mine
                if self.known[str(p)]:
                    out.append(p)
        return out[:FILES_MOST][::-1]

    def read(self, hub, seen):
        entries = []
        for p in self.files():
            if not _plain(p, self.root):
                raise OSError('its record is a link')
            got, marks = token_usage.codex_tokens(hub, '', seen, str(p))
            for kind, values in marks.items():
                seen.setdefault(kind, {}).update(values)
            entries += got
        return entries

    def last_text(self):
        for p in reversed([f for f in self.files() if _plain(f, self.root)]):
            for raw in reversed(_tail(p)):
                with contextlib.suppress(ValueError, AttributeError, TypeError):
                    said = json.loads(raw).get('payload') or {}
                    if said.get('type') == 'agent_message' and str(said.get('message') or '').strip():
                        return str(said['message']).strip()
        return ''


class GatewayRun:
    """OpenCode in Docker: logs() gives the task gateway's log so far (None once it is gone); name is this attempt's alone."""
    agent = 'opencode'
    fleeting = True

    def __init__(self, logs, name, model):
        self.logs, self.name, self.model, self.sum, self.answers = logs, name, model, None, 0

    def mark(self):
        pass

    def trouble(self, waited):
        """No answer yet is no reason, however long it takes. Of five that began, one at least is over (the gateway lets four through at a time)."""
        return 'its provider does not say how much its answers took' if self.sum is None and self.answers > 4 else ''

    def read(self, hub, seen):
        text = self.logs()
        if text is None:
            return []
        rows = [tuple(map(int, m)) for m in USED.findall(text)]
        self.answers = max(self.answers, text.splitlines().count('HUB_GATEWAY upstream 200'))
        total = [sum(r[0] - min(r[1], r[0]) for r in rows), sum(r[2] for r in rows), sum(min(r[1], r[0]) for r in rows), 0]
        if not rows or total == self.sum:
            return []
        self.sum = total
        e = token_usage.usage_entry(hub, self.model, dict(zip(('input', 'output', 'cache_read', 'cache_write'), total)), time.time(), 'gateway:' + self.name)
        return [e] if e else []

    def last_text(self):
        return ''


def _size(p):
    try:
        return p.stat().st_size
    except OSError:
        return -1


def _mtime(p):
    try:
        return p.stat().st_mtime
    except OSError:
        return 0


def _tail(p, most=2_000_000):
    """The last whole lines of a file."""
    try:
        size = p.stat().st_size
        with open(p, 'rb') as f:
            f.seek(max(0, size - most))
            rows = f.read(most).split(b'\n')
        return rows[1:] if size > most else rows
    except OSError:
        return []


def _says_cwd(p, folder):
    """Whether a record's first lines name this folder as where it ran; None when they are not there yet."""
    try:
        with open(p, encoding='utf-8', errors='replace') as f:
            for _ in range(30):
                raw = f.readline(1_000_000)
                if not raw:
                    return None
                with contextlib.suppress(ValueError, AttributeError):
                    line = json.loads(raw)
                    cwd = line.get('cwd') or (line.get('payload') or {}).get('cwd')
                    if cwd:
                        return Path(cwd) == Path(folder) or os.path.realpath(cwd) == os.path.realpath(folder)
    except OSError:
        return None
    return False


def in_docker(engine, home):
    """Codex or Claude Code in a task's container: home is its sign-in folder on this computer, made for this attempt."""
    return ClaudeRun(Path(home) / 'claude' / 'projects', root=home) if engine == 'claude' else CodexRun(Path(home) / 'sessions', root=home)


def on_computer(agent, folder, env=None):
    """How an agent on this computer is counted in this folder, or None when it cannot be."""
    env = os.environ if env is None else env
    if agent == 'claude':
        return ClaudeRun(Path(env.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'projects', folder)
    if agent == 'codex':
        return CodexRun(Path(env.get('CODEX_HOME') or Path.home() / '.codex') / 'sessions', folder)
    return None


class Meter:
    """The counting of one hand-off, over every run it takes (a note, a fallback model). It sleeps until the hub asks for it."""

    def __init__(self, hub, task, live=None):
        self.hub, self.live, self.id = hub, live, task['id']
        self.on = task.get('count') is True
        self.must = self.on and task.get('count_must') is True
        self.project = task.get('project') if isinstance(task.get('project'), str) else ''
        self.seq, self.last, self.before, self.source, self.sent = 0, {}, {}, None, False
        self.problem, self.said, self.lock, self.glance = '', set(), threading.Lock(), lambda: None
        self.ready = True      # whether this run can be counted, as far as is known
        self.slept = []        # what earlier runs of this hand-off wrote down while nobody asked
        self.open = set()      # reports that have not reached the hub
        self.unsent = None     # (since when, why) nothing gets through
        self._begin, self._clock = None, None

    def _look(self, source, seen, first=False):
        """Read what is new and keep it as the newest total of each report. first: what is there before the run begins is not this run's."""
        entries = source.read(self.hub, seen)
        for e in entries:
            if first:
                if e['event'] not in self.last:   # not one of an earlier run of this same hand-off
                    self.before[e['event']] = [e[k] for k in ('input', 'output', 'cache_read', 'cache_write')]
                continue
            self.last[e['event']] = dict(e, agent=source.agent)
        return [] if first else [e['event'] for e in entries]

    def _send(self, events, final=False):
        rows = []
        for name in events:
            self.seq += 1
            e = dict(self.last[name], project_id=self.project, session=self.id, handoff=self.id, seq=self.seq, final=final)
            if name in self.before:
                e['before'] = self.before[name]
            rows.append(e)
        if not rows:
            return True
        problem = token_usage.send_tokens(self.hub, rows)
        if problem:
            self._say('its use could not be reported: ' + problem[:200])
            self._stuck(problem)
            return False
        self.sent, self.unsent = True, None
        if self.live:
            self.live.wake.set()   # the hub may have said stop to this very report: hear it now, not at the next look
        return True

    def _tell(self):
        """What is read and not reported yet, once somebody wants to know."""
        if self.on and self.open and self._send(sorted(self.open)):
            self.open.clear()

    def _stuck(self, why):
        self.unsent = (self.unsent[0] if self.unsent else time.monotonic(), str(why)[:200])

    def _say(self, why):
        """A problem with the counting, once each."""
        if why not in self.said:
            self.said.add(why)
            getattr(self.hub, 'log', print)(f'Board task {self.id}: {why}')

    def _give_up(self, why):
        self.problem, self.ready = why, False
        self._say('it cannot be counted: ' + why)
        if self.must and self.live:
            self.live.halt('stopped, because it has a price limit and what it uses cannot be counted here (' + why + ')')

    def wake(self, must):
        """The hub asks for it while the work goes on: its task has a price limit now (must), or no longer has one."""
        self.must = must is True
        if self.on:
            return
        self.on = True
        with self.lock:
            for source in self.slept:
                with contextlib.suppress(OSError, ValueError, RuntimeError):
                    self.open.update(self._look(source, {}))
            self._tell()
        begin = self._begin
        if begin:
            begin(True)

    def started(self):
        """The agent of a container starts now, not when its containers were asked for."""
        if self._clock:
            self._clock()

    @contextlib.contextmanager
    def during(self, source):
        """Count one run of an agent while the body runs it."""
        self.ready = source is not None
        if source is None:
            if self.on:
                self._give_up('nothing on this computer says what this agent uses')
            yield
            return
        self.source, stop, seen, found, threads = source, threading.Event(), {}, [], []
        clock = {'on': not source.fleeting, 'waited': 0.0, 'at': time.monotonic()}
        if self.on:
            with contextlib.suppress(OSError, ValueError):
                self._look(source, seen, first=True)
            source.mark()

        def look():
            with self.lock:
                got = self._look(source, seen)
                found.extend(got[:1])
                self.open.update(got)
                self._tell()
                if not self.open:
                    self.unsent = None   # read, and nothing waits

        def step():
            """One look. False once it cannot be counted."""
            try:
                look()
            except (OSError, ValueError, RuntimeError) as e:
                if isinstance(e, OSError):
                    self._give_up(str(e) or type(e).__name__)
                    return False
                self._say('a look at what it uses failed: ' + str(e)[:200])
                self._stuck(e)
            now = time.monotonic()
            if clock['on'] and (self.live is None or self.live.state == 'running'):
                clock['waited'] += now - clock['at']
            clock['at'] = now
            why = '' if not self.must or found else source.trouble(clock['waited'])
            if self.must and self.unsent and now - self.unsent[0] > UNSENT:
                why = 'its reports have not reached the hub for some minutes: ' + self.unsent[1]
            if why:
                self._give_up(why)
            return not why

        def loop(woken):
            if self.live:
                self.live.wake.set()   # say at once what this client can be told
            while not stop.wait(0 if woken else EVERY):
                woken = False
                if not step():
                    return

        def begin(woken=False):
            if not threads and not stop.is_set():
                threads.append(threading.Thread(target=loop, args=(woken,), name='run-cost', daemon=True))
                threads[0].start()

        def glance():   # before what it reads goes away
            if self.on or source.fleeting:
                with contextlib.suppress(Exception):
                    look()

        def tick():
            clock.update(on=True, at=time.monotonic())
        self.glance, self._begin, self._clock = glance, begin, tick
        if self.on:
            begin()
        try:
            yield
        finally:
            stop.set()
            self._begin = self._clock = None
            for t in threads:
                t.join(timeout=20)
            glance()   # the last answer is written down as the run ends
            if not self.on and not source.fleeting:
                self.slept.append(source)
            self.glance = lambda: None

    def last_text(self):
        with contextlib.suppress(Exception):
            return self.source.last_text() if self.source else ''
        return ''

    def finish(self):
        """The last word on this hand-off, before its answer goes."""
        with self.lock, contextlib.suppress(Exception):
            if self.on and self.last:
                self._send(sorted(self.last), final=True)
