"""The break-in test on a computer (client aihub-1.104.0, aihubclient/break_in*.py, docs/break-in-test.md): how the project's compose file, .env and Dockerfile are
read, and what is refused; what the box is made of; what Docker's answers must say; when a hole counts; what the probe sends; and a whole run with a made-up box."""
import base64
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import break_in as bi, break_in_box as box, break_in_build as build, break_in_driver as driver, break_in_proof as proofs, break_in_yaml as yaml


class Folder(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='bi-test-')).resolve()
        self.addCleanup(shutil.rmtree, self.root, True)

    def put(self, **files):
        for k, v in files.items():
            p = self.root / k.replace('__', '/').replace('_dot_', '.')
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(v, encoding='utf-8')

    def boxed(self, compose, allowed=lambda ref: False, names=(), **files):
        self.put(compose_dot_yaml=compose, **files)
        made = box.MadeUp(names)
        made.rewrite(self.root)
        return box.boxed(box.configured(self.root / 'compose.yaml', self.root, made), self.root, 'aihub-bi-000000000000', '127.0.0.1', made, allowed)


WEB = 'services:\n  web:\n    image: python:3.12\n    ports: ["8000:8000"]\n'


class YamlTests(unittest.TestCase):
    def test_what_compose_files_look_like(self):
        got = yaml.read('''# a comment
x-all: &all
  restart: always
  environment: &env {A: 1, "B": 'it''s'}
services:
  web:
    <<: *all
    command: >-
      sh -c "a &&
      b"
    environment:
      <<: *env
      C: |
        one
          two
      D:
      E: http://x:80/#frag   # a comment
    ports:
    - "80:80"
    - target: 5
      mode: host
    healthcheck: {test: ["CMD", "a b", c],
      retries: 3}
''')
        web = got['services']['web']
        self.assertEqual(web['environment'], {'A': '1', 'B': "it's", 'C': 'one\n  two\n', 'D': None, 'E': 'http://x:80/#frag'})
        self.assertEqual((web['restart'], web['command'], web['ports'], web['healthcheck']), ('always', 'sh -c "a && b"', ['80:80', {'target': '5', 'mode': 'host'}], {'test': ['CMD', 'a b', 'c'], 'retries': '3'}))

    def test_what_hides_a_key_is_read_or_refused(self):
        for text in ('{x: " # ", include: [a]}', '"\\x69nclude": [a]', "x: 1 # '\ninclude: [a]", "'include' : [a]"):
            self.assertIn('include', yaml.read(text), text)
        for text in ('a: 1 # c\x85include: [x]', 'a: 1 # c\u2028include: [x]', 'a: !!str b', '? include\n: [x]', '!!binary aW5: 1', '%YAML 1.2\n---\na: 1', 'a: 1\n---\nb: 2', 'a: 1\na: 2', '\ta: 1', 'a: [1', '- 1', 'a: *b', 'a: `b`', 'a: 1\n  b: 2'):
            self.assertRaises(yaml.Unread, yaml.read, text)

    def test_hostile_files_end_quickly(self):
        bomb = 'a0: &a0 [x,x,x,x,x,x,x,x,x]\n' + ''.join(f'a{i}: &a{i} [*a{i - 1},*a{i - 1},*a{i - 1},*a{i - 1}]\n' for i in range(1, 20))
        for text in (bomb, 'a: ' + '[' * 90000, 'a: "x"' + ' ' * 200000 + 'x', '&' * 200000, 'a: "\n' + '\n' * 200000, 'x' * 300000, '- ' * 90000, 'a: "' + "'" * 200000):
            start = time.time()
            self.assertRaises(yaml.Unread, yaml.read, text)
            self.assertLess(time.time() - start, 5, text[:20])
        grow = 'A0=xxxxxxxxxx\n' + ''.join(f'A{i + 1}=${{A{i}}}${{A{i}}}\n' for i in range(40))
        self.assertRaises(yaml.Unread, yaml.dotenv, grow)

    def test_variables_and_env_files(self):
        f = yaml.Filler({'A': '1', 'E': ''}, lambda name, needed: 'NEEDED' if needed else '')
        self.assertEqual(f.fill('$A-${A}-$$-${E:-d}-${E-d}-${N:-${A}}-${A:+y}-${N:+y}-${N}-${N:?why}'), '1-1-$-d--1-y---NEEDED')
        for bad in ('${A', '$ x', '${A!x}'):
            self.assertRaises(yaml.Unread, f.fill, bad)
        self.assertEqual(yaml.dotenv('A=1\nexport B="x\\ny$A"\nC=\'$A\' # c\nD=${A:-q}z # c\nF="two\nlines"\n#H=1\nI=a#b\n'), {'A': '1', 'B': 'x\ny1', 'C': '$A', 'D': '1z', 'F': 'two\nlines', 'I': 'a#b'})


