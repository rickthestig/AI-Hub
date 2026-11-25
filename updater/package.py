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
    """A verified package waiting in the work folder: its root, listed files, version and source ref."""
    def __init__(self, root, listed, version, ref=''):
        self.root, self.listed, self.version, self.ref = Path(root), listed, version, ref


def stage_checked(root, target, ref=''):
    """Verify the unpacked package at `root` and check it holds the version GitHub announced."""
    listed = verify(root)
    found = versions.read(root)
    if found['version'] != target['version']['version']:
        raise ValueError(f"The download holds {found['version']}, not the announced {target['version']['version']}")
    return Staged(root, listed, found, ref or target.get('ref', ''))
