"""The suite in parallel shards, with timings and a budget (hub 1.159.0; December 20 review, reliability item 1; docs/test-gate.md).

The deploy gate runs `python -m unittest discover -s . -p test_hub.py` in a container and stops it after 600 seconds. The suite had grown
to 2,109 tests and 546 seconds in one process, so a small save could fail the gate on time alone, with only a Python traceback to show for
it. test_hub.py's load_tests hands the run to this module:

- Every test class still runs, in the same command: a parent process starts WORKERS worker processes (AIHUB_TEST_WORKERS, default the CPUs,
  from 2 to 6) and hands them test classes one at a time: a few long, self-contained classes first, then the rest in the order one process
  runs them, so each worker meets shared test state in the same order as before. A
  class runs whole in one worker, so its setUpClass and its live server work as before. Each worker imports the suite fresh, so it has its
  own temporary data folder (hub_tests/fixtures.py).
- Each finished test comes back to the parent, which reports it to unittest as usual: the count, failures, errors and skips are the same as
  a serial run, and the exit code is non-zero on any failure or error.
- A line every HEARTBEAT seconds names how many tests are done and the test each worker is in, so a log cut off by the gate's own limit
  still says where the time went. At the end, the slowest classes with their times, and the total.
- Lost progress is told apart from slow work: a worker whose current test has made no progress for STALL seconds (AIHUB_TEST_STALL,
  default 240) is stopped and that test is reported as an error naming it ("no progress for 240 s in ..."), and the rest of its class
  is put back in the queue for another worker. Slow but moving work is never stopped by this.
- The suite has a budget of its own (AIHUB_TEST_BUDGET, default 540 seconds, under the gate's 600): when it runs out, the workers are
  stopped and one error lists the tests that never ran and what each worker was in, so the gate fails with a reason, not a timeout.
- A worker's own printing goes to a log file of its own; the end of it is shown for a worker that failed or was stopped.
- AIHUB_TEST_WORKERS=1, or AIHUB_TEST_SERIAL=1, runs the suite the old way, in one process.

Workers talk to the parent over a pipe of their own (one JSON line per event), so the tests' own printing never mixes with results."""
import json, os, selectors, subprocess, sys, tempfile, time, traceback, unittest

__unittest = True   # unittest leaves this module's frames out of tracebacks: a replayed failure shows only the worker's own traceback

HEARTBEAT = 30
STALL = int(os.environ.get('AIHUB_TEST_STALL') or 240)
BUDGET = int(os.environ.get('AIHUB_TEST_BUDGET') or 540)
WORKER_ENV = 'AIHUB_TEST_WORKER_FD'
# Classes that spend their time in processes of their own (the client and updater suites, a PostgreSQL standby), with their seconds in one
# process (a cloud copy, Dec 20, 2026). They go out first; every other class goes out in the order a one-process run takes them
# (unittest's: by name), so each worker runs its classes in that same order and sees no state left by a class that would have come later.
KNOWN_COST = {**{f'LinuxClient{n}Tests': 40 for n in range(1, 7)}, 'UpdaterSuiteTests': 32, 'PgStandbyTests': 16}


def workers_wanted(env=os.environ):
    if env.get('AIHUB_TEST_SERIAL') == '1': return 1
    try: n = int(env.get('AIHUB_TEST_WORKERS') or 0)
    except ValueError: n = 0
    if n <= 0: n = max(2, min(6, os.cpu_count() or 2))
    return max(1, min(16, n))


def module_classes(module, loader):
    """{name in the module: [test ids]} of each test class the loader would run from it, as loadTestsFromModule finds them."""
    out = {}
    for name in dir(module):
        obj = getattr(module, name)
        if isinstance(obj, type) and issubclass(obj, unittest.TestCase) and obj is not _Reported:
            ids = [t.id() for t in loader.loadTestsFromTestCase(obj)]
            if ids: out[name] = ids
    return out


def plan(classes, cost=KNOWN_COST):
    """Class names in the order they go out: the known long, self-contained ones first (longest first), then the rest in one-process order."""
    first = sorted((n for n in classes if n in cost), key=lambda n: -cost[n])
    return first + [n for n in classes if n not in cost]


