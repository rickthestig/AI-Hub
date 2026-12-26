"""Whether a tool server changed its tools after somebody said yes to it (client aihub-1.99.0; tool_list.py, docs/tools-and-permissions.md).

A server says what its tools are each time an agent starts it, and an agent does what those descriptions say. So `aihub.py tools check`, typed here or once a
week where `tools check --weekly on` was typed here, starts every server of the list that is in force on this computer the way the agents do, asks for its
tools and stops it. Kept are the tools' names and a hash of what each one says and takes (tools/seen.json), never the words. The first look is what counts as
allowed; later ones say which tools are new, gone or worded anew. Nothing is blocked by itself: that is for the person to decide."""
import contextlib
import hashlib
import json
import os
import queue
import subprocess
import threading
import time
import urllib.error
import urllib.request

from . import tool_list as tl

WAIT = 60                # seconds for one server to start and answer (npx may have to fetch it first)
ANSWER = 8 << 20
TOOLS = 2000
WEEK = 7 * 86400
VERSION = '2025-06-18'
ASK = {'protocolVersion': VERSION, 'capabilities': {}, 'clientInfo': {'name': 'ai-hub-check', 'version': '1'}}


def _file(hub):
    return tl.box(hub) / 'seen.json'


def _seen(hub):
    try:
        got = hub.load(_file(hub))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _of(server):
    """What a yes was given to: another command or address begins anew."""
    return hashlib.sha256(json.dumps({k: server.get(k) for k in ('command', 'args', 'url')}, sort_keys=True).encode()).hexdigest()[:16]


def _tools(answer, into):
    """Read one tools/list answer. Returns where the next one begins, or ''."""
    if not isinstance(answer, dict) or not isinstance(answer.get('tools'), list):
        raise RuntimeError('it did not say what its tools are')
    for t in answer['tools']:
        name = t.get('name') if isinstance(t, dict) else None
        if isinstance(name, str) and name and len(into) < TOOLS:
            name = ''.join(c if c.isprintable() else '?' for c in name)[:100]
            into[name] = hashlib.sha256(json.dumps({k: v for k, v in t.items() if k != '_meta'}, sort_keys=True, ensure_ascii=False).encode('utf-8', 'replace')).hexdigest()[:16]
    more = answer.get('nextCursor')
    return more if isinstance(more, str) else ''


def _stdio(words, env):
    """The tools of a server that is started here."""
    extra = {'creationflags': 0x08000000} if os.name == 'nt' else {'start_new_session': True}
    p = subprocess.Popen(words, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, **extra)
    lines, until = queue.Queue(1000), time.monotonic() + WAIT

    def read():
        with contextlib.suppress(OSError, ValueError):
            while True:
                line = p.stdout.readline(ANSWER)
                lines.put(line, timeout=WAIT)
                if not line:
                    return
    threading.Thread(target=read, daemon=True).start()

    def say(d):
        p.stdin.write(json.dumps(dict(jsonrpc='2.0', **d)).encode() + b'\n')
        p.stdin.flush()

    def answer(id):
        while True:
            try:
                line = lines.get(timeout=max(0.01, until - time.monotonic()))
            except queue.Empty:
                raise RuntimeError('it did not answer in time') from None
            if not line:
                raise RuntimeError('it ended before it answered')
            with contextlib.suppress(ValueError, RecursionError):
                d = json.loads(line)
                if isinstance(d, dict) and d.get('id') == id and ('result' in d or 'error' in d):
                    return _result(d)
    try:
        say(dict(id=1, method='initialize', params=ASK))
        answer(1)
        say(dict(method='notifications/initialized'))
        out, more, n = {}, '', 1
        while n < 50:
            n += 1
            say(dict(id=n, method='tools/list', params={'cursor': more} if more else {}))
            more = _tools(answer(n), out)
            if not more:
                break
        return out
    except OSError as e:
        raise RuntimeError('it ended before it answered') from e
    finally:
        _end(p)


def _end(p):
    """The server and what it started."""
    with contextlib.suppress(OSError):
        p.stdin.close()
    with contextlib.suppress(subprocess.TimeoutExpired):
        p.wait(2)
    if os.name == 'nt':
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    else:
        import signal
        for sig in (signal.SIGTERM, signal.SIGKILL):
            with contextlib.suppress(OSError):
                os.killpg(p.pid, sig)
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.wait(2)
    with contextlib.suppress(OSError):
        p.stdout.close()


def _result(d):
    if 'error' in d:
        raise RuntimeError('it answered with an error')
    return d['result']


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None   # a key goes to the address that was said yes to and nowhere else


def _http(url, key):
    opener, session, out, more, n = urllib.request.build_opener(_Stay), '', {}, '', 0

    def post(d, id=None):
        nonlocal session
        head = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream', 'MCP-Protocol-Version': VERSION,
                **({'Authorization': 'Bearer ' + key} if key else {}), **({'Mcp-Session-Id': session} if session else {})}
        try:
            with opener.open(urllib.request.Request(url, json.dumps(dict(jsonrpc='2.0', **d, **({'id': id} if id else {}))).encode(), head), timeout=WAIT) as r:
                session = r.headers.get('Mcp-Session-Id') or session
                if id is None:
                    return None
                got, until = b'', time.monotonic() + WAIT
                if 'event-stream' not in (r.headers.get('Content-Type') or ''):
                    return _result(json.loads(r.read(ANSWER)))
                while len(got) < ANSWER and time.monotonic() < until:
                    line = r.readline(ANSWER)
                    if line.startswith(b'data:'):
                        got += line[5:].strip()
                    elif not line.strip() and got:
                        with contextlib.suppress(ValueError):
                            d = json.loads(got)
                            if isinstance(d, dict) and d.get('id') == id:
                                return _result(d)
                        got = b''
                    if not line:
                        break
                raise RuntimeError('it did not answer')
        except urllib.error.HTTPError as e:
            raise RuntimeError('it wants a sign-in or a key' if e.code in (401, 403) else f'it answered with status {e.code}') from None
        except (OSError, ValueError, AttributeError) as e:
            raise RuntimeError('it cannot be reached') from e
    post(dict(method='initialize', params=ASK), 1)
    post(dict(method='notifications/initialized'))
    while n < 50:
        n += 1
        more = _tools(post(dict(method='tools/list', params={'cursor': more} if more else {}), n + 1), out)
        if not more:
            break
    return out


