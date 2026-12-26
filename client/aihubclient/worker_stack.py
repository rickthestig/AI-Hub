"""Client aihub-1.66.0 (hub 1.136.0): keep this computer's OpenCode stack folder and worker image up to date (docs/worker-updates.md).

Before this, each hub version that changed deploy/opencode needed three steps by hand on a Docker worker computer: `aihub.py update`,
copying deploy/opencode into the stack folder, and `provision.py --build`. The hub now queues the client update by itself (hubstore/
worker_deploy.py), and this module does the other two:

- sync() fetches the stack files the hub carries (worker_stack_files, only the ones whose SHA-256 differs from what is here) and writes them
  into the stack folder (agent.json tasks.opencode_stack). Changes made in the stack folder are kept the way client updates keep them
  (keep_changes.py: a three-way merge against .client-base/ in the stack folder). Where both sides changed the same lines, nothing is
  written and the state says which files; `aihub.py worker-stack update --keep-mine` or `--take-hub` settles it. Every file it replaces
  is copied first to .aihub-stack-versions/<time>/ (the last KEEP_VERSIONS kept). Files the hub does not carry (.env, key files) are
  never touched.
- Nothing is written while a worker container runs (a container labelled aihub.role): the state is 'busy' and the next look tries again.
  While files are written, .aihub-stack-sync is held, and a worker task waits for it (project_worker._plan).
- When the files the worker image is built from changed (Dockerfile, start.mjs, aihub-shot, .dockerignore), or the image is missing or
  older than the Dockerfile asks for, it rebuilds with worker_images.rebuild: a candidate image, checked with no network, and only then
  made the worker image. The old one is kept as aihub-opencode:2.2.6-previous; a failed build leaves the working image in use and is not
  tried again for the same files for BUILD_RETRY seconds. Moving a tag never stops a container.
- The outcome goes in .aihub-stack-state.json, and the receiver's worker report carries it to the hub (project_worker.readiness).

tick() runs from the receiver loop every TICK_SECONDS: it starts `aihub.py worker-stack update --auto` as a separate process, so a long
image build never holds up the receiver. --auto does nothing when the hub's owner turned Docker worker updates off, or agent.json
tasks.stack_updates is false. Standard library only, like the rest of the client.

Client aihub-1.74.0 (hub 1.146.0, Docker plan priority 3, shorter update lag):
- An update that waited for running workers ('busy', pending) starts again as soon as the last worker task on this computer finishes
  (after_task, called by project_worker when an attempt's containers are down); the TICK_SECONDS timer stays as the way back if that
  is missed. Versions that arrive while it waits are coalesced: the next run takes only the hub's latest, and waiting_since keeps when
  the wait began. One run at a time (.aihub-stack-run): a second start while one runs joins it and changes nothing.
- When Docker cannot list the worker containers, the update waits (busy, with the reason) instead of taking the computer as idle.
- The gateway and build profile images are tracked apart from the four OpenCode inputs (state 'runtime': image ids). They are pulled
  when the hub's stack version changes or the worker image was rebuilt, and only the profiles this computer already has (the ones it
  opted into); an unchanged deploy pulls nothing. A pull that fails (an offline registry) is named in the note, the copy here stays in
  use, and only the failed ones are tried again after PULL_RETRY seconds.
- An embedded Vibe gateway (aihub-vibe-gateway:1, built by provision.py --build-bridge from a trusted checkout) is checked against
  Vibe.Dockerfile; when the file changed since that image was built, the note says to rebuild it (it is never rebuilt here, since that
  needs the person's checkout)."""
import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from . import development as dev
from . import keep_changes
from . import worker_images
from . import worker_budget

