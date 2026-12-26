"""New errors after a deploy (client aihub-1.99.0, hub 1.278.0; docs/new-errors-after-a-deploy.md): what a project's own log says that it did not say before.

For a project that this computer deploys into a Docker stack (docker_deploy.py), and only while its owner switched it on for that project on the hub
(app_errors_want) and nobody said "app_errors": false in agent.json here:

- When: 60, 300, 900 and 3600 seconds after a deploy (.aihub/docker-deployed changed), then once an hour, and once just before the next deploy takes the
  containers away. Each look is a job of its own beside the receiver's loop (receiver_jobs.py).
- A look reads what the project's containers logged since the last one: at most LINES lines and BYTES bytes of each, SECONDS in all. A log that is longer is
  said to be ("cut"), and only its newest lines count.
- find() takes errors out of it: a stack (Python, Node, Java, Go) is one error, an error level in a plain or JSON line, an answer 5xx in an access log.
- Clean.text() cleans a whole text before anything is cut off it: the values this computer keeps, the hub's patterns for secrets, then addresses, ids, times and
  numbers. Of a stack only the places are sent, never the lines of code, which may hold a password.
- The key of an error is its service, type, place (without the line's number, which moves) and its message without what changes. Keys seen within DAYS days are
  known; the first hour only learns. A key that nobody knew is told to the hub, SHOWN of them for a deploy, the rest as a number. Of those told already the
  hub hears how often they came.

The log is written by the app, and often by strangers through it. It is data: nothing in it is run, followed or taken for an instruction.
State: app-errors/<project's hash>.json beside the config, for this user only. Every function takes `hub`, the running aihub program."""
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import docker_deploy as dd

KIND = '_errors'                     # this computer's own job (receiver_jobs.py): the hub knows nothing of it
AFTER = (60, 300, 900, 3600)         # seconds after a deploy
EVERY = 3600
LEARN = 3600                         # seconds from the first look on in which everything counts as known
FIRST = '24h'                        # how far back the first look goes
DAYS, KEYS = 14, 3000                # how long, and how many, keys are known
LINES, BYTES, SECONDS = 20000, 4 << 20, 20
LINE, LONG = 8000, 1 << 16           # characters of one line that are looked at, and of a JSON line
CLEANING = 20                        # seconds for cleaning what was found
SHOWN = 20                           # errors told for one revision
MESSAGE, STACK, STACK_LINE = 500, 5, 200
ASK, OLD_HUB = 600, 3600             # seconds between two questions to the hub; and to one that does not know this
CONTAINERS = 20
_ASKED = dict(at=0.0, on=None, wait=ASK, deploys=None)


# ---- lines -------------------------------------------------------------------------------------------------------------------------------------
_ESC = re.compile(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]{0,2000}(?:\x07|\x1b\\)?|[@-Z\\-_])')
_ODD = re.compile('[\x00-\x08\x0b-\x1f\x7f-\x9f' + ''.join(map(chr, (0xad, 0x34f, 0x61c, 0x115f, 0x1160, 0x17b4, 0x17b5, 0x3164, 0xfeff, 0xffa0, 0xfffd))) + chr(0x180b) + '-' + chr(0x180f)
                  + chr(0x200b) + '-' + chr(0x200f) + chr(0x2028) + chr(0x2029) + chr(0xfe00) + '-' + chr(0xfe0f) + chr(0xfff9) + '-' + chr(0xfffb) + chr(0xe0000) + '-' + chr(0xe0fff) + chr(0x202a) + '-' + chr(0x202e) + chr(0x2060) + '-' + chr(0x2069)
                  + chr(0xd800) + '-' + chr(0xdfff) + ']')


def visible(text):
    """Without colours, control characters, those that turn text round and those that nobody sees. A tab stays: a stack is told by it."""
    return _ODD.sub('', _ESC.sub('', text))


def head(text, n):
    """The first n characters, cut where a word ends: half a password would no longer be known for one."""
    if len(text) <= n:
        return text
    part = text[:n]
    at = max(part.rfind(c) for c in ' \t",;')
    return part[:at] if at > 0 else ''


