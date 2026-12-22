"""Option 1, no Docker: make a virtual environment, install the requirements, create the secrets and offer to start the hub.
Input: a shell.Shell. Output: exit code. Details: deploy/host/README.md."""
import os
import sys

import record


def venv_python(root):
    return root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def run(sh):
    root, fresh = sh.root, not record.used(sh.root)
    if sys.version_info < (3, 10):
        print('Python 3.10 or newer is needed.')
        return 1
    py = venv_python(root)
    if not py.exists() and sh.run([sys.executable, '-m', 'venv', root / '.venv']):
        return 1
    if sh.run([py, '-m', 'pip', 'install', '-q', '-r', root / 'requirements.txt']):
        return 1
    host = [py, root / 'deploy' / 'host' / 'host.py']
    if sh.run(host + ['init']):
        return 1
    record.remember(sh, 'host', fresh)
    print('\nStart the hub:   ' + ' '.join(str(c) for c in host + ['run']))
    print('At sign-in:      ' + ' '.join(str(c) for c in host + ['service']) + '   (writes the entry and prints the command that enables it)')
    if sh.yes('Start the hub now?'):
        return sh.run(host + ['run'])
    return 0