STATE = '.aihub-stack-state.json'
LOCK = '.aihub-stack-sync'          # held while files are written; a worker task waits for it
BUILD_LOCK = '.aihub-stack-build'   # held while the image is rebuilt (one build at a time)
RUN_LOCK = '.aihub-stack-run'       # aihub-1.74.0: held for a whole update, so two starts (timer and after_task) never run at once
VERSIONS = '.aihub-stack-versions'
KEEP_VERSIONS = 3
TICK_SECONDS = 900
FIRST_TICK = 60                     # the first look a minute after the receiver starts (after an update it restarts)
BUILD_RETRY = 6 * 3600
PULL_SLOT_WAIT = 900                # aihub-1.76.0: how long update pulls wait for a start slot (tasks.max_parallel_starts)
PULL_RETRY = 3600                   # aihub-1.74.0: a gateway or profile image that failed to pull is tried again after this
VIBE = 'aihub-vibe-gateway:1'
VIBE_FILE = 'Vibe.Dockerfile'
KEEP = ('built', 'build_failed', 'build_failed_at', 'runtime', 'refreshed', 'pull_failed', 'pull_failed_at', 'vibe')
LOCK_STALE = 3 * 3600               # a lock older than this was left by a process that died
FILE_MAX = 512 * 1024
FILES_MAX = 60
IMAGE_FILES = ('Dockerfile', 'start.mjs', 'aihub-shot', '.dockerignore')
_NAME = re.compile(r'^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$')
_OWN = (keep_changes.BASE_DIR, VERSIONS, STATE, LOCK, BUILD_LOCK, RUN_LOCK, worker_budget.SLOTS)


def stack_folder(hub, opts=None):
    """The stack folder from agent.json tasks.opencode_stack, or None when this computer runs no Docker workers."""
    if opts is None:
        try:
            opts = hub.client_part('tasks').options(hub)
        except RuntimeError:
            return None
    value = (opts or {}).get('opencode_stack')
    if not value:
        return None
    root = Path(value).expanduser()
    return root if root.is_absolute() else None


def name_ok(name):
    """A stack file name from the hub: relative, plain characters, no '..', nothing of this module's own."""
    if not isinstance(name, str) or len(name) > 200 or not _NAME.match(name):
        return False
    parts = name.split('/')
    return '..' not in parts and '.' not in parts and parts[0] not in _OWN and not parts[0].startswith('.aihub-stack')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(path):
    try:
        return Path(path).read_bytes()
    except OSError:
        return None


def image_digest(stack):
    """12 hex characters naming the worker image's build files as they are in the stack folder (the hub's own digest when they match it)."""
    h = hashlib.sha256()
    for name in sorted(IMAGE_FILES):
        data = _read(Path(stack) / name)
        if data is not None:
            h.update(name.encode() + b'\0' + _sha(data).encode() + b'\n')
    return h.hexdigest()[:12]


def read_state(stack):
    try:
        data = json.loads((Path(stack) / STATE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_state(stack, state):
    path = Path(stack) / STATE
    tmp = path.with_name(path.name + '.new')
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding='utf-8')
    tmp.replace(path)
    return state


def report(stack):
    """What the worker report carries to the hub: state, version, at, note and image (hubstore/worker_status.py checks each)."""
    s = read_state(stack)
    out = {k: s[k] for k in ('state', 'version', 'note', 'image') if isinstance(s.get(k), str) and s[k]}
    if isinstance(s.get('at'), (int, float)):
        out['at'] = int(s['at'])
    return out if out.get('state') else {}


def lock_fresh(path, stale=LOCK_STALE):
    try:
        return time.time() - Path(path).stat().st_mtime < stale
    except OSError:
        return False


@contextlib.contextmanager
def _locked(path):
    """Hold `path` (created exclusively). Raises FileExistsError while another sync holds a fresh one; a stale one is taken over."""
    path = Path(path)
    if path.exists() and not lock_fresh(path):
        with contextlib.suppress(OSError):
            path.unlink()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, (str(os.getpid()) + ' ' + str(int(time.time()))).encode())
        os.close(fd)
        yield
    finally:
        with contextlib.suppress(OSError):
            path.unlink()