# ---- finding errors ----------------------------------------------------------------------------------------------------------------------------
_TRACE = 'Traceback (most recent call last):'
_PY_FRAME = re.compile(r'^\s+File "([^"]{1,400})", line (\d+)(?:, in (.{1,200}))?')
_PY_EXC = re.compile(r'^([A-Za-z_][\w.]{0,150})(?::\s?(.*))?$')
_CHAIN = ('During handling of the above exception', 'The above exception was the direct cause')
_AT = re.compile(r'^\s+at\s+(\S.{0,400})')
_MORE = re.compile(r'^\s*(?:\.\.\. \d+ (?:more|common frames)|Suppressed: )')
_CAUSE = re.compile(r'^\s*(?:Caused by|\[cause\]): (.*)')
_NAMED = re.compile(r'(?<![\w$.])((?:[A-Za-z_$][\w$]{0,80}\.){0,12}[A-Za-z_$]?[\w$]{0,80}(?:Error|Exception|Throwable))\b(?: \[[A-Z0-9_]{1,60}\])?(?::\s?(.*))?')
_GO = re.compile(r'(?:^|\s)(?:panic(?: serving \S{1,80})?|fatal error): (.*)')
_GO_FILE = re.compile(r'^\t(\S{1,400}\.(?:go|s)):(\d+)')
_LEVEL = re.compile(r'(?<![\w.\-/])(TRACE|DEBUG|INFO|NOTICE|WARN(?:ING)?|ERROR|FATAL|CRITICAL|SEVERE|PANIC|EMERG(?:ENCY)?|ALERT)(?![\w\-/=])')
_LEVEL_LOW = re.compile(r'\blevel=["\']?(error|fatal|critical|panic|alert|emerg)\b|\[(error|crit|critical|alert|emerg|fatal)\]|^(?:error|fatal|critical|uncaught exception|unhandled rejection)\s?[:\]]', re.I)
_BAD = {'ERROR', 'FATAL', 'CRITICAL', 'SEVERE', 'PANIC', 'EMERG', 'EMERGENCY', 'ALERT', 'ERR', 'CRIT'}
_HTTP = re.compile(r'"(GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS) (\S{1,2000})(?: HTTP/[\d.]+)?"\s+(5\d\d)\b')
_LIBRARY = re.compile(r'node_modules|node:|\binternal/|site-packages|dist-packages|/lib/python3|\bjava\.|\bjavax\.|\bjdk\.|\bsun\.|^runtime[./]|^panic\(|^testing\.')
_PREFIX = re.compile(r'^\W*(?:\d{4}[-/]\d\d[-/]\d\d[T ])?(?:\d{1,2}:\d\d(?::\d\d)?(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)?[\s\]|,:-]*')


def _error(kind, type_, message, frames=(), at=0):
    """frames: (place without the line's number, the whole place), the nearest first."""
    own = next((f for f in frames if not _LIBRARY.search(f[1])), frames[0] if frames else ('', ''))
    return dict(kind=kind, type=type_, message=message, place=own[0], stack=[f[1] for f in frames], at=at)


def _python(lines, i):
    """(error or None when the log ends before the exception is named, the next line's index)."""
    while True:
        frames, j = [], i + 1
        while j < len(lines) and (not lines[j].strip() or lines[j][0] in ' \t'):
            m = _PY_FRAME.match(lines[j])
            if m:
                frames.append((f"{os.path.basename(m[1])} {m[3] or ''}".strip(), f"{m[1]}:{m[2]}" + (f' in {m[3]}' if m[3] else '')))
            j += 1
        if j >= len(lines):
            return None, j
        m = _PY_EXC.match(lines[j].strip())
        found = _error('stack', m[1] if m else '', (m[2] or '') if m else lines[j].strip(), frames[::-1])
        k = j + 1
        while k < len(lines) and k < j + 4 and not lines[k].strip():
            k += 1
        if k < len(lines) and lines[k].startswith(_CHAIN):
            k += 1
            while k < len(lines) and not lines[k].strip():
                k += 1
            if k < len(lines) and lines[k].strip() == _TRACE:
                i = k
                continue
        return found, j + 1