class _Reported(unittest.TestCase):
    """One test a worker ran, replayed into the parent's result with its outcome and its own traceback text."""
    def __init__(self, test_id, outcome, text, seconds):
        super().__init__('runTest'); self._id = test_id; self._said = outcome; self._text = text; self._seconds = seconds   # never _outcome: TestCase.run uses it
    def id(self): return self._id
    def __str__(self):
        if self._id.startswith(('setUp', 'tearDown')): return self._id   # setUpClass (hub_tests.x_cases.XTests)
        head, _, name = self._id.rpartition('.')
        return f'{name} ({head})'
    def shortDescription(self): return None
    def runTest(self):
        if self._said == 'skip': self.skipTest(self._text)
        if self._said == 'fail': raise self.failureException(self._text)
        if self._said == 'error': raise _WorkerError(self._text)


class _WorkerError(Exception):
    pass


class _Worker:
    def __init__(self, n, root, module='test_hub', path=None):
        self.n = n; self.log = open(os.path.join(root, f'worker-{n}.log'), 'w+b')
        r, w = os.pipe()
        env = dict(os.environ, **{WORKER_ENV: str(w), 'AIHUB_TEST_MODULE': module})
        if path: env['PYTHONPATH'] = os.pathsep.join([path, os.getcwd()] + ([env['PYTHONPATH']] if env.get('PYTHONPATH') else []))
        self.proc = subprocess.Popen([sys.executable, '-m', 'hub_tests.parallel', 'worker'], stdin=subprocess.PIPE, stdout=self.log,
                                     stderr=subprocess.STDOUT, pass_fds=(w,), env=env, cwd=os.getcwd())
        os.close(w)
        self.pipe = os.fdopen(r, 'rb', buffering=0); self.buf = b''
        self.cls = None; self.left = []; self.current = None; self.since = time.monotonic(); self.done = False; self.ready = False
        self.class_error = False

    def give(self, name, ids):
        self.cls = name; self.left = list(ids); self.current = None; self.since = time.monotonic()
        self.proc.stdin.write((name + '\n').encode()); self.proc.stdin.flush()

    def stop(self):
        try: self.proc.stdin.close()
        except OSError: pass
        try: self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill(); self.proc.wait()

    def kill(self):
        try: self.proc.kill()
        except OSError: pass
        self.proc.wait()

    def tail(self, n=40):
        self.log.flush(); self.log.seek(0)
        lines = self.log.read().decode('utf-8', 'replace').splitlines()
        return '\n'.join(lines[-n:])


