#!/usr/bin/env python3
"""Gets the desktop app ready to build (the Desktop apps workflow runs it; it works the same on a person's own computer):

- gives the app the hub's version (server.py's VERSION line) in tauri.conf.json, Cargo.toml and package.json;
- with AIHUB_UPDATER_PUBKEY set (the public half of the release's updater key, made once with `npx tauri signer generate`), turns on
  updates: the app then checks <releases>/latest/download/latest.json, and only installs what that key signed. AIHUB_REPO names the GitHub
  repository (owner/name) whose releases carry the apps. Without the key the app is built without the updater.

    python3 desktop/scripts/prepare.py        (prints updater=true or updater=false)"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / 'desktop'
CONF = APP / 'src-tauri/tauri.conf.json'
CARGO = APP / 'src-tauri/Cargo.toml'
PACKAGE = APP / 'package.json'
REPO_RE = re.compile(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}')


def hub_version():
    found = re.search(r"^VERSION='(\d+\.\d+\.\d+)'", (ROOT / 'server.py').read_text(encoding='utf-8'), re.M)
    if not found:
        raise SystemExit("server.py has no VERSION='X.Y.Z' line")
    return found.group(1)


def main():
    version = hub_version()
    conf = json.loads(CONF.read_text(encoding='utf-8'))
    conf['version'] = version
    key = os.environ.get('AIHUB_UPDATER_PUBKEY', '').strip()
    repo = os.environ.get('AIHUB_REPO', '').strip()
    updater = bool(key and REPO_RE.fullmatch(repo))
    if key and not updater:
        raise SystemExit('AIHUB_UPDATER_PUBKEY is set but AIHUB_REPO is not owner/name')
    if updater:
        conf.setdefault('plugins', {})['updater'] = {
            'pubkey': key,
            'endpoints': [f'https://github.com/{repo}/releases/latest/download/latest.json'],
            'windows': {'installMode': 'passive'},
        }
        conf['bundle']['createUpdaterArtifacts'] = True
    else:
        conf.get('plugins', {}).pop('updater', None)
        conf['bundle']['createUpdaterArtifacts'] = False
    CONF.write_text(json.dumps(conf, indent=2) + '\n', encoding='utf-8')
    cargo = CARGO.read_text(encoding='utf-8')
    cargo, n = re.subn(r'(?m)^version = "[^"]*"', f'version = "{version}"', cargo, count=1)
    if n != 1:
        raise SystemExit('Cargo.toml has no version line')
    CARGO.write_text(cargo, encoding='utf-8')
    package = json.loads(PACKAGE.read_text(encoding='utf-8'))
    package['version'] = version
    PACKAGE.write_text(json.dumps(package, indent=2) + '\n', encoding='utf-8')
    print(f'version={version}')
    print(f'updater={"true" if updater else "false"}')
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a', encoding='utf-8') as f:
            f.write(f'version={version}\nupdater={"true" if updater else "false"}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
