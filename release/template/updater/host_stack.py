"""A hub that runs without Docker (deploy/host/host.py), seen by the updater the way stack.py shows a Compose stack: stop it, start it, copy
its data folder, ask it for its health. "kind": "host" in update.json picks it (setup.py host and `update.py configure --kind host` write that).

A hub started at sign-in by its systemd entry (host.py service) is stopped and started through that entry. A hub started by hand in a terminal,
or by Windows Task Scheduler, is the owner's to stop: the update asks for that first, starts the new version only to check it, and says how to
start it again. The settings and data of such a hub live outside this folder (~/.ai-hub), so replacing the folder's files leaves them alone."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

from .stack import Stack, StackError

SERVICE = 'aihub-host.service'
OWN_BACKUPS = 'backups'   # the hub's checked backups inside the data folder: complete copies already, so a snapshot leaves them out and a rollback leaves them alone


class HostStack(Stack):
    needs_image = False

    def __init__(self, root, cfg, run=subprocess.run, sleep=time.sleep):
        super().__init__(root, cfg, run, sleep)
        self._settings, self.managed, self._required = None, False, ''
        own = self.root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        self.python = str(own) if own.is_file() else sys.executable

    def _host(self, *words):
        extra = ['--config', str(Path(self.cfg['host_config']).expanduser())] if self.cfg['host_config'] else []
        return [self.python, str(self.root / 'deploy' / 'host' / 'host.py'), *extra, *words]

    def settings(self):
        """Where this hub listens and keeps its data, as host.py reads its settings (read once: the update replaces host.py)."""
        if self._settings is None:
            self._settings = json.loads(self._call(self._host('settings'), timeout=60).strip().splitlines()[-1])
        return self._settings

    def data(self):
        return Path(self.settings()['data_dir'])

    def answer(self):
        """The running hub's /healthz?full=1 answer, or None."""
        host = self.settings()['host']
        host = '127.0.0.1' if host in ('', '0.0.0.0') else '[::1]' if host == '::' else f'[{host}]' if ':' in host else host
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                    f"http://{host}:{self.settings()['port']}/healthz?full=1", timeout=5) as reply:
                found = json.loads(reply.read(10000))
        except (OSError, ValueError):
            return None
        return found if isinstance(found, dict) else None

    def _entry(self):
        """Whether this folder's hub is run by its systemd entry (running, or enabled to run)."""
        if not sys.platform.startswith('linux') or not shutil.which('systemctl'):
            return False
        code, out, _ = self._probe(['systemctl', '--user', 'show', SERVICE, '-p', 'ActiveState,UnitFileState,ExecStart'], timeout=30)
        return (code == 0 and str(self.root.resolve() / 'deploy' / 'host' / 'host.py') in out
                and any(line in out.splitlines() for line in ('ActiveState=active', 'ActiveState=activating', 'UnitFileState=enabled')))

    def _requirements(self):
        path = self.root / 'requirements.txt'
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ''

    def ready(self):
        code, _, err = self._probe([self.python, '-c', 'import uvicorn, starlette, mcp'], timeout=120)
        if code:
            raise StackError('The Python that runs the hub was not found: run update.py with it, or run "python setup.py host" first '
                             f'({err.strip().splitlines()[-1][:200] if err.strip() else "no answer"})')
        self.managed, self._required = self._entry(), self._requirements()
        if not self.managed and self.answer() is not None:
            raise StackError('The hub is running. Stop it first (Ctrl+C in its terminal; on Windows also: schtasks /End /TN "AI Hub"), then run this again')

    def images(self):
        return []

    def volumes(self):
        return ['data']

    def exists(self, kind, name):
        return kind == 'volume' and self.data().is_dir()

    def untag(self, name):
        pass

    def stop(self):
        if self.managed:
            self._call(['systemctl', '--user', 'stop', SERVICE], timeout=120)
        for _ in range(20):
            if self.answer() is None:
                return
            self.sleep(1)
        raise StackError('The hub is still running: stop it, then run this again')

    def up(self, build):
        """Install what requirements.txt asks for when it changed, then start the hub's own entry. health() starts a hub that has none."""
        if build and self._requirements() != self._required:
            self._required = None   # a half-done install is done again by the rollback
            self._call([self.python, '-m', 'pip', 'install', '-q', '-r', str(self.root / 'requirements.txt')])
            self._required = self._requirements()
        if self.managed:
            self._call(['systemctl', '--user', 'start', SERVICE], timeout=120)
        else:
            self.note = 'Start the hub again with: ' + ' '.join(f'"{w}"' if ' ' in w else w for w in self._host('run'))

    def health(self):
        if self.managed:
            return self._wait(lambda: None)
        log = self.root / 'backups' / 'updates' / 'start.log'
        with open(log, 'w', encoding='utf-8') as out:
            hub = subprocess.Popen(self._host('run'), cwd=self.root, stdin=subprocess.DEVNULL, stdout=out, stderr=out)
        os.chmod(log, 0o600)
        try:
            return self._wait(lambda: None if hub.poll() is None else log.read_text(encoding='utf-8', errors='replace').strip()[-300:] or 'it stopped')
        finally:
            hub.terminate()
            try:
                hub.wait(30)
            except subprocess.TimeoutExpired:
                hub.kill()
                hub.wait(10)

    def _wait(self, ended):
        """The hub's answer once it reports ok, polled until the timeout passes or `ended` says why it will not come."""
        deadline = time.monotonic() + self.cfg['health_timeout_seconds']
        while True:
            answer = self.answer()
            if answer and answer.get('ok') is True:
                return answer
            why = ended()
            if why or time.monotonic() >= deadline:
                raise StackError(f"The hub did not report healthy: {why or answer or 'no answer'}")
            self.sleep(0.5)

    def exec_hub(self, words, stdin=''):
        """The hub's side of the updater (update_bridge.py), in the environment host.py gives the hub, while the hub runs."""
        try:
            if self.answer() is None:
                return 1, '', 'The hub is not running'
            done = self.run(self._host('bridge', words[-1]), cwd=self.root, input=stdin, capture_output=True, text=True, timeout=120)
        except (StackError, OSError, ValueError, subprocess.TimeoutExpired) as error:
            return 1, '', str(error)
        return done.returncode, done.stdout or '', done.stderr or ''

    def save_volume(self, volume, image, folder, name):
        """The data folder, without the hub's own backups in it, as folder/name (.tgz), readable by this user only."""
        data, folder = self.data(), Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        parts = [p for p in sorted(data.iterdir()) if p.name != OWN_BACKUPS]
        size = sum(f.lstat().st_size for p in parts for f in ([p] if p.is_symlink() or not p.is_dir() else p.rglob('*')))
        if shutil.disk_usage(folder).free < size + 100 * 1024 * 1024:
            raise StackError(f'Not enough free space in {folder} for a copy of the data ({size // 2**20} MiB)')
        fd = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'wb') as out, tarfile.open(fileobj=out, mode='w:gz') as tar:
            for part in parts:
                tar.add(part, arcname=part.name)

    def load_volume(self, volume, image, folder, name):
        """Put the data folder back as saved. The copy is unpacked beside the current files first, so a damaged one changes nothing."""
        data = self.data()
        fresh = data / '.restoring'
        shutil.rmtree(fresh, ignore_errors=True)
        fresh.mkdir(parents=True, mode=0o700)
        with tarfile.open(Path(folder) / name) as tar:
            tar.extractall(fresh, **({'filter': 'tar'} if hasattr(tarfile, 'tar_filter') else {}))
        for old in data.iterdir():
            if old.name in (OWN_BACKUPS, fresh.name):
                continue
            shutil.rmtree(old) if old.is_dir() and not old.is_symlink() else old.unlink()
        for new in fresh.iterdir():
            os.replace(new, data / new.name)
        fresh.rmdir()
