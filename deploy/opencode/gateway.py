"""Private proxy for one task. Only the selected provider key enters this container.

Hub 1.110.0: when the project allows internet sites for its Docker workers, the receiver passes them in EGRESS_HOSTS and this container also
runs an allow-list proxy on port 3128 (the only way out of the task network): HTTPS tunnels (CONNECT) to exactly those host names on port
443, never to a private, loopback or link-local address, and nothing else. It logs one fixed line per attempt with the host name only.

Hub 1.137.0: a Codex or Claude Code attempt (WORKER_MODEL codex/... or claude/..., docs/plan-signins.md) signs in with the account's own
plan inside the worker, so this container holds no provider key for it: it runs only the allow-list proxy (the receiver adds the engine's
own sites) and answers 404 on port 8080. EGRESS_IDLE sets how long a tunnel may sit quiet.

Hub 1.216.0: a provider from the hub's list (Settings, Infrastructure, Model providers for Docker workers; client aihub-1.89.0). The
receiver passes its base address in PROVIDER_BASE_URL and the endpoint's own model id in UPSTREAM_MODEL, and this container forwards the
worker's chat requests to that address with the provider's key file, exactly as it does for the models in MODELS. The address is https
and must resolve to public addresses only, unless PROVIDER_ALLOW_LOCAL is 1 (a model server on the owner's own network, which may also
be plain http). With PROVIDER_BASE_URL empty nothing here changes.

Hub 1.257.0 (docs/stop-at-a-price.md): after an answer that says how many tokens it took, one fixed line with three numbers goes to the log
(HUB_GATEWAY used <in> <of it from cache> <out>), so the receiver can count a run while it goes on. The answer itself passes on unchanged."""
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import selectors
import socket
import threading
from threading import BoundedSemaphore, Timer
from urllib.parse import urlsplit

MODELS = {
    "deeprelay/deepseek-v4.1-flash": "deepseek-v4.1-flash",
    "vibe/mistral-large-4": "mistral-large-4",
    "vibe/glm-5.3": "zai-glm-5-3",
}
SLOTS = BoundedSemaphore(4)
PLAN_ENGINES = ('codex', 'claude')     # hub 1.137.0: these sign in inside the worker; no provider key here


def start_bridge(key):
    # Optional trusted image only. Never bind the unauthenticated bridge externally.
    import sys
    import time
    import threading
    import uvicorn
    sys.path.insert(0, '/opt/bridge')
    from core.config import load_config
    from features.proxy import create_app
    config = load_config()
    if config['upstream']['base_url'] != 'https://api.mistral.ai':
        raise ValueError('Unexpected Vibe upstream')
    config['upstream'].update(max_attempts=1, retry_timeout_attempts=1, empty_completion_attempts=1)
    app = create_app(config, key, {'models': []})
    service = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=8765,
                                            access_log=False, log_level='error'))
    thread = threading.Thread(target=service.run, daemon=True)
    thread.start()
    for _ in range(200):
        if service.started:
            return service
        if not thread.is_alive():
            break
        time.sleep(0.05)
    raise RuntimeError('Embedded Vibe Bridge did not start')


def endpoint(model, base):
    if base == 'embedded' and model in MODELS and model.startswith('vibe/'):
        return urlsplit('http://127.0.0.1:8765/v1')
    url = urlsplit(base)
    if (model not in MODELS or not url.hostname or url.username is not None or
            url.query or url.fragment or url.scheme != "https" or url.path.rstrip("/") != "/v1"):
        raise ValueError("Use the provider HTTPS /v1 address")
    return url


UPSTREAM = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}')
PROVIDER = re.compile(r'[a-z][a-z0-9-]{0,23}')


def listed_endpoint(base, allow_local=False):
    """Hub 1.216.0: the address of a provider from the hub's list: https (or http with allow_local), a host, no user name, password, query
    or fragment. Its path is the API's root; /chat/completions is added to it."""
    url = urlsplit(base)
    if (not url.hostname or url.username is not None or url.password is not None or url.query or url.fragment
            or url.scheme not in (('https', 'http') if allow_local else ('https',)) or any(ch.isspace() for ch in base)):
        raise ValueError("Use the provider's HTTPS base address")
    return url


