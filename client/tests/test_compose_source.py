"""Client aihub-1.105.0 (hub 1.327.0): a deploy reads no file from outside the project (aihubclient/compose_source.py). The cases with real
`docker compose config` need the Compose program but no Docker engine; without it they are skipped."""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub

COMPOSE = bool(shutil.which('docker')) and subprocess.run(['docker', 'compose', 'version'], capture_output=True).returncode == 0
WEB = 'services:\n  web:\n    image: app\n'


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.top = Path(self.tmp.name).resolve(); self.root = self.top / 'proj'; (self.root / '.aihub').mkdir(parents=True)
        self.out = self.top / 'private'; self.out.mkdir()
        self.put('../private/env', 'TOKEN=outside-secret\n'); self.put('../private/labels', 'a=outside-secret\n')
        self.put('../private/more.yaml', 'services:\n  far:\n    image: x\n    environment: {S: outside-secret}\n')
        self.dd, self.cs = aihub.client_part('docker_deploy'), aihub.client_part('compose_source')

    def put(self, name, text):
        p = self.root / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text); return p

    def check(self, text, name='deploy/compose.yaml'):
        self.put(name, text)
        copy, found = self.cs.prepared(self.root / name, self.root)
        self.assertEqual(copy is None, bool(found))
        return '; '.join(found)


class ComposeSourceTests(_Base):
    def test_files_from_outside_are_refused(self):
        out = str(self.out)
        self.put('deploy/inner.yaml', f'include: ["{out}/more.yaml"]\n' + WEB); self.put('deploy/base.yaml', WEB + f'    env_file: {out}/env\n')
        os.symlink(self.out / 'env', self.root / 'deploy' / 'linked.env')
        for text, why in ((f'include: ["{out}/more.yaml"]\n' + WEB, 'include outside'), ('include: ../../private/more.yaml\n' + WEB, 'include outside'),
                          ('include: [{path: [../../private/more.yaml]}]\n' + WEB, 'include outside'), ('include: [inner.yaml]\n' + WEB, 'include outside'),
                          ('include: [{path: base.yaml, project_directory: ../..}]\n' + WEB, 'project_directory'),
                          (f'include: [{{path: base.yaml, env_file: {out}/env}}]\n' + WEB, 'env_file of an include outside'),
                          ('include: ["${HOME}/more.yaml"]\n' + WEB, 'named with a variable'), ('include: ["https://example.com/x.yaml"]\n' + WEB, 'not in the project'),
                          ('include: ["oci://example.com/x"]\n' + WEB, 'not in the project'), (WEB + f'    extends: {{file: {out}/more.yaml, service: far}}\n', 'extends a file that outside'),
                          (WEB + '    extends: {file: base.yaml, service: web}\n', 'env_file outside'), (WEB + '    env_file: "$HOME/.env"\n', 'named with a variable'),
                          (WEB + '    env_file: ["${A:-x.env}"]\n', 'named with a variable'), (WEB + '    env_file: [{path: ../../private/env, required: false}]\n', 'env_file outside'),
                          (WEB + '    env_file: linked.env\n', 'env_file outside'), (WEB + f'    label_file: {out}/labels\n', 'label_file outside'),
                          (WEB + '    env_file: none.env\n', 'not in the project'), ('services: {web: !reset null}\n', 'could not be read')):
            with self.subTest(text):
                got = self.check(text)
                self.assertIn(why, got); self.assertNotIn('outside-secret', got)
                self.assertFalse((self.root / '.aihub' / 'compose').exists())   # nothing is written, so nothing can be given to Compose

    def test_links_and_loops(self):
        os.symlink(self.out / 'env', self.root / '.env')
        self.assertIn('.env outside', self.check(WEB)); (self.root / '.env').unlink()
        (self.root / 'compose.yaml').symlink_to(self.out / 'more.yaml')
        self.assertIn('link to a file outside', '; '.join(self.cs.prepared(self.root / 'compose.yaml', self.root)[1]))
        self.assertEqual(self.check('include: [compose.yaml]\n' + WEB), '')   # Compose itself says that this goes round
        for i in range(60):
            self.put(f'deploy/{i}.yaml', f'include: ["{i + 1}.yaml"]\n')
        self.assertIn('more than 40', self.check('include: [0.yaml]\n' + WEB))

    def test_what_the_project_wrote_stays(self):
        tree = {'a': None, 'b': [self.cs.yaml.Plain('010'), '010', self.cs.yaml.Plain('yes it is'), 'x"' + chr(92) + '\n' + chr(0x2028) + chr(233) + '$$'], '8080': {}, 'c': []}
        text = self.cs.written(tree)
        self.assertIn('[010,\n"010"', text); self.assertIn(chr(92) + 'u2028', text); self.assertEqual(self.cs.yaml.read(text), tree)

    def test_more_that_is_refused_on_the_finished_configuration(self):
        for svc, why in ((dict(use_api_socket=True), 'Docker socket'), (dict(provider={'type': 'x'}), 'provider'), (dict(volumes_from=['container:db']), 'volumes_from'),
                         (dict(build=dict(context=str(self.root), dockerfile='../private/Dockerfile')), 'Dockerfile outside'),
                         (dict(build=dict(context=str(self.root), ssh=['me=/home/me/.ssh/id'])), 'SSH key')):
            self.assertIn(why, '; '.join(self.dd.problems({'services': {'web': svc}}, self.root)))
        fine = dict(build=dict(context=str(self.root / 'deploy'), dockerfile='../Dockerfile', ssh=['default']), volumes_from=['db'])
        self.assertEqual(self.dd.problems({'services': {'web': fine, 'db': {}}}, self.root), [])