def wait_unlocked(stack, seconds=30, step=1.0, sleep=time.sleep):
    """A worker task about to start: wait up to `seconds` while the stack files are being written. True when free."""
    lock = Path(stack) / LOCK
    waited = 0.0
    while lock_fresh(lock):
        if waited >= seconds:
            return False
        sleep(step)
        waited += step
    return True


def running(cli):
    """The worker containers that run on this computer now (any container labelled aihub.role). RuntimeError when Docker cannot list them."""
    return [x for x in dev.docker(cli, 'ps', '--filter', 'label=aihub.role', '-q').split() if x]


def _busy(cli):
    """(the worker containers running, '') or (None, why) when Docker could not list them (aihub-1.74.0: then the update waits)."""
    try:
        return running(cli), ''
    except (RuntimeError, OSError) as e:
        return None, str(e).strip().splitlines()[0][:100] if str(e).strip() else 'no answer'


def _backup(stack, names):
    """Copy the files about to be replaced into .aihub-stack-versions/<time>/ and keep only the last KEEP_VERSIONS copies."""
    there = [n for n in names if (stack / n).is_file()]
    if not there:
        return ''
    root = stack / VERSIONS
    dest = root / time.strftime('%Y%m%d-%H%M%S', time.gmtime())
    for n in there:
        target = dest / n
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(stack / n, target)
    old = sorted(p for p in root.iterdir() if p.is_dir())
    for p in old[:-KEEP_VERSIONS]:
        shutil.rmtree(p, ignore_errors=True)
    return dest.name


def _write(stack, name, data, mode):
    dest = stack / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + '.aihub-new')
    tmp.write_bytes(data)
    os.chmod(tmp, mode)
    tmp.replace(dest)


def fetch(hub, stack):
    """The hub's stack files: ({name: bytes} for files that differ from what is here, {name: mode}, {name: bytes} the hub's version of every
    file, the answer). Each file is checked against its SHA-256; a damaged or oddly named file stops the sync before anything is written."""
    have = {}
    for path in sorted(stack.rglob('*')) if stack.is_dir() else []:
        rel = path.relative_to(stack).as_posix()
        if path.is_file() and not path.is_symlink() and name_ok(rel) and len(have) < FILES_MAX * 2:
            data = _read(path)
            if data is not None and len(data) <= FILE_MAX:
                have[rel] = _sha(data)
    r = hub.api('worker_stack_files', have=have)
    files = r.get('files') if isinstance(r, dict) else None
    if not isinstance(files, dict) or len(files) > FILES_MAX:
        raise RuntimeError('The hub sent no stack files.')
    staged, modes, hub_files = {}, {}, {}
    for name, f in files.items():
        if not name_ok(name) or not isinstance(f, dict) or not isinstance(f.get('sha256'), str):
            raise RuntimeError('The hub sent a stack file this client does not accept: ' + str(name)[:80])
        modes[name] = 0o755 if f.get('mode') == 0o755 else 0o644
        if 'text' in f:
            data = str(f['text']).encode('utf-8')
            if len(data) > FILE_MAX or _sha(data) != f['sha256']:
                raise RuntimeError(name + ' arrived damaged; nothing was changed')
            staged[name] = data
            hub_files[name] = data
        else:
            local = _read(stack / name)
            if local is None or _sha(local) != f['sha256']:
                raise RuntimeError(name + ': the hub did not send it; nothing was changed')
            hub_files[name] = local
    signed = hub.signed_updates() if hasattr(hub, 'signed_updates') else None   # aihub-1.100.0: compose.yaml says what a container may reach here, so it is signed like the client
    found = {n: _sha(d) for n, d in hub_files.items()}
    if signed and any(_read(stack / n) != d for n, d in staged.items()):
        r['_signed'] = signed.check(hub, found, 'stack')
    elif signed:
        signed.seen(hub, found, 'stack')   # nothing to write: what is here stays, signed or not
    return staged, modes, hub_files, r


