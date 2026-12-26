"""The browser of the app tester (client aihub-1.101.0, hub 1.322.0; app_tester.py, docs/app-tester.md): a headless Chromium on this computer that a
program looks through and presses in, the way a person would. Nothing is installed for it.

- Which one: agent.json "tester": {"browser": "<path>"} or {"image": "<Docker image>"}; else an image that is here already and has a Chromium in it (IMAGES,
  on Linux), else a Chromium, Chrome or Edge of this computer. It starts with an empty profile in a temporary folder that goes when it is done.
- What it reaches: every connection goes through Wall, a small proxy in this process that lets through the preview's own ports on 127.0.0.1 and nothing else:
  no other page of this computer, no network. Where the owner named other sites, Wall lets through secure connections to those names alone, at a public
  address, and the page may ask them for scripts, styles, fonts and pictures.
- How it is driven: the browser's own protocol, over a pipe (over a WebSocket on Windows, with nothing but this library). Clicks and keys are real ones at a
  place on the page, so what lies over a button is in the way here as it is for a person. The script that reads a page runs in a world of its own: the
  page cannot see or change it.
- What pages say is data. Nothing here acts on it."""
import base64
import contextlib
import glob
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

WIDTHS = {'desktop': (1280, 800, False), 'tablet': (820, 1100, True), 'phone': (390, 844, True)}   # wide, high, a finger. The window is truly that wide: a browser's own phone view would widen it to fit a page that is too wide
IMAGES = ('ai-hub-portal-check', 'aihub-opencode')   # images this hub's own files build that have a Chromium
INSIDE = 'chromium chromium-browser google-chrome chrome headless_shell'   # its names in an image
SHOT_MAX = 900_000
WAIT = 20            # seconds for one answer of the browser
SETTLE, QUIET = 6.0, 0.45   # a page is done when nothing was on its way for QUIET seconds, or after SETTLE
KEYS = {'Enter': ('Enter', 13, '\r'), 'Tab': ('Tab', 9, ''), 'Escape': ('Escape', 27, ''), 'Backspace': ('Backspace', 8, ''), 'Delete': ('Delete', 46, ''), 'Space': (' ', 32, ' '),
        'ArrowUp': ('ArrowUp', 38, ''), 'ArrowDown': ('ArrowDown', 40, ''), 'ArrowLeft': ('ArrowLeft', 37, ''), 'ArrowRight': ('ArrowRight', 39, ''),
        'Home': ('Home', 36, ''), 'End': ('End', 35, ''), 'PageUp': ('PageUp', 33, ''), 'PageDown': ('PageDown', 34, '')}
NO_WINDOW = {'creationflags': 0x08000000} if os.name == 'nt' else {}


class NoBrowser(RuntimeError):
    """There is no browser to use here, or it did not start: the reason, for the person."""


class Gone(RuntimeError):
    """The browser ended or does not answer any more."""


class Stuck(Gone):
    """The page does not answer (a script of it runs without an end, or nothing comes); the browser may be well."""


# ---- the wall --------------------------------------------------------------------------------------------------------------------------------------

