"""Find the newest package published on GitHub: the latest release (its ZIP asset and checksum when attached,
otherwise the release's source archive), or with no release the head of the default branch."""
import re
from urllib.parse import quote

from . import versions, web

TAG = re.compile(r'[A-Za-z0-9._/-]{1,100}')


def latest(client, cfg):
    """A target: {'kind', 'ref', 'name', 'version', 'zip', 'accept', 'checksum'} for the newest published package."""
    repo = cfg['repo']
    if cfg['source'] in ('auto', 'release'):
        release = client.json(f'/repos/{repo}/releases/latest')
        if release:
            return _from_release(client, cfg, release)
        if cfg['source'] == 'release':
            raise ValueError(f'{repo} has no published release on GitHub')
    return _from_branch(client, cfg)


def _from_release(client, cfg, release):
    tag = str(release.get('tag_name') or '')
    if not TAG.fullmatch(tag) or '..' in tag:
        raise ValueError('The latest release has a tag the updater does not accept')
    found = _version_at(client, cfg, tag)
    if not found['version']:
        found = {'version': tag, 'revision': None}
        versions.parse(tag)
    assets = {str(a.get('name')): a for a in release.get('assets') or [] if isinstance(a, dict)}
    package, checksum = assets.get(cfg['asset']), assets.get(cfg['asset'] + '.sha256')
    target = dict(kind='release', ref=tag, name=str(release.get('name') or tag), version=found, checksum=None)
    if package:
        target.update(zip=package['url'], accept=web.BYTES, checksum=checksum['url'] if checksum else None)
    else:
        target.update(zip=f"{client.api}/repos/{cfg['repo']}/zipball/{quote(tag)}", accept=web.JSON)
    return target


def _from_branch(client, cfg):
    repo = cfg['repo']
    branch = cfg['branch']
    if not branch:
        info = client.json(f'/repos/{repo}')
        if not info:
            raise ValueError(f'GitHub has no repository {repo} (or it is private: set a token)')
        branch = str(info.get('default_branch') or 'main')
    commit = client.json(f'/repos/{repo}/commits/{quote(branch)}')
    sha = str((commit or {}).get('sha') or '')
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError(f'Branch {branch} was not found in {repo}')
    found = _version_at(client, cfg, sha)
    if not found['version']:
        raise ValueError(f'The head of {branch} holds no hub package (no server.py VERSION line)')
    return dict(kind='branch', ref=sha, name=f'{branch} at {sha[:12]}', version=found, checksum=None,
                branch=branch, zip=f'{client.api}/repos/{repo}/zipball/{sha}', accept=web.JSON)


def _version_at(client, cfg, ref):
    """The package version stored at `ref`, read from server.py and SOURCE.json without downloading the package."""
    base = cfg['package_dir'].strip('/')
    prefix = base + '/' if base else ''

    def file(name):
        return client.text(f"/repos/{cfg['repo']}/contents/{quote(prefix + name)}?ref={quote(ref)}") or ''

    return versions.describe(file('server.py'), file('SOURCE.json'))


def checksum_of(client, url):
    """The SHA-256 written in a published .sha256 file (the first 64 hex digits)."""
    text = client.text(url, web.BYTES, 4096) or ''
    found = re.match(r'\s*([0-9a-fA-F]{64})\b', text)
    if not found:
        raise ValueError('The published checksum file holds no SHA-256')
    return found.group(1).lower()
