"""Install from a downloaded ZIP: package files are copied over the folder, and the snapshot keeps every file
an update replaces or removes. Files the package does not list (.env, update.json, backups/) are never touched."""
import json
import os
import shutil
from pathlib import Path

from . import github, package


class ArchiveSource:
    kind = 'archive'

    def __init__(self, root, client, cfg, work):
        self.root, self.client, self.cfg, self.work = Path(root), client, cfg, Path(work)

    def stage(self, target):
        """Download, check the published checksum, unpack and verify the package for `target`."""
        self.work.mkdir(parents=True, exist_ok=True)
        archive = self.work / 'download.zip'
        limit = self.cfg['max_download_mb'] * 1024 * 1024
        digest = self.client.download(target['zip'], archive, limit, target['accept'])
        if target.get('checksum'):
            expected = github.checksum_of(self.client, target['checksum'])
            if digest != expected:
                raise ValueError('The downloaded package does not match its published SHA-256')
        unpacked = self.work / 'unpacked'
        package.extract(archive, unpacked, limit)
        return package.stage_checked(package.find_root(unpacked), target)

    def local_changes(self):
        return package.changed(self.root, package.read_manifest(self.root))

    def save(self, snapdir, staged):
        """Copy aside every file the update will replace or remove."""
        code = Path(snapdir) / 'code'
        names = set(package.read_manifest(self.root)) | set(staged.listed) | {package.MANIFEST, 'SOURCE.json'}
        kept = sorted(n for n in names if (self.root / n).is_file())
        for name in kept:
            (code / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.root / name, code / name)
        (Path(snapdir) / 'code-files.json').write_text(json.dumps(kept, indent=1), encoding='utf-8')

    def install(self, staged):
        old = package.read_manifest(self.root)
        for name in [*staged.listed, package.MANIFEST]:
            _replace(staged.root / name, self.root / name)
        for name in sorted(set(old) - set(staged.listed)):
            (self.root / name).unlink(missing_ok=True)

    def restore(self, snapdir):
        """Put back exactly the files saved in `snapdir`, removing package files the update added."""
        code = Path(snapdir) / 'code'
        kept = json.loads((Path(snapdir) / 'code-files.json').read_text(encoding='utf-8'))
        for name in sorted(set(package.read_manifest(self.root)) - set(kept)):
            (self.root / package.safe_name(name)).unlink(missing_ok=True)
        for name in map(package.safe_name, kept):
            _replace(code / name, self.root / name)


def _replace(source, dest):
    """Copy `source` over `dest` in one step (write beside it, then rename)."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + '.updating')
    shutil.copyfile(source, temp)
    if dest.suffix == '.sh' or os.access(source, os.X_OK):
        temp.chmod(0o755)
    os.replace(temp, dest)
