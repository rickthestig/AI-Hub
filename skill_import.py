"""Import skills from a public git host into the skill store (web admin only).

The hub never runs git and never fetches an arbitrary URL. It accepts a repository on an allowed host, downloads that
host's source tarball over HTTPS (redirects stay on allowed hosts), reads it in memory (nothing is extracted to disk,
links and special files are ignored) and publishes every directory that holds a SKILL.md.
"""
import io, os, re, tarfile, urllib.error, urllib.parse, urllib.request
import store

MAX_ARCHIVE = 25 * 1024 * 1024      # compressed bytes downloaded
MAX_UNPACKED = 120 * 1024 * 1024    # decompressed bytes read while scanning the archive
MAX_MEMBERS = 30000
MAX_SKILLS = 100
TIMEOUT = 30
FETCH_HOSTS = {'github.com', 'codeload.github.com', 'gitlab.com'}   # where bytes may come from, including redirects
REPO_HOSTS = {'github.com', 'gitlab.com'}                           # hosts a user may name
SEG_RE = re.compile(r'[A-Za-z0-9_.-]{1,100}')
REF_RE = re.compile(r'[A-Za-z0-9_./-]{1,200}')
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.github'}


def parse_repo(url, ref='', subpath=''):
    """Return (host, repo_path, ref, subpath) from a repository URL. Understands /tree/<ref>/<subpath> links."""
    if not isinstance(url, str) or len(url) > 300: raise ValueError('Enter a repository URL')
    p = urllib.parse.urlparse(url.strip())
    if p.scheme != 'https' or p.hostname not in REPO_HOSTS or p.username or p.password or p.port or p.query or p.fragment:
        raise ValueError('Only https://github.com/... and https://gitlab.com/... repository URLs are supported')
    parts = [x for x in p.path.split('/') if x]
    if p.hostname == 'github.com':
        if len(parts) < 2: raise ValueError('URL must look like https://github.com/owner/repo')
        repo_parts, rest = parts[:2], parts[2:]
        if rest and rest[0] in ('tree', 'blob'): rest = rest[1:]
        elif rest: raise ValueError('Unsupported GitHub URL; use the repository or a /tree/<branch>/<folder> link')
    else:
        if '-' in parts:
            i = parts.index('-'); repo_parts, rest = parts[:i], parts[i + 1:]
            if rest and rest[0] in ('tree', 'blob'): rest = rest[1:]
            elif rest: raise ValueError('Unsupported GitLab URL; use the repository or a /-/tree/<branch>/<folder> link')
        else: repo_parts, rest = parts, []
        if len(repo_parts) < 2: raise ValueError('URL must look like https://gitlab.com/group/repo')
    if repo_parts[-1].endswith('.git'): repo_parts[-1] = repo_parts[-1][:-4]
    if len(repo_parts) > 6 or not all(SEG_RE.fullmatch(x) and x not in ('.', '..') for x in repo_parts): raise ValueError('Invalid repository path')
    if rest and not ref: ref, rest = rest[0], rest[1:]
    if rest and not subpath: subpath = '/'.join(rest)
    ref = (ref or '').strip(); subpath = (subpath or '').strip().strip('/')
    if ref and (not REF_RE.fullmatch(ref) or '..' in ref or ref.startswith(('-', '/')) or ref.endswith('/')): raise ValueError('Invalid branch, tag or commit')
    if subpath and (len(subpath) > 300 or any(x in ('', '.', '..') for x in subpath.split('/')) or '\\' in subpath or '\x00' in subpath): raise ValueError('Invalid folder')
    return p.hostname, '/'.join(repo_parts), ref, subpath


def archive_url(host, repo, ref):
    q = urllib.parse.quote(ref or 'HEAD', safe='/')
    if host == 'github.com':
        owner, name = repo.split('/')
        return f'https://codeload.github.com/{owner}/{name}/tar.gz/{q}'
    return f'https://gitlab.com/{repo}/-/archive/{q}/{repo.split("/")[-1]}.tar.gz'


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlparse(newurl)
        if u.scheme != 'https' or u.hostname not in FETCH_HOSTS or u.port not in (None, 443): raise urllib.error.URLError('Redirected outside the allowed git hosts')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(url):
    """Download an archive from an allowed host. Tests replace this function."""
    req = urllib.request.Request(url, headers={'User-Agent': 'ai-workspace-skill-import', 'Accept': 'application/gzip, application/octet-stream'})
    try:
        with urllib.request.build_opener(_Redirect).open(req, timeout=TIMEOUT) as r:
            if urllib.parse.urlparse(r.geturl()).hostname not in FETCH_HOSTS: raise ValueError('Download left the allowed git hosts')
            buf = bytearray()
            while True:
                chunk = r.read(1 << 20)
                if not chunk: break
                buf += chunk
                if len(buf) > MAX_ARCHIVE: raise ValueError(f'Repository archive is larger than {MAX_ARCHIVE >> 20} MiB')
            return bytes(buf)
    except urllib.error.HTTPError as e:
        raise ValueError({404: 'Repository, branch or tag not found (private repositories are not supported)'}.get(e.code, f'The git host answered HTTP {e.code}')) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ValueError(f'Could not reach the git host: {getattr(e, "reason", e)}') from None


