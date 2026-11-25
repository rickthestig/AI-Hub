"""In-process gateway for running the hub without Docker or a proxy: the same path mapping nginx/Caddy do in the other installs.
  /  and /ai          -> redirect to /ai/
  /ai/mcp             -> /mcp          /ai/remote/X -> /api/X       /ai/X -> /X
  /.well-known/oauth-authorization-server/ai and /.well-known/oauth-protected-resource/ai/mcp -> the hub's own discovery paths
The caller's address is written to X-Real-IP (any value the client sent is dropped), because the hub's sign-in lockouts key on it.
Lifespan events pass straight through to the hub. Import it only after host.py has set the environment."""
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


def _with_real_ip(scope, path):
    ip = (scope.get('client') or ('',))[0]
    headers = [(k, v) for k, v in scope['headers'] if k != b'x-real-ip'] + [(b'x-real-ip', ip.encode())]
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
    return await server.app(_with_real_ip(scope, path), receive, send)