class Used:
    """Hub 1.257.0: finds the token counts in an answer that streams past: the last "usage" of an event stream, or that of a JSON answer. It only
    looks; what it cannot read it leaves uncounted."""
    MOST = 16*1024*1024   # an answer longer than this is not looked at whole

    def __init__(self, stream):
        self.stream, self.rest, self.found = stream, b'', None

    def feed(self, chunk):
        if self.rest is None:
            return
        self.rest += chunk
        if self.stream:
            *lines, self.rest = self.rest.split(b'\n')
            for line in lines:
                if line.startswith(b'data:') and b'"usage"' in line:
                    self._read(line[5:])
        if len(self.rest) > self.MOST:
            self.rest = None

    def _read(self, raw):
        try:
            usage = json.loads(raw).get('usage')
            if not isinstance(usage, dict):
                return
            details = usage.get('prompt_tokens_details')
            cached = details.get('cached_tokens') if isinstance(details, dict) else None
            if cached is None:
                cached = usage.get('prompt_cache_hit_tokens')   # DeepSeek's own name
            counts = [n if isinstance(n, int) and not isinstance(n, bool) and 0 <= n < 10**12 else 0
                      for n in (usage.get('prompt_tokens'), cached, usage.get('completion_tokens'))]
        except (ValueError, AttributeError, RecursionError):
            return
        if any(counts):
            self.found = counts

    def end(self):
        if self.rest:
            self._read(self.rest[5:] if self.stream and self.rest.startswith(b'data:') else self.rest)
        if self.found:
            print('HUB_GATEWAY used', *self.found, flush=True)


class Gateway(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        # Emit only fixed labels and HTTP codes, never request or response bodies.
        print('HUB_GATEWAY local',int(code),flush=True)
        return super().send_error(code,message,explain)

    def do_POST(self):
        if self.path != self.server.route:
            return self.send_error(404)
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), self.server.authorization):
            return self.send_error(401)
        if not SLOTS.acquire(blocking=False):
            return self.send_error(429)
        upstream = None
        started = False
        used = None
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get("Transfer-Encoding") or not 0 < length <= 12*1024*1024:
                return self.send_error(413)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict) or payload.get("model") != self.server.model:
                return self.send_error(403)
            if not self.server.budget.acquire(blocking=False):
                print('HUB_GATEWAY budget',flush=True)
                return self.send_error(403, "Attempt request limit reached")
            print('HUB_GATEWAY accepted',flush=True)
            # Keep the provider prefix in OpenCode only. Use the verified API model ID.
            payload["model"] = self.server.upstream_model
            target = self.server.target
            if getattr(self.server, 'public_only', False) and not public_address(target.hostname):   # hub 1.216.0: a listed provider
                print('HUB_GATEWAY private', flush=True)     # why, for a person reading the log
                print('HUB_GATEWAY transport', flush=True)   # what the receiver reads: the provider could not be reached
                return self.send_error(502, "The provider's address is not a public one")
            connection = http.client.HTTPConnection if target.scheme == 'http' else http.client.HTTPSConnection
            upstream = connection(target.hostname, target.port, timeout=150)
            upstream.request("POST", getattr(self.server, 'path', "/v1/chat/completions"), json.dumps(payload).encode(),
                             {"Content-Type":"application/json", "Authorization":"Bearer "+self.server.key})
            response = upstream.getresponse()
            print('HUB_GATEWAY upstream',int(response.status),flush=True)
            if response.status != 200:
                return self.send_error(response.status if 400 <= response.status < 600 else 502)
            mime = response.headers.get_content_type()
            if mime not in ("application/json","text/event-stream"):
                return self.send_error(502)
            started = True
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            used = Used(mime == "text/event-stream")   # hub 1.257.0
            while chunk := response.read1(65536):
                used.feed(chunk)
                self.wfile.write(chunk)
                self.wfile.flush()
        except (ValueError, OSError, http.client.HTTPException, RecursionError) as exc:
            print('HUB_GATEWAY transport' if isinstance(exc,(OSError,http.client.HTTPException))
                  else 'HUB_GATEWAY malformed',flush=True)
            if not started:
                self.send_error(502)
        finally:
            if used:
                used.end()
            if upstream:
                upstream.close()
            SLOTS.release()