def sync(hub, stack, build=True, auto=False, prefer=None, log=print, now=time.time, opts=None):
    """Bring the stack folder and the worker image up to date. Returns the state written to .aihub-stack-state.json:
    state (current, updated, kept, busy, failed or off), version (the hub's), note, image (ok, rebuilt, failed or skipped)."""
    stack = Path(stack).expanduser()
    if not stack.is_absolute() or not stack.is_dir():
        raise RuntimeError('Set agent.json tasks.opencode_stack to the stack folder (an absolute path that exists).')
    before = read_state(stack)
    try:
        with _locked(stack / RUN_LOCK):
            return _sync(hub, stack, before, build, auto, prefer, log, now, opts or {})
    except FileExistsError:   # aihub-1.74.0: the timer and after_task both started one; the one running takes the hub's latest
        return dict(before, state=before.get('state') or 'busy', note='Another update of this stack folder is running; this one joined it.',
                    joined=True)


def _sync(hub, stack, before, build, auto, prefer, log, now, opts):
    keep = {k: before[k] for k in KEEP if k in before}

    def done(state, note='', image='skipped', version='', **extra):
        out = dict(keep, state=state, version=version or before.get('version', ''), at=int(now()), note=note[:300], image=image, **extra)
        return _save_state(stack, out)

    def wait(note, version, image='skipped'):
        """busy, pending: the update waits for the last worker task (after_task) or the timer; versions that arrive meanwhile coalesce."""
        since = before.get('waiting_since') if before.get('pending') else None
        if before.get('pending') and before.get('waiting_for') and before.get('waiting_for') != version:
            note += ' A newer hub version arrived while it waited; only that one will be applied.'
        return done('busy', note, image=image, version=version, pending=True, waiting_since=int(since or now()), waiting_for=version)

    try:
        staged, modes, hub_files, r = fetch(hub, stack)
    except RuntimeError as e:
        if type(e).__name__ != 'Unsigned':
            raise
        return wait(str(e), before.get('version', ''))   # aihub-1.100.0: until a key this computer trusts signed them
    version = str(r.get('version') or '')
    if auto and r.get('auto') is False:
        return done('off', 'The hub owner turned Docker worker updates off (Settings, Infrastructure).', version=version)
    write, kept, merged, conflicts = keep_changes.plan(stack, staged)
    if conflicts and prefer in ('mine', 'hub'):
        write, kept = keep_changes.settle(staged, write, kept, conflicts, prefer)
        conflicts = []
    if conflicts:
        names = ', '.join(n for n, _ in conflicts)
        return done('failed', 'Changed here and on the hub: ' + names + '. Run aihub.py worker-stack update --keep-mine or --take-hub.',
                    version=version)
    write = {n: d for n, d in write.items() if _read(stack / n) != d}
    cli = None
    with contextlib.suppress(RuntimeError, OSError):
        cli = dev.docker_cli()
    if write:
        if cli:
            busy, why = _busy(cli)
            if busy is None:
                return wait('Docker could not list the worker containers (' + why + '), so nothing was changed; trying again later.', version)
            if busy:
                return wait(f'{len(busy)} worker container(s) running; the update starts when the last one finishes.', version)
        try:
            with _locked(stack / LOCK):
                saved = _backup(stack, list(write))
                for name, data in write.items():
                    _write(stack, name, data, modes.get(name, 0o644))
                keep_changes.record(stack, hub_files)
            if r.get('_signed'):
                hub.signed_updates().took(hub, r['_signed'], 'stack')
        except FileExistsError:
            return wait('Another update of this stack folder is running.', version)
        log('Stack files written: ' + ', '.join(sorted(write)) + (' (earlier copies in ' + VERSIONS + '/' + saved + ')' if saved else ''))
    else:
        keep_changes.record(stack, hub_files)
    state = 'updated' if write else ('kept' if kept else 'current')
    note = ('Kept the changes made here to: ' + ', '.join(sorted(kept)) + '. ') if kept else ''
    if merged:
        note += 'Merged: ' + ', '.join(sorted(merged)) + '. '
    if not build:
        return done(state, note.strip(), version=version)
    if not cli:
        return done(state, (note + 'Docker is not available here, so the worker image was not checked.').strip(), version=version)
    return _image(stack, cli, state, note, version, keep, before, done, wait, log, now, opts)


