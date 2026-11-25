#!/usr/bin/env python3
"""Update this AI Workspace Hub install from its GitHub repository (see UPDATING.md).

  python update.py check      is a newer version published? (exit code 10 when it is)
  python update.py apply      snapshot, install the newer version, rebuild, check health; roll back on failure
  python update.py rollback   return to the version (and data) saved before the last update
  python update.py status     installed version, snapshots and recent updates
"""
import argparse
import sys
from pathlib import Path

from updater import config, flows
from updater.stack import StackError

ROOT = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('verb', nargs='?', default='check', choices=['check', 'apply', 'rollback', 'status'])
    parser.add_argument('--config', help='settings file to use instead of update.json')
    args = parser.parse_args(argv)
    try:
        return getattr(flows, args.verb)(ROOT, config.load(ROOT, args.config))
    except (ValueError, StackError, OSError) as error:
        print(f'Update stopped: {error}', file=sys.stderr)
        return flows.FAILED


if __name__ == '__main__':
    sys.exit(main())
