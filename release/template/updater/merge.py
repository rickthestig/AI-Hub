"""Plan an update file by file so the install keeps what was changed here. Three versions of each file are compared: the
original (as last installed, install_state), yours (the folder now) and the update's.

- Only the update changed it: the update's version is written. Only you changed it: yours stays.
- Both changed a text file: the two are merged line by line; where they touch the same lines it is a conflict.
- A file you added is never touched; a file you removed stays removed unless the update changed it.
- A conflict is left for you to decide (update.py resolve, the portal's Settings, Updates, or the `conflicts` setting)."""
import tempfile
from pathlib import Path

from . import install_state, merge3, package

WRITE = ('take', 'add', 'merged')
REASONS = {
    'both-changed': 'you and the update both changed the same lines',
    'binary': 'you and the update both changed this file, and it is not text',
    'deleted-here': 'you removed this file and the update changed it',
    'deleted-upstream': 'you changed this file and the update removes it',
    'added-both': 'you added a file with this name and so does the update',
    'no-base': 'this file was edited here before updates kept a record of the original, and the update changes it',
    'broken-merge': 'the merged Python does not compile',
}


def _digest(path):
    return package.sha256_file(path) if path.is_file() else None


def plan(root, state, staged):
    """One step per file the old or the new package carries: {path, action, reason?, mine, base, theirs, data?}.
    Actions: take/add (write the update's), merged (write the merge), remove, keep/same/gone (nothing), conflict."""
    root = Path(root)
    steps = []
    for name in sorted(set(state['files']) | set(staged.files)):
        package.safe_name(name)
        base, theirs, mine = state['files'].get(name), staged.files.get(name), _digest(root / name)
        known = name in state['files']
        step = dict(path=name, mine=mine, base=base, theirs=theirs)
        steps.append(step)
        if theirs is None:  # the update no longer carries it
            step['action'] = ('gone' if mine is None else 'remove' if mine == base
                              else _conflict(step, 'deleted-upstream' if base else 'no-base'))
        elif mine == theirs:
            step['action'] = 'same'
        elif not known:
            step['action'] = 'add' if mine is None else _conflict(step, 'added-both')
        elif mine == base:
            step['action'] = 'take'
        elif base is None:
            step['action'] = _conflict(step, 'no-base')
        elif theirs == base:
            step['action'] = 'keep'
        elif mine is None:
            step['action'] = _conflict(step, 'deleted-here')
        else:
            _merge(root, state, staged, step)
    return steps


def _conflict(step, reason):
    step['reason'] = reason
    return 'conflict'


def _merge(root, state, staged, step):
    name = step['path']
    original = install_state.original(root, state, name)
    texts = [None if data is None else merge3.as_text(data)
             for data in (original, (root / name).read_bytes(), (staged.root / name).read_bytes())]
    if any(text is None for text in texts):
        step['action'] = _conflict(step, 'binary' if original is not None else 'no-base')
        return
    merged, conflicts = merge3.merge(*texts)
    step['data'] = merged.encode('utf-8')
    if conflicts:
        step['action'] = _conflict(step, 'both-changed')
        step['conflicts'] = conflicts
    elif name.endswith('.py') and not _compiles(merged, name):
        step['action'] = _conflict(step, 'broken-merge')
    else:
        step['action'] = 'merged'


def _compiles(text, name):
    try:
        compile(text, name, 'exec')
        return True
    except (SyntaxError, ValueError):
        return False


def conflicts(steps):
    return [s for s in steps if s['action'] == 'conflict']


def decide(steps, choices):
    """Apply `choices` ({path: 'mine' | 'theirs' | bytes of an edited merge}) to the conflicts they answer. Returns the
    conflicts still open."""
    for step in conflicts(steps):
        choice = choices.get(step['path'])
        if choice == 'mine':
            step.update(action='keep', chosen='mine')
        elif choice == 'theirs':
            step.update(action='remove' if step['theirs'] is None else 'take', chosen='theirs')
        elif isinstance(choice, bytes) and step['theirs'] is not None:
            step.update(action='merged', data=choice, chosen='merged')
    return conflicts(steps)


def touched(steps):
    """The paths an install of `steps` writes or removes."""
    return [s['path'] for s in steps if s['action'] in WRITE or s['action'] == 'remove']


def install(root, staged, steps, replace):
    """Write the planned files (`replace(source path, dest path)` copies in one step) and remove the removed ones."""
    root = Path(root)
    with tempfile.TemporaryDirectory(prefix='aihub-merge-') as work:
        for step in steps:
            dest = root / step['path']
            if step['action'] in ('take', 'add'):
                replace(staged.root / step['path'], dest)
            elif step['action'] == 'merged':
                temp = Path(work) / 'merged'
                temp.write_bytes(step['data'])
                if (staged.root / step['path']).stat().st_mode & 0o111:
                    temp.chmod(0o755)
                replace(temp, dest)
            elif step['action'] == 'remove':
                dest.unlink(missing_ok=True)


def summary(steps):
    """Counts by what happens: {'updated': n, 'added': n, 'removed': n, 'merged': n, 'kept': n, 'conflicts': n}."""
    def count(action):
        return sum(1 for s in steps if s['action'] == action)
    return dict(updated=count('take'), added=count('add'), removed=count('remove'), merged=count('merged'),
                kept=sum(1 for s in steps if s['action'] == 'keep' and (s['mine'] != s['base'] or s.get('chosen'))),
                conflicts=count('conflict'))
