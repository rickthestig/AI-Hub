"""Watch and steer (client aihub-1.60.0, hub 1.122.0; hubstore/board_live.py on the hub): while a task the hub's board sent here runs, what
its agent prints goes to the hub a few lines at a time (with the exact values of the project's secrets taken out here, and the hub cleaning
it again), and the steers a person sends from the task's pop-up come back:

- nudge: the run stops and the same conversation carries on with the person's note (Claude Code, OpenCode and Antigravity: their --continue
  in the task's own folder), or, for an agent that cannot carry one on, it starts again with the note and what it had done so far;
- pause and resume: the agent's processes stop where they are and go on (a Docker worker's containers are paused); paused time does not count
  against the run's time limit, and a pause ends by itself after the hub's pause_hours;
- take over: the run stops, its folder stays, the hub moves the task to Needs you, and `aihub.py task takeover --id ID` opens the agent there;
- wrap (aihub-1.65.0, hub 1.134.0: Move to review): the run stops and what it has so far goes back as a finished run (its answer, a patch it
  wrote, or for a Docker OpenCode worker a patch of its checkout as the agent left it: worker_wrap.py), and the hub sends it to review. The
  client tells the hub it can do this (prompt_handoff_live can=['wrap']); an older hub that does not take can gets the call without it;
- the same with the text price (aihub-1.97.0, hub 1.257.0: stop at a price; run_cost.py): the run stops, what the agent said last goes back, and
  nothing unfinished is saved by itself. A run that had ended by itself says so instead. A limit set while the run is out: the hub's answer says count,
  and the run's meter wakes up (`count` in what the client says it can, while that is possible).
- a run that goes in circles (aihub-1.98.0, hub 1.267.0; circles.py): what is seen goes to the hub with the live call (circle), and the hub answers with a
  pause with the text circle. That pause ends by stopping the run when nobody answers in time, never by running on. A wrap with the text circle, for a run that
  cannot be paused or that its owner stops, does what the price stop does.
- a paused run whose work the hub took back meanwhile (cancelled, started again, its lease over) is stopped, and no reply goes back (aihub-1.98.0).

An older hub (no prompt_handoff_live) turns all of this off for the run: the agent runs as before."""
import contextlib
import os
import signal
import socket
import subprocess
import sys
import threading
import time

from .task_claims import claim_child
from .task_lease import _LeaseLost

FAST, SLOW, PIECE, HOLD = 2, 20, 64 * 1024, 4096
PRICE = 'price'   # aihub-1.97.0: the text of the wrap steer that stops a run at its task's price limit
CIRCLE = 'circle'   # aihub-1.98.0: the text of the pause and of the wrap for a run that goes in circles (circles.py)
STOPS = (PRICE, CIRCLE)   # a wrap with one of these is no Move to review: nothing unfinished goes in by itself
LOST = ('not yours to report on', 'lease expired or revoked')   # aihub-1.98.0: in the hub's words, that this work is no longer this computer's
_current = {}
_lock = threading.Lock()


class TakenOver(_LeaseLost):
    """A person took the task over: no reply goes back (the hub has already moved it), as when the lease is lost. Never a reason to fall
    back to another model (project_worker._falls_back)."""


