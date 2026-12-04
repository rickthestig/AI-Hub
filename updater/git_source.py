"""Install into a folder cloned with Git: fetch the published commit, then fast-forward to it, or merge it into the
branch when this checkout has commits of its own (your changes stay; where both changed the same lines it stops before
changing anything). Uncommitted edits stop the update: commit them and it merges them. The snapshot is the commit and
branch the folder was on, so rollback is a checkout."""
import json
import os
import re
import subprocess
from pathlib import Path

from . import install_state, package, review


class GitSource:
    kind = 'git'

    def __init__(self, root, client, cfg, work, run=subprocess.run):
        self.root, self.cfg, self.work, self.run = Path(root), cfg, Path(work), run
        self.conflicted, self.strategy, self.target, self.mode = [], '', {}, ''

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
        staged = package.stage_plain(self.work / 'unpacked', target, commit)
        staged.included = self._run('merge-base', '--is-ancestor', commit, 'HEAD').returncode == 0
        if staged.included:
            self._remember(target, staged)
        return staged

    def head(self):
        done = self._run('rev-parse', 'HEAD')
        return done.stdout.strip() if done.returncode == 0 else ''

    def prepare(self, staged, target, choices, prefer=''):
        """How the commit goes in: a fast-forward, or a merge into this branch. Returns the files a merge would leave in
        conflict (none when `prefer` settles them: git's -X ours or -X theirs)."""
        self.target = target
        edited = self.local_changes()
        if edited:
            raise ValueError(f'{len(edited)} file(s) have uncommitted edits here, for example: {", ".join(edited[:5])}. '
                             'Commit them (git commit -am "my changes") and the update merges them; or stash them.')
        if self._run('merge-base', '--is-ancestor', 'HEAD', staged.ref).returncode == 0:
            self.mode = 'fast-forward'
            return []
        if self._run('symbolic-ref', '-q', 'HEAD').returncode != 0:
            raise ValueError('This checkout has commits of its own and is not on a branch: switch to a branch '
                             '(git switch -c my-hub) so the update can merge into it')
        self.mode, self.strategy = 'merge', {'mine': 'ours', 'theirs': 'theirs'}.get(prefer, '')
        self.conflicted = [] if self.strategy else self._would_conflict(staged.ref)
        return [dict(path=name, action='conflict', reason='both-changed', mine=None, base=None, theirs=None)
                for name in self.conflicted]

    def _would_conflict(self, commit):
        """The files a merge of `commit` would leave in conflict, worked out without touching the folder."""
        done = self._run('merge-tree', '--write-tree', '--name-only', '--no-messages', 'HEAD', commit)
        if done.returncode == 0:
            return []
        if done.returncode == 1:
            return [line for line in done.stdout.splitlines()[1:] if line.strip()]
        return []  # an older git: the merge itself finds out, and a failed merge is rolled back

    def review(self, target, staged):
        steps = [dict(path=n, action='conflict', reason='both-changed', mine=None, base=None,
                      theirs='x' if (staged.root / n).is_file() else None) for n in self.conflicted]
        return review.write(self.root, target, steps, staged, dict(files={}), kind='git')

    def summary(self):
        return {'merged': 1 if self.mode == 'merge' else 0, 'conflicts': len(self.conflicted), 'how': self.mode}

    def local_changes(self):
        """Tracked files with uncommitted edits (an update would mix them with the new commit)."""
        done = self._run('status', '--porcelain', '--untracked-files=no')
        if done.returncode:
            raise ValueError(f"git status failed: {(done.stderr or done.stdout).strip()[:300]}")
        lines = done.stdout.splitlines()
        return sorted(line[3:] for line in lines if line.strip())

    def save(self, snapdir, staged):
        branch = self._run('symbolic-ref', '--quiet', '--short', 'HEAD').stdout.strip()
        state = {'head': self.git('rev-parse', 'HEAD'), 'branch': branch}
        (Path(snapdir) / 'git.json').write_text(json.dumps(state), encoding='utf-8')
        install_state.keep(self.root, snapdir)

    def install(self, staged):
        if self.mode != 'merge':
            self.git('merge', '--ff-only', '--quiet', staged.ref)
        else:
            done = self._run('merge', '--no-edit', '--quiet', *(['-X', self.strategy] if self.strategy else []), staged.ref)
            if done.returncode:
                self._run('merge', '--abort')
                raise ValueError(f"git merge failed: {(done.stderr or done.stdout).strip()[:300]}")
        self._remember(self.target, staged)

    def _remember(self, target, staged):
        """Note which published commit this checkout now holds, so the next check compares from it."""
        state = install_state.load(self.root) or {}
        install_state.write(self.root, dict(state, kind=target.get('kind', ''), ref=target.get('ref', ''),
                                            commit=staged.ref, name=target.get('name', ''), version=staged.version,
                                            files=state.get('files', {}), seeded=False))

    def restore(self, snapdir):
        self._run('merge', '--abort')
        install_state.bring_back(self.root, snapdir)
        state = json.loads((Path(snapdir) / 'git.json').read_text(encoding='utf-8'))
        if state['branch']:
            self.git('checkout', '--quiet', '-B', state['branch'], state['head'])
        else:
            self.git('checkout', '--quiet', '--detach', state['head'])
