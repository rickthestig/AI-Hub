"""Unpack a downloaded package safely and check every file against the package's MANIFEST.sha256."""
import hashlib
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

from . import versions

MANIFEST = 'MANIFEST.sha256'
MAX_FILES = 6000
LINE = re.compile(r'([0-9a-f]{64})  (\S.*)')


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as file:
        while block := file.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def safe_name(name):
    """A relative POSIX path with no '..', drive or backslash, or ValueError."""
    path = PurePosixPath(name)
    if (not name or '\\' in name or ':' in name or path.is_absolute()
            or any(part in ('', '.', '..') for part in path.parts)):
        raise ValueError(f'Unsafe path in package: {name!r}')
    return path


def extract(archive, dest, limit):
    """Unpack `archive` into the empty folder `dest`, refusing links, unsafe paths and more than `limit` bytes."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=False)
    total = 0
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if len(members) > MAX_FILES:
            raise ValueError('The package has too many files')
        for member in members:
            if stat.S_ISLNK(member.external_attr >> 16):
                raise ValueError(f'The package holds a link: {member.filename}')
            name = member.filename.rstrip('/') if member.is_dir() else member.filename
            path = safe_name(name)
            if member.is_dir():
                continue
            total += member.file_size
            if total > limit:
                raise ValueError('The unpacked package is larger than the download limit')
            target = dest.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(member) as source, open(target, 'wb') as out:
                out.write(source.read(member.file_size + 1)[:member.file_size])


def find_root(folder):
    """The one folder (at most three levels down) that holds MANIFEST.sha256."""
    folder = Path(folder)
    found = [p.parent for depth in ('', '*/', '*/*/', '*/*/*/') for p in folder.glob(depth + MANIFEST)]
    if len(found) != 1:
        raise ValueError('The download holds no single package (MANIFEST.sha256 not found once)')
    return found[0]


def read_manifest(root):
    """{relative path: sha256} from root/MANIFEST.sha256; {} when the folder has none."""
    path = Path(root) / MANIFEST
    if not path.is_file():
        return {}
    listed = {}
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError(f'{MANIFEST} line {number} is not "<sha256>  <path>"')
        name = str(safe_name(match.group(2)))
        if name in listed or name == MANIFEST:
            raise ValueError(f'{MANIFEST} lists {name} twice or lists itself')
        listed[name] = match.group(1)
    return listed


def verify(root):
    """The manifest of the package at `root`, after checking that every listed file is there with its checksum."""
    root = Path(root)
    listed = read_manifest(root)
    if not listed:
        raise ValueError(f'The package has no {MANIFEST}')
    bad = changed(root, listed)
    if bad:
        raise ValueError(f'{len(bad)} file(s) do not match the package checksums, for example: {", ".join(bad[:5])}')
    return listed


def changed(root, listed):
    """The listed files that are missing in `root` or differ from their checksum."""
    root = Path(root)
    return sorted(name for name, digest in listed.items()
                  if not (root / name).is_file() or sha256_file(root / name) != digest)


class Staged:
    """A verified package waiting in the work folder: its root, listed files, version and source ref. `files` is every
    file it installs with its SHA-256 (the listed ones, plus MANIFEST.sha256 itself when it has one)."""
    def __init__(self, root, listed, version, ref='', files=None):
        self.root, self.listed, self.version, self.ref = Path(root), listed, version, ref
        self.included = False  # a Git checkout that already holds this commit
        self.files = dict(files if files is not None else listed)
        if files is None and (self.root / MANIFEST).is_file():
            self.files[MANIFEST] = sha256_file(self.root / MANIFEST)


def _announced(root, target):
    found = versions.read(root)
    if found['version'] != target['version']['version']:
        raise ValueError(f"The download holds {found['version']}, not the announced {target['version']['version']}")
    return found


def stage_checked(root, target, ref=''):
    """Verify the unpacked package at `root` against its MANIFEST.sha256 and check it holds the version GitHub announced."""
    listed = verify(root)
    return Staged(root, listed, _announced(root, target), ref or target.get('ref', ''))


def blob_sha(path):
    """The Git object id of a file's contents (what GitHub's tree lists for it)."""
    return blob_of(Path(path).read_bytes())


def blob_of(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def every_file(root):
    """{relative path: sha256} for every file under `root`."""
    root = Path(root)
    return {path.relative_to(root).as_posix(): sha256_file(path) for path in sorted(root.rglob('*')) if path.is_file()}


def tree_root(unpacked, package_dir):
    """The package folder inside a GitHub source archive: its one top folder, then package_dir."""
    tops = [p for p in Path(unpacked).iterdir()]
    if len(tops) != 1 or not tops[0].is_dir():
        raise ValueError('The source archive from GitHub does not hold one top folder')
    root = tops[0].joinpath(*[part for part in package_dir.strip('/').split('/') if part])
    if not root.is_dir():
        raise ValueError(f'The source archive has no folder {package_dir}')
    return root


def stage_tree(root, target, blobs):
    """Verify a source archive against the commit's Git tree from GitHub (`blobs`: {path: object id}): every file is there
    with its exact contents and nothing else is. A pushed commit's MANIFEST.sha256 may be older than its files, so it is
    not used here; the tree is the commit itself."""
    found = {path.relative_to(root).as_posix(): path for path in Path(root).rglob('*') if path.is_file()}
    missing = sorted(set(blobs) - set(found))
    extra = sorted(set(found) - set(blobs))
    wrong = sorted(n for n in set(blobs) & set(found) if blob_sha(found[n]) != blobs[n])
    if missing or extra or wrong:
        sample = (missing or extra or wrong)[:5]
        raise ValueError(f'The download does not match commit {target.get("commit", "")[:12]} on GitHub '
                         f'({len(missing)} missing, {len(extra)} extra, {len(wrong)} different), for example: {", ".join(sample)}')
    for name in found:
        safe_name(name)
    files = every_file(root)
    return Staged(root, files, _announced(root, target), target.get('commit') or target.get('ref', ''), files)


def stage_plain(root, target, ref):
    """A package taken from a Git commit this folder fetched itself (Git checks every object): all its files, and its version."""
    files = every_file(root)
    return Staged(root, files, _announced(root, target), ref, files)