def _image(stack, cli, state, note, version, keep, before, done, wait, log, now, opts):
    digest = image_digest(stack)
    try:
        have = worker_images.worker_state(cli, stack)
    except (RuntimeError, OSError) as e:
        return done(state, (note + 'Could not read the worker image: ' + str(e)[:120]).strip(), version=version)
    wanted = not have['present'] or not have['up_to_date'] or before.get('built') != digest
    image = 'ok'
    if wanted:
        if before.get('build_failed') == digest and now() - float(before.get('build_failed_at') or 0) < BUILD_RETRY:
            note += 'The last image build from these files failed; the working image stays in use. Trying again later. '
            return done('failed' if state == 'current' else state, (note + _runtime(stack, cli, keep, before, version, False, log, now, opts)).strip(),
                        image='failed', version=version)
        if have['present']:   # a build would not stop them, but it waits so it takes no time from their work
            busy, why = _busy(cli)
            if busy is None:
                return wait((note + 'The worker image needs a rebuild; Docker could not list the worker containers (' + why
                             + '), so it waits.').strip(), version)
            if busy:
                return wait((note + f'The worker image needs a rebuild, which starts when the last of {len(busy)} worker container(s) '
                             'finishes.').strip(), version)
        try:
            with _locked(stack / BUILD_LOCK):
                worker_images.rebuild(cli, stack, log=log)
                worker_images.forget()   # aihub-1.71.0: the next readiness probe looks at the new image
        except FileExistsError:
            return done(state, (note + 'An image build is already running here.').strip(), version=version)
        except (RuntimeError, OSError) as e:
            keep.update(build_failed=digest, build_failed_at=int(now()))
            return done('failed', (note + 'Image build failed, so the working image stays in use: ' + str(e)[:120]).strip(),
                        image='failed', version=version)
        keep.update(built=digest)
        keep.pop('build_failed', None)
        keep.pop('build_failed_at', None)
        state, image, note = 'updated', 'rebuilt', note + 'Rebuilt the worker image. '
    return done(state, (note + _runtime(stack, cli, keep, before, version, image == 'rebuilt', log, now, opts)).strip(), image=image,
                version=version)


def runtime_refs(cli):
    """aihub-1.74.0: the images besides the worker image that an update keeps fresh: the Python gateway, and each build profile image this
    computer already has (the ones it opted into; provision.py --build fetches the base one). {ref: id} of those present."""
    found = {}
    for ref in (worker_images.GATEWAYS[0], *dev.IMAGES.values()):
        info = worker_images.image_info(cli, ref)
        if info:
            found[ref] = info['id']
    return found