class ParallelSuite(unittest.TestSuite):
    """The whole suite, run by worker processes. Built by test_hub.load_tests."""
    def __init__(self, tests, classes, workers, budget=None, stall=None, module='test_hub', path=None):
        super().__init__([tests]); self._tests_all = tests; self.classes = classes; self.workers = workers
        self.budget = budget or BUDGET; self.stall = stall or STALL; self.module = module; self.path = path

    def countTestCases(self): return self._tests_all.countTestCases()

    def run(self, result, debug=False):
        classes = self.classes
        order = plan(classes)
        total = sum(len(v) for v in classes.values())
        start = time.monotonic(); deadline = start + self.budget; BUDGET_, STALL_ = self.budget, self.stall
        root = tempfile.mkdtemp(prefix='aihub-tests-')
        say = lambda s: print(f'[tests] {s}', file=sys.stderr, flush=True)
        say(f'{total} tests in {len(classes)} classes on {self.workers} workers; budget {BUDGET_} s, a test with no progress for {STALL_} s is stopped')
        sel = selectors.DefaultSelector(); pool = []
        queue = [(n, classes[n]) for n in order]
        class_time = {}; done = 0; last_beat = start; extra = []
        def spawn(i):
            w = _Worker(i, root, self.module, self.path); sel.register(w.pipe, selectors.EVENT_READ, w); pool.append(w); return w
        for i in range(min(self.workers, len(queue)) or 1): spawn(i)
        def feed(w):
            if queue:
                name, ids = queue.pop(0); w.give(name, ids)
            else:
                w.cls = None
        def report(test_id, outcome, text, secs):
            nonlocal done
            done += 1
            _Reported(test_id, outcome, text, secs).run(result)
        try:
            while True:
                busy = [w for w in pool if not w.done]
                if not busy: break
                if not queue and all(w.cls is None for w in busy): break
                now = time.monotonic()
                if now >= deadline:
                    where = '; '.join(f'worker {w.n} in {w.current or w.cls}' for w in busy if w.cls)
                    never = [t for _, ids in queue for t in ids] + [t for w in busy for t in w.left]
                    for w in busy: w.kill(); w.done = True
                    extra.append(('budget', f'The suite ran out of its {BUDGET_} s budget after {round(now - start)} s with {len(never)} tests not run. '
                                            f'Still running: {where or "nothing"}. Not run: ' + ', '.join(never[:60]) + (' ...' if len(never) > 60 else '')))
                    say(f'budget of {BUDGET_} s used up: {done}/{total} done; {where}')
                    queue.clear(); break
                for key, _ in sel.select(timeout=1):
                    w = key.data
                    chunk = w.pipe.read(65536)
                    if not chunk:
                        sel.unregister(w.pipe); w.proc.poll()
                        if w.cls and w.left:   # the worker died inside a class: say so for the test it was in, put the rest back
                            first = w.current or w.left[0]
                            report(first, 'error', f'Worker {w.n} exited (code {w.proc.returncode}) during this test. End of its output:\n{w.tail()}', 0)
                            rest = [t for t in w.left if t != first]
                            if rest: queue.insert(0, (w.cls, rest))
                        w.done = True; w.cls = None
                        if queue: spawn(len(pool))
                        continue
                    w.buf += chunk
                    while b'\n' in w.buf:
                        line, w.buf = w.buf.split(b'\n', 1)
                        ev = json.loads(line)
                        w.since = time.monotonic()
                        if ev['e'] == 'ready': w.ready = True; feed(w)
                        elif ev['e'] == 'start': w.current = ev['id']
                        elif ev['e'] == 'test':
                            if ev['id'] in w.left: w.left.remove(ev['id'])
                            report(ev['id'], ev['outcome'], ev.get('text', ''), ev.get('s', 0)); w.current = None
                        elif ev['e'] == 'done':   # a test whose subtests failed: already reported through them
                            if ev['id'] in w.left: w.left.remove(ev['id'])
                        elif ev['e'] == 'class':
                            class_time[ev['name']] = ev['s']
                            if not w.class_error:
                                for t in list(w.left): report(t, 'error', f'Worker {w.n} did not report this test (class {ev["name"]} ended).', 0)
                            w.left = []; w.class_error = False; feed(w)
                        elif ev['e'] == 'module_error':
                            extra.append((ev['name'], ev['text'])); w.class_error = True
                now = time.monotonic()
                for w in pool:   # lost progress: one test stuck for STALL seconds; slow but moving work is left alone
                    if w.done or not w.cls or now - w.since < STALL_: continue
                    stuck = w.current or (w.left[0] if w.left else w.cls)
                    say(f'worker {w.n}: no progress for {round(now - w.since)} s in {stuck}; stopping it')
                    sel.unregister(w.pipe); w.kill(); w.done = True
                    report(stuck, 'error', f'No progress for {round(now - w.since)} s in this test (worker {w.n} stopped). End of its output:\n{w.tail()}', 0)
                    rest = [t for t in w.left if t != stuck]
                    if rest: queue.insert(0, (w.cls, rest))
                    w.cls = None
                    if queue: spawn(len(pool))
                if now - last_beat >= HEARTBEAT:
                    last_beat = now
                    say(f'{done}/{total} done after {round(now - start)} s; ' + '; '.join(f'worker {w.n}: {w.current or w.cls}' for w in pool if not w.done and w.cls))
        finally:
            for w in pool:
                if not w.done: w.stop()
        for name, text in extra:
            _Reported(f'hub_tests.parallel.{name}', 'error', text, 0).run(result)
        slow = sorted(class_time.items(), key=lambda kv: -kv[1])[:15]
        say(f'{done}/{total} done in {round(time.monotonic() - start, 1)} s on {len(pool)} workers. Slowest classes: ' +
            ', '.join(f'{n} {s:.1f} s' for n, s in slow))
        if not result.wasSuccessful():
            for w in pool:
                if w.proc.returncode: say(f'worker {w.n} ended with code {w.proc.returncode}; end of its output:\n{w.tail()}')
        for w in pool:
            for f in (w.log, w.pipe, w.proc.stdin):
                try: f.close()
                except (OSError, ValueError): pass
        import shutil
        shutil.rmtree(root, ignore_errors=True)
        return result


def _send(fd, **ev):
    os.write(fd, (json.dumps(ev) + '\n').encode())


