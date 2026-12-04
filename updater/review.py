"""Conflicts an update left for you, and your answers to them, under backups/updates/:

- review/conflicts.json lists each conflict; review/files/ holds, for each one, <file>.original, <file>.yours,
  <file>.update and (for text) <file>.merged with conflict markers where both sides changed the same lines.
- resolutions.json keeps your answer to each (yours, the update's, or your edited .merged file), tied to the exact two
  versions you answered for: if either changes, the answer no longer applies and the file is asked about again."""
import json
import os
import shutil
import time
from pathlib import Path

from . import install_state, merge, merge3, package, snapshot

REVIEW = 'review'
ANSWERS = 'resolutions.json'
RESOLVED = 'resolved'


def _home(root):
    return snapshot.home(root)


def write(root, target, steps, staged, state, kind='archive'):
    """Replace review/ with the conflicts in `steps`; returns the list written. `kind` is git for a Git checkout, whose
    conflicts are settled by merging with git."""
    root, folder = Path(root), _home(root) / REVIEW
    shutil.rmtree(folder, ignore_errors=True)
    files = folder / 'files'
    listed = []
    for step in merge.conflicts(steps):
        name = str(package.safe_name(step['path']))
        copies = {'original': install_state.original(root, state, name),
                  'yours': (root / name).read_bytes() if (root / name).is_file() else None,
                  'update': (staged.root / name).read_bytes() if step['theirs'] else None,
                  'merged': step.get('data')}
        for suffix, data in copies.items():
            if data is not None:
                dest = files / f'{name}.{suffix}'
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
        listed.append(dict(path=name, reason=step['reason'], why=merge.REASONS[step['reason']],
                           places=step.get('conflicts', 0), mine=step['mine'], theirs=step['theirs'], base=step['base'],
                           copies=sorted(k for k, v in copies.items() if v is not None)))
    folder.mkdir(parents=True, exist_ok=True)
    data = dict(made=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), target=_target(target, staged), kind=kind,
                conflicts=listed)
    _write_json(folder / 'conflicts.json', data)
    return listed


def _target(target, staged):
    return dict(kind=target.get('kind', ''), ref=target.get('ref', ''), name=target.get('name', ''), version=staged.version)


def read(root):
    """The conflicts the last update stopped on, or None."""
    path = _home(root) / REVIEW / 'conflicts.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None


def answers(root):
    path = _home(root) / ANSWERS
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def choices(root, steps):
    """{path: 'mine' | 'theirs' | edited bytes} from resolutions.json for the conflicts in `steps` they still answer."""
    saved, found = answers(root), {}
    for step in merge.conflicts(steps):
        answer = saved.get(step['path'])
        if not answer or answer.get('mine') != step['mine'] or answer.get('theirs') != step['theirs']:
            continue
        if answer['choice'] == 'merged':
            path = _home(root) / RESOLVED / step['path']
            if path.is_file() and package.sha256_file(path) == answer.get('merged'):
                found[step['path']] = path.read_bytes()
        else:
            found[step['path']] = answer['choice']
    return found


def answer(root, name, choice):
    """Keep your answer to one conflict of the last stopped update: 'mine', 'theirs' or 'merged' (its .merged file, as you
    edited it, with no conflict markers left). Returns the conflict answered."""
    stopped = read(root)
    if not stopped:
        raise ValueError('No update is waiting on conflicts (run: python update.py apply)')
    if stopped.get('kind') == 'git':
        raise ValueError(f"This install is a Git checkout: merge with git (git fetch origin, then git merge {stopped['target']['ref'][:40]}),"
                         ' or answer every conflict at once with: python update.py apply --prefer mine|theirs')
    name = str(package.safe_name(name.replace('\\', '/')))
    conflict = next((c for c in stopped['conflicts'] if c['path'] == name), None)
    if not conflict:
        raise ValueError(f'{name} is not one of the conflicts (see: python update.py conflicts)')
    if choice not in ('mine', 'theirs', 'merged'):
        raise ValueError('Choose mine, theirs or merged')
    entry = dict(choice=choice, mine=conflict['mine'], theirs=conflict['theirs'], at=time.time())
    if choice == 'merged':
        entry['merged'] = _keep_merged(root, conflict)
    saved = answers(root)
    saved[name] = entry
    _write_json(_home(root) / ANSWERS, saved)
    return conflict


def _keep_merged(root, conflict):
    name = conflict['path']
    if conflict['theirs'] is None:
        raise ValueError(f'The update removes {name}: choose mine or theirs')
    edited = _home(root) / REVIEW / 'files' / f'{name}.merged'
    if not edited.is_file():
        raise ValueError(f'There is no merged copy of {name} to use: choose mine or theirs')
    text = merge3.as_text(edited.read_bytes())
    if text is None or merge3.has_markers(text):
        raise ValueError(f'{edited} still has conflict markers: edit it until none are left, then resolve again')
    if name.endswith('.py'):
        try:
            compile(text, name, 'exec')
        except SyntaxError as error:
            raise ValueError(f'{edited} does not compile ({error})') from None
    dest = _home(root) / RESOLVED / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(edited, dest)
    return package.sha256_file(dest)


def clear(root):
    """After an update installs: its review and the answers it used are done."""
    for name in (REVIEW, RESOLVED):
        shutil.rmtree(_home(root) / name, ignore_errors=True)
    (_home(root) / ANSWERS).unlink(missing_ok=True)


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(data, indent=1), encoding='utf-8')
    os.replace(temp, path)
