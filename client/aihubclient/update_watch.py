"""A client that updated itself watches over the new version (client aihub-1.98.0, hub 1.265.0; docs/updates-by-themselves.md).

Every update names in .client-trial/state.json beside aihub.py what it replaces before it replaces anything (their old copies are in .client-versions/<version>/): one that
is cut off half way is taken back by the next start (aihub.py install_whole, and the guard at its top, which needs no other module). One that the hub asked for (or
agent.json "auto_update") then opens a trial there. From then on:
- the guard counts each start of the receiver. The fourth without a good end (the tenth, when they got through to the hub) means that the new version does not run here: the
  files of the version before come back and that program goes on. A start beside a receiver that runs already, one that a stop signal ended, and one while the hub is away
  or turns the key away (every agent paused) say nothing against it. While on trial the receiver never ends with code 0 by itself, so that whoever starts it does it again;
- the same happens after three faults of the program itself (not an outage, not a failed task), and when it did not check in for 25 minutes although the hub's address answers;
- 10 minutes after the first check-in, with no fault of its own, the trial is over: 'good'.
The hub is told with the next check-in (device_info: update). A version that did not work here is not taken again by "auto_update"; a press in the portal, `aihub.py update`
and the next version are. An update by hand opens no trial: somebody is there to see it.

keep() is for a receiver that nothing starts again (Windows, or one started by hand): the old process gives the lock free, starts the new program and stays as its small
keeper. On Windows a program that replaces itself (os.execv) ends while its lock still stands and nobody starts the next one; that is why updates left Windows out."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

DIR = '.client-trial'
WAIT = 1500      # seconds in which the hub's address answers and this program does not check in (the hub waits 30 minutes, so it hears of the way back first)
GOOD = 600       # seconds after the first check-in without a fault of its own
STARTS = 3       # starts without a good end; the next one brings the version before back
FAULTS = 3
PAUSE = 30       # between two starts by the keeper
AGAIN = 75       # the exit code that asks the keeper for the next start
KEPT = 'AIHUB_KEPT_BY'
BY_ITSELF = ('update-round', 'auto-worker-update')   # who queued the task: the hub, without a press (hubstore/client_rounds.py, worker_deploy.py)
OWN = (NameError, AttributeError, TypeError, ImportError, KeyError, IndexError)   # a task that fails with one of these failed because of this program
_AT = [None, 0]  # when this process first reached the hub (monotonic), or began to count again after a fault; its faults, should the disk be full


class Again(BaseException):
    """Out of the receiver's loop: give the lock free, then have this program started anew."""


def place(here):
    return Path(here) / DIR / 'state.json'


def read(here):
    try:
        got = json.loads(place(here).read_text(encoding='utf-8'))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def opened(config):
    """The words with which a new version is watched (aihub.py install_whole puts them beside the names of the files)."""
    return dict(config=str(config), starts=0, through=0, reached=0, faults=0, wait=WAIT, good=GOOD, most=STARTS)


def mine(hub):
    """(folder, state) while the program that runs now is the one on trial for this receiver, else (folder, None)."""
    here = Path(hub.__file__).resolve().parent; state = read(here)
    ours = state.get('state') == 'trying' and state.get('version') == hub.CLIENT and state.get('config') == str(hub.CONFIG.resolve())
    return here, state if ours else None


def said(hub):
    """For device_info: "state|version|the one before|when|why", at most 200 characters; '' when there is nothing to say."""
    state = read(Path(hub.__file__).resolve().parent)
    now = state.get('was') if state.get('state') == 'back' else state.get('version')
    if state.get('state') not in ('trying', 'good', 'back') or now != hub.CLIENT or state.get('config') != str(hub.CONFIG.resolve()):
        return ''
    return '|'.join(str(state.get(k, '')).replace('|', '/') for k in ('state', 'version', 'was', 'at', 'why'))[:200]


def refused(hub, version):
    """Whether this version was tried here by itself and did not work."""
    state = read(Path(hub.__file__).resolve().parent)
    return state.get('state') == 'back' and state.get('version') == version