class _Relay(unittest.TestResult):
    """A worker's result: each test's outcome goes to the parent as soon as it ends."""
    def __init__(self, fd):
        super().__init__(); self.fd = fd; self.t0 = 0; self.sent = set()
    def startTest(self, test):
        super().startTest(test); self.t0 = time.monotonic(); _send(self.fd, e='start', id=test.id())
    def stopTest(self, test):
        super().stopTest(test)
        if test.id() not in self.sent: _send(self.fd, e='done', id=test.id())
    def _out(self, test, outcome, text=''):
        self.sent.add(test.id())
        _send(self.fd, e='test', id=test.id(), outcome=outcome, text=text, s=round(time.monotonic() - self.t0, 3))
    def addSuccess(self, test): super().addSuccess(test); self._out(test, 'ok')
    def addFailure(self, test, err): super().addFailure(test, err); self._out(test, 'fail', self._exc_info_to_string(err, test))
    def addError(self, test, err):
        super().addError(test, err)
        if isinstance(test, unittest.suite._ErrorHolder): _send(self.fd, e='module_error', name=str(test), text=self._exc_info_to_string(err, test))
        else: self._out(test, 'error', self._exc_info_to_string(err, test))
    def addSkip(self, test, reason): super().addSkip(test, reason); self._out(test, 'skip', reason)
    def addExpectedFailure(self, test, err): super().addExpectedFailure(test, err); self._out(test, 'ok')
    def addUnexpectedSuccess(self, test): super().addUnexpectedSuccess(test); self._out(test, 'fail', 'unexpected success')
    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:   # a failed subtest fails its test in a serial run too
            kind = 'fail' if issubclass(err[0], test.failureException) else 'error'
            _send(self.fd, e='test', id=subtest.id(), outcome=kind, text=self._exc_info_to_string(err, test), s=0)


def _one_person_again(test_hub):
    """The classes share one database. One that ends with the hub still for several people would fail whichever class its worker runs next."""
    store = getattr(test_hub, 'store', None)
    try:
        if store and store.teamwork_settings()['mode'] != 'single': store.hub_mode_set('single', confirm=True)
    except Exception: pass   # a class that puts another database in its place: the next one's own setUp says what is wrong


class _CleanStart:
    """The hub's database as the import left it, put back before each class (hub 1.290.0): what a class leaves behind (people, keys, waiting tasks,
    settings) is gone for the next one. Which class ran before which changes with every run, so what was left failed another test now and then,
    on the deploy gate and not on the computer that wrote it. SQLite only: on PostgreSQL the classes share one database as before."""
    def __init__(self, test_hub):
        self.saved = None
        try:
            from hubstore import db
            if db.PG or not hasattr(test_hub, 'store'): return
            import sqlite3
            self.db = db; self.path = str(db.DB); self.saved = sqlite3.connect(':memory:')
            self._copy(self.path, None)
        except Exception as e:
            print(f'no clean start between classes: {e}', file=sys.stderr); self.saved = None

    def _copy(self, source, target):
        import sqlite3
        c = sqlite3.connect(source or target, timeout=60)
        try: c.backup(self.saved) if source else self.saved.backup(c)
        finally: c.close()

    def again(self):
        """Put it back, in the same file, and let every cache that goes by the database's writes read again."""
        if self.saved is None: return
        if str(self.db.DB) != self.path: return   # a class left another database in its place: not ours to write to
        self.db.close_cached(); self._copy(None, self.path); self.db.close_cached(); self.db._bump_write_seq()


def worker():
    """Run the classes the parent names on stdin, one at a time, in this process's own copy of the suite."""
    fd = int(os.environ[WORKER_ENV])
    os.environ['AIHUB_TEST_IN_WORKER'] = '1'
    import importlib
    test_hub = importlib.import_module(os.environ.get('AIHUB_TEST_MODULE') or 'test_hub')
    loader = unittest.TestLoader(); clean = _CleanStart(test_hub); ran = False
    _send(fd, e='ready')
    for line in sys.stdin:
        name = line.strip()
        if not name: continue
        t0 = time.monotonic()
        try:
            if ran: clean.again()
            ran = True
            loader.loadTestsFromTestCase(getattr(test_hub, name)).run(_Relay(fd))
        except Exception:
            _send(fd, e='module_error', name=name, text=traceback.format_exc())
        _one_person_again(test_hub)
        sys.stdout.flush(); sys.stderr.flush()
        _send(fd, e='class', name=name, s=round(time.monotonic() - t0, 3))


if __name__ == '__main__' and sys.argv[1:] == ['worker']:
    worker()
