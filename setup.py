"""AI Hub setup: pick how to run the hub, then this script does the setup for that choice.

    python setup.py [--dry-run] [host|local|domain]

  host    on this computer only, no Docker (a Python program)
  local   Docker, reachable only from this computer (the local package)
  domain  Docker with its own HTTPS gateway and your domain (reach it from anywhere)

With no choice it asks. --dry-run shows every command without running anything. Nothing is started without your yes.
Orchestrator only: the choices are listed in deploy/setup/choices.json and each lives in its own module under deploy/setup/."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'deploy' / 'setup'))
import menu  # noqa: E402
import option_domain  # noqa: E402
import option_host  # noqa: E402
import option_local  # noqa: E402
import shell  # noqa: E402

RUNNERS = {'host': option_host.run, 'local': option_local.run, 'domain': option_domain.run}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--dry-run', action='store_true', help='print the commands instead of running them')
    p.add_argument('choice', nargs='?', choices=sorted(RUNNERS), help='skip the question')
    args = p.parse_args(argv)
    choice = args.choice or menu.ask()
    if not choice:
        return 2
    return RUNNERS[choice](shell.Shell(dry=args.dry_run, root=Path(__file__).resolve().parent))


if __name__ == '__main__':
    sys.exit(main())