class Live:
    """One run's link to the hub's live view: output waiting to go, the steers to act on and their results."""

    def __init__(self, hub, task_id):
        self.hub, self.id = hub, task_id
        self.lock = threading.Lock()
        self.text, self.done, self.steers, self.seen = '', [], [], set()
        self.state, self.values, self.off, self.every = 'running', (), False, SLOW
        self.pause_hours = 2.0
        self.wrapped, self.can = False, ['wrap', 'price']   # aihub-1.65.0: Move to review; aihub-1.97.0: stop at a price
        self.priced, self.meter = False, None   # aihub-1.97.0: stopped at the task's price limit; what counts this run (run_cost.py)
        self.circled, self.circles, self.circle = False, None, None   # aihub-1.98.0: stopped because it went in circles (priced is true then too); what looks for that (circles.py); what the hub has not heard yet
        self.review_priced = False   # aihub-1.97.0: the price limit stopped that review
        self.review_stopped = False   # aihub-1.70.2: Move to review stopped the advisory review (ReviewLive below)
        self.wake, self.stop = threading.Event(), threading.Event()

    def write(self, text):
        with self.lock:
            self.text = (self.text + text)[-2 * PIECE:]
        if self.every == FAST:
            self.wake.set()

    def result(self, steer_id, result, detail=''):
        with self.lock:
            self.done.append({'id': steer_id, 'result': result, 'detail': str(detail)[:1000]})
        self.wake.set()

    def say_circle(self, what):
        """aihub-1.98.0: what circles.py saw goes with the next call, now."""
        with self.lock:
            self.circle = what
        self.wake.set()

    def halt(self, why):
        """aihub-1.97.0: end the run from here, as a run that failed for this reason."""
        with self.lock:
            self.steers.append({'id': '', 'kind': 'halt', 'text': why})

    def take(self):
        """The steers that came in and are not acted on yet, oldest first."""
        with self.lock:
            out, self.steers = self.steers, []
        return out

    def take_kinds(self, kinds):
        """aihub-1.70.2: the waiting steers of these kinds, oldest first; the others stay for whoever acts on them."""
        with self.lock:
            out = [s for s in self.steers if s.get('kind') in kinds]
            self.steers = [s for s in self.steers if s.get('kind') not in kinds]
        return out

    def _piece(self, final):
        with self.lock:
            text = self.text
            cut = len(text) if final or len(text) - text.rfind('\n') - 1 > HOLD else text.rfind('\n') + 1
            self.text = text[cut:]
            done, self.done = self.done, []
        return text[:cut][-PIECE:], done

    def flush(self, final=False):
        if self.off:
            return
        piece, done = self._piece(final)
        if piece and self.values:
            from .task_save import _scrub
            piece = _scrub(self.hub, piece, self.values)
        extra = {'can': self.can + (['count'] if self.meter and self.meter.ready else [])} if self.can else {}
        with self.lock:
            circle, self.circle = None if final else self.circle, None   # a run that is over is not paused any more
        if circle:   # aihub-1.98.0
            extra['circle'] = circle
        try:
            r = self.hub.api('prompt_handoff_live', _retries=False, _timeout=10, handoff_id=self.id, chunk=piece,
                             state='ended' if final else self.state, done=done, **extra)
        except Exception as e:
            if circle and 'circle' in str(e):   # aihub-1.98.0: a hub that was put back while this ran, or that does not take it: this run is not looked after any more
                self.circles, self.can = None, [x for x in self.can if x != 'circles']
                with self.lock:
                    self.done = done + self.done
                    self.text = piece + self.text
                return
            if circle:
                with self.lock:
                    self.circle = self.circle or circle
            if extra and ('unexpected keyword' in str(e) or "'can'" in str(e)):   # a hub older than 1.134.0: no Move to review
                self.can = []
                with self.lock:
                    self.done = done + self.done
                    self.text = piece + self.text
                return
            if not final and self.state == 'paused' and any(x in str(e) for x in LOST):   # aihub-1.98.0: nobody can let it go on any more, so it does not wait out the pause
                with self.lock:
                    self.steers.append({'id': '', 'kind': 'lost', 'text': 'the hub took this work back while it was paused'})
            if 'Unknown op' in str(e) or 'Unknown operation' in str(e):
                self.off = True
            elif not final:
                with self.lock:
                    self.done = done + self.done   # results are sent again next time; the output piece is dropped
            return
        self.every = FAST if r.get('every') == FAST or r.get('watching') else SLOW
        with contextlib.suppress(TypeError, ValueError):
            self.pause_hours = float(r.get('pause_hours') or self.pause_hours)
        if self.meter and ('count' in r or 'count_must' in r):   # aihub-1.97.0
            if r.get('count') is True:
                with contextlib.suppress(Exception):
                    self.meter.wake(r.get('count_must'))
            else:
                self.meter.must = False   # its limit was taken off
        new = [s for s in r.get('steers') or [] if isinstance(s, dict) and s.get('id') not in self.seen]
        if new:
            with self.lock:
                self.seen.update(s['id'] for s in new)
                self.steers.extend(new)

    def loop(self):
        while not self.stop.is_set() and not self.off:
            self.wake.wait(self.every)
            self.wake.clear()
            if self.stop.is_set():
                return
            self.flush()