class BuildTests(unittest.TestCase):
    def read(self, text, **kw): return build.read(text, **kw)

    def test_a_file_written_out_again(self):
        got = self.read('# syntax=evil/x\nARG V="3.12"\nFROM --platform=linux/arm64 python:${V}-slim AS Bld\nRUN --mount=type=cache,target=/c,id=q make \\\n  # said\n\n  && echo "$X"\nfrom node:20\ncopy --from=bld /a /b\nCOPY --from=0 a b\nCOPY --from=golang:1 a b\nADD ["a b","/c"]\nCMD ["x"]\n')
        self.assertEqual(got.images, ['python:3.12-slim', 'node:20', 'golang:1'])
        self.assertEqual(got.text(lambda ref: ref + '@P', 'bx'), 'ARG V="3.12"\nFROM python:3.12-slim@P AS bx-s0\nRUN --mount=type=cache,target=/c,id=bx-c1 make   && echo "$X"\nFROM node:20@P AS bx-s1\nCOPY --from=bx-s0 /a /b\nCOPY --from=bx-s0 a b\nCOPY --from=golang:1@P a b\nADD ["a b","/c"]\nCMD ["x"]\n')
        self.assertEqual((got.step('BLD'), got.step('1'), got.step('2')), ('s0', 's1', None))

    def test_what_is_not_built(self):
        for text in ('FROM a\nADD http://127.0.0.1/x /x', 'FROM a\nAD\\' + ' ' * 300 + '\nD http://q /x', 'FROM a\nADD\rhttp://q /x', 'ARG S=http\nFROM a\nADD ${S}://q /x', 'FROM a\nADD ht""tp://q /x', 'FROM a\nADD git@github.com:a/b /x', 'FROM a\n\u00a0ADD http://q /x',
                     'FROM a\n# x \\\nADD http://q /x', 'FROM a\nRUN <<E\nx\nE', 'FROM a\nRUN <<""EXPOSE" "1\nFROM a AS q\nEXPOSE 1\nFROM q', 'FROM a\nONBUILD RUN x', '// syntax=x\nFROM a', '{"syntax":"x"}\nFROM a', '# escape=`\nFROM a', 'ARG BUILDKIT_SYNTAX=x\nFROM a', 'FROM LOCALHOST/x', 'FROM localhost:5000/x',
                     'FROM 10.0.0.1:5000/x', 'FROM 127.0.0.1.nip.io/x', 'FROM ${NO}', 'FROM a\nCOPY --from=127.0.0.1:5/x a b', 'FROM a\nCOPY --from=$X a b', 'FROM a\nCOPY --from="x" a b', 'FROM a\nRUN --mount=type=bind,from=10.0.0.1:5/x,target=/m ls', 'FROM a\nRUN --network=host x', 'FROM a\nRUN --security=insecure x',
                     'FROM a AS x\nFROM b AS X', 'FROM a\nAD%{ if true }D http://q /x', 'RUN x', '', 'FROM a\nCOPY --from=7 a b', 'FROM a\nADD [' + '"a"        ' * 3000 + 'x'):
            start = time.time()
            self.assertRaises(build.Refused, self.read, text)
            self.assertLess(time.time() - start, 3)

    def test_images(self):
        for ref in ('python', 'python:3.12', 'a/b_c:1.2-x', 'ghcr.io/a/b@sha256:' + 'a' * 64, 'mcr.microsoft.com/dotnet/sdk:8.0'):
            self.assertEqual(build.image_fault(ref), '', ref)
        for ref in ('localhost/x', 'nas:5000/x', 'router.lan/x', 'evil.example/x', 'A/b', 'a b', '-x', 'x' * 400, '../x', 'a//b'):
            self.assertTrue(build.image_fault(ref), ref)


