"""What update.py does: check, apply, rollback and status (the conflicts, resolve, auto and configure verbs are in
commands.py and auto_run.py)."""
import os
import tempfile
from pathlib import Path

from . import github, install_state, package, review, snapshot, versions, web
from .archive_source import ArchiveSource
from .git_source import GitSource
from .host_stack import HostStack
from .hub_bridge import HubBridge
from .stack import Stack, StackError

UP_TO_DATE, AVAILABLE, FAILED, ROLLBACK_FAILED, CONFLICTS = 0, 10, 1, 2, 11
PREFER = {'stop': '', 'keep_mine': 'mine', 'take_theirs': 'theirs'}


class Updater:
    """One install folder and its settings. `run` and `sleep` are replaceable for tests."""
    def __init__(self, root, cfg, say=print, **hooks):
        self.root, self.cfg, self.say = Path(root), cfg, say
        self.client = hooks.get('client') or web.Client(cfg['api'], os.environ.get(cfg['token_env'], ''))
        self.stack = (HostStack if cfg['kind'] == 'host' else Stack)(root, cfg, **{k: hooks[k] for k in ('run', 'sleep') if k in hooks})
        self.git_run = hooks.get('run')
        self.hub = HubBridge(self.stack, cfg)

    def source(self, work):
        if GitSource.detect(self.root):
            return GitSource(self.root, self.client, self.cfg, work, **({'run': self.git_run} if self.git_run else {}))
        return ArchiveSource(self.root, self.client, self.cfg, work)

    def check(self):
        installed = versions.read(self.root)
        target = github.latest(self.client, self.cfg)
        return installed, target, self.newer(installed, target)

    def newer(self, installed, target):
        """Whether `target` should be installed over what is here. A release counts when its version is later; a branch
        when GitHub has commits this folder has not installed yet, even with the same version number."""
        here = (install_state.load(self.root) or {}).get('commit', '')
        if not here and GitSource.detect(self.root):
            here = self.source(self.root).head()
        if target['kind'] != 'branch' or not target.get('commit'):
            return versions.newer(target['version'], installed) and not (target.get('commit') and here == target['commit'])
        if here == target['commit']:
            return False
        if here:
            return github.compare(self.client, self.cfg, here, target['commit']) in ('ahead', 'diverged', '')
        if versions.newer(target['version'], installed):
            return True
        return _tree_differs(self, target)


def _tree_differs(up, target):
    """With no record of the commit installed here: whether the branch's files differ from the original package files.
    A file edited here before records were kept has no known original, so it cannot count either way."""
    state = install_state.current(up.root, up.cfg['layout'])
    blobs = github.tree(up.client, up.cfg, target['commit'])
    for name, blob in blobs.items():
        if name in state['files']:
            original = install_state.original(up.root, state, name)
            if original is not None and package.blob_of(original) != blob:
                return True
        elif not (up.root / name).is_file() or package.blob_sha(up.root / name) != blob:
            return True
    return bool(set(state['files']) - set(blobs) - {package.MANIFEST})


def target_view(target, version=None):
    """What the hub and the history record about an update: its key (kind:ref), name and version."""
    return dict(key=f"{target.get('kind', '')}:{target.get('ref', '')}", kind=target.get('kind', ''), ref=target.get('ref', ''),
                commit=target.get('commit') or '', name=target.get('name', ''), version=version or target.get('version') or {})


def check(root, cfg, say=print, **hooks):
    up = Updater(root, cfg, say, **hooks)
    installed, target, newer = up.check()
    say(f'Installed: {versions.label(installed)}')
    say(f"Published on GitHub ({cfg['repo']}, {target['name']}): {versions.label(target['version'])}")
    up.hub.report('checked', installed=installed, target=target_view(target), available=newer, source=_source(up))
    if newer:
        say('An update is available. Install it with: python update.py apply')
        return AVAILABLE
    say('No newer version is published.' if not versions.newer(installed, target['version'])
        else 'This install is newer than the published version; nothing to do.')
    return UP_TO_DATE