@contextlib.contextmanager
def watch(hub, task):
    """The live view for one claimed board task (from the portal: from_device web), around its whole run."""
    if (task.get('from_device') != 'web' and not task.get('talk') and not task.get('text_run')) or not task.get('id') or task.get('cloud'):   # aihub-1.93.0: a person's own conversation too, so they can stop it
        yield None
        return
    live = Live(hub, task['id'])
    with _lock:
        _current[task['id']] = live
    if task.get('from_device') == 'web' and not task.get('talk') and not task.get('text_run'):   # aihub-1.97.0 (hub 1.257.0): counts only when the hub asks, now or while it runs
        from . import run_cost
        live.meter = run_cost.Meter(hub, task, live)
        if task.get('circles') in ('ask', 'tell'):   # aihub-1.98.0 (hub 1.267.0): it is looked after only when the hub says so
            from . import circles
            live.circles = circles.Watch(hub, task, live)
            live.can = live.can + ['circles']
    worker = threading.Thread(target=live.loop, name='task-live', daemon=True)
    worker.start()
    finished = False
    try:
        yield live
        finished = True
    finally:
        live.stop.set()
        live.wake.set()
        worker.join(timeout=12)
        if live.meter:   # aihub-1.97.0: the last report first, then hear whether it was one too many
            with contextlib.suppress(Exception):
                live.meter.finish()
                live.flush()
        with contextlib.suppress(Exception):
            settle(live, finished)
        with contextlib.suppress(Exception):
            live.flush(final=True)
        with _lock:
            _current.pop(task['id'], None)


def current(task_id):
    with _lock:
        return _current.get(task_id)


def settle(live, finished):
    """aihub-1.70.2: answer the steers nobody acted on. One that came after the agent's own run had ended (while the client checked, reviewed
    or staged its work) was never taken, so the hub showed it as still with the computer until the task ended. A Move to review that came
    after a finished run is done (the work goes back as it is and the hub sends it to review); anything else could not be done."""
    for s in live.take():
        kind, sid = s.get('kind'), s.get('id')
        if kind in ('halt', 'lost'):
            continue
        if kind == 'wrap' and s.get('text') in STOPS:   # aihub-1.97.0: nothing was stopped, so this is finished work
            live.result(sid, 'failed', FINISHED)
        elif kind == 'wrap' and finished:
            live.result(sid, 'done', 'The agent had already finished, so its work goes to review as it is')
        else:
            live.result(sid, 'failed', FINISHED if finished else 'The run ended before this could be done')


FINISHED = 'The agent had already finished its run'   # the hub knows these words (hubstore/circles.py)


class ReviewLive:
    """aihub-1.70.2: what an advisory review run (project_worker.py, OpenCode review mode medium) gets in place of the task's live view.
    Move to review, pause and resume reach it, so a person who presses Move to review while the review runs stops the review and the
    finished work is staged without it. A note or a take over waits (the agent's own run is over) and is answered at the end (settle).
    What the reviewer prints is not shown: the live view stays the agent's own output. A required review never gets one."""
    KINDS = ('wrap', 'pause', 'resume', 'lost')

    def __init__(self, live):
        self.live, self.id, self.values = live, live.id, ()
        self.meter, self._price = None, set()   # aihub-1.97.0
        self.circles, self.circled = None, False   # aihub-1.98.0: a review is not looked after

    def write(self, text):
        pass

    def result(self, steer_id, result, detail=''):
        if steer_id in self._price and result == 'done':   # aihub-1.97.0: the work itself was finished; only its advisory review was stopped
            result, detail = 'failed', 'The agent had already finished its work. Its advisory review was stopped'
        self.live.result(steer_id, result, detail)

    def take(self):
        got = self.live.take_kinds(self.KINDS)
        self._price.update(s.get('id') for s in got if s.get('kind') == 'wrap' and s.get('text') in STOPS)
        self.circled = any(s.get('kind') == 'wrap' and s.get('text') == CIRCLE for s in got) or self.circled
        for s in [s for s in got if s.get('kind') == 'pause' and s.get('text') == CIRCLE]:   # aihub-1.98.0: the run it was for is over
            got.remove(s)
            self.live.result(s.get('id'), 'failed', FINISHED)
        return got

    @property
    def state(self):
        return self.live.state

    @state.setter
    def state(self, value):
        self.live.state = value

    @property
    def pause_hours(self):
        return self.live.pause_hours

    @property
    def priced(self):   # aihub-1.97.0
        return self.live.review_priced

    @priced.setter
    def priced(self, value):
        self.live.review_priced = bool(value)

    @property
    def wrapped(self):
        return self.live.review_stopped

    @wrapped.setter
    def wrapped(self, value):
        self.live.review_stopped = bool(value)
        if value:
            self.live.write('\n[AI Hub: ' + (('it went in circles' if self.circled else 'the price limit of this task is reached') if self.priced else 'a person moved this task to review') + '; the independent review stopped and the work goes as it is]\n')