def public_address(host, port):
    """An address of this name outside every private, local or reserved range, or None. The one that was looked at is the one that is used."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return None
    for *_, where in found:
        with contextlib.suppress(ValueError):
            ip = ipaddress.ip_address(where[0].partition('%')[0])
            if ip.is_global and not ip.is_multicast and not (getattr(ip, 'ipv4_mapped', None) and not ip.ipv4_mapped.is_global):
                return where[0]
    return None


class Wall:
    """The one way out of the browser."""

    def __init__(self, ports, outside=()):
        self.ports, self.outside = set(ports), tuple(outside)   # names of other sites; what lies under one counts too
        self.turned = {}   # places a page asked for and did not get: name -> how often
        self.sock = socket.create_server(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.open, self.lock = True, threading.Lock()
        threading.Thread(target=self._serve, name='tester-wall', daemon=True).start()

    def close(self):
        self.open = False
        with contextlib.suppress(OSError):
            self.sock.close()

    def _serve(self):
        while self.open:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(conn,), name='tester-wall-one', daemon=True).start()

    def _where(self, host, port, tunnel):
        """(address, port) this may go to, or None."""
        host = (host or '').strip('[]').lower().rstrip('.')
        if host in ('127.0.0.1', 'localhost') and port in self.ports:
            return '127.0.0.1', port
        if tunnel and port == 443 and any(host == o or host.endswith('.' + o) for o in self.outside):
            ip = public_address(host, port)
            if ip:
                return ip, port
        with self.lock:
            if len(self.turned) < 50 or host in self.turned:
                self.turned[host or '?'] = self.turned.get(host or '?', 0) + 1
        return None

    def _one(self, conn):
        up = None
        try:
            conn.settimeout(30)
            head = b''
            while b'\r\n\r\n' not in head:
                data = conn.recv(65536)
                if not data or len(head) > 262144:
                    return
                head += data
            head, _, rest = head.partition(b'\r\n\r\n')
            lines = head.split(b'\r\n')
            method, target, _ = (lines[0].decode('latin-1').split(' ') + ['', ''])[:3]
            tunnel = method == 'CONNECT'
            u = urllib.parse.urlsplit('//' + target if tunnel else target)
            try:
                port = u.port or (443 if tunnel or u.scheme == 'https' else 80)
            except ValueError:
                port = 0
            place = self._where(u.hostname, port, tunnel) if tunnel or u.scheme == 'http' else None
            if not place:
                conn.sendall(b'HTTP/1.1 403 Forbidden\r\nX-AIHub-Tester: outside\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                return
            try:
                up = socket.create_connection(place, timeout=15)
            except OSError:
                conn.sendall(b'HTTP/1.1 502 Bad Gateway\r\nX-AIHub-Tester: no answer\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                return
            if tunnel:
                conn.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
            else:
                path = urllib.parse.urlunsplit(('', '', u.path or '/', u.query, ''))
                keep = [l for l in lines[1:] if l.split(b':', 1)[0].strip().lower() not in (b'proxy-connection', b'connection', b'keep-alive', b'proxy-authorization')]
                up.sendall(b'\r\n'.join([f'{method} {path} HTTP/1.1'.encode('latin-1'), *keep, b'Connection: close']) + b'\r\n\r\n' + rest)
                rest = b''
            if rest:
                up.sendall(rest)
            for s in (conn, up):
                s.settimeout(None)
            back = threading.Thread(target=self._pump, args=(up, conn), name='tester-wall-back', daemon=True)
            back.start()
            self._pump(conn, up)
            back.join()
        except (OSError, ValueError, UnicodeError):
            pass
        finally:
            for s in (conn, up):
                if s:
                    with contextlib.suppress(OSError):
                        s.close()

    @staticmethod
    def _pump(a, b):
        with contextlib.suppress(OSError):
            while True:
                data = a.recv(65536)
                if not data:
                    break
                b.sendall(data)
        with contextlib.suppress(OSError):
            b.shutdown(socket.SHUT_WR)


# ---- which browser ---------------------------------------------------------------------------------------------------------------------------------

def _docker(args, timeout=30):
    exe = shutil.which('docker')
    if not exe:
        return ''
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, **NO_WINDOW)
        return r.stdout if r.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def image_here():
    """The newest image of IMAGES on this computer, or ''."""
    for line in _docker(['images', '--format', '{{.Repository}}:{{.Tag}}']).splitlines():
        repo, _, tag = line.strip().rpartition(':')
        if repo.rsplit('/', 1)[-1] in IMAGES and tag and tag != '<none>':
            return line.strip()
    return ''


def program_here():
    """A Chromium, Chrome or Edge of this computer, or ''."""
    for name in ('chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable', 'microsoft-edge', 'microsoft-edge-stable', 'brave-browser'):
        path = shutil.which(name)
        if path:
            return path
    places = []
    if sys.platform == 'win32':
        for base in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'), os.environ.get('LOCALAPPDATA')):
            if base:
                places += [base + r'\Google\Chrome\Application\chrome.exe', base + r'\Microsoft\Edge\Application\msedge.exe', base + r'\Chromium\Application\chrome.exe']
        places += sorted(glob.glob(os.path.expandvars(r'%LOCALAPPDATA%\ms-playwright\chromium-*\chrome-win*\chrome.exe')), reverse=True)
    elif sys.platform == 'darwin':
        places += ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge', '/Applications/Chromium.app/Contents/MacOS/Chromium']
        places += sorted(glob.glob(str(Path.home() / 'Library/Caches/ms-playwright/chromium-*/chrome-mac*/*.app/Contents/MacOS/*')), reverse=True)
    else:
        places += sorted(glob.glob(str(Path.home() / '.cache/ms-playwright/chromium-*/chrome-linux*/chrome')), reverse=True)
    return next((p for p in places if os.path.isfile(p)), '')


def choose(opts):
    """('image' or 'program', its name). NoBrowser when there is none."""
    if opts.get('browser'):
        path = shutil.which(os.path.expanduser(str(opts['browser'])))
        if not path:
            raise NoBrowser(f"The browser named in agent.json \"tester\" is not there: {opts['browser']}")
        return 'program', path
    if opts.get('image'):
        return 'image', str(opts['image'])
    if sys.platform.startswith('linux'):   # a container shares this computer's own address only there
        image = image_here()
        if image:
            return 'image', image
    path = program_here()
    if path:
        return 'program', path
    raise NoBrowser('There is no browser on this computer that the tester can use. Install Chrome, Chromium or Edge there, or name a Docker image that has one in agent.json: '
                    '"tester": {"image": "..."}')


def flags(port, profile, sandbox=True):
    """The command line of the browser, without its name."""
    return ['--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-sync', '--disable-background-networking',
            '--disable-component-update', '--disable-default-apps', '--disable-domain-reliability', '--disable-client-side-phishing-detection', '--metrics-recording-only', '--mute-audio',
            '--disable-dev-shm-usage', '--no-pings', '--deny-permission-prompts', '--disable-features=Translate,MediaRouter,OptimizationHints,AutofillServerCommunication',
            '--force-webrtc-ip-handling-policy=disable_non_proxied_udp', '--hide-scrollbars', '--window-size=1280,800', '--lang=en-US',
            f'--proxy-server=http://127.0.0.1:{port}', '--proxy-bypass-list=<-loopback>', '--user-data-dir=' + profile, *([] if sandbox else ['--no-sandbox']), 'about:blank']


PIPE = ' 3<&0 4>&1 </dev/null >/dev/null 2>&1'   # the browser reads its orders at 3 and answers at 4
LOOK_FOR = ('for b in ' + INSIDE + '; do p=$(command -v "$b") && break; done; '
            '[ -n "$p" ] || for p in /ms-playwright/chromium*/chrome-linux*/chrome /ms-playwright/chromium*/chrome-linux*/headless_shell /headless-shell/headless-shell; do [ -x "$p" ] && break; done; ')


def docker_argv(image, name, port):
    """A browser in a container of its own: this computer's own address and nothing of it besides, no rights, nothing kept."""
    line = LOOK_FOR + 'exec "$p" --remote-debugging-pipe "$@"' + PIPE
    return ['docker', 'run', '--rm', '-i', '--init', '--name', name, '--pull', 'never', '--network', 'host', '--read-only', '--tmpfs', '/tmp:rw,nosuid,nodev,size=768m', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges', '--pids-limit', '512', '--memory', '2g', '--user', '65534:65534', '-e', 'HOME=/tmp', '-e', 'XDG_CONFIG_HOME=/tmp', '-e', 'XDG_CACHE_HOME=/tmp',
            '--entrypoint', 'sh', image, '-c', line, 'sh', *flags(port, '/tmp/profile', sandbox=False)]


# ---- the line to it --------------------------------------------------------------------------------------------------------------------------------

class PipeLine:
    """Messages over the browser's pipe, each ended by a zero byte."""

    def __init__(self, proc):
        self.proc = proc
        self.lock = threading.Lock()

    def send(self, text):
        with self.lock:
            self.proc.stdin.write(text.encode() + b'\0')
            self.proc.stdin.flush()

    def messages(self):
        left = b''
        while True:
            data = self.proc.stdout.read1(1 << 20)
            if not data:
                return
            *whole, left = (left + data).split(b'\0')
            yield from whole

    def close(self):
        with contextlib.suppress(OSError):
            self.proc.stdin.close()


