"""Passing a preview on to another device (client aihub-1.94.0, hub 1.246.0; docs/open-previews.md).

A preview (docker_deploy.py) listens only on 127.0.0.1 here. When this computer's owner turned it on (`aihub.py deploys previews on`, agent.json
"deploys": {"previews": true}; the hub cannot) and a preview is set up here, the receiver keeps one waiting call open to the hub. It comes back with
requests people make to a preview they opened, this computer asks the container and sends each answer back. The call goes out from here, so nothing
on this computer or its router is opened.

What a request can reach is decided here, not by the hub: 127.0.0.1 alone, and there only a port that Docker says a preview's own container
publishes now (_place). The hub names a preview by its project and service; a name that is not a preview in agent.json is turned away. No redirect
is followed, no other address is ever used, and a request says only its method, path, headers and body. Limits: for each preview WORKERS requests
at once, STREAMS of them event streams, so that one whose app hangs holds up no other; ANSWER_MAX bytes and HEAD_WAIT seconds each."""
import base64
import http.client
import json
import queue
import secrets
import socket
import ssl
import threading
import time
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WORKERS, STREAMS = 8, 3   # for one preview
ANSWER_MAX, PART = 25 << 20, 512 << 10
HEAD_WAIT, WAIT_TIMEOUT, SEND_TIMEOUT = 40, 32, 60   # the hub answers a waiting call within 25
PORTS_KEPT = 15   # seconds a look at the containers' ports counts
METHODS = ('GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS')
TEXT = ('text/', 'application/json', 'application/javascript', 'application/xml', 'image/svg+xml', 'application/xhtml+xml', 'application/manifest+json')
_LINE = [None]
_PORTS = {}   # project -> (when, [(service, port)])
_LOCK = threading.Lock()
_LOOKS = {}   # project -> the lock of a look at its ports: a slow Docker holds up that preview alone


def allowed(conf):
    d = conf.get('deploys') if isinstance(conf, dict) else None
    return isinstance(d, dict) and d.get('docker') is True and d.get('previews') is True


def previews_here(conf):
    """{project: entry} of the previews set up on this computer."""
    out = {}
    for pid, entry in ((conf.get('projects') or {}) if isinstance(conf, dict) else {}).items():
        spec = entry.get('docker_stack') if isinstance(entry, dict) else None
        if isinstance(spec, dict) and spec.get('preview') is True and spec.get('stack') and entry.get('dir'):
            out[pid] = entry
    return out


def _published(hub, project, entry, again=False):
    """[(service, port)] that Docker says this preview's containers publish on 127.0.0.1 now."""
    with _LOCK:
        look = _LOOKS.setdefault(project, threading.Lock())
    with look:
        kept = _PORTS.get(project)
        if kept and not again and time.monotonic() - kept[0] < PORTS_KEPT:
            return kept[1]
        dd = hub.client_part('docker_deploy')
        root = Path(entry['dir']).expanduser()
        found = []
        for a in dd.preview_addresses(entry['docker_stack']['stack'], ['-f', str(root / '.aihub' / 'docker-preview.json')], cwd=root):
            address, _, service = a.partition(' (')
            u = urllib.parse.urlsplit(address)
            if u.hostname == '127.0.0.1' and u.port:
                found.append((service.rstrip(')'), u.port))
        _PORTS[project] = (time.monotonic(), found)
        return found


def _place(hub, conf, ask, again=False):
    """The port on 127.0.0.1 a request may go to, or None. The hub's port counts only when Docker names it for that service; after the container was
    started again it has another one, and then the service decides."""
    entry = previews_here(conf).get(ask.get('preview'))
    if not entry:
        return None
    here = _published(hub, ask['preview'], entry, again)
    if (ask.get('service'), ask.get('port')) in here:
        return ask['port']
    return next((port for service, port in here if service == ask.get('service')), None)


