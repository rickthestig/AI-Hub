"""In-process gateway for running the hub without Docker or a proxy: the same path mapping nginx/Caddy do in the other installs.
  /  and /ai          -> redirect to /ai/
  /ai/mcp             -> /mcp          /ai/remote/X -> /api/X       /ai/X -> /X
  /.well-known/oauth-authorization-server/ai and /.well-known/oauth-protected-resource/ai/mcp -> the hub's own discovery paths
The caller's address is written to X-Real-IP (any value the client sent is dropped), because the hub's sign-in lockouts key on it.
Lifespan events pass straight through to the hub. Import it only after host.py has set the environment."""
import ipaddress
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import server  # noqa: E402

EXACT = {
    '/.well-known/oauth-authorization-server/ai': '/.well-known/oauth-authorization-server',
    '/.well-known/oauth-protected-resource/ai/mcp': '/.well-known/oauth-protected-resource',
    '/healthz': '/healthz',
    '/ai/mcp': '/mcp',
}


def map_path(path):
    """The hub's own path for a public one, or None."""
    if path in EXACT:
        return EXACT[path]
    if path.startswith('/ai/remote/'):
        return '/api/' + path[len('/ai/remote/'):]
    if path.startswith('/ai/'):
        return path[len('/ai'):]
    return None


async def _redirect(send):
    await send({'type': 'http.response.start', 'status': 302, 'headers': [(b'location', b'/ai/'), (b'content-length', b'0')]})
    await send({'type': 'http.response.body', 'body': b''})


async def _not_found(send):
    await send({'type': 'http.response.start', 'status': 404, 'headers': [(b'content-type', b'text/plain'), (b'content-length', b'9')]})
    await send({'type': 'http.response.body', 'body': b'Not found'})


def _valid_ip(value):
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return ''


def _is_loopback(ip):
    try:
        addr = ipaddress.ip_address(ip)
        if getattr(addr, 'ipv4_mapped', None):
            addr = addr.ipv4_mapped
        return addr.is_loopback
    except ValueError:
        return False


def _with_real_ip(scope, path):
    ip = (scope.get('client') or ('',))[0]
    chosen = ip
    if _is_loopback(ip):
        hdrs = {k.lower(): v for k, v in scope['headers']}
        for name in (b'x-real-ip', b'cf-connecting-ip'):
            cand = _valid_ip(hdrs.get(name, b'').decode('ascii', 'replace'))
            if cand:
                chosen = cand
                break
    headers = [(k, v) for k, v in scope['headers'] if k.lower() != b'x-real-ip'] + [(b'x-real-ip', chosen.encode())]
    return dict(scope, path=path, raw_path=path.encode(), headers=headers)


async def app(scope, receive, send):
    if scope['type'] == 'lifespan':
        return await server.app(scope, receive, send)
    if scope['type'] != 'http':
        return None
    if scope['path'] in ('/', '/ai'):
        return await _redirect(send)
    path = map_path(scope['path'])
    if path is None:
        return await _not_found(send)

    async def secure_send(message):
        if message['type'] == 'http.response.start':
            hdrs = list(message.get('headers') or [])
            names = {k.lower() for k, _ in hdrs}
            ctype = b''.join(v for k, v in hdrs if k.lower() == b'content-type').lower()
            if b'x-content-type-options' not in names:
                hdrs.append((b'x-content-type-options', b'nosniff'))
            if b'referrer-policy' not in names:
                hdrs.append((b'referrer-policy', b'no-referrer'))
            if b'cache-control' not in names and (path == '/api/rpc' or path.startswith('/api/')):
                hdrs.append((b'cache-control', b'no-store'))
            if b'text/html' in ctype:
                if b'x-frame-options' not in names:
                    hdrs.append((b'x-frame-options', b'DENY'))
                if b'content-security-policy' not in names:
                    hdrs.append((b'content-security-policy', server.PORTAL_CSP.encode()))
            message = dict(message, headers=hdrs)
        await send(message)

    return await server.app(_with_real_ip(scope, path), receive, secure_send)