class SocketLine:
    """The same over a WebSocket on this computer's own address (Windows, where a program cannot be handed two more pipes)."""

    def __init__(self, port, path):
        self.sock = socket.create_connection(('127.0.0.1', port), timeout=WAIT)
        key = base64.b64encode(secrets.token_bytes(16)).decode()
        self.sock.sendall((f'GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        self.file = self.sock.makefile('rb')
        want = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode(), usedforsecurity=False).digest())
        head = []
        while (line := self.file.readline()) not in (b'\r\n', b''):
            head.append(line)
        if not head or b' 101 ' not in head[0] or not any(want in l for l in head):
            raise NoBrowser('The browser did not take the connection')
        self.sock.settimeout(None)
        self.lock = threading.Lock()

    def _frame(self, kind, data):
        mask, n = secrets.token_bytes(4), len(data)
        size = bytes([0x80 | n]) if n < 126 else b'\xfe' + struct.pack('>H', n) if n < 65536 else b'\xff' + struct.pack('>Q', n)
        word = int.from_bytes((mask * (n // 4 + 1))[:n], 'big') if n else 0
        with self.lock:
            self.sock.sendall(bytes([0x80 | kind]) + size + mask + ((int.from_bytes(data, 'big') ^ word).to_bytes(n, 'big') if n else b''))

    def send(self, text):
        self._frame(1, text.encode())

    def messages(self):
        whole = b''
        while True:
            head = self.file.read(2)
            if len(head) < 2:
                return
            kind, n = head[0] & 15, head[1] & 127
            if n == 126:
                n = struct.unpack('>H', self.file.read(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self.file.read(8))[0]
            data = self.file.read(n)
            if len(data) < n or kind == 8:
                return
            if kind == 9:
                self._frame(10, data)
            elif kind in (0, 1, 2):
                whole += data
                if head[0] & 0x80:
                    yield whole
                    whole = b''

    def close(self):
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            self.sock.close()


class Browser:
    """One browser with one page. page() gives it; close() ends it and everything it had."""

    def __init__(self, wall, opts=None, note=lambda text: None):
        self.wall, self.waiting, self.count, self.lock, self.hear = wall, {}, 0, threading.Lock(), None
        self.gone, self.name, self.profile, self.proc, self.line = False, '', None, None, None
        opts = opts or {}
        kind, what = choose(opts)
        self.what = 'the image ' + what if kind == 'image' else os.path.basename(what)
        try:
            if kind == 'image':
                self.name = 'aihub-tester-' + secrets.token_hex(6)
                self._start(docker_argv(what, self.name, wall.port))
            else:
                self._program(what, opts, note)
        except BaseException:
            self.close()
            raise

    def _program(self, path, opts, note):
        if os.name == 'nt':
            return self._windows(path)
        try:
            self._start(self._shell(path, True))
        except NoBrowser:
            if opts.get('sandbox') is not False:   # some Linux systems let no program set up a browser's sandbox: the owner decides, not this program
                raise NoBrowser(f'{os.path.basename(path)} did not start. On some Linux systems it cannot set up its sandbox. Name a Docker image with a browser in agent.json, "tester": '
                                '{"image": "..."}, or let it run without that protection: "tester": {"sandbox": false}') from None
            self.close(keep=True)
            note('The browser runs without its sandbox, as agent.json says')
            self._start(self._shell(path, False))

    def _shell(self, path, sandbox):
        self.profile = tempfile.mkdtemp(prefix='aihub-tester-')
        return ['sh', '-c', 'exec "$0" --remote-debugging-pipe "$@"' + PIPE, path, *flags(self.wall.port, self.profile, sandbox)]

    def _start(self, argv):
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'HOME', 'LANG', 'TMPDIR', 'XDG_RUNTIME_DIR', 'DOCKER_HOST', 'DOCKER_CONFIG', 'DOCKER_CONTEXT', 'LD_LIBRARY_PATH')}
        try:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
        except OSError as e:
            raise NoBrowser('The browser did not start: ' + str(e)) from e
        said = []
        threading.Thread(target=lambda p=self.proc: said.append(p.stderr.read()[-600:]), name='tester-said', daemon=True).start()
        self._listen(PipeLine(self.proc))
        try:
            self.version = self.call('Browser.getVersion', _wait=60)
        except (Gone, OSError) as e:
            time.sleep(0.2)
            why = (said[0] if said else b'').decode('utf-8', 'replace').strip().splitlines()
            raise NoBrowser(f'{self.what} did not start' + (': ' + why[-1][:300] if why else '')) from e

    def _windows(self, path):
        self.profile = tempfile.mkdtemp(prefix='aihub-tester-')
        try:
            self.proc = subprocess.Popen([path, '--remote-debugging-port=0', *flags(self.wall.port, self.profile)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                         **NO_WINDOW)
        except OSError as e:
            raise NoBrowser('The browser did not start: ' + str(e)) from e
        said, until = Path(self.profile) / 'DevToolsActivePort', time.monotonic() + 40
        while time.monotonic() < until:
            with contextlib.suppress(OSError, ValueError):
                port, where = said.read_text().split('\n')[:2]
                self._listen(SocketLine(int(port), where.strip()))
                self.version = self.call('Browser.getVersion')
                return
            time.sleep(0.2)
        raise NoBrowser(f'{self.what} did not start')

    def _listen(self, line):
        self.line, self.gone = line, False
        threading.Thread(target=self._read, args=(line,), name='tester-line', daemon=True).start()

    def _read(self, line):
        with contextlib.suppress(OSError, ValueError):
            for raw in line.messages():
                try:
                    m = json.loads(raw)
                except ValueError:
                    continue
                box = self.waiting.pop(m.get('id'), None) if 'id' in m else None
                if box:
                    box[1] = m
                    box[0].set()
                elif 'method' in m and self.hear:
                    try:
                        self.hear(m['method'], m.get('params') or {}, m.get('sessionId') or '')
                    except (KeyError, TypeError, ValueError, AttributeError, OSError):
                        pass
        if line is self.line:
            self.gone = True
        for id in list(self.waiting):
            box = self.waiting.pop(id, None)
            if box:
                box[0].set()

    def post(self, method, _session='', _box=None, **params):
        with self.lock:
            self.count += 1
            id = self.count
        if _box:
            self.waiting[id] = _box
        try:
            self.line.send(json.dumps({'id': id, 'method': method, 'params': params, **({'sessionId': _session} if _session else {})}))
        except (OSError, ValueError) as e:
            self.waiting.pop(id, None)
            raise Gone('The browser ended') from e
        return id

    def call(self, method, _session='', _wait=WAIT, **params):
        """The answer to one order. Gone when the browser ended or says nothing; ValueError with its words when it refuses."""
        if self.gone:
            raise Gone('The browser ended')
        box = [threading.Event(), None]
        id = self.post(method, _session, box, **params)
        if not box[0].wait(_wait):
            self.waiting.pop(id, None)
            raise (Stuck if _session else Gone)(f'No answer came in {_wait:g} seconds')
        if box[1] is None:
            raise Gone('The browser ended')
        if 'error' in box[1]:
            raise ValueError(str(box[1]['error'].get('message') or 'refused')[:300])
        return box[1].get('result') or {}

    def page(self, outside=False):
        return Page(self, outside)

    def close(self, keep=False):
        if self.line and not self.gone and not keep:
            with contextlib.suppress(Gone, ValueError):
                self.call('Browser.close', _wait=3)
        if self.line:
            self.line.close()
        if self.proc:
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                if os.name == 'nt':
                    self.proc.kill()
                else:
                    import signal
                    with contextlib.suppress(OSError):
                        os.killpg(self.proc.pid, signal.SIGKILL)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self.proc.wait(5)
            for f in (self.proc.stdout, self.proc.stdin, self.proc.stderr):
                if f:
                    with contextlib.suppress(OSError):
                        f.close()
        if self.name:
            _docker(['rm', '-f', self.name])
        if self.profile:
            shutil.rmtree(self.profile, ignore_errors=True)
        self.proc = self.line = self.profile = None


# ---- the script that reads a page ------------------------------------------------------------------------------------------------------------------
# It runs in a world of its own beside the page's scripts. look() writes the page down as text, with a number at everything a person can use; the other
# calls take such a number. It changes nothing but the field it is told to fill and a frame it draws round a fault for a picture.
SCRIPT = r'''(() => {
if (globalThis.aihubTester) return true;
const T = globalThis.aihubTester = {els: []};
const cut = (s, n) => { s = String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); const a = [...s]; return a.length > n ? a.slice(0, n - 1).join('') + String.fromCharCode(8230) : s; };
const SKIP = new Set(['SCRIPT','STYLE','NOSCRIPT','TEMPLATE','HEAD','META','LINK','BASE','TITLE']);
const ROLES = new Set(['button','link','tab','checkbox','radio','switch','menuitem','menuitemcheckbox','menuitemradio','option','combobox','textbox','searchbox','slider','spinbutton','treeitem']);
const shown = e => { if (e.checkVisibility) { if (!e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) return false; } const s = getComputedStyle(e); return s.display !== 'none' && s.visibility !== 'hidden' && s.opacity !== '0'; };
const sized = e => { for (const r of e.getClientRects()) if (r.width > 0 && r.height > 0) return true; return false; };
const text = e => cut(e.innerText || e.textContent, 400);
const field = e => /^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName);
const labelOf = e => { const by = e.getAttribute('aria-labelledby'); if (by) { const t = by.split(/\s+/).map(i => { const n = e.getRootNode().getElementById && e.getRootNode().getElementById(i); return n ? text(n) : ''; }).join(' ').trim(); if (t) return t; }
  if (e.getAttribute('aria-label')) return e.getAttribute('aria-label'); if (e.labels && e.labels.length) { const t = [...e.labels].map(l => { const k = l.cloneNode(true); k.querySelectorAll('input,select,textarea,button').forEach(x => x.remove()); return k.textContent; }).join(' ').trim(); if (t) return t; } return ''; };
const named = e => { let n = labelOf(e); if (n) return n; if (e.tagName === 'INPUT' && /^(submit|button|reset)$/.test(e.type)) return e.value || (e.type === 'submit' ? 'Submit' : e.type === 'reset' ? 'Reset' : '');
  if (!field(e)) { n = text(e); if (n) return n; const i = e.querySelector('img[alt],svg title,[aria-label]'); if (i) { n = i.getAttribute('alt') || i.getAttribute('aria-label') || i.textContent; if (n && n.trim()) return n; } } if (e.tagName === 'INPUT' && e.type === 'image') return e.alt || '';
  return e.title || e.placeholder || ''; };
const kind = e => { const r = (e.getAttribute('role') || '').toLowerCase(); if (ROLES.has(r)) return r; const t = e.tagName;
  if (t === 'A') return 'link'; if (t === 'BUTTON' || t === 'SUMMARY') return 'button'; if (t === 'SELECT') return 'list'; if (t === 'TEXTAREA') return 'text box';
  if (t === 'INPUT') return {checkbox: 'tick box', radio: 'choice', submit: 'button', button: 'button', reset: 'button', image: 'button', range: 'slider', file: 'file box', color: 'colour box'}[e.type] || (e.type === 'text' || !e.type ? 'text box' : e.type + ' box');
  if (e.isContentEditable) return 'text box'; return 'item'; };
const usable = (e, s) => { const t = e.tagName; if (t === 'A') return e.hasAttribute('href') || e.hasAttribute('role') || s.cursor === 'pointer'; if (t === 'INPUT') return e.type !== 'hidden'; if (/^(BUTTON|SELECT|TEXTAREA|SUMMARY)$/.test(t)) return true;
  if (ROLES.has((e.getAttribute('role') || '').toLowerCase())) return true; if (e.hasAttribute('contenteditable') && e.isContentEditable) return true; if (e.hasAttribute('onclick') || e.getAttribute('tabindex') === '0') return true;
  return s.cursor === 'pointer' && t !== 'LABEL' && t !== 'HTML' && t !== 'BODY' && e.parentElement && getComputedStyle(e.parentElement).cursor !== 'pointer'; };
const state = e => { const o = []; if (e.disabled || e.getAttribute('aria-disabled') === 'true') o.push('disabled'); if (e.type === 'checkbox' || e.type === 'radio') o.push(e.checked ? 'ticked' : 'not ticked'); else if (e.getAttribute('aria-checked')) o.push(e.getAttribute('aria-checked') === 'true' ? 'ticked' : 'not ticked');
  if (e.getAttribute('aria-expanded')) o.push(e.getAttribute('aria-expanded') === 'true' ? 'open' : 'closed'); if (e.tagName === 'SUMMARY' && e.parentElement) o.push(e.parentElement.open ? 'open' : 'closed'); if (e.getAttribute('aria-selected') === 'true' || e.getAttribute('aria-current')) o.push('current');
  if (e.tagName === 'SELECT') { const all = [...e.options]; o.push('is ' + JSON.stringify(cut(e.selectedOptions[0] && e.selectedOptions[0].text, 40)), 'of ' + all.slice(0, 12).map(x => JSON.stringify(cut(x.text, 30))).join(', ') + (all.length > 12 ? ' and ' + (all.length - 12) + ' more' : '')); }
  else if (e.tagName === 'TEXTAREA' || e.tagName === 'INPUT' && !/^(checkbox|radio|submit|button|reset|image|file)$/.test(e.type)) { if (e.value) o.push('has ' + (e.type === 'password' ? 'a password' : JSON.stringify(cut(e.value, 80)))); else if (e.placeholder) o.push('empty, hint ' + JSON.stringify(cut(e.placeholder, 40))); else o.push('empty'); if (e.required) o.push('required'); if (e.readOnly) o.push('read only'); }
  if (e.getAttribute('aria-invalid') === 'true') o.push('marked wrong'); return o; };
const tick = e => e.tagName === 'INPUT' && /^(checkbox|radio)$/.test(e.type) && !!e.labels && [...e.labels].some(l => shown(l) && sized(l));   // many are drawn by their label, and hidden themselves
const kids = e => e.shadowRoot ? [...e.shadowRoot.childNodes] : e.tagName === 'SLOT' && e.assignedNodes().length ? e.assignedNodes() : [...e.childNodes];
const top = () => { const open = [...document.querySelectorAll('dialog[open]')].filter(d => { try { return d.matches(':modal'); } catch (e) { return false; } }); return open.pop() || document.body; };
T.look = most => { const out = []; T.els = []; let line = [], size = 0, left = 0;
  const flush = () => { const t = line.join(' ').replace(/\s+/g, ' ').trim(); line = []; if (!t) return; if (size > most) { left++; return; } out.push(t); size += t.length + 1; };
  const walk = (n, deep) => { if (deep > 220) return; if (n.nodeType === 3) { const t = n.nodeValue.trim(); if (t) line.push(cut(t, 400)); return; } if (n.nodeType !== 1 || SKIP.has(n.tagName)) return;
    const s = getComputedStyle(n); if (s.display !== 'contents' && !shown(n) && !tick(n)) return; const block = !/^inline/.test(s.display) && s.display !== 'contents';
    if (n.tagName === 'IFRAME') { flush(); line.push('(a page inside the page: ' + cut(n.title || n.src, 80) + ')'); flush(); return; }
    if (usable(n, s) && (sized(n) || n.tagName === 'INPUT')) { flush(); const i = T.els.push(n) - 1, inner = !field(n) && n.querySelector('a[href],button,input,select,textarea'); line.push('[' + i + '] ' + kind(n) + ' ' + (cut(inner ? labelOf(n) || n.getAttribute('title') : named(n), 90) ? JSON.stringify(cut(inner ? labelOf(n) || n.getAttribute('title') : named(n), 90)) : inner ? '(holds what follows)' : '(no name)') + (state(n).length ? ' (' + state(n).join('; ') + ')' : '')); flush(); if (inner) for (const k of kids(n)) walk(k, deep + 1); flush(); return; }
    if (n.tagName === 'IMG' || n.getAttribute('role') === 'img') { line.push('(picture' + (n.getAttribute('alt') || n.getAttribute('aria-label') ? ': ' + cut(n.getAttribute('alt') || n.getAttribute('aria-label'), 80) : '') + ')'); return; }
    if (n.tagName === 'svg' || n.tagName === 'CANVAS' || n.tagName === 'VIDEO') { line.push('(' + (n.tagName === 'svg' ? 'drawing' : n.tagName.toLowerCase()) + ')'); return; }
    if (block) flush(); const h = /^H([1-6])$/.exec(n.tagName); if (h) line.push('#'.repeat(+h[1])); else if (n.tagName === 'LI') line.push('-'); else if (/^T[DH]$/.test(n.tagName)) line.push('|'); if (n.getAttribute('role') === 'alert') line.push('(alert)');
    for (const k of kids(n)) walk(k, deep + 1); if (block && !/^T[DH]$/.test(n.tagName)) flush(); };
  const root = top(); if (root && root !== document.body) out.push('(A pop-up is open. Only what is in it can be used.)'); if (root) walk(root, 0); flush(); if (left) out.push('(' + left + ' more lines of the page are left out)');
  return {text: out.join('\n'), title: cut(document.title, 120), at: location.href, scroll: Math.round(scrollY), high: document.documentElement.scrollHeight, tall: innerHeight, wide: innerWidth, count: T.els.length}; };
const what = e => e ? e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '') + (text(e) ? ' ' + JSON.stringify(cut(text(e), 40)) : '') : 'nothing';
const deepest = (x, y) => { let e = document.elementFromPoint(x, y); while (e && e.shadowRoot) { const i = e.shadowRoot.elementFromPoint(x, y); if (!i || i === e) break; e = i; } return e; };
const within = (a, b) => { for (let n = b; n; n = n.parentNode || n.host) if (n === a) return true; return false; };
T.at = i => { const e = T.els[i]; if (!e || !e.isConnected) return {gone: true}; e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'}); let r = [...e.getClientRects()].find(r => r.width > 0 && r.height > 0), via = e; if (!r && e.labels) for (const l of e.labels) { r = [...l.getClientRects()].find(r => r.width > 0 && r.height > 0); if (r) { via = l; break; } }
  if (!r) return {hidden: true, name: cut(named(e), 60), kind: kind(e)}; const x = Math.min(Math.max((Math.max(r.left, 0) + Math.min(r.right, innerWidth)) / 2, 0), innerWidth - 1), y = Math.min(Math.max((Math.max(r.top, 0) + Math.min(r.bottom, innerHeight)) / 2, 0), innerHeight - 1), hit = deepest(x, y);
  const label = hit && hit.closest && hit.closest('label'), ok = !!hit && (within(e, hit) || within(via, hit) || hit !== document.documentElement && hit !== document.body && within(hit, e) || !!(label && label.control === e));
  return {x, y, ok, over: ok ? '' : what(hit), off: r.right <= 0 || r.left >= innerWidth, disabled: !!e.disabled, name: cut(named(e), 60), kind: kind(e), tag: e.tagName, type: e.type || '', w: Math.round(r.width), h: Math.round(r.height)}; };
T.focus = i => { const e = T.els[i]; if (!e || !e.isConnected) return false; if (e.focus) e.focus({preventScroll: true}); if (e.select && e.tagName !== 'SELECT') { try { e.select(); } catch (x) {} } else if (e.isContentEditable) { const s = getSelection(), r = document.createRange(); r.selectNodeContents(e); s.removeAllRanges(); s.addRange(r); } return document.activeElement === e || within(e, document.activeElement); };
T.fill = (i, v) => { const e = T.els[i]; if (!e || !e.isConnected) return 'gone'; if (e.tagName === 'SELECT') { const o = [...e.options].find(o => cut(o.text, 200) === cut(v, 200)) || [...e.options].find(o => o.value === v) || [...e.options].find(o => o.text.toLowerCase().includes(String(v).toLowerCase())); if (!o) return 'no such choice'; if (o.disabled) return 'that choice is disabled'; e.selectedIndex = o.index; }
  else { const d = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value'); if (!d || !d.set) return 'cannot be filled'; d.set.call(e, v); if (e.value !== v) return 'the field does not take ' + JSON.stringify(cut(v, 40)); } e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); return ''; };
T.scroll = (i, down) => { let e = i == null ? null : T.els[i]; while (e && !(e.scrollHeight > e.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(e).overflowY))) e = e.parentElement; const b = e || document.scrollingElement, was = b.scrollTop; b.scrollBy({top: (down ? 1 : -1) * Math.round(b.clientHeight * .85), behavior: 'instant'}); return b.scrollTop !== was; };
T.where = () => location.href;
T.mark = i => { T.unmark(); const e = i == null ? null : T.els[i]; if (!e || !e.isConnected) return false; e.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'}); const r = e.getBoundingClientRect(); if (!r.width) return false; const d = document.createElement('div'); d.id = 'aihub-tester-mark';
  const s = {position: 'fixed', left: r.left - 5 + 'px', top: r.top - 5 + 'px', width: r.width + 10 + 'px', height: r.height + 10 + 'px', border: '3px solid #e11d48', borderRadius: '6px', boxSizing: 'border-box', pointerEvents: 'none', zIndex: '2147483647', background: 'transparent'}; for (const k in s) d.style[k] = s[k]; (e.closest('dialog[open]') || document.documentElement).append(d); return true; };
T.unmark = () => { const d = document.getElementById('aihub-tester-mark'); if (d) d.remove(); return true; };
T.checks = () => { const out = [], add = (kind, what) => { if (out.length < 40) out.push({kind, what: cut(what, 200)}); }, vw = innerWidth, seen = new Set(); if (!document.body) return out;
  const de = document.scrollingElement || document.documentElement; if (de.scrollWidth > vw + 2 && !/hidden|clip/.test(getComputedStyle(document.documentElement).overflowX + getComputedStyle(document.body).overflowX)) { let worst = null, far = vw + 2; for (const e of document.body.querySelectorAll('*')) { const r = e.getBoundingClientRect(); if (r.width < 2 || r.right + scrollX <= far || !shown(e)) continue; let p = e.parentElement, held = false; while (p && p !== document.body) { if (/auto|scroll|hidden|clip/.test(getComputedStyle(p).overflowX)) { held = true; break; } p = p.parentElement; } if (!held) { far = r.right + scrollX; worst = e; } } add('sideways', worst ? what(worst) : 'the page'); }
  for (const i of document.images) if (i.complete && !i.naturalWidth && (i.currentSrc || i.getAttribute('src')) && !/^data:/.test(i.src) && shown(i)) add('picture', i.getAttribute('src'));
  for (const e of document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]),select,textarea')) if (shown(e) && sized(e) && !named(e).trim()) add('no-label', what(e));
  for (const e of document.querySelectorAll('button,a[href],[role=button]')) if (shown(e) && sized(e) && !named(e).trim() && !e.querySelector('img')) add('no-name', what(e) + (e.getAttribute('href') ? ' to ' + e.getAttribute('href') : ''));
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); for (let n; (n = w.nextNode());) { const t = n.nodeValue.trim(); if (!t || t.length > 300) continue; const m = /\[object Object\]|\bInvalid Date\b|\bNaN\b|\bundefined\b|^null$/.exec(t); if (!m || seen.has(t)) continue; const p = n.parentElement; if (!p || p.closest('script,style,code,pre,textarea,noscript,template,kbd,samp') || !shown(p)) continue; if (t.length > 120 && m[0] !== '[object Object]') continue; seen.add(t); add('odd-word', t); }
  return out; };
return true; })()'''


class Page:
    """The one page of a browser, as a person uses it."""

    def __init__(self, browser, outside=False):
        self.b, self.outside = browser, outside
        self.world, self.frame, self.crashed, self.width = None, '', False, 'desktop'
        self.busy, self.asked, self.last = {}, {}, time.monotonic()   # what is on its way; the request behind a number; when something last moved
        self.events, self.lock, self.loads, self.sites = [], threading.Lock(), 0, set()   # what happened since take(); the hosts that pages asked for
        self.target = self.s = ''
        self._begin()

    def _begin(self):
        browser, outside = self.b, self.outside
        target = browser.call('Target.createTarget', url='about:blank')['targetId']
        self.target = target
        self.s = browser.call('Target.attachToTarget', targetId=target, flatten=True)['sessionId']
        browser.hear = self._hear
        for domain in ('Page', 'Runtime', 'Network', 'Log', 'Inspector'):
            self.do(domain + '.enable')
        browser.call('Target.setDiscoverTargets', discover=True)
        with contextlib.suppress(ValueError):
            browser.call('Browser.setDownloadBehavior', behavior='deny')
        with contextlib.suppress(ValueError):
            self.do('Page.setInterceptFileChooserDialog', enabled=True)
        with contextlib.suppress(ValueError):
            self.do('Network.setBypassServiceWorker', bypass=True)
        if outside:
            self.do('Fetch.enable', patterns=[{'urlPattern': 'https://*'}])
        self.frame = self.do('Page.getFrameTree')['frameTree']['frame']['id']
        self.size(self.width)

    def anew(self):
        """Another page in place of one that crashed or does not answer."""
        old, self.world, self.crashed, self.busy = self.target, None, False, {}
        self.asked[old] = True
        self._begin()
        self.b.post('Target.closeTarget', targetId=old)

    def do(self, method, _wait=WAIT, **params):
        return self.b.call(method, self.s, _wait, **params)

    # -- what the browser tells --
    def _note(self, kind, **more):
        with self.lock:
            if len(self.events) < 300:
                self.events.append(dict(more, kind=kind))

    def take(self):
        """What happened since the last take: errors, failed calls, questions of the browser, new tabs."""
        with self.lock:
            out, self.events = self.events, []
        return out

    def _hear(self, method, p, session):
        if method == 'Target.targetCreated' or method == 'Target.targetInfoChanged':
            t = p['targetInfo']
            if t.get('type') == 'page' and t.get('openerId') == self.target and t.get('url') and t['url'] != 'about:blank' and t['targetId'] not in self.asked:
                self.asked[t['targetId']] = True
                self._note('tab', url=t['url'])
                self.b.post('Target.closeTarget', targetId=t['targetId'])
            return
        if session != self.s:
            return
        now = time.monotonic()
        if method == 'Page.javascriptDialogOpening':
            self._note('dialog', type=p.get('type'), text=p.get('message') or '')
            self.b.post('Page.handleJavaScriptDialog', self.s, accept=True, promptText=p.get('defaultPrompt') or 'Test')
        elif method == 'Runtime.exceptionThrown':
            d = p['exceptionDetails']
            text = ((d.get('exception') or {}).get('description') or d.get('text') or '').strip()
            f = next(iter(((d.get('stackTrace') or {}).get('callFrames')) or []), {})
            self._note('error', text=text, at=f.get('url') or d.get('url') or '', line=(f.get('lineNumber') or d.get('lineNumber') or 0) + 1)
        elif method == 'Runtime.consoleAPICalled':
            if p.get('type') in ('error', 'assert'):
                self._note('console', text=' '.join(str(a.get('value') if 'value' in a else a.get('description') or a.get('type') or '') for a in p.get('args') or [])[:600])
        elif method == 'Runtime.executionContextsCleared':
            self.world = None
        elif method == 'Runtime.executionContextDestroyed':
            if p.get('executionContextId') == self.world:
                self.world = None
        elif method == 'Network.requestWillBeSent':
            self.last = now
            r = p['request']
            with contextlib.suppress(ValueError):
                self.sites.add(urllib.parse.urlsplit(r.get('url') or '').hostname or '')
            self.asked[p['requestId']] = dict(url=r.get('url') or '', method=r.get('method') or 'GET', type=p.get('type') or '')
            if p.get('type') not in ('EventSource', 'WebSocket', 'Ping', 'Media'):
                self.busy[p['requestId']] = now
        elif method == 'Network.responseReceived':
            self.last = now
            r = p['response']
            if (r.get('status') or 0) >= 400 and not any(k.lower() == 'x-aihub-tester' for k in r.get('headers') or {}):
                a = self.asked.get(p['requestId']) or {}
                self._note('failed', status=r['status'], url=r.get('url') or '', method=a.get('method') or 'GET', type=p.get('type') or '')
            if (r.get('mimeType') or '') == 'text/event-stream':
                self.busy.pop(p['requestId'], None)
        elif method in ('Network.loadingFinished', 'Network.loadingFailed'):
            self.last = now
            self.busy.pop(p['requestId'], None)
            a = self.asked.pop(p['requestId'], None)
            if method.endswith('Failed') and not p.get('canceled') and a and isinstance(a, dict) and (p.get('errorText') or '') not in ('net::ERR_ABORTED', 'net::ERR_BLOCKED_BY_CLIENT', 'net::ERR_TUNNEL_CONNECTION_FAILED'):
                self._note('failed', status=0, url=a['url'], method=a['method'], type=a['type'], text=p.get('errorText') or '')
        elif method == 'Page.frameNavigated':
            if not p['frame'].get('parentId'):
                self.frame, self.last, self.loads = p['frame']['id'], now, self.loads + 1
        elif method == 'Page.fileChooserOpened':
            self._note('file')
        elif method == 'Inspector.targetCrashed':
            self.crashed = True
            self._note('crashed')
        elif method == 'Fetch.requestPaused':
            ok = p['request'].get('method') == 'GET' and p.get('resourceType') in ('Script', 'Stylesheet', 'Font', 'Image', 'Media')
            if ok:
                self.b.post('Fetch.continueRequest', self.s, requestId=p['requestId'])
            else:
                self.b.post('Fetch.failRequest', self.s, requestId=p['requestId'], errorReason='BlockedByClient')

    # -- the script beside the page --
    def js(self, line):
        """The value of a call of the script above (SCRIPT)."""
        for again in (False, True):
            try:
                if self.world is None:
                    self.world = self.do('Page.createIsolatedWorld', frameId=self.frame, worldName='aihub-tester')['executionContextId']
                    self.do('Runtime.evaluate', expression=SCRIPT, contextId=self.world, returnByValue=True)
                r = self.do('Runtime.evaluate', expression='aihubTester.' + line, contextId=self.world, returnByValue=True)
                if 'exceptionDetails' in r:
                    raise ValueError(str((r['exceptionDetails'].get('exception') or {}).get('description') or 'the page could not be read')[:300])
                return r['result'].get('value')
            except ValueError:
                self.world = None   # the page changed under it: once more in the new one
                if again:
                    raise
                time.sleep(0.2)

    def settle(self, most=SETTLE):
        """Wait until the page is quiet."""
        until = time.monotonic() + most
        time.sleep(0.12)
        while time.monotonic() < until and not self.b.gone and not self.crashed:
            now = time.monotonic()
            for k in [k for k, at in list(self.busy.items()) if now - at > 4]:   # a call that is held open is not waited for
                self.busy.pop(k, None)
            if not self.busy and now - self.last > QUIET:
                return
            time.sleep(0.05)

    def look(self, most=9000):
        got = self.js(f'look({int(most)})')
        if not isinstance(got, dict):
            raise ValueError('the page could not be read')
        return got

    def checks(self):
        return self.js('checks()') or []

    # -- what a person does --
    def open(self, url):
        r = self.do('Page.navigate', url=url, _wait=45)
        self.settle(12)
        return r.get('errorText') or ''

    def back(self):
        h = self.do('Page.getNavigationHistory')
        if h['currentIndex'] < 2:   # the first is the empty page it began with
            return False
        self.do('Page.navigateToHistoryEntry', entryId=h['entries'][h['currentIndex'] - 1]['id'])
        self.settle()
        return True

    def reload(self):
        self.do('Page.reload', _wait=45)
        self.settle(12)

    def size(self, name):
        w, h, touch = WIDTHS[name]
        self.do('Emulation.setDeviceMetricsOverride', width=w, height=h, deviceScaleFactor=1, mobile=False)
        self.do('Emulation.setTouchEmulationEnabled', enabled=touch)
        self.width = name
        time.sleep(0.25)

    def _mouse(self, kind, x, y, **more):
        self.do('Input.dispatchMouseEvent', type=kind, x=x, y=y, **more)

    def click(self, ref, times=1):
        """'' when it was clicked, else what was in the way."""
        p = self.js(f'at({int(ref)})')
        if p.get('gone'):
            return 'it is not on the page any more'
        if p.get('hidden'):
            return 'it cannot be seen'
        if p.get('disabled'):
            return 'it is disabled'
        if not p['ok']:
            return 'it lies outside the window' if p.get('off') else 'something lies over it: ' + p['over']
        self._mouse('mouseMoved', p['x'], p['y'])
        for n in range(1, times + 1):
            self._mouse('mousePressed', p['x'], p['y'], button='left', buttons=1, clickCount=n)
            self._mouse('mouseReleased', p['x'], p['y'], button='left', buttons=0, clickCount=n)
        self.settle()
        return ''

    def hover(self, ref):
        p = self.js(f'at({int(ref)})')
        if p.get('gone') or p.get('hidden'):
            return 'it is not there'
        self._mouse('mouseMoved', p['x'], p['y'])
        self.settle(2)
        return ''

    def type(self, ref, text, enter=False):
        p = self.js(f'at({int(ref)})')
        if p.get('gone'):
            return 'it is not on the page any more'
        if p.get('disabled'):
            return 'it is disabled'
        if p.get('tag') == 'SELECT' or p.get('type') in ('date', 'time', 'datetime-local', 'month', 'week', 'color', 'range'):
            return self.fill(ref, text)
        if p.get('type') in ('checkbox', 'radio', 'file', 'submit', 'button'):
            return 'nothing can be typed there'
        why = self.click(ref)
        if why:
            return why
        if not self.js(f'focus({int(ref)})'):
            return 'it does not take the keyboard'
        if text:
            self.do('Input.insertText', text=text)
        else:
            self.press('Delete')
        if enter:
            return self.press('Enter')
        self.settle(2)
        return ''

    def fill(self, ref, text):
        why = self.js(f'fill({int(ref)},{json.dumps(text)})')
        self.settle(3)
        return why

    def press(self, key):
        if key not in KEYS:
            return 'there is no such key here'
        name, code, text = KEYS[key]
        more = dict(key=name, code='Space' if key == 'Space' else key, windowsVirtualKeyCode=code, nativeVirtualKeyCode=code)
        self.do('Input.dispatchKeyEvent', type='keyDown' if text else 'rawKeyDown', **({'text': text} if text else {}), **more)
        self.do('Input.dispatchKeyEvent', type='keyUp', **more)
        self.settle()
        return ''

    def scroll(self, down=True, ref=None):
        moved = self.js(f"scroll({'null' if ref is None else int(ref)},{'true' if down else 'false'})")
        time.sleep(0.3)
        return '' if moved else 'there is nothing more that way'

    def picture(self, ref=None):
        """A JPEG of what the window shows, with a red frame round element ref, or None."""
        try:
            if self.crashed or self.b.gone:
                return None
            if ref is not None:
                with contextlib.suppress(ValueError):
                    self.js(f'mark({int(ref)})')
            for quality in (72, 45, 25):
                data = base64.b64decode(self.do('Page.captureScreenshot', format='jpeg', quality=quality)['data'])
                if len(data) <= SHOT_MAX:
                    return data
        except (ValueError, KeyError, Gone):
            pass   # a fault without its picture is still one
        finally:
            if ref is not None:
                with contextlib.suppress(ValueError, Gone):
                    self.js('unmark()')
        return None


def route(url):
    """Where on the app this is: its path with what looks like an id taken out, so one page is one page."""
    u = urllib.parse.urlsplit(url or '')
    path = '/'.join(':id' if re.fullmatch(r'\d+|[0-9a-f]{8,}|[0-9a-f-]{32,}|[A-Za-z0-9_-]{20,}', p) else p for p in (u.path or '/').split('/'))
    hash_ = re.sub(r'\d+', ':id', u.fragment) if u.fragment.startswith('/') or u.fragment.startswith('!') else ''
    return (path + ('#' + hash_ if hash_ else ''))[:200]