def _source(up):
    return dict(repo=up.cfg['repo'], source=up.cfg['source'], branch=up.cfg['branch'], package_dir=up.cfg['package_dir'],
                install='git' if GitSource.detect(up.root) else 'archive')


def apply(root, cfg, say=print, prefer='', choices=None, request='', expect='', **hooks):
    """Install the newer version, keeping this folder's own changes. `prefer` (mine or theirs) settles every conflict
    that `choices` ({path: mine | theirs}) and your saved answers leave open; `request` names the hub's request this
    install answers, and `expect` the target key it was approved for."""
    up = Updater(root, cfg, say, **hooks)
    with snapshot.locked(root), tempfile.TemporaryDirectory(prefix='aihub-update-') as work:
        installed, target, newer = up.check()
        view = target_view(target)
        if not newer:
            say(f'Up to date: {versions.label(installed)} (GitHub has {versions.label(target["version"])}).')
            return UP_TO_DATE
        if expect and expect != view['key']:
            say(f"GitHub moved on to {target['name']} after that update was approved; it waits for a new yes.")
            up.hub.report('checked', installed=installed, target=view, available=True, source=_source(up))
            return AVAILABLE
        say(f'Updating {versions.label(installed)} -> {versions.label(target["version"])} from {target["name"]}')
        up.stack.ready()
        source = up.source(Path(work))
        staged = source.stage(target)
        if staged.included:
            say(f"This checkout already holds {target['name']}; nothing to install.")
            return UP_TO_DATE
        say(f'Verified {len(staged.files)} files against {"the commit on GitHub" if target.get("verify") == "tree" else "the package checksums"}.')
        still = source.prepare(staged, target, choices or {}, prefer or PREFER.get(cfg['conflicts'], ''))
        if still:
            return _stopped(up, source, target, staged, still, request)
        up.hub.report('installing', target=target_view(target, staged.version), request=request, summary=source.summary())
        snapdir = _snapshot(up, source, installed, staged)
        return _install(up, source, snapdir, installed, staged, target, request)


def _stopped(up, source, target, staged, still, request):
    listed = source.review(target, staged)
    up.say(f'The update stopped before changing anything: {len(listed)} file(s) were changed both here and in the update.')
    for item in listed[:20]:
        up.say(f"  {item['path']}: {item['why']}")
    up.say('See them with: python update.py conflicts. Answer each with: python update.py resolve FILE --mine|--theirs|--merged,'
           ' or answer all with: python update.py apply --prefer mine|theirs')
    up.hub.report('conflicts', target=target_view(target, staged.version), request=request, source=_source(up),
                  conflicts=[dict(path=i['path'], reason=i['reason'], why=i['why']) for i in listed])
    return CONFLICTS


def _snapshot(up, source, installed, staged):
    try:
        snapdir = snapshot.take(up.root, up.stack, source, installed, staged, up.cfg)
    except (ValueError, StackError, OSError):
        up.say('The snapshot failed; nothing was changed. Starting the hub again.')
        up.stack.up(build=False)
        _left(up)
        raise
    up.say(f'Snapshot saved in {snapdir.relative_to(up.root)}')
    return snapdir


def _install(up, source, snapdir, installed, staged, target, request=''):
    view = target_view(target, staged.version)
    try:
        source.install(staged)
        up.say('Starting the new version to check it...' if up.cfg['kind'] == 'host' else 'Rebuilding and starting the new version...')
        up.stack.up(build=True)
        running = up.stack.health()
        if running.get('version') != staged.version['version']:
            raise StackError(f"The hub reports version {running.get('version')}, not {staged.version['version']}")
    except Exception as error:  # anything that fails once the files changed is undone from the snapshot
        up.say(f'The update failed ({error}). Rolling back to {versions.label(installed)}...')
        return _undo(up, source, snapdir, installed, staged, str(error), view, request)
    kept = source.summary()
    snapshot.record(up.root, dict(result='updated', installed=installed, target=staged.version, snapshot=snapdir.name,
                                  ref=view['key'], changes=kept))
    snapshot.prune(up.root, up.stack, up.cfg['keep_snapshots'])
    review.clear(up.root)
    up.hub.report('installed', installed=installed, target=view, request=request, summary=kept)
    mine = kept.get('kept', 0) + kept.get('merged', 0)
    up.say(f"Updated to {versions.label(staged.version)}; the hub is healthy."
           + (f' {mine} file(s) with changes made here were kept.' if mine else '') + ' Undo with: python update.py rollback')
    _left(up)
    return UP_TO_DATE


