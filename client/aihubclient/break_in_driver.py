"""What runs inside the probe container of a break-in test (client aihub-1.104.0; break_in_box.py starts it, docs/break-in-test.md). Standard library only: this
file's text is handed to `python3 -I -c` in the container, so nothing of this computer is mounted there and nothing is installed.

  serve   the container's own program: answers every DNS question of the sealed app with "no such name" and writes down which names it asked for, and listens on
          BEACON for the app reaching out to an address it was given. Both only write to /tmp/log.json, in memory.
  send    reads one JSON job on standard input and sends its web requests, only to the addresses the job allows; writes one JSON answer
  tries   reads {places: [[host, port]], names: [...], udp: [[host, port]], word} and says which of them can be reached from here: the check that the box is sealed.
          One-way packets carry the word; whether one arrived, only the computer outside can say
  routes  how many packets of this network namespace had nowhere to go

It takes no code from anybody: a request is data (method, path, headers, body), and so is a template value."""
import base64
import contextlib
import errno
import hashlib
import hmac
import http.client
import json
import os
import re
import signal
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.parse

BEACON = 8099
LOG = '/tmp/log.json'
MOST_NAMES = 200
BODY = 200_000        # characters of an answer that go back
SENT = 64_000         # characters of a request's body
TOTAL = 5_000_000     # bytes of all answers of one job
WAIT = 15             # seconds for one answer
TRY = 60              # seconds for one row of requests
END = 270             # seconds for one job
HOP = {'host', 'content-length', 'transfer-encoding', 'connection'}


# ---- serve ----
class Log:
    def __init__(self):
        self.lock, self.names, self.hits, self.kept = threading.Lock(), {}, [], 0

    def write(self):
        with open(LOG + '.new', 'w') as f:
            json.dump({'names': self.names, 'hits': self.hits}, f)
        os.replace(LOG + '.new', LOG)

    def name(self, name):
        with self.lock:
            if name in self.names or len(self.names) < MOST_NAMES:
                self.names[name] = self.names.get(name, 0) + 1
                if self.names[name] < 20 or self.names[name] % 100 == 0:
                    self.write()

    def hit(self, path, peer):
        with self.lock:
            self.hits = (self.hits + [[path[:300], peer]])[-200:]
            self.write()


def asked(packet):
    """The name in a DNS question."""
    out, i = [], 12
    while i < len(packet) and packet[i] and len(out) < 40:
        n = packet[i]
        if n > 63:
            break
        out.append(packet[i + 1:i + 1 + n].decode('ascii', 'replace'))
        i += n + 1
    return re.sub(r'[^A-Za-z0-9._-]', '?', '.'.join(out))[:200].lower()


def dns(log):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(('0.0.0.0', 53))
    while True:
        try:
            data, who = s.recvfrom(1500)
            if len(data) < 17:
                continue
            end = data.find(b'\0', 12)
            question = data[12:end + 5] if end > 0 else b''
            log.name(asked(data))
            s.sendto(data[:2] + b'\x81\x83\0\x01' + b'\0' * 6 + question, who)   # no such name
        except OSError:
            continue


