"""Test fixtures: packages built the way release/build_package.py builds them, a fake GitHub API on
127.0.0.1, and settings that point the updater at the fake GitHub and the fake Docker."""
import hashlib
import http.server
import json
import sys
import threading
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from updater import config

FAKE = str(Path(__file__).with_name('fake_docker.py'))


def make_package(folder, version, revision, files):
    """Write a package (server.py, SOURCE.json, `files`, MANIFEST.sha256) into `folder`."""
    folder = Path(folder)
    contents = {'server.py': f"import os\nVERSION='{version}'  # shown by /healthz?full=1\n",
                'SOURCE.json': json.dumps({'source_revision': revision, 'edition': 'standalone-test'}) + '\n', **files}
    for name, text in contents.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    lines = ''.join(f'{hashlib.sha256((folder / n).read_bytes()).hexdigest()}  {n}\n' for n in sorted(contents))
    (folder / 'MANIFEST.sha256').write_text(lines)
    return folder


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def zip_folder(folder, archive, top='ai-workspace-hub-test'):
    with zipfile.ZipFile(archive, 'w') as z:
        for path in sorted(Path(folder).rglob('*')):
            if path.is_file():
                z.write(path, f'{top}/{path.relative_to(folder).as_posix()}')
    return Path(archive).read_bytes()


class FakeGitHub:
    """Answers GET requests from `routes`: path (with query) -> (status, headers, body bytes)."""
    def __init__(self):
        self.routes, self.seen = {}, []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                outer.seen.append((self.path, dict(self.headers)))
                status, headers, body = outer.routes.get(self.path, (404, {}, b'{"message":"Not Found"}'))
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def json(self, path, data):
        self.routes[path] = (200, {'Content-Type': 'application/json'}, json.dumps(data).encode())

    def raw(self, path, body):
        self.routes[path] = (200, {}, body if isinstance(body, bytes) else body.encode())

    def redirect(self, path, to):
        self.routes[path] = (302, {'Location': to}, b'')

    def publish_files(self, ref, folder, repo='o/r'):
        """Serve server.py and SOURCE.json of `folder` through the contents API at `ref`."""
        for name in ('server.py', 'SOURCE.json'):
            self.raw(f'/repos/{repo}/contents/{name}?ref={ref}', (Path(folder) / name).read_bytes())

    def publish_release(self, tag, archive_bytes, folder, checksum=None, repo='o/r'):
        assets = [{'name': 'ai-workspace-hub-test.zip', 'url': f'{self.url}/repos/{repo}/releases/assets/1'},
                  {'name': 'ai-workspace-hub-test.zip.sha256', 'url': f'{self.url}/repos/{repo}/releases/assets/2'}]
        self.json(f'/repos/{repo}/releases/latest', {'tag_name': tag, 'name': tag, 'assets': assets})
        self.redirect(f'/repos/{repo}/releases/assets/1', f'{self.url}/download/pkg.zip')
        self.raw('/download/pkg.zip', archive_bytes)
        digest = checksum or hashlib.sha256(archive_bytes).hexdigest()
        self.raw(f'/repos/{repo}/releases/assets/2', f'{digest}  ai-workspace-hub-test.zip\n')
        self.publish_files(tag, folder, repo)

    def publish_tree(self, sha, folder, repo='o/r', prefix=''):
        """Serve the Git tree of `folder` as GitHub lists commit `sha`."""
        entries = [{'path': prefix + p.relative_to(folder).as_posix(), 'type': 'blob', 'mode': '100644',
                    'sha': blob(p.read_bytes())} for p in sorted(Path(folder).rglob('*')) if p.is_file()]
        self.json(f'/repos/{repo}/git/trees/{sha}?recursive=1', {'sha': sha, 'tree': entries, 'truncated': False})

    def publish_commit(self, sha, folder, tmp, branch='main', repo='o/r'):
        """The head of `branch` is `sha`, holding `folder`: its files, tree and source archive."""
        self.json(f'/repos/{repo}', {'default_branch': branch})
        self.json(f'/repos/{repo}/commits/{branch}', {'sha': sha})
        self.json(f'/repos/{repo}/commits/{sha}', {'sha': sha})
        self.publish_files(sha, folder, repo)
        self.publish_tree(sha, folder, repo)
        self.redirect(f'/repos/{repo}/zipball/{sha}', f'{self.url}/codeload/{sha}')
        self.raw(f'/codeload/{sha}', zip_folder(folder, Path(tmp) / f'{sha}.zip', top=f'o-r-{sha[:7]}'))

    def compare(self, base, head, status, repo='o/r'):
        self.json(f'/repos/{repo}/compare/{base}...{head}', {'status': status})

    def requested(self, prefix):
        return [p for p, _ in self.seen if urlsplit(p).path.startswith(prefix)]


def settings(root, api, **changes):
    cfg = config.load(root)
    cfg.update(repo='o/r', api=api, compose=[sys.executable, FAKE, 'compose'], docker=[sys.executable, FAKE],
               health_timeout_seconds=1, **changes)
    config.validate(cfg)
    return cfg
