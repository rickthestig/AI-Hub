"""Option 2, Docker on this computer only: build the local package (release/build_package.py) into a folder and offer to start it. A
downloaded package is that already (it carries no build script), so there this folder itself is started.
The package is the hub behind a gateway that listens on 127.0.0.1 only (default http://localhost:8080). Input: a shell.Shell. Output: exit code."""
import sys
from pathlib import Path

COMPOSE = ['docker', 'compose']


def package_folder(out):
    """The exported package inside the build folder (the folder with compose.yaml), or None."""
    found = sorted(p for p in Path(out).glob('*/compose.yaml'))
    return found[0].parent if found else None


def run(sh):
    if not sh.docker_ready():
        return 1
    if not (Path(sh.root) / 'release' / 'build_package.py').is_file():
        return start(sh, Path(sh.root))
    out = Path(sh.ask('Folder for the local package', str(Path.home() / 'ai-hub-local'))).expanduser()
    if out.exists() and any(out.iterdir()):
        print(f'{out} is not empty: choose another folder, or remove it first.')
        return 1
    build = [sys.executable, sh.root / 'release' / 'build_package.py', out, '--images-optional']
    if (Path(sh.root) / 'docs' / 'images').is_dir():
        build += ['--images', Path(sh.root) / 'docs' / 'images']   # the README screenshots, when this copy has them (a clone of the repository does)
    if sh.run(build):
        return 1
    pkg = package_folder(out) if not sh.dry else out / '<package>'
    if not pkg:
        print('The package folder was not found in ' + str(out))
        return 1
    return start(sh, pkg)


def start(sh, pkg):
    print(f'\nPackage ready in {pkg}.\nStart it:  cd "{pkg}" && docker compose up -d --build --wait\nThen show your setup code:  docker compose run --rm init python deploy/init.py --show-login')
    if sh.yes('Start it now?'):
        if sh.run(COMPOSE + ['up', '-d', '--build', '--wait'], cwd=pkg):
            return 1
        return sh.run(COMPOSE + ['run', '--rm', 'init', 'python', 'deploy/init.py', '--show-login'], cwd=pkg)
    return 0
