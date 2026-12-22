"""The install folder's Docker Compose stack: its images and named volumes, stop and start, volume tarballs,
and the health check that proves which version is running."""
import json
import os
import re
import subprocess
import time
from pathlib import Path

HEALTH = ('import sys,urllib.request;'
          'print(urllib.request.urlopen(sys.argv[1],timeout=5).read().decode())')


class StackError(Exception):
    pass


class Stack:
    needs_image = True   # its volumes are copied with a tool from a built image (host_stack.py, without Docker, needs none)
    note = ''   # what is left for the person to do after a start (host_stack.py)

    def __init__(self, root, cfg, run=subprocess.run, sleep=time.sleep):
        self.root, self.cfg, self.run, self.sleep = Path(root), cfg, run, sleep
        self._config = None

    def _call(self, words, timeout=1800, capture=True):
        try:
            done = self.run(words, cwd=self.root, capture_output=capture, text=True, timeout=timeout)
        except FileNotFoundError:
            raise StackError(f'{words[0]} is not installed or not on PATH' + (
                '. A hub that runs without Docker says so once: python update.py configure --kind host' if words[0] == 'docker' else '')) from None
        except subprocess.TimeoutExpired:
            raise StackError(f'{" ".join(words[:3])} took too long') from None
        if done.returncode:
            detail = ((done.stderr or '') + (done.stdout or '')).strip()[-600:] if capture else ''
            raise StackError(f'{" ".join(words[:4])} failed{": " + detail if detail else ""}')
        return done.stdout or ''

    def _probe(self, words, timeout=120):
        """Run `words` without raising: (exit code, output, errors). A timeout or a missing program is a failure."""
        try:
            done = self.run(words, cwd=self.root, capture_output=True, text=True, timeout=timeout)
        except (FileNotFoundError, subprocess.TimeoutExpired) as error:
            return 1, '', str(error)
        return done.returncode, done.stdout or '', done.stderr or ''

    def compose(self, *args, **kw):
        return self._call([*self.cfg['compose'], *args], **kw)

    def docker(self, *args, **kw):
        return self._call([*self.cfg['docker'], *args], **kw)

    def ready(self):
        """Fail early, before anything changes, when Docker or Compose cannot run here, or this is not the stack that runs here."""
        if self._other_stack():
            raise StackError('This folder runs the hub with compose.standalone.yaml (its .env names AI_HUB_DOMAIN), and update.json does not say so. '
                             'Run once: python update.py configure --kind domain')
        self.docker('info', '--format', '{{.ServerVersion}}', timeout=60)
        self.config()

    def _other_stack(self):
        """A hub set up with `setup.py domain` before setup.py wrote update.json: updating compose.yaml's stack would leave it untouched."""
        env = self.root / '.env'
        if self.cfg['compose'] != ['docker', 'compose'] or os.environ.get('COMPOSE_FILE') or not (self.root / 'compose.standalone.yaml').is_file() or not env.is_file():
            return False
        lines = env.read_text(encoding='utf-8', errors='replace').splitlines()
        return any(re.match(r'AI_HUB_DOMAIN=\s*\S', x) for x in lines) and not any(x.startswith('COMPOSE_FILE=') for x in lines)

    def config(self):
        if self._config is None:
            self._config = json.loads(self.compose('config', '--format', 'json', timeout=120))
        return self._config

    def images(self):
        """Images this folder builds (services with a build section), which the update rebuilds."""
        services = self.config().get('services', {}).values()
        return sorted({s['image'] for s in services if s.get('build') and s.get('image')})

    def volumes(self):
        return sorted(v.get('name') for v in (self.config().get('volumes') or {}).values() if v.get('name'))

    def exists(self, kind, name):
        return self._probe([*self.cfg['docker'], kind, 'inspect', name])[0] == 0

    def tag(self, source, dest):
        self.docker('image', 'tag', source, dest, timeout=120)

    def untag(self, name):
        self._probe([*self.cfg['docker'], 'image', 'rm', name])

    def stop(self):
        self.compose('stop', timeout=300)

    def up(self, build):
        self.compose('up', '-d', '--wait', *(['--build'] if build else []), capture=False)

    def save_volume(self, volume, image, folder, name):
        """Write the whole of `volume` to folder/name as a .tgz, using `image` for tar."""
        Path(folder).mkdir(parents=True, exist_ok=True)
        self.docker('run', '--rm', '--network', 'none', '--user', '0:0', '--entrypoint', 'tar',
                    '--mount', f'type=volume,source={volume},target=/v,readonly',
                    '--mount', f'type=bind,source={Path(folder).resolve()},target=/backup',
                    image, '-C', '/v', '-czf', f'/backup/{name}', '.')
        if not (Path(folder) / name).is_file() or (Path(folder) / name).stat().st_size == 0:
            raise StackError(f'The backup of volume {volume} was not written')

    def load_volume(self, volume, image, folder, name):
        """Empty `volume`, then unpack folder/name into it."""
        self.docker('run', '--rm', '--network', 'none', '--user', '0:0', '--entrypoint', 'sh',
                    '--mount', f'type=volume,source={volume},target=/v',
                    '--mount', f'type=bind,source={Path(folder).resolve()},target=/backup,readonly',
                    image, '-c', 'find /v -mindepth 1 -delete && tar -xzf "/backup/$1" -C /v', 'sh', name)

    def exec_hub(self, words, stdin=''):
        """Run `words` in the running hub container with `stdin` as input: (exit code, output, errors), never raising."""
        try:
            done = self.run([*self.cfg['compose'], 'exec', '-T', self.cfg['health_service'], *words], cwd=self.root,
                            input=stdin, capture_output=True, text=True, timeout=120)
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as error:
            return 1, '', str(error)
        return done.returncode, done.stdout or '', done.stderr or ''

    def health(self):
        """The running hub's /healthz?full=1 answer, polled until it reports ok or the timeout passes."""
        deadline = time.monotonic() + self.cfg['health_timeout_seconds']
        last = 'no answer'
        while True:
            code, out, err = self._probe([*self.cfg['compose'], 'exec', '-T', self.cfg['health_service'],
                                          'python', '-c', HEALTH, self.cfg['health_url']], timeout=60)
            if code == 0:
                try:
                    answer = json.loads(out.strip().splitlines()[-1])
                    if isinstance(answer, dict) and answer.get('ok') is True:
                        return answer
                    last = str(answer)[:200]
                except (ValueError, IndexError):
                    last = out.strip()[:200]
            else:
                last = (err or out).strip()[-200:]
            if time.monotonic() >= deadline:
                raise StackError(f'The hub did not report healthy: {last}')
            self.sleep(3)