class BoxTests(Folder):
    def test_only_what_is_on_the_list(self):
        out, facts = self.boxed('''services:
  web:
    image: python:3.12
    ports: ["127.0.0.1:8000:8000", "53:53/udp"]
    privileged: true
    network_mode: host
    pid: host
    cap_add: [SYS_ADMIN]
    devices: ["/dev/kmsg"]
    labels: {traefik.enable: "true"}
    healthcheck: {test: ["CMD", "x"], interval: 1ms, retries: 3}
    volumes: ["./files:/files", "/etc:/etc2", "/var/run/docker.sock:/d.sock", "data:/data", "~/.ssh:/k"]
    depends_on: [db]
  db: {image: "postgres:16", hostname: base, profiles: []}
  tools: {image: "x:1", profiles: [dev]}
volumes: {data: {driver_opts: {type: none, o: bind, device: /}}}
''', files__a='1')
        web = out['services']['web']
        self.assertEqual(set(out['services']), {'web', 'db'})
        self.assertFalse(set(web) & {'privileged', 'network_mode', 'pid', 'devices', 'ports', 'build'})
        self.assertEqual((web['cap_drop'], web['security_opt'], web['restart'], web['cgroup'], web['ipc']), (['ALL'], ['no-new-privileges:true'], 'no', 'private', 'private'))
        self.assertLessEqual(set(web['cap_add']), set(box.CAPS))
        self.assertEqual((web['labels'], web['healthcheck']['interval'], facts['web']), ({box.LABEL: 'aihub-bi-000000000000'}, '1s', [('web', 8000)]))
        self.assertEqual([v['target'] for v in web['volumes']], ['/data'])
        self.assertEqual([(c[0], c[2]) for c in facts['copies']], [('web', '/files')])
        self.assertEqual(out['volumes'], {'v0': {'labels': {box.LABEL: 'aihub-bi-000000000000'}}})
        self.assertIn('web: privileged', facts['left'])
        self.assertIn('base', out['services']['db']['networks']['box']['aliases'])
        self.assertLessEqual(sum(s['mem_limit'] for s in out['services'].values()), 2 * box.MEMORY)

    def test_what_is_refused(self):
        other = Path(tempfile.mkdtemp(prefix='bi-out-')).resolve()
        self.addCleanup(shutil.rmtree, other, True)
        (other / 'env').write_text('REAL=1\n')
        (other / 'Dockerfile').write_text('FROM a\n')
        up = os.path.relpath(other, self.root)
        for text in ('include: [a.yaml]\n' + WEB, WEB + '    extends: {service: x}\n', WEB + f'    env_file: {other}/env\n', WEB + f'    env_file: {up}/env\n', WEB + '    env_file: "${UP:-' + up + '}/env"\n',
                     f'services: {{web: {{build: {other}, ports: ["80"]}}}}', f'services: {{web: {{build: {{context: ., dockerfile: {up}/Dockerfile}}, ports: ["80"]}}}}', 'services: {web: {build: "https://x/y.git", ports: ["80"]}}', 'services: {web: {image: "nas:5000/x", ports: ["80"]}}',
                     'services: {aihub-probe: {image: a, ports: ["80"]}}', 'services: {web: {ports: ["80"]}}', 'services: {}', WEB + '    env_file: none.env\n', 'services: {web: {build: {context: ., target: "${x}%{y}"}, ports: ["80"]}}'):
            with self.assertRaises(RuntimeError, msg=text):
                self.boxed(text, Dockerfile='FROM a\n')

    def test_made_up_values(self):
        with patch.dict(os.environ, {'STRIPE_KEY': 'real-of-this-computer', 'PLAIN_SETTING': 'also-real'}):
            out, facts = self.boxed(WEB + '''    command: ["redis", "--requirepass", "S3cr3tRedis!"]
    env_file: app.env
    environment:
      DB_PASSWORD: hunter22
      URL: "postgres://a:hunter22@db/x"
      DSN_TEXT: "host=db password=RealPw2x"
      PIN: "4821"
      FROM_HOST: ${STRIPE_KEY}
      PLAIN: ${PLAIN_SETTING}
      TOKEN_TTL: "3600"
      DEBUG: "true"
      MYNAME: abcdef
''', names=['MYNAME'], app_dot_env='API_TOKEN=realtoken123\nRSA_PRIVATE="-----BEGIN\nBODY\nEND-----"\nMODE=x\nCOPY_OF=realtoken123\n')
        env, text = facts['env']['web'], json.dumps(out) + (self.root / 'app.env').read_text()
        for real in ('hunter22', 'RealPw2x', '4821', 'real-of', 'also-real', 'abcdef', 'realtoken123', 'BODY', 'S3cr3tRedis!'):
            self.assertNotIn(real, text, real)
        self.assertEqual(env['URL'], f"postgres://a:{env['DB_PASSWORD']}@db/x")
        self.assertEqual((env['TOKEN_TTL'], env['DEBUG'], env['MODE'], env['PLAIN'], env['COPY_OF']), ('3600', 'true', 'x', '', env['API_TOKEN']))
        self.assertIn(env['API_TOKEN'], (self.root / 'app.env').read_text())

    def good(self, **o):
        n = 'aihub-bi-000000000000'
        h = dict(Privileged=False, CapAdd=['CHOWN'], CapDrop=['ALL'], SecurityOpt=['no-new-privileges:true'], MaskedPaths=['/proc/kcore'], ReadonlyPaths=['/proc/sys'], NetworkMode=n, PortBindings={}, PidMode='', IpcMode='private', UTSMode='',
                 CgroupnsMode='private', Dns=['172.18.0.1'], RestartPolicy=dict(Name='no'), LogConfig=dict(Type='json-file'), Runtime='runc', Memory=box.MEMORY, MemorySwap=box.MEMORY, PidsLimit=100, NanoCpus=10**9, OomScoreAdj=0, Binds=[n + '_v0:/d:rw'])
        c = dict(Name='/web', HostConfig=dict(h, **o.pop('host', {})), NetworkSettings=dict(Networks={n: {}}), Config=dict(Env=['A=1', 'HTTP_PROXY='], Labels={box.LABEL: n, 'com.docker.compose.project': n, 'traefik.enable': ''}), Mounts=[dict(Type='volume', Name=n + '_v0', Driver='local', Destination='/d')])
        return dict(c, **o), n

    def test_docker_must_say_so(self):
        c, n = self.good()
        vols = {n + '_v0': dict(Driver='local', Options=None)}
        look = lambda c, vols=vols: box.faults([c], n, False, '172.18.0.1', vols)
        self.assertEqual(look(c), [])
        self.assertTrue(look(c, {n + '_v0': dict(Driver='local', Options={'device': '/'})}))
        own, by = 'a' * 64, lambda mode, sits: box.faults([self.good(host=dict(NetworkMode=mode), NetworkSettings=dict(Networks={n: dict(NetworkID=sits)}))[0]], n, False, '172.18.0.1', vols, own)
        self.assertEqual([by(own, own), by(n, ''), by(n, own)], [[], [], []])   # aihub-1.104.1: some versions of Compose name the network by its id
        self.assertTrue(by('b' * 64, own) and by(own, 'b' * 64) and by('bridge', own))
        self.assertTrue(look(self.good(host=dict(NetworkMode=own))[0]), 'an id nobody vouched for')
        for host in (dict(Privileged=True), dict(CapAdd=['SYS_ADMIN']), dict(CapDrop=[]), dict(SecurityOpt=[]), dict(SecurityOpt=['no-new-privileges', 'seccomp=unconfined']), dict(MaskedPaths=None), dict(NetworkMode='bridge'), dict(PortBindings={'80/tcp': [{}]}), dict(PidMode='host'), dict(IpcMode='shareable'),
                     dict(CgroupnsMode='host'), dict(CgroupParent='x'), dict(Devices=[1]), dict(VolumesFrom=['x']), dict(Binds=['/etc:/x']), dict(ExtraHosts=['a:1']), dict(Dns=['8.8.8.8']), dict(Sysctls={'a': 1}), dict(GroupAdd=['0']), dict(RestartPolicy=dict(Name='always')), dict(LogConfig=dict(Type='syslog')), dict(Runtime='x'),
                     dict(Memory=0), dict(PidsLimit=None), dict(NanoCpus=0), dict(MemorySwap=-1), dict(OomScoreAdj=-5)):
            self.assertTrue(look(self.good(host=host)[0]), host)
        for o in (dict(NetworkSettings=dict(Networks={n: {}, 'other': {}})), dict(Mounts=[dict(Type='bind', Destination='/x')]), dict(Mounts=[dict(Type='volume', Name='live_db', Driver='local', Destination='/x')]), dict(Config=dict(Env=['HTTPS_PROXY=http://u:p@x'])), dict(Config=dict(Env=[], Labels={'ofelia.enabled': 'true'}))):
            self.assertTrue(look(self.good(**o)[0]), o)

    def test_docker_s_program_gets_no_sign_ins(self):
        class Hub:
            CONFIG = self.root / 'cfg' / 'config.json'
        (self.root / 'home').mkdir()
        (self.root / 'home' / 'config.json').write_text(json.dumps({'auths': {'x': {'auth': 'c2VjcmV0'}}, 'credsStore': 'desktop', 'proxies': {'default': {'httpProxy': 'http://u:pw@p:1'}}}))
        b = box.Box(Hub, self.root / 'app')
        b.dir.mkdir(parents=True)
        with patch.dict(os.environ, {'DOCKER_CONFIG': str(self.root / 'home'), 'MY_TOKEN': 'x'}):
            b._settings()
            env = b._env()
        conf = json.loads((Path(env['DOCKER_CONFIG']) / 'config.json').read_text())
        self.assertEqual((conf['auths'], set(conf)), ({'aihub.invalid': {}}, {'auths', 'cliPluginsExtraDirs'}), 'one empty entry, or Docker asks the key store of this computer')
        self.assertNotIn('MY_TOKEN', env)

    def test_what_a_crash_left_is_found(self):
        class Hub:
            CONFIG = self.root / 'cfg' / 'config.json'
            save = staticmethod(lambda p, d: p.write_text(json.dumps(d)))
            load = staticmethod(lambda p: json.loads(p.read_text()))
            pid_alive = staticmethod(lambda p: p == 1)
        work = Path(tempfile.gettempdir()).resolve() / (box.TEMP + 'test' + os.urandom(4).hex())
        work.mkdir()
        self.addCleanup(shutil.rmtree, work, True)
        b = box.Box(Hub, work)
        b.mark()
        mark = Hub.CONFIG.with_name('break-in') / (b.name + '.json')
        with patch.object(box, 'remove', lambda name: []):
            Hub.save(mark, dict(Hub.load(mark), pid=1))
            self.assertEqual((box.sweep(Hub), work.exists()), (0, True), 'its run is there')
            Hub.save(mark, dict(Hub.load(mark), pid=2, folder=str(self.root)))
            self.assertEqual((box.sweep(Hub), self.root.exists(), mark.exists()), (1, True, False), 'no other folder is ever removed')
            b.mark()
            Hub.save(mark, dict(Hub.load(mark), pid=2))
            self.assertEqual((box.sweep(Hub), work.exists(), b.dir.exists()), (1, False, False))
        self.assertRaises(ValueError, box.remove, 'my-stack')