def _place(text):
    """'fn (/app/src/a.js:3:9)', 'com.shop.Order.pay(Order.java:12)' -> the function and file without numbers."""
    m = re.match(r'(.*?)\s?\(([^()]*)\)\s*$', text)
    name, where = (m[1], m[2]) if m else ('', text)
    where = re.sub(r'(?::\d+){1,2}$', '', re.split(r'[\\/]', where)[-1])
    return f'{name} {where}'.strip()


def _at(lines, i):
    """An error whose stack is made of lines `    at ...` (Node, Java, .NET); lines[i] is the line before the first."""
    def named(text):
        m = _NAMED.search(text)
        return (m[1], m[2] or '') if m else ('', _PREFIX.sub('', text).strip())
    (type_, message), frames, j = named(lines[i]), [], i + 1
    while j < len(lines):
        m = _AT.match(lines[j])
        if m:
            frames.append((_place(m[1]), m[1]))
        elif cause := _CAUSE.match(lines[j]):   # the first cause is what went wrong
            (type_, message), frames = named(cause[1]), []
        elif not _MORE.match(lines[j]):
            break
        j += 1
    return _error('stack', type_, message, frames), j


def _go(lines, i, message):
    j, frames, name = i + 1, [], ''
    while j < len(lines) and j < i + 6 and not lines[j].startswith('goroutine '):
        j += 1
    if j >= len(lines) or not lines[j].startswith('goroutine '):
        return _error('stack', 'panic', message), i + 1
    j += 1
    while j < len(lines) and lines[j].strip():
        m = _GO_FILE.match(lines[j])
        if m and name:
            frames.append((re.sub(r'\([^()]*\)$', '', name), f"{re.sub(r'[(][^()]*[)]$', '', name)} ({m[1]}:{m[2]})"))
            name = ''
        elif not lines[j][0].isspace():
            name = lines[j].strip()
        else:
            break
        j += 1
    return _error('stack', 'panic', re.sub(r' \[recovered\]$', '', message), frames), j


def _first(d, *names):
    return next((d[n] for n in names if d.get(n) not in (None, '')), None)


def _json(d):
    """An error in a JSON log line, or None."""
    level = _first(d, 'level', 'severity', 'lvl', 'levelname', 'log.level', 'loglevel')
    bad = level.upper() in _BAD if isinstance(level, str) else isinstance(level, (int, float)) and not isinstance(level, bool) and 50 <= level <= 100   # pino and bunyan: 50 error, 60 fatal
    message = _first(d, 'msg', 'message', 'event', 'log')
    what = _first(d, 'err', 'error', 'exception', 'exc_info')
    stack = _first(d, 'stack', 'stack_trace', 'stacktrace', 'stackTrace', 'traceback')
    kind = ''
    if isinstance(what, dict):
        kind = str(_first(what, 'type', 'name', 'class', 'kind') or '')
        stack = stack or _first(what, 'stack', 'stack_trace', 'stacktrace', 'traceback')
        what = _first(what, 'message', 'msg')
    if bad:
        for text in (stack, what, message):
            if isinstance(text, str) and '\n' in text:
                inner = find([(0, head(visible(x), LINE)) for x in text.split('\n')[:400]])
                inner = [e for e in inner if e['kind'] == 'stack']
                if inner:
                    return inner[-1]
        said = [str(x) for x in (message, what) if isinstance(x, (str, int, float)) and x is not True]
        return _error('level', kind, ': '.join(dict.fromkeys(said)) or 'An error without a message')
    res = d.get('res') if isinstance(d.get('res'), dict) else {}
    status = _first(d, 'status', 'statusCode', 'status_code') or _first(res, 'statusCode', 'status')
    if isinstance(status, (int, str)) and re.fullmatch(r'5\d\d', str(status)):
        req = d.get('req') if isinstance(d.get('req'), dict) else d.get('request') if isinstance(d.get('request'), dict) else {}
        path = _first(d, 'path', 'url', 'uri') or _first(req, 'url', 'path', 'uri')
        if isinstance(path, str):
            return _http(str(_first(d, 'method') or _first(req, 'method') or ''), path, str(status))
    return None