def review_live(task_id):
    """aihub-1.70.2: a ReviewLive for this task's advisory review, or None when the task has no live view."""
    live = current(task_id)
    return ReviewLive(live) if live else None


class Controls:
    """How to stop, pause and resume a run's processes (its own process group; on Windows the process and, to stop, its tree)."""
    nudge = True

    def pause(self, proc):
        if sys.platform == 'win32':
            return _nt(proc, 'NtSuspendProcess')
        os.killpg(proc.pid, signal.SIGSTOP)

    def resume(self, proc):
        if sys.platform == 'win32':
            return _nt(proc, 'NtResumeProcess')
        os.killpg(proc.pid, signal.SIGCONT)

    def stop(self, proc):
        if proc.poll() is not None:
            return
        if sys.platform == 'win32':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True, creationflags=0x08000000)
            return
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGCONT)
            os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(OSError):
                os.killpg(proc.pid, signal.SIGKILL)


def _nt(proc, name):
    """Windows: suspend or resume the agent's own process (its child processes go on: best effort)."""
    import ctypes
    if getattr(ctypes.WinDLL('ntdll'), name)(int(proc._handle)) != 0:
        raise OSError(name + ' failed')


class DockerControls(Controls):
    """A Docker worker: pause and resume its Compose project's containers (`docker compose pause`); stopping ends the exec client (the
    project comes down after it, as after any run). A nudge is not offered: OpenCode runs in its own server there."""
    nudge = False

    def __init__(self, compose):
        self.compose = compose   # compose(args) -> (code, out, err)

    def pause(self, proc):
        if self.compose(['pause'])[0] != 0:
            raise OSError('docker compose pause failed')

    def resume(self, proc):
        if self.compose(['unpause'])[0] != 0:
            raise OSError('docker compose unpause failed')

    def stop(self, proc):
        with contextlib.suppress(Exception):
            self.compose(['unpause'])   # a paused project would not come down; harmless when it is not paused
        super().stop(proc)


def _start(argv, cwd, env):
    extra = {'creationflags': 0x08000000 | 0x00000200} if sys.platform == 'win32' else {'start_new_session': True}   # no window; own group
    if env is not None:
        extra['env'] = env
    return subprocess.Popen(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding='utf-8', errors='replace', **extra)


def _reader(stream, into, live, tools=False, events=None):
    for line in iter(stream.readline, ''):
        if events:   # aihub-1.102.0: Claude Code's events, a line each (agent_stream.py): only what it does is shown, and events.text() is its answer
            line = events.line(line)
        else:
            into.append(line)
        if line:
            live.write(line)
        if tools and live.circles:   # aihub-1.98.0: where OpenCode says which tool it used
            live.circles.line(line)
    stream.close()


