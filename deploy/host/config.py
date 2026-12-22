"""Load host config: config.default.json merged with your own settings file: the path given with --config, else config.json beside this file
(the only place before hub 1.232.0), else ~/.ai-hub/config.json, beside the data, which stays when the source folder is replaced.
Input: optional path. Output: a dict with every key filled in, paths expanded and the origin resolved."""
import contextlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]  # the hub's source folder (server.py lives there)
BESIDE_DATA = '~/.ai-hub/config.json'
COPIED = '_copied_from'   # in a copy keep_copy made: the settings file it was made from


def place(path=None):
    """The settings file in force (it need not exist)."""
    if path:
        return Path(path)
    return HERE / 'config.json' if (HERE / 'config.json').exists() else Path(BESIDE_DATA).expanduser()


def keep_copy(cfg, path=None):
    """Settings in the source folder are lost when that folder is replaced: keep a copy beside the data and return what to say about it, once.
    The file in the source folder stays the one in force while it is there. A settings file of another hub is never written over."""
    own = place(path)
    if path or own.parent != HERE:
        return ''
    beside = Path(BESIDE_DATA).expanduser()
    default = cfg['data_dir'] == beside.parent / 'data'
    if not default:   # a second hub on this computer: its copy must not become the settings of the first
        beside = cfg['data_dir'].parent / 'ai-hub-config.json'
    with contextlib.suppress(OSError, ValueError):
        wanted = {COPIED: str(own), **json.loads(own.read_text(encoding='utf-8'))}
        there = json.loads(beside.read_text(encoding='utf-8')) if beside.exists() else None
        if there == wanted or (there is not None and there.get(COPIED) != str(own)):
            return ''
        beside.parent.mkdir(parents=True, exist_ok=True)
        temp = beside.with_name(beside.name + '.new')
        temp.write_text(json.dumps(wanted, indent=2) + '\n', encoding='utf-8')
        os.replace(temp, beside)
        return (f'Your settings ({own}) are in the hub\'s source folder. A copy is kept in {beside}'
                + (', which is read when that folder is replaced.' if default else f': after replacing that folder, start with --config {beside}'))
    return ''


def load(path=None):
    cfg = json.loads((HERE / 'config.default.json').read_text(encoding='utf-8'))
    extra = place(path)
    if extra.exists():
        cfg.update(json.loads(extra.read_text(encoding='utf-8')))
    cfg = {k: v for k, v in cfg.items() if not k.startswith('_')}
    cfg['port'] = int(cfg['port'])
    cfg['data_dir'] = Path(cfg['data_dir']).expanduser()
    cfg['secrets_dir'] = Path(cfg['secrets_dir']).expanduser()
    if isinstance(cfg['extra_hosts'], str):
        cfg['extra_hosts'] = [cfg['extra_hosts']] if cfg['extra_hosts'].strip() else []
    cfg['origin'] = (cfg['origin'] or f"http://localhost:{cfg['port']}").rstrip('/')
    return cfg