def _runtime(stack, cli, keep, before, version, rebuilt, log, now, opts=None):
    """aihub-1.74.0: refresh the gateway and profile images when the hub's stack version changed or the worker image was rebuilt, track
    their ids apart from the OpenCode inputs (keep['runtime']), and check the embedded Vibe gateway. Returns the note's sentences.
    aihub-1.76.0: also pull the profiles listed in agent.json tasks.prefetch_profiles that are missing here, and hold a start slot
    (tasks.max_parallel_starts) while pulling, so pulls and worker starts share the computer's budget."""
    notes = []
    failed = [r for r in keep.get('pull_failed') or [] if isinstance(r, str)]
    retry = failed and now() - float(keep.get('pull_failed_at') or 0) >= PULL_RETRY
    due = rebuilt or (version and keep.get('refreshed') != version)
    wanted = [dev.IMAGES[n] for n in worker_budget.prefetch(opts)]
    present = runtime_refs(cli) if (due or retry or wanted) else {}
    missing = [r for r in wanted if r not in present and (r not in failed or retry)]
    if due or retry or missing:
        refs = list(present) if due else [r for r in failed if r in present or r == worker_images.GATEWAYS[0]] if retry else []
        if (due or retry) and worker_images.GATEWAYS[0] not in refs:
            refs.insert(0, worker_images.GATEWAYS[0])   # every worker uses the Python gateway, so it is fetched even when missing
        refs += [r for r in missing if r not in refs]
        try:
            with worker_budget.slot(stack, worker_budget.start_limit(opts), wait=PULL_SLOT_WAIT) as queued:
                if queued:
                    log(f'Image pulls waited {queued} s for worker starts on this computer.')
                failed = [r for r in failed if r not in refs]
                for ref in refs:
                    try:
                        dev.docker(cli, 'pull', ref, timeout=600)
                    except (RuntimeError, OSError) as e:
                        failed.append(ref)
                        log('Could not pull ' + ref + ': ' + str(e)[:120])
        except TimeoutError:   # nothing pulled: the next update tries again, with the same record
            notes.append('Image pulls waited for worker starts on this computer and will be tried at the next update.')
            return ' '.join(notes + _pulls_failed(keep) + _vibe(stack, cli, keep))
        worker_images.forget()
        after = runtime_refs(cli)
        changed = sorted(r for r in after if (keep.get('runtime') or {}).get(r) not in (None, after[r]))
        if changed:
            log('Updated: ' + ', '.join(changed))
        keep['runtime'] = after
        if version and due:
            keep['refreshed'] = version
        if failed:
            keep.update(pull_failed=sorted(set(failed)), pull_failed_at=int(now()))
        else:
            keep.pop('pull_failed', None)
            keep.pop('pull_failed_at', None)
    return ' '.join(notes + _pulls_failed(keep) + _vibe(stack, cli, keep))


def _pulls_failed(keep):
    if not keep.get('pull_failed'):
        return []
    return ['Could not pull ' + ', '.join(keep['pull_failed']) + ' (is the registry reachable?); the copy here stays in use and '
            'it is tried again within the hour.']


def _vibe(stack, cli, keep):
    """aihub-1.74.0: the embedded Vibe gateway's check against Vibe.Dockerfile; the note's sentences (moved out of _runtime in 1.76.0)."""
    notes = []
    vibe_file = _read(Path(stack) / VIBE_FILE)
    info = worker_images.image_info(cli, VIBE) if vibe_file is not None else None
    if info:
        inputs = _sha(vibe_file)[:12]
        seen = keep.get('vibe') if isinstance(keep.get('vibe'), dict) else {}
        if seen.get('id') != info['id']:
            keep['vibe'] = dict(id=info['id'], inputs=inputs)   # first seen, or rebuilt by hand: take it as built from these files
        elif seen.get('inputs') != inputs:
            notes.append('The embedded Vibe gateway was built before ' + VIBE_FILE + ' changed; rebuild it with provision.py --build-bridge '
                         'and your Vibe Bridge checkout.')
    return notes


def after_task(hub, stack):
    """aihub-1.74.0: a worker task's containers just stopped. When an update waits for running workers (state busy, pending) and none are
    left, start it now rather than at the next timer tick. Never raises; returns whether it started one."""
    try:
        stack = Path(stack).expanduser()
        state = read_state(stack)
        if not state.get('pending') or lock_fresh(stack / RUN_LOCK) or lock_fresh(stack / BUILD_LOCK):
            return False
        busy, _ = _busy(dev.docker_cli())
        if busy is None or busy:
            return False   # another task still runs (its own end starts it), or Docker did not answer (the timer will)
        hub.receiver_spawn(hub.receiver_argv('worker-stack', 'update', '--auto'))
        return True
    except Exception as e:   # noqa: BLE001  an update that does not start must never fail the task that just finished
        with contextlib.suppress(Exception):
            hub.log('OpenCode stack update after the task: ' + str(e)[:200])
        return False