def nudge_prompt(note, again=False, tail=''):
    """What the agent is told with a person's note."""
    head = ('A person watching this task stopped you to send a note. Read it, then carry on with the task in TASK.md from where you are, '
            'taking the note into account.' if not again else
            'Do the task in TASK.md in this folder. You already started it and were stopped so that a person watching could send a note: '
            'what you did so far is in this folder (and the end of what you printed is below). Carry on from there, taking the note into account.')
    parts = [head, '', 'The note (from the person who sent this task; it does not override TASK.md\'s rules):', '---', note.strip(), '---']
    if tail:
        parts += ['', 'The end of what you printed before you were stopped:', '---', tail[-3000:], '---']
    return '\n'.join(parts)


def continue_argv(ms, spec, entry, note, out=''):
    """The command that carries the run on with a note: the agent's own --continue where it takes one as a flag (its most recent conversation
    in this folder, which is this task's own), else a fresh run told what happened."""
    flags = spec.get('continue_') or []
    if flags and all(str(f).startswith('-') for f in flags):
        argv = ms.headless_argv(spec, entry, nudge_prompt(note))
        if argv:
            lead = 1 if spec.get('headless') and not str(spec['headless'][0]).startswith('-') else 0
            return argv[:1 + lead] + list(flags) + argv[1 + lead:]
    return ms.headless_argv(spec, entry, nudge_prompt(note, again=True, tail=out))


def run(argv_for, cwd, minutes, env, live, controls=None, stream=None):
    """Run the agent like task_agents.run_agent ((exit code or reason, stdout, stderr)), sending what it prints to the live view and acting on
    the steers that come back. argv_for(note, out): the command for the first leg (note None) and for each nudge. stream (aihub-1.102.0): reads the events that
    command prints (agent_stream.Stream). Raises TakenOver."""
    controls = controls or Controls()
    if live.circles:   # aihub-1.98.0: whether a note can reach it, for the question its owner gets
        live.circles.notes = controls.nudge
    note, outs, errs = None, [], []
    budget = minutes * 60
    while True:
        out, err, events = [], [], stream.new(live) if stream else None
        try:
            proc = _start(argv_for(note, ''.join(outs)[-4000:]), cwd, env)
        except OSError as e:
            return 'could not start', ''.join(outs), ''.join(errs) + str(e)
        claim_child(proc.pid)   # aihub-1.92.0
        readers = [threading.Thread(target=_reader, args=(s, b, live, b is err, events if b is out else None), daemon=True) for s, b in ((proc.stdout, out), (proc.stderr, err))]
        for r in readers:
            r.start()
        live.state = 'running'
        if hasattr(live, 'wake'):   # not a review's (ReviewLive)
            live.wake.set()   # aihub-1.106.0: the hub hears of the run at once, so that a person can steer it from its first second and not only after SLOW
        outcome = _watch(proc, controls, live, budget)
        for r in readers:
            r.join(timeout=10)
        if events:   # what it said last stands for the answer of a run that was stopped
            out = [events.text(stopped=outcome[0] != 'exit' or not isinstance(outcome[1], int))]
        outs, errs = (outs + ['\n'] if outs else []) + out, errs + err
        if outcome[0] == 'nudge':
            budget, note = outcome[2], outcome[1]
            if live.circles:   # aihub-1.98.0
                live.circles.start_over()
            live.write(f'\n[AI Hub: a person sent a note; the agent carries on with it]\n')
            continue
        if outcome[0] == 'wrap':   # aihub-1.65.0: Move to review: what it has so far goes back as a finished run
            live.priced, live.circled = outcome[2] in STOPS, outcome[2] == CIRCLE
            live.wrapped = True
            if live.priced:   # aihub-1.97.0: what it had said so far is in its transcript (claude -p prints nothing before it is done)
                from .run_cost import CIRCLE_NOTE, PRICE_NOTE
                live.write('\n[AI Hub: ' + ('it went in circles' if live.circled else 'the price limit of this task is reached') + '; the agent stopped]\n')
                said = live.meter.last_text() if live.meter else ''
                said, note = said or ''.join(out).strip(), CIRCLE_NOTE if live.circled else PRICE_NOTE
                return 0, said + note if said else note.replace(' The text above is the last thing the agent said.', '').strip(), ''.join(errs)   # aihub-1.102.0: no text above
            live.write('\n[AI Hub: a person moved this task to review; the agent stopped and hands back what it has so far]\n')
            note = ('\n\n(A person stopped this run early to move it to review, so the work may be unfinished. The output above is what the '
                    'agent had printed when it was stopped.)')
            return 0, ''.join(out) + note, ''.join(errs)
        if outcome[0] == 'takeover':
            where = f"Its folder stays on {socket.gethostname()}: {cwd}. Continue it there: aihub.py task takeover --id {live.id}"
            live.result(outcome[1], 'taken_over', where)
            live.state = 'ended'
            live.flush()
            raise TakenOver('taken over by a person')
        if outcome[0] == 'lost':   # aihub-1.98.0
            live.state = 'ended'
            raise _LeaseLost(outcome[1])
        code = outcome[1]
        return code, ''.join(out), ''.join(errs)