EGRESS_PORT = 3128
EGRESS_SLOTS = BoundedSemaphore(32)
HOST = re.compile(r'(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]')


def egress_hosts(value):
    """The allow list from EGRESS_HOSTS: comma-separated host names. ValueError for anything that is not a plain host name."""
    hosts = set()
    for item in (value or '').split(','):
        item = item.strip().lower()
        if not item:
            continue
        if not HOST.fullmatch(item):
            raise ValueError('EGRESS_HOSTS holds host names only')
        hosts.add(item)
    return frozenset(hosts)


def egress_target(target, allowed):
    """The host of a CONNECT target "host:443" when it is on the allow list, else None."""
    host, sep, port = (target or '').rpartition(':')
    host = host.lower().rstrip('.')
    if sep != ':' or port != '443' or host not in allowed:
        return None
    return host


def public_address(host, resolve=socket.getaddrinfo):
    """The first address of host when every address it resolves to is a public one, else None (no tunnel into a private network)."""
    try:
        found = [info[4][0] for info in resolve(host, 443, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError):
        return None
    try:
        addresses = [ipaddress.ip_address(a.split('%')[0]) for a in found]
    except ValueError:
        return None
    if not addresses or not all(a.is_global and not a.is_multicast for a in addresses):
        return None
    return str(addresses[0])


def egress_idle(value):
    """Seconds a tunnel may sit quiet, from EGRESS_IDLE (hub 1.137.0): 60 by default, 15 to 900."""
    try:
        idle = int(value or 60)
    except ValueError:
        return 60
    return min(900, max(15, idle))


def pipe(a, b, idle=300):
    """Copy bytes both ways until either side closes or nothing moves for idle seconds."""
    with selectors.DefaultSelector() as sel:
        sel.register(a, selectors.EVENT_READ, b)
        sel.register(b, selectors.EVENT_READ, a)
        while True:
            events = sel.select(idle)
            if not events:
                return
            for key, _ in events:
                data = key.fileobj.recv(65536)
                if not data:
                    return
                key.data.sendall(data)


def _say(word, host):
    print('HUB_EGRESS', word, host if HOST.fullmatch(host or '') else 'invalid', flush=True)


class Egress(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        pass

    def _plain(self):
        _say('refused', urlsplit(self.path).hostname or '')
        self.send_error(403, 'Only HTTPS to the sites on this project\'s allow list')

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _plain

    def do_CONNECT(self):
        host = egress_target(self.path, self.server.allowed)
        if not host:
            _say('refused', self.path.rpartition(':')[0].lower())
            return self.send_error(403, 'Not on this project\'s allow list')
        address = public_address(host)
        if not address:
            _say('private', host)
            return self.send_error(403, 'That site does not resolve to a public address')
        if not EGRESS_SLOTS.acquire(blocking=False):
            return self.send_error(429)
        upstream = None
        try:
            upstream = socket.create_connection((address, 443), timeout=20)
            _say('allowed', host)
            self.send_response(200, 'Connection established')
            self.end_headers()
            self.wfile.flush()
            idle = getattr(self.server, 'idle', 60)
            self.connection.settimeout(idle)
            upstream.settimeout(idle)
            pipe(self.connection, upstream, idle)
        except OSError:
            if upstream is None:
                _say('unreachable', host)
                self.send_error(502)
        finally:
            if upstream:
                upstream.close()
            EGRESS_SLOTS.release()
            self.close_connection = True


def start_egress(value, idle=60):
    """Start the allow-list proxy when EGRESS_HOSTS names any site; returns the server or None."""
    allowed = egress_hosts(value)
    if not allowed:
        return None
    server = ThreadingHTTPServer(("0.0.0.0", EGRESS_PORT), Egress)
    server.daemon_threads = True
    server.allowed = allowed
    server.idle = egress_idle(idle)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print('HUB_EGRESS ready', len(allowed), flush=True)
    return server


def configure(server, model, base, password, key, limit=64):
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError("Invalid request budget")
    server.budget = BoundedSemaphore(limit)
    if len(password)<32 or not key or any(c.isspace() for c in key):
        raise ValueError("Invalid worker credentials")
    server.target = endpoint(model, base)
    server.route = "/"+model.split("/")[0]+"/v1/chat/completions"
    server.model = MODELS[model]
    server.upstream_model = server.model
    server.authorization = ("Bearer "+password).encode()
    server.key = key


def configure_listed(server, model, upstream, base, password, key, limit=64, allow_local=False):
    """Hub 1.216.0: as configure(), for a provider from the hub's list: `model` is the id OpenCode uses (provider/name), `upstream` the
    model id the endpoint itself uses, `base` its address. The worker still calls /<provider>/v1/chat/completions here."""
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError("Invalid request budget")
    provider, sep, name = (model or '').partition('/')
    if not sep or not name or not PROVIDER.fullmatch(provider) or plan_engine(model) or model in MODELS:
        raise ValueError("Invalid worker model")
    if not isinstance(upstream, str) or not UPSTREAM.fullmatch(upstream):
        raise ValueError("Invalid provider model")
    if len(password) < 32 or not key or any(c.isspace() for c in key):
        raise ValueError("Invalid worker credentials")
    server.budget = BoundedSemaphore(limit)
    server.target = listed_endpoint(base, allow_local)
    server.path = server.target.path.rstrip('/') + '/chat/completions'
    server.public_only = not allow_local
    server.route = "/" + provider + "/v1/chat/completions"
    server.model = upstream
    server.upstream_model = upstream
    server.authorization = ("Bearer " + password).encode()
    server.key = key


class Refuse(BaseHTTPRequestHandler):
    """Port 8080 for a Codex or Claude Code attempt: nothing to proxy, every request gets 404."""
    timeout = 30

    def log_message(self, *args):
        pass

    def _no(self):
        self.send_error(404)

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _no


def plan_engine(model):
    """The engine of a Codex or Claude Code model id (hub 1.137.0), else None."""
    engine, sep, name = (model or '').partition('/')
    return engine if sep and name and engine in PLAN_ENGINES else None


def serve_plan(model, lifetime):
    """Hub 1.137.0: egress only. The worker must have an allow list (at least the engine's own sites)."""
    egress = start_egress(os.environ.get("EGRESS_HOSTS", ""), os.environ.get("EGRESS_IDLE", "60"))
    if egress is None:
        raise ValueError("A Codex or Claude Code attempt needs EGRESS_HOSTS")
    print('HUB_GATEWAY plan', plan_engine(model), flush=True)
    with ThreadingHTTPServer(("0.0.0.0", 8080), Refuse) as server:
        timer = Timer(lifetime, server.shutdown)
        timer.daemon = True
        timer.start()
        server.serve_forever()


if __name__ == "__main__" and plan_engine(os.environ.get("WORKER_MODEL")):
    serve_plan(os.environ["WORKER_MODEL"], int(os.environ["LIFETIME"]))
elif __name__ == "__main__":
    model = os.environ["WORKER_MODEL"]
    listed = os.environ.get("PROVIDER_BASE_URL", "")   # hub 1.216.0: set only for a provider from the hub's list
    base = listed or os.environ[model.split("/")[0].upper()+"_BASE_URL"]
    with ThreadingHTTPServer(("0.0.0.0", 8080), Gateway) as server:
        password, key = Path("/run/secrets/session_password").read_text().strip(), Path("/run/secrets/provider_key").read_text().strip()
        if listed:
            configure_listed(server, model, os.environ.get("UPSTREAM_MODEL", ""), listed, password, key,
                             int(os.environ.get("REQUEST_LIMIT", "64")), os.environ.get("PROVIDER_ALLOW_LOCAL", "") == "1")
        else:
            configure(server, model, base, password, key, int(os.environ.get("REQUEST_LIMIT", "64")))
        start_egress(os.environ.get("EGRESS_HOSTS", ""), os.environ.get("EGRESS_IDLE", "60"))   # hub 1.110.0
        if base == 'embedded':
            start_bridge(server.key)
            server.key = 'local-only'
        timer = Timer(int(os.environ["LIFETIME"]), server.shutdown)
        timer.daemon = True
        timer.start()
        server.serve_forever()
