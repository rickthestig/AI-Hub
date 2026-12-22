#!/usr/bin/env python3
"""Update this AI Workspace Hub install from its GitHub repository (see UPDATING.md).

  python update.py check        is a newer version published, as a release or as new commits? (exit code 10 when it is)
  python update.py apply        snapshot, install it keeping your own changes, rebuild, check health; roll back on failure
                                (exit code 11 when files changed both here and in the update need your answer first)
  python update.py conflicts    what the last update stopped on, and where to compare each file
  python update.py resolve FILE --mine | --theirs | --merged     answer one conflict, then apply again
  python update.py rollback     return to the version (and data) saved before the last update
  python update.py status       installed version, snapshots and recent updates
  python update.py auto         one pass for a timer: check and install as the portal's Settings, Updates say
  python update.py configure --repo owner/name --source release|branch|auto --branch NAME
                                where updates come from (kept in update.json on this computer)
  python update.py configure --kind package|domain|host
                                how this folder runs the hub: the package's Docker stack, Docker with your own domain
                                (compose.standalone.yaml), or without Docker. setup.py writes it for you.
"""
import argparse
import sys
from pathlib import Path

from updater import auto_run, commands, config, flows
from updater.stack import StackError

ROOT = Path(__file__).resolve().parent
VERBS = ['check', 'apply', 'rollback', 'status', 'conflicts', 'resolve', 'auto', 'configure']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('verb', nargs='?', default='check', choices=VERBS)
    parser.add_argument('file', nargs='?', help='resolve: the file to answer for, as conflicts lists it')
    parser.add_argument('--config', help='settings file to use instead of update.json')
    parser.add_argument('--prefer', choices=['mine', 'theirs'], help='apply: settle every open conflict this way')
    pick = parser.add_mutually_exclusive_group()
    for choice in ('mine', 'theirs', 'merged'):
        pick.add_argument('--' + choice, dest='choice', action='store_const', const=choice)
    parser.add_argument('--kind', choices=sorted(config.KINDS), help='configure: how this folder runs the hub')
    for key in ('repo', 'source', 'branch', 'package_dir', 'conflicts'):
        parser.add_argument('--' + key.replace('_', '-'), dest=key, help=f'configure: set {key}')
    parser.add_argument('--check-hours', type=float, help='configure: hours between automatic checks (0: never)')
    args = parser.parse_args(argv)
    try:
        if args.verb == 'configure':
            changes = {k: getattr(args, k) for k in ('kind', 'repo', 'source', 'branch', 'package_dir', 'conflicts', 'check_hours')
                       if getattr(args, k) is not None}
            if 'check_hours' in changes and changes['check_hours'].is_integer():
                changes['check_hours'] = int(changes['check_hours'])
            return commands.configure(ROOT, config.load(ROOT, args.config), changes, path=args.config)
        cfg = config.load(ROOT, args.config)
        if args.verb == 'resolve':
            if not args.file or not args.choice:
                parser.error('resolve needs a FILE and one of --mine, --theirs or --merged')
            return commands.resolve(ROOT, cfg, args.file, args.choice)
        if args.verb == 'apply':
            return flows.apply(ROOT, cfg, prefer=args.prefer or '')
        if args.verb == 'auto':
            return auto_run.auto(ROOT, cfg)
        if args.verb == 'conflicts':
            return commands.conflicts(ROOT, cfg)
        return getattr(flows, args.verb)(ROOT, cfg)
    except (ValueError, StackError, OSError) as error:
        print(f'Update stopped: {error}', file=sys.stderr)
        return flows.FAILED


if __name__ == '__main__':
    sys.exit(main())