def reached(hub, once=False):
    """After a check-in that worked: the 10 minutes begin. A receiver that is started for one look each time (agent --once) counts them from the update."""
    here, state = mine(hub)
    if not state:
        return
    if once:
        if time.time() - float(state.get('at') or 0) >= float(state.get('good', GOOD)):
            _good(hub, here, state)
        else:
            put(hub, starts=0)   # the ones that did not get through are counted in a row
        return
    hub._TRIAL['reached'] = True   # also where the disk is full and the next line cannot be kept
    if not state.get('reached'):
        put(hub, reached=int(time.time()))
    if _AT[0] is None:
        _AT[0] = time.monotonic()


def turned_away(hub, error):
    """A check-in that the hub itself refused, for a reason that no version of this program can change (every agent or this key is paused, the person is disabled): the new
    version got through, so the 25 minutes begin again. A refusal of the key or the fingerprint does not count: a version that sends a wrong one is broken."""
    answer = getattr(error, '__cause__', None)
    if getattr(answer, 'code', 0) in (401, 403) and not str(error).startswith('HTTP Error') and not any(w in str(error) for w in ('Authentication required', 'fingerprint')) and mine(hub)[1]:
        hub._TRIAL['refused'] = True; hub._trial_uncount()


def put(hub, **words):
    """Change these words of the trial. False on a disk that takes nothing: a check-in or a task must not fail because of that."""
    try:
        return bool(hub._trial_set(**words))
    except OSError:
        return False


def _good(hub, here, state):
    if not put(hub, state='good', at=int(time.time())):
        return False   # the next look tries again
    _AT[:] = [None, 0]
    hub._trial_bases()
    hub.log(f"AI Hub: {state['version']} works here")
    return True


def tick(hub):
    """At each look of the receiver: whether 10 minutes went by without a fault. True: just now."""
    here, state = mine(hub) if _AT[0] is not None else (None, None)
    if not state or time.monotonic() - _AT[0] < float(state.get('good', GOOD)):
        return False
    return _good(hub, here, state)


def fault(hub, error):
    """A fault of this program itself. The 10 minutes begin again; the third brings the version before back."""
    here, state = mine(hub)
    if not state:
        return
    if _AT[0] is not None:
        _AT[0] = time.monotonic()
    _AT[1] = max(_AT[1], int(state.get('faults') or 0)) + 1; put(hub, faults=_AT[1])
    if _AT[1] >= FAULTS:
        hub.trial_back(f'it failed {FAULTS} times: ' + ' '.join((str(error) or repr(error)).split())[:90])


def in_service(hub):
    """Whether systemd starts this receiver again when it ends (Linux; aihub.py install agent)."""
    if not sys.platform.startswith('linux'):
        return False
    try:
        leaves = [line.rsplit('/', 1)[-1].strip() for line in hub.CGROUP_FILE.read_text().splitlines()]
    except OSError:
        return False
    return any(leaf.startswith('aihub') and leaf.endswith('.service') for leaf in leaves)


def keep(hub, argv=None):
    """The keeper: start the receiver, and start it again while a version is on trial (whatever it ended with, but for a stop signal) or it asks for that. Ends with the
    receiver's own code."""
    import signal
    argv = argv or [sys.executable, *sys.argv]; here = Path(hub.__file__).resolve().parent
    more = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}   # CREATE_NO_WINDOW
    child = [None]

    def end(number, frame):
        if child[0] and child[0].poll() is None:
            child[0].terminate()
        sys.exit(0)
    for name in ('SIGTERM', 'SIGHUP'):   # who ends the keeper means the receiver
        if hasattr(signal, name) and signal.getsignal(getattr(signal, name)) != signal.SIG_IGN:   # started with nohup: a closed terminal ends nothing
            signal.signal(getattr(signal, name), end)
    while True:
        child[0] = subprocess.Popen(argv, env={**os.environ, KEPT: str(os.getpid())}, **more)
        try:
            code = child[0].wait()
        except KeyboardInterrupt:   # Ctrl+C reached both
            child[0].wait(); return 0
        if code == AGAIN:
            continue
        if code not in (-15, -2) and read(here).get('state') in ('trying', 'installing', 'putting'):   # SIGTERM, SIGINT: somebody stopped it
            hub.log(f'AI Hub: the receiver ended with {code}; starting it again'); time.sleep(PAUSE); continue
        return code
