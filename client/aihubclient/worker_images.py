"""Client aihub-1.63.0 (hub 1.130.0): the Hub-managed Docker images on this computer, and a safe rebuild of the OpenCode worker image.

The first, receiver-side part of the IMAGES plan (docs/in-progress.md, docs/pending/managed-images.md): list what is installed, and
rebuild aihub-opencode:2.2.6 from the stack folder without losing the image that works today.

- inventory() lists the worker image, the one kept before the last rebuild, the gateway images and the build profile images, with the
  tools label each worker image carries (LABEL aihub.worker.tools in deploy/opencode/Dockerfile).
- rebuild() builds a candidate, runs a smoke check in it with no network, and only then moves the worker tag to it. The image it replaces
  is kept as aihub-opencode:2.2.6-previous. A failed build or check leaves the working image as it was.
- rollback() swaps the worker and previous tags back.

Moving a tag never stops a container: work already running keeps the image it started with, and the next attempt gets the new one.
Nothing here downloads anything but what the Dockerfile asks for, and nothing runs by itself: `provision.py --build`, `--images` and
`--rollback` call it (deploy/opencode/README.md). Rebuilding on each deploy, custom image revisions and plugin profiles are later parts
of the plan."""
import json
import os
import re
import threading
import time
from pathlib import Path

from . import development as dev

WORKER = 'aihub-opencode:2.2.6'
PREVIOUS = WORKER + '-previous'
CANDIDATE = WORKER + '-candidate'
LABEL = 'aihub.worker.tools'
GATEWAYS = ('python:3.12-slim-bookworm', 'aihub-vibe-gateway:1')
# What the fuller image (tools 2) must have. An older image (no label) counts as tools 1.
SMOKE = ('set -e; python3 --version; uv --version; pip --version; node --version; npm --version; git --version; '
         'gcc --version >/dev/null; make --version >/dev/null; curl --version >/dev/null; jq --version; opencode --version')
# aihub-1.67.0 (hub 1.137.0): tools 3 adds Codex and Claude Code (docs/plan-signins.md).
SMOKE_PLANS = '; codex --version; claude --version'
# aihub-1.78.1 (hub 1.153.1): tools 4 adds Python 3.12 and 3.13 for uv, for projects that need a newer Python than Debian's 3.11.
SMOKE_PYTHONS = "; python3.12 --version; python3.13 --version; uv python find '>=3.12' >/dev/null"
_WANTED = re.compile(r'''^\s*LABEL\s+(?:.*\s)?''' + re.escape(LABEL) + r'''\s*=\s*"?(\d+)"?''', re.M)


def tools_wanted(stack):
    """The tools version the stack folder's Dockerfile builds (its aihub.worker.tools label), 1 for a Dockerfile without one, 0 for none."""
    path = Path(stack) / 'Dockerfile'
    try:
        text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return 0
    found = _WANTED.search(text)
    return int(found.group(1)) if found else 1


def image_info(cli, ref):
    """One image's id, creation time and tools label, or None when it is not on this computer."""
    try:
        # The whole JSON, read here: a --format template that names .Config.Labels fails on newer engines when an image has none.
        found = json.loads(dev.docker(cli, 'image', 'inspect', ref))
    except (RuntimeError, ValueError):
        return None
    if not isinstance(found, list) or not found or not isinstance(found[0], dict):
        return None
    image = found[0]
    tools = str(((image.get('Config') or {}).get('Labels') or {}).get(LABEL, '')).strip()
    return dict(id=str(image.get('Id', '')), created=str(image.get('Created', '')), tools=int(tools) if tools.isdigit() else 1)


def worker_state(cli, stack=None):
    """The worker image's tools version, what the stack folder would build, whether it is up to date and whether a previous one is kept."""
    now = image_info(cli, WORKER)
    wanted = tools_wanted(stack) if stack else 0
    have = now['tools'] if now else 0
    return dict(image=WORKER, present=bool(now), tools=have, wanted=wanted,
                up_to_date=bool(now) and (not wanted or have >= wanted), previous=image_info(cli, PREVIOUS) is not None)


# aihub-1.71.0 (Docker plan priority 2): the readiness probe (every ~95 s) reads the Hub's images once and keeps what it saw, instead of
# about seven docker calls each time. A rebuild, a pull or a stack that fails to start forgets it; an image missing here is looked at again
# sooner, so an image built by hand (provision.py) is seen within MISSING_FOR seconds.
SEEN_FOR = 300
MISSING_FOR = 30
_seen = {}
_seen_lock = threading.Lock()


def forget():
    """Look at the images again on the next readiness probe (after a rebuild, a pull or a failed start)."""
    with _seen_lock:
        _seen.clear()


def _names(ref):
    """The ways an engine may spell an image name in RepoTags."""
    out = {ref}
    for prefix in ('docker.io/library/', 'docker.io/'):
        if ref.startswith(prefix):
            out.add(ref[len(prefix):])
        else:
            out.add(prefix + ref)
    return out


