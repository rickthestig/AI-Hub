"""Check a Docker OpenCode worker's patch against the revision it started from (client aihub-1.77.0, hub 1.152.0).

A worker writes its whole change to out/hub-changes.patch, and the hub only stages it when every edit applies to that revision. A worker
that made its diff from the wrong starting point (its own git commits, an earlier attempt's patch, a file it had already changed) leaves a
patch whose hunks do not match, or that edits a file the revision does not have. The hub then refused it with "Hunk ... does not match the
current file" or "not in this revision; add it with content", the run counted as failed after all its work, and the board sent the same task
round again, to fail the same way.

The worker's edits are also in its copy of the project, the checkout it was working in (the same copy Move to review reads, worker_wrap).
fit() checks each file of the patch against the revision, with the same rules the hub uses (hubstore/textpatch.py), and takes a file that does
not fit from that copy instead. Files that fit keep the worker's own edit, and only files the patch names are looked at, so scratch files
the worker left in its copy stay out. When a file fits neither way, nothing is staged and the error says which file and why."""
import re
import tempfile
from pathlib import Path

from . import hub_patch, worker_wrap

MAX_BYTES = 2_000_000   # the same limit as a worker's own patch (project_worker._result)
HUNK = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


class NoFit(ValueError):
    """A hunk of the patch is not where it says, in the file as it is at the revision."""


# The hub's rules for placing a diff, kept in step with hubstore/textpatch.py (apply_diff, _locate, _matches, _hunks, _split, newline): the
# client cannot import the hub's code, and a patch that fits here must fit there.
def _newline(text):
    crlf = text.count('\r\n')
    return '\r\n' if crlf and crlf >= text.count('\n') - crlf else '\n'


def _split(text):
    out = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip('\r\n')
        out.append((body, line[len(body):]))
    return out


def _hunks(diff):
    if '@@' not in diff:
        raise NoFit('no @@ hunks')
    hunks, cur = [], None
    for line in diff.replace('\r\n', '\n').rstrip('\n').split('\n'):
        m = HUNK.match(line)
        if m:
            cur = [int(m.group(1)), []]
            hunks.append(cur)
            continue
        if cur is None or line.startswith('\\'):
            continue
        op, text = (line[0], line[1:]) if line else (' ', '')
        if op not in ' -+':
            raise NoFit('a hunk line starts with neither a space, - nor +')
        cur[1].append((op, text))
    if not hunks:
        raise NoFit('no @@ hunks')
    return hunks


def _matches(lines, at, before, loose):
    if at < 0 or at + len(before) > len(lines):
        return False
    if loose:
        return all(lines[at + i][0].rstrip() == b.rstrip() for i, b in enumerate(before))
    return all(lines[at + i][0] == b for i, b in enumerate(before))


def _locate(lines, before, want, cursor):
    if not before:
        return max(cursor, min(want, len(lines)))
    for loose in (False, True):
        if _matches(lines, want, before, loose) and want >= cursor:
            return want
        found = [i for i in range(cursor, len(lines) - len(before) + 1) if _matches(lines, i, before, loose)]
        if found:
            return min(found, key=lambda i: abs(i - want))
    return None


def applies(text, diff):
    """None when the diff applies to text as the hub would apply it, else why not."""
    try:
        hunks = _hunks(diff)
    except NoFit as e:
        return str(e)
    lines, nl, cursor, offset = _split(text), _newline(text), 0, 0
    for n, (start, ops) in enumerate(hunks, 1):
        before = [t for op, t in ops if op != '+']
        want = max(0, start - 1 if before else start) + offset
        at = _locate(lines, before, want, cursor)
        if at is None:
            return f'hunk {n} (@@ -{start}) does not match'
        old = lines[at:at + len(before)]
        k, after = 0, []
        for op, t in ops:
            if op == ' ':
                after.append(old[k])
                k += 1
            elif op == '-':
                k += 1
            else:
                after.append((t, nl))
        lines[at:at + len(before)] = after
        offset = at - (start - 1 if before else start) + len(after) - len(before)
        cursor = at + len(after)
    return None


def _piece(edit):
    """The worker's own edit for one file, as a piece of a patch that hub_patch.split reads back as the same edit."""
    path = edit['path']
    head = 'diff --git a/' + path + ' b/' + path + '\n'
    if 'diff' in edit:
        return head + edit['diff']
    if edit.get('delete'):
        return head + 'deleted file mode 100644\n'
    if edit['content'] == '':
        return head + 'new file mode 100644\n'
    return worker_wrap._diff(None, edit['content'], path)