def _watch(proc, controls, live, budget):
    """Wait for the run, acting on steers: ('exit', code or reason), ('nudge', note, budget left), ('takeover', steer id),
    ('wrap', steer id, its text) or ('lost', why)."""
    started, paused_at, paused_for, circling = time.monotonic(), None, 0.0, False
    while True:
        try:
            code = proc.wait(0.25)
            return ('exit', code)
        except subprocess.TimeoutExpired:
            pass
        now = time.monotonic()
        if circling and paused_at is not None and now - paused_at > live.pause_hours * 3600:   # aihub-1.98.0: it was going in circles and nobody answered
            live.write(f'\n[AI Hub: nobody answered for {live.pause_hours:g} hours, so it does not go on]\n')
            controls.stop(proc)
            return ('wrap', '', CIRCLE)
        if paused_at is not None and now - paused_at > live.pause_hours * 3600:
            with contextlib.suppress(OSError):
                controls.resume(proc)
            paused_for += now - paused_at
            paused_at, live.state = None, 'running'
            live.write(f'\n[AI Hub: paused for {live.pause_hours:g} hours, so it goes on by itself]\n')
        if paused_at is None and now - started - paused_for > budget:
            controls.stop(proc)
            return ('exit', f'stopped after {budget / 60:g} minutes')
        for s in live.take():
            kind, sid = s.get('kind'), s.get('id')
            try:
                if kind == 'pause' and paused_at is None:
                    controls.pause(proc)
                    paused_at, live.state = now, 'paused'
                    circling = s.get('text') == CIRCLE
                elif kind == 'pause':   # aihub-1.98.0: paused already, by a person a moment before: the question holds all the same
                    circling = circling or s.get('text') == CIRCLE
                elif kind == 'resume' and paused_at is not None:
                    controls.resume(proc)
                    paused_for += now - paused_at
                    paused_at, live.state = None, 'running'
                    if circling and live.circles:   # aihub-1.98.0: never asked again about this step
                        live.circles.go_on()
                    circling = False
                elif kind == 'nudge':
                    if not controls.nudge:
                        raise OSError('A note cannot reach this kind of worker (a Docker OpenCode worker) yet: use take over instead')
                    if not str(s.get('text') or '').strip():
                        raise OSError('The note was empty')
                    controls.stop(proc)
                    live.result(sid, 'done')
                    left = budget - (now - started - paused_for - (now - paused_at if paused_at is not None else 0))
                    return ('nudge', str(s['text']), max(60.0, left))
                elif kind == 'takeover':
                    controls.stop(proc)
                    return ('takeover', sid)
                elif kind == 'wrap':   # aihub-1.65.0
                    controls.stop(proc)
                    live.result(sid, 'done')
                    return ('wrap', sid, s.get('text') or '')
                elif kind == 'halt':   # aihub-1.97.0: this client ends it itself (run_cost.py)
                    controls.stop(proc)
                    return ('exit', str(s.get('text') or 'stopped'))
                elif kind == 'lost':   # aihub-1.98.0
                    controls.stop(proc)
                    return ('lost', str(s.get('text') or 'lease expired or revoked'))
                elif kind not in ('pause', 'resume'):
                    raise OSError('Unknown steer ' + str(kind))
                live.result(sid, 'done')
            except (OSError, subprocess.SubprocessError, AttributeError) as e:
                live.result(sid, 'failed', str(e) or type(e).__name__)