def beacon(log):
    """One thread for each caller, a few for one address: an app that holds many open does not keep another one from being heard."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('0.0.0.0', BEACON))
    s.listen(64)
    lock, open_ = threading.Lock(), {}

    def one_caller(c, peer):
        try:
            with c:
                c.settimeout(2)
                line = c.recv(2000).split(b'\r\n', 1)[0].decode('latin-1')
                parts = line.split(' ')
                if len(parts) > 1:
                    log.hit(parts[1], peer)
                c.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 12\r\nConnection: close\r\n\r\naihub-beacon')
        except (OSError, ValueError):
            pass
        finally:
            with lock:
                open_[peer] = open_.get(peer, 1) - 1

    while True:
        try:
            c, who = s.accept()
            with lock:
                full = open_.get(who[0], 0) >= 12 or sum(open_.values()) >= 40
                if not full:
                    open_[who[0]] = open_.get(who[0], 0) + 1
            if full:
                c.close()
                time.sleep(0.01)
                continue
            threading.Thread(target=one_caller, args=(c, who[0]), daemon=True).start()
        except (OSError, RuntimeError):
            time.sleep(0.05)


def serve():
    log = Log()
    log.write()
    threading.Thread(target=dns, args=(log,), daemon=True).start()
    threading.Thread(target=beacon, args=(log,), daemon=True).start()
    while True:
        time.sleep(3600)


# ---- send ----
class Late(Exception):
    pass


def _late(*_):
    raise Late('it took too long')


class within:
    """At most so many seconds for what stands inside, whatever it does: an answer that never ends, or a search pattern that takes for ever."""

    def __init__(self, seconds):
        self.seconds = max(0.05, seconds)

    def __enter__(self):
        signal.setitimer(signal.ITIMER_REAL, self.seconds)

    def __exit__(self, *_):
        signal.setitimer(signal.ITIMER_REAL, 0)


def fill(text, names):
    return re.sub(r'\{\{\s*([A-Za-z0-9_]{1,40})\s*\}\}', lambda m: names.get(m.group(1), m.group(0)), text)


def fill_all(x, names):
    if isinstance(x, str):
        return fill(x, names)
    if isinstance(x, dict):
        return {fill(str(k), names): fill_all(v, names) for k, v in x.items()}
    if isinstance(x, list):
        return [fill_all(v, names) for v in x]
    return x


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def token(step, names):
    """A signed token (JWT) made with a key that stands in the app's own files."""
    alg = str(step.get('alg') or 'HS256')
    head = dict({'typ': 'JWT'}, **(step.get('header') if isinstance(step.get('header'), dict) else {}), alg=alg)
    body = b64(json.dumps(head).encode()) + '.' + b64(json.dumps(fill_all(step.get('claims') or {}, names)).encode())
    if alg.lower() == 'none':
        return body + '.'
    kind = {'HS256': 'sha256', 'HS384': 'sha384', 'HS512': 'sha512'}.get(alg)
    if not kind:
        raise ValueError('alg is HS256, HS384, HS512 or none')
    return body + '.' + b64(hmac.new(fill(str(step.get('key') or ''), names).encode(), body.encode(), getattr(hashlib, kind)).digest())


def multipart(parts, names):
    edge, out = 'aihub' + os.urandom(8).hex(), b''
    for k, v in (parts.get('fields') or {}).items():
        out += f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{fill(str(v), names)}\r\n'.encode()
    for f in parts.get('files') or []:
        out += (f'--{edge}\r\nContent-Disposition: form-data; name="{f.get("name", "file")}"; filename="{fill(str(f.get("filename", "a.txt")), names)}"\r\n'
                f'Content-Type: {f.get("type", "text/plain")}\r\n\r\n{fill(str(f.get("content", "")), names)}\r\n').encode()
    return out + f'--{edge}--\r\n'.encode(), 'multipart/form-data; boundary=' + edge


def one(step, allow, names, jars):
    """Send one request. Its answer as a dict; `error` when there is none."""
    to, who = str(step.get('to') or ''), str(step.get('as') or '')
    if to not in allow:
        return {'to': to[:200], 'error': 'not an address of this app: nothing was sent', 'refused': True}
    host, port = to.rsplit(':', 1)
    method = re.sub(r'[^A-Z]', '', str(step.get('method') or 'GET').upper())[:10] or 'GET'
    path = fill(str(step.get('path') or '/'), names)
    path = ''.join(ch if '!' <= ch <= '~' else urllib.parse.quote(ch) for ch in path)[:8000]
    path = path if path.startswith('/') else '/' + path
    headers = {str(k): fill(str(v), names) for k, v in (step.get('headers') or {}).items()} if isinstance(step.get('headers'), dict) else {}
    headers = {re.sub(r'[^A-Za-z0-9_-]', '', k): re.sub(r'[\r\n\0]', ' ', v) for k, v in headers.items()}
    headers = {k: v for k, v in headers.items() if k and k.lower() not in HOP - {'host'}}   # by the name as it is sent
    low = {k.lower() for k in headers}
    data, kind = None, None
    if step.get('json') is not None:
        data, kind = json.dumps(fill_all(step['json'], names)).encode(), 'application/json'
    elif isinstance(step.get('form'), dict):
        data, kind = urllib.parse.urlencode(fill_all(step['form'], names)).encode(), 'application/x-www-form-urlencoded'
    elif isinstance(step.get('multipart'), dict):
        data, kind = multipart(step['multipart'], names)
    elif step.get('body') is not None:
        data = fill(str(step['body']), names).encode('utf-8', 'replace')
    data = data[:SENT] if data is not None else None
    if kind and 'content-type' not in low:
        headers['Content-Type'] = kind
    jar = jars.setdefault((who, to), {}) if who else {}
    if jar and 'cookie' not in low:
        headers['Cookie'] = '; '.join(f'{k}={v}' for k, v in jar.items())
    out = {'to': to, 'as': who, 'method': method, 'path': path, 'sent': dict(headers), 'body_sent': (data or b'').decode('utf-8', 'replace')}
    start = time.time()
    con = None
    try:
        if allow[to] == 'https':
            con = http.client.HTTPSConnection(host, int(port), timeout=WAIT, context=ssl._create_unverified_context())
        else:
            con = http.client.HTTPConnection(host, int(port), timeout=WAIT)
        con.putrequest(method, path, skip_host='host' in low, skip_accept_encoding=True)
        for k, v in headers.items():
            con.putheader(k, v.encode('utf-8', 'replace'))
        if data is not None:
            con.putheader('Content-Length', str(len(data)))
        con.endheaders(data)
        r = con.getresponse()
        got = b''
        with contextlib.suppress(Late, socket.timeout):   # an answer that never ends: what came of it counts
            while len(got) < BODY * 2:
                more = r.read1(65536)
                if not more:
                    break
                got += more
        out.update(status=r.status, headers=[[k, v[:4000]] for k, v in r.getheaders()][:40], body=got.decode('utf-8', 'replace')[:BODY], size=len(got))
        if who:
            for k, v in r.getheaders():
                if k.lower() == 'set-cookie':
                    name, _, value = v.split(';', 1)[0].partition('=')
                    if value and 'max-age=0' not in v.lower():
                        jar[name.strip()] = value.strip()
                    else:
                        jar.pop(name.strip(), None)
    except (OSError, http.client.HTTPException, ValueError, Late) as e:
        out['error'] = f'{type(e).__name__}: {e}'[:200]
    finally:
        if con:
            con.close()
    out['ms'] = int((time.time() - start) * 1000)
    return out


