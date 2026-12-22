"""Install from a downloaded ZIP (a release's package, or GitHub's source archive of a tag or a pushed commit).

Each package file is planned on its own (merge.py): the update's version where only the update changed it, yours where
only you did, a line-by-line merge where both did, and a conflict for you to answer where the two cannot be merged. Files
the package never carried (.env, update.json, backups/, files you added) are never touched. The snapshot keeps every file
the update writes or removes, and the record of what was installed (install_state)."""
import json
import os
import shutil
from pathlib import Path

from . import github, install_state, merge, package, review, versions


class ArchiveSource:
    kind = 'archive'

    def __init__(self, root, client, cfg, work):
        self.root, self.client, self.cfg, self.work = Path(root), client, cfg, Path(work)
        self.steps, self.state, self.target = [], None, {}

    def stage(self, target, work=None):
        """Download, check the published checksum, unpack and verify the package for `target`."""
        work = Path(work or self.work)
        work.mkdir(parents=True, exist_ok=True)
        archive = work / 'download.zip'
        limit = self.cfg['max_download_mb'] * 1024 * 1024
        digest = self.client.download(target['zip'], archive, limit, target['accept'])
        if target.get('checksum'):
            expected = github.checksum_of(self.client, target['checksum'])
            if digest != expected:
                raise ValueError('The downloaded package does not match its published SHA-256')
        unpacked = work / 'unpacked'
        package.extract(archive, unpacked, limit)
        if target.get('verify') == 'tree':
            root = package.tree_root(unpacked, self.cfg['package_dir'])
            return package.stage_tree(root, target, github.tree(self.client, self.cfg, target['commit']))
        return package.stage_checked(package.find_root(unpacked), target)

    def prepare(self, staged, target, choices, prefer=''):
        """Plan the install; returns the conflicts still open after your saved answers, `choices` and `prefer`."""
        self.target, self.state = target, install_state.current(self.root, self.cfg['layout'])
        if self.state.get('seeded') and self.cfg['layout'] == 'source':
            self._find_source()
        elif self.state.get('seeded'):
            self._find_originals(staged)
        self.steps = merge.plan(self.root, self.state, staged)
        answers = review.choices(self.root, self.steps)
        answers.update({k: v for k, v in choices.items() if v in ('mine', 'theirs')})
        still = merge.decide(self.steps, answers)
        if still and prefer in ('mine', 'theirs'):
            still = merge.decide(self.steps, {s['path']: prefer for s in still})
        return still

    def _find_source(self):
        """For a folder of the hub's source set up before setup.py kept a record: the release of the version it holds says what was downloaded.
        Without that release, every file the update changes is asked about."""
        try:
            target = github.release_for(self.client, self.cfg, versions.read(self.root))
            if target:
                found = self.stage(target, self.work / 'originals')
                self.state = dict(self.state, files=dict(found.files))
                install_state.add_originals(self.root, found.root, found.files)
        except (ValueError, OSError):
            pass

    def _find_originals(self, staged):
        """For a folder installed before records were kept: fetch the release it was installed from, so files changed both
        here and in the update can still be merged line by line. Without that release they are asked about."""
        wanted = {name: digest for name, digest in install_state.missing_originals(self.root, self.state).items()
                  if staged.files.get(name) not in (None, digest) and (self.root / name).is_file()}
        if not wanted:
            return
        try:
            target = github.release_for(self.client, self.cfg, versions.read(self.root))
            if target:
                found = self.stage(target, self.work / 'originals')
                install_state.add_originals(self.root, found.root, wanted)
        except (ValueError, OSError):
            pass  # an original that cannot be fetched only means that file is asked about

    def review(self, target, staged):
        return review.write(self.root, target, self.steps, staged, self.state)

    def summary(self):
        return merge.summary(self.steps)

    def local_changes(self):
        return package.changed(self.root, package.read_manifest(self.root))

    def save(self, snapdir, staged):
        """Copy aside every file the update will write or remove, and the record of what is installed."""
        code = Path(snapdir) / 'code'
        names = merge.touched(self.steps) if self.steps else sorted(set(package.read_manifest(self.root)) | set(staged.files))
        kept = sorted(n for n in names if (self.root / n).is_file())
        added = sorted(set(names) - set(kept))
        for name in kept:
            (code / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.root / name, code / name)
        (Path(snapdir) / 'code-files.json').write_text(json.dumps(dict(kept=kept, added=added), indent=1), encoding='utf-8')
        install_state.keep(self.root, snapdir)

    def install(self, staged):
        merge.install(self.root, staged, self.steps, _replace)
        install_state.save(self.root, staged, self.target)

    def restore(self, snapdir):
        """Put back exactly the files saved in `snapdir`, removing the files the update added."""
        code = Path(snapdir) / 'code'
        saved = json.loads((Path(snapdir) / 'code-files.json').read_text(encoding='utf-8'))
        if isinstance(saved, list):  # a snapshot from before updates kept your changes
            kept, added = saved, sorted(set(package.read_manifest(self.root)) - set(saved))
        else:
            kept, added = saved['kept'], saved['added']
        for name in map(package.safe_name, added):
            (self.root / name).unlink(missing_ok=True)
        for name in map(package.safe_name, kept):
            _replace(code / name, self.root / name)
        install_state.bring_back(self.root, snapdir)


def _replace(source, dest):
    """Copy `source` over `dest` in one step (write beside it, then rename)."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + '.updating')
    shutil.copyfile(source, temp)
    if dest.suffix == '.sh' or os.access(source, os.X_OK):
        temp.chmod(0o755)
    os.replace(temp, dest)