def _original(hub, project, revision, files, path, tmp):
    """The file's text at the revision (checked against its hash), None for a binary or too big file."""
    dest = Path(tmp) / 'orig'
    try:
        hub.fetch_file(project, path, files[path], revision, dest, {'blob': True})
        if hub.sha256_file(dest) != files[path]:
            raise RuntimeError(f'{path} came back from the hub with the wrong hash')
        return worker_wrap._text(dest.read_bytes())
    finally:
        dest.unlink(missing_ok=True)


def _from_copy(source, path, old):
    """(patch piece, why not) for one file as the worker's copy has it."""
    p = Path(source) / path
    if p.is_symlink():
        return None, 'it is a link in the worker\'s copy'
    new = None
    if p.is_file():
        new = worker_wrap._text(p.read_bytes())
        if new is None:
            return None, 'it is binary or too big in the worker\'s copy'
    elif p.exists():
        return None, 'it is not a file in the worker\'s copy'
    if old is None and new is None:
        return None, 'the worker\'s copy does not have it either'
    piece = worker_wrap._diff(old, new, path)
    if not piece:
        return None, 'the worker\'s copy has it unchanged'
    return piece, ''


def fit(hub, project, revision, files, source, patch):
    """(patch, note): the worker's patch when every file of it fits `files` ({path: sha256} at revision), else a patch in which the files that
    did not fit are taken from the worker's copy at source, and a note for the board saying which. Raises RuntimeError when a file fits
    neither way or the patch cannot be read at all and the copy shows no change."""
    try:
        edits = hub_patch.split(patch)
    except hub_patch.PatchError as e:
        whole, left = worker_wrap.checkout_patch(hub, project, revision, files, source)
        if not whole.strip():
            raise RuntimeError(f'The worker\'s patch cannot be read ({e}) and its copy of the project has no changes. Nothing was staged.')
        return whole, ('\n\n(The worker\'s patch could not be read (' + str(e)[:200] + '), so its changes were taken from its copy of the '
                       'project' + ('. Left out: ' + '; '.join(left[:20]) + (' and more' if len(left) > 20 else '') if left else '') + '.)')
    pieces, taken, bad = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        for edit in edits:
            path = edit['path']
            known = path in files
            why = ''
            if 'diff' in edit:
                if not known:
                    why = 'the patch changes it, but revision ' + str(revision) + ' does not have it'
                else:
                    old = _original(hub, project, revision, files, path, tmp)
                    why = 'it is binary or too big' if old is None else (applies(old, edit['diff']) or '')
            elif edit.get('delete') and not known:
                why = 'the patch removes it, but revision ' + str(revision) + ' does not have it'
            if not why:
                pieces.append(_piece(edit))
                continue
            old = _original(hub, project, revision, files, path, tmp) if known else None
            if known and old is None:
                bad.append(path + ' (' + why + ')')
                continue
            piece, not_copy = _from_copy(source, path, old)
            if piece is None:
                bad.append(path + ' (' + why + '; ' + not_copy + ')')
                continue
            pieces.append(piece)
            taken.append(path + ' (' + why + ')')
    if bad:
        raise RuntimeError('The worker\'s patch does not fit revision ' + str(revision) + ', the one it started from, and its copy of the '
                           'project cannot stand in for it: ' + '; '.join(bad[:10]) + (' and more' if len(bad) > 10 else '')
                           + '. Nothing was staged.')
    if not taken:
        return patch, ''
    out = ''.join(p if p.endswith('\n') else p + '\n' for p in pieces)
    if len(out.encode()) > MAX_BYTES:
        raise RuntimeError('The worker\'s patch did not fit revision ' + str(revision) + ', and taken from its copy of the project it would pass '
                           + str(MAX_BYTES) + ' bytes. Nothing was staged.')
    hub_patch.split(out)   # the rebuilt patch must read back as edits
    return out, ('\n\n(The worker\'s patch did not fit revision ' + str(revision) + ', the one it started from, for '
                 + str(len(taken)) + ' file' + ('s' if len(taken) != 1 else '') + ': ' + '; '.join(taken[:10])
                 + (' and more' if len(taken) > 10 else '') + '. Those files were taken from its copy of the project instead.)')