def _http(method, path, status):
    path = re.sub(r'^https?://[^/]*', '', path).split('?')[0].split('#')[0]
    return dict(_error('http', 'HTTP ' + status, f'{method} {path}'.strip()), place=path)


def _bad_level(text):
    """Whether a plain line is an error by its level: the first level word in it counts, so that INFO about an ERROR is none."""
    m = _LEVEL.search(text[:200])
    return m[1] in _BAD if m else bool(_LEVEL_LOW.search(text[:200]))


def find(rows, whole=True):
    """The errors in rows of (time, text): dicts of kind, type, message, place, stack, at. A stack is one error. whole=False: a stack that goes on to the
    last line may not be all there; its rows' index comes back as the second value then, for the next look."""
    lines, out, i, open_ = [r[1] for r in rows], [], 0, len(rows)
    while i < len(lines):
        text, start, found = lines[i], i, None
        after = lines[i + 1] if i + 1 < len(lines) else ''
        if text.lstrip()[:1] == '{' and text.rstrip()[-1:] == '}':
            try:
                d = json.loads(text)
            except (ValueError, RecursionError):
                d = None
            if isinstance(d, dict):
                found = _json(d)
                if found:
                    out.append(dict(found, at=rows[i][0]))
                i += 1
                continue
        if text.rstrip().endswith(_TRACE):
            found, i = _python(lines, i)
        elif _AT.match(after) and not _AT.match(text) and text.strip():
            found, i = _at(lines, i)
        elif m := _GO.search(text):
            found, i = _go(lines, i, m[1])
        elif m := _HTTP.search(text):
            found, i = _http(m[1], m[2], m[3]), i + 1
        elif _bad_level(text):
            i += 1
            near = next((k for k in range(i, min(i + 2, len(lines))) if lines[k].strip()), None)
            if near is not None and (lines[near].rstrip().endswith(_TRACE) or near + 1 < len(lines) and _AT.match(lines[near + 1]) and _NAMED.match(lines[near].strip())):
                continue   # the stack that follows says it better
            m = _LEVEL.search(text[:200])
            message = text[m.end():].lstrip(' \t:]|-') if m else _PREFIX.sub('', text)
            named = _NAMED.search(message)
            found = _error('level', named[1] if named else '', message)
        else:
            i += 1
            continue
        if i >= len(lines) and (found is None or found['kind'] == 'stack'):
            open_ = start
        if found:
            out.append(dict(found, at=rows[start][0]))
    return out if whole else (out, open_)


