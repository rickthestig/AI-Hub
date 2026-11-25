"""Install into a folder cloned with Git: fetch the published commit, verify its files, then fast-forward
(or check out) to it. The snapshot is the commit and branch the folder was on, so rollback is a checkout."""
import json
import os
import re
import subprocess
from pathlib import Path

from . import package


class GitSource:
    kind = 'git'

    def __init__(self, root, client, cfg, work, run=subprocess.run):
        self.root, self.cfg, self.work, self.run = Path(root), cfg, Path(work), run

    @staticmethod
    def detect(root):
        return (Path(root) / '.git').exists()

    def _run(self, *args):
        """Run git in the install folder; it never waits for a password prompt and never runs for ever."""
        env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
        try:
            return self.run([*self.cfg['git'], '-C', str(self.root), *args], capture_output=True, text=True,
                            env=env, timeout=600)
        except FileNotFoundError:
            raise ValueError(f"{self.cfg['git'][0]} is not installed or not on PATH") from None
        except subprocess.TimeoutExpired:
            raise ValueError(f'git {args[0]} took too long') from None

    def git(self, *args):
        done = self._run(*args)
        if done.returncode:
            raise ValueError(f"git {args[0]} failed: {(done.stderr or done.stdout).strip()[:300]}")
        return done.stdout.strip()

    def stage(self, target):
        """Fetch `target` from origin and verify the committed files against their manifest."""
        origin = self.git('remote', 'get-url', 'origin')
        slug = re.sub(r'\.git$', '', origin.rstrip('/')).lower()
        if not slug.endswith(self.cfg['repo'].lower()):
            raise ValueError(f"This checkout's origin is not {self.cfg['repo']}: update it with git instead")
        if target['kind'] == 'release':
            self.git('fetch', '--quiet', '--no-tags', 'origin', f"refs/tags/{target['ref']}")
        else:
            self.git('fetch', '--quiet', '--no-tags', 'origin', f"refs/heads/{target['branch']}")
            if self.git('rev-parse', 'FETCH_HEAD') != target['ref']:
                raise ValueError(f"{target['branch']} moved while checking; run the update again")
        commit = self.git('rev-parse', 'FETCH_HEAD^{commit}')
        self.work.mkdir(parents=True, exist_ok=True)
        archive = self.work / 'commit.zip'
        tree = f'{commit}:{self.cfg["package_dir"].strip("/")}' if self.cfg['package_dir'] else commit
        self.git('archive', '--format=zip', '-o', str(archive), tree)
        package.extract(archive, self.work / 'unpacked', self.cfg['max_download_mb'] * 1024 * 1024)
        return package.stage_checked(package.find_root(self.work / 'unpacked'), target, ref=commit)

    def local_changes(self):
        """Tracked files with uncommitted edits (an update would mix them with the new commit)."""
        lines = self.git('status', '--porcelain', '--untracked-files=no').splitlines()
        return sorted(line[3:] for line in lines if line.strip())

    def save(self, snapdir, staged):
        branch = self._run('symbolic-ref', '--quiet', '--short', 'HEAD').stdout.strip()
        state = {'head': self.git('rev-parse', 'HEAD'), 'branch': branch}
        (Path(snapdir) / 'git.json').write_text(json.dumps(state), encoding='utf-8')

    def install(self, staged):
        head = self.git('rev-parse', 'HEAD')
        branch_ok = self._run('merge-base', '--is-ancestor', head, staged.ref).returncode == 0
        on_branch = self._run('symbolic-ref', '-q', 'HEAD').returncode == 0
        if on_branch and branch_ok:
            self.git('merge', '--ff-only', '--quiet', staged.ref)
        else:
            self.git('checkout', '--quiet', '--detach', staged.ref)

    def restore(self, snapdir):
        state = json.loads((Path(snapdir) / 'git.json').read_text(encoding='utf-8'))
        if state['branch']:
            self.git('checkout', '--quiet', '-B', state['branch'], state['head'])
        else:
            self.git('checkout', '--quiet', '--detach', state['head'])
