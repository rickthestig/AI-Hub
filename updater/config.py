"""Updater settings: updater/config.default.json, overlaid by an optional update.json in the install folder.

update.json holds only the keys you change, for example {"source": "branch"} or {"keep_snapshots": 5}.
"""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

DEFAULTS = Path(__file__).with_name('config.default.json')
LOOPBACK = ('localhost', '127.0.0.1', '::1')


def load(root, path=None):
    """The settings for the install folder `root`; `path` names another settings file instead of update.json."""
    cfg = json.loads(DEFAULTS.read_text(encoding='utf-8'))
    own_file = Path(path) if path else Path(root) / 'update.json'
    if path and not own_file.is_file():
        raise ValueError(f'Settings file not found: {own_file}')
    if own_file.is_file():
        own = json.loads(own_file.read_text(encoding='utf-8'))
        if not isinstance(own, dict):
            raise ValueError(f'{own_file.name} must hold a JSON object')
        unknown = sorted(set(own) - set(cfg))
        if unknown:
            raise ValueError(f'Unknown settings in {own_file.name}: {", ".join(unknown)}')
        cfg.update(own)
    validate(cfg)
    return cfg


def validate(cfg):
    """Refuse settings that could point the updater somewhere unexpected."""
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', str(cfg['repo'])):
        raise ValueError('repo must look like owner/name')
    if cfg['source'] not in ('auto', 'release', 'branch'):
        raise ValueError('source must be auto, release or branch')
    for key in ('branch', 'package_dir'):
        value = str(cfg[key])
        if value and (not re.fullmatch(r'[A-Za-z0-9._/-]+', value) or '..' in value or value.startswith('/')):
            raise ValueError(f'{key} has characters the updater does not accept')
    if not re.fullmatch(r'[A-Za-z0-9._-]+\.zip', str(cfg['asset'])):
        raise ValueError('asset must be a plain .zip file name')
    api = urlsplit(str(cfg['api']))
    if not (api.scheme == 'https' or (api.scheme == 'http' and api.hostname in LOOPBACK)) or not api.hostname:
        raise ValueError('api must be an https address')
    for key in ('max_download_mb', 'keep_snapshots', 'health_timeout_seconds'):
        if not isinstance(cfg[key], int) or cfg[key] < 1:
            raise ValueError(f'{key} must be a whole number above zero')
    for key in ('compose', 'docker', 'git'):
        if not isinstance(cfg[key], list) or not cfg[key] or not all(isinstance(x, str) and x for x in cfg[key]):
            raise ValueError(f'{key} must be a list of command words')
    if not isinstance(cfg['backup_volumes'], bool):
        raise ValueError('backup_volumes must be true or false')