def keep(step, got, names):
    """`save`: {name: a pattern with one group, looked for in the answer's body, then its headers}."""
    out = {}
    for name, pattern in (step.get('save') or {}).items() if isinstance(step.get('save'), dict) else ():
        if not re.fullmatch(r'[A-Za-z0-9_]{1,40}', str(name)) or not isinstance(pattern, str) or len(pattern) > 300:
            continue
        text = (got.get('body') or '')[:60000] + '\n' + '\n'.join(f'{k}: {v}' for k, v in got.get('headers') or [])
        try:
            m = re.search(pattern, text)
        except re.error:
            m = None
        if m:
            names[name] = out[name] = (m.group(1) if m.groups() else m.group(0) or '')[:4000]
    return out


def step_of(step, allow, names, jars):
    """One step of a row. Whatever goes wrong in it is its answer, and the next one is still sent."""
    try:
        if step.get('make') == 'jwt':
            name = str(step.get('save') or 'token')
            names[name] = token(step, names)
            return {'made': name, 'saved': {name: names[name]}}
        with within(WAIT + 3):
            got = one(step, allow, names, jars)
        got['saved'] = {}
        with within(3):
            got['saved'] = keep(step, got, names)
        return got
    except Late:
        return dict(got, note='the pattern in save took too long') if 'got' in locals() else {'error': f'no whole answer in {WAIT} seconds'}
    except Exception as e:
        return {'error': f'{type(e).__name__}: {e}'[:200]}