class Hub:
    """Calls to the hub over connections that stay open, one per thread: a page has many small files, and a new secure connection for each is slow."""

    AT = '/remote/preview-line/'   # aihub-1.99.0: talk_find.py waits at another one

    def __init__(self, hub):
        self.hub, self.local = hub, threading.local()

    def _connect(self, url):
        u = urllib.parse.urlsplit(url)
        secure = u.scheme == 'https'
        proxy = None if urllib.request.proxy_bypass(u.hostname or '') else urllib.request.getproxies().get(u.scheme)
        host, port = u.hostname, u.port or (443 if secure else 80)
        if proxy and secure:
            p = urllib.parse.urlsplit(proxy if '://' in proxy else 'http://' + proxy)
            c = http.client.HTTPSConnection(p.hostname, p.port or 8080, timeout=WAIT_TIMEOUT, context=ssl.create_default_context())
            who = {'Proxy-Authorization': 'Basic ' + base64.b64encode(f'{urllib.parse.unquote(p.username)}:{urllib.parse.unquote(p.password or "")}'.encode()).decode()} if p.username else {}
            c.set_tunnel(host, port, who)
            return c
        return http.client.HTTPSConnection(host, port, timeout=WAIT_TIMEOUT, context=ssl.create_default_context()) if secure else http.client.HTTPConnection(host, port, timeout=WAIT_TIMEOUT)

    def post(self, path, body, timeout):
        """(status, answer as a dict). The hub key goes to the hub's own address alone: a redirect is an error."""
        cfg = self.hub.load(self.hub.CONFIG)
        url = cfg['url'].rstrip('/')
        headers = {**self.hub.auth_headers(cfg), 'Content-Type': 'application/octet-stream'}
        for attempt in (0, 1):
            c, at = getattr(self.local, 'conn', None) or (None, '')
            used = c is not None and at == url
            if not used:
                c = self._connect(url)
                self.local.conn = (c, url)
            try:
                c.timeout = timeout
                if c.sock:
                    c.sock.settimeout(timeout)
                c.request('POST', urllib.parse.urlsplit(url).path + self.AT + path, body=body, headers=headers)
                r = c.getresponse()
                data = r.read()
                if r.will_close:
                    c.close()
                    self.local.conn = None
                try:
                    return r.status, json.loads(data or b'{}')
                except ValueError:
                    return r.status, {}
            except (http.client.HTTPException, OSError):
                c.close()
                self.local.conn = None
                if not used or attempt:   # one that had been open may have been closed meanwhile: once more on a new one
                    raise
        return 0, {}