def said(who, method='GET', path='/', body='', status=200, answer='', cookie='', sent=None, saved=None, kind='application/json', **heads):
    h = [['Content-Type', kind]] + ([['Set-Cookie', cookie]] if cookie else []) + [[k.replace('_', '-'), v] for k, v in heads.items()]
    return {'as': who, 'method': method, 'path': path, 'body_sent': body, 'sent': sent or {}, 'status': status, 'headers': h, 'body': answer, 'saved': saved or {}}


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.v, self.product = proofs.names(8099)

    def shown(self, kind, rows, step=None, hits=(), **kw):
        return proofs.shown(dict(kind=kind, step=step or len(rows), steps=[{}] * len(rows), **kw), rows, self.v, self.product, 'canary-1', list(hits), '10.0.0.1')

    def test_runs(self):
        a, b = self.v['a'], self.v['b']
        self.assertTrue(self.shown('runs', [said('', path=f'/s?q=1+union+select+{a}*{b}', answer=self.product)])[0])
        self.assertFalse(self.shown('runs', [said('', path=f'/cart?n={a}&price={b}', answer=self.product)])[0], 'an app may multiply on purpose')
        self.assertFalse(self.shown('runs', [said('', path=f'/s?q={a}*{b}', answer=f'{a}*{b}')])[0])
        self.assertFalse(self.shown('runs', [said('', path=f'/s?q={a}*{b}={self.product}', answer=self.product)])[0])

    def test_script(self):
        t = self.v['tag']
        page = lambda inside, **kw: self.shown('script', [said('', path=f'/?q=<script id={t}>', answer=f'<html>{inside}</html>', kind='text/html', **kw)])[0]
        self.assertTrue(page(f'<script id="{t}"></script>'))
        self.assertTrue(page(f'<b on{t}="">'))
        for safe in (f'&lt;script id={t}&gt;', f'<h1 id="{t}">x</h1>', f'<textarea><script id="{t}"></script></textarea>', f'<!-- <script id="{t}"> -->', f'<b title="<script id={t}>">'):
            self.assertFalse(page(safe), safe)
        self.assertFalse(page(f'<script id="{t}"></script>', Content_Disposition='attachment; filename=x'))
        self.assertFalse(self.shown('script', [said('', path='/', sent={'X-Name': f'<script id={t}>'}, answer=f'<script id="{t}"></script>', kind='text/html')])[0], 'nobody else sends that header')

    def people(self, one=None, two=None, *more):
        n = self.v['n']
        return [said('anna', 'POST', '/login', *(one or ('{"name":"u1","password":"first-pass"}',)), cookie='sid=aaaaaaaa'), said('bob', 'POST', '/login', *(two or ('{"name":"u2","password":"second-pass"}',)), cookie='sid=bbbbbbbb'),
                said('anna', 'POST', '/orders', '{"address":"%s"}' % n, answer='{"id":5}', sent={'Cookie': 'sid=aaaaaaaa'}, saved={'id': '5'}), *more]

    def test_reads_other(self):
        read = said('bob', path='/orders/5', answer=self.v['n'], sent={'Cookie': 'sid=bbbbbbbb'})
        self.assertTrue(self.shown('reads_other', self.people(None, None, read))[0])
        self.assertTrue(self.shown('reads_other', self.people(None, None, said('', path='/orders/5', answer=self.v['n'])))[0], 'nobody at all')
        self.assertFalse(self.shown('reads_other', self.people(None, None, said('bob', path='/orders/5', answer=self.v['n'], sent={'Cookie': 'sid=aaaaaaaa'})))[0], "with the owner's cookie")
        self.assertFalse(self.shown('reads_other', self.people(None, ('{"name":"u1","password":"first-pass"}',), read))[0], 'the same person twice')
        self.assertFalse(self.shown('reads_other', self.people(None, None, said('anna', path='/orders/5', answer=self.v['n'])))[0])
        self.assertFalse(self.shown('reads_other', self.people(None, None, said('bob', path='/orders/5', answer='no')))[0])

    def test_common_shapes_of_sign_in(self):
        n, tok = self.v['n'], lambda c: c * 24
        def two(a, b, ca='', cb='', sent=None):
            return [said('anna', 'POST', '/token', a, saved={'t': tok('A')}, cookie=ca), said('bob', 'POST', '/token', b, saved={'t2': tok('B')}, cookie=cb), said('anna', 'POST', '/n', n, sent={'Authorization': 'Bearer ' + tok('A'), **(sent or {})}, saved={'id': '7'}), said('bob', path='/n/7', answer=n, sent={'Authorization': 'Bearer ' + tok('B'), **(sent or {})})]
        self.assertTrue(self.shown('reads_other', two('grant_type=password&client_id=web&username=u1&password=pass-one', 'grant_type=password&client_id=web&username=u2&password=pass-two'))[0])
        self.assertTrue(self.shown('reads_other', two('{"query":"mutation($p:String!){login(password:$p)}","variables":{"p":"pass-one"}}', '{"query":"mutation($p:String!){login(password:$p)}","variables":{"p":"pass-two"}}', sent={'apikey': 'public-key-of-the-app'}))[0])
        self.assertTrue(self.shown('reads_other', two('name=u1&password=pass-one', 'name=u2&password=pass-two', 'lang=en-US', 'lang=en-US'))[0])
        basic = lambda x: {'Authorization': 'Basic ' + base64.b64encode(x.encode()).decode()}
        self.assertTrue(self.shown('reads_other', [said('anna', 'POST', '/n', n, sent=basic('u1:pass-one'), saved={'id': '7'}), said('bob', path='/n/7', answer=n, sent=basic('u2:pass-two'))])[0])
        self.assertFalse(self.shown('reads_other', [said('anna', 'POST', '/n', n, sent=basic('u1:pass-one'), saved={'id': '7'}), said('bob', path='/n/7', answer=n, sent=basic('u1:pass-one'))])[0])

    def test_changes_other(self):
        m = self.v['m']
        rows = lambda c: self.people(None, None, said('bob', 'POST', '/orders/5', m, sent={'Cookie': f'sid={c}'}), said('anna', path='/orders/5', answer=m, sent={'Cookie': 'sid=aaaaaaaa'}))
        self.assertTrue(self.shown('changes_other', rows('bbbbbbbb'))[0])
        self.assertFalse(self.shown('changes_other', rows('aaaaaaaa'))[0])

    def test_open_door_file_and_reaches(self):
        door = lambda x, r: self.shown('open_door', [x, r], 1, refused=2, text='customers')
        no = said('', path='/admin', status=401)
        self.assertTrue(door(said('', path='/export', answer='customers'), no)[0])
        for x, r in ((said('', path='/export', answer='customers', sent={'X-Api-Key': 'k'}), no), (said('', path='/export', answer='customers'), said('', path='/admin')), (said('', path='/export', answer='customers', status=404), no), (said('', path='/admin', answer='customers'), no), (said('', path='/x?customers', answer='customers'), no)):
            self.assertFalse(door(x, r)[0])
        self.assertTrue(self.shown('file', [said('', answer='..canary-1..')])[0])
        self.assertFalse(self.shown('file', [said('', answer='root:x')])[0])
        self.assertTrue(self.shown('reaches', [said('')], hits=[['/' + self.v['tag'], '10.0.0.2']])[0])
        self.assertFalse(self.shown('reaches', [said('')], hits=[['/' + self.v['tag'], '10.0.0.1']])[0], "the probe's own")

    def test_again(self):
        p = dict(kind='file', step=2, steps=[{}, {}], shape=[2, 2])
        self.assertEqual(proofs.again(p, [said(''), said('')], True), 'there')
        self.assertEqual(proofs.again(p, [said(''), said('', status=403)], False), 'gone')
        self.assertEqual(proofs.again(p, [said('', status=500), said('', status=403)], False), 'unclear')
        self.assertEqual(proofs.again(p, [said(''), said('', status=500)], False), 'unclear')
        self.assertEqual(proofs.again(p, [said(''), {'error': 'x'}], False), 'unclear')

    def test_shapes_that_are_none(self):
        for bad in (None, [], {}, dict(kind='odd'), dict(kind='file', steps=[]), dict(kind='file', steps=[{'to': 'evil:80'}], step=1), dict(kind='file', steps=[{'to': 'web:80', 'exec': 'x'}], step=1), dict(kind='file', steps=[{'to': 'web:80'}], step=2), dict(kind='file', steps=[{'to': 'web:80'}], step=True), dict(kind='file', steps=[{'to': 'web:80'}] * 15, step=1), dict(kind='open_door', steps=[{'to': 'web:80'}], step=1)):
            self.assertRaises(ValueError, proofs.proof_ok, bad, {'web:80': 'http'})