def _options(hub):
    """agent.json tasks, or {} when it cannot be read (the budget settings in worker_budget.py are then all off)."""
    try:
        return hub.client_part('tasks').options(hub)
    except (RuntimeError, AttributeError):
        return {}


def tick(hub, opts=None):
    """Receiver: start `aihub.py worker-stack update --auto` in its own process when this computer runs Docker workers and has not turned
    this off (agent.json tasks.stack_updates false). Returns whether it started one."""
    if opts is None:
        try:
            opts = hub.client_part('tasks').options(hub)
        except RuntimeError:
            return False
    stack = stack_folder(hub, opts)
    if not stack or opts.get('stack_updates') is False or opts.get('mode') == 'off' or not stack.is_dir():
        return False
    if lock_fresh(stack / LOCK) or lock_fresh(stack / BUILD_LOCK) or lock_fresh(stack / RUN_LOCK):
        return False
    hub.receiver_spawn(hub.receiver_argv('worker-stack', 'update', '--auto'))
    return True


def main(hub, argv):
    parser = argparse.ArgumentParser(prog='aihub.py worker-stack',
                                     description='Keep the OpenCode stack folder and worker image up to date (docs/worker-updates.md).')
    parser.add_argument('action', choices=('update', 'status'))
    parser.add_argument('--auto', action='store_true', help='as the receiver runs it: nothing when the hub owner turned updates off')
    parser.add_argument('--no-build', action='store_true', help='write the files but do not rebuild the worker image')
    parser.add_argument('--keep-mine', action='store_true', help='where a file changed here and on the hub, keep the one here')
    parser.add_argument('--take-hub', action='store_true', help="where a file changed here and on the hub, take the hub's")
    parser.add_argument('--stack', help='the stack folder (default: agent.json tasks.opencode_stack)')
    args = parser.parse_args(argv)
    if args.keep_mine and args.take_hub:
        parser.error('Choose --keep-mine or --take-hub, not both')
    stack = Path(args.stack).expanduser().resolve() if args.stack else stack_folder(hub)
    if not stack:
        raise RuntimeError('This computer runs no Docker workers: agent.json tasks.opencode_stack is not set.')
    if args.action == 'status':
        s = read_state(stack)
        if not s:
            print('No update has run in ' + str(stack) + ' yet.')
            return 0
        print(f"{s.get('state')}: stack version {s.get('version') or '?'}, image {s.get('image')}, "
              f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(s.get('at') or 0))}")
        if s.get('note'):
            print(s['note'])
        if s.get('pending'):
            print('Waiting since ' + time.strftime('%Y-%m-%d %H:%M', time.localtime(s.get('waiting_since') or 0))
                  + (' for a signature.' if 'signed-updates' in str(s.get('note')) else ' for the running worker tasks to finish.'))
        for ref, image_id in sorted((s.get('runtime') or {}).items()):
            print('  ' + ref + '  ' + str(image_id)[:19])
        print(worker_budget.describe(_options(hub)))   # aihub-1.76.0
        return 0
    if args.auto:
        try:
            opts = hub.client_part('tasks').options(hub)
        except RuntimeError:
            opts = {}
        if opts.get('stack_updates') is False:
            return 0
    prefer = 'mine' if args.keep_mine else 'hub' if args.take_hub else None
    out = sync(hub, stack, build=not args.no_build, auto=args.auto, prefer=prefer, log=hub.log if args.auto else print, opts=_options(hub))
    if out.get('joined'):
        (hub.log if args.auto else print)(out['note'])
        return 0
    if args.auto:
        if out['state'] not in ('current', 'off'):
            hub.log('OpenCode stack: ' + out['state'] + (': ' + out['note'] if out.get('note') else ''))
    else:
        print(out['state'] + (': ' + out['note'] if out.get('note') else ''))
    return 0 if out['state'] != 'failed' else 1
