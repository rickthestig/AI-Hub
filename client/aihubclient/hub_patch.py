"""Save a change that an unattended run could not save itself (client aihub-1.34.0).

A board task for a project tells its agent to save with patch_files, and, when it cannot (no AI Hub tools, or the save needs an approval nobody
can give while it runs unattended), to write its whole change as one unified diff to hub-changes.patch in its run folder, with
hub-changes.json beside it ({"base_revision": N, "summary": "..."}). This module splits that diff into one patch_files edit per file and saves
it on the hub with this computer's key, merged onto the latest revision. `aihub.py task save` does the same by hand, for a run that left a
patch under another name.

Only plain text changes are taken: a changed file becomes a diff edit, a new file a content edit and a removed file a delete edit. Renames,
copies, binary changes and paths that leave the project (absolute, drive letters, ..) are refused, and nothing is saved then.
"""
import json
import os
import re
from pathlib import Path, PurePosixPath

PATCH_FILE = 'hub-changes.patch'
NOTE_FILE = 'hub-changes.json'
ASIDE = 'hub-changes.stopped'   # aihub-1.97.0: the start of the name of a change that a stopped run left (set_aside)
MAX_BYTES = 3_500_000  # one save over the hub's API is at most 4 MiB, with room for the rest of the call
MAX_FILES = 500        # the hub's patch_files takes at most 500 edits
HUNK = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')
GIT = re.compile(r'^diff --git a/(\S+) b/(\S+)\s*$')
REFUSED = ('rename from', 'rename to', 'copy from', 'copy to', 'similarity index', 'dissimilarity index', 'Binary files', 'GIT binary patch')


class PatchError(ValueError):
    """The patch cannot be saved as it is; nothing was sent."""


def _lines(text):
    """Each line with its own ending (only \\n splits, so a \\r\\n file keeps its endings and no other character breaks a line)."""
    return re.findall(r'[^\n]*\n|[^\n]+$', text)


def _bare(raw):
    """The path in a ---/+++ line: without a tab and what follows it (a date from diff -u); None for /dev/null."""
    p = raw.rstrip('\r\n').split('\t', 1)[0].rstrip()
    if p.startswith('"'):
        raise PatchError('A path in the patch is quoted (it has unusual characters): save that file another way')
    return None if p == '/dev/null' else p


def _clean(path):
    """A safe path from the project's root folder, with forward slashes."""
    if not path or '\\' in path or re.match(r'^[A-Za-z]:', path):
        raise PatchError(f'Unsafe path in the patch: {path!r}')
    pp = PurePosixPath(path)
    if pp.is_absolute() or any(part in ('..', '') for part in pp.parts) or str(pp) in ('.', ''):
        raise PatchError(f'Unsafe path in the patch: {path!r}')
    return pp.as_posix()


def _paths(old, new, git):
    """(old path, new path) without git's a/ and b/ prefixes; None for a side that is /dev/null."""
    strip = git or ((old is None or old.startswith('a/')) and (new is None or new.startswith('b/')))
    if strip:
        old = old[2:] if old and old.startswith('a/') else old
        new = new[2:] if new and new.startswith('b/') else new
    return (_clean(old) if old else None), (_clean(new) if new else None)


