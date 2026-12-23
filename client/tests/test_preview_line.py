"""A preview passed on to another device (client aihub-1.94.0; aihubclient/preview_line.py): what a request can reach here, and what cannot. The hub is a
stand-in; the app is a small real server on 127.0.0.1. The whole way, hub included: hub_tests/preview_open_cases.py."""
import base64
import http.server
import io
import json
import sys
import tempfile
import threading
import unittest
import zlib
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

CLIENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLIENT))
import aihub  # noqa: E402


class App(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith('/hang'):
            self.server.hold.wait(20)
        self.server.seen.append((self.command, self.path, dict(self.headers)))
        body = b'<p>' + b'hello ' * 500
        self.send_response(302 if self.path == '/go' else 200)
        if self.path == '/go':
            self.send_header('Location', 'http://127.0.0.1:1/other')
        self.send_header('Content-Type', 'text/html')
        if self.path == '/packed':
            body = zlib.compress(body)
            self.send_header('Content-Encoding', 'deflate')
        if self.path == '/odd':
            self.send_header('Content-Encoding', 'br')
        self.send_header('Content-Length', str(len(body) if self.path != '/huge' else 99 << 20))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.server.seen.append((self.command, self.path, self.rfile.read(int(self.headers['Content-Length']))))
        self.send_response(204)
        self.end_headers()


class PreviewLine(unittest.TestCase):
    def setUp(self):
        self.pl = aihub.client_part('preview_line')
        self.pl._PORTS.clear()
        self.apps = []
        self.app, self.other = self.server(), self.server()
        self.root = Path(tempfile.mkdtemp())
        self.here = [f'http://127.0.0.1:{self.app.server_port} (web)']
        self.conf = {'deploys': {'docker': True, 'previews': True}, 'projects': {
            'pv': {'dir': str(self.root), 'docker_stack': {'stack': 'pv', 'mode': 'new', 'preview': True}},
            'real': {'dir': str(self.root), 'docker_stack': {'stack': 'real', 'mode': 'new'}}}}
        dd = aihub.client_part('docker_deploy')
        for target, name, value in ((dd, 'preview_addresses', lambda stack, files, env=None, cwd=None: self.here if stack == 'pv' else [f'http://127.0.0.1:{self.other.server_port} (web)']),
                                    (aihub, 'agent_settings', lambda: self.conf), (aihub, 'log', lambda *a: None)):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.sent = []
        self.line = self.pl.Line(aihub)
        self.line.http.post = lambda path, body, timeout: (self.sent.append((path, *self.read(body))), (200, {'stop': False}))[1]

    def server(self):
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), App)
        s.seen, s.hold = [], threading.Event()
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s

    @staticmethod
    def read(body):
        line, _, data = body.partition(b'\n')
        d = json.loads(line)
        return d, zlib.decompress(data, 31) if d.get('gz') else data

    def ask(self, **over):
        self.sent.clear()
        self.line.one({'id': 'a1', 'preview': 'pv', 'service': 'web', 'port': self.app.server_port, 'method': 'GET', 'path': '/', 'headers': [], **over})
        return self.sent[0][1].get('head') or {}

    def test_an_answer_comes_back_whole(self):
        head = self.ask(path='/x?a=1', headers=[['accept', 'text/html'], ['host', 'evil.test'], ['connection', 'upgrade']])
        self.assertEqual(head['status'], 200)
        self.assertEqual(b''.join(s[2] for s in self.sent), b'<p>' + b'hello ' * 500)
        self.assertTrue(self.sent[0][1]['gz'] and self.sent[-1][1]['last'])
        method, path, got = self.app.seen[0]
        self.assertEqual((method, path, got['Host'], got['Accept'], got['Connection']), ('GET', '/x?a=1', f'127.0.0.1:{self.app.server_port}', 'text/html', 'close'))
        self.assertEqual(self.ask(method='POST', body=base64.b64encode(b'\x00\xff').decode())['status'], 204)
        self.assertEqual(self.app.seen[1][2], b'\x00\xff')
        self.ask(path='/packed')
        self.assertEqual(b''.join(s[2] for s in self.sent), b'<p>' + b'hello ' * 500)

    def test_nothing_but_the_previews_own_port(self):
        """The hub, or whoever got hold of it, cannot send a request anywhere else: not to another port or address, not to a project that is no preview."""
        port = self.other.server_port
        self.assertEqual(self.ask(port=port)['status'], 200)   # another port with the preview's service: the preview's own port is used
        self.assertEqual(self.ask(port=port, service='db')['error'], 'stopped')
        self.assertEqual(self.ask(preview='real', port=port)['error'], 'stopped')
        self.assertEqual(self.ask(preview='nobody')['error'], 'stopped')
        for bad in ({'path': 'http://192.168.1.1/'}, {'path': '//x y'}, {'path': '/a\r\nHost: b'}, {'path': None}, {'method': 'CONNECT'}, {'method': 'GET / HTTP/1.1\r\nX'}, {'headers': [['x', 'a\r\nb: c']]}):
            self.assertEqual(self.ask(**bad)['error'], 'broken', bad)
        self.assertEqual(self.ask(path='/go')['status'], 302)   # said, not followed
        self.assertEqual(self.other.seen, [])
        self.assertEqual(len(self.app.seen), 2)

    def test_the_owners_switch_and_limits(self):
        self.assertEqual(self.ask(path='/huge')['error'], 'large')
        self.assertEqual(self.ask(path='/odd')['error'], 'broken')
        for off in ({'docker': True}, {'docker': True, 'previews': 'yes'}, {'docker': False, 'previews': True}, None):
            self.conf['deploys'] = off
            self.assertEqual(self.ask()['error'], 'off', off)
            with patch.object(self.pl, 'Line') as line:
                self.pl._LINE[0] = None
                self.pl.tick(aihub)
                line.assert_not_called()

    def test_a_stopped_app_and_one_that_came_back_on_another_port(self):
        was = self.app.server_port
        self.here = []
        self.assertEqual(self.ask()['error'], 'stopped')
        self.here = [f'http://127.0.0.1:{self.other.server_port} (web)']
        self.assertEqual(self.ask(port=was)['status'], 200)
        self.assertEqual(len(self.other.seen), 1)

    def test_a_hanging_preview_holds_up_no_other(self):
        """Its own requests wait for it; another preview on this computer answers as ever, and has event streams of its own."""
        self.conf['projects']['pv2'] = {'dir': str(self.root), 'docker_stack': {'stack': 'pv2', 'mode': 'new', 'preview': True}}
        there = {'pv': self.app, 'pv2': self.other}
        done, said = threading.Event(), {}
        ask = lambda n, project, path: {'id': n, 'preview': project, 'service': 'web', 'port': there[project].server_port, 'method': 'GET', 'path': path, 'headers': []}
        batch = {'batch': 'b1', 'requests': [ask(f'h{n}', 'pv', '/hang') for n in range(40)] + [ask('x', 'pv2', '/')]}

        def post(path, body, timeout):
            if path == 'wait':
                said.setdefault('got', []).append(json.loads(body).get('got'))
                said.setdefault('who', set()).add(json.loads(body).get('who'))
                return 200, batch
            if path == 'answer/x':
                said['head'] = self.read(body)[0].get('head')
                done.set()
            return 200, {'stop': False}
        self.line.http.post = post
        try:
            with patch.object(aihub.client_part('docker_deploy'), 'preview_addresses', lambda stack, files, env=None, cwd=None: [f'http://127.0.0.1:{there[stack].server_port} (web)']):
                self.assertEqual(self.line.once(), 0)
                self.assertTrue(done.wait(15))
            self.assertEqual(said['head']['status'], 200)
            self.assertIsNot(self.line.lane({'preview': 'pv'}).streams, self.line.lane({'preview': 'pv2'}).streams)
            self.assertIs(self.line.lane({'preview': 'real'}), self.line.lane({'preview': None}))   # no lane for a name that is no preview here
            batch.update(batch='b2', requests=[])
            self.line.once()
            self.line.once()
            self.assertEqual(said['got'], ['', 'b1', 'b2'])   # each call names the last batch that arrived
            self.assertEqual(len(said['who']), 1)   # and which program calls: one started anew, or a second one, has another word
            self.assertRegex(said['who'].pop(), '^[0-9a-f]{16}$')
            self.assertNotEqual(self.pl.Line(aihub).word, self.line.word)
            del self.conf['projects']['pv']
            self.line.lane({'preview': 'pv2'})
            self.assertNotIn('pv', self.line.lanes)
        finally:
            for lane in self.line.lanes.values():
                lane.pool.shutdown(wait=False, cancel_futures=True)
            self.app.hold.set()

    def test_an_older_hub_is_asked_seldom(self):
        self.line.http.post = lambda *a: (403, {})
        self.assertEqual(self.line.once(), 120)
        self.line.http.post = lambda *a: (200, {'requests': [], 'again': 60})
        self.assertEqual(self.line.once(), 60)
        with patch.object(self.line.http, 'post', side_effect=OSError):
            self.assertEqual([self.line.once() for _ in range(3)], [2, 4, 8])

    def test_the_command(self):
        folder = Path(tempfile.mkdtemp())
        with patch.object(aihub, 'AGENT_CONFIG', folder / 'agent.json'), redirect_stdout(io.StringIO()) as out:
            dd = aihub.client_part('docker_deploy')
            for word in ('on', 'status', 'off'):
                self.assertEqual(dd.main(aihub, ['previews', word]), 0)
            self.assertIs(json.loads((folder / 'agent.json').read_text())['deploys']['previews'], False)
            self.assertEqual(dd.main(aihub, ['previews', 'maybe']), 2)
        self.assertIn('no port is opened', out.getvalue())


if __name__ == '__main__':
    unittest.main()
