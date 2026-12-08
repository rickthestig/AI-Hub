"""Shared helpers for the setup options: run a command (or only print it with --dry-run), ask yes/no, look for programs.
Nothing here starts a thing the user has not agreed to."""
import shutil
import subprocess
import sys


class Shell:
    def __init__(self, dry=False, root=None, read=input, interactive=None):
        self.dry, self.root, self.read = dry, root, read
        self.interactive = sys.stdin.isatty() if interactive is None else interactive

    def run(self, cmd, cwd=None):
        """Run an argument list; returns the exit code (0 for a dry run)."""
        shown = ' '.join(f'"{c}"' if ' ' in str(c) else str(c) for c in cmd)
        print(('[dry run] ' if self.dry else '> ') + shown)
        if self.dry:
            return 0
        return subprocess.run([str(c) for c in cmd], cwd=str(cwd or self.root)).returncode

    def yes(self, question):
        """Ask a yes/no question; the answer is no when nobody can answer."""
        if not self.interactive:
            print(question + ' [no: not interactive]')
            return False
        return self._line(question + ' [y/N] ').lower() in ('y', 'yes')

    def ask(self, question, default=''):
        if not self.interactive:
            return default
        return self._line(question + (f' [{default}]' if default else '') + ': ') or default

    def _line(self, prompt):
        """One typed line; an input that ends (EOF) counts as an empty answer."""
        try:
            return self.read(prompt).strip()
        except EOFError:
            return ''

    def has(self, program):
        return shutil.which(program) is not None

    def docker_ready(self):
        """True when Docker and its Compose plugin answer; prints what is missing otherwise. A dry run only shows the commands, so it always passes."""
        if self.dry:
            print('[dry run] not checking for Docker')
            return True
        if not self.has('docker'):
            print('Docker is not installed (or not on PATH). Install Docker, or choose option 1 (no Docker).')
            return False
        if subprocess.run(['docker', 'compose', 'version'], capture_output=True).returncode != 0:
            print('The Docker Compose plugin is missing: install it, or choose option 1 (no Docker).')
            return False
        return True