def images_seen(cli, refs, need=(), now=None):
    """Each of `refs` that is on this computer: {ref: dict(id=, labels=)}, from one docker image inspect kept for SEEN_FOR seconds
    (MISSING_FOR when an image in `need` is not here). The cache is per Docker engine (DOCKER_CONTEXT and DOCKER_HOST)."""
    now = now or time.monotonic
    refs = tuple(dict.fromkeys(refs))
    key = (cli, os.environ.get('DOCKER_CONTEXT', ''), os.environ.get('DOCKER_HOST', ''), refs)
    with _seen_lock:
        hit = _seen.get(key)
    if hit and now() < hit[0]:
        return hit[1]
    found = dev.inspect_images(cli, refs)
    facts = {}
    for image in found:
        tags = set(image.get('RepoTags') or [])
        for ref in refs:
            if ref not in facts and tags & _names(ref):
                facts[ref] = dict(id=str(image.get('Id', '')), labels=dict((image.get('Config') or {}).get('Labels') or {}))
    if not facts and len(found) == len(refs):   # an engine that leaves RepoTags out: docker keeps the order it was asked in
        facts = {ref: dict(id=str(i.get('Id', '')), labels=dict((i.get('Config') or {}).get('Labels') or {})) for ref, i in zip(refs, found)}
    keep = SEEN_FOR if all(n in facts for n in need) else MISSING_FOR
    with _seen_lock:
        _seen[key] = (now() + keep, facts)
    return facts


def seen_id(ref=WORKER):
    """The image id the last readiness probe saw for `ref` ('' when none was kept), for worker_timings with no docker call."""
    with _seen_lock:
        for _, facts in _seen.values():
            if ref in facts:
                return facts[ref].get('id', '')
    return ''


def state_from(facts, stack=None):
    """worker_state() worked out from images_seen() facts, with no docker call."""
    now = facts.get(WORKER)
    label = str(((now or {}).get('labels') or {}).get(LABEL, '')).strip()
    have = (int(label) if label.isdigit() else 1) if now else 0
    wanted = tools_wanted(stack) if stack else 0
    return dict(image=WORKER, present=bool(now), tools=have, wanted=wanted,
                up_to_date=bool(now) and (not wanted or have >= wanted), previous=PREVIOUS in facts)


def inventory(cli, stack=None):
    """Every Hub-managed image this computer may use: role, image, present, id, created (and tools for the worker images)."""
    rows = []
    for role, ref in [('worker', WORKER), ('worker (kept before the last rebuild)', PREVIOUS),
                      *[('gateway', g) for g in GATEWAYS], *[('build profile ' + k, v) for k, v in dev.IMAGES.items()]]:
        info = image_info(cli, ref)
        row = dict(role=role, image=ref, present=bool(info), id=(info or {}).get('id', ''), created=(info or {}).get('created', ''))
        if role.startswith('worker') and info:
            row['tools'] = info['tools']
        rows.append(row)
    return dict(images=rows, worker=worker_state(cli, stack))


def _untag(cli, ref):
    try:
        dev.docker(cli, 'image', 'rm', ref)   # with other tags on the same image this only removes the name
    except RuntimeError:
        pass


def smoke(cli, ref, tools=2):
    """Run the image's tools once, as an unprivileged user with no network and a read-only root, like a worker. RuntimeError if any fails."""
    dev.docker(cli, 'run', '--rm', '--network', 'none', '--read-only', '--tmpfs', '/tmp:rw,size=64m', '--user', '65534:65534',
               '--env', 'HOME=/tmp', '--label', 'aihub.role=image-check', '--entrypoint', 'sh', ref, '-c',
               SMOKE + (SMOKE_PLANS if tools >= 3 else '') + (SMOKE_PYTHONS if tools >= 4 else ''), timeout=120)


def rebuild(cli, stack, log=print):
    """Build the worker image from `stack` (the folder with the Dockerfile), check it, then make it the worker image and keep the one it
    replaces as PREVIOUS. Returns worker_state(). A failed build or check leaves the working image untouched and raises RuntimeError."""
    stack = Path(stack).resolve()
    for name in ('Dockerfile', 'start.mjs', 'aihub-shot'):
        if not (stack / name).is_file():
            raise RuntimeError('The stack folder has no ' + name + ': copy deploy/opencode from the hub first.')
    log('Building ' + CANDIDATE + ' from ' + str(stack) + ' (several minutes the first time)')
    _untag(cli, CANDIDATE)
    dev.docker(cli, 'build', '--pull', '-t', CANDIDATE, str(stack), timeout=1800)
    try:
        log('Checking the new image: Python, uv, pip, Node, npm, git, gcc, make, curl, jq and OpenCode')
        smoke(cli, CANDIDATE, tools_wanted(stack))
    except RuntimeError as error:
        _untag(cli, CANDIDATE)
        raise RuntimeError('The new worker image failed its check, so ' + WORKER + ' is unchanged. ' + str(error)) from None
    current = image_info(cli, WORKER)
    fresh = image_info(cli, CANDIDATE)
    if current and fresh and current['id'] != fresh['id']:
        dev.docker(cli, 'tag', current['id'], PREVIOUS)
        log('Kept the image it replaces as ' + PREVIOUS)
    dev.docker(cli, 'tag', CANDIDATE, WORKER)
    _untag(cli, CANDIDATE)
    forget()
    log(WORKER + ' now has worker tools ' + str((fresh or {}).get('tools', '?')) + '. Running work keeps its image; new work gets this one.')
    return worker_state(cli, stack)


def rollback(cli, stack=None, log=print):
    """Put the image kept before the last rebuild back as the worker image (and keep the one it replaces as PREVIOUS)."""
    before = image_info(cli, PREVIOUS)
    if not before:
        raise RuntimeError('No earlier worker image is kept (' + PREVIOUS + ').')
    now = image_info(cli, WORKER)
    dev.docker(cli, 'tag', before['id'], WORKER)
    if now and now['id'] != before['id']:
        dev.docker(cli, 'tag', now['id'], PREVIOUS)
    forget()
    log(WORKER + ' is back to the image kept before the last rebuild (worker tools ' + str(before['tools']) + ').')
    return worker_state(cli, stack)