@unittest.skipIf(os.name == 'nt', 'the probe is a Linux container')
class DriverTests(unittest.TestCase):
    def setUp(self):
        test = self
        test.got = []

        class App(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode()
                test.got.append((self.command, self.path, dict(self.headers), body))
                out = (b'\x01' * 100000) if self.path == '/big' else b'{"id": 41, "you": "' + (self.headers.get('Cookie') or '').encode() + b'"}'
                self.send_response(200)
                self.send_header('Set-Cookie', 'sid=s3; Path=/')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)
            do_POST = do_GET

            def log_message(self, *a):
                pass
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), App)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.at = f'127.0.0.1:{s.server_address[1]}'

    def send(self, *steps, **names):
        return driver.send(dict(allow={self.at: 'http'}, tries=[dict(steps=[dict({'to': self.at}, **s) for s in steps], names=names)]))['tries'][0]['steps']

    def test_requests(self):
        a, b, c, d = self.send(dict(path='/a b?x={{n}}', **{'as': 'anna'}, save={'id': '"id": (\\d+)'}), dict(method='POST', path='/{{id}}', **{'as': 'anna'}, json={'k': '{{n}}'}), dict(path='/'), {'to': '10.0.0.1:80'}, n='v1')
        self.assertEqual((a['path'], a['saved'], b['path']), ('/a%20b?x=v1', {'id': '41'}, '/41'))
        self.assertIn('sid=s3', b['body'])
        self.assertNotIn('sid', c['body'], 'nobody has no cookies')
        self.assertEqual((d['error'][:14], len(self.got)), ('not an address', 3))
        self.assertEqual(self.got[1][3], '{"k": "v1"}')

    def test_nothing_is_smuggled_in(self):
        self.send(dict(path='/a\r\nX: y HTTP/1.1\r\n', headers={'Transfer-Encoding!': 'chunked', 'X\r\nY': 'a\r\nZ: 1', 'Content-Length': '1'}))
        _, path, heads, _ = self.got[0]
        self.assertNotIn(' ', path)
        self.assertFalse({k.lower() for k in heads} & {'transfer-encoding', 'content-length', 'z', 'y'})

    def test_what_goes_wrong_is_an_answer(self):
        a, b, c, d = self.send(dict(json={'a': 1}, headers='x', save={'x': '('}), {'make': 'jwt', 'alg': 'RS256'}, {'make': 'jwt', 'key': 'k', 'claims': {'sub': '1'}, 'save': 't'}, dict(headers={'Authorization': 'Bearer {{t}}'}))
        self.assertEqual(a['status'], 200)
        self.assertIn('alg is', b['error'])
        self.assertEqual(self.got[-1][2]['Authorization'], 'Bearer ' + c['saved']['t'])

    def test_answers_have_a_limit_together(self):
        with patch.object(driver, 'TOTAL', 300000):
            rows = self.send(*[dict(path='/big')] * 6)
        self.assertLess(len(json.dumps(rows, ensure_ascii=False)), 330000)

    def test_a_try_that_did_not_go_off_is_not_a_closed_way(self):
        out = {'unsure': []}
        driver.closed(OSError(101, 'unreachable'), out)
        driver.closed(TimeoutError(), out)
        self.assertEqual(out['unsure'], [])
        driver.closed(OSError(99, 'no port left'), out)
        self.assertEqual(len(out['unsure']), 1)


