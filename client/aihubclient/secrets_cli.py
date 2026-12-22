"""`aihub.py secrets ...`: list, set, remove, check and run with a project's secrets, and report the names here to the hub (see secrets_local.py
for what each does). Part of secrets_local.py until client aihub-1.57.0; secrets_local.py still offers every name below."""
import argparse
import getpass
import subprocess
import sys
from pathlib import Path


# ---- the command line -----------------------------------------------------------------------------------------------------------------
def _here_project(hub):
    try:
        root = hub.root_at()
        return hub.load(Path(root) / '.aihub' / 'state.json').get('project') or ''
    except (RuntimeError, OSError, ValueError):
        return ''

def _read_value(name):
    if not sys.stdin.isatty():
        v = sys.stdin.read().rstrip('\r\n')
    else:
        v = getpass.getpass(f'Value of {name} (not shown): ')
        if v and getpass.getpass('Again: ') != v:
            raise secrets_local.SecretError('The two did not match; nothing was changed')
    if not v:
        raise secrets_local.SecretError('No value given; nothing was changed')
    return v

def parser():
    p = argparse.ArgumentParser(prog='aihub.py secrets', description='Secrets stay on this computer: the hub lists names, this computer keeps values.')
    sub = p.add_subparsers(dest='verb', required=True)
    sub.add_parser('list', help='the names kept here')
    s = sub.add_parser('set', help='keep a value here for a name (asks for it, or reads stdin)')
    s.add_argument('name')
    s.add_argument('--project', action='append', default=[], help='a project that may use it (repeat for more; default: this folder\'s project)')
    s.add_argument('--all-projects', action='store_true', help='every project the hub lists it for may use it')
    s.add_argument('--from', dest='source', choices=secrets_local.SOURCES, default='keyring')
    s.add_argument('--ref', default='', help='for env, file or command: the variable, the path or the command')
    s.add_argument('--agent', action='append', default=[], help='only runs of this agent get it (repeat for more)')
    r = sub.add_parser('remove', help='forget a name here')
    r.add_argument('name')
    c = sub.add_parser('check', help='which names a project asks for and whether this computer fills them')
    c.add_argument('--project', default='')
    c.add_argument('--use', default='terminal')
    c.add_argument('--agent', default='')
    run = sub.add_parser('run', help='run a command with the project\'s secrets filled in')
    run.add_argument('--project', default='')
    run.add_argument('command', nargs=argparse.REMAINDER)
    sub.add_parser('report', help='tell the hub now which names this computer has')
    return p

def main(hub, argv):
    args = parser().parse_args(list(argv))
    try:
        return _main(hub, args)
    except secrets_local.SecretError as e:
        print(str(e), file=sys.stderr)
        return 1

def _main(hub, args):
    if args.verb == 'list':
        rec = secrets_local.load(hub)
        if not rec['names']:
            print('No secrets kept here. Add one with: aihub.py secrets set NAME --project ID')
        for name, e in sorted(rec['names'].items()):
            where = e.get('source', '?') + (f' ({e["ref"]})' if e.get('source') in ('env', 'file') else ' (a command)' if e.get('source') == 'command' else '')
            ps = 'every project' if e.get('projects') == ['*'] else ', '.join(e.get('projects') or []) or 'no project'
            ag = (' · agents: ' + ', '.join(e['agents'])) if e.get('agents') else ''
            print(f'{name}: {where} · {ps}{ag}' + ('' if secrets_local.has(hub, name, e) else ' · MISSING'))
        return 0
    if args.verb == 'set':
        projects = args.project or ([] if args.all_projects else [p for p in [_here_project(hub)] if p])
        value = _read_value(args.name) if args.source in ('keyring', 'stored') else None
        e = secrets_local.set_secret(hub, args.name, value, args.source, args.ref, projects, args.all_projects, args.agent)
        ps = 'every project' if e['projects'] == ['*'] else ', '.join(e['projects'])
        print(f'Kept {args.name} in {e["source"]} on this computer, for {ps}. The hub only hears that this computer has it.')
        if e.get('len', secrets_local.MIN_GUARD) < secrets_local.MIN_GUARD:
            print(f'It is shorter than {secrets_local.MIN_GUARD} characters, so a push does not look for it in your files.')
        secrets_local.report(hub, force=True)
        return 0
    if args.verb == 'remove':
        secrets_local.remove_secret(hub, args.name)
        print(f'Removed {args.name} from this computer.')
        secrets_local.report(hub, force=True)
        return 0
    if args.verb == 'check':
        project = args.project or _here_project(hub)
        if not project:
            raise secrets_local.SecretError('Name the project (--project ID) or run this in its folder')
        want = hub.api('secret_names_for', project_id=project, use=args.use, agent=args.agent)
        rec = secrets_local.load(hub)
        if not want.get('names'):
            print(f'Project {project} asks for no secrets from this computer for {args.use} runs.')
        for name in want.get('names') or []:
            e = rec['names'].get(name)
            state = ('ready' if secrets_local.has(hub, name, e) else 'kept here but not readable now') if e and secrets_local.allowed(e, project, args.agent) else \
                f'kept here, not allowed for this project (aihub.py secrets set {name} --project {project})' if e else \
                f'missing (aihub.py secrets set {name} --project {project})'
            print(f'{name}: {state}' + (' · required' if name in (want.get('required') or []) else ''))
        return 0
    if args.verb == 'run':
        cmd = args.command[1:] if args.command[:1] == ['--'] else args.command
        if not cmd:
            raise secrets_local.SecretError('Give the command after --, like: aihub.py secrets run -- npm test')
        project = args.project or _here_project(hub)
        if not project:
            raise secrets_local.SecretError('Name the project (--project ID) or run this in its folder')
        env, _ = secrets_local.environ(hub, project, 'terminal')
        return subprocess.call(cmd, env=env)
    if args.verb == 'report':
        a = secrets_local.report(hub, force=True)
        if a is None:
            print('This hub does not take secret reports yet (it needs hub 1.99.0).')
        else:
            n = len(a.get('hub') or []) + sum(len(v) for v in (a.get('projects') or {}).values())
            print(f'Told the hub. It lists {n} name{"s" if n != 1 else ""} for this computer.')
        return 0
    return 2


# Last, so that either module can be imported first: secrets_local.py imports the names above from here.
from . import secrets_local
