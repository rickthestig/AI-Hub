"""Updater settings: updater/config.default.json, overlaid by an optional update.json in the install folder.

update.json holds only the keys you change, for example {"source": "branch", "branch": "main"} or {"keep_snapshots": 5};
`python update.py configure` writes it for you. Where updates come from (repo, source, branch, package_dir) is set only
here, on the computer that runs the hub, never from the portal.
"""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

KINDS = {   # what `configure --kind` and setup.py write: how this folder runs the hub
    'package': dict(kind='docker', compose=['docker', 'compose'], health_service='hub'),
    'domain': dict(kind='docker', compose=['docker', 'compose', '-f', 'compose.standalone.yaml'], health_service='ai-hub'),
    'host': dict(kind='host'),
}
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


def for_kind(root, name):
    """The settings for an install of that kind in `root`. layout: "source" for the hub's source (a clone or GitHub's source ZIP, which can build
    the package), whose updates are the source again, and "package" for a downloaded package."""
    source = (Path(root) / 'release' / 'build_package.py').is_file()
    return dict(KINDS[name], layout='source' if source else 'package')


def validate(cfg):
    """Refuse settings that could point the updater somewhere unexpected."""
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', str(cfg['repo'])):
        raise ValueError('repo must look like owner/name')
    if cfg['kind'] not in ('docker', 'host'):
        raise ValueError('kind must be docker or host')
    if cfg['layout'] not in ('package', 'source'):
        raise ValueError('layout must be package or source')
    if not isinstance(cfg['host_config'], str):
        raise ValueError('host_config must be the path of a settings file')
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
    for key in ('backup_volumes', 'auto_install', 'hub_bridge', 'hub_installs'):
        if not isinstance(cfg[key], bool):
            raise ValueError(f'{key} must be true or false')
    if cfg['conflicts'] not in ('stop', 'keep_mine', 'take_theirs'):
        raise ValueError('conflicts must be stop, keep_mine or take_theirs')
    if not isinstance(cfg['check_hours'], (int, float)) or isinstance(cfg['check_hours'], bool) or not 0 <= cfg['check_hours'] <= 24 * 30:
        raise ValueError('check_hours must be a number of hours from 0 (never by itself) to 720')


def save(root, changes, path=None):
    """Write `changes` into update.json (keeping its other keys) after checking the result; returns the new settings."""
    own_file = Path(path) if path else Path(root) / 'update.json'
    own = json.loads(own_file.read_text(encoding='utf-8')) if own_file.is_file() else {}
    if not isinstance(own, dict):
        raise ValueError(f'{own_file.name} must hold a JSON object')
    own.update(changes)
    cfg = json.loads(DEFAULTS.read_text(encoding='utf-8'))
    unknown = sorted(set(own) - set(cfg))
    if unknown:
        raise ValueError(f'Unknown settings: {", ".join(unknown)}')
    cfg.update(own)
    validate(cfg)
    temp = own_file.with_name(own_file.name + '.tmp')
    temp.write_text(json.dumps(own, indent=2) + '\n', encoding='utf-8')
    temp.replace(own_file)
    return cfg
