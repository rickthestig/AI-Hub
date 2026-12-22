"""Write down what setup just made, so `python update.py` later updates that: how this folder runs the hub (update.json) and, for the hub's
source from GitHub's ZIP in a folder never used before (`fresh`), the files as they were downloaded (backups/updates/), which tells your own changes from the update's.
Input: a shell.Shell and the kind (updater/config.py KINDS). A folder that cannot be written to is only told about: the hub runs without this."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def used(root):
    """Whether this folder was set up or run before. Ask before setup writes anything: what is in a used folder may be your own changes and
    data, so it must never be written down as the hub's files as they were downloaded."""
    return any((Path(root) / name).exists() for name in ('.env', '.venv', 'update.json', 'data', 'hub-data', 'secrets', 'backups'))


def remember(sh, kind, fresh=True):
    if sh.dry:
        print(f'[dry run] would write {sh.root / "update.json"} for updates of this install ({kind})')
        return
    sys.path.insert(0, str(REPO))
    try:
        from updater import config, install_state, versions
        config.save(sh.root, config.for_kind(sh.root, kind))
        if config.for_kind(sh.root, kind)['layout'] == 'source' and fresh:
            install_state.begin(sh.root, versions.read(sh.root))
        print('Updates later:  python update.py check   and   python update.py apply   (UPDATING.md)')
    except (ImportError, OSError, ValueError) as error:
        print(f'Note: how to update this install was not written down ({error}). Later, run: python update.py configure --kind {kind}')
    finally:
        sys.path.remove(str(REPO))