def split(text):
    """The patch_files edits for a unified diff of one or more files (git diff or diff -u output). Raises PatchError when it cannot be saved."""
    if not isinstance(text, str) or not text.strip():
        raise PatchError('The patch is empty')
    lines = _lines(text)
    files, cur, i = [], None, 0

    def start(git=False, git_paths=None):
        f = {'git': git, 'git_paths': git_paths, 'old': '', 'new': '', 'header': False, 'hunks': [], 'new_file': False, 'deleted': False}
        files.append(f)
        return f

    while i < len(lines):
        line = lines[i]
        bare = line.rstrip('\r\n')
        if bare.startswith('diff --git '):
            m = GIT.match(bare)
            cur = start(True, (m.group(1), m.group(2)) if m else None)
            i += 1
            continue
        if bare.startswith('--- ') and i + 1 < len(lines) and lines[i + 1].startswith('+++ '):
            if cur is None or cur['header']:
                cur = start()
            cur['old'], cur['new'], cur['header'] = _bare(bare[4:]), _bare(lines[i + 1][4:]), True
            i += 2
            continue
        if bare.startswith('@@'):
            m = HUNK.match(bare)
            if not m or cur is None or not cur['header']:
                raise PatchError('A hunk (@@ line) comes before its file\'s --- and +++ lines')
            old_left = int(m.group(2)) if m.group(2) is not None else 1
            new_left = int(m.group(4)) if m.group(4) is not None else 1
            hunk = [line]
            i += 1
            while i < len(lines) and (old_left > 0 or new_left > 0 or lines[i].startswith('\\')):
                body = lines[i]
                op = body[0] if body.rstrip('\r\n') else ' '
                if op == '\\':
                    pass
                elif op == ' ':
                    old_left -= 1
                    new_left -= 1
                elif op == '-':
                    old_left -= 1
                elif op == '+':
                    new_left -= 1
                else:
                    break
                hunk.append(body)
                i += 1
            if old_left > 0 or new_left > 0:
                raise PatchError('A hunk in the patch is cut short: its @@ line counts more lines than it has')
            cur['hunks'].append(''.join(hunk))
            continue
        if cur is not None and not cur['header']:
            if bare.startswith(REFUSED):
                raise PatchError('The patch renames, copies or changes a binary file: those cannot be saved this way; send them with the AI Hub '
                                 'tools or from the portal')
            if bare.startswith('new file mode'):
                cur['new_file'] = True
            elif bare.startswith('deleted file mode'):
                cur['deleted'] = True
        i += 1

    edits, seen = [], set()
    for f in files:
        if f['header']:
            old, new = _paths(f['old'], f['new'], f['git'])
        elif f['git'] and f['git_paths'] and (f['new_file'] or f['deleted']):  # an empty file added or removed: git writes no --- and +++
            old, new = _paths(None if f['new_file'] else 'a/' + f['git_paths'][0], None if f['deleted'] else 'b/' + f['git_paths'][1], True)
        else:
            continue  # a mode change alone, or text around the diff
        if old and new and old != new:
            raise PatchError(f'The patch renames {old} to {new}: renames cannot be saved this way')
        path = new or old
        if not path:
            raise PatchError('A file in the patch has no path')
        if path in seen:
            raise PatchError(f'{path} appears twice in the patch: make one diff per file')
        seen.add(path)
        if new is None:
            edits.append({'path': path, 'delete': True})
        elif old is None:
            body = []
            for h in f['hunks']:
                for raw in _lines(h)[1:]:
                    if raw.startswith('+'):
                        body.append(raw[1:])
                    elif raw.startswith('\\') and body:
                        body[-1] = body[-1].rstrip('\r\n')
            edits.append({'path': path, 'content': ''.join(body)})
        elif f['hunks']:
            edits.append({'path': path, 'diff': f'--- a/{path}\n+++ b/{path}\n' + ''.join(f['hunks'])})
    if not edits:
        raise PatchError('The patch changes no files')
    if len(edits) > MAX_FILES:
        raise PatchError(f'The patch changes {len(edits)} files; one save takes at most {MAX_FILES}')
    if len(json.dumps(edits)) > MAX_BYTES:
        raise PatchError('The patch is too big for one save (about 3.5 MB at most): save it in parts')
    return edits


def note(folder):
    """hub-changes.json beside the patch, as {'base_revision': int or None, 'summary': str}; missing or unreadable parts are left out."""
    out = {'base_revision': None, 'summary': ''}
    path = Path(folder) / NOTE_FILE
    try:
        d = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return out
    if isinstance(d, dict):
        base = d.get('base_revision')
        if isinstance(base, str) and base.strip().isdigit():
            base = int(base.strip())
        if isinstance(base, int) and not isinstance(base, bool) and base >= 0:
            out['base_revision'] = base
        if isinstance(d.get('summary'), str):
            out['summary'] = ' '.join(d['summary'].split())[:500]
    return out


def others(folder):
    """Patch files a run left under another name (not hub-changes.patch), at the top of its folder."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix in ('.patch', '.diff') and p.name != PATCH_FILE and not p.name.startswith(ASIDE))


def set_aside(folder):
    """aihub-1.97.0: before work goes on in the folder of a run that was stopped: the unfinished change it left gets another name, so only one written from here
    on is saved. Returns that name, or '' when there was none."""
    folder, kept = Path(folder), ''
    for name in (PATCH_FILE, NOTE_FILE):
        old = folder / name
        if old.is_symlink() or old.exists():
            n, new = 1, folder / (ASIDE + old.suffix)
            while new.exists() or new.is_symlink():
                n += 1
                new = folder / f'{ASIDE}-{n}{old.suffix}'
            os.replace(old, new)
            kept = kept or (new.name if name == PATCH_FILE else '')
    return kept


def revision(hub, project_id):
    """The project's latest revision (list_projects carries it without the files)."""
    for p in hub.api('list_projects'):
        if p.get('id') == project_id:
            return int(p['revision'])
    raise PatchError(f'No project {project_id!r} on the hub for this computer\'s key')


def save(hub, project_id, patch, base=None, summary='', event_id='', device='', dry_run=False):
    """Save the patch file on the hub as a new revision, merged onto the latest one. Returns patch_files' answer; raises PatchError or the hub's
    RuntimeError when it is refused (nothing is saved then)."""
    patch = Path(patch)
    try:
        text = patch.read_bytes().decode('utf-8')   # bytes, so CRLF and lone CR line endings reach the hub as they are
    except UnicodeDecodeError:
        raise PatchError(f'{patch.name} is not UTF-8 text') from None
    except OSError as e:
        raise PatchError(f'{patch} cannot be read: {e}') from None
    edits = split(text)
    beside = note(patch.parent) if patch.name == PATCH_FILE else {'base_revision': None, 'summary': ''}
    if base is None:
        base = beside['base_revision']
    if base is None:
        base = revision(hub, project_id)
    summary = summary or beside['summary'] or f'Changes from a task run that could not save them itself ({len(edits)} files)'
    args = dict(project_id=project_id, base_revision=int(base), summary=summary, edits=edits, merge=True, device=device)
    if dry_run:
        args['dry_run'] = True
    elif event_id:
        args['event_id'] = event_id
    return hub.api('patch_files', **args)
