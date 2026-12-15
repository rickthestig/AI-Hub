#!/usr/bin/env python3
"""Gathers what a desktop build made into one folder with plain names, and later joins the three systems' parts into the release's files.

    python3 desktop/scripts/collect.py build <system> <version> <out folder> [<repo> <tag>]
        system: windows, macos or linux. Copies the installer(s) from desktop/src-tauri/target/**/bundle/ as
        AI-Hub-<version>-windows-x64-setup.exe, AI-Hub-<version>-macos-universal.dmg, AI-Hub-<version>-linux-x64.deb and
        AI-Hub-<version>-linux-x64.AppImage. With an updater build, also the signed update files and updater-<system>.json, the part of
        latest.json that names where the release will hold them (https://github.com/<repo>/releases/download/<tag>/...).

    python3 desktop/scripts/collect.py release <version> <folder>
        Joins the updater-*.json parts into latest.json (when there are any) and writes SHA256SUMS-desktop.txt for every file."""
import glob
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / 'desktop/src-tauri/target'
WANT = {   # system: [(pattern under target/, plain name, updater platforms this file serves)]
    'windows': [('**/bundle/nsis/*-setup.exe', '{v}-windows-x64-setup.exe', ['windows-x86_64'])],
    'macos': [('**/bundle/dmg/*.dmg', '{v}-macos-universal.dmg', []),
              ('**/bundle/macos/*.app.tar.gz', '{v}-macos-universal.app.tar.gz', ['darwin-aarch64', 'darwin-x86_64'])],
    'linux': [('**/bundle/deb/*.deb', '{v}-linux-x64.deb', []),
              ('**/bundle/appimage/*.AppImage', '{v}-linux-x64.AppImage', ['linux-x86_64'])],
}


def newest(pattern):
    found = [Path(p) for p in glob.glob(str(TARGET / pattern), recursive=True)]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def build(system, version, out, repo='', tag=''):
    out.mkdir(parents=True, exist_ok=True)
    parts = {}
    for pattern, name, platforms in WANT[system]:
        src = newest(pattern)
        if src is None:
            if platforms:   # an update file appears only in updater builds; the installers always
                continue
            raise SystemExit(f'No {pattern} under {TARGET}')
        dest = out / ('AI-Hub-' + name.format(v=version))
        shutil.copyfile(src, dest)
        print(f'{src.name} -> {dest.name}')
        sig = Path(str(src) + '.sig')
        if platforms and sig.is_file() and repo and tag:
            shutil.copyfile(sig, Path(str(dest) + '.sig'))
            url = f'https://github.com/{repo}/releases/download/{tag}/{dest.name}'
            for p in platforms:
                parts[p] = {'signature': sig.read_text(encoding='utf-8').strip(), 'url': url}
    if parts:
        (out / f'updater-{system}.json').write_text(json.dumps(parts, indent=2) + '\n', encoding='utf-8')
    return 0


def release(version, folder):
    platforms = {}
    for part in sorted(folder.glob('updater-*.json')):
        platforms.update(json.loads(part.read_text(encoding='utf-8')))
        part.unlink()
    if platforms:
        latest = {'version': version, 'notes': f'AI Hub {version}', 'pub_date': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                  'platforms': platforms}
        (folder / 'latest.json').write_text(json.dumps(latest, indent=2) + '\n', encoding='utf-8')
    lines = []
    for f in sorted(p for p in folder.iterdir() if p.is_file() and p.name != 'SHA256SUMS-desktop.txt'):
        lines.append(f'{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}')
    (folder / 'SHA256SUMS-desktop.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    return 0


def main(argv):
    if len(argv) >= 5 and argv[1] == 'build' and argv[2] in WANT:
        return build(argv[2], argv[3], Path(argv[4]), *(argv[5:7]))
    if len(argv) == 4 and argv[1] == 'release':
        return release(argv[2], Path(argv[3]))
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
