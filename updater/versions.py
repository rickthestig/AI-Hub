"""Which version an install folder or a published snapshot holds, and which of two is newer.

A package's version is the server's VERSION line in server.py (what /healthz?full=1 reports once it runs),
then the hub revision it was built from (source_revision in SOURCE.json) to tell two builds of one version apart.
"""
import json
import re
from pathlib import Path

VERSION_LINE = re.compile(r"^VERSION='([^']+)'", re.M)


def parse(text):
    """'1.16.4' -> (1, 16, 4); 'v1.8' -> (1, 8, 0). Raises ValueError when there is no number."""
    numbers = re.findall(r'\d+', str(text))[:3]
    if not numbers:
        raise ValueError(f'No version number in {text!r}')
    return tuple(int(x) for x in numbers) + (0,) * (3 - len(numbers))


def describe(server_py, source_json):
    """{'version': '1.16.4', 'revision': 81} from the text of server.py and SOURCE.json; either text may be empty."""
    found = VERSION_LINE.search(server_py or '')
    try:
        info = json.loads(source_json) if source_json else {}
    except ValueError:
        info = {}
    info = info if isinstance(info, dict) else {}
    version = found.group(1) if found else str(info.get('version') or '')
    revision = info.get('source_revision')
    return {'version': version, 'revision': revision if isinstance(revision, int) else None}


def read(folder):
    """The version of the package in `folder`. Raises ValueError when it holds no hub package."""
    folder = Path(folder)

    def text(name):
        path = folder / name
        return path.read_text(encoding='utf-8') if path.is_file() else ''

    found = describe(text('server.py'), text('SOURCE.json'))
    if not found['version']:
        raise ValueError(f'{folder} holds no AI Workspace Hub package (server.py has no VERSION line)')
    parse(found['version'])
    return found


def key(found):
    return parse(found['version']), found['revision'] if found['revision'] is not None else -1


def newer(candidate, installed):
    """True when `candidate` is a later build than `installed`."""
    return key(candidate) > key(installed)


def label(found):
    revision = found.get('revision')
    return found['version'] + (f' (hub revision {revision})' if revision is not None else '')