def _left(up):
    if up.stack.note:
        up.say(up.stack.note)


def _undo(up, source, snapdir, installed, staged, reason, view=None, request=''):
    entry = dict(installed=installed, target=staged.version, snapshot=snapdir.name, error=reason)
    try:
        snapshot.restore(up.stack, source, snapdir)
        up.stack.health()
    except Exception as error:  # record it and point at the snapshot rather than end on a traceback
        snapshot.record(up.root, dict(entry, result='rollback_failed', rollback_error=str(error)))
        up.say(f'Rollback did not finish ({error}). Everything needed is in {snapdir}; see UPDATING.md.')
        up.hub.report('rollback_failed', installed=installed, target=view or {}, request=request, message=f'{reason}; then: {error}')
        return ROLLBACK_FAILED
    snapshot.record(up.root, dict(entry, result='rolled_back'))
    up.hub.report('rolled_back', installed=installed, target=view or {}, request=request, message=reason)
    up.say(f'Rolled back: {versions.label(installed)} is ' + ('back.' if up.stack.note else 'running again.'))
    _left(up)
    return FAILED


def rollback(root, cfg, say=print, **hooks):
    """Return to the newest snapshot (the version before the last update), files, images and data."""
    up = Updater(root, cfg, say, **hooks)
    with snapshot.locked(root), tempfile.TemporaryDirectory(prefix='aihub-update-') as work:
        found = snapshot.listed(root)
        if not found:
            raise ValueError('There is no update snapshot to roll back to')
        snapdir, current = found[0], versions.read(root)
        meta = snapshot.read(snapdir)
        say(f"Rolling back {versions.label(current)} -> {versions.label(meta['installed'])} "
            f"(snapshot {snapdir.name}); data changed since then is replaced by the snapshot's.")
        up.stack.ready()
        snapshot.restore(up.stack, up.source(Path(work)), snapdir)
        up.stack.health()
        snapshot.record(root, dict(result='manual_rollback', installed=current, target=meta['installed'],
                                   snapshot=snapdir.name))
        up.hub.report('rolled_back_by_hand', installed=current, target=dict(version=meta['installed']))
        say(f"Rolled back to {versions.label(meta['installed'])}.")
        _left(up)
        return UP_TO_DATE


def status(root, cfg, say=print, **hooks):
    say(f'Installed: {versions.label(versions.read(root))}')
    state = install_state.load(root)
    if state and state.get('ref'):
        say(f"From GitHub: {state.get('name') or state['ref']}")
    stopped = review.read(root)
    if stopped and stopped['conflicts']:
        say(f"The update to {stopped['target']['name']} waits on {len(stopped['conflicts'])} conflict(s): python update.py conflicts")
    for snapdir in snapshot.listed(root, usable=False):
        meta = snapshot.read(snapdir)
        state = 'used' if meta.get('used') else 'can roll back to'
        say(f"Snapshot {snapdir.name} ({state}): {versions.label(meta['installed'])}, "
            f"volumes: {', '.join(meta['volumes']) or 'none'}")
    for entry in snapshot.history(root)[-5:]:
        say(_history_line(entry))
    return UP_TO_DATE


def _history_line(entry):
    was, to = versions.label(entry['installed']), versions.label(entry['target'])
    text = {'updated': f'updated {was} to {to}',
            'rolled_back': f'tried {to}, it failed, so {was} was put back',
            'rollback_failed': f'tried {to}, it failed, and putting {was} back did not finish',
            'manual_rollback': f'rolled back from {was} to {to}'}.get(entry['result'], entry['result'])
    return f"{entry['time']} {text}" + (f" ({entry['error'][:120]})" if entry.get('error') else '')