def _ask(hub, s):
    from . import secrets_local as sl
    rec, add = sl.load(hub), {}
    for name in s.get('keys') or ([s['token']] if s.get('token') else []):
        e = rec['names'].get(name)
        v = sl.value_of(hub, name, e) if e and sl.allowed(e, tl.FOR + s['name']) else os.environ.get(name) if s.get('url') else None
        if not v:
            raise RuntimeError(f'{name} is not on this computer' if s.get('keys') else f'the variable {name} is not set in this terminal')
        add[name] = v
    if s.get('url'):
        return _http(s['url'], add.get(s.get('token') or ''))
    try:
        return _stdio(tl._windows([tl._home(w) for w in (s['command'], *s['args'])]), {**os.environ, **add})
    except (OSError, tl.Broken) as e:
        raise RuntimeError('it cannot be started: ' + (os.strerror(e.errno).lower() if getattr(e, 'errno', None) else str(e))) from e


def differs(was, now):
    return dict(added=sorted(set(now) - set(was)), gone=sorted(set(was) - set(now)), reworded=sorted(n for n in now if n in was and now[n] != was[n]))


def news(hub):
    """For the hub's page: [{server, added, gone, reworded, at}] of the servers in force here whose tools are not those that were allowed."""
    if not tl.box(hub).is_dir():
        return []
    seen, out = _seen(hub), []
    for s in tl.in_force(tl.load_state(hub)):
        r = seen.get(s['name'])
        if isinstance(r, dict) and r.get('of') == _of(s) and any((r.get('new') or {}).values()):
            out.append(dict(server=s['name'], at=r.get('at') or 0, **{k: [x for x in r['new'].get(k, [])][:30] for k in ('added', 'gone', 'reworded')}))
    return out


def words(new):
    return '; '.join(f'{label}: ' + ', '.join(tl.shown(x) for x in new[k][:20]) + (f' and {len(new[k]) - 20} more' if len(new[k]) > 20 else '')
                     for k, label in (('added', 'new'), ('gone', 'gone'), ('reworded', 'worded anew')) if new[k])


def cmd_check(hub, ok=False, quiet=False):
    say = (lambda *a, **k: None) if quiet else print
    if ok:
        from . import answers
        answers.by_a_person()
    servers = tl.in_force(tl.load_state(hub))
    if not servers:
        say('No server of the hub\'s list is in force on this computer: aihub.py tools apply')
        return
    seen, failed = _seen(hub), 0
    for s in servers:
        name = s['name']
        say(f'{name} ...', end=' ', flush=True)
        try:
            now = _ask(hub, s)
        except RuntimeError as e:
            failed += 1
            say(f'not looked at: {tl.shown(e)}')
            continue
        r = seen.get(name) if isinstance(seen.get(name), dict) and seen[name].get('of') == _of(s) and isinstance(seen[name].get('tools'), dict) else None
        if r is None or ok:
            seen[name] = dict(of=_of(s), tools=now, new={}, at=time.time())
            say(f"{len(now)} tool{'' if len(now) == 1 else 's'}, remembered as allowed")
            continue
        new = differs(r['tools'], now)
        changed = any(new.values())
        if new != r.get('new'):
            r['at'] = time.time()
        r['new'] = new if changed else {}
        say(f'The tools of {name} changed since you allowed them. ' + words(new) if changed else f"{len(now)} tool{'' if len(now) == 1 else 's'}, as they were allowed")
        if changed and quiet:
            hub.log(f'Tools and permissions: the tools of {name} changed since they were allowed. {words(new)}')
    known = {s['name'] for s in servers}
    tl.box(hub).mkdir(mode=0o700, parents=True, exist_ok=True)
    hub.save(_file(hub), {**{k: v for k, v in seen.items() if k in known}, '': dict(at=time.time())})
    if any(r['server'] for r in news(hub)):
        say('\nAgents use them as they are now. If that is right: aihub.py tools check --ok. If not, take the server out of the list on the hub, or out of this computer: aihub.py tools undo')
    if not quiet and failed:
        say(f'\n{failed} could not be looked at. Nothing is known of them.')
    with contextlib.suppress(Exception):
        tl.report(hub, True)


def weekly(hub):
    """From the receiver: in a process of its own, since a server may take a minute to start."""
    last = _seen(hub).get('')
    if time.time() - ((last or {}).get('at') or 0) < WEEK or not tl.in_force(tl.load_state(hub)):
        return
    tl.box(hub).mkdir(mode=0o700, parents=True, exist_ok=True)
    hub.save(_file(hub), {**_seen(hub), '': dict(at=time.time())})   # first, so that one that fails is not started at every look
    hub.receiver_spawn(hub.receiver_argv('tools', 'check', '--quiet'))