@unittest.skipUnless(COMPOSE, 'Docker Compose is not installed')
class ComposeCopyTests(_Base):
    """The real Compose reads the copy exactly as it reads the project's own files."""

    def config(self, files, raw=False):
        env = {k: v for k, v in os.environ.items() if not k.startswith('COMPOSE_')}
        return self.dd._config(files, self.root, 's', env, raw)

    def test_a_project_of_several_files_reads_the_same(self):
        f = self.put('deploy/compose.yaml', '''include:
  - parts/db.yaml
  - {path: [../shared/cache.yaml], project_directory: ../shared, env_file: ../cfg/cache.env}
services:
  web:
    extends: {file: ../shared/base.yaml, service: base}
    env_file: [../cfg/web.env, {path: missing.env, required: false}]
    label_file: ../cfg/labels
    environment: {T: 010, U: 1e3, V: yes, W: 'yes', D: 2001-01-01, N: , B: true, F: 1.10, TOP: "${TOPVAR:-none}", ROOT: "${ROOTVAR:-none}"}
    command: ["a $$x", "b\\tc \\xe9"]
    deploy: {resources: {limits: {cpus: 0.5, memory: 64m}}}
    ports: ["8080:80"]
  side: {extends: other}
  other: {image: x, volumes: ["./here:/h"]}
volumes: {named: }
''')
        self.put('deploy/parts/db.yaml', 'services:\n  db: {image: "postgres:${PGV:-16}", volumes: ["./data:/d"], env_file: db.env}\n')
        self.put('shared/cache.yaml', 'services:\n  cache: {image: "redis:${CACHEV:-0}", volumes: [{type: bind, source: ./c, target: /c}]}\n')
        self.put('shared/base.yaml', 'services:\n  base:\n    extends: {file: deeper.yaml, service: deep}\n    build: {context: ./ctx, additional_contexts: {more: ../cfg}}\n'
                                     '    volumes: ["./b:/b:ro", "named:/n"]\n    env_file: base.env\n')
        self.put('shared/deeper.yaml', 'services:\n  deep: {restart: always, volumes: ["./deep:/deep"]}\n')
        for name, text in {'cfg/cache.env': 'CACHEV=7', 'cfg/web.env': 'A=1', 'cfg/labels': 'x.y=z', 'deploy/parts/db.env': 'P=1', 'shared/base.env': 'B=2',
                           'deploy/.env': 'TOPVAR=deploy', '.env': 'ROOTVAR=root', 'deploy/parts/.env': 'PGV=15'}.items():
            self.put(name, text + '\n')
        files, found = self.dd.compose_args(f, self.root)
        self.assertEqual(found, [])
        for raw in (False, True):
            self.assertEqual(self.config(files, raw), self.config(['-f', str(f)], raw))
        got = self.config(files)['services']
        self.assertEqual((got['db']['image'], got['cache']['image'], got['web']['environment']['B']), ('postgres:15', 'redis:7', 'true'))
        self.assertEqual(self.dd.problems(self.config(files), self.root), [])

    def test_what_was_let_in_before_is_refused_before_anything_starts(self):
        aihub_calls = []
        real = self.dd._docker

        def docker(args, **kw):
            aihub_calls.append(args); return real(args, **kw)
        for text in (WEB + '    env_file: ["${AWAY}/env"]\n', 'include: ["${AWAY}/more.yaml"]\n' + WEB, WEB + '    extends: {file: "../../private/more.yaml", service: far}\n'):
            f = self.put('deploy/compose.yaml', text)
            env = dict(os.environ, AWAY=str(self.out))
            self.assertIn('outside-secret', json.dumps(self.dd._config(['-f', str(f)], self.root, 's', env)))   # Compose alone brings it in
            with patch.object(self.dd, '_docker', side_effect=docker):
                ours, checks, found = self.dd.check_all(aihub, self.root, 'p', 's', 'new', env)
            self.assertTrue(found); self.assertEqual((ours, aihub_calls), ([], []))


if __name__ == '__main__':
    unittest.main()
