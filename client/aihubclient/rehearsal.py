"""A rehearsal of an installation on this computer (client aihub-1.83.0, hub 1.166.0; docs/install-checks.md).

The hub's owner can ask a computer to rehearse a setup before it is moved there (task "rehearse", named offline or online), and anyone can
run `aihub.py rehearse [--online]` on a computer, even a blank one with no hub set up. It looks only at this computer, in a blank folder of
its own that it removes afterwards, and changes nothing: no setting, no agent.json, no install, no download, no container started.

What it reports: the operating system, Python, CPUs, memory and free disk; GPUs and the local model services that answer on this computer's
own loopback address (aihubclient/local_ai.py); which agent programs are on the PATH; whether Docker is installed, whether its daemon answers,
whether this user may use it without sudo, and whether Compose is there. While it runs, every network connection it tries is recorded:
offline (the default) allows only the loopback address, online also the hub's own address. A connection anywhere else is refused and
listed, so a setup that should work offline shows zero unexpected outbound calls. The answer ends with one line "Rehearsal: {json}" that the
hub compares with what the setup needs.
"""
import contextlib
import ipaddress
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

KNOWN_AGENTS = ('claude', 'codex', 'opencode', 'gemini', 'aider', 'goose', 'qwen', 'cursor-agent', 'ollama', 'llama-server', 'lms', 'vllm')
MAX_RECORDED = 50


def _loopback(host):
    if host in ('localhost', 'localhost.localdomain'):
        return True
    try:
        return ipaddress.ip_address(str(host).split('%')[0]).is_loopback
    except ValueError:
        return False


class Guard:
    """Records, and refuses, every connection to anything but the loopback address and the allowed hosts while it is on."""
    def __init__(self, allow=()):
        self.allow = {h.lower() for h in allow if h}
        self.seen = []

    def ok(self, host):
        return _loopback(host) or str(host).lower() in self.allow

    def note(self, host, port, allowed):
        if len(self.seen) < MAX_RECORDED:
            self.seen.append(dict(host=str(host)[:120], port=port if isinstance(port, int) else None, allowed=allowed))

    @contextlib.contextmanager
    def on(self):
        real_connect, real_ex, real_gai = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo
        guard = self

        def check(addr):
            if isinstance(addr, tuple) and addr:
                host, port = addr[0], (addr[1] if len(addr) > 1 else None)
                allowed = guard.ok(host)
                if not allowed or not _loopback(host):
                    guard.note(host, port, allowed)
                if not allowed:
                    raise OSError(f'blocked by the rehearsal: {host} is not this computer')

        def connect(sock, addr):
            check(addr)
            return real_connect(sock, addr)

        def connect_ex(sock, addr):
            check(addr)
            return real_ex(sock, addr)

        def getaddrinfo(host, port, *a, **k):
            if host is not None and not guard.ok(host):
                guard.note(host, port, False)
                raise socket.gaierror(f'blocked by the rehearsal: {host} is not this computer')
            return real_gai(host, port, *a, **k)

        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo
        try:
            yield self
        finally:
            socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = real_connect, real_ex, real_gai


def _run(cmd, timeout=15):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or '') + (r.stderr or '')
    except (OSError, subprocess.SubprocessError) as e:
        return None, str(e)


def docker_facts():
    """{installed, daemon, permission, compose, why}: whether Docker can be used here by this user."""
    if not shutil.which('docker'):
        return dict(installed=False, daemon=False, permission=False, compose=False, why='Docker is not installed')
    code, out = _run(['docker', 'info', '--format', '{{.ServerVersion}}'])
    low = out.lower()
    permission = not ('permission denied' in low or 'access is denied' in low)
    daemon = code == 0
    why = '' if daemon else ('this user may not use Docker (add it to the docker group, then sign in again)' if not permission
                             else 'the Docker daemon does not answer')
    ccode, _ = _run(['docker', 'compose', 'version'])
    return dict(installed=True, daemon=daemon, permission=permission and daemon, compose=ccode == 0, why=why)


def probe(hub=None, offline=True, look=None):
    """The rehearsal's facts. look: the function that looks for GPUs and local model services (local_ai.look); tests pass their own."""
    allow = ()
    if not offline and hub is not None:
        try:
            allow = (urlsplit(hub.load(hub.CONFIG).get('url') or '').hostname or '',)
        except Exception:
            allow = ()
    guard = Guard(allow)
    blank = tempfile.mkdtemp(prefix='aihub-rehearsal-')
    facts = dict(offline=offline, blank_home=True)
    try:
        with guard.on():
            if look is None and hub is not None:
                look = hub.client_part('local_ai').look
            try:
                found = look() if look else {}
            except Exception as e:   # a broken service must not end the rehearsal
                found = dict(error=str(e)[:200])
            facts.update(found)
            facts['python'] = platform.python_version()
            facts['agents'] = {a: bool(shutil.which(a)) for a in KNOWN_AGENTS}
            facts['docker'] = docker_facts()
            with open(os.path.join(blank, 'agent.json'), 'w', encoding='utf-8') as f:   # a blank setup can be written here
                json.dump({'projects': {}}, f)
            facts['writable'] = True
    finally:
        shutil.rmtree(blank, ignore_errors=True)
    facts['outbound'] = guard.seen
    facts['os'] = facts.get('os') or sys.platform[:20]
    return facts


def summary(facts):
    gpus = facts.get('gpus') or []
    dock = facts.get('docker') or {}
    agents = sorted(a for a, ok in (facts.get('agents') or {}).items() if ok)
    unexpected = [x for x in facts.get('outbound') or [] if not x.get('allowed')]
    lines = [f"Rehearsal in a blank folder ({'offline: loopback only' if facts.get('offline') else 'online: loopback and the hub'}), nothing changed",
             f"Python {facts.get('python')}, {facts.get('cpus') or '?'} CPUs, {round((facts.get('memory_mb') or 0) / 1024)} GB memory",
             'GPU: ' + (', '.join(g.get('name') or g.get('vendor') or 'a GPU' for g in gpus) if gpus else 'none (CPU-only: local models run on the CPU)'),
             'Local model services: ' + (', '.join(s.get('kind') for s in facts.get('services') or []) or 'none answering'),
             'Agents: ' + (', '.join(agents) or 'none on the PATH'),
             'Docker: ' + ('usable' if dock.get('daemon') and dock.get('permission') else dock.get('why') or 'not usable')
             + (' (Compose installed)' if dock.get('compose') else ''),
             f"Unexpected outbound connections: {len(unexpected)}" + (' (' + ', '.join(f"{x['host']}" for x in unexpected[:5]) + ')' if unexpected else '')]
    return lines


def task(hub, task, conf):
    """The hub's "rehearse" task: probe, then answer with the summary and the facts line."""
    facts = probe(hub, offline=(task.get('name') or 'offline') != 'online')
    return 'done', '\n'.join(summary(facts) + ['Rehearsal: ' + json.dumps(facts, sort_keys=True)])


def main(hub, args):
    args = list(args or [])
    if args not in ([], ['--online'], ['--json'], ['--online', '--json'], ['--json', '--online']):
        print('aihub.py rehearse [--online] [--json]\n  Look at this computer as a setup would need it, in a blank folder, changing nothing. Offline (the default) lets no '
              'connection leave this computer and lists any that tried; --online also allows the hub.')
        return 2
    facts = probe(hub, offline='--online' not in args)
    print(json.dumps(facts, indent=1, sort_keys=True) if '--json' in args else '\n'.join(summary(facts)))
    return 1 if [x for x in facts['outbound'] if not x.get('allowed')] else 0
