"""Receiver-side setup checks. Only --smoke sends a synthetic prompt to a provider."""
import argparse
import hashlib
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'client'))
from aihubclient import project_worker as worker
from aihubclient import development as dev
from aihubclient import worker_images
from gateway import endpoint


class Fixture:
    MAX_FILES = 1

    def __init__(self):
        self.marker = secrets.token_hex(16)
        self.digest = hashlib.sha256(self.marker.encode()).hexdigest()

    def api(self, op, **kwargs):
        if op == 'get_project':
            return dict(revision=1, manifest={'probe.txt': self.digest})
        if op == 'file_sizes':
            return dict(sizes={'probe.txt': len(self.marker)})
        if op != 'prompt_handoff_report':
            raise RuntimeError('Unexpected operation on test project')

    def valid_hash(self, digest):
        return digest == self.digest

    def local_path(self, folder, name):
        return folder/'probe.txt'

    def fetch_file(self, project, name, digest, revision, dest, caps):
        dest.write_bytes(self.marker.encode())

    def sha256_file(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def log(self, message):
        print(message, file=sys.stderr)


def smoke(model):
    fixture = Fixture()
    task = dict(id='probe', from_device='web', project='synthetic', created=time.time(), model=model,
                prompt='Read /task/source/probe.txt and return its exact contents. Do not change files or create a patch.',
                environment=dict(active=True, profile='base', network=False, minutes=3, cpus=1,
                                 source_mb=1, memory_mb=512, request_limit=8))
    with tempfile.TemporaryDirectory() as directory:
        result = worker.execute(fixture, task, Path(directory).resolve(),
                                dict(opencode_stack=str(HERE),minutes=3))
        if fixture.marker not in result:
            raise RuntimeError('Worker did not return the random checkout marker')
    print('Checkout marker verified for', model)


def build_bridge(cli, source):
    """Build from an operator-selected, trusted Vibe Bridge checkout without sending its user files."""
    import shutil
    source = Path(source).resolve(strict=True)
    with tempfile.TemporaryDirectory() as directory:
        context = Path(directory)
        for filename in ('config.default.json','requirements.txt','features/proxy.py','core/config.py'):
            if not (source/filename).is_file():
                raise RuntimeError('Missing Vibe Bridge source file: '+filename)
        for pattern in ('config.default.json','requirements.txt','features/*.py','core/*.py'):
            for item in source.glob(pattern):
                if item.is_symlink() or not item.is_file() or item.resolve().parent != item.parent:
                    raise RuntimeError('Expected regular files inside the trusted bridge checkout')
                target = context/item.relative_to(source)
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(item,target)
        shutil.copyfile(HERE/'Vibe.Dockerfile',context/'Dockerfile')
        dev.docker(cli,'build','-t','aihub-vibe-gateway:1',str(context),timeout=600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-bridge',metavar='TRUSTED_SOURCE',help='Build the optional embedded Vibe gateway and exit')
    parser.add_argument('--build', action='store_true', help='Build OpenCode and pull the gateway and base profile')
    parser.add_argument('--images', action='store_true', help='List the Hub-managed images on this computer and exit (hub 1.130.0)')
    parser.add_argument('--rollback', action='store_true',
                        help='Put back the worker image kept before the last --build and exit (hub 1.130.0)')
    parser.add_argument('--smoke', choices=(worker.LOW, *worker.MEDIUM), help='Run a billable synthetic test')
    args = parser.parse_args()
    cli, version = dev.check()
    dev.docker(cli, 'compose', 'version')
    if os.name != 'posix' or not os.getuid():
        raise RuntimeError('Run as the non-root Linux receiver account')
    if args.build_bridge:
        if args.build or args.smoke:
            parser.error('Run --build-bridge separately')
        build_bridge(cli,args.build_bridge)
        print('Embedded Vibe gateway built')
        return
    if args.images or args.rollback:   # hub 1.130.0: client/aihubclient/worker_images.py
        if args.build or args.smoke or (args.images and args.rollback):
            parser.error('Run --images and --rollback on their own')
        if args.rollback:
            worker_images.rollback(cli, HERE)
        found = worker_images.inventory(cli, HERE)
        for row in found['images']:
            print(('present ' if row['present'] else 'missing ')+row['image']+'  ('+row['role']
                  +(', worker tools '+str(row['tools']) if 'tools' in row else '')+(', created '+row['created'][:19] if row['created'] else '')+')')
        state = found['worker']
        print('Worker image '+('up to date' if state['up_to_date'] else 'needs a rebuild: run provision.py --build')
              +' (has worker tools '+str(state['tools'])+', this folder builds '+str(state['wanted'])+')')
        return
    if args.build:
        # Hub 1.130.0: build a candidate, check it, and only then make it the worker image; the one it replaces is kept for --rollback.
        worker_images.rebuild(cli, HERE)
        for image in ('python:3.12-slim-bookworm',dev.IMAGES['base']):
            dev.docker(cli,'pull',image,timeout=600)
    # A targeted smoke test needs only its own provider. Normal receiver
    # preflight still requires both tiers before advertising full readiness.
    for model, default in ((worker.LOW,'https://api.deeprelay.ai/v1'),(worker.MEDIUM[0],'')):
        if args.smoke and args.smoke.split('/')[0] != model.split('/')[0]:
            continue
        provider = model.split('/')[0].upper()
        endpoint(model, os.environ.get(provider+'_BASE_URL',default))
        path = Path(os.environ.get(provider+'_KEY_FILE',''))
        if not path.is_absolute() or not path.is_file() or path.stat().st_size > 16384:
            raise RuntimeError('Check '+provider+' credential file')
        key = path.read_text().strip()
        if not key or any(c.isspace() for c in key):
            raise RuntimeError('Invalid '+provider+' credential file')
    if args.smoke:
        worker.check_stack(HERE)
        dev.docker(cli,'image','inspect','--format','{{.Id}}','aihub-opencode:2.2.6',worker.gateway_image(args.smoke.split('/')[0].upper()))
        smoke(args.smoke)
        return
    if not worker.readiness(dict(ready=True),HERE)['ready']:
        raise RuntimeError('Stack unavailable. Check images and receiver environment.')
    print(version, 'and local stack prerequisites verified')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error) if isinstance(error, RuntimeError) else 'Check receiver files and provider HTTPS /v1 URLs')