# ---- cleaning ----------------------------------------------------------------------------------------------------------------------------------
_NUMBERLESS = (
    (re.compile(r'(?i)\b[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,190}\.[a-z]{2,24}\b'), '<email>'),
    (re.compile(r'\b[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}\b'), '<id>'),
    (re.compile(r'\b\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d)?(?:[.,]\d{1,9})?)?(?: ?(?:Z|[+-]\d\d:?\d\d)\b)?'), '<time>'),
    (re.compile(r'(?<![\w:])(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}(?![\w:])'), '<id>'),
    (re.compile(r'\b\d{1,2}:\d\d:\d\d(?:[.,]\d{1,9})?\b'), '<time>'),
    (re.compile(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?![\d.])'), '<ip>'),
    (re.compile(r'(?<![\w:])\[?(?:(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}|(?:[0-9a-fA-F]{1,4}:){1,7}(?::[0-9a-fA-F]{1,4}){1,6}|::(?:[0-9a-fA-F]{1,4}:){0,6}[0-9a-fA-F.]{1,15})\]?(?::\d{1,5})?(?![\w:])'), '<ip>'),
    (re.compile(r'\b0x[0-9a-fA-F]+\b'), '<id>'),
)
# What a password is called, and the value beside it, in quotes too: the body of a request that failed is often in a log. The shared patterns (carry_redact.py) know NAME=value.
_CALLED = re.compile(r'''(?i)((?:(?:password|passwd|passphrase|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|credentials?|[_-]token)\w{0,20}|\b(?:pass|pin|cvv|cvc)\b)(?:\\{0,3}["'])?\s{0,3}(?:=>|[:=])\s{0,3}'''
                     r'''|\btoken(?:=|\\{0,3}["']\s{0,3}:\s{0,3}))(?:\\{0,3}"[^"]{1,2000}"?|\\{0,3}'[^']{1,2000}'?|[^\s"',;&{}\[\]()<>\\]{1,2000})''')
_LONG = re.compile(r'[A-Za-z0-9_+=-]{8,}')
_NUMBER = re.compile(r'(?<![\w.])-?\d+(?:[.,]\d+)*|(?<=[A-Za-z_])\d{4,}')
_QUOTED = re.compile(r'"[^"]{0,400}"|\'[^\']{0,400}\'|`[^`]{0,400}`')
_HOMES = re.compile(r'(/home/|/Users/|\\Users\\)[^/\\\s:"\']+')


def _long(m):
    s = m[0]
    digits = sum(c.isdigit() for c in s)
    if re.fullmatch(r'[0-9a-fA-F]{8,}', s) and digits and not s.isdigit():
        return '<id>'
    letters = any(c.islower() for c in s) and any(c.isupper() for c in s)
    return '<token>' if len(s) >= 20 and digits >= 2 and (letters or digits >= 5) and not s.isdigit() else s


class Clean:
    """Takes out of a text what must not leave this computer, and what differs from one time to the next."""

    def __init__(self, hub, project=''):
        self.hub, self.values = hub, []
        with contextlib.suppress(RuntimeError, OSError, ValueError):
            self.values = hub.secret_env(project, 'deploys')[1]

    def secrets(self, text):
        """The whole text, before any cut: the values kept here, then the hub's patterns. A kept value that is still in it: nothing of it goes."""
        from .carry_redact import redact
        text = redact(self.hub.secret_scrub(visible(text), self.values))   # visible: what a JSON line wrote with a backslash is a character only now
        text = _CALLED.sub(r'\1[redacted]', text)
        try:
            return '[left out here: it holds a secret]' if self.hub.secrets_in(text) else text
        except Exception:
            return '[left out here: it could not be checked]'

    def text(self, text):
        text = _HOMES.sub(r'\1<user>', self.secrets(text))
        text = re.sub(r'(https?://[^\s"\'<>?#]{1,2000})[?#][^\s"\'<>]*', r'\1', text)
        for pattern, name in _NUMBERLESS:
            text = pattern.sub(name, text)
        return ' '.join(_NUMBER.sub('<n>', _LONG.sub(_long, text)).split())

    def place(self, text):
        """A line of a stack: its file and line number stay."""
        text = _HOMES.sub(r'\1<user>', self.secrets(text))
        for pattern, name in _NUMBERLESS:
            text = pattern.sub(name, text)
        return ' '.join(_LONG.sub(_long, text).split())

    def error(self, service, e):
        """What the hub may hear of an error, with its key."""
        message, type_, place = self.text(e['message']), self.text(e['type'])[:120], self.text(e['place'])[:200]
        same = _QUOTED.sub('<text>', message)
        key = hashlib.sha256('\n'.join((service, e['kind'], type_, place, same)).encode('utf-8', 'replace')).hexdigest()[:24]
        said = f'{type_}: {message}' if type_ and e['kind'] == 'stack' and message else (f'{message} answered {e["type"][5:]}' if e['kind'] == 'http' else message) or type_
        return dict(key=key, service=service, kind=e['kind'], message=_cut(said, MESSAGE), stack=[_cut(self.place(x), STACK_LINE) for x in e['stack'][:STACK]])


def _cut(text, n):
    return text if len(text) <= n else text[:n - 1].rstrip() + chr(0x2026)


# ---- reading the log ---------------------------------------------------------------------------------------------------------------------------
def containers(project, stack):
    """[(id, service, image id)] of the project's containers in its stack, also those that stopped: a crash is said last."""
    r = dd._docker(['ps', '-a', '--filter', 'label=com.docker.compose.project=' + stack, '--filter', f'label={dd.LABEL}={project}', '--format', '{{.ID}}\t{{.Label "com.docker.compose.service"}}'])
    rows = [line.split('\t') for line in (r.stdout or '').splitlines()] if r.returncode == 0 else []
    rows = [(x[0].strip(), x[1].strip()) for x in rows if len(x) == 2 and re.fullmatch(r'[0-9a-f]{6,64}', x[0].strip()) and dd.SERVICE_RE.fullmatch(x[1].strip())][:CONTAINERS]
    if not rows:
        return []
    got = dd._docker(['inspect', '--format', '{{.Image}}', *[x[0] for x in rows]])
    images = (got.stdout or '').split() if got.returncode == 0 else []
    return [(*x, images[i] if len(images) == len(rows) else '') for i, x in enumerate(rows)]


def read(cid, since, seconds):
    """([(time as Docker writes it, text)], whether the log was longer than one look takes, whether Docker can read it at all)."""
    exe = shutil.which('docker')
    if not exe or seconds <= 0:
        return [], bool(exe), True
    try:
        proc = subprocess.Popen([exe, 'logs', '--timestamps', '--since', since, '--tail', str(LINES), cid], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError:
        return [], False, False
    late = threading.Timer(seconds, proc.kill)
    late.daemon = True
    late.start()
    data = b''
    try:
        while len(data) < BYTES and (part := proc.stdout.read(min(1 << 16, BYTES - len(data)))):
            data += part
    finally:
        cut = len(data) >= BYTES or not late.is_alive()
        late.cancel()
        with contextlib.suppress(OSError):
            proc.kill()
        proc.stdout.close()
        proc.wait()
    lines = data.split(b'\n')
    if cut or lines and not lines[-1]:
        lines = lines[:-1]   # half a line, or nothing after the last one
    rows = []
    for line in lines:
        when, _, text = line.partition(b' ')
        if re.fullmatch(rb'\d{4}-\d\d-\d\dT[\d:.]{8,20}(?:Z|[+-]\d\d:\d\d)', when):
            whole = LONG if text[:1] == b'{' else LINE   # a JSON line is one or it is nothing
            rows.append((when.decode(), head(visible(text[:whole * 4 + 4].decode('utf-8', 'replace')), whole)))
    return rows, cut or len(lines) >= LINES, not (not rows and data.startswith(b'Error response from daemon'))


# ---- what is known here ------------------------------------------------------------------------------------------------------------------------
def _file(hub, project):
    return hub.CONFIG.with_name('app-errors') / (hashlib.sha256(project.encode()).hexdigest()[:24] + '.json')


def state(hub, project):
    try:
        s = hub.load(_file(hub, project))
    except (OSError, ValueError):
        s = {}
    s = s if isinstance(s, dict) else {}
    for k, kind, empty in (('keys', dict, {}), ('last', dict, {}), ('unsent', dict, {})):
        if not isinstance(s.get(k), kind):
            s[k] = empty
    return s


def _stamp(root):
    """When the last deploy went live here, by the file that notes it; None before the first."""
    try:
        return (Path(root) / '.aihub' / 'docker-deployed').stat().st_mtime
    except OSError:
        return None


def due(s, deployed, now):
    """Whether it is time to look: at the next of AFTER since the deploy, else EVERY seconds after the last look."""
    looked = s.get('looked') or 0
    if not looked or looked > now + 60:
        return True   # never yet, or the clock went back
    if deployed is not None and deployed <= now:
        nexts = [deployed + a for a in AFTER if deployed + a > looked]
        if nexts and nexts[0] <= now:
            return True
        if looked < deployed:
            return False   # the first look after a deploy waits its minute
    return now - looked >= EVERY


def projects(hub, conf):
    """{project: (entry, stack)} of what this computer deploys into Docker for the hub, previews left out."""
    out = {}
    if dd.allowed(conf):
        for pid, entry in (conf.get('projects') or {}).items():
            spec = entry.get('docker_stack') if isinstance(entry, dict) else None
            if isinstance(spec, dict) and not spec.get('preview') and dd.STACK_RE.fullmatch(str(spec.get('stack') or '')) and entry.get('dir'):
                out[pid] = (entry, spec['stack'])
    return out


# ---- a look ------------------------------------------------------------------------------------------------------------------------------------
def _revision(root, service, image, live):
    """The revision a container runs: after a rollback the images are an older one's (docker-history.json)."""
    seen = dd.history(root)
    if not image or (seen.get(str(live)) or {}).get(service, ['', image])[1] == image:
        return live
    return max((int(r) for r, svcs in seen.items() if r.isdigit() and (svcs.get(service) or ['', ''])[1] == image), default=live)


def look(hub, project, tell=True):
    """One look at a project's log. Returns what the hub was told, or None."""
    conf = hub.agent_settings()
    entry, stack = projects(hub, conf).get(project) or (None, '')
    if not entry or conf.get('app_errors') is False:
        return None
    root, now, s = Path(entry['dir']).expanduser(), time.time(), state(hub, project)
    live = dd.deployed(root)
    if s.get('revision') != live:
        s['before'], s['revision'] = s.get('revision') or 0, live
        s['more'] = 0
    s.setdefault('since', now)
    if s['since'] > now:
        s['since'] = now
    learning = now - s['since'] < LEARN and not s.get('learned')
    if not learning:
        s['learned'] = True
    clean, end, cut, here, last = Clean(hub, project), time.monotonic() + SECONDS, False, containers(project, stack), {}
    groups, seen, unread = {}, {}, 0
    for cid, service, image in here:
        since = s['last'].get(cid)
        rows, longer, can = read(cid, since or (FIRST if learning or not s['last'] else str(int(max(0, min(now, s.get('looked') or now) - 60)))), end - time.monotonic())
        cut, unread = cut or longer, unread + (not can)
        rows = [r for r in rows if not since or r[0] > since]
        errors, whole = find(rows, False)
        if whole < len(rows) and rows and _age(rows[whole][0], time.time()) < 5:   # a stack that is being written now: the next look has all of it
            errors = [e for e in errors if e['at'] != rows[whole][0]]
            rows = rows[:whole]
        last[cid] = rows[-1][0] if rows else since or ''
        rev = _revision(root, service, image, live)
        for e in errors:
            raw = (service, e['kind'], e['type'], e['place'], re.sub(r'\d+', '0', e['message']))
            x = seen.get(raw)
            if x is None:
                if time.monotonic() > end + CLEANING:
                    cut = True
                    break
                x = seen[raw] = clean.error(service, e)
            g = groups.setdefault(x['key'], dict(x, count=0, first=e['at'], last=e['at'], revision=rev))
            g['count'] += 1
            g['first'], g['last'], g['revision'] = min(g['first'], e['at']), max(g['last'], e['at']), max(g['revision'], rev)
    if here:   # Docker away for a moment: where the last look ended is still true
        s['last'] = {k: v for k, v in last.items() if v}
    shown = sum(1 for k in s['keys'].values() if k[2] and k[1] == live)
    for key, g in groups.items():
        known = s['keys'].get(key)
        if known is None and not learning and now - _age(g['first'], now) >= s['since'] + LEARN:   # one of the first hour, seen by the look after it, counts as known too
            told = shown < SHOWN
            shown += told
            if not told:
                s['more'] = (s.get('more') or 0) + 1
            known = [now, g['revision'], told]
        elif known is None:
            known = [now, g['revision'], False]
        s['keys'][key] = [now, known[1], known[2]]
        if known[2]:
            old = s['unsent'].get(key)
            s['unsent'][key] = dict(g, count=g['count'] + (old or {}).get('count', 0), first=min(g['first'], (old or g)['first']))
    s['keys'] = dict(sorted(((k, v) for k, v in s['keys'].items() if now - v[0] < DAYS * 86400), key=lambda x: -x[1][0])[:KEYS])
    s['looked'] = now
    data = dict(n=int(s.get('n') or 0) + 1, revision=live, before=s.get('before') or 0, learning=max(0, round(LEARN - (now - s['since']))) if learning else 0, cut=cut, more=s.get('more') or 0, containers=len(here), unread=unread,
                deployed=_ago(_stamp(root), now), errors=[dict({k: v for k, v in g.items() if k not in ('first', 'last')}, first=_age(g['first'], now), last=_age(g['last'], now)) for g in list(s['unsent'].values())[:200]])
    _keep(hub, project, s)
    if not tell:
        return data
    try:
        hub.api('app_errors_report', _retries=False, _timeout=30, project_id=project, data=data)
    except RuntimeError as e:
        if 'Unknown operation' in str(e):
            return None
        raise   # said in the log; what was found is kept and goes with the next look
    s['n'], s['unsent'] = data['n'], {}
    _keep(hub, project, s)
    return data


def _keep(hub, project, s):
    path = _file(hub, project)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    hub.save(path, s)


def _ago(at, now):
    return None if at is None else max(0, round(now - at))


def _age(when, now):
    """Seconds since a time as Docker writes it."""
    import calendar
    m = re.match(r'(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)[.\d]*(Z|([+-])(\d\d):(\d\d))', when)
    if not m:
        return 0
    at = calendar.timegm(tuple(int(m[i]) for i in range(1, 7)))
    if m[8]:
        at -= (1 if m[8] == '+' else -1) * (int(m[9]) * 3600 + int(m[10]) * 60)
    return max(0, round(now - at))


# ---- the receiver ------------------------------------------------------------------------------------------------------------------------------
def job(project):
    return dict(id='errors-' + hashlib.sha256(project.encode()).hexdigest()[:24], kind=KIND, project=project)


def tick(hub):
    """In the receiver's loop: ask the hub now and then for which projects this is on, and give a look that is due to a job of its own."""
    if not hub.CONFIG.exists():
        return []
    conf, now = hub.agent_settings(), time.time()
    here = projects(hub, conf)
    if not here:
        return []
    deploys = {p: _stamp(Path(e['dir']).expanduser()) for p, (e, _) in here.items()}
    refuses = conf.get('app_errors') is False
    if not 0 <= now - _ASKED['at'] < _ASKED['wait'] or _ASKED['wait'] == ASK and _ASKED['deploys'] not in (None, deploys):
        _ASKED.update(at=now, wait=ASK, deploys=deploys)
        try:
            got = hub.api('app_errors_want', _retries=False, _timeout=20, projects=sorted(here), refuses=refuses)
            _ASKED['on'] = [p for p in got.get('on') or [] if p in here] if isinstance(got, dict) else []
        except RuntimeError as e:
            if 'Unknown operation' in str(e):
                _ASKED.update(wait=OLD_HUB, on=[])
            else:
                raise
        for p in here:
            if p not in _ASKED['on']:
                with contextlib.suppress(OSError):
                    _file(hub, p).unlink()   # switched off: nothing of the log is kept here either
    out = []
    if refuses:
        return out
    from . import receiver_jobs as jobs
    going = None
    for p in _ASKED['on'] or []:
        if due(state(hub, p), deploys[p], now):
            going = {j['id'] for j in jobs.listed(hub)} if going is None else going
            j = job(p)
            if j['id'] not in going:
                jobs.add(hub, j, 'errors:' + p, lane='watch')
                out.append(p)
    return out


def app_errors_tick(hub):
    try:
        return tick(hub)
    except Exception as e:
        hub.log('New errors after a deploy: ' + (str(e) or repr(e))[:200])
        return []


def run(hub, task):
    """The job itself, in a process of its own."""
    p = str(task.get('project') or '')
    try:
        got = look(hub, p)
        if got and got['errors']:
            hub.log(f"{p}: {len(got['errors'])} error(s) in the app's log told to the hub")
    except Exception as e:
        hub.log(f'{p}: the app\'s log could not be looked at: ' + (str(e) or repr(e))[:200])


def before_deploy(hub, project):
    """Just before a deploy takes the containers away (docker_deploy.deploy): what they logged since the last look is from before."""
    with contextlib.suppress(Exception):
        if _file(hub, project).exists():
            look(hub, project, tell=False)