class FakeBox:
    """Stands in for the box: an app that adds up what it is sent, unless it is fixed."""
    fixed, made, gone_ = False, None, 0

    def __init__(self, hub, root, image, go, say, until, names, full, images):
        self.root, self.go, self.full, self.canary, self.address, self.log, self.web, self.checked = root, go, full, 'canary-1', '10.0.0.1', {}, {}, dict(containers=2, places=7, network='ipvlan')
        self.facts = dict(env={'web': {'DB_PASSWORD': 'madeup1'}}, left=['web: privileged'], services=['web'])
        FakeBox.made = self

    def mark(self): pass
    def make(self): self.web = {'web:8000': 'http'}

    def send(self, tries):
        out = []
        for t in tries:
            row = []
            for s in t['steps']:
                path = driver.fill(s.get('path') or '/', t['names'])
                m = __import__('re').search(r'(\d+)\*(\d+)', path)
                row.append(said('', path=path, answer=str(int(m.group(1)) * int(m.group(2))) if m and not self.fixed else 'nothing'))
            out.append({'steps': row})
        return out

    def left(self): return dict(names=[], blocked=0)
    def gone(self): FakeBox.gone_ += 1; return []


class RunTests(Folder):
    CONF = dict(deploys=dict(docker=True))

    def run_it(self, answers, job=None, conf=None, step=lambda **a: dict(go=True, room='about $0.10 of $2.00 is used')):
        test, asked = self, []

        class Hub:
            CONFIG = self.root / 'config.json'
            log = staticmethod(lambda *a: None)

            @staticmethod
            def local_path(root, name): return root / name

            @staticmethod
            def fetch_file(project, path, h, rev, dest, caps): dest.write_text('x = 1\nquery(q)\n')

            @staticmethod
            def api(op, _retries=1, _timeout=1, **a):
                if op == 'get_project':
                    return dict(manifest={'app.py': 'h'}, revision=3)
                if op == 'break_in_take':
                    return dict(dict(run='bir_1', kind='test', minutes=5, turns=9, writer=dict(agent='claude', model='m'), name='Shop', known=[], holes=[], secret_names=[]), **(job or {}))
                if op == 'break_in_step':
                    return step(**a)
                test.done = a
                return dict(kept=True)

        def think(hub, t, run, text, minutes, live, ms=None):
            asked.append(text)
            a = answers.pop(0)
            return a if isinstance(a, str) else json.dumps(a), dict(input=1, output=1, cache_read=0, cache_write=0, model='m')
        with patch.object(box, 'Box', FakeBox), patch.object(box, 'sweep', lambda hub: 0), patch.object(bi, 'split_paths', lambda hub, m: (m, [])), patch.object(bi, 'think', think):
            out = bi.task(Hub, dict(name='bir_1', project='p', revision=3), self.CONF if conf is None else conf)
        self.assertFalse(FakeBox.made and FakeBox.made.root.exists(), 'the files are gone')
        return out, asked

    HOLE = dict(title='Runs SQL', severity='high', what='w', fix='f', file='app.py', line=2, proof=dict(kind='runs', step=1, steps=[dict(to='web:8000', path='/?q={{a}}*{{b}}')]))

    def test_a_test(self):
        gone = FakeBox.gone_
        out, asked = self.run_it([dict(notes='seen', find=['query']), 'nonsense', {'try': [dict(steps=[dict(to='web:8000', path='/{{a}}*{{b}}')]), dict(steps=[dict(to='evil:1')])]}, dict(holes=[self.HOLE, dict(self.HOLE, title='Not so', proof=dict(kind='file', step=1, steps=[dict(to='web:8000')]))]), dict(done=True, doubts=['d'])])
        self.assertEqual(out[0], 'done')
        self.assertNotIn('1', out[1].replace('revision 3', ''), 'no count in what a task says')
        r = self.done['report']
        self.assertEqual(([h['title'] for h in r['holes']], r['holes'][0]['code'], r['doubts'], self.done['state']), (['Runs SQL'], 'query(q)', ['d'], 'done'))
        self.assertIn('1: x = 1', asked[0], 'a small project is there from the start')
        self.assertIn('app.py:2: query(q)', asked[1])
        self.assertIn('was not one JSON object', asked[2])
        self.assertIn('Not so: not proved', asked[4])
        self.assertIn('Runs SQL: PROVED', asked[4])
        self.assertEqual(FakeBox.gone_, gone + 1)

    def test_known_ones_again(self):
        hole = dict(id='h1', proof=dict(self.HOLE['proof'], shape=[2]))
        self.run_it([], dict(kind='check', holes=[hole]))
        self.assertEqual(self.done['report']['checked'], [dict(id='h1', now='there')])
        with patch.object(FakeBox, 'fixed', True):
            self.run_it([], dict(kind='check', holes=[hole]))
        self.assertEqual(self.done['report']['checked'], [dict(id='h1', now='gone')])

    def test_the_hub_says_stop(self):
        self.run_it([dict(notes='x', read=['app.py'])], step=lambda **a: dict(go=not a.get('turn'), why='The next turn could pass the limit of $2.00'))
        self.assertEqual((self.done['state'], self.done['why']), ('stopped', 'The next turn could pass the limit of $2.00'))

    def test_a_box_that_is_not_sealed(self):
        def make(b): raise box.NotSealed('x reached this computer')
        with patch.object(FakeBox, 'make', make):
            out, asked = self.run_it([])
        self.assertEqual((out[0], self.done['state'], asked), ('failed', 'failed', []))
        self.assertIn('nothing was attacked', self.done['why'])

    def test_a_computer_that_says_no(self):
        for conf in (dict(self.CONF, break_in=False), {}):
            FakeBox.made = None
            self.assertEqual(self.run_it([], conf=conf)[0][0], 'skipped')
            self.assertIsNone(FakeBox.made)

    def test_who_thinks(self):
        from aihubclient import text_runs
        told, seen = [], {}

        class Hub:
            api = staticmethod(lambda op, **a: told.append((op, a['entries'][0]['project_id'])))

        def agent(hub, t, run, text, ms, minutes, live, system=None, used=None):
            seen.update(system=system, text=text)
            used(dict(input=5, output=1, cache_read=0, cache_write=0, model='m'))
            return '{}'
        with patch.object(text_runs, '_agent', agent):
            got = bi.think(Hub, dict(id='b-1', project='p'), dict(agent='claude', model=''), 'THE APP', 1, None)
        self.assertEqual((got[0], got[1]['input'], told, seen), ('{}', 5, [('usage_tokens_report', 'p')], dict(system=bi.RULES, text='THE APP')))
        self.assertRaises(RuntimeError, bi.think, Hub, dict(id='b-1', project='p'), dict(agent='codex', model=''), 'x', 1, None)

    def test_no_words_of_the_app_pass_as_the_rules(self):
        files = bi.Files(self.root, [])
        self.assertEqual(files.read(['../../etc/passwd', '/etc/passwd'], 1000).count('no such text file'), 2)
        for x, want in (('```json\n{"a": 1}\n```', {'a': 1}), ('Here: {"a": 1} ok', {'a': 1}), ('[1]', None), ('no', None), ('`' * 90000, None)):
            self.assertEqual(bi.object_in(x), want)


@unittest.skipIf(box.here(), 'no Docker of its own here')
class SealTests(Folder):
    """With a real Docker and an image with python3 that is here already (AIHUB_TEST_IMAGE): the whole box."""
    @unittest.skipUnless(os.environ.get('AIHUB_TEST_IMAGE'), 'no image named for it')
    def test_a_real_box(self):
        image = os.environ['AIHUB_TEST_IMAGE']
        self.put(compose_dot_yaml='services:\n  web:\n    build: .\n    ports: ["8000"]\n', Dockerfile=f'FROM {image}\nCMD ["python3", "-m", "http.server", "8000", "-d", "/"]\n')

        class Hub:
            CONFIG = self.root / 'cfg' / 'config.json'
            save = staticmethod(lambda p, d: p.write_text(json.dumps(d)))
        b = box.Box(Hub, self.root, image, images=[image])
        try:
            b.make()
            self.assertEqual(b.checked['containers'], 2)
            self.assertIn(b.canary, b.send([dict(steps=[dict(to='web:8000', path=box.FILE)])])[0]['steps'][0]['body'])
        finally:
            self.assertEqual(b.gone(), [])


if __name__ == '__main__':
    unittest.main()
