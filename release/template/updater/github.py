"""Find the newest package published on GitHub: the latest release (its ZIP asset and checksum when attached,
otherwise the release's source archive, always for "layout": "source"), or the newest commit pushed to a branch (source "branch", or "auto" with no
release). A source archive is checked against the commit's Git tree; a release asset against its MANIFEST.sha256."""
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
    if cfg['layout'] == 'source':   # a folder that holds the hub's source gets the source of that release, never the package, whose files differ
        package = None
    target = dict(kind='release', ref=tag, name=str(release.get('name') or tag), version=found, checksum=None,
                  commit=commit_of(client, cfg, tag, required=not package))
    if package:
        target.update(zip=package['url'], accept=web.BYTES, checksum=checksum['url'] if checksum else None, verify='manifest')
    else:
        target.update(zip=f"{client.api}/repos/{cfg['repo']}/zipball/{target['commit']}", accept=web.JSON, verify='tree')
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
    return dict(kind='branch', ref=sha, commit=sha, name=f'{branch} at {sha[:12]}', version=found, checksum=None,
                branch=branch, zip=f'{client.api}/repos/{repo}/zipball/{sha}', accept=web.JSON, verify='tree')


def release_for(client, cfg, installed):
    """The published release that holds the `installed` version ({'version', 'revision'}), or None."""
    try:
        releases = client.json(f"/repos/{cfg['repo']}/releases?per_page=100") or []
    except ValueError:
        return None
    for release in releases if isinstance(releases, list) else []:
        if not isinstance(release, dict) or release.get('draft'):
            continue
        try:
            if versions.parse(str(release.get('tag_name') or '')) != versions.parse(installed['version']):
                continue
            target = _from_release(client, cfg, release)
        except ValueError:
            continue
        if target['version']['version'] == installed['version'] and target['version'].get('revision') in (None, installed.get('revision')):
            return target
    return None


def commit_of(client, cfg, ref, required=True):
    """The commit a tag or branch names, or '' when GitHub cannot say and it is not `required`."""
    try:
        data = client.json(f"/repos/{cfg['repo']}/commits/{quote(ref)}")
    except ValueError:
        data = None
    sha = str((data or {}).get('sha') or '')
    if re.fullmatch(r'[0-9a-f]{40}', sha):
        return sha
    if required:
        raise ValueError(f"GitHub did not say which commit {ref} is in {cfg['repo']}")
    return ''


def tree(client, cfg, commit):
    """{path inside package_dir: Git object id} for every file of `commit`. Refuses a tree GitHub cut short, and links."""
    data = client.json(f"/repos/{cfg['repo']}/git/trees/{commit}?recursive=1")
    if not isinstance(data, dict) or not isinstance(data.get('tree'), list):
        raise ValueError(f'GitHub did not list the files of commit {commit[:12]}')
    if data.get('truncated'):
        raise ValueError(f'Commit {commit[:12]} has too many files for GitHub to list at once')
    base = cfg['package_dir'].strip('/')
    prefix = base + '/' if base else ''
    blobs = {}
    for entry in data['tree']:
        path, kind = str(entry.get('path') or ''), entry.get('type')
        if not path.startswith(prefix) or kind != 'blob':
            continue
        if str(entry.get('mode')) == '120000':
            raise ValueError(f'The package holds a link: {path}')
        blobs[path[len(prefix):]] = str(entry.get('sha'))
    if not blobs:
        raise ValueError(f'Commit {commit[:12]} has no files in {base or "its top folder"}')
    return blobs


def compare(client, cfg, base, head):
    """How `head` relates to `base` on GitHub: ahead, behind, identical or diverged; '' when GitHub does not know `base`
    (a commit that was rewritten away, or one from another repository)."""
    try:
        data = client.json(f"/repos/{cfg['repo']}/compare/{base}...{head}")
    except ValueError:
        return ''
    status = str((data or {}).get('status') or '')
    return status if status in ('ahead', 'behind', 'identical', 'diverged') else ''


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