class Lane:
    """One preview's own workers."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(WORKERS, thread_name_prefix='aihub-preview')
        self.streams = threading.BoundedSemaphore(STREAMS)


class Line(threading.Thread):
    def __init__(self, hub):
        super().__init__(daemon=True, name='aihub-preview-line')
        self.hub, self.http, self.lanes, self.lock = hub, Hub(hub), {}, threading.Lock()
        self.failed, self.batch = 0, ''
        self.word = secrets.token_hex(8)   # tells this program from another one with the same key: the hub hands out anew only what this one lost

    def conf(self):
        conf = self.hub.agent_settings()
        return conf if allowed(conf) and previews_here(conf) else None

    def lane(self, ask):
        """The workers of the preview a request names; every name that is no preview here shares one lane, where it is turned away."""
        here = previews_here(self.hub.agent_settings())
        name = ask.get('preview') if isinstance(ask.get('preview'), str) and ask.get('preview') in here else ''
        with self.lock:
            for gone in [p for p in self.lanes if p and p not in here]:
                self.lanes.pop(gone).pool.shutdown(wait=False)
            if name not in self.lanes:
                self.lanes[name] = Lane()
            return self.lanes[name]

    def run(self):
        try:
            while self.conf():
                pause = self.once()
                end = time.monotonic() + pause
                while time.monotonic() < end and self.conf():
                    time.sleep(min(5, max(0.05, end - time.monotonic())))
        except Exception as e:   # the receiver's next look starts a new one
            self.hub.log('Previews on other devices: ' + (str(e) or repr(e))[:200])
        finally:
            with self.lock:
                for lane in self.lanes.values():
                    lane.pool.shutdown(wait=False, cancel_futures=True)

    def once(self):
        """One waiting call. It names the last batch that arrived here, so that the hub hands one out again that was lost on its way. Returns the
        seconds to rest before the next."""
        try:
            status, got = self.http.post('wait', json.dumps({'got': self.batch, 'who': self.word}).encode(), WAIT_TIMEOUT)
        except (OSError, http.client.HTTPException):
            self.failed += 1
            return min(60, 2 ** min(self.failed, 6))
        if status != 200:   # a hub older than 1.246.0, a paused key, or a proxy's own answer
            self.failed += 1
            return 120 if status in (400, 403, 404, 405) else min(60, 2 ** min(self.failed, 6))
        self.failed = 0
        if isinstance(got.get('batch'), str):
            self.batch = got['batch']
        for ask in got.get('requests') or []:
            if isinstance(ask, dict) and isinstance(ask.get('id'), str):
                self.lane(ask).pool.submit(self.one, ask)
        again = got.get('again')
        return min(600, again) if type(again) in (int, float) and again > 0 else 0

    def send(self, ask, n, head=None, data=b'', last=False, cut=False):
        """One part. True while the hub still wants more."""
        d = {'n': n, 'last': last, **({'head': head} if head else {}), **({'cut': True} if cut else {})}
        if data and ask.get('text') and len(data) > 1024:
            z = zlib.compressobj(5, zlib.DEFLATED, 31)
            data, d['gz'] = z.compress(data) + z.flush(), True
        status, got = self.http.post('answer/' + urllib.parse.quote(ask['id'], safe=''), json.dumps(d).encode() + b'\n' + data, SEND_TIMEOUT)
        return status == 200 and not got.get('stop')

    def one(self, ask):
        try:
            why = self.pass_on(ask)
        except Exception as e:
            self.hub.log('A preview on another device: ' + repr(e)[:200])
            why = 'broken'
        if why:
            try:
                self.send(ask, 0, {'error': why}, last=True)
            except (OSError, http.client.HTTPException):
                pass

    def pass_on(self, ask):
        """Ask the container and send its answer back. Returns '' once an answer began, else why there is none."""
        conf = self.conf()
        if not conf:
            return 'off'
        method, path = ask.get('method'), ask.get('path')
        if method not in METHODS or not isinstance(path, str) or not path.startswith('/') or len(path) > 16000:
            return 'broken'
        c = resp = None
        for again in (False, True):
            port = _place(self.hub, conf, ask, again)
            if not port:
                if again:
                    return 'stopped'
                continue
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=HEAD_WAIT)
            try:
                c.connect()
                break
            except OSError:
                c.close()
                c = None
        if c is None:
            return 'stopped'
        try:
            body = base64.b64decode(ask.get('body') or '')
            c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            c.putheader('Host', f'127.0.0.1:{port}')
            c.putheader('Accept-Encoding', 'identity')
            c.putheader('Connection', 'close')
            for k, v in ask.get('headers') or []:
                if str(k).lower() not in ('host', 'connection', 'content-length', 'transfer-encoding', 'accept-encoding', 'upgrade'):
                    c.putheader('-'.join(p.capitalize() for p in str(k).split('-')), str(v))
            if body or method in ('POST', 'PUT', 'PATCH'):
                c.putheader('Content-Length', str(len(body)))
            c.endheaders(body or None)
            resp = c.getresponse()
        except socket.timeout:
            c.close()
            return 'slow'
        except (http.client.HTTPException, OSError, ValueError):
            c.close()
            return 'broken'
        try:
            return self.answer(ask, c, resp)
        finally:
            c.close()

    def answer(self, ask, c, resp):
        kind = (resp.headers.get('Content-Type') or '').lower()
        packed = (resp.headers.get('Content-Encoding') or '').lower().strip()
        if packed not in ('', 'identity', 'gzip', 'x-gzip', 'deflate'):
            return 'broken'
        if (resp.length or 0) > ANSWER_MAX:
            return 'large'
        ask['text'] = kind.startswith(TEXT)
        head = {'status': resp.status, 'headers': [[k, v] for k, v in resp.getheaders()]}
        unpack = zlib.decompressobj(47) if packed not in ('', 'identity') else None
        if kind.startswith('text/event-stream') and not unpack:
            streams = self.lane(ask).streams
            if not streams.acquire(blocking=False):
                return 'busy'
            try:
                return self.stream(ask, c, resp, head)
            finally:
                streams.release()
        n = total = 0
        held, since = [], time.monotonic()
        size = 0
        while True:
            try:
                data = resp.read1(65536)
            except (http.client.HTTPException, OSError):
                if n == 0:
                    return 'broken'
                self.send(ask, n, cut=True, last=True)
                return ''
            over = not data
            if unpack and data:
                data = unpack.decompress(data, ANSWER_MAX)
            total += len(data)
            if total > ANSWER_MAX or (unpack and unpack.unconsumed_tail):
                if n == 0:
                    return 'large'
                self.send(ask, n, cut=True, last=True)
                return ''
            held.append(data)
            size += len(data)
            while size >= PART or over or (size and time.monotonic() - since > 0.5):
                whole = b''.join(held)
                part, rest = whole[:PART], whole[PART:]
                last = over and not rest
                if not self.send(ask, n, head if n == 0 else None, part, last) or last:
                    return ''
                n, held, size, since = n + 1, [rest], len(rest), time.monotonic()

    def stream(self, ask, c, resp, head):
        """An event stream: each piece goes on as it comes, and a quiet one is asked about every 10 seconds, so that a closed page ends it."""
        ask['text'] = False
        pieces = queue.Queue(16)
        c.sock and c.sock.settimeout(None)
        sock = c.sock or getattr(getattr(resp.fp, 'raw', None), '_sock', None)
        if sock:
            sock.settimeout(None)

        def read():
            try:
                while True:
                    data = resp.read1(65536)
                    pieces.put(data)
                    if not data:
                        return
            except Exception:
                pieces.put(b'')
        threading.Thread(target=read, daemon=True, name='aihub-preview-stream').start()
        try:
            n = 0
            if not self.send(ask, n, head):
                return ''
            while self.conf():
                try:
                    data = pieces.get(timeout=10)
                    last = not data
                except queue.Empty:
                    data, last = b'', False
                while not last and pieces.qsize() and len(data) < PART - 65536:
                    more = pieces.get()
                    data, last = data + more, not more
                n += 1
                if not self.send(ask, n, None, data, last) or last:
                    return ''
            self.send(ask, n + 1, last=True)
            return ''
        finally:
            if sock:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            while not pieces.empty():
                pieces.get_nowait()


def tick(hub):
    """The receiver's look, every half minute: keep the waiting call going while a preview here may be passed on."""
    line = _LINE[0]
    if line and line.is_alive():
        return
    conf = hub.agent_settings()
    if allowed(conf) and previews_here(conf):
        _LINE[0] = Line(hub)
        _LINE[0].start()


def main(hub, action):
    """aihub.py deploys previews on|off|status"""
    conf = hub.agent_config()
    d = conf.get('deploys') if isinstance(conf.get('deploys'), dict) else {}
    if action in ('on', 'off'):
        d['previews'] = action == 'on'
        conf['deploys'] = d
        hub.save(hub.AGENT_CONFIG, conf)
        if action == 'on':
            print('Previews that run on this computer can now be opened on other devices, when the hub allows it too.')
            print('The hub reaches a preview through this computer, which calls out for it: no port is opened here or on your router. Only the')
            print("preview's own page is passed on. An app in a preview can still reach what any container here reaches, as before.")
            if d.get('docker') is not True:
                print('Docker deploys are off here, so no preview runs yet: aihub.py deploys docker on')
        else:
            print('Previews on this computer are not passed on any more. Open pages stop within half a minute.')
        return 0
    print('Previews on other devices:', 'on' if allowed(conf) else 'off (Docker deploys are off here)' if d.get('previews') is True else 'off')
    for pid in sorted(previews_here(conf)):
        print('- running here:', pid)
    return 0