class _Limited(io.RawIOBase):
    """Stops a decompression bomb: gzip output beyond MAX_UNPACKED aborts the scan."""
    def __init__(self, raw): self.raw, self.total = raw, 0
    def readable(self): return True
    def readinto(self, b):
        n = self.raw.readinto(b); self.total += n
        if self.total > MAX_UNPACKED: raise ValueError(f'Repository expands to more than {MAX_UNPACKED >> 20} MiB')
        return n


def _read_text_files(data, subpath):
    """{path-inside-repo: text} for every plain text file under subpath, plus a list of skipped paths and the commit id if the archive carries one."""
    import gzip
    files, skipped, count = {}, [], 0
    try:
        gz = gzip.GzipFile(fileobj=io.BytesIO(data))
        tar = tarfile.open(fileobj=io.BufferedReader(_Limited(gz)), mode='r|')
        for m in tar:
            count += 1
            if count > MAX_MEMBERS: raise ValueError('Repository has too many files')
            if not m.isfile(): continue
            parts = m.name.split('/')[1:]       # drop the archive's top-level folder
            if not parts or any(x in ('', '.', '..') for x in parts) or m.name.startswith('/'): continue
            path = '/'.join(parts)
            if subpath and not (path == subpath or path.startswith(subpath + '/')): continue
            if any(x in SKIP_DIRS for x in parts[:-1]): continue
            if m.size > store.MAX_SKILL_FILE: skipped.append(path + ' (too large)'); continue
            raw = tar.extractfile(m).read()
            try: text = raw.decode('utf-8')
            except UnicodeDecodeError: skipped.append(path + ' (not text)'); continue
            if '\x00' in text: skipped.append(path + ' (not text)'); continue
            files[path] = text
        commit = (tar.pax_headers or {}).get('comment', '')
    except (tarfile.TarError, EOFError, OSError, gzip.BadGzipFile) as e:
        raise ValueError(f'Could not read the repository archive: {e}') from None
    return files, skipped, commit if re.fullmatch(r'[0-9a-f]{40}', commit or '') else ''


def find_skills(files, subpath=''):
    """Group files by the nearest folder that holds a SKILL.md. Returns {folder: {relative path: text}}."""
    roots = sorted({p.rsplit('/', 1)[0] if '/' in p else '' for p in files if p.rsplit('/', 1)[-1] == 'SKILL.md'}, key=lambda r: -len(r))
    out = {r: {} for r in roots}
    for path, text in files.items():
        for r in roots:                         # longest folder first, so nested skills keep their own files
            if r == '' or path.startswith(r + '/'):
                rel = path[len(r) + 1:] if r else path
                out[r][rel] = text
                break
    return out


def skill_import_git(url: str, ref: str = '', subpath: str = '', names: list | None = None, dry_run: bool = False):
    """Admin: import every skill (folder with a SKILL.md) from a public GitHub/GitLab repository. dry_run lists what would be imported; names limits the import to those skills."""
    host, repo, ref, subpath = parse_repo(url, ref, subpath)
    if names is not None and (not isinstance(names, list) or not all(isinstance(n, str) for n in names)): raise ValueError('names must be a list of skill names')
    data = _fetch(archive_url(host, repo, ref))
    files, skipped, commit = _read_text_files(data, subpath)
    groups = find_skills(files, subpath)
    if not groups: raise ValueError('No SKILL.md found' + (f' under {subpath}' if subpath else '') + ' in that repository')
    if len(groups) > MAX_SKILLS: raise ValueError(f'Found {len(groups)} skills; import is limited to {MAX_SKILLS} at a time. Point at a sub-folder.')
    source = f'{host}/{repo}' + (f'@{ref}' if ref else '') + (f' {commit[:10]}' if commit else '')
    results, seen = [], set()
    with store.connect() as c: existing = {r['name']: r['latest'] for r in c.execute('SELECT name,latest FROM skills')}
    for folder in sorted(groups):
        skill = groups[folder]
        item = {'folder': folder or '.', 'files': len(skill)}
        try:
            name, description = store._frontmatter(skill['SKILL.md'])
            store._skill_name(name); store._skill_files(skill)
            if name in seen: raise ValueError(f'Duplicate skill name {name} in this repository')
            seen.add(name); item.update(name=name, description=description, exists=name in existing)
            if names is not None and name not in names: item['status'] = 'not selected'
            elif dry_run: item['status'] = 'ready'
            else:
                r = store.skill_publish(name, skill, f'Imported from {source}'[:2000], 'web')
                item.update(status='unchanged' if r.get('unchanged') else ('updated' if r['version'] > 1 else 'added'), version=r['version'])
        except ValueError as e:
            item.update(status='error', error=str(e))
        results.append(item)
    return {'source': source, 'skills': results, 'skipped': skipped[:50], 'dry_run': dry_run}


def skill_add(files: dict, changelog: str = '', name: str = ''):
    """Admin: add or update one skill from files the browser sends (a folder, several files or a pasted SKILL.md). The name comes from SKILL.md unless given."""
    store._skill_files(files)
    fm_name, _ = store._frontmatter(files['SKILL.md'])
    return store.skill_publish(name or fm_name, files, (changelog or 'Added from the web UI')[:2000], 'web')
