"""The four things update.py does: check, apply, rollback and status."""
import os
import tempfile
from pathlib import Path

from . import github, snapshot, versions, web
from .archive_source import ArchiveSource
from .git_source import GitSource
from .stack import Stack, StackError

UP_TO_DATE, AVAILABLE, FAILED, ROLLBACK_FAILED = 0, 10, 1, 2


class Updater:
    """One install folder and its settings. `run` and `sleep` are replaceable for tests."""
    def __init__(self, root, cfg, say=print, **hooks):
        self.root, self.cfg, self.say = Path(root), cfg, say
        self.client = hooks.get('client') or web.Client(cfg['api'], os.environ.get(cfg['token_env'], ''))
        self.stack = Stack(root, cfg, **{k: hooks[k] for k in ('run', 'sleep') if k in hooks})
        self.git_run = hooks.get('run')

    def source(self, work):
        if GitSource.detect(self.root):
            return GitSource(self.root, self.client, self.cfg, work, **({'run': self.git_run} if self.git_run else {}))
        return ArchiveSource(self.root, self.client, self.cfg, work)

    def check(self):
        installed = versions.read(self.root)
        target = github.latest(self.client, self.cfg)
        return installed, target, versions.newer(target['version'], installed)


def check(root, cfg, say=print, **hooks):
    installed, target, newer = Updater(root, cfg, say, **hooks).check()
    say(f'Installed: {versions.label(installed)}')
    say(f"Published on GitHub ({cfg['repo']}, {target['name']}): {versions.label(target['version'])}")
    if newer:
        say('An update is available. Install it with: python update.py apply')
        return AVAILABLE
    say('No newer version is published.' if not versions.newer(installed, target['version'])
        else 'This install is newer than the published version; nothing to do.')
    return UP_TO_DATE


def apply(root, cfg, say=print, **hooks):
    up = Updater(root, cfg, say, **hooks)
    with snapshot.locked(root), tempfile.TemporaryDirectory(prefix='aihub-update-') as work:
        installed, target, newer = up.check()
        if not newer:
            say(f'Up to date: {versions.label(installed)} (GitHub has {versions.label(target["version"])}).')
            return UP_TO_DATE
        say(f'Updating {versions.label(installed)} -> {versions.label(target["version"])} from {target["name"]}')
        up.stack.ready()
        source = up.source(Path(work))
        edited = source.local_changes()
        if edited:
            raise ValueError(f'{len(edited)} package file(s) were edited here and would be overwritten, '
                             f'for example: {", ".join(edited[:5])}. Move the edits aside, then update.')
        staged = source.stage(target)
        say(f'Verified {len(staged.listed)} files against the package checksums.')
        snapdir = _snapshot(up, source, installed, staged)
        return _install(up, source, snapdir, installed, staged)


def _snapshot(up, source, installed, staged):
    try:
        snapdir = snapshot.take(up.root, up.stack, source, installed, staged, up.cfg)
    except (ValueError, StackError, OSError):
        up.say('The snapshot failed; nothing was changed. Starting the hub again.')
        up.stack.up(build=False)
        raise
    up.say(f'Snapshot saved in {snapdir.relative_to(up.root)}')
    return snapdir


def _install(up, source, snapdir, installed, staged):
    try:
        source.install(staged)
        up.say('Rebuilding and starting the new version...')
        up.stack.up(build=True)
        running = up.stack.health()
        if running.get('version') != staged.version['version']:
            raise StackError(f"The hub reports version {running.get('version')}, not {staged.version['version']}")
    except Exception as error:  # anything that fails once the files changed is undone from the snapshot
        up.say(f'The update failed ({error}). Rolling back to {versions.label(installed)}...')
        return _undo(up, source, snapdir, installed, staged, str(error))
    snapshot.record(up.root, dict(result='updated', installed=installed, target=staged.version, snapshot=snapdir.name))
    snapshot.prune(up.root, up.stack, up.cfg['keep_snapshots'])
    up.say(f"Updated to {versions.label(staged.version)}; the hub is healthy. Undo with: python update.py rollback")
    return UP_TO_DATE


def _undo(up, source, snapdir, installed, staged, reason):
    entry = dict(installed=installed, target=staged.version, snapshot=snapdir.name, error=reason)
    try:
        snapshot.restore(up.stack, source, snapdir)
        up.stack.health()
    except Exception as error:  # record it and point at the snapshot rather than end on a traceback
        snapshot.record(up.root, dict(entry, result='rollback_failed', rollback_error=str(error)))
        up.say(f'Rollback did not finish ({error}). Everything needed is in {snapdir}; see UPDATING.md.')
        return ROLLBACK_FAILED
    snapshot.record(up.root, dict(entry, result='rolled_back'))
    up.say(f'Rolled back: {versions.label(installed)} is running again.')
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
        say(f"Rolled back to {versions.label(meta['installed'])}.")
        return UP_TO_DATE


def status(root, cfg, say=print, **hooks):
    say(f'Installed: {versions.label(versions.read(root))}')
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