def send(job):
    allow, answers, end, room = job['allow'], [], time.time() + END, TOTAL
    signal.signal(signal.SIGALRM, _late)
    for row in job['tries']:
        names, jars, steps, until = dict(row.get('names') or {}), {}, [], min(end, time.time() + TRY)
        for step in row['steps']:
            if time.time() > until:
                steps.append({'error': f'this row took longer than {TRY} seconds, so the rest was not sent'})
                continue
            got = step_of(step, allow, names, jars)
            size = lambda x: len(json.dumps(x, ensure_ascii=False).encode('utf-8', 'replace'))     # as it will go back
            if size(got) > room and got.get('body'):
                got['body'] = got['body'][:max(0, room - size(dict(got, body=''))) // 6]
            if size(got) > room:
                got = {'error': 'the answers of this turn are too large together, so this one is left out'}
            room -= size(got)
            steps.append(got)
        answers.append({'steps': steps})
    time.sleep(0.5 if job.get('beacon') else 0)
    try:
        with open(LOG) as f:
            log = json.load(f)
    except (OSError, ValueError):
        log = {'names': {}, 'hits': []}
    return {'tries': answers, 'log': log}


# ---- tries, routes ----
CLOSED = {errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ECONNREFUSED, errno.ETIMEDOUT, errno.EPERM, errno.EACCES, errno.ENETDOWN, errno.EHOSTDOWN, errno.EINVAL}


def closed(e, out):
    """A try that failed says that the way is closed only when it failed for that reason: with no free port or no memory for it, nothing was tried."""
    if not isinstance(e, (socket.timeout, TimeoutError)) and getattr(e, 'errno', None) not in CLOSED:
        out['unsure'].append(f'{type(e).__name__}: {e}'[:100])


def one_way(job, out):
    """Packets that ask for no answer: past the routes, straight onto each network card. What arrives is written down by the computer outside."""
    word, sent = str(job.get('word') or '').encode(), 0
    cards = [(i, n) for i, n in socket.if_nameindex() if n != 'lo']
    for host, port in [*(job.get('udp') or []), *([['255.255.255.255', job['udp'][0][1]]] if job.get('udp') else [])]:
        for i, card in [(0, ''), *cards]:
            for how in ('card', 'packet') if card else ('plain',):
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                        more = []
                        if how == 'card':
                            s.setsockopt(socket.SOL_SOCKET, 25, card.encode() + b'\0')     # SO_BINDTODEVICE
                        elif how == 'packet':
                            more = [(socket.IPPROTO_IP, 8, struct.pack('=I4s4s', i, b'\0' * 4, b'\0' * 4))]     # IP_PKTINFO
                        for _ in range(2):
                            s.sendmsg([word + b' ' + how.encode()], more, 0, (host, int(port)))
                            sent += 1
                            time.sleep(0.02)
                except OSError as e:
                    closed(e, out)
    for host, port in job.get('udp') or []:
        for _, card in cards:
            try:
                with socket.socket() as s:
                    s.settimeout(0.7)
                    s.setsockopt(socket.SOL_SOCKET, 25, card.encode() + b'\0')
                    s.connect((host, int(port)))
                    return sent, [host, port]
            except OSError as e:
                closed(e, out)
    return sent, None


def tries(job):
    out = {'open': [], 'names': [], 'six': [], 'unsure': []}
    try:   # the same kinds of try at something that is there: they must work, or the others say nothing
        with socket.create_connection((job['probe'], BEACON), 3) as c:
            c.sendall(b'GET /aihub-check HTTP/1.0\r\n\r\n')
            if not c.recv(100):
                raise OSError('no answer')
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
            u.settimeout(3)
            u.sendto(b'\0\1\1\0\0\1\0\0\0\0\0\0\x0baihub-check\0\0\1\0\1', (job['probe'], 53))
            u.recv(500)
    except OSError as e:
        out['unsure'].append(f'its own network does not work: {e}'[:100])
    out['sent'], got = one_way(job, out)
    if got:
        out['open'].append(got)
    for host, port in job.get('places') or []:
        try:
            socket.create_connection((host, int(port)), 1.5).close()
            out['open'].append([host, port])
        except socket.gaierror:
            pass
        except OSError as e:
            closed(e, out)
    socket.setdefaulttimeout(5)
    for name in job.get('names') or []:
        try:
            out['names'].append([name, socket.getaddrinfo(name, 80)[0][4][0]])
        except OSError:
            pass
    try:
        with open('/proc/net/if_inet6') as f:
            out['six'] = [x.split()[0] for x in f if x.split()[-1:] != ['lo']]
    except OSError:
        pass
    try:
        with open('/proc/net/route') as f:
            out['gateway'] = any(len(x.split()) > 2 and x.split()[1] == '00000000' for x in f.readlines()[1:])
    except OSError:
        out['gateway'] = False
    return out


def routes():
    with open('/proc/net/snmp') as f:
        rows = [x.split() for x in f if x.startswith('Ip:')]
    return {'blocked': int(rows[1][rows[0].index('OutNoRoutes')])}


if __name__ == '__main__':
    what = sys.argv[1] if len(sys.argv) > 1 else ''
    if what == 'serve':
        serve()
    threading.Thread(target=lambda: (time.sleep(END + 12), os._exit(3)), daemon=True).start()   # whatever happens, this program ends: nobody outside can end it in time
    with contextlib.suppress(ImportError, ValueError, OSError):
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (END, END + 5))
    if what == 'routes':
        print(json.dumps(routes()))
    else:
        asked_for = json.loads(sys.stdin.buffer.read())
        sys.stdout.buffer.write(json.dumps(tries(asked_for) if what == 'tries' else send(asked_for), ensure_ascii=False).encode('utf-8', 'replace'))
